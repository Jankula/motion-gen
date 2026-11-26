"""Physical measurements of a hand-object grasp (no ground truth needed).

  penetration_max_mm      deepest hand vertex inside the object
  verts_pen_over_2mm      hand vertices deeper than 2 mm (ContactOpt allows 2 mm as soft tissue)
  intersection_cm3        volume inside both hand and object (paper metric, 2 mm voxel grid)
  coverage_pct            % of hand vertices within +-2 mm of the object surface (paper metric)
  parts_in_contact        which of thumb/index/middle/ring/pinky/palm have a vertex within 2 mm or inside
  fingertip_gap_mm        per finger, distance of the closest distal-segment vertex to the surface (negative = inside)
  force_closure, epsilon  Ferrari-Canny grasp quality from the contact points (friction 0.5, 8-sided cones);
                          epsilon = radius of the largest wrench ball inside the grasp wrench space (0 = no closure)
"""
import numpy as np
import trimesh
from scipy.spatial import ConvexHull, QhullError

# MANO vertex groups, from the skinning weights (dominant joint per vertex), MANO joint order:
# 0 wrist, 1-3 index, 4-6 middle, 7-9 pinky, 10-12 ring, 13-15 thumb
_PARTS = {'index': [1, 2, 3], 'middle': [4, 5, 6], 'pinky': [7, 8, 9], 'ring': [10, 11, 12], 'thumb': [13, 14, 15], 'palm': [0]}
_DISTAL = {'index': 3, 'middle': 6, 'pinky': 9, 'ring': 12, 'thumb': 15}
_dominant = None


def _dominant_joint():
    global _dominant
    if _dominant is None:
        import mano_file
        _dominant = np.argmax(mano_file.load_mano('right')['weights'], axis=1)
    return _dominant


EXACT = False     # True: trimesh exact signed distance / ray containment (slow, used to cross-check)


def _nn_normal_depth(verts, normals, pts, chunk=4096):
    """Depth of pts below the surface, measured along the normal of the nearest surface vertex.
    Positive = inside. Same approximation as ContactOpt's penetration cost."""
    import torch
    V, N, P = (torch.tensor(np.array(a), dtype=torch.float64) for a in (verts, normals, pts))
    out = []
    for s in range(0, len(P), chunk):
        idx = torch.cdist(P[s:s + chunk], V).min(1).indices
        out.append(((V[idx] - P[s:s + chunk]) * N[idx]).sum(1))
    return torch.cat(out).numpy()


def signed_depth(obj_mesh, pts):
    """Positive = inside the object (metres)."""
    if EXACT:
        return trimesh.proximity.signed_distance(obj_mesh, pts)
    return _nn_normal_depth(obj_mesh.vertices, obj_mesh.vertex_normals, pts)


def _contains(mesh, pts):
    if EXACT:
        return mesh.contains(pts)
    return _nn_normal_depth(mesh.vertices, mesh.vertex_normals, pts) > 0


def intersection_volume(hand_mesh, obj_mesh, pitch=0.002):
    lo = np.maximum(hand_mesh.bounds[0], obj_mesh.bounds[0])
    hi = np.minimum(hand_mesh.bounds[1], obj_mesh.bounds[1])
    if np.any(hi <= lo):
        return 0.0
    g = np.stack(np.meshgrid(*[np.arange(a + pitch / 2, b, pitch) for a, b in zip(lo, hi)], indexing='ij'), -1).reshape(-1, 3)
    if len(g) == 0:
        return 0.0
    inside = _contains(obj_mesh, g)
    if inside.any():
        inside[inside] = _contains(hand_mesh, g[inside])
    return inside.sum() * pitch ** 3 * 1e6      # cm^3


def _fps(pts, k):
    if len(pts) <= k:
        return np.arange(len(pts))
    sel = [0]
    d = np.linalg.norm(pts - pts[0], axis=1)
    for _ in range(k - 1):
        sel.append(int(np.argmax(d)))
        d = np.minimum(d, np.linalg.norm(pts - pts[sel[-1]], axis=1))
    return np.array(sel)


def ferrari_canny(points, inward_normals, centre, mu=0.5, n_edges=8, max_points=40):
    if len(points) < 2:
        return False, 0.0
    idx = _fps(points, max_points)
    p, n = points[idx], inward_normals[idx]
    rho = np.linalg.norm(points - centre, axis=1).max()     # torque scale
    wrenches = []
    for pi, ni in zip(p, n):
        a = np.cross(ni, [1, 0, 0]) if abs(ni[0]) < 0.9 else np.cross(ni, [0, 1, 0])
        a /= np.linalg.norm(a)
        b = np.cross(ni, a)
        for t in np.linspace(0, 2 * np.pi, n_edges, endpoint=False):
            f = ni + mu * (np.cos(t) * a + np.sin(t) * b)
            f /= np.linalg.norm(f)
            wrenches.append(np.concatenate([f, np.cross(pi - centre, f) / rho]))
    W = np.array(wrenches)
    try:
        hull = ConvexHull(W)
    except (QhullError, ValueError):
        return False, 0.0
    # facet equations: normal . x + offset <= 0 inside; distance of origin = -offset
    dist = -hull.equations[:, -1]
    eps = float(dist.min())
    return bool(eps > 0), max(eps, 0.0)


def measure(hand_verts, hand_faces, obj_verts, obj_faces, contact_thresh=0.002):
    obj = trimesh.Trimesh(obj_verts, obj_faces, process=False)
    hand = trimesh.Trimesh(hand_verts, hand_faces, process=False)
    depth = signed_depth(obj, hand_verts)                       # + inside
    dom = _dominant_joint()
    out = {}
    out['penetration_max_mm'] = float(max(depth.max(), 0) * 1000)
    out['verts_pen_over_2mm'] = int((depth > 0.002).sum())
    out['intersection_cm3'] = float(intersection_volume(hand, obj))
    out['coverage_pct'] = float((np.abs(depth) <= 0.002).mean() * 100)
    touching = depth > -contact_thresh
    parts = {}
    for part, joints in _PARTS.items():
        parts[part] = bool(touching[np.isin(dom, joints)].any())
    out['parts_in_contact'] = [k for k, v in parts.items() if v]
    out['n_fingers_in_contact'] = sum(parts[k] for k in _DISTAL)
    out['fingertip_gap_mm'] = {k: float(-depth[dom == j].max() * 1000) for k, j in _DISTAL.items()}
    # contact points for grasp quality: object surface points nearest to touching hand vertices
    if touching.sum() >= 2:
        import torch
        idx = torch.cdist(torch.tensor(hand_verts[touching], dtype=torch.float64), torch.tensor(np.asarray(obj.vertices), dtype=torch.float64)).min(1).indices.numpy()
        cp, normals_in = obj.vertices[idx], -obj.vertex_normals[idx]
        fc, eps = ferrari_canny(cp, normals_in, obj.center_mass if obj.is_watertight else obj_verts.mean(0))
    else:
        fc, eps = False, 0.0
    out['force_closure'] = fc
    out['epsilon'] = eps
    return out
