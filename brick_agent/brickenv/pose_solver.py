"""Key poses: a whole-body pose that puts a hand at a given place, from a standing pose.

MotionBricks needs the pose at the end of each step, and its recordings contain no reaching
or picking. We start from a recorded standing pose and change it as little as needed:

- the reaching **arm** is solved exactly: the elbow lies on a circle around the shoulder-wrist
  line (its position on the circle, the "swivel", is free), the hand gets exactly the wanted
  orientation, and half of the forearm-hand twist is moved into the forearm, as the forearm
  does when it turns the hand;
- the **hips** (position and rotation), the **three spine joints** and the **collarbone** are
  found by least squares, with the costs below;
- the **legs** keep both feet where they stand (two-bone solution for hip and knee).

Costs (each a residual, roughly in centimetres of hand error):
  the wrist cannot reach the target; the wrist bent past 50 degrees; the body (capsules around
  the bones) closer to furniture than its radius; the centre of mass more than 6 cm from the
  middle of the feet; a foot out of reach of its leg; and small costs for moving the hips,
  bending the spine and lifting the elbow, so the pose stays close to the recording.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from . import quat as Q
from .floor_plan import sample_surface
from .soma_skeleton import Skeleton

SPINE = ("Spine1", "Spine2", "Chest")
CAPSULES = [  # joint a, joint b (or None), radius, samples
    ("Hips", "Spine1", 0.12, 2), ("Spine1", "Spine2", 0.12, 2), ("Spine2", "Chest", 0.13, 2), ("Chest", "Neck1", 0.11, 2),
    ("Head", "HeadEnd", 0.10, 3),          # the skull; the face in front of it is FACE_SPHERE (M03)
    ("{s}Arm", "{s}ForeArm", 0.05, 3), ("{s}ForeArm", "{s}Hand", 0.04, 3),
    ("{s}Leg", "{s}Shin", 0.07, 3), ("{s}Shin", "{s}Foot", 0.05, 3),
]
HAND_CAPSULE = ("{s}Hand", "{s}HandMiddleEnd", 0.025, 3)      # both hands (M03: the free hand too)
FACE_RADIUS = 0.06                     # a sphere around the middle of the eyes (the eyes are not in FastFK)
CAPSULE_MARGIN = 0.015                 # added to every radius: the surface lies 1-2 cm off the skeleton (M03)
# Approximate segment masses (share of body mass) for the centre of mass.
MASS = {"Hips": 0.14, "Spine1": 0.1, "Spine2": 0.1, "Chest": 0.16, "Head": 0.08,
        "{s}Arm": 0.028, "{s}ForeArm": 0.016, "{s}Hand": 0.006, "{s}Leg": 0.10, "{s}Shin": 0.046, "{s}Foot": 0.015}


@dataclass
class HandTarget:
    side: str
    palm_centre: np.ndarray     # world
    palm_dir: np.ndarray        # world, out of the palm
    finger_dir: np.ndarray      # world, wrist to finger tips


@dataclass
class SolvedPose:
    pos: np.ndarray
    quat: np.ndarray
    report: dict = field(default_factory=dict)


class Obstacles:
    """Furniture surfaces as points, for clearance of the body capsules."""

    def __init__(self, parts, spacing=0.02, seed=0, carve=()):
        """parts: list of (vertices, faces); carve: [(centre, radius)] places left free (where a
        hand takes hold of something, such as a door handle)."""
        rng = np.random.default_rng(seed)
        pts = [sample_surface(v, f, spacing, rng) for v, f in parts if len(f)]
        self.points = np.concatenate(pts) if pts else np.zeros((0, 3))
        for c, r in carve:
            self.points = self.points[np.linalg.norm(self.points - np.asarray(c), axis=1) > r]
        self.tree = cKDTree(self.points)

    def distance(self, p):
        return self.tree.query(p, distance_upper_bound=0.5)[0]


def _two_bone(H, K, A, T, reach=0.999):
    """Knee/elbow and end positions reaching T from H, keeping the bend plane of K. Returns (K', A', shortfall)."""
    l1, l2 = np.linalg.norm(K - H), np.linalg.norm(A - K)
    v = T - H
    d = np.linalg.norm(v)
    d_ok = float(np.clip(d, abs(l1 - l2) + 1e-4, (l1 + l2) * reach))
    u = v / max(d, 1e-9)
    bend = (K - H) - ((K - H) @ u) * u
    n = np.linalg.norm(bend)
    bend = bend / n if n > 1e-6 else np.cross(u, [0.0, 1.0, 0.0]) / max(np.linalg.norm(np.cross(u, [0.0, 1.0, 0.0])), 1e-9)
    a = (l1 ** 2 + d_ok ** 2 - l2 ** 2) / (2 * d_ok)
    h = np.sqrt(max(l1 ** 2 - a ** 2, 0.0))
    return H + a * u + h * bend, H + d_ok * u, max(d - d_ok, 0.0)


def _rot_between(a, b):
    a = a / np.linalg.norm(a)
    b = b / np.linalg.norm(b)
    c = np.cross(a, b)
    w = 1.0 + a @ b
    if w < 1e-8:
        perp = np.cross(a, [1.0, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1.0, 0])
        return Q.from_axis_angle(perp / np.linalg.norm(perp), np.pi)
    q = np.array([*c, w])
    return q / np.linalg.norm(q)


def _swing_twist(q, axis):
    """Split q into swing * twist, twist about `axis` (unit)."""
    p = (q[:3] @ axis) * axis
    tw = np.array([*p, q[3]])
    n = np.linalg.norm(tw)
    tw = tw / n if n > 1e-9 else Q.IDENTITY.copy()
    return Q.mul(q, Q.inv(tw)), tw


def _set_world_rot(skel, quat, wq, j, rot_world):
    """Give joint j the world rotation rot_world (its parent's world rotation from wq)."""
    quat[j] = Q.mul(Q.inv(wq[skel.parents[j]]), rot_world)


class PoseSolver:
    def __init__(self, skel: Skeleton, hands, obstacles: Obstacles | None = None):
        self.skel, self.hands, self.obstacles = skel, hands, obstacles
        self.fk = FastFK(skel)
        # The middle of the eyes in the head joint's frame (from the full skeleton, once).
        wp, wq = skel.fk(skel.ref_pos, np.tile(Q.IDENTITY, (skel.num_joints, 1)))
        I = skel.index
        eyes = (wp[I("LeftEye")] + wp[I("RightEye")]) / 2
        self.face_local = Q.rotate(Q.inv(wq[I("Head")]), eyes - wp[I("Head")])

    def hand_transform(self, t: HandTarget):
        """World rotation and position of the hand joint that put the palm where t says (the surface
        model's hand joint; the skeleton's lies 1-2 cm away, see pin_hands_to_mesh)."""
        fr = self.hands.frames[t.side]
        a = np.stack([fr.fingers, fr.palm, np.cross(fr.fingers, fr.palm)], 1)
        f = t.finger_dir / np.linalg.norm(t.finger_dir)
        n = t.palm_dir - (t.palm_dir @ f) * f
        n /= np.linalg.norm(n)
        b = np.stack([f, n, np.cross(f, n)], 1)
        R = b @ a.T
        rot = Q.from_matrix(R)
        return rot, t.palm_centre - Q.rotate(rot, fr.centre)

    def _build(self, x, base, targets, feet):
        sk = self.skel
        I = sk.index
        pos, quat = base[0].copy(), base[1].copy()
        k = 0
        pos[0] = pos[0] + x[0:3]
        quat[0] = Q.mul(Q.from_axis_angle(_unit(x[3:6]), np.linalg.norm(x[3:6])), quat[0])
        k = 6
        for n in SPINE:
            quat[I(n)] = Q.mul(quat[I(n)], Q.from_axis_angle(_unit(x[k:k + 3]), np.linalg.norm(x[k:k + 3])))
            k += 3
        extra = {}
        for t in targets:
            s = t.side
            sh = I(f"{s}Shoulder")
            quat[sh] = Q.mul(quat[sh], Q.from_axis_angle(_unit(x[k:k + 3]), np.linalg.norm(x[k:k + 3])))
            swivel = x[k + 3]
            k += 4
            rot_h, W = self.hand_transform(t)
            short = solve_arm(self.fk, sk, pos, quat, s, rot_h, W, swivel=swivel)
            extra[s] = {"shortfall": short, "wrist_deg": float(np.degrees(Q.angle_between(quat[I(f"{s}Hand")], Q.IDENTITY)))}
        # Legs: keep the feet where they were.
        wp, wq = self.fk(pos, quat)
        leg_short = []
        for s in ("Left", "Right"):
            hip, knee, ankle = I(f"{s}Leg"), I(f"{s}Shin"), I(f"{s}Foot")
            K, A, short = _two_bone(wp[hip], wp[knee], wp[ankle], feet[s][0])
            r1 = _rot_between(wp[knee] - wp[hip], K - wp[hip])
            _set_world_rot(sk, quat, wq, hip, Q.mul(r1, wq[hip]))
            wp, wq = self.fk(pos, quat)
            r2 = _rot_between(wp[ankle] - wp[knee], A - K)
            _set_world_rot(sk, quat, wq, knee, Q.mul(r2, wq[knee]))
            wp, wq = self.fk(pos, quat)
            _set_world_rot(sk, quat, wq, ankle, feet[s][1])
            wp, wq = self.fk(pos, quat)
            leg_short.append(short)
        return pos, quat, extra, leg_short

    def _capsule_points(self, wp, sides_reaching, wq=None):
        I = self.skel.index
        pts, rad = [], []
        if wq is not None:
            h = I("Head")
            pts.append((wp[h] + Q.rotate(wq[h], self.face_local))[None]); rad.append([FACE_RADIUS])
        for a, b, r, n in CAPSULES + [HAND_CAPSULE]:
            for s in ("Left", "Right"):
                ja = I(a.format(s=s))
                pa = wp[ja] if b is None else None
                if b is None:
                    pts.append(pa[None] + np.array([0.0, 0.06, 0.0])); rad.append([r])
                    if "{s}" not in a:
                        break
                    continue
                pb = wp[I(b.format(s=s))]
                t = np.linspace(0, 1, n)[:, None]
                pts.append(wp[ja] + t * (pb - wp[ja])); rad.append([r] * n)
                if "{s}" not in a:
                    break
        return np.concatenate(pts), np.concatenate(rad) + CAPSULE_MARGIN

    def _com(self, wp):
        I = self.skel.index
        tot, acc = 0.0, np.zeros(3)
        for n, m in MASS.items():
            for s in (("Left", "Right") if "{s}" in n else ("",)):
                acc += m * wp[I(n.format(s=s))]
                tot += m
        return acc / tot

    def solve(self, base, targets, max_nfev=200):
        """base: (pos, quat) standing pose in the world; targets: list of HandTarget. Returns SolvedPose."""
        sk = self.skel
        wp0, wq0 = sk.fk(*base)
        feet = {s: (wp0[sk.index(f"{s}Foot")], wq0[sk.index(f"{s}Foot")]) for s in ("Left", "Right")}
        support = (wp0[sk.index("LeftFoot")] + wp0[sk.index("RightFoot")] + wp0[sk.index("LeftToeBase")] + wp0[sk.index("RightToeBase")]) / 4
        n = 6 + 3 * len(SPINE) + 4 * len(targets)
        sides = {t.side for t in targets}

        def residuals(x):
            pos, quat, extra, leg_short = self._build(x, base, targets, feet)
            wp, wq = self.fk(pos, quat)
            r = []
            for s, e in extra.items():
                r.append(e["shortfall"] * 100.0)
                r.append(max(0.0, e["wrist_deg"] - 50.0) / 5.0)
            r += [ls * 100.0 for ls in leg_short]
            if self.obstacles is not None:
                p, rad = self._capsule_points(wp, sides, wq)
                d = self.obstacles.distance(p)
                r += list(np.maximum(0.0, rad - np.minimum(d, 1.0)) * 100.0)
            com = self._com(wp)
            r.append(max(0.0, np.linalg.norm((com - support)[[0, 2]]) - 0.06) * 100.0)
            r += list(x[0:3] * 3.0) + list(x[3:6] * 1.0) + list(x[6:6 + 3 * len(SPINE)] * 0.6)
            k = 6 + 3 * len(SPINE)
            for _ in targets:
                r += list(x[k:k + 3] * 1.0) + [x[k + 3] * 0.4]
                k += 4
            return np.array(r)

        x0 = np.zeros(n)
        sol = least_squares(residuals, x0, method="trf", diff_step=1e-3, max_nfev=max_nfev, x_scale=0.1)
        pos, quat, extra, leg_short = self._build(sol.x, base, targets, feet)
        wp, wq = self.fk(pos, quat)
        rep = {"cost": round(float(sol.cost), 4), "evaluations": int(sol.nfev),
               "hips_moved_cm": np.round(sol.x[0:3] * 100, 1).tolist(),
               "spine_bend_deg": [round(float(np.degrees(np.linalg.norm(sol.x[6 + 3 * i:9 + 3 * i]))), 1) for i in range(len(SPINE))],
               "hands": {s: {"shortfall_cm": round(e["shortfall"] * 100, 2), "wrist_deg": round(e["wrist_deg"], 1)} for s, e in extra.items()},
               "feet_shortfall_cm": [round(v * 100, 2) for v in leg_short],
               "com_offset_cm": round(float(np.linalg.norm((self._com(wp) - support)[[0, 2]]) * 100), 1)}
        if self.obstacles is not None:
            p, rad = self._capsule_points(wp, sides, wq)
            rep["smallest_capsule_clearance_cm"] = round(float((self.obstacles.distance(p) - rad).min() * 100), 1)
        return SolvedPose(pos, quat, rep)


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + y * tz - z * ty, vy + w * ty + z * tx - x * tz, vz + w * tz + x * ty - y * tx)


