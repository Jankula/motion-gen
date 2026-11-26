"""Hands of the SOMA-X body: palm geometry, finger bending, and fitting a grasp to an object.

MotionBricks moves no fingers: its recordings hold every finger in one relaxed pose. We
pose the fingers ourselves:

- **Palm geometry** (per side, in the hand joint's frame): the direction the fingers point,
  the palm side (the way relaxed fingers curl, compared with straight fingers), and a palm
  centre on the skin.
- **Bending a finger** by one number, its curl: each knuckle turns about the axis that is
  perpendicular to its bone and to the palm side, so the finger closes toward the palm.
- **Grasp fitting**: with the hand placed at an object, each finger is closed until its
  skin touches the object's surface, and stopped there. Body-surface points belong to a
  finger by SOMA-X's skinning weights. The object must be a closed mesh (inside is tested).
"""

from dataclasses import dataclass

import numpy as np

from . import quat as Q

FINGERS = ("Thumb", "Index", "Middle", "Ring", "Pinky")
# Share of the curl each joint takes; Index1..Pinky1 sit inside the palm and do not bend.
CURL_SHARE = {"Thumb": {"1": 0.4, "2": 0.6, "3": 1.0}, "default": {"2": 1.0, "3": 1.0, "4": 0.7}}
MAX_CURL_DEG = {"Thumb": 70.0, "default": 85.0}
CURL_STEP_DEG = 2.5
THUMB_PALM_MIX = 1.0         # how much the thumb closes toward the palm, against toward the index finger
CONTACT_TOLERANCE = 0.002     # skin may reach this far into the object at the stopping step


def outward(vertices, faces):
    """Faces of a closed mesh wound so that normals point out (positive enclosed volume)."""
    v, f = np.asarray(vertices, float), np.asarray(faces)
    vol = np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() / 6.0
    return f if vol > 0 else f[:, ::-1].copy()


def _object(vertices, faces):
    import pyvista as pv
    return pv.PolyData.from_regular_faces(np.asarray(vertices, float), outward(vertices, faces))


@dataclass
class GraspTemplate:
    """Where an object sits in a hand, and how far each finger closes.

    offset: object centre minus palm centre, in the palm's axes (fingers, palm, across =
    fingers x palm), meters. The object's own orientation is given in the same axes."""
    side: str
    offset: np.ndarray
    object_axes: np.ndarray     # (3, 3): rows are the object's x, y, z axes in palm axes
    curls: dict
    report: dict

    def palm_target(self, object_centre, finger_dir, palm_dir):
        """Palm centre for an object at object_centre and a hand facing (finger_dir, palm_dir)."""
        f = finger_dir / np.linalg.norm(finger_dir)
        n = palm_dir - (palm_dir @ f) * f
        n /= np.linalg.norm(n)
        a = np.cross(f, n)
        return np.asarray(object_centre) - (self.offset[0] * f + self.offset[1] * n + self.offset[2] * a)


@dataclass
class PalmFrame:
    fingers: np.ndarray      # unit, hand-joint frame: from wrist toward the finger tips
    palm: np.ndarray         # unit, hand-joint frame: out of the palm
    centre: np.ndarray       # palm centre on the skin, from the surface model's hand joint, hand-joint frame (m)


