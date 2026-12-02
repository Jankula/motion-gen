"""Object-object contact: per frame, how far apart the surfaces of two objects are.

Only pairs that can change are measured: at least one of the two objects moves during the
motion (it is carried, or it is a door). Two objects that never move keep the same contact
for the whole motion, so they can never produce an event.

Per pair and frame:
1. Broad phase: the two world boxes, padded by the cap, must overlap.
2. The smaller object (by surface area) is refined down to 2 mm pieces where it comes near (geometry.Surface)
   after being moved into the larger object's rest frame; exact distance to the larger
   object's surface (geometry.MeshIndex). Crossing surfaces (an egg sunk into a pan) read as ~0.
3. If the two objects did not move relative to each other since the last measured frame, the
   last result is reused.

A door and the object it is cut from ("Fridge_1 door" and "Fridge_1") are one appliance; their
pair is skipped (opening a door is not a touch ending).
Output: {(object id, object id): (F,) distances in metres, inf beyond the cap}, ids sorted.
"""

import numpy as np

from . import paths  # noqa: F401
from .geometry import MeshIndex, Surface
from .hand_object import CAP, object_indexes, world_box
from .recording import Recording


def moving_objects(rec: Recording, tol=1e-6):
    out = []
    for oid, (q, t) in rec.poses.items():
        if oid in rec.scene and (np.abs(q - q[0]).max() > tol or np.abs(t - t[0]).max() > tol):
            out.append(oid)
    return sorted(out)


def same_appliance(a, b):
    return a.startswith(b + " ") or b.startswith(a + " ")


def _area(v, f):
    return float(np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1).sum() / 2)


def _surface(rec: Recording, oid, spacing):
    v, f = rec.scene[oid]
    return v, Surface(v, f, spacing=spacing)


def pairs_to_check(rec: Recording, objects=None):
    moving = moving_objects(rec)
    allowed = set(objects) if objects else set(rec.scene)
    pairs = set()
    for m in moving:
        for o in rec.scene:
            if o != m and not same_appliance(m, o) and (m in allowed and o in allowed):
                pairs.add(tuple(sorted((m, o))))
    return sorted(pairs)


def detect(rec: Recording, objects=None, cap=CAP, indexes=None, spacing=0.002, progress=False):
    from brickenv import quat as Q
    pairs = pairs_to_check(rec, objects)
    need = sorted({o for p in pairs for o in p})
    indexes = indexes or {}
    for o in need:
        if o not in indexes:
            indexes[o] = MeshIndex(*rec.scene[o])
    area = {o: _area(*rec.scene[o]) for o in need}
    surfaces = {}
    F = rec.frames
    tracks = {}
    for n, (a, b) in enumerate(pairs):
        small, big = (a, b) if area[a] <= area[b] else (b, a)
        track = np.full(F, np.inf)
        last_rel, last_d = None, np.inf
        for f in range(F):
            lo_a, hi_a = world_box(rec, indexes[a], a, f)
            lo_b, hi_b = world_box(rec, indexes[b], b, f)
            if (lo_a - cap > hi_b).any() or (hi_a + cap < lo_b).any():
                last_rel = None
                continue
            qs, ts = rec.pose_at(small, f)
            qb, tb = rec.pose_at(big, f)
            rel = np.concatenate([qs, ts, qb, tb])
            if last_rel is not None and np.abs(rel - last_rel).max() < 1e-7:
                track[f] = last_d
                continue
            if small not in surfaces:                       # built only once a pair comes near
                surfaces[small] = _surface(rec, small, spacing)
            sv, surf = surfaces[small]
            world = Q.rotate(qs[None], sv) + ts
            local = Q.rotate_inv(qb[None], world - tb)
            last_d = surf.distance_to(local, indexes[big], cap)
            last_rel = rel
            track[f] = last_d
        if np.isfinite(track).any():
            tracks[(a, b)] = track
        if progress:
            print(f"  object pair {n + 1}/{len(pairs)} {a} - {b}: closest {np.min(track) * 1000:.1f} mm", flush=True)
    return tracks