class FastFK:
    """Forward kinematics of one pose for the body joints only (no fingers, face), in plain Python.

    The skeleton's own fk handles batches of frames; for one pose it spends most of its time
    on numpy overhead (19 ms for 77 joints). The solver calls it thousands of times."""

    def __init__(self, skel: Skeleton):
        keep = [i for i, n in enumerate(skel.names)
                if not any(k in n for k in ("Thumb", "Index", "Ring", "Pinky", "Jaw", "Eye")) and
                not (("Middle" in n) and not n.endswith(("Middle1", "Middle2", "Middle3", "Middle4", "MiddleEnd")))]
        self.order = sorted(keep)                     # parents come before children in SOMA's order
        self.parents = skel.parents

    def __call__(self, pos, quat):
        P, R = pos.tolist(), quat.tolist()
        wp = np.zeros((len(P), 3))
        wq = np.zeros((len(P), 4))
        wpl, wql = {}, {}
        for j in self.order:
            pa = self.parents[j]
            if pa < 0:
                wpl[j], wql[j] = tuple(P[j]), tuple(R[j])
            else:
                r = _qrot(wql[pa], P[j])
                wpl[j] = (wpl[pa][0] + r[0], wpl[pa][1] + r[1], wpl[pa][2] + r[2])
                wql[j] = _qmul(wql[pa], R[j])
        idx = self.order
        wp[idx] = [wpl[j] for j in idx]
        wq[idx] = [wql[j] for j in idx]
        return wp, wq


