"""An iTHOR room from hssd/ai2thor-hab as plain meshes, plus a text summary for the agents.

Coordinates: meters, Y up, as in the dataset. Every object is one fixed mesh in this
dataset version (no separate doors or knobs that move); articulation is added later.

    python -m benchmark.kitchen.ithor_scene FloorPlan1        # prints the summary
"""

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import quat as Q
from .glb import merge, read_glb
from .paths import DATA

ITHOR = DATA / "ithor"
# Parts of the room shell that are drawn; the ceiling is kept separately so views from above can drop it.
SHELL_PARTS = ("Floor", "Wall", "BackSplash", "Ceiling")
# Objects that are only light or decoration high up, not furniture a person can bump into.
NOT_OBSTACLES = ("CeilingLight", "LightFixture", "Window", "LightSwitch")
APPLIANCES_WITH_DOOR = ("Fridge", "Microwave", "Dishwasher")


@dataclass
class SceneObject:
    id: str                 # unique id, e.g. "Fridge_1" or "Cabinet_07bf9f23"
    category: str           # e.g. "Fridge", "Cabinet", "Egg"
    template: str           # file name in assets/objects
    vertices: np.ndarray    # world coordinates
    faces: np.ndarray
    color: tuple

    @property
    def bbox(self):
        return self.vertices.min(0), self.vertices.max(0)


@dataclass
class Scene:
    name: str
    shell: dict                       # part name -> (vertices, faces)
    objects: list = field(default_factory=list)

    def get(self, oid):
        for o in self.objects:
            if o.id == oid:
                return o
        raise KeyError(oid)

    def by_category(self, cat):
        return [o for o in self.objects if o.category == cat]

    @property
    def floor_bounds(self):
        v = self.shell["Floor"][0]
        return v.min(0), v.max(0)

    def obstacles(self):
        return [o for o in self.objects if not o.category.startswith(NOT_OBSTACLES)]


def _category(template):
    name = template.split("FloorPlan", 1)[-1]
    name = re.sub(r"^\d+_physics-", "", name)
    name = re.sub(r"(_[0-9a-f]{8}|_\d+|\d+)$", "", name)
    name = name.replace("_", "")
    fixes = {"bin": "GarbageCan", "coffeemachine": "CoffeeMachine", "StandardCounterHeightWidth": "CounterTop",
             "StandardIslandHeight": "KitchenIsland", "UpperCabinets": "UpperCabinets", "ShelvingUnit": "Shelf"}
    return fixes.get(name, name[:1].upper() + name[1:])


def _object_id(template, used):
    oid = re.sub(r"^FloorPlan\d+_physics-", "", template)
    base, k = oid, 1
    while oid in used:
        k += 1
        oid = f"{base}#{k}"
    used.add(oid)
    return oid


def load_scene(name="FloorPlan1"):
    inst = json.loads((ITHOR / name / f"{name}_physics.scene_instance.json").read_text(encoding="utf-8"))
    shell_parts = read_glb(ITHOR / "assets/stages/iTHOR" / f"{name}_physics.glb")
    shell = {}
    for key in SHELL_PARTS:
        shell[key] = merge([p for p in shell_parts if key in p.name.split("/")[1]])
    scene = Scene(name, shell)
    used = set()
    for o in inst["object_instances"]:
        template = o["template_name"].split("/")[-1]
        parts = read_glb(ITHOR / "assets/objects" / f"{template}.glb")
        v, f = merge(parts)
        w, x, y, z = o.get("rotation", [1, 0, 0, 0])            # Habitat stores w first
        r = np.array([x, y, z, w], dtype=np.float64)
        v = Q.rotate(r, v * np.array(o.get("non_uniform_scale", [1, 1, 1]))) + np.array(o["translation"])
        color = parts[0].color if parts else (0.7, 0.7, 0.7, 1.0)
        scene.objects.append(SceneObject(_object_id(template, used), _category(template), template, v, f, color))
    return scene


