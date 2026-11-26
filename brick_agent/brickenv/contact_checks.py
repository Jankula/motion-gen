"""Penetration and floating of the person, measured as DyCraft defines them.

DyCraft's scorer (benchmark/score/README.md in its repository) gives two rates:

- penetration rate: the share of frames in which some moving body penetrates another by at
  least tau = max(1 mm, min(5 mm, half the smallest size of the thinner body)); a body wholly
  inside another counts at any depth;
- floating rate: the share of frames of a moving body without support. A body is supported
  when it rests on something (a contact on a surface no steeper than 75 degrees, below its
  centre) within 5 mm; contact holds until the gap grows past 1.5 x 5 mm.

Here the moving body is the person (the SOMA-X surface, one closed mesh). Everything else
in the kitchen stands still: furniture, objects, walls and floor. How we measure:

- penetration with furniture, objects and walls: their surfaces are covered with points
  1 cm apart; a point inside the person's body, deeper than tau below the body surface, is
  a penetration of that object. The depth is the point's distance to the body surface;
  the largest one is the frame's depth. The body mesh is closed, so inside and outside are
  well defined; every counted point is confirmed with a second, ray-based inside test;
- penetration with the floor: how far the lowest body point is below the floor;
- support: the gap between the body and the floor, or a furniture surface below the body's
  centre that faces up (within 75 degrees).

Moving objects (a door on its hinge, an egg carried in the hand) are given per frame as rigid
transforms of their resting meshes. Their surface points are then tested against the body
like furniture. A closed moving object (the egg) is also tested against the furniture
(furniture points inside it), and gets its own support: it is held if the hand is within
10 mm of it (DyCraft's "bonded" edge, a grasp or carry), or resting if an upward-facing
surface below its centre is within 5 mm. A hinged door is supported by its hinge.

Two of DyCraft's rules are not used, which makes our rates stricter or equal: pairs that
already overlap in the first frame are not exempted, and every frame counts (the person
breathes and sways, so the body is always moving by DyCraft's definition).
"""

import numpy as np
from scipy.spatial import cKDTree

from . import quat as Q
from .floor_plan import sample_surface
from .ithor_scene import Scene

TOLERANCE = 0.005
HOLD_FACTOR = 1.5
MAX_SLOPE_DEG = 75.0
SWEEP_MM = (1, 2, 5, 10, 20, 50)
CONFIRM_POINTS = 50          # per object and frame, the deepest points get the second inside test
BONDED_TOLERANCE = 0.010     # DyCraft: a grasp or carry holds within 10 mm


