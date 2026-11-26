"""Collision check: where the body goes into furniture, walls, the floor, a door or an object,
which body part, how deep, in which frames.

Measured as DyCraft measures penetration (brickenv.contact_checks): the surfaces of the room and
of the objects are covered with points (1 cm apart, 3 mm on small objects); a point lying inside
the person's closed body surface deeper than tau (5 mm, less for very thin things) is a
penetration of that thing. The floor counts by how far the lowest body point is below it. Here
we also say which body part it is: the body vertex nearest to the deepest points, and the
joint that moves that vertex most (skinning weights).

A hand holding an object touches it: depths up to 5 mm are reported as contact, not penetration.
"""

import numpy as np
from scipy.spatial import cKDTree

from brickenv import quat as Q
from brickenv.contact_checks import TOLERANCE, ContactChecker

PARTS = [  # (joint name prefix, readable part); the first match wins
    ("LeftHand", "left hand"), ("RightHand", "right hand"), ("LeftForeArm", "left forearm"), ("RightForeArm", "right forearm"),
    ("LeftArm", "left upper arm"), ("RightArm", "right upper arm"), ("LeftShoulder", "left shoulder"), ("RightShoulder", "right shoulder"),
    ("LeftLeg", "left thigh"), ("RightLeg", "right thigh"), ("LeftShin", "left shin"), ("RightShin", "right shin"),
    ("LeftFoot", "left foot"), ("RightFoot", "right foot"), ("LeftToe", "left toes"), ("RightToe", "right toes"),
    ("Head", "head"), ("Jaw", "head"), ("LeftEye", "head"), ("RightEye", "head"), ("Neck", "neck"),
    ("Chest", "chest"), ("Spine", "belly and back"), ("Hips", "hips"),
]


class NearContactChecker(ContactChecker):
    """The same measure, faster: of the furniture points inside the body's bounding box only those
    within 20 cm of a body vertex can lie inside the body (it is nowhere thicker than about 30 cm),
    so only they go to the slow inside test. Results are those of ContactChecker."""

    def _candidates(self, verts, margin=0.01):
        idx = super()._candidates(verts, margin)
        if len(idx) > 2000:
            d, _ = cKDTree(verts).query(self.points[idx], distance_upper_bound=0.2)
            idx = idx[np.isfinite(d)]
        return idx


def part_name(joint):
    for prefix, name in PARTS:
        if joint.startswith(prefix):
            return name
    return joint


