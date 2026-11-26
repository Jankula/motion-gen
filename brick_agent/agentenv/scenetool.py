"""Scene tool: what is where in the kitchen, as it is now (doors and objects as the motion so far left them).

Queries:
- objects: every object (or those whose id/category contains `match`): id, category, centre,
  size, what it stands on / is inside / is behind.
- object: one object in detail, with the nearest free standing spots facing it.
- spots: free standing spots (hips position, facing) from which to work at an object or a point;
  with the doors at given angles if asked.
- clearance: how far a floor point is from furniture (hips need about 0.28 m to walk, 0.30 m to stand).
- path: the walking path between two floor points, around the furniture and the doors as they stand.
- door: a door's hinge, its handle at several opening angles, and the floor its swing sweeps.
- person: where the person is at the end of the motion so far: hips, facing, height, hands, what they hold.
"""

import numpy as np

from brickenv import floor_plan as FP
from brickenv import quat as Q
from brickenv.motionbricks_cpu import pose_heading

R3 = lambda v: np.round(np.asarray(v, float), 3).tolist()


class SceneTool:
    def __init__(self, world, body, hands):
        self.world, self.body, self.hands = world, body, hands

    def _rows(self, state):
        return self.world.summary(state)

    def run(self, args, state):
        q = args.get("query", "objects")
        w = self.world
        doors_now = state.doors_at(-1) if state is not None else {}
        if q == "objects":
            s = self._rows(state)
            m = (args.get("match") or "").lower()
            rows = [r for r in s["objects"] if not m or m in r["id"].lower() or m in r["category"].lower()]
            return {"units": s["units"], "floor_x_range": s["floor_x_range"], "floor_z_range": s["floor_z_range"],
                    "doors": s.get("doors"), "count": len(rows), "objects": rows}
        if q == "object":
            oid = args["id"]
            s = self._rows(state)
            row = next((r for r in s["objects"] if r["id"] == oid), None)
            if row is None:
                raise ValueError(f"no object '{oid}'")
            spots = self.spots({"for": oid, "doors": args.get("doors")}, state)
            return {"object": row, "standing_spots": spots["spots"][:3]}
        if q == "spots":
            return self.spots(args, state)
        if q == "clearance":
            fm = w.floor_map(args.get("doors", doors_now))
            xz = np.asarray(args["xz"], float)
            return {"xz": R3(xz), "clearance_m": round(float(fm.clearance_at(xz)), 3),
                    "note": "hips need about 0.28 m to walk and 0.30 m to stand"}
        if q == "path":
            fm = w.floor_map(args.get("doors", doors_now))
            path = FP.plan_path(fm, np.asarray(args["from_xz"], float), np.asarray(args["to_xz"], float))
            return {"length_m": round(float(FP.path_length(path)), 2), "points": R3(path[:: max(1, len(path) // 12)].tolist() + [path[-1].tolist()]),
                    "smallest_clearance_m": round(float(fm.clearance_at(path).min()), 3)}
        if q == "door":
            did = args.get("id") or next(iter(w.hinges))
            h = w.hinges[did]
            out = {"id": did, "hinge_xz": R3(h.point[[0, 2]]), "max_opening_deg": h.max_deg, "opening_deg_now": round(doors_now.get(did, 0.0), 1),
                   "handle_at_deg": {str(d): R3(h.handle_at(float(d))) for d in (0, 15, 30, 45, 60, 75, 90)},
                   "door_width_m": round(float(np.linalg.norm((h.handle - h.point)[[0, 2]])), 3),
                   "front_face_normal_at_deg": {str(d): R3(Q.rotate(h.pose(float(d))[0], np.array([-1.0, 0, 0]))) for d in (0, 30, 45, 60, 90)},
                   "notes": "Opening swings the handle out into the room; the front face (with the handle) faces "
                            "front_face_normal. Pulling the handle opens; pushing the front face closes."}
            return out
        if q == "person":
            return self.person(state)
        raise ValueError(f"unknown query '{q}' (objects, object, spots, clearance, path, door, person)")

    def spots(self, args, state):
        w = self.world
        doors = args.get("doors") or (state.doors_at(-1) if state is not None else {})
        fm = w.floor_map(doors)
        if "for" in args:
            target = w.object_centre(args["for"], state.objects_at(-1) if state is not None else None, doors)
        else:
            target = np.asarray(args["point"], float)
        start = np.asarray(args.get("reachable_from", self._hips(state) if state is not None else [0.21, 2.16]), float)
        try:
            reach = fm.reachable(start)
        except ValueError:
            reach = fm.clearance >= FP.WALK_RADIUS
        out = []
        used = []
        for radius in (FP.STAND_RADIUS, 0.35, 0.40):
            xz, heading = FP.standing_spot(fm, target[[0, 2]], reach, radius=radius)
            if any(np.linalg.norm(xz - u) < 0.05 for u in used):
                continue
            used.append(xz)
            out.append({"hips_xz": R3(xz), "facing_deg": round(float(np.degrees(heading)), 1),
                        "clearance_m": round(float(fm.clearance_at(xz)), 3),
                        "horizontal_distance_to_target_m": round(float(np.linalg.norm(target[[0, 2]] - xz)), 3),
                        "target_height_m": round(float(target[1]), 3)})
        return {"target": R3(target), "doors": doors, "spots": out,
                "note": "spots keep the hips 0.30-0.40 m from furniture; the person can lean and reach about 0.6-0.7 m from the hips"}

    def _hips(self, state):
        return self.body.skel.fk(state.pos[-1], state.quat[-1])[0][0, [0, 2]]

    def person(self, state):
        sk = self.body.skel
        I = sk.index
        p, q = state.pos[-1], state.quat[-1]
        wp, wq = sk.fk(p, q)
        out = {"hips_xz": R3(wp[0, [0, 2]]), "hips_height_m": round(float(wp[0, 1]), 3),
               "facing_deg": round(float(np.degrees(pose_heading(p, q, sk))), 1),
               "head": R3(wp[I("Head")]), "hands": {}}
        for s in ("Left", "Right"):
            c, n, f = self.hands.palm_world(p, q, s)
            out["hands"][s] = {"palm_centre": R3(c), "palm_facing": R3(n), "fingers_pointing": R3(f),
                               "holding": state.held.get(s, {}).get("object"),
                               "fingers": "closed on a grasp" if state.fingers.get(s) else "relaxed"}
        out["frames_so_far"] = state.frames
        out["seconds_so_far"] = round(state.frames / 30.0, 2)
        return out