def solve_arm(fk, skel, pos, quat, side, rot_hand, wrist, swivel=None):
    """Put the hand joint of `side` at `wrist` with world rotation `rot_hand`, changing only the arm (in place).

    The elbow lies on the circle around the shoulder-wrist line: at angle `swivel` from hanging
    straight down, or, with swivel=None, on the side where it already is. Half of the forearm-hand
    twist goes into the forearm. Returns how far the wrist stays short of `wrist` (0 if reached)."""
    I = skel.index
    wp, wq = fk(pos, quat)
    arm, fore, hand = I(f"{side}Arm"), I(f"{side}ForeArm"), I(f"{side}Hand")
    S, E0, A0 = wp[arm], wp[fore], wp[hand]
    u = (wrist - S) / max(np.linalg.norm(wrist - S), 1e-9)
    if swivel is None:
        hint = E0
    else:
        down = np.array([0.0, -1.0, 0.0]) - (np.array([0.0, -1.0, 0.0]) @ u) * u
        down = down / np.linalg.norm(down) if np.linalg.norm(down) > 1e-6 else np.cross(u, [1.0, 0, 0])
        hint = S + Q.rotate(Q.from_axis_angle(u, swivel), down) * 0.1 + (wrist - S) * 0.5
    E, A, short = _two_bone_lengths(S, wrist, hint, np.linalg.norm(E0 - S), np.linalg.norm(A0 - E0))
    r1 = _rot_between(E0 - S, E - S)
    _set_world_rot(skel, quat, wq, arm, Q.mul(r1, wq[arm]))
    wp, wq = fk(pos, quat)
    r2 = _rot_between(wp[hand] - wp[fore], A - E)
    _set_world_rot(skel, quat, wq, fore, Q.mul(r2, wq[fore]))
    wp, wq = fk(pos, quat)
    local_h = Q.mul(Q.inv(wq[fore]), rot_hand)
    bone = skel.ref_pos[hand] / np.linalg.norm(skel.ref_pos[hand])
    _, twist = _swing_twist(local_h, bone)
    fore_w = Q.mul(wq[fore], Q.slerp_identity(twist, 0.5))
    _set_world_rot(skel, quat, wq, fore, fore_w)
    quat[hand] = Q.mul(Q.inv(fore_w), rot_hand)
    return short