class Hands:
    def __init__(self, body, relaxed_pose):
        """body: SomaBody; relaxed_pose: (pos, quat) of one pose with MotionBricks' relaxed fingers."""
        self.body, self.skel = body, body.skel
        w = body.layer.public_skinning_weights()
        w = (w.cpu().numpy() if hasattr(w, "cpu") else np.asarray(w))[:, 1:]          # drop BVH Root
        self.owner = w.argmax(1)
        self.relaxed = (np.asarray(relaxed_pose[0], float), np.asarray(relaxed_pose[1], float))
        self.frames, self.axes, self.finger_verts, self.hand_verts = {}, {}, {}, {}
        for side in ("Left", "Right"):
            self._setup(side)

    def joints(self, side, finger):
        return [n for n in self.skel.names if n.startswith(f"{side}Hand{finger}") and not n.endswith("End")]

    def _setup(self, side):
        sk, (p, q) = self.skel, self.relaxed
        hand = sk.index(f"{side}Hand")
        wp, wq = sk.fk(p, q)
        straight = q.copy()
        for f in FINGERS:
            for n in self.joints(side, f):
                straight[sk.index(n)] = Q.IDENTITY
        wp_s, _ = sk.fk(p, straight)
        to_local = lambda v: Q.rotate(Q.inv(wq[hand]), v)
        fingers = to_local(wp[sk.index(f"{side}HandMiddle2")] - wp[hand])
        fingers /= np.linalg.norm(fingers)
        curl = to_local(wp[sk.index(f"{side}HandMiddleEnd")] - wp_s[sk.index(f"{side}HandMiddleEnd")])
        palm = curl - (curl @ fingers) * fingers
        palm /= np.linalg.norm(palm)
        # Bending axes: per joint, in that joint's own frame, from the relaxed pose.
        axes = {}
        for f in FINGERS:
            names = self.joints(side, f)
            for n in names:
                j = sk.index(n)
                child = [c for c in range(sk.num_joints) if sk.parents[c] == j]
                if not child:
                    continue
                bone = wp[child[0]] - wp[j]
                if f == "Thumb":         # the thumb closes under the palm, toward the middle of the index finger
                    goal = wp[sk.index(f"{side}HandIndex3")] - wp[child[0]]
                    goal = goal / np.linalg.norm(goal) + THUMB_PALM_MIX * Q.rotate(wq[hand], palm)
                    goal -= (goal @ bone) / (bone @ bone) * bone
                else:
                    goal = Q.rotate(wq[hand], palm)
                a = np.cross(bone, goal)
                axes[n] = Q.rotate(Q.inv(wq[j]), a / np.linalg.norm(a))
        self.axes[side] = axes
        # Body-surface points of each finger and of the whole hand (skinning weights).
        hand_joints = {sk.index(n) for n in sk.names if n.startswith(f"{side}Hand")}
        for f in FINGERS:
            js = {sk.index(n) for n in sk.names if n.startswith(f"{side}Hand{f}") and not n.endswith("1")} | \
                 ({sk.index(f"{side}HandThumb1")} if f == "Thumb" else set())
            self.finger_verts[(side, f)] = np.flatnonzero(np.isin(self.owner, list(js)))
        self.hand_verts[side] = np.flatnonzero(np.isin(self.owner, list(hand_joints)))
        # Palm centre on the skin: below the middle of the knuckles, on the palm side.
        v = self.body.vertices(p[None], q[None])[0]
        knuckles = np.mean([wp[sk.index(f"{side}Hand{f}2")] for f in ("Index", "Middle", "Ring", "Pinky")], axis=0)
        inner = 0.45 * wp[hand] + 0.55 * knuckles
        hv = v[self.hand_verts[side]]
        n_w = Q.rotate(wq[hand], palm)
        rel = hv - inner
        lateral = np.linalg.norm(rel - np.outer(rel @ n_w, n_w), axis=1)
        near = hv[(lateral < 0.012)]
        skin = near[np.argmax((near - inner) @ n_w)] if len(near) else inner
        centre = inner + ((skin - inner) @ n_w) * n_w
        mesh_hand = self.body.joints(p[None], q[None])[0][hand]      # the surface's own hand joint (see SomaBody.joints)
        self.frames[side] = PalmFrame(fingers, palm, to_local(centre - mesh_hand))

    def curl(self, quat, side, curls):
        """Return quat with fingers bent. curls: {finger: degrees}; quat (J, 4) or (F, J, 4)."""
        quat = np.array(quat, float)
        for f, deg in curls.items():
            share = CURL_SHARE.get(f, CURL_SHARE["default"])
            for n in self.joints(side, f):
                k = n[-1]
                if k in share and n in self.axes[side]:
                    j = self.skel.index(n)
                    r = Q.from_axis_angle(self.axes[side][n], np.radians(deg * share[k]))
                    quat[..., j, :] = Q.mul(quat[..., j, :], r)
        return quat

    def palm_world(self, pos, quat, side):
        """Palm centre, palm direction and finger direction in the world, for one pose (on the surface model)."""
        _, wq = self.skel.fk(np.asarray(pos, float), np.asarray(quat, float))
        h = self.skel.index(f"{side}Hand")
        mesh_hand = self.body.joints(np.asarray(pos, float)[None], np.asarray(quat, float)[None])[0][h]
        fr = self.frames[side]
        return mesh_hand + Q.rotate(wq[h], fr.centre), Q.rotate(wq[h], fr.palm), Q.rotate(wq[h], fr.fingers)

    def fit_grasp(self, pos, quat, side, obj_vertices, obj_faces, fingers=FINGERS):
        """Close each finger until it touches the object. Returns (quat, report).

        One batch of poses per finger, the curl rising in steps of CURL_STEP_DEG; the finger
        stops at the last step before its skin goes more than CONTACT_TOLERANCE into the object."""
        import pyvista as pv

        obj = _object(obj_vertices, obj_faces)
        quat = np.array(quat, float)
        report = {}
        curls = {}
        for f in fingers:
            steps = np.arange(0.0, MAX_CURL_DEG.get(f, MAX_CURL_DEG["default"]) + 1e-9, CURL_STEP_DEG)
            batch_q = np.stack([self.curl(quat, side, {f: s}) for s in steps])
            batch_p = np.repeat(np.asarray(pos, float)[None], len(steps), 0)
            verts = self.body.vertices(batch_p, batch_q)[:, self.finger_verts[(side, f)]]
            depth = []
            for v in verts:
                sd = pv.PolyData(v).compute_implicit_distance(obj)["implicit_distance"]
                depth.append(float(max(0.0, -sd.min())))
            depth = np.array(depth)
            first = 0
            if depth[0] > CONTACT_TOLERANCE:
                # The straight finger already goes in (a door behind a handle bar): close it until it
                # is out, then on as usual. If it never comes out, take the shallowest step.
                out = np.flatnonzero(depth <= CONTACT_TOLERANCE)
                first = int(out[0]) if len(out) else int(np.argmin(depth))
            over = first + np.flatnonzero(depth[first:] > CONTACT_TOLERANCE)
            k = (over[0] - 1) if len(over) else len(steps) - 1
            k = max(k, first)
            curls[f] = float(steps[k])
            gap = float(np.abs(pv.PolyData(verts[k]).compute_implicit_distance(obj)["implicit_distance"]).min())
            report[f] = {"curl_deg": curls[f], "touches": bool(len(over)), "gap_mm": round(gap * 1000, 2),
                         "depth_at_start_mm": round(depth[0] * 1000, 2),
                         "clear_curl_deg": float(steps[first])}    # the least curl at which it is out of the object
            quat = self.curl(quat, side, {f: curls[f]})
        return quat, report

    def contact_report(self, pos, quat, side, obj_vertices, obj_faces, near=0.005):
        """How the hand touches the object: per finger the smallest gap (negative: inside), and the deepest point."""
        import pyvista as pv

        obj = _object(obj_vertices, obj_faces)
        v = self.body.vertices(np.asarray(pos, float)[None], np.asarray(quat, float)[None])[0]
        out = {}
        for f in FINGERS:
            sd = pv.PolyData(v[self.finger_verts[(side, f)]]).compute_implicit_distance(obj)["implicit_distance"]
            out[f] = round(float(sd.min()) * 1000, 2)
        sd = pv.PolyData(v[self.hand_verts[side]]).compute_implicit_distance(obj)["implicit_distance"]
        out["palm_and_fingers_in_contact"] = [f for f in FINGERS if out[f] <= near * 1000]
        out["deepest_mm"] = round(float(max(0.0, -sd.min())) * 1000, 2)
        return out


