"""Hand-object contact: per frame, how far each hand's surface is from each object's surface.

For each hand (left and right separately) and each frame:
1. Broad phase: only objects whose box (at that frame) comes within the cap of the hand's box.
2. Exact distance between the hand's surface (built fresh each frame) and the object's surface
   (built once, moved by its pose), with FCL (fcl_backend.py). Fingers that went into the object
   read as 0: the surfaces intersect. No normal test: iTHOR meshes are open and single-sided, and
   people also touch with the back of the hand.

The whole hand counts: the vertices moved most by the hand and finger joints.
Output: {("left_hand", object id): (F,) distances in metres, inf beyond the cap}.
"""

import numpy as np

from . import paths  # noqa: F401
from .fcl_backend import FclMesh, distance, hand_mesh
from .recording import Recording

CAP = 0.045         # default: 1.5 x the largest tolerance (30 mm), the largest exit distance used


class ObjectMeshes:
    """Each object's FCL mesh (built once, in its rest frame) and its rest box."""

    def __init__(self, rec: Recording, ids=None):
        self.rec = rec
        self.mesh = {}
        self.box = {}
        for oid in (ids or rec.scene):
            v, f = rec.scene[oid]
            self.mesh[oid] = FclMesh(v, f)
            self.box[oid] = (v.min(0), v.max(0))

    def at(self, oid, f):
        """The object's mesh moved to frame f."""
        return self.mesh[oid].set_pose(*self.rec.pose_at(oid, f)).obj

    def world_box(self, oid, f):
        from brickenv import quat as Q
        lo, hi = self.box[oid]
        if oid not in self.rec.poses:
            return lo, hi
        q, t = self.rec.pose_at(oid, f)
        corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        c = Q.rotate(q[None], corners) + t
        return c.min(0), c.max(0)


def hand_faces(rec: Recording):
    out = {}
    for hand, ids in rec.hands.items():
        mask = np.zeros(rec.body_vertices.shape[1], bool)
        mask[ids] = True
        out[hand] = rec.body_faces[mask[rec.body_faces].all(1)]
    return out


def detect(rec: Recording, objects=None, cap=CAP, meshes=None, progress=False):
    """Distance tracks for every hand and object (or only `objects`)."""
    ids = [o for o in (objects or rec.scene) if o in rec.scene]
    meshes = meshes or ObjectMeshes(rec, ids)
    faces = hand_faces(rec)
    F = rec.frames
    tracks = {}
    for f in range(F):
        v = rec.body_vertices[f]
        for hand, hf in faces.items():
            hv = v[np.unique(hf)]
            h_lo, h_hi = hv.min(0) - cap, hv.max(0) + cap
            hand_obj = None
            for oid in ids:
                lo, hi = meshes.world_box(oid, f)
                if (h_lo > hi).any() or (h_hi < lo).any():
                    continue
                hand_obj = hand_obj or hand_mesh(v, hf)
                d = distance(hand_obj, meshes.at(oid, f))
                if d <= cap:
                    tracks.setdefault((hand, oid), np.full(F, np.inf))[f] = d
        if progress and f % 100 == 0:
            print(f"  hand-object frame {f}/{F}", flush=True)
    return tracks