class CollisionCheck:
    def __init__(self, world, body):
        """world: World (room, doors, movable objects); body: SomaBody."""
        self.world, self.body = world, body
        self._checkers = {}
        w = body.layer.public_skinning_weights()
        w = (w.cpu().numpy() if hasattr(w, "cpu") else np.asarray(w))[:, 1:]
        names = body.skel.names
        self.vertex_part = np.array([part_name(names[j]) for j in w.argmax(1)], dtype=object)

    def checker_for(self, moving_objects):
        """A ContactChecker in which the doors and these objects move; all else is fixed (built once per set)."""
        key = tuple(sorted(moving_objects))
        if key not in self._checkers:
            if len(self._checkers) >= 2:
                self._checkers.pop(next(iter(self._checkers)))
            self.world.rest_state()
            moving = {d: {"hinged": True, "spacing": 0.01} for d in self.world.hinges}
            moving.update({o: {"closed": True, "spacing": 0.003} for o in key})
            self._checkers[key] = NearContactChecker(self.world.scene, self.body.faces, moving=moving)
        self.checker = self._checkers[key]
        return self.checker

    def poses_at(self, doors, objects):
        """Moving things for one frame: {id: (q, t)}; doors given as angles."""
        out = {}
        for d, h in self.world.hinges.items():
            out[d] = h.pose(float(doors.get(d, 0.0)))
        for o in self.checker.moving:
            if o not in out:
                out[o] = objects.get(o, (Q.IDENTITY.copy(), np.zeros(3)))
        return out

    def _parts(self, verts, frame_poses, objects_hit):
        """Body parts that hold the penetrating points of each object hit, with depths."""
        import pyvista as pv
        ck = self.checker
        res = {}
        bp = pv.PolyData.from_regular_faces(verts, self.body.faces)
        tree = cKDTree(verts)
        for name in objects_hit:
            if " in " in name:                      # an object inside furniture, not the body
                continue
            if name in ck.moving:
                q, t = frame_poses[name]
                pts = Q.rotate(np.asarray(q)[None], ck.moving[name]["points"]) + np.asarray(t)
                lo, hi = verts.min(0) - 0.01, verts.max(0) + 0.01
                pts = pts[((pts >= lo) & (pts <= hi)).all(1)]
            else:
                idx = ck._candidates(verts)
                k = ck.names.index(name)
                pts = ck.points[idx[ck.owner[idx] == k]]
            if not len(pts):
                continue
            near, _ = tree.query(pts, distance_upper_bound=0.15)      # inside points lie near some body vertex
            pts = pts[np.isfinite(near)]
            if not len(pts):
                continue
            sd = pv.PolyData(pts).compute_implicit_distance(bp)["implicit_distance"]
            ins = np.flatnonzero(sd < -0.002)
            if not len(ins):
                continue
            _, vi = tree.query(pts[ins])
            parts = {}
            for p_, d_ in zip(self.vertex_part[vi], -sd[ins]):
                parts[p_] = max(parts.get(p_, 0.0), float(d_))
            res[name] = parts
        return res

    def check(self, verts, doors, objects, steps=None, holding=None, every=1):
        """verts (F, V, 3) body surfaces; doors {id: (F,) deg}; objects {id: ((F,4),(F,3))};
        holding: (F,) list of {hand: object id} (what each hand holds in that frame), so a hand
        touching what it holds counts as contact. Returns a summary for the agent."""
        F = len(verts)
        self.checker_for(objects.keys())
        frames = range(0, F, every)
        hits = {}                                     # (thing, part) -> list of (frame, depth)
        floor, contact = [], {}
        worst = {"depth_cm": 0.0}
        n_pen = 0
        for f in frames:
            d_f = {k: v[f] for k, v in doors.items()}
            o_f = {k: (q[f], t[f]) for k, (q, t) in objects.items()}
            fp = self.poses_at(d_f, o_f)
            out = self.checker.frame(verts[f], fp)
            any_pen = False
            if out["floor_depth_m"] >= TOLERANCE:
                floor.append((f, out["floor_depth_m"]))
                any_pen = True
            names = list(out.get("objects", []))
            if names:
                parts = self._parts(verts[f], fp, names)
                held = holding[f] if holding is not None else {}
                for thing, pp in parts.items():
                    for part, depth in pp.items():
                        hand_of = part.split(" ")[0].capitalize() if part.endswith("hand") else None
                        if hand_of and held.get(hand_of) == thing and depth < 0.008:
                            contact[(thing, part)] = contact.get((thing, part), 0) + 1
                            continue
                        hits.setdefault((thing, part), []).append((f, depth))
                        any_pen = True
                for oid, (who, d) in out.get("objects_in_furniture", {}).items():
                    if d >= TOLERANCE:
                        hits.setdefault((f"{oid} inside {who}", "(object)"), []).append((f, d))
                        any_pen = True
            n_pen += any_pen

        def label(f):
            for s in steps or []:
                if s["start"] <= f < s["end"]:
                    return s["label"]
            return None

        problems = []
        for (thing, part), lst in hits.items():
            fs = [f for f, _ in lst]
            k = int(np.argmax([d for _, d in lst]))
            problems.append({"thing": thing, "body_part": part, "frames": [min(fs), max(fs)], "count": len(fs) * every,
                             "deepest_cm": round(lst[k][1] * 100, 1), "deepest_frame": lst[k][0], "deepest_step": label(lst[k][0])})
        if floor:
            k = int(np.argmax([d for _, d in floor]))
            problems.append({"thing": "Floor", "body_part": "feet or legs", "frames": [floor[0][0], floor[-1][0]],
                             "count": len(floor) * every, "deepest_cm": round(floor[k][1] * 100, 1), "deepest_frame": floor[k][0],
                             "deepest_step": label(floor[k][0])})
        problems.sort(key=lambda p: (-p["deepest_cm"]))
        checked = len(range(0, F, every))
        return {"verdict": "ok" if not problems else "penetration", "frames_checked": checked, "every": every,
                "penetrating_frames_share": round(n_pen / max(1, checked), 3),
                "problems": problems, "hand_contacts": [{"thing": t, "body_part": p, "frames": c * every} for (t, p), c in contact.items()]}
