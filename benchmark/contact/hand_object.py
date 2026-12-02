"""Hand-object contact: per frame, how far each hand's surface is from each object's surface.

For each hand (left and right separately) and each frame:
1. Broad phase: only objects whose box (at that frame) comes within the cap of the hand's box.
2. The hand's vertices are moved into the object's rest frame (the inverse of the object's pose),
   so each object's index is built once and never rebuilt.
3. Exact distance from the hand surface (vertices, then dense points near the object) to the
   object surface (geometry.Surface.distance_to). Fingers that went into the object read as
   distance ~0: the surfaces cross. No normal test: iTHOR meshes are open and single-sided, and
   people also touch with the back of the hand.

The whole hand counts: the vertices moved most by the hand and finger joints.
Output: {("left_hand", object id): (F,) distances in metres, inf beyond the cap}.
"""

import numpy as np

from . import paths  # noqa: F401
from .geometry import MeshIndex, Surface
from .recording import Recording

CAP = 0.045         # default: 1.5 x the largest tolerance (30 mm), the largest exit distance used


def object_indexes(rec: Recording, ids=None):
    return {oid: MeshIndex(*rec.scene[oid]) for oid in (ids or rec.scene)}


def world_box(rec: Recording, index: MeshIndex, oid, f):
    """The object's world box at frame f (its rest box corners moved by its pose)."""
    from brickenv import quat as Q
    if oid not in rec.poses:
        return index.lo, index.hi
    q, t = rec.pose_at(oid, f)
    lo, hi = index.lo, index.hi
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    c = Q.rotate(q[None], corners) + t
    return c.min(0), c.max(0)


def hand_surfaces(rec: Recording, spacing=0.002):
    out = {}
    for hand, ids in rec.hands.items():
        mask = np.zeros(rec.body_vertices.shape[1], bool)
        mask[ids] = True
        faces = rec.body_faces[mask[rec.body_faces].all(1)]
        out[hand] = Surface(rec.body_vertices[0], faces, spacing=spacing)
    return out


def detect(rec: Recording, objects=None, cap=CAP, indexes=None, progress=False):
    """Distance tracks for every hand and object (or only `objects`)."""
    from brickenv import quat as Q
    ids = [o for o in (objects or rec.scene) if o in rec.scene]
    indexes = indexes or object_indexes(rec, ids)
    surfaces = hand_surfaces(rec)
    F = rec.frames
    tracks = {}
    for f in range(F):
        v = rec.body_vertices[f]
        for hand, surf in surfaces.items():
            hv = v[rec.hands[hand]]
            h_lo, h_hi = hv.min(0) - cap, hv.max(0) + cap
            for oid in ids:
                lo, hi = world_box(rec, indexes[oid], oid, f)
                if (h_lo > hi).any() or (h_hi < lo).any():
                    continue
                q, t = rec.pose_at(oid, f)
                local = Q.rotate_inv(q[None], v - t)            # the whole body into the object's rest frame
                d = surf.distance_to(local, indexes[oid], cap)
                if np.isfinite(d):
                    tracks.setdefault((hand, oid), np.full(F, np.inf))[f] = d
        if progress and f % 50 == 0:
            print(f"  hand-object frame {f}/{F}", flush=True)
    return tracks