def palm_axes(hands, pos, quat, side):
    c, n, f = hands.palm_world(pos, quat, side)
    n = n - (n @ f) * f
    n /= np.linalg.norm(n)
    return c, np.stack([f, n, np.cross(f, n)])           # rows: fingers, palm, across


def find_grasp(hands, pos, quat, side, obj_vertices, obj_faces, object_axes,
               along=np.arange(-0.03, 0.0101, 0.01), across=np.arange(-0.02, 0.0201, 0.01), gap=0.001, max_depth_mm=3.0,
               extra=None):
    """Search where an object should sit against the palm for the best grasp; returns a GraspTemplate.

    The object (resting vertices, any place) is turned so its x, y, z axes lie along `object_axes`
    (rows, in palm axes: fingers, palm, across), put against the palm (`gap` from the palm skin),
    and shifted along the fingers and across the palm over a small grid. At each place the fingers
    are closed onto it (fit_grasp). Best: most fingers touching, the thumb counting double, then
    the smallest depth into the object. Places where the hand goes deeper than max_depth_mm into
    the object lose (they would count as penetration), unless no place stays within it.
    extra: (vertices, faces) of a surface next to the object, in the same coordinates as
    obj_vertices (a door behind its handle): the fingers stop on it too and depth into it counts,
    but it is not used to place the object against the palm."""
    v0 = np.asarray(obj_vertices, float)
    c0 = (v0.min(0) + v0.max(0)) / 2
    v0 = v0 - c0
    if extra is not None:
        ev0 = np.asarray(extra[0], float) - c0
        all_f = np.concatenate([np.asarray(obj_faces), np.asarray(extra[1]) + len(v0)])
    c, B = palm_axes(hands, pos, quat, side)
    world_axes = np.asarray(object_axes, float) @ B              # object axes in the world
    vw = v0 @ world_axes
    out = (vw @ B[1]).min()                                       # extent toward the palm
    best = None
    for da in along:
        for dc in across:
            offset = np.array([da, gap - out, dc])
            centre = c + offset @ B
            if extra is None:
                ov, of = vw + centre, obj_faces
            else:
                ov, of = np.concatenate([vw, ev0 @ world_axes]) + centre, all_f
            q2, rep = hands.fit_grasp(pos, quat, side, ov, of)
            cr = hands.contact_report(pos, q2, side, ov, of)
            touching = cr["palm_and_fingers_in_contact"]
            score = len(touching) + ("Thumb" in touching) - cr["deepest_mm"] / 10.0 - 10.0 * (cr["deepest_mm"] > max_depth_mm)
            if best is None or score > best[0]:
                best = (score, offset, {f: r["curl_deg"] for f, r in rep.items()}, {"fingers": rep, "contact": cr})
    _, offset, curls, rep = best
    return GraspTemplate(side, offset, np.asarray(object_axes, float), curls, rep)
