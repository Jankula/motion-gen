"""Pose tool: a whole-body pose from what the agent asks for.

The agent describes a pose in body terms: where the person stands and faces, where each foot
is (optional: a step forward, a turned foot), where a hand goes (palm centre, which way the palm
faces, which way the fingers point, or a grasp from the grasp tool), and optionally torso, head
and joint angles. The solver finds the rest, changing the standing pose as little as needed:

- the hips (position and rotation), the spine and the collarbones by least squares;
- arms and legs exactly, with the hinge IK (ik.py): knees and elbows bend only as real ones do,
  knees point over the toes, elbows down and out unless the agent sets a swivel;
- costs: the hand short of its target; any joint beyond its allowed range (bodycheck.py); the
  body (capsules around the bones) closer to furniture than its radius; the centre of mass
  more than 6 cm from the middle of the feet; and small costs for moving away from the base
  pose or from the agent's torso angles.

Angles the agent sets (joint_angles) use the same names and signs as the body check reports.
"""

import numpy as np
from scipy.optimize import least_squares

from brickenv import quat as Q

from . import fastq as FQ
from brickenv.motionbricks_cpu import face_pose
from brickenv.pose_solver import CAPSULE_MARGIN, CAPSULES, FACE_RADIUS, HAND_CAPSULE, MASS, FastFK

from .bodycheck import ANATOMY, SIDES, _twist_swing, _unit
from .bodycheck import default as body_check
from .ik import elbow_pole, knee_pole, limb

SPINE = ("Spine1", "Spine2", "Chest")
NECK = ("Neck1", "Neck2", "Head")
# measures the solver keeps inside their limits (costs per 5 degrees beyond)
GUARDED = ("hip_flexion", "hip_abduction", "hip_internal_rotation", "knee_flexion", "ankle_dorsiflexion", "ankle_sideways",
           "ankle_twist", "spine_flexion", "spine_lateral", "spine_rotation", "shoulder_flexion", "shoulder_abduction",
           "shoulder_internal_rotation", "elbow_flexion", "forearm_pronation", "wrist_flexion", "wrist_deviation", "toe_out")
# a softer limit inside the allowed range, for a pose to look easy, not strained
COMFORT = {"wrist_flexion": (-50, 55), "wrist_deviation": (-20, 20), "forearm_pronation": (-80, 80),
           "spine_rotation": (-30, 30), "spine_lateral": (-20, 20), "toe_out": (-20, 45), "hip_internal_rotation": (-30, 30)}


