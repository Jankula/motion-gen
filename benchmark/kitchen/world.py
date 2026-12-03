"""The kitchen as the benchmark needs it (from brick_agent/agentenv/world.py, trimmed).

Kitchen: the iTHOR room, the fridge's lower door cut out and put on a hinge, and the small
objects that can be picked up. summary() is the text the reference agents read.
load_motion_state(): reads the agent pipeline's motion files (after_task_NN.npz + .json).
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .articulation import fridge_lower_door, moved
from .ithor_scene import NOT_OBSTACLES, Scene, load_scene, summary

FPS = 30.0
SMALL_VOLUME = 0.05              # objects smaller than this (m^3) can be picked up


class Kitchen:
    def __init__(self, scene_name="FloorPlan1"):
        self.scene: Scene = load_scene(scene_name)
        hinge = fridge_lower_door(self.scene)
        self.hinges = {hinge.door_id: hinge}
        self.movable = sorted(o.id for o in self.scene.objects
                              if np.prod(o.bbox[1] - o.bbox[0]) < SMALL_VOLUME and o.id not in self.hinges
                              and not o.category.startswith(NOT_OBSTACLES + ("Cabinet", "Drawer", "StoveKnob", "Burner", "Faucet")))

    def summary(self):
        """The scene summary at rest (doors closed, objects in place)."""
        s = summary(self.scene)
        for h_id, h in self.hinges.items():
            s.setdefault("doors", []).append({"id": h_id, "hinge_xz": np.round(h.point[[0, 2]], 3).tolist(),
                                              "handle_when_closed": np.round(h.handle, 3).tolist(),
                                              "max_opening_deg": h.max_deg,
                                              "opens": "positive angles swing the handle side out into the room"})
        s["movable_objects"] = self.movable
        return s


@dataclass
class MotionState:
    """A pipeline motion: 30 fps, SOMA local transforms, door angles and moved objects' transforms."""
    pos: np.ndarray                                   # (F, J, 3)
    quat: np.ndarray                                  # (F, J, 4)
    doors: dict = field(default_factory=dict)         # id -> (F,) degrees
    objects: dict = field(default_factory=dict)       # id -> ((F, 4) q, (F, 3) t) for objects that ever moved
    steps: list = field(default_factory=list)         # [{"task", "label", "start", "end"}]

    @property
    def frames(self):
        return len(self.pos)


def load_motion_state(path):
    path = Path(path)
    d = np.load(path.with_suffix(".npz"))
    meta_file = path.with_suffix(".json")
    meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
    doors = {k.split("::", 1)[1]: d[k] for k in d.files if k.startswith("door::")}
    objects = {k.split("::", 1)[1]: (d[k], d["objt::" + k.split("::", 1)[1]]) for k in d.files if k.startswith("objq::")}
    return MotionState(d["pos"], d["quat"], doors, objects, meta.get("steps", []))


__all__ = ["FPS", "Kitchen", "MotionState", "load_motion_state", "moved"]
