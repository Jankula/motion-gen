"""Moving parts and moving objects in an iTHOR room.

In the Habitat version of iTHOR every object is one fixed mesh: the fridge door cannot open.
The fridge's doors are, however, separate pieces inside its mesh (front panel, inner panel,
handle, door bins). We cut the pieces of a door out by where they lie, make them a new object,
and turn it about a vertical hinge.

Moving things are described per frame by a rigid transform (rotation XYZW, translation)
applied to their resting vertices: x_world(t) = rotate(q(t), x_rest) + t(t).
"""

from dataclasses import dataclass

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from . import quat as Q
from .ithor_scene import Scene, SceneObject


@dataclass
class Hinge:
    door_id: str
    point: np.ndarray        # a point on the hinge axis (world)
    axis: np.ndarray         # unit axis; positive angles open the door
    handle: np.ndarray       # middle of the handle (world, door closed)
    max_deg: float

    def pose(self, deg):
        """Rigid transform (q, t) of the door at an opening angle in degrees (scalar or array)."""
        q = Q.from_axis_angle(np.broadcast_to(self.axis, np.shape(deg) + (3,)), np.radians(deg))
        t = self.point - Q.rotate(q, np.broadcast_to(self.point, np.shape(deg) + (3,)))
        return q, t

    def handle_at(self, deg):
        q, t = self.pose(deg)
        return Q.rotate(q, np.broadcast_to(self.handle, np.shape(deg) + (3,))) + t

    def angle_of(self, point):
        """Opening angle (degrees) at which the handle is closest to `point` (projected on the hinge plane)."""
        a = self.axis
        r0 = self.handle - self.point
        r0 = r0 - (r0 @ a) * a
        r1 = np.asarray(point, float) - self.point
        r1 = r1 - (r1 @ a)[..., None] * a if r1.ndim > 1 else r1 - (r1 @ a) * a
        cross = np.cross(r0, r1) @ a
        return np.degrees(np.arctan2(cross, r1 @ r0))


def _components(v, f, weld=1e-4):
    key = np.round(v / weld).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    ff = inv[f]
    n = inv.max() + 1
    e = np.concatenate([ff[:, [0, 1]], ff[:, [1, 2]]])
    _, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
    return lab[ff[:, 0]]


def _keep(v, f, mask_faces):
    ff = f[mask_faces]
    used, inv = np.unique(ff.ravel(), return_inverse=True)
    return v[used], inv.reshape(-1, 3)


def cut_door(scene: Scene, obj_id, region_lo, region_hi, hinge_point, handle_region, max_deg=100.0, name=None):
    """Cut the pieces of `obj_id` lying wholly inside the box [region_lo, region_hi] into a new door object.

    hinge_point: (x, z) of the vertical hinge axis. handle_region: (lo, hi) box of the handle pieces,
    whose centre is the handle point. The positive opening direction moves the handle away from
    the object's centre. Returns the Hinge; the scene is changed in place."""
    o = scene.get(obj_id)
    v, f = o.vertices, o.faces
    comp = _components(v, f)
    lo, hi = np.asarray(region_lo, float), np.asarray(region_hi, float)
    in_door = np.zeros(len(f), bool)
    for c in np.unique(comp):
        m = comp == c
        pv = v[f[m].ravel()]
        if (pv.min(0) >= lo).all() and (pv.max(0) <= hi).all():
            in_door |= m
    dv, df = _keep(v, f, in_door)
    bv, bf = _keep(v, f, ~in_door)
    o.vertices, o.faces = bv, bf
    door = SceneObject(name or f"{obj_id} door", "FridgeDoor", o.template, dv, df, o.color)
    scene.objects.append(door)
    hlo, hhi = (np.asarray(x, float) for x in handle_region)
    hm = (dv >= hlo).all(1) & (dv <= hhi).all(1)
    handle = dv[hm].mean(0) if hm.any() else (hlo + hhi) / 2
    point = np.array([hinge_point[0], 0.0, hinge_point[1]])
    axis = np.array([0.0, 1.0, 0.0])
    h = Hinge(door.id, point, axis, handle, max_deg)
    centre = (o.vertices.min(0) + o.vertices.max(0)) / 2
    test = h.handle_at(30.0)
    if np.linalg.norm((test - centre)[[0, 2]]) < np.linalg.norm((handle - centre)[[0, 2]]):
        h.axis = -axis
    return h


GRIP_HEIGHT = 0.95       # where on the 1 m tall handle bar the hand takes it


def fridge_lower_door(scene: Scene):
    """The lower door of FloorPlan1's fridge (doors face world -X; hinge on the low-z side).

    The box and hinge are read off the fridge's pieces (see the M03 report): front and inner
    panels x 1.685-1.845, door bins up to x 1.854, heights 0.12-1.17 m; the handle is the
    vertical bar at z 1.47-1.52. The hinge axis runs along the door's back edge on the
    other side (x 1.843, z 0.59)."""
    h = cut_door(scene, "Fridge_1", (1.66, 0.10, 0.57), (1.86, 1.17, 1.59), (1.843, 0.59),
                 ((1.67, 0.15, 1.46), (1.73, 1.13, 1.53)), name="Fridge_1 door")
    h.handle[1] = GRIP_HEIGHT
    return h


def moved(vertices, q, t):
    """Vertices (V, 3) under a rigid transform q (4,), t (3,)."""
    return Q.rotate(np.asarray(q)[None], np.asarray(vertices)) + np.asarray(t)