class AngleSetter:
    """Set anatomical angles (same definitions as bodycheck.measures) on local joint rotations."""

    def __init__(self):
        self.bc = body_check()
        bc, I = self.bc, self.bc.skel.index
        F, L, U = bc.F, bc.L, bc.U
        self.defs = {}
        for s in SIDES:
            out = L if s == "Left" else -L
            sgn = 1.0 if s == "Left" else -1.0
            B = bc._bone(f"{s}Leg", f"{s}Shin")
            self.defs[f"hip.{s}"] = ([f"{s}Leg"], B, {"hip_flexion": FQ.cross(B, F), "hip_abduction": FQ.cross(B, out)},
                                    ("hip_internal_rotation", sgn * (1 if B[1] < 0 else -1)))
            B = bc._bone(f"{s}Arm", f"{s}ForeArm")
            self.defs[f"shoulder.{s}"] = ([f"{s}Arm"], B, {"shoulder_flexion": FQ.cross(B, F), "shoulder_abduction": FQ.cross(B, out)},
                                         ("shoulder_internal_rotation", sgn * (1 if B[1] < 0 else -1)))
            Bh = bc._bone(f"{s}Hand", f"{s}HandMiddle1")
            palm, thumb = bc.palm[s]
            self.defs[f"wrist.{s}"] = ([f"{s}Hand"], Bh, {"wrist_flexion": FQ.cross(Bh, palm), "wrist_deviation": FQ.cross(Bh, thumb)},
                                      ("forearm_pronation", sgn * (1 if bc._bone(f"{s}ForeArm", f"{s}Hand")[1] < 0 else -1)))
            B = bc._bone(f"{s}Foot", f"{s}ToeBase")
            self.defs[f"ankle.{s}"] = ([f"{s}Foot"], B, {"ankle_dorsiflexion": FQ.cross(B, U), "ankle_sideways": FQ.cross(B, out)},
                                      ("ankle_twist", sgn))
            self.defs[f"knee.{s}"] = ([f"{s}Shin"], None, {"knee_flexion": None}, (None, 0))
            self.defs[f"elbow.{s}"] = ([f"{s}ForeArm"], None, {"elbow_flexion": None}, (None, 0))
        B = bc._bone("Spine1", "Neck1")
        self.defs["spine"] = (list(SPINE), B, {"spine_flexion": FQ.cross(B, F), "spine_lateral": FQ.cross(B, L)}, ("spine_rotation", 1.0))
        B = bc._bone("Neck1", "HeadEnd")
        self.defs["neck"] = (list(NECK), B, {"neck_flexion": FQ.cross(B, F), "neck_lateral": FQ.cross(B, L)}, ("neck_rotation", 1.0))

    def group_of(self, measure, side=None):
        for g, (_, _, comps, (tw_name, _)) in self.defs.items():
            if (measure in comps or measure == tw_name) and (side is None or g.endswith(side) or "." not in g):
                return g
        return None

    def set(self, quat, group, values, keep_others=True):
        """values: {measure: degrees} for one group (e.g. "hip.Left": {"hip_flexion": 30}). Components not
        given keep their present value when keep_others, else go to 0 (neutral)."""
        bc, I = self.bc, self.bc.skel.index
        joints, B, comps, (tw_name, tw_sgn) = self.defs[group]
        if B is None:                                             # knee or elbow: a hinge
            side, which = group.split(".")[1], ("leg" if group.startswith("knee") else "arm")
            flex = values.get("knee_flexion", values.get("elbow_flexion"))
            if flex is not None:
                quat[I(joints[0])] = limb(side, which).q_mid(float(flex))
            return quat
        cur = {}
        if keep_others:
            tw, sw = _twist_swing(bc._rel_world(quat, joints, joints[-1]), B)
            for k, a in comps.items():
                cur[k] = np.degrees(sw @ _unit(a))
            cur[tw_name] = np.degrees(tw) * tw_sgn
        cur.update(values)
        swing = sum(np.radians(cur.get(k, 0.0)) * _unit(a) for k, a in comps.items())
        q_sw = Q.from_axis_angle(_unit(swing), np.linalg.norm(swing)) if np.linalg.norm(swing) > 1e-9 else Q.IDENTITY.copy()
        q_tw = Q.from_axis_angle(B, np.radians(cur.get(tw_name, 0.0)) * tw_sgn)
        R = FQ.mul(q_sw, q_tw)                                     # world axes at neutral (of the last joint of the chain)
        W = bc.nwq[I(joints[-1])]
        rel = FQ.mul(FQ.mul(FQ.inv(W), R), W)
        if len(joints) == 1:
            quat[I(joints[0])] = FQ.mul(bc.nq[I(joints[0])], rel)
        else:                                                     # spread over the chain: each joint a third
            v = _log1(rel) / len(joints)
            part = Q.from_axis_angle(_unit(v), np.linalg.norm(v)) if np.linalg.norm(v) > 1e-12 else Q.IDENTITY.copy()
            for j in joints:
                quat[I(j)] = FQ.mul(bc.nq[I(j)], part)
        return quat


def _log1(q):
    q = q if q[3] >= 0 else -q
    s = np.linalg.norm(q[:3])
    return q[:3] / s * 2 * np.arctan2(s, q[3]) if s > 1e-12 else 2 * q[:3]


