"""Body check: does a pose or a motion stay within what a human body can and does do?

Every joint angle is measured relative to a recorded standing pose (the "neutral" pose: feet
forward, knees nearly straight, arms hanging), in the body's own anatomical directions at that
pose: forward, up, and to the side. A joint's rotation away from neutral is split into a twist
about its bone and a swing of the bone, and the swing into its two anatomical components (for
the hip: flexion forward and abduction outward; for the knee: flexion and sideways bending).

Two kinds of limits:
- ANATOMY: normal adult ranges of motion (clinical tables, rounded generously), widened to all
  that the real recordings reach. Outside them the pose is an error: a knee bending sideways,
  a leg twisted inward by 70 degrees. Knee and elbow flexion count from the straight limb.
- REAL: the range reached in MotionBricks' 38 real recordings (walking, crouching, sitting,
  jumping). Outside it is a warning only, because the recordings contain no reaching or picking.

Besides joint angles: feet turned against the pelvis, legs crossing, legs passing through each
other, forearms through the torso, and joints turning faster than in any recording.

    python tool.py body_check request.json     (see TOOLS.md)
"""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from brickenv import quat as Q

from . import fastq as FQ
from brickenv.soma_skeleton import CLIP_DIR, all_clip_paths, load_clip, soma_skeleton

STAND_CLIP = "locomotion/idle/idle_loop_001__A268.bvh"
CACHE = Path(__file__).with_name("cache")
FPS = 30.0

# Each joint measured: name -> (joint, child joint giving its bone, kind). Kinds decide the axes.
SIDES = ("Left", "Right")

# Normal adult ranges of motion, degrees (generous; AAOS / clinical tables). (low, high)
ANATOMY = {
    "hip_flexion": (-30, 130), "hip_abduction": (-30, 50), "hip_internal_rotation": (-50, 50),
    "knee_flexion": (-8, 150), "knee_sideways": (-15, 15), "knee_rotation": (-35, 35),
    "ankle_dorsiflexion": (-55, 30), "ankle_sideways": (-45, 45), "ankle_twist": (-35, 35),
    "toe_out": (-35, 60),
    "spine_flexion": (-30, 90), "spine_lateral": (-40, 40), "spine_rotation": (-50, 50),
    "neck_flexion": (-60, 70), "neck_lateral": (-45, 45), "neck_rotation": (-80, 80),
    "shoulder_flexion": (-60, 180), "shoulder_abduction": (-40, 180), "shoulder_internal_rotation": (-90, 90),
    "elbow_flexion": (-10, 150), "elbow_sideways": (-20, 20), "forearm_pronation": (-100, 100),
    "wrist_flexion": (-75, 80), "wrist_deviation": (-35, 35),
}
SEPARATION_MIN_M = -0.03          # ankles/knees: the left one may be at most this far right of the right one
CAPSULES = {"thigh": ("Leg", "Shin", 0.065), "shin": ("Shin", "Foot", 0.045)}
TORSO = [("Hips", "Spine2", 0.12), ("Spine2", "Neck1", 0.12)]
FOREARM_R = 0.035
SPEED_FACTOR = 1.5                # a measure turning faster than 1.5x the fastest real recording is flagged


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def _log(q):
    """Rotation vectors (..., 3) of unit quaternions (XYZW), angle in radians."""
    q = np.where(q[..., 3:4] < 0, -q, q)
    v = q[..., :3]
    s = np.linalg.norm(v, axis=-1, keepdims=True)
    ang = 2 * np.arctan2(s, q[..., 3:4])
    return np.where(s > 1e-12, v / np.maximum(s, 1e-12) * ang, 2 * v)


def _twist_swing(q, axis):
    """Split rotations q (..., 4) into twist about `axis` (..., 3, world) and swing: returns
    (twist angle (...,) rad, swing rotation vector (..., 3))."""
    p = (q[..., :3] * axis).sum(-1, keepdims=True) * axis
    tw = np.concatenate([p, q[..., 3:4]], -1)
    tw = tw / np.maximum(np.linalg.norm(tw, axis=-1, keepdims=True), 1e-12)
    ang = 2 * np.arctan2((tw[..., :3] * axis).sum(-1), tw[..., 3])
    ang = (ang + np.pi) % (2 * np.pi) - np.pi
    sw = FQ.mul(q, FQ.inv(tw))
    return ang, _log(sw)


