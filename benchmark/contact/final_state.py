"""How the kitchen looks at the last frame: what the reference's end-state conditions are checked on.

Measured once per motion (independent of the tolerance):
  distances_m  exact surface distance (FCL, no cap) between every two of: the task's objects and
               the two hands. A door and its own appliance are skipped.
  doors_deg    each hinged door's opening angle (0 = closed).
  support      for each small task object (one that can be picked up): the object surface highest under
               its footprint (no higher than 3 cm above its lowest point), and the gap. "Egg_1 on Pan_22" needs the pan to be that surface and the two to touch.
"""

import numpy as np

from ..kitchen.ithor_scene import _heights_at
from ..kitchen.world import SMALL_VOLUME
from .fcl_backend import distance, hand_mesh
from .hand_object import ObjectMeshes, hand_faces
from .object_object import same_appliance
from .recording import Recording

BELOW_M = 0.03


def support_below(rec: Recording, oid, f, grid=5):
    """The object surface highest under the object's footprint (a grid of grid x grid vertical rays
    over its box), no higher than BELOW_M above its lowest point, of an object whose own lowest point
    is lower (an egg lying in a pan does not hold the pan up). One ray from the centre is not
    enough: the egg in the fridge overhangs its shelf, and nothing lies straight under its centre."""
    v = rec.vertices_at(oid, f)
    lo, hi = v.min(0), v.max(0)
    xs = np.linspace(lo[0], hi[0], grid + 2)[1:-1]
    zs = np.linspace(lo[2], hi[2], grid + 2)[1:-1]
    best, best_h = None, -np.inf
    for c, (cv, cf) in rec.scene.items():
        if c == oid:
            continue
        w = rec.vertices_at(c, f) if c in rec.poses else cv
        clo, chi = w.min(0), w.max(0)
        if clo[1] >= lo[1] or chi[0] < lo[0] or clo[0] > hi[0] or chi[2] < lo[2] or clo[2] > hi[2]:
            continue
        for x in xs:
            for z in zs:
                if not (clo[0] <= x <= chi[0] and clo[2] <= z <= chi[2]):
                    continue
                h = _heights_at(w, cf, x, z)
                h = h[h <= lo[1] + BELOW_M]
                if len(h) and h.max() > best_h:
                    best, best_h = c, float(h.max())
    return {"id": best, "gap_m": round(float(lo[1] - best_h), 4) if best else None}


def measure(rec: Recording, objects, meshes: ObjectMeshes = None):
    f = rec.frames - 1
    objects = [o for o in objects if o in rec.scene]
    meshes = meshes or ObjectMeshes(rec, objects)
    v = rec.body_vertices[f]
    things = {h: hand_mesh(v, hf) for h, hf in hand_faces(rec).items()}
    for o in objects:
        things[o] = meshes.at(o, f)
    names = list(things)
    dist = {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a.endswith("_hand") and b.endswith("_hand"):
                continue
            if same_appliance(a, b):
                continue
            dist["|".join(sorted((a, b)))] = round(distance(things[a], things[b]), 5)
    doors = {k: round(float(d[f]), 2) for k, d in rec.doors.items()}
    small = [o for o in objects if o not in rec.doors and np.prod(np.ptp(rec.scene[o][0], axis=0)) < SMALL_VOLUME]
    support = {o: support_below(rec, o, f) for o in small}
    return {"frame": f, "distances_m": dist, "doors_deg": doors, "support": support}
