"""The kitchen and everything that changes in it: the person's motion so far, doors, objects.

World: the iTHOR room with its movable parts (the fridge's lower door on a hinge) and the small
objects that can be picked up. Floor maps and obstacle point sets for a given door angle are
built once and kept.

MotionState: what has happened so far, frame by frame (30 fps): the person's poses (local
joint transforms, SOMA skeleton), MotionBricks' foot contacts, each door's angle, each moved
object's rigid transform, which hand holds what at the end, and the labelled steps. It is saved
after every task, so the next agent starts exactly where the last one ended.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from brickenv import floor_plan as FP
from brickenv import quat as Q
from brickenv.articulation import fridge_lower_door, moved
from brickenv.ithor_scene import NOT_OBSTACLES, Scene, load_scene, summary
from brickenv.pose_solver import Obstacles
from brickenv.soma_skeleton import CLIP_DIR, load_clip

FPS = 30.0
STAND_CLIP = "locomotion/idle/idle_loop_001__A268.bvh"
WALK_CLIP = "locomotion/bs_1d_linear/Neutral_walk_forward_002__A057.bvh"
DOOR_STEP_DEG = 5.0              # floor maps and obstacles are kept per 5 degrees of door angle
SMALL_VOLUME = 0.05              # objects smaller than this (m^3) can be picked up


def standing_pose():
    _, idle = load_clip(CLIP_DIR / STAND_CLIP)
    p, q = idle.frames_at([1.0])
    return p[0], q[0]


def walking_window():
    _, walk = load_clip(CLIP_DIR / WALK_CLIP)
    return walk.frames_at(3.0 + np.arange(4) / FPS)


class World:
    def __init__(self, scene_name="FloorPlan1"):
        self.scene: Scene = load_scene(scene_name)
        hinge = fridge_lower_door(self.scene)
        self.hinges = {hinge.door_id: hinge}
        self.door_rest = {hinge.door_id: self.scene.get(hinge.door_id).vertices.copy()}
        self.rest = {o.id: o.vertices.copy() for o in self.scene.objects}
        self.movable = sorted(o.id for o in self.scene.objects
                              if np.prod(o.bbox[1] - o.bbox[0]) < SMALL_VOLUME and o.id not in self.hinges
                              and not o.category.startswith(NOT_OBSTACLES + ("Cabinet", "Drawer", "StoveKnob", "Burner", "Faucet")))
        self._floor, self._obst = {}, {}

    # ---- the room at one moment -------------------------------------------------------------------
    def set_state(self, doors=None, objects=None):
        """Put doors at their angles {id: deg} and objects at their transforms {id: (q, t)} (others at rest)."""
        doors = doors or {}
        objects = objects or {}
        for oid, h in self.hinges.items():
            self.scene.get(oid).vertices = moved(self.door_rest[oid], *h.pose(float(doors.get(oid, 0.0))))
        for oid in self.movable:
            o = self.scene.get(oid)
            o.vertices = moved(self.rest[oid], *objects[oid]) if oid in objects else self.rest[oid]

    def rest_state(self):
        self.set_state({}, {})

    @staticmethod
    def _key(doors):
        return tuple(sorted((k, round(float(v) / DOOR_STEP_DEG) * DOOR_STEP_DEG) for k, v in (doors or {}).items()))

    def floor_map(self, doors=None, objects=None):
        """Free floor with the doors at their angles (rounded to 5 degrees). Small objects do not block the floor."""
        key = self._key(doors)
        if key not in self._floor:
            self.set_state(dict(key), {})
            self._floor[key] = FP.build_floor_map(self.scene)
            self.rest_state()
        return self._floor[key]

    def obstacles(self, doors=None, objects=None, without=(), carve=()):
        """Furniture, walls, doors (at their angles) and objects (at their places) as points for the
        pose solver's body capsules. without: object ids left out (the one in the hand)."""
        key = (self._key(doors), tuple(sorted(without)), tuple(sorted((k, tuple(np.round(t, 3))) for k, (q, t) in (objects or {}).items())))
        if key not in self._obst:
            self.set_state(doors, objects)
            parts = [(o.vertices, o.faces) for o in self.scene.obstacles() if o.id not in without] + [self.scene.shell["Wall"]]
            self._obst[key] = Obstacles(parts)
            self.rest_state()
            if len(self._obst) > 6:
                self._obst.pop(next(iter(self._obst)))
        obs = self._obst[key]
        if carve:
            o2 = Obstacles.__new__(Obstacles)
            keep = np.ones(len(obs.points), bool)
            for c, r in carve:
                keep &= np.linalg.norm(obs.points - np.asarray(c), axis=1) > r
            o2.points = obs.points[keep]
            from scipy.spatial import cKDTree
            o2.tree = cKDTree(o2.points)
            return o2
        return obs

    def object_centre(self, oid, objects=None, doors=None):
        if oid in self.hinges:
            v = moved(self.door_rest[oid], *self.hinges[oid].pose(float((doors or {}).get(oid, 0.0))))
        elif objects and oid in objects:
            v = moved(self.rest[oid], *objects[oid])
        else:
            v = self.rest[oid]
        return (v.min(0) + v.max(0)) / 2

    def summary(self, state=None):
        """The scene summary (M01) for the room as it is at the end of `state`."""
        if state is not None:
            self.set_state(state.doors_at(-1), state.objects_at(-1))
        s = summary(self.scene)
        self.rest_state()
        for h_id, h in self.hinges.items():
            deg = state.doors_at(-1).get(h_id, 0.0) if state is not None else 0.0
            s.setdefault("doors", []).append({"id": h_id, "hinge_xz": np.round(h.point[[0, 2]], 3).tolist(),
                                              "handle_now": np.round(h.handle_at(deg), 3).tolist(),
                                              "handle_when_closed": np.round(h.handle, 3).tolist(),
                                              "opening_deg_now": round(float(deg), 1), "max_opening_deg": h.max_deg,
                                              "opens": "positive angles swing the handle side out into the room"})
        s["movable_objects"] = self.movable
        return s