def _heights_at(v, f, x, z):
    """Heights where the vertical line through (x, z) crosses a triangle mesh."""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    keep = ((np.minimum(np.minimum(a[:, 0], b[:, 0]), c[:, 0]) <= x) & (np.maximum(np.maximum(a[:, 0], b[:, 0]), c[:, 0]) >= x) &
            (np.minimum(np.minimum(a[:, 2], b[:, 2]), c[:, 2]) <= z) & (np.maximum(np.maximum(a[:, 2], b[:, 2]), c[:, 2]) >= z))
    a, b, c = a[keep], b[keep], c[keep]
    if len(a) == 0:
        return np.zeros(0)
    d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(d) > 1e-12
    a, b, c, d = a[ok], b[ok], c[ok], d[ok]
    l1 = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d
    l2 = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
    l3 = 1 - l1 - l2
    inside = (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9)
    return (l1 * a[:, 1] + l2 * b[:, 1] + l3 * c[:, 1])[inside]


def _support_and_container(scene, o):
    """The object whose surface is right under o's centre, and the one whose geometry closes over it."""
    lo, hi = o.bbox
    x, z = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
    below, above = (None, -np.inf), (None, np.inf)
    for c in scene.objects:
        if c is o or c.category.startswith(NOT_OBSTACLES):
            continue
        clo, chi = c.bbox
        if not (clo[0] <= x <= chi[0] and clo[2] <= z <= chi[2]):
            continue
        h = _heights_at(c.vertices, c.faces, x, z)
        hb = h[h <= lo[1] + 0.03]
        ha = h[h >= hi[1] - 0.01]
        if len(hb) and hb.max() > below[1]:
            below = (c, hb.max())
        if len(ha) and ha.min() < above[1] and len(hb):      # roof of the same object that holds it
            above = (c, ha.min())
    support = below[0] if below[0] is not None and lo[1] - below[1] < 0.08 else None
    container = above[0] if above[0] is not None and above[1] - hi[1] < 1.0 else None
    return support, container


def _front_panel(scene, o, max_dist=0.7):
    """A cabinet door, drawer front or fridge that closes off o from the room, if any."""
    lo, hi = o.bbox
    centre = (lo + hi) / 2
    best, best_d = None, max_dist
    for c in scene.objects:
        if c is o or c.category not in ("Cabinet", "Drawer"):
            continue
        clo, chi = c.bbox
        size = chi - clo
        thin = int(np.argmin(size))
        if thin == 1:
            continue
        others = [k for k in (0, 1, 2) if k != thin]
        if all(clo[k] - 0.05 <= centre[k] <= chi[k] + 0.05 for k in others):
            d = abs(centre[thin] - (clo[thin] + chi[thin]) / 2)
            if d < best_d:
                best, best_d = c, d
    return best


def summary(scene: Scene):
    """What an agent needs to know: each object, where it is, how big, and what holds it.

    "on": the object whose surface is directly under it. "inside": the object whose
    geometry also closes over it (shelf, fridge, cabinet). "behind": a cabinet door or
    drawer front in front of it, which has to be opened first. Doors and drawer fronts are
    separate objects in iTHOR ("Cabinet_*", "Drawer_*")."""
    rows = []
    for o in scene.objects:
        lo, hi = o.bbox
        row = {"id": o.id, "category": o.category,
               "center": [round(float(c), 3) for c in (lo + hi) / 2],
               "size": [round(float(s), 3) for s in hi - lo],
               "bottom_y": round(float(lo[1]), 3), "top_y": round(float(hi[1]), 3)}
        small = np.prod(hi - lo) < 0.05
        if small and not o.category.startswith(NOT_OBSTACLES + ("Cabinet", "Drawer")):
            support, container = _support_and_container(scene, o)
            if support is not None:
                row["on"] = support.id
            if container is not None:
                row["inside"] = container.id
                if container.category in APPLIANCES_WITH_DOOR:
                    row["behind"] = f"{container.id} door"
                else:
                    front = _front_panel(scene, o)
                    if front is not None:
                        row["behind"] = front.id
        rows.append(row)
    flo, fhi = scene.floor_bounds
    return {"scene": scene.name, "units": "meters, Y up, floor at y = 0",
            "floor_x_range": [round(float(flo[0]), 2), round(float(fhi[0]), 2)],
            "floor_z_range": [round(float(flo[2]), 2), round(float(fhi[2]), 2)],
            "objects": rows}


if __name__ == "__main__":
    s = load_scene(sys.argv[1] if len(sys.argv) > 1 else "FloorPlan1")
    print(json.dumps(summary(s), indent=1))