def pin_hands_to_mesh(body, fk, skel, pos, quat, frames, side, rots, wrists, iters=3):
    """Put the surface model's hand joint (SomaBody.joints) at wrists[k] with rotation rots[k] in
    frames[k], changing only the arm (pos, quat changed in place). The surface hand lies 1-2 cm
    from the skeleton's hand, depending on the pose, so the skeleton's target is shifted by the
    measured difference, a few times over. Returns (wrist shortfall (K,), surface hand error (K,))."""
    h = skel.index(f"{side}Hand")
    frames = np.asarray(list(frames), int)
    if not len(frames):
        return np.zeros(0), np.zeros(0)
    wrists = np.asarray(wrists, float).reshape(len(frames), 3)
    rots = np.asarray(rots, float).reshape(len(frames), 4)
    short = np.zeros(len(frames))
    delta = np.zeros((len(frames), 3))
    for _ in range(iters):
        for k, f in enumerate(frames):
            short[k] = solve_arm(fk, skel, pos[f], quat[f], side, rots[k], wrists[k] - delta[k])
        mj = body.joints(pos[frames], quat[frames])[:, h]
        sj = np.stack([fk(pos[f], quat[f])[0][h] for f in frames])
        delta = mj - sj
    err = np.linalg.norm(mj - wrists, axis=1)
    return short, err


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else np.array([1.0, 0.0, 0.0])


def _two_bone_lengths(S, W, hint, l1, l2, reach=0.999):
    """Elbow and wrist for bone lengths l1, l2, reaching W from S, elbow on the side of `hint`."""
    v = W - S
    d = np.linalg.norm(v)
    d_ok = float(np.clip(d, abs(l1 - l2) + 1e-4, (l1 + l2) * reach))
    u = v / max(d, 1e-9)
    bend = (hint - S) - ((hint - S) @ u) * u
    bend /= max(np.linalg.norm(bend), 1e-9)
    a = (l1 ** 2 + d_ok ** 2 - l2 ** 2) / (2 * d_ok)
    h = np.sqrt(max(l1 ** 2 - a ** 2, 0.0))
    return S + a * u + h * bend, S + d_ok * u, max(d - d_ok, 0.0)