class ContactChecker:
    def __init__(self, scene: Scene, faces, floor_y=0.0, spacing=0.01, seed=0, moving=None):
        """moving: {object id: {"closed": bool, "hinged": bool, "spacing": m}} for objects that move;
        they are left out of the fixed furniture and placed per frame (frame(..., poses=...))."""
        rng = np.random.default_rng(seed)
        moving = moving or {}
        pts, nrm, owner, self.names, self.tau = [], [], [], [], []
        bodies = [(o.id, o.vertices, o.faces) for o in scene.obstacles() if o.id not in moving]
        bodies += [(k, *scene.shell[k]) for k in ("Wall", "BackSplash") if len(scene.shell[k][1])]
        for k, (name, v, f) in enumerate(bodies):
            p, n = sample_surface(v, f, spacing, rng, normals=True)
            pts.append(p); nrm.append(n); owner.append(np.full(len(p), k))
            self.names.append(name)
            ext = v.max(0) - v.min(0)
            self.tau.append(max(0.001, min(TOLERANCE, 0.5 * float(ext.min()))))
        self.points = np.concatenate(pts)
        self.normals = np.concatenate(nrm)
        self.owner = np.concatenate(owner)
        self.tau = np.array(self.tau)
        self.count = np.bincount(self.owner)
        order = np.argsort(self.points[:, 0])
        self.points, self.normals, self.owner = self.points[order], self.normals[order], self.owner[order]
        self.faces = np.asarray(faces)
        self.floor_y = float(floor_y)
        up = np.abs(self.normals[:, 1]) >= np.cos(np.radians(MAX_SLOPE_DEG))      # mesh winding varies: use |normal|
        self.support_idx = np.flatnonzero(up)
        self.moving = {}
        for oid, spec in moving.items():
            o = scene.get(oid)
            mp = sample_surface(o.vertices, o.faces, spec.get("spacing", 0.003), rng)
            ext = o.vertices.max(0) - o.vertices.min(0)
            self.moving[oid] = {"points": mp, "vertices": o.vertices, "faces": o.faces, "closed": spec.get("closed", False),
                                "hinged": spec.get("hinged", False), "tau": max(0.001, min(TOLERANCE, 0.5 * float(ext.min())))}

    def _candidates(self, verts, margin=0.01):
        lo, hi = verts.min(0) - margin, verts.max(0) + margin
        a, b = np.searchsorted(self.points[:, 0], [lo[0], hi[0]])
        idx = np.arange(a, b)
        p = self.points[idx]
        keep = (p[:, 1] >= lo[1]) & (p[:, 1] <= hi[1]) & (p[:, 2] >= lo[2]) & (p[:, 2] <= hi[2])
        return idx[keep]

    def frame(self, verts, poses=None):
        """Measures for one frame of the body surface (V, 3); poses: {moving object id: (q, t)}."""
        import pyvista as pv

        from .hands import outward

        poses = poses or {}
        out = {"depth_m": 0.0, "object": None, "floor_depth_m": max(0.0, self.floor_y - float(verts[:, 1].min()))}
        idx = self._candidates(verts)
        pts, own_names, own_tau = [self.points[idx]], [np.array(self.names, dtype=object)[self.owner[idx]]], [self.tau[self.owner[idx]]]
        placed = {}
        lo, hi = verts.min(0) - 0.01, verts.max(0) + 0.01
        for oid, m in self.moving.items():
            if oid not in poses:
                continue
            q, t = poses[oid]
            mp = Q.rotate(np.asarray(q)[None], m["points"]) + np.asarray(t)
            placed[oid] = (Q.rotate(np.asarray(q)[None], m["vertices"]) + np.asarray(t), mp)
            keep = ((mp >= lo) & (mp <= hi)).all(1)
            pts.append(mp[keep]); own_names.append(np.full(keep.sum(), oid, dtype=object)); own_tau.append(np.full(keep.sum(), m["tau"]))
        P, N, T = np.concatenate(pts), np.concatenate(own_names), np.concatenate(own_tau)
        body = pv.PolyData.from_regular_faces(verts, self.faces)
        per = {}
        if len(P):
            sd = pv.PolyData(P).compute_implicit_distance(body)["implicit_distance"]
            inside = np.flatnonzero(sd < -0.001)
            for name in np.unique(N[inside]) if len(inside) else []:
                m = inside[N[inside] == name]
                m = m[np.argsort(sd[m])][:CONFIRM_POINTS]                    # the deepest points of this object
                enc = pv.PolyData(P[m]).select_interior_points(body, check_surface=False)
                sure = m[enc["selected_points"].astype(bool)]
                if not len(sure):
                    continue
                d = float(-sd[sure].min())
                out["depth_any_m"] = max(out.get("depth_any_m", 0.0), d)
                if d >= T[sure[0]]:
                    per[str(name)] = d
        # Closed moving objects against the furniture (furniture points inside the object).
        out["objects_in_furniture"] = {}
        for oid, (mv, mp) in placed.items():
            m = self.moving[oid]
            if not m["closed"]:
                continue
            obj = pv.PolyData.from_regular_faces(mv, outward(mv, m["faces"]))
            cand = self._candidates(mv, margin=0.002)
            if len(cand):
                sdo = pv.PolyData(self.points[cand]).compute_implicit_distance(obj)["implicit_distance"]
                ins = sdo < -0.001
                if ins.any():
                    d = float(-sdo[ins].min())
                    who = self.names[self.owner[cand[ins][np.argmin(sdo[ins])]]]
                    out["objects_in_furniture"][oid] = (who, d)
                    out["depth_any_m"] = max(out.get("depth_any_m", 0.0), d)
                    if d >= m["tau"]:
                        per[f"{oid} in {who}"] = d
            # Support of the object: held by the hand, or resting on an upward-facing surface below its centre.
            near = ((verts >= mv.min(0) - 0.03) & (verts <= mv.max(0) + 0.03)).all(1)
            hand_gap = np.inf
            if near.any():
                hand_gap = float(np.abs(pv.PolyData(verts[near]).compute_implicit_distance(obj)["implicit_distance"]).min())
            centre_y = float(mv[:, 1].mean())
            sup = self.support_idx[(self.points[self.support_idx, 1] < centre_y)]
            sup = sup[np.isin(sup, self._candidates(mv, margin=0.01))]
            rest_gap = np.inf
            if len(sup):
                rest_gap = float(np.abs(pv.PolyData(self.points[sup]).compute_implicit_distance(obj)["implicit_distance"]).min())
            out.setdefault("object_support", {})[oid] = {"hand_gap_m": hand_gap, "rest_gap_m": rest_gap}
        if per:
            worst = max(per, key=per.get)
            out["depth_m"], out["object"], out["objects"] = per[worst], worst, sorted(per)
        # Support: the floor, or an upward-facing furniture surface below the body's centre.
        gap = float(verts[:, 1].min()) - self.floor_y
        centre_y = float(verts[:, 1].mean())
        s = self.support_idx[(self.points[self.support_idx, 1] < centre_y)]
        s = s[np.isin(s, self._candidates(verts, margin=HOLD_FACTOR * TOLERANCE))]
        if len(s):
            d, _ = cKDTree(verts).query(self.points[s], distance_upper_bound=HOLD_FACTOR * TOLERANCE * 2)
            if np.isfinite(d).any():
                gap = min(gap, float(d[np.isfinite(d)].min()))
        out["support_gap_m"] = gap
        out["lowest_m"] = float(verts[:, 1].min()) - self.floor_y
        return out


