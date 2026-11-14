"""The SOMA skeleton and motion clips, read from MotionBricks' BVH files.

The BVH files hold the full 77-joint SOMA skeleton (body, face and fingers) under an
extra joint called Root. Root never moves in any bundled clip, so we drop it and
make Hips the root, as MotionBricks' own skeleton does. Units become meters, the
model space is Y up, and poses are local joint transforms (position, XYZW quaternion).

Reading follows motionbricks/io/bvh.py: positions in centimeters are scaled by 0.01;
rotation channels are applied in the order the file lists them (Z, then Y, then X),
so the rotation is Rz * Ry * Rx.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import quat as Q
from .paths import MOTIONBRICKS_ROOT

CLIP_DIR = MOTIONBRICKS_ROOT / "assets" / "motions" / "soma"
MODEL_JOINTS = (
    "Hips", "Spine1", "Spine2", "Chest", "Neck1", "Neck2", "Head", "Jaw", "LeftEye", "RightEye",
    "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand", "LeftHandThumbEnd", "LeftHandMiddleEnd",
    "RightShoulder", "RightArm", "RightForeArm", "RightHand", "RightHandThumbEnd", "RightHandMiddleEnd",
    "LeftLeg", "LeftShin", "LeftFoot", "LeftToeBase", "RightLeg", "RightShin", "RightFoot", "RightToeBase",
)
FOOT_CONTACT_JOINTS = ("LeftFoot", "LeftToeBase", "RightFoot", "RightToeBase")


@dataclass
class Skeleton:
    names: list
    parents: np.ndarray          # (J,) parent index, -1 for the root
    ref_pos: np.ndarray          # (J, 3) reference local translation in meters
    ref_quat: np.ndarray         # (J, 4) reference local rotation (identity in BVH)

    @property
    def num_joints(self):
        return len(self.names)

    def index(self, name):
        return self.names.index(name)

    def fk(self, pos, quat):
        """World transforms from local ones. pos (..., J, 3), quat (..., J, 4)."""
        wp_ = np.empty_like(pos)
        wq = np.empty_like(quat)
        wp_[..., 0, :], wq[..., 0, :] = pos[..., 0, :], quat[..., 0, :]
        for j in range(1, self.num_joints):
            p = self.parents[j]
            wp_[..., j, :], wq[..., j, :] = Q.tf_mul(wp_[..., p, :], wq[..., p, :], pos[..., j, :], quat[..., j, :])
        return wp_, wq

    def rest_pose(self):
        return self.ref_pos.copy(), self.ref_quat.copy()


@dataclass
class Clip:
    name: str
    fps: float
    pos: np.ndarray    # (F, J, 3) local translations
    quat: np.ndarray   # (F, J, 4) local rotations

    def frames_at(self, times):
        """Local poses at times in seconds (nearest frame; bundled clips are 120 Hz, 30 Hz times hit frames)."""
        idx = np.clip(np.round(np.asarray(times) * self.fps).astype(int), 0, len(self.pos) - 1)
        return self.pos[idx].copy(), self.quat[idx].copy()

    @property
    def duration(self):
        return (len(self.pos) - 1) / self.fps


def _read(path):
    names, parents, offsets, channels = [], [], [], []
    stack, in_end = [], False
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    i = 0
    for i, line in enumerate(lines):
        t = line.split()
        if not t:
            continue
        if t[0] == "MOTION":
            break
        if t[0] in ("ROOT", "JOINT"):
            names.append(t[1].rsplit(":", 1)[-1])
            parents.append(stack[-1] if stack else -1)
            stack.append(len(names) - 1)
            offsets.append([0.0, 0.0, 0.0])
            channels.append([])
        elif t[:2] == ["End", "Site"]:
            in_end = True
        elif t[0] == "OFFSET" and not in_end:
            offsets[stack[-1]] = [float(v) for v in t[1:4]]
        elif t[0] == "CHANNELS":
            channels[stack[-1]] = t[2:]
        elif t[0] == "}":
            if in_end:
                in_end = False
            else:
                stack.pop()
    frames = int(lines[i + 1].split()[1])
    fps = round(1.0 / float(lines[i + 2].split()[2]), 2)
    data = np.loadtxt(lines[i + 3:i + 3 + frames], dtype=np.float64, ndmin=2)
    return names, np.array(parents), np.array(offsets) * 0.01, channels, fps, data


def _to_local(names, offsets, channels, data):
    F, J = len(data), len(names)
    pos = np.broadcast_to(offsets, (F, J, 3)).copy()
    quat = np.broadcast_to(Q.IDENTITY, (F, J, 4)).copy()
    col = 0
    for j, ch in enumerate(channels):
        rot_axes, rot_vals = [], []
        for c in ch:
            c = c.lower()
            if c.endswith("position"):
                pos[:, j, "xyz".index(c[0])] = data[:, col] * 0.01
            else:
                rot_axes.append("xyz".index(c[0]))
                rot_vals.append(np.radians(data[:, col]))
            col += 1
        if rot_axes:
            q = np.broadcast_to(Q.IDENTITY, (F, 4)).copy()
            for a, v in zip(rot_axes, rot_vals):
                axis = np.zeros(3)
                axis[a] = 1.0
                q = Q.normalize(Q.mul(q, Q.from_axis_angle(axis, v)))
            quat[:, j] = q
    return pos, quat


def load_clip(path):
    """Load a BVH clip as (Skeleton without Root, Clip)."""
    names, parents, offsets, channels, fps, data = _read(path)
    pos, quat = _to_local(names, offsets, channels, data)
    if names[0] == "Root":
        if np.abs(pos[:, 0]).max() > 1e-9 or Q.angle_between(quat[:, 0], Q.IDENTITY).max() > 1e-9:
            raise ValueError(f"{path}: the Root joint moves, which this loader does not support.")
        names, offsets, pos, quat = names[1:], offsets[1:], pos[:, 1:], quat[:, 1:]
        parents = parents[1:] - 1
        parents[0] = -1
    skel = Skeleton(list(names), parents, offsets, np.broadcast_to(Q.IDENTITY, (len(names), 4)).copy())
    return skel, Clip(Path(path).stem, fps, pos, quat)


def all_clip_paths():
    return sorted(CLIP_DIR.rglob("*.bvh"))


_SKELETON = None


def soma_skeleton():
    """The SOMA skeleton shared by all bundled clips (read from the default walk clip)."""
    global _SKELETON
    if _SKELETON is None:
        _SKELETON, _ = load_clip(CLIP_DIR / "locomotion/bs_1d_linear/Neutral_walk_forward_002__A057.bvh")
    return _SKELETON
