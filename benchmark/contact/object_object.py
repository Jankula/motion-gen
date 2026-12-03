"""Object-object contact: per frame, how far apart the surfaces of two objects are.

Only pairs that can change are measured: at least one of the two objects moves during the
motion (it is carried, or it is a door). Two objects that never move keep the same contact
for the whole motion, so they can never produce an event.

Per pair and frame:
1. Broad phase: the two world boxes, padded by the cap, must overlap.
2. Exact distance between the two surfaces with FCL (fcl_backend.py): 0 when they touch or
   intersect (an egg sunk into a pan).
3. If the two objects did not move relative to each other since the last measured frame, the
   last result is reused.

A door and the object it is cut from ("Fridge_1 door" and "Fridge_1") are one appliance; their
pair is skipped (opening a door is not a touch ending).
Output: {(object id, object id): (F,) distances in metres, inf beyond the cap}, ids sorted.
"""

import numpy as np

from . import paths  # noqa: F401
from .fcl_backend import distance
from .hand_object import CAP, ObjectMeshes
from .recording import Recording


def moving_objects(rec: Recording, tol=1e-6):
    out = []
    for oid, (q, t) in rec.poses.items():
        if oid in rec.scene and (np.abs(q - q[0]).max() > tol or np.abs(t - t[0]).max() > tol):
            out.append(oid)
    return sorted(out)


def same_appliance(a, b):
    return a.startswith(b + " ") or b.startswith(a + " ")


def pairs_to_check(rec: Recording, objects=None):
    moving = moving_objects(rec)
    allowed = set(objects) if objects else set(rec.scene)
    pairs = set()
    for m in moving:
        for o in rec.scene:
            if o != m and not same_appliance(m, o) and (m in allowed and o in allowed):
                pairs.add(tuple(sorted((m, o))))
    return sorted(pairs)


def detect(rec: Recording, objects=None, cap=CAP, meshes=None, progress=False):
    pairs = pairs_to_check(rec, objects)
    need = sorted({o for p in pairs for o in p})
    meshes = meshes or ObjectMeshes(rec, need)
    for o in need:
        if o not in meshes.mesh:
            meshes.mesh.update(ObjectMeshes(rec, [o]).mesh)
            meshes.box.update(ObjectMeshes(rec, [o]).box)
    F = rec.frames
    tracks = {}
    for n, (a, b) in enumerate(pairs):
        track = np.full(F, np.inf)
        last_rel, last_d = None, np.inf
        for f in range(F):
            lo_a, hi_a = meshes.world_box(a, f)
            lo_b, hi_b = meshes.world_box(b, f)
            if (lo_a - cap > hi_b).any() or (hi_a + cap < lo_b).any():
                last_rel = None
                continue
            rel = np.concatenate([*rec.pose_at(a, f), *rec.pose_at(b, f)])
            if last_rel is None or np.abs(rel - last_rel).max() >= 1e-7:
                last_d = distance(meshes.at(a, f), meshes.at(b, f))
                last_rel = rel
            if last_d <= cap:
                track[f] = last_d
        if np.isfinite(track).any():
            tracks[(a, b)] = track
        if progress:
            print(f"  object pair {n + 1}/{len(pairs)} {a} - {b}: closest {np.min(track) * 1000:.1f} mm", flush=True)
    return tracks