def object_floating(frames, oid):
    """Floating rate of one moving object: neither held (hand within 10 mm) nor resting (surface within 5 mm)."""
    held, rest, floating = [], [], []
    state = None
    for f in frames:
        s = f.get("object_support", {}).get(oid)
        if s is None:
            continue
        h = s["hand_gap_m"] <= (HOLD_FACTOR if state == "held" else 1.0) * BONDED_TOLERANCE
        r = s["rest_gap_m"] <= (HOLD_FACTOR if state == "resting" else 1.0) * TOLERANCE
        state = "held" if h else ("resting" if r else None)
        held.append(h); rest.append(r); floating.append(not (h or r))
    n = max(len(floating), 1)
    return {"frames": len(floating), "floating_rate": round(float(np.mean(floating)) if floating else 0.0, 4),
            "held_frames": int(np.sum(held)), "resting_frames": int(np.sum(rest)), "floating_frames": int(np.sum(floating)),
            "per_frame_floating": np.asarray(floating, int).tolist()}


def rates(frames):
    """Penetration and floating rates over a list of ContactChecker.frame results."""
    n = len(frames)
    depth = np.array([max(f["depth_m"], f["floor_depth_m"]) for f in frames])
    furn = np.array([f["depth_m"] for f in frames])
    floor = np.array([f["floor_depth_m"] for f in frames])
    gap = np.array([f["support_gap_m"] for f in frames])
    supported, floating = gap[0] <= TOLERANCE, np.zeros(n, bool)
    for i, g in enumerate(gap):
        supported = g <= (HOLD_FACTOR * TOLERANCE if supported else TOLERANCE)
        floating[i] = not supported
    any_depth = np.array([max(f.get("depth_any_m", 0.0), f["floor_depth_m"]) for f in frames])
    objects = {}
    for f in frames:
        for o in f.get("objects", []):
            objects[o] = objects.get(o, 0) + 1
    floor_hits = int((floor >= TOLERANCE).sum())
    if floor_hits:
        objects["Floor"] = floor_hits
    return {
        "frames": n,
        "penetration_rate": round(float(((furn > 0) | (floor >= TOLERANCE)).mean()), 4),
        "penetration_rate_furniture_and_walls": round(float((furn > 0).mean()), 4),
        "penetration_rate_floor": round(float((floor >= TOLERANCE).mean()), 4),
        "deepest_penetration_cm": round(float(depth.max() * 100), 2),
        "penetration_sweep": {f"{t} mm": round(float((any_depth >= t / 1000).mean()), 4) for t in SWEEP_MM},
        "frames_per_object": dict(sorted(objects.items(), key=lambda kv: -kv[1])),
        "floating_rate": round(float(floating.mean()), 4),
        "largest_support_gap_cm": round(float(gap.max() * 100), 2),
        "lowest_body_point_cm": round(float(min(f["lowest_m"] for f in frames) * 100), 2),
        "per_frame": {"penetration_depth_cm": np.round(depth * 100, 2).tolist(), "support_gap_cm": np.round(gap * 100, 2).tolist(),
                      "floating": floating.astype(int).tolist()},
    }