@dataclass
class MotionState:
    """Everything that happened so far. Frames at 30 fps; poses are SOMA local transforms."""
    pos: np.ndarray                                   # (F, J, 3)
    quat: np.ndarray                                  # (F, J, 4)
    contacts: np.ndarray                              # (F, 4) MotionBricks foot contacts: heel L, toe L, heel R, toe R
    doors: dict = field(default_factory=dict)         # id -> (F,) degrees
    objects: dict = field(default_factory=dict)       # id -> ((F, 4) q, (F, 3) t) for objects that ever moved
    held: dict = field(default_factory=dict)          # hand -> {"object", "rel_q", "rel_t"} at the last frame
    steps: list = field(default_factory=list)         # [{"task", "label", "start", "end"}]
    fingers: dict = field(default_factory=dict)       # hand -> {finger: curl deg} at the last frame

    @property
    def frames(self):
        return len(self.pos)

    @classmethod
    def start(cls, world: World, xz, heading_deg):
        """The person standing at xz facing heading_deg (0 = +Z, 90 = +X), everything at rest."""
        from brickenv.motionbricks_cpu import face_pose
        p, q = face_pose(*standing_pose(), np.asarray(xz, float), np.radians(heading_deg))
        return cls(p[None], q[None], np.ones((1, 4)), {h: np.zeros(1) for h in world.hinges})

    def doors_at(self, f):
        return {k: float(v[f]) for k, v in self.doors.items()}

    def objects_at(self, f):
        return {k: (q[f], t[f]) for k, (q, t) in self.objects.items()}

    def append(self, piece: "MotionState", task=None):
        """Add a piece that starts one frame after this state's last frame."""
        F0 = self.frames
        self.pos = np.concatenate([self.pos, piece.pos])
        self.quat = np.concatenate([self.quat, piece.quat])
        self.contacts = np.concatenate([self.contacts, piece.contacts])
        for k in set(self.doors) | set(piece.doors):
            a = self.doors.get(k, np.zeros(F0))
            b = piece.doors.get(k, np.full(piece.frames, a[-1]))
            self.doors[k] = np.concatenate([a, b])
        for k in set(self.objects) | set(piece.objects):
            if k in self.objects:
                q0, t0 = self.objects[k]
            else:
                q0, t0 = np.tile(Q.IDENTITY, (F0, 1)), np.zeros((F0, 3))
            if k in piece.objects:
                q1, t1 = piece.objects[k]
            else:
                q1, t1 = np.tile(q0[-1], (piece.frames, 1)), np.tile(t0[-1], (piece.frames, 1))
            self.objects[k] = (np.concatenate([q0, q1]), np.concatenate([t0, t1]))
        for s in piece.steps:
            self.steps.append({**s, "start": s["start"] + F0, "end": s["end"] + F0, **({"task": task} if task is not None else {})})
        self.held = piece.held
        self.fingers = piece.fingers

    def save(self, path):
        path = Path(path)
        arrays = {"pos": self.pos, "quat": self.quat, "contacts": self.contacts}
        for k, v in self.doors.items():
            arrays[f"door::{k}"] = v
        for k, (q, t) in self.objects.items():
            arrays[f"objq::{k}"], arrays[f"objt::{k}"] = q, t
        np.savez_compressed(path.with_suffix(".npz"), **arrays)
        meta = {"frames": self.frames, "fps": FPS, "steps": self.steps, "fingers": self.fingers,
                "held": {h: {"object": v["object"], "rel_q": np.asarray(v["rel_q"]).tolist(), "rel_t": np.asarray(v["rel_t"]).tolist()}
                         for h, v in self.held.items()}}
        path.with_suffix(".json").write_text(json.dumps(meta, indent=1))

    @classmethod
    def load(cls, path):
        path = Path(path)
        d = np.load(path.with_suffix(".npz"))
        meta = json.loads(path.with_suffix(".json").read_text())
        doors = {k.split("::", 1)[1]: d[k] for k in d.files if k.startswith("door::")}
        objects = {k.split("::", 1)[1]: (d[k], d["objt::" + k.split("::", 1)[1]]) for k in d.files if k.startswith("objq::")}
        held = {h: {"object": v["object"], "rel_q": np.array(v["rel_q"]), "rel_t": np.array(v["rel_t"])} for h, v in meta["held"].items()}
        return cls(d["pos"], d["quat"], d["contacts"], doors, objects, held, meta["steps"], meta.get("fingers", {}))

    def tail(self, n=4):
        """The last n frames as a MotionBricks context (pos, quat)."""
        idx = np.clip(np.arange(self.frames - n, self.frames), 0, None)
        return self.pos[idx].copy(), self.quat[idx].copy()