class PoseTool:
    def __init__(self, hands, body):
        self.bc = body_check()
        self.skel = self.bc.skel
        self.fk = FastFK(self.skel)
        self.hands, self.body = hands, body
        self.angles = AngleSetter()
        wp, wq = self.skel.fk(self.skel.ref_pos, np.tile(Q.IDENTITY, (self.skel.num_joints, 1)))
        I = self.skel.index
        eyes = (wp[I("LeftEye")] + wp[I("RightEye")]) / 2
        self.face_local = FQ.rotate(FQ.inv(wq[I("Head")]), eyes - wp[I("Head")])

    # ---- where the hand joint goes for a palm target -----------------------------------------------
    def hand_transform(self, side, palm_centre, palm_dir, finger_dir):
        """World rotation and surface-hand-joint position that put the palm where asked."""
        fr = self.hands.frames[side]
        a = np.stack([fr.fingers, fr.palm, FQ.cross(fr.fingers, fr.palm)], 1)
        f = _unit(np.asarray(finger_dir, float))
        n = np.asarray(palm_dir, float)
        n = _unit(n - (n @ f) * f)
        b = np.stack([f, n, FQ.cross(f, n)], 1)
        rot = Q.from_matrix(b @ a.T)
        return rot, np.asarray(palm_centre, float) - FQ.rotate(rot, fr.centre)

    # ---- the base pose and the feet ------------------------------------------------------------------
    def base_pose(self, req, current, standing):
        base = req.get("base", "current")
        if isinstance(base, dict):
            pos, quat = np.array(base["pos"]), np.array(base["quat"])
        elif base == "standing" or (base == "current" and req.get("stance")):
            pos, quat = standing[0].copy(), standing[1].copy()
        else:
            pos, quat = current[0].copy(), current[1].copy()
        st = req.get("stance")
        if st:
            pos, quat = face_pose(pos, quat, np.asarray(st["hips_xz"], float), np.radians(st["facing_deg"]))
        return pos, quat

    def feet_targets(self, pos, quat, req):
        """Ankle positions and foot rotations: those of the base pose, moved by the agent's foot requests."""
        I = self.skel.index
        wp, wq = self.skel.fk(pos, quat)
        hips_f = _unit(FQ.rotate(wq[0], self.bc.hips_F) * np.array([1, 0, 1.0]))
        hips_l = FQ.cross([0.0, 1.0, 0.0], hips_f)
        feet = {}
        for s in SIDES:
            A, R = wp[I(f"{s}Foot")].copy(), wq[I(f"{s}Foot")].copy()
            f = (req.get("feet") or {}).get(s)
            if f:
                if "xz" in f:
                    A[[0, 2]] = f["xz"]
                A += f.get("forward", 0.0) * hips_f + f.get("left", 0.0) * hips_l
                A[1] += f.get("lift", 0.0)
                if f.get("turn_deg"):
                    R = FQ.mul(Q.from_axis_angle(np.array([0.0, 1.0, 0.0]), np.radians(f["turn_deg"])), R)
                if f.get("toe_down_deg"):
                    lat = FQ.rotate(R, self.bc.foot_lat[s])
                    R = FQ.mul(Q.from_axis_angle(_unit(lat), np.radians(f["toe_down_deg"])), R)
            feet[s] = (A, R)
        return feet

    # ---- building a pose from the solver's variables -------------------------------------------------
    def build(self, x, base, targets, feet, req):
        sk, I = self.skel, self.skel.index
        pos, quat = base[0].copy(), base[1].copy()
        pos[0] = pos[0] + x[0:3]
        quat[0] = FQ.mul(Q.from_axis_angle(_unit(x[3:6]), np.linalg.norm(x[3:6])), quat[0])
        spine = {"spine_flexion": np.degrees(x[6]), "spine_lateral": np.degrees(x[7]), "spine_rotation": np.degrees(x[8])}
        self.angles.set(quat, "spine", spine, keep_others=False)
        k = 9
        extra = {}
        wp, wq = self.fk(pos, quat)
        for t in targets:
            s = t["side"]
            sh = I(f"{s}Shoulder")
            quat[sh] = FQ.mul(base[1][sh], Q.from_axis_angle(_unit(x[k:k + 3]), np.linalg.norm(x[k:k + 3])))
            swivel = np.degrees(x[k + 3]) + t.get("elbow_swivel_deg", 0.0)
            k += 4
            wp, wq = self.fk(pos, quat)
            W = t["wrist"] - t.get("mesh_offset", 0.0)
            pole = elbow_pole(wq[I("Chest")], s, swivel, W - wp[I(f"{s}Arm")])
            short, flex = limb(s, "arm").solve(pos, quat, W, pole, end_rot=t["rot"], wp=wp, wq=wq)
            extra[s] = {"shortfall": short, "elbow_flexion": flex}
        # explicit angles of the free limbs and the head (the agent's joint_angles)
        for g, vals in (req.get("_groups") or {}).items():
            if g in ("spine",):
                continue
            self.angles.set(quat, g, vals)
        wp, wq = self.fk(pos, quat)
        leg_short = []
        free = req.get("_free_legs", ())
        for s in SIDES:
            if s in free:
                leg_short.append(0.0)
                continue
            A, R = feet[s]
            sh_, _ = limb(s, "leg").solve(pos, quat, A, knee_pole(R, s), end_rot=R, wp=wp, wq=wq)
            wp, wq = self.fk(pos, quat)
            leg_short.append(sh_)
        look = req.get("look_at")
        if look is not None:
            self.look_at(pos, quat, np.asarray(look, float))
        return pos, quat, extra, leg_short

    def look_at(self, pos, quat, point):
        """Turn the neck (within its limits) so the head faces `point`."""
        I = self.skel.index
        wp, wq = self.skel.fk(pos, quat)
        head = wp[I("Head")]
        d = _unit(point - head)
        fwd = _unit(FQ.rotate(wq[I("Head")], Q.rotate_inv(self.bc.nwq[I("Head")], self.bc.F)))
        # yaw and pitch needed, in the chest's frame: use the neck angles
        cf = _unit(FQ.rotate(wq[I("Chest")], Q.rotate_inv(self.bc.nwq[I("Chest")], self.bc.F)))
        cl = _unit(FQ.rotate(wq[I("Chest")], Q.rotate_inv(self.bc.nwq[I("Chest")], self.bc.L)))
        cu = FQ.cross(cf, cl)
        yaw = np.degrees(np.arctan2(d @ cl, d @ cf))
        pitch = np.degrees(np.arcsin(np.clip(-(d @ cu), -1, 1)))
        lim = self.bc.limits
        rot = float(np.clip(yaw, *lim("neck_rotation")))
        flex = float(np.clip(pitch, *lim("neck_flexion")))
        self.angles.set(quat, "neck", {"neck_rotation": rot, "neck_flexion": flex, "neck_lateral": 0.0})
        del fwd

    # ---- capsules, balance --------------------------------------------------------------------------
    def capsule_points(self, wp, wq):
        I = self.skel.index
        pts, rad = [], []
        h = I("Head")
        pts.append((wp[h] + FQ.rotate(wq[h], self.face_local))[None]); rad.append([FACE_RADIUS])
        for a, b, r, n in CAPSULES + [HAND_CAPSULE]:
            for s in SIDES:
                ja, jb = I(a.format(s=s)), I(b.format(s=s))
                t = np.linspace(0, 1, n)[:, None]
                pts.append(wp[ja] + t * (wp[jb] - wp[ja])); rad.append([r] * n)
                if "{s}" not in a:
                    break
        return np.concatenate(pts), np.concatenate(rad) + CAPSULE_MARGIN

    def com(self, wp):
        I = self.skel.index
        tot, acc = 0.0, np.zeros(3)
        for n, m in MASS.items():
            for s in (SIDES if "{s}" in n else ("",)):
                acc += m * wp[I(n.format(s=s))]
                tot += m
        return acc / tot

    # ---- the solve -----------------------------------------------------------------------------------
    def solve(self, req, current, standing, obstacles=None, max_nfev=120):
        """req: the agent's pose request (see TOOLS.md). current/standing: (pos, quat).
        Returns (pos, quat, report)."""
        sk, I = self.skel, self.skel.index
        base = self.base_pose(req, current, standing)
        # explicit joint angles: torso/head go into the solver's targets, limbs are set directly
        groups, torso_goal = {}, {}
        for name, val in (req.get("joint_angles") or {}).items():
            measure, _, side = name.partition(".")
            g = self.angles.group_of(measure, side or None)
            if g is None:
                raise ValueError(f"unknown joint angle '{name}'")
            if g == "spine":
                torso_goal[measure] = float(val)
            else:
                groups.setdefault(g, {})[measure] = float(val)
        free_legs = tuple(s for s in SIDES if f"hip.{s}" in groups or f"knee.{s}" in groups)
        req = {**req, "_groups": groups, "_free_legs": free_legs}
        if groups:
            for g, vals in groups.items():
                self.angles.set(base[1], g, vals)
        feet = self.feet_targets(*base, req)
        targets = []
        for s, h in (req.get("hands") or {}).items():
            if not isinstance(h, dict) or "palm_centre" not in h:
                continue
            rot, W = self.hand_transform(s, h["palm_centre"], h["palm_facing"], h["fingers_pointing"])
            targets.append({"side": s, "rot": rot, "wrist": W, "elbow_swivel_deg": float(h.get("elbow_swivel_deg", 0.0)),
                            "palm_centre": np.asarray(h["palm_centre"], float)})
        sides = {t["side"] for t in targets}
        wp0, _ = self.fk(*base)
        support = np.mean([wp0[I(f"{s}{j}")] for s in SIDES for j in ("Foot", "ToeBase")], axis=0)
        support[[0, 2]] = np.mean([feet[s][0][[0, 2]] for s in SIDES], axis=0)
        n = 9 + 4 * len(targets)
        mb0 = self.bc.measures(*base)
        base_spine = [np.radians(float(mb0[nm][0])) for nm in ("spine_flexion", "spine_lateral", "spine_rotation")]
        lim = {k: self.bc.limits(k) for k in self.bc.real if k.split(".")[0] in ANATOMY}
        lim.update({k: ANATOMY[k] for k in ANATOMY if k not in lim})
        no_x = req.get("hips_fixed", False)

        def residuals(x):
            pos, quat, extra, leg_short = self.build(x, base, targets, feet, req)
            wp, wq = self.fk(pos, quat)
            r = []
            for s, e in extra.items():
                r.append(e["shortfall"] * 100.0)
            r += [ls * 100.0 for ls in leg_short]
            m = self.bc.measures(pos, quat, world=(wp, wq))
            for key, v in m.items():
                base_name = key.split(".")[0]
                if base_name not in GUARDED:
                    continue
                lo, hi = lim.get(key, ANATOMY[base_name])
                c_lo, c_hi = COMFORT.get(base_name, (lo, hi))
                val = float(v[0])
                r.append(max(0.0, lo - val, val - hi) / 5.0)
                r.append(max(0.0, c_lo - val, val - c_hi) / 25.0)
            if obstacles is not None:
                p, rad = self.capsule_points(wp, wq)
                d = obstacles.distance(p)
                r += list(np.maximum(0.0, rad - np.minimum(d, 1.0)) * 100.0)
            com = self.com(wp)
            r.append(max(0.0, np.linalg.norm((com - support)[[0, 2]]) - 0.06) * 100.0)
            r += list(x[0:3] * (30.0 if no_x else 3.0)) + list(x[3:6] * 1.0)
            for j, nm in enumerate(("spine_flexion", "spine_lateral", "spine_rotation")):
                goal = torso_goal.get(nm)
                r.append((np.degrees(x[6 + j]) - goal) / 3.0 if goal is not None else (x[6 + j] - base_spine[j]) * 0.6)
            k = 9
            for _ in targets:
                r += list(x[k:k + 3] * 1.0) + [x[k + 3] * 0.4]
                k += 4
            return np.array(r)

        x0 = np.zeros(n)
        mb = self.bc.measures(*base)
        for j, nm in enumerate(("spine_flexion", "spine_lateral", "spine_rotation")):
            x0[6 + j] = np.radians(torso_goal.get(nm, float(mb[nm][0])))
        x0[np.abs(x0) < 1e-9] = 0.0           # values like 1e-16 make scipy's finite differences give a zero gradient
        # the surface model's hand lies 1-2 cm off the skeleton's: aim the skeleton that much the other way
        for attempt in range(2):
            sol = least_squares(residuals, x0, method="trf", diff_step=1e-3, max_nfev=max_nfev if attempt == 0 else 25,
                                x_scale=0.1, ftol=1e-4, xtol=1e-4)                  # the second only corrects the surface-hand offset
            pos, quat, extra, leg_short = self.build(sol.x, base, targets, feet, req)
            if not targets:
                break
            mj = self.body.joints(pos[None], quat[None])[0]
            wp, _ = self.fk(pos, quat)
            worst = 0.0
            for t in targets:
                h = I(f"{t['side']}Hand")
                off = mj[h] - wp[h]                                  # surface hand minus skeleton hand, in this pose
                worst = max(worst, float(np.linalg.norm(off - t.get("mesh_offset", 0.0))))
                t["mesh_offset"] = off
            if worst < 0.003:
                break
            x0 = sol.x
        pos, quat, extra, leg_short = self.build(sol.x, base, targets, feet, req)
        wp, wq = self.fk(pos, quat)
        mj = self.body.joints(pos[None], quat[None])[0]
        rep = {"hands": {}, "feet_shortfall_cm": [round(v * 100, 2) for v in leg_short]}
        for t in targets:
            s = t["side"]
            c, nrm, fdir = self.hands.palm_world(pos, quat, s)
            rep["hands"][s] = {"palm_centre_error_cm": round(float(np.linalg.norm(c - t["palm_centre"])) * 100, 2),
                               "arm_shortfall_cm": round(extra[s]["shortfall"] * 100, 2),
                               "elbow_flexion_deg": round(extra[s]["elbow_flexion"], 1)}
        com = self.com(wp)
        rep["balance_cm"] = round(float(np.linalg.norm((com - support)[[0, 2]])) * 100, 1)
        rep["hips_moved_cm"] = np.round(sol.x[0:3] * 100, 1).tolist()
        rep["hips_height_m"] = round(float(wp[0, 1]), 3)
        if obstacles is not None:
            p, rad = self.capsule_points(wp, wq)
            rep["smallest_capsule_clearance_cm"] = round(float((obstacles.distance(p) - rad).min() * 100), 1)
        rep["solver_evaluations"] = int(sol.nfev)
        return pos, quat, rep