class BodyCheck:
    def __init__(self, skel=None):
        self.skel = skel or soma_skeleton()
        _, idle = load_clip(CLIP_DIR / STAND_CLIP)
        p, q = idle.frames_at([1.0])
        self.np_, self.nq = p[0], q[0]
        wp, wq = self.skel.fk(self.np_, self.nq)
        self.nwp, self.nwq = wp, wq
        I = self.skel.index
        U = np.array([0.0, 1.0, 0.0])
        fwd = wp[I("LeftLeg")] - wp[I("RightLeg")]           # left minus right hip
        L = _unit(fwd * np.array([1, 0, 1.0]))
        F = np.cross(L, U)                                    # left x up = forward
        self.U, self.L, self.F = U, L, F
        # Forward and left in the hips' own frame (for the pelvis direction in any pose).
        self.hips_F = Q.rotate_inv(wq[I("Hips")], F)
        self.hips_L = Q.rotate_inv(wq[I("Hips")], L)
        self.foot_lat = {}
        self.palm = {}
        for s in SIDES:
            Bf = self._bone(f"{s}Foot", f"{s}ToeBase")
            self.foot_lat[s] = Q.rotate_inv(wq[I(f"{s}Foot")], _unit(np.cross(Bf, U)))   # the foot's right-pointing axis
            h = wp[I(f"{s}Hand")]
            across = _unit(wp[I(f"{s}HandIndex1")] - wp[I(f"{s}HandPinky1")])          # little finger to index: toward the thumb side
            Bh = self._bone(f"{s}Hand", f"{s}HandMiddle1")
            palm = _unit(np.cross(Bh, across) if s == "Left" else np.cross(across, Bh))
            if palm @ (wp[I("Spine1")] - h) < 0:                                        # the palm faces the body at neutral
                palm = -palm
            self.palm[s] = (palm, _unit(across - (across @ Bh) * Bh))
        self.hinge = hinge_axes(self)
        # Flexion of knee and elbow is measured from the straight limb, not from neutral (where they are bent a little).
        self.straight = {}
        for s in SIDES:
            for name, a, b, c in (("knee", "Leg", "Shin", "Foot"), ("elbow", "Arm", "ForeArm", "Hand")):
                u, v = self._bone(f"{s}{a}", f"{s}{b}"), self._bone(f"{s}{b}", f"{s}{c}")
                self.straight[f"{name}.{s}"] = float(np.degrees(np.arccos(np.clip(u @ v, -1, 1))))

    # ---- one joint, relative to neutral, in anatomical axes ------------------------------------
    def _rel_world(self, quat, chain, at):
        """Rotation of joint chain (local quats multiplied) relative to neutral, as a rotation in
        neutral world axes of joint `at` (the last of the chain)."""
        I = self.skel.index
        q = quat[..., I(chain[0]), :]
        n = self.nq[I(chain[0])]
        for j in chain[1:]:
            q = FQ.mul(q, quat[..., I(j), :])
            n = FQ.mul(n, self.nq[I(j)])
        rel = FQ.mul(FQ.inv(n), q)
        W = self.nwq[I(at)]
        return FQ.mul(FQ.mul(W, rel), FQ.inv(W))                  # the same rotation, in world axes at neutral

    def _bone(self, a, b):
        I = self.skel.index
        return _unit(self.nwp[I(b)] - self.nwp[I(a)])

    def measures(self, pos, quat, world=None):
        """All measures (degrees or metres) for poses pos (F, J, 3), quat (F, J, 4) in local form.
        world: (wp, wq) of the body joints if already known (e.g. from FastFK; one pose)."""
        pos, quat = np.asarray(pos, float), np.asarray(quat, float)
        if pos.ndim == 2:
            pos, quat = pos[None], quat[None]
            if world is not None:
                world = (world[0][None], world[1][None])
        I = self.skel.index
        F_, U, L = self.F, self.U, self.L
        out = {}
        deg = np.degrees
        for s in SIDES:
            out_dir = L if s == "Left" else -L                 # toward the outside of this side
            sgn = 1.0 if s == "Left" else -1.0
            # hip
            B = self._bone(f"{s}Leg", f"{s}Shin")
            tw, sw = _twist_swing(self._rel_world(quat, [f"{s}Leg"], f"{s}Leg"), B)
            out[f"hip_flexion.{s}"] = deg(sw @ _unit(FQ.cross(B, F_)))
            out[f"hip_abduction.{s}"] = deg(sw @ _unit(FQ.cross(B, out_dir)))
            out[f"hip_internal_rotation.{s}"] = deg(tw) * sgn * (1 if B[1] < 0 else -1)
            # knee
            B = self._bone(f"{s}Shin", f"{s}Foot")
            tw, sw = _twist_swing(self._rel_world(quat, [f"{s}Shin"], f"{s}Shin"), B)
            a = self.hinge[f"knee.{s}"]
            out[f"knee_flexion.{s}"] = deg(sw @ a) + self.straight[f"knee.{s}"]
            out[f"knee_sideways.{s}"] = deg(sw @ _unit(FQ.cross(B, a)))
            out[f"knee_rotation.{s}"] = deg(tw) * sgn * (1 if B[1] < 0 else -1)
            # ankle (foot bone points forward)
            B = self._bone(f"{s}Foot", f"{s}ToeBase")
            tw, sw = _twist_swing(self._rel_world(quat, [f"{s}Foot"], f"{s}Foot"), B)
            out[f"ankle_dorsiflexion.{s}"] = deg(sw @ _unit(FQ.cross(B, U)))
            out[f"ankle_sideways.{s}"] = deg(sw @ _unit(FQ.cross(B, out_dir)))
            out[f"ankle_twist.{s}"] = deg(tw) * sgn
            # shoulder (upper arm hangs down at neutral)
            B = self._bone(f"{s}Arm", f"{s}ForeArm")
            tw, sw = _twist_swing(self._rel_world(quat, [f"{s}Shoulder", f"{s}Arm"], f"{s}Arm"), B)
            out[f"shoulder_flexion.{s}"] = deg(sw @ _unit(FQ.cross(B, F_)))
            out[f"shoulder_abduction.{s}"] = deg(sw @ _unit(FQ.cross(B, out_dir)))
            out[f"shoulder_internal_rotation.{s}"] = deg(tw) * sgn * (1 if B[1] < 0 else -1)
            # elbow and forearm
            B = self._bone(f"{s}ForeArm", f"{s}Hand")
            tw_f, sw = _twist_swing(self._rel_world(quat, [f"{s}ForeArm"], f"{s}ForeArm"), B)
            a = self.hinge[f"elbow.{s}"]
            out[f"elbow_flexion.{s}"] = deg(sw @ a) + self.straight[f"elbow.{s}"]
            out[f"elbow_sideways.{s}"] = deg(sw @ _unit(FQ.cross(B, a)))
            # wrist (hand hangs down, palm toward the body)
            Bh = self._bone(f"{s}Hand", f"{s}HandMiddle1")
            tw_h, sw = _twist_swing(self._rel_world(quat, [f"{s}Hand"], f"{s}Hand"), Bh)
            palm, thumb = self.palm[s]
            out[f"wrist_flexion.{s}"] = deg(sw @ _unit(FQ.cross(Bh, palm)))          # toward the palm
            out[f"wrist_deviation.{s}"] = deg(sw @ _unit(FQ.cross(Bh, thumb)))       # toward the thumb
            out[f"forearm_pronation.{s}"] = deg(tw_f + tw_h) * sgn * (1 if B[1] < 0 else -1)
        # spine: chest relative to hips; neck: head relative to chest
        for name, chain, a, b in (("spine", ["Spine1", "Spine2", "Chest"], "Spine1", "Neck1"),
                                  ("neck", ["Neck1", "Neck2", "Head"], "Neck1", "HeadEnd")):
            B = self._bone(a, b)
            tw, sw = _twist_swing(self._rel_world(quat, chain, chain[-1]), B)
            out[f"{name}_flexion"] = deg(sw @ _unit(FQ.cross(B, F_)))
            out[f"{name}_lateral"] = deg(sw @ _unit(FQ.cross(B, L)))
            out[f"{name}_rotation"] = deg(tw)
        # world-space measures
        wp, wq = world if world is not None else self.skel.fk(pos, quat)
        hf = _unit(FQ.rotate(wq[:, I("Hips")], self.hips_F) * np.array([1, 0, 1.0]))
        hl = _unit(FQ.rotate(wq[:, I("Hips")], self.hips_L) * np.array([1, 0, 1.0]))
        for s in SIDES:
            lat = _unit(FQ.rotate(wq[:, I(f"{s}Foot")], self.foot_lat[s]) * np.array([1, 0, 1.0]))
            foot = _unit(FQ.cross(U, lat))                     # the foot's forward direction, also when it points down
            ang = np.degrees(np.arctan2((FQ.cross(hf, foot) * U).sum(-1), (hf * foot).sum(-1)))   # + = toward the left
            out[f"toe_out.{s}"] = ang if s == "Left" else -ang
        for j in ("Foot", "Shin"):
            out[f"{'ankles' if j == 'Foot' else 'knees'}_apart_m"] = ((wp[:, I(f'Left{j}')] - wp[:, I(f'Right{j}')]) * hl).sum(-1)
        gaps = []
        for a, b, r in CAPSULES.values():
            gaps.append(_seg_dist(wp[:, I(f"Left{a}")], wp[:, I(f"Left{b}")], wp[:, I(f"Right{a}")], wp[:, I(f"Right{b}")]) - 2 * r)
        out["legs_gap_m"] = np.min(gaps, axis=0)
        for s in SIDES:
            g = []
            for a, b, r in TORSO:
                g.append(_seg_dist(wp[:, I(f"{s}ForeArm")], wp[:, I(f"{s}Hand")], wp[:, I(a)], wp[:, I(b)]) - r - FOREARM_R)
            out[f"forearm_torso_gap_m.{s}"] = np.min(g, axis=0)
        return out

    # ---- limits -----------------------------------------------------------------------------------
    def limits(self, key):
        """Error limits of a measure: the clinical range, widened to everything the real recordings
        reach (plus 5 degrees): what a recorded person did is possible."""
        lo, hi = ANATOMY[key.split(".")[0]]
        r = self.real.get(key)
        if r:
            lo, hi = min(lo, r["range"][0] - 5), max(hi, r["range"][1] + 5)
        return round(lo, 1), round(hi, 1)

    @property
    def real(self):
        return real_ranges(self)

    def check(self, pos, quat, steps=None, fps=FPS, check_speed=True):
        """Problems in poses (F, J, ...). steps: [(label, start, end)] for reporting.
        Returns a dict: verdict, errors, warnings, worst values per measure."""
        m = self.measures(pos, quat)
        real = self.real
        n = len(next(iter(m.values())))
        errors, warnings = [], []

        def where(mask):
            idx = np.flatnonzero(mask)
            return [int(idx[0]), int(idx[-1])], int(len(idx))

        def label(f):
            if not steps:
                return None
            for lab, a, b in steps:
                if a <= f < b:
                    return lab
            return None

        for key, v in m.items():
            base, _, side = key.partition(".")
            if base in ANATOMY:
                lo, hi = self.limits(key)
                bad = (v < lo) | (v > hi)
                if bad.any():
                    k = int(np.argmax(np.where(bad, np.maximum(lo - v, v - hi), -np.inf)))
                    rng, cnt = where(bad)
                    errors.append({"measure": base, "side": side or None, "frames": rng, "count": cnt, "worst_frame": k,
                                   "worst_step": label(k), "worst_deg": round(float(v[k]), 1), "allowed_deg": [lo, hi],
                                   "real_recordings_deg": real.get(key, {}).get("range")})
                elif key in real:
                    rlo, rhi = real[key]["range"]
                    far = (v < rlo - 10) | (v > rhi + 10)
                    if far.any():
                        k = int(np.argmax(np.where(far, np.maximum(rlo - v, v - rhi), -np.inf)))
                        rng, cnt = where(far)
                        warnings.append({"measure": base, "side": side or None, "frames": rng, "count": cnt, "worst_frame": k,
                                         "worst_step": label(k), "worst_deg": round(float(v[k]), 1), "real_recordings_deg": [rlo, rhi],
                                         "note": "beyond what the real recordings reach by more than 10 degrees (they hold no reaching or picking)"})
        for key, lim in (("ankles_apart_m", SEPARATION_MIN_M), ("knees_apart_m", SEPARATION_MIN_M)):
            bad = m[key] < lim
            if bad.any():
                k = int(np.argmin(m[key]))
                rng, cnt = where(bad)
                errors.append({"measure": "legs_crossed", "side": key.split("_")[0], "frames": rng, "count": cnt, "worst_frame": k,
                               "worst_step": label(k), "worst_m": round(float(m[key][k]), 3),
                               "limit": f"the left {key.split('_')[0][:-1]} must not be more than {-SEPARATION_MIN_M} m right of the right one"})
        for key in ["legs_gap_m"] + [f"forearm_torso_gap_m.{s}" for s in SIDES]:
            bad = m[key] < -0.01
            if bad.any():
                k = int(np.argmin(m[key]))
                rng, cnt = where(bad)
                errors.append({"measure": key.split(".")[0].replace("_gap_m", "_pass_through_each_other"), "side": key.partition(".")[2] or None,
                               "frames": rng, "count": cnt, "worst_frame": k, "worst_step": label(k),
                               "overlap_m": round(float(-m[key][k]), 3)})
        if check_speed and n > 2:
            for key, v in m.items():
                if key not in real or not key.split(".")[0] in ANATOMY or real[key]["max_speed"] < 5:
                    continue                                     # never moves in real recordings: its size is checked above
                sp = np.abs(np.diff(v)) * fps
                lim = SPEED_FACTOR * real[key]["max_speed"]
                bad = sp > lim
                if bad.any():
                    k = int(np.argmax(sp))
                    rng, cnt = where(bad)
                    warnings.append({"measure": key.split(".")[0] + "_speed", "side": key.partition(".")[2] or None, "frames": rng,
                                     "count": cnt, "worst_frame": k, "worst_step": label(k), "worst_deg_per_s": round(float(sp[k]), 0),
                                     "limit_deg_per_s": round(float(lim), 0), "note": "faster than 1.5x the fastest real recording: a jerk or a flip"})
        errors.sort(key=lambda e: -e["count"])
        worst = {k: [round(float(v.min()), 1 if not k.endswith("_m") else 3), round(float(v.max()), 1 if not k.endswith("_m") else 3)]
                 for k, v in m.items()}
        return {"verdict": "ok" if not errors else "problems", "frames": n, "errors": errors, "warnings": warnings,
                "ranges_seen": worst}


