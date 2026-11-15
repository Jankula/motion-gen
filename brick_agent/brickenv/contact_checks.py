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

Two of DyCraft's rules are not used, which makes our rates stricter or equal: pairs that
already overlap in the first frame are not exempted, and every frame counts (the person
breathes and sways, so the body is always moving by DyCraft's definition).
"""

import numpy as np
from scipy.spatial import cKDTree

from .floor_plan import sample_surface
from .ithor_scene import Scene

TOLERANCE = 0.005
HOLD_FACTOR = 1.5
MAX_SLOPE_DEG = 75.0
SWEEP_MM = (1, 2, 5, 10, 20, 50)
CONFIRM_POINTS = 50          # per object and frame, the deepest points get the second inside test


class ContactChecker:
    def __init__(self, scene: Scene, faces, floor_y=0.0, spacing=0.01, seed=0):
        rng = np.random.default_rng(seed)
        pts, nrm, owner, self.names, self.tau = [], [], [], [], []
        bodies = [(o.id, o.vertices, o.faces) for o in scene.obstacles()]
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

    def _candidates(self, verts, margin=0.01):
        lo, hi = verts.min(0) - margin, verts.max(0) + margin
        a, b = np.searchsorted(self.points[:, 0], [lo[0], hi[0]])
        idx = np.arange(a, b)
        p = self.points[idx]
        keep = (p[:, 1] >= lo[1]) & (p[:, 1] <= hi[1]) & (p[:, 2] >= lo[2]) & (p[:, 2] <= hi[2])
        return idx[keep]

    def frame(self, verts):
        """Measures for one frame of the body surface (V, 3)."""
        import pyvista as pv

        out = {"depth_m": 0.0, "object": None, "floor_depth_m": max(0.0, self.floor_y - float(verts[:, 1].min()))}
        idx = self._candidates(verts)
        body = pv.PolyData.from_regular_faces(verts, self.faces)
        if len(idx):
            sd = pv.PolyData(self.points[idx]).compute_implicit_distance(body)["implicit_distance"]
            inside = sd < -0.001
            if inside.any():
                cand, depth = idx[inside], -sd[inside]
                per = {}
                for o in np.unique(self.owner[cand]):
                    m = np.flatnonzero(self.owner[cand] == o)
                    m = m[np.argsort(-depth[m])][:CONFIRM_POINTS]           # the deepest points of this object
                    enc = pv.PolyData(self.points[cand[m]]).select_interior_points(body, check_surface=False)
                    sure = m[enc["selected_points"].astype(bool)]
                    if not len(sure):
                        continue
                    d = float(depth[sure].max())
                    out["depth_any_m"] = max(out.get("depth_any_m", 0.0), d)
                    whole = (self.owner[cand] == o).sum() >= self.count[o]
                    if d >= self.tau[o] or whole:
                        per[self.names[o]] = d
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
