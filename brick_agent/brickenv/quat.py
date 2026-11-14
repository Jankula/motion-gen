"""Quaternion and rigid-transform helpers in numpy.

Conventions match NVIDIA Warp, which MotionBricks uses: quaternions are XYZW,
and a transform (p, q) maps a point x to q * x + p. All functions broadcast over
leading dimensions.
"""

import numpy as np

IDENTITY = np.array([0.0, 0.0, 0.0, 1.0])


def normalize(q):
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def mul(a, b):
    """Hamilton product a * b (apply b first, then a)."""
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack([
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    ], axis=-1)


def inv(q):
    """Inverse of a unit quaternion."""
    return q * np.array([-1.0, -1.0, -1.0, 1.0])


def rotate(q, v):
    """Rotate vectors v by unit quaternions q."""
    u = q[..., :3]
    w = q[..., 3:4]
    t = 2.0 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def rotate_inv(q, v):
    return rotate(inv(q), v)


def from_axis_angle(axis, angle):
    axis = np.asarray(axis, dtype=np.float64)
    angle = np.asarray(angle, dtype=np.float64)[..., None]
    return np.concatenate([axis * np.sin(angle / 2.0), np.cos(angle / 2.0)], axis=-1)


def yaw(angle):
    """Rotation about +Y (up) by angle radians."""
    return from_axis_angle([0.0, 1.0, 0.0], angle)


def to_matrix(q):
    x, y, z, w = np.moveaxis(q, -1, 0)
    return np.stack([
        np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
        np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
        np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1),
    ], axis=-2)


def from_matrix(m):
    """Unit quaternion from rotation matrices (robust branch per element)."""
    m = np.asarray(m, dtype=np.float64)
    shape = m.shape[:-2]
    m = m.reshape(-1, 3, 3)
    q = np.empty((m.shape[0], 4))
    tr = m[:, 0, 0] + m[:, 1, 1] + m[:, 2, 2]
    for i in range(m.shape[0]):
        r = m[i]
        if tr[i] > 0:
            s = np.sqrt(tr[i] + 1.0) * 2
            q[i] = [(r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s, 0.25 * s]
        elif r[0, 0] > r[1, 1] and r[0, 0] > r[2, 2]:
            s = np.sqrt(1.0 + r[0, 0] - r[1, 1] - r[2, 2]) * 2
            q[i] = [0.25 * s, (r[0, 1] + r[1, 0]) / s, (r[0, 2] + r[2, 0]) / s, (r[2, 1] - r[1, 2]) / s]
        elif r[1, 1] > r[2, 2]:
            s = np.sqrt(1.0 + r[1, 1] - r[0, 0] - r[2, 2]) * 2
            q[i] = [(r[0, 1] + r[1, 0]) / s, 0.25 * s, (r[1, 2] + r[2, 1]) / s, (r[0, 2] - r[2, 0]) / s]
        else:
            s = np.sqrt(1.0 + r[2, 2] - r[0, 0] - r[1, 1]) * 2
            q[i] = [(r[0, 2] + r[2, 0]) / s, (r[1, 2] + r[2, 1]) / s, 0.25 * s, (r[1, 0] - r[0, 1]) / s]
    return normalize(q).reshape(shape + (4,))


def from_6d(x_raw, y_raw):
    """Rotation from the first two columns of its matrix (Gram-Schmidt), as MotionBricks decodes it."""
    x = x_raw / np.linalg.norm(x_raw, axis=-1, keepdims=True)
    z = np.cross(x, y_raw)
    z = z / np.linalg.norm(z, axis=-1, keepdims=True)
    y = np.cross(z, x)
    return from_matrix(np.stack([x, y, z], axis=-1))


def to_6d(q):
    """First two matrix columns (rotated X and Y axes), concatenated: 6 values."""
    return np.concatenate([rotate(q, np.array([1.0, 0, 0])), rotate(q, np.array([0, 1.0, 0]))], axis=-1)


def slerp_identity(q, w):
    """Fraction w of rotation q, starting from identity, along the shortest path."""
    q = np.where(q[..., 3:4] < 0, -q, q)
    angle = 2.0 * np.arccos(np.clip(q[..., 3], -1.0, 1.0))
    s = np.sin(angle / 2.0)
    axis = np.where(s[..., None] > 1e-9, q[..., :3] / np.maximum(s, 1e-12)[..., None], np.array([1.0, 0, 0]))
    return from_axis_angle(axis, angle * w)


def slerp(a, b, w):
    return mul(a, slerp_identity(mul(inv(a), b), w))


def angle_between(a, b):
    """Rotation angle (radians) from a to b (atan2 form, accurate for tiny angles)."""
    d = mul(inv(a), b)
    return 2.0 * np.arctan2(np.linalg.norm(d[..., :3], axis=-1), np.abs(d[..., 3]))


# Rigid transforms as (p, q) pairs


def tf_mul(p1, q1, p2, q2):
    return p1 + rotate(q1, p2), mul(q1, q2)


def tf_inv(p, q):
    qi = inv(q)
    return -rotate(qi, p), qi