def _seg_dist(p1, q1, p2, q2):
    """Distance between segments p1-q1 and p2-q2 (batched (..., 3))."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = (d1 * d1).sum(-1), (d2 * d2).sum(-1), (d2 * r).sum(-1)
    c, b = (d1 * r).sum(-1), (d1 * d2).sum(-1)
    den = np.maximum(a * e - b * b, 1e-12)
    s = np.clip((b * f - c * e) / den, 0, 1)
    t = np.clip((b * s + f) / np.maximum(e, 1e-12), 0, 1)
    s = np.clip((b * t - c) / np.maximum(a, 1e-12), 0, 1)
    return np.linalg.norm(p1 + d1 * s[..., None] - p2 - d2 * t[..., None], axis=-1)


def hinge_axes(bc: BodyCheck):
    """The knee's and the elbow's hinge axis (neutral world axes), from the real recordings: the main
    direction of their rotation away from neutral. The recorded knees and elbows bend about one
    axis only; at neutral it is not the body's side axis (the feet turn out about 20 degrees)."""
    path = CACHE / "hinge_axes.json"
    if path.exists():
        return {k: np.array(v) for k, v in json.loads(path.read_text()).items()}
    I = bc.skel.index
    acc = {}
    for p in all_clip_paths():
        _, clip = load_clip(p)
        quat = clip.quat[::4]
        for s in SIDES:
            for name, j, child, expect in (("knee", f"{s}Shin", f"{s}Foot", -bc.F), ("elbow", f"{s}ForeArm", f"{s}Hand", bc.F)):
                B = bc._bone(j, child)
                _, sw = _twist_swing(bc._rel_world(quat, [j], j), B)
                acc.setdefault(f"{name}.{s}", ([], np.cross(B, expect)))[0].append(sw[np.linalg.norm(sw, axis=1) > np.radians(20)])
    out = {}
    for k, (vs, expect) in acc.items():
        v = np.concatenate(vs)
        _, _, vt = np.linalg.svd(v, full_matrices=False)
        a = vt[0] if vt[0] @ expect > 0 else -vt[0]
        out[k] = a.tolist()
    CACHE.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    return {k: np.array(v) for k, v in out.items()}


def real_ranges(bc: BodyCheck):
    """Range (0.1-99.9 percentile) and fastest change of every measure over the real recordings, cached."""
    path = CACHE / "real_ranges.json"
    if path.exists():
        return json.loads(path.read_text())
    acc = {}
    for p in all_clip_paths():
        _, clip = load_clip(p)
        step = max(1, int(round(clip.fps / FPS)))
        pos, quat = clip.pos[::step], clip.quat[::step]
        m = bc.measures(pos, quat)
        for k, v in m.items():
            a = acc.setdefault(k, {"values": [], "speed": []})
            a["values"].append(v)
            a["speed"].append(np.abs(np.diff(v)) * FPS)
    out = {}
    for k, a in acc.items():
        v = np.concatenate(a["values"])
        sp = np.concatenate(a["speed"])
        out[k] = {"range": [round(float(np.percentile(v, 0.1)), 2), round(float(np.percentile(v, 99.9)), 2)],
                  "max_speed": round(float(np.percentile(sp, 99.9)), 1)}
    CACHE.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    return out


@lru_cache(maxsize=1)
def default():
    return BodyCheck()
