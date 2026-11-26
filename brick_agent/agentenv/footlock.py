"""Foot locking with knees that bend only as knees do.

Same plan as brickenv.foot_lock (M02): find where MotionBricks says a heel or toe is planted,
pin it there at the height it has when standing, lower the hips where a pinned ankle is out of
reach, lift a swinging foot that would go through the floor. The difference is the last step:
each leg is solved with the hinge IK (ik.py), so the knee only flexes, and points over the toes.
brickenv.foot_lock turned the thigh and shin with shortest rotations, which bent knees sideways
by up to 49 degrees (M03).
"""

import numpy as np
from scipy import ndimage

from brickenv.foot_lock import FADE_FRAMES, MAX_HIPS_DROP, PLANTED, REACH, RESTEP, _hips_drop, _joints, _pins

from .ik import knee_pole, limb

SIDES = ("Left", "Right")


def lock_feet(skel, fk, pos, quat, contacts, ground, lift_swing=True):
    """pos, quat (F, J, ...) local poses (changed copies are returned); contacts (F, 4); ground: standing heights."""
    pos, quat = np.array(pos, float), np.array(quat, float)
    wp, wq = skel.fk(pos, quat)
    plan, report = {}, {}
    for s, side in enumerate(SIDES):
        target, both, toe_pin, info = _pins(skel, wp, contacts, s, side, ground, PLANTED, FADE_FRAMES, RESTEP, lift_swing)
        plan[side] = target
        report[side] = info
    drop = np.zeros(len(pos))
    for side in SIDES:
        hip, knee, ankle, _ = _joints(skel, side)
        R = REACH * (np.linalg.norm(wp[:, knee] - wp[:, hip], axis=1) + np.linalg.norm(wp[:, ankle] - wp[:, knee], axis=1))
        drop = np.maximum(drop, _hips_drop(wp[:, hip], plan[side], R))
    drop = np.minimum(ndimage.maximum_filter1d(drop, 5), MAX_HIPS_DROP)
    drop = np.maximum(ndimage.gaussian_filter1d(drop, 2.0, mode="nearest"), 0.0)
    pos[:, 0, 1] -= drop
    report["hips_lowered_max_cm"] = round(float(drop.max() * 100), 2)
    short_max = 0.0
    I = skel.index
    for f in range(len(pos)):
        w_p, w_q = fk(pos[f], quat[f])
        for side in SIDES:
            foot_rot = w_q[I(f"{side}Foot")].copy()
            sh, _ = limb(side, "leg").solve(pos[f], quat[f], plan[side][f], knee_pole(foot_rot, side), end_rot=foot_rot, wp=w_p, wq=w_q)
            short_max = max(short_max, sh)
            w_p, w_q = fk(pos[f], quat[f])
    report["largest_ankle_shortfall_cm"] = round(short_max * 100, 2)
    return pos, quat, report
