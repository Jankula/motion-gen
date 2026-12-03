"""A motion in the one form the contact detectors read, whatever method made it.

Recording:
  fps
  body_vertices  (F, V, 3) the person's surface in world coordinates (metres, Y up)
  body_faces     (T, 3)
  hands          {"left_hand": vertex ids, "right_hand": vertex ids}
  scene          {object id: (rest vertices (N, 3) world, faces (M, 3))}  every object of the room
  poses          {object id: ((F, 4) quaternion xyzw, (F, 3) translation)} for objects that move;
                 an object's vertices at frame f are rotate(q[f], rest) + t[f]. Others stay at rest.

The detectors use only this: geometry, never a method's own "the hand holds the egg" flags.

Loaders for our own outputs:
  from_motion_state(path)  agent pipeline runs (brick_agent/runs/<ID>/motion/after_task_NN.npz; reader in kitchen/world.py)
  from_m03(path)           brick_agent/runs/M03-egg-to-pan/motion.npz
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..kitchen import quat as Q

HAND_JOINT_PREFIX = {"left_hand": "LeftHand", "right_hand": "RightHand"}
SKIP_CATEGORIES = ("CeilingLight", "LightFixture", "Window", "LightSwitch")   # out of reach, never touched


@dataclass
class Recording:
    fps: float
    body_vertices: np.ndarray
    body_faces: np.ndarray
    hands: dict
    scene: dict
    poses: dict
    categories: dict
    doors: dict              # door id -> (F,) opening angle in degrees (0 = closed)

    @property
    def frames(self):
        return len(self.body_vertices)

    def vertices_at(self, oid, f):
        v, _ = self.scene[oid]
        if oid not in self.poses:
            return v
        q, t = self.poses[oid]
        return Q.rotate(q[f][None], v) + t[f]

    def pose_at(self, oid, f):
        """(q, t) of an object at frame f (identity if it never moves)."""
        if oid not in self.poses:
            return np.array([0.0, 0.0, 0.0, 1.0]), np.zeros(3)
        q, t = self.poses[oid]
        return q[f], t[f]


def _scene_and_body():
    from ..kitchen.soma_body import SomaBody
    from ..kitchen.world import Kitchen
    world = Kitchen()
    scene = {o.id: (o.vertices.copy(), o.faces.copy()) for o in world.scene.objects if not o.category.startswith(SKIP_CATEGORIES)}
    cats = {o.id: o.category for o in world.scene.objects}
    body = SomaBody(sole_lift=True)                       # as the pipeline and its renderer use it
    return world, scene, cats, body


def hand_vertex_ids(body):
    """Body vertices that the hand and finger joints move most (skinning weights)."""
    w = body.layer.public_skinning_weights()
    w = (w.cpu().numpy() if hasattr(w, "cpu") else np.asarray(w))[:, 1:]
    joint = np.array(body.skel.names, dtype=object)[w.argmax(1)]
    return {h: np.flatnonzero([str(j).startswith(p) for j in joint]) for h, p in HAND_JOINT_PREFIX.items()}


def _door_poses(world, door_deg):
    out = {}
    for did, deg in door_deg.items():
        q, t = world.hinges[did].pose(np.asarray(deg, float))
        out[did] = (np.asarray(q), np.asarray(t))
    return out


def from_motion_state(path) -> Recording:
    from ..kitchen.world import FPS, load_motion_state
    st = load_motion_state(Path(path))
    world, scene, cats, body = _scene_and_body()
    poses = _door_poses(world, st.doors)
    poses.update({k: (np.asarray(q), np.asarray(t)) for k, (q, t) in st.objects.items()})
    doors = {k: np.asarray(v, float) for k, v in st.doors.items()}
    return Recording(FPS, body.vertices(st.pos, st.quat), body.faces, hand_vertex_ids(body), scene, poses, cats, doors)


def from_m03(path) -> Recording:
    d = np.load(Path(path))
    world, scene, cats, body = _scene_and_body()
    poses = _door_poses(world, {"Fridge_1 door": d["door_deg"]})
    poses["Egg_1"] = (d["egg_q"], d["egg_t"])
    doors = {"Fridge_1 door": np.asarray(d["door_deg"], float)}
    return Recording(float(d["fps"]), body.vertices(d["pos"], d["quat"]), body.faces, hand_vertex_ids(body), scene, poses, cats, doors)


def load(path) -> Recording:
    """Pick the loader from the file's contents."""
    path = Path(path)
    npz = path if path.suffix == ".npz" else path.with_suffix(".npz")
    keys = np.load(npz).files
    if "egg_q" in keys:
        return from_m03(npz)
    return from_motion_state(npz)
