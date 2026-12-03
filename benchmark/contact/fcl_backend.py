"""Mesh-to-mesh distance with FCL (python-fcl), the engine both detectors use.

FCL keeps a bounding-volume tree (OBB/RSS) per mesh and walks the two trees together, so it finds
the exact closest pair of triangles without sampling anything. Meshes that touch or intersect
give 0 (checked in tests/test_geometry.py, which also compares FCL with our own exact search in
geometry.py on random placements).

FclMesh: a mesh in its own (rest) frame; set_pose moves it rigidly (an object at frame f).
hand_mesh: a skinned hand's surface at one frame, built fresh (about 1,400 triangles: cheap).
"""

import fcl
import numpy as np

from .geometry import clean

_REQ = fcl.DistanceRequest()


def _bvh(vertices, faces):
    v, f = clean(vertices, faces)
    m = fcl.BVHModel()
    m.beginModel(len(v), len(f))
    m.addSubModel(np.ascontiguousarray(v, np.float64), np.ascontiguousarray(f, np.int32))
    m.endModel()
    return m


def quat_to_matrix(q):
    """Rotation matrix of a quaternion (x, y, z, w), the convention of kitchen/quat.py."""
    x, y, z, w = np.asarray(q, np.float64) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


class FclMesh:
    def __init__(self, vertices, faces):
        self.obj = fcl.CollisionObject(_bvh(vertices, faces), fcl.Transform())

    def set_pose(self, q, t):
        self.obj.setTransform(fcl.Transform(quat_to_matrix(q), np.asarray(t, np.float64)))
        return self


def hand_mesh(vertices, faces):
    """A CollisionObject for a hand surface already in world coordinates."""
    used = np.unique(faces)
    remap = np.full(int(used.max()) + 1, -1, np.int64)
    remap[used] = np.arange(len(used))
    return fcl.CollisionObject(_bvh(vertices[used], remap[faces]), fcl.Transform())


def distance(a, b):
    """Exact surface distance between two CollisionObjects (0 when they touch or intersect)."""
    d = fcl.distance(a, b, _REQ, fcl.DistanceResult())
    return max(float(d), 0.0)


_REQ_POINTS = fcl.DistanceRequest(enable_nearest_points=True)
_REQ_CONTACT = fcl.CollisionRequest(enable_contact=True, num_max_contacts=200)


def contact_point(a, b):
    """(distance, world point) where two meshes are closest: the midpoint of the two nearest points,
    or, when they intersect, the mean of the triangle intersection points."""
    res = fcl.DistanceResult()
    d = fcl.distance(a, b, _REQ_POINTS, res)
    if d > 0:
        p, q = res.nearest_points
        return float(d), (np.asarray(p) + np.asarray(q)) / 2
    cr = fcl.CollisionResult()
    fcl.collide(a, b, _REQ_CONTACT, cr)
    if cr.contacts:
        return 0.0, np.mean([c.pos for c in cr.contacts], axis=0)
    p, q = res.nearest_points
    return 0.0, (np.asarray(p) + np.asarray(q)) / 2
