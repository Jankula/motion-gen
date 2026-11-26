"""Foot locking: keep planted feet still and on the floor, using the contacts MotionBricks predicts.

MotionBricks predicts for every frame whether each heel (ankle joint) and toe is planted,
but NVIDIA's runtime does not use this, and planted feet slide (M00: 6-14 cm/s). We:

1. find each run of frames in which a point (left/right heel, left/right toe) is planted.
   MotionBricks sometimes keeps a foot "planted" while it shuffles it during a turn; when
   the generated point has moved more than RESTEP away, the run is split and the foot is
   planted anew (a small re-planting step, as people make when turning);
2. pin the point at its median position over the (split) run, at the height it has when a
   person stands flat on the floor (from a real standing recording), so planted feet touch
   the floor;
3. for every frame, move the ankle so that the pinned points stay put: with the heel
   planted, the ankle is the pinned heel; with only the toe planted (heel lifting off), the
   whole foot is shifted so the toe stays put; fade the correction in and out over a few
   frames at the start and end of each run, so the foot does not jump;
4. lower the hips where a pinned ankle would be out of the leg's reach (MotionBricks' legs
   are nearly straight when planted, at 99.5-99.9% of their length);
5. bend each leg to reach its ankle position: a two-bone solution for hip and knee that
   keeps the knee in the plane in which MotionBricks bent it. A swinging foot keeps its
   generated position, also where the hips were lowered; optionally (lift_swing) it is lifted
   where it would go below its standing height, i.e. through the floor;
6. keep the foot's orientation as generated, except when heel and toe are both planted:
   then the foot is turned so the toe reaches its pinned point too.

Bone lengths never change. If an ankle is still out of reach, the leg is stretched to
99.9% and the remaining distance is reported.
"""

import numpy as np
from scipy import ndimage

from . import quat as Q
from .soma_skeleton import Skeleton

SIDES = ("Left", "Right")
PLANTED = 0.5
FADE_FRAMES = 4
RESTEP = 0.04             # meters a "planted" point may drift before it is planted anew
REACH = 0.999             # share of the leg length the hip-ankle distance may reach
MAX_HIPS_DROP = 0.08


def _runs(mask):
    lab, n = ndimage.label(mask)
    return [np.flatnonzero(lab == k) for k in range(1, n + 1)]


def _split_runs(mask, points, restep=RESTEP):
    """Planted runs, split wherever the generated point drifts more than `restep` (xz) from where the part began."""
    out = []
    for r in _runs(mask):
        start = 0
        for i in range(1, len(r)):
            if np.linalg.norm(points[r[i], [0, 2]] - points[r[start], [0, 2]]) > restep:
                out.append(r[start:i])
                start = i
        out.append(r[start:])
    return out


def _rotation_between(a, b):
    """Shortest rotation taking direction a to direction b (..., 3) as XYZW quaternions."""
    a = a / np.linalg.norm(a, axis=-1, keepdims=True)
    b = b / np.linalg.norm(b, axis=-1, keepdims=True)
    c = np.cross(a, b)
    w = 1.0 + (a * b).sum(-1, keepdims=True)
    q = np.concatenate([c, w], -1)
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def _fade_weights(mask, fade=FADE_FRAMES):
    """1 inside planted runs, falling linearly to 0 over `fade` frames outside them."""
    if not mask.any():
        return np.zeros(len(mask))
    dist = ndimage.distance_transform_edt(~mask)
    return np.clip(1.0 - dist / (fade + 1), 0.0, 1.0)


def _carry(values, mask):
    """Each frame outside `mask` takes the value of the nearest frame inside it."""
    _, idx = ndimage.distance_transform_edt(~mask, return_indices=True)
    return values[idx[0]]


def standing_heights(skel: Skeleton, pos, quat):
    """Heights of the ankle and toe joints, per side, in a pose standing flat on the floor."""
    wp = skel.fk(np.asarray(pos, float), np.asarray(quat, float))[0]
    return {side: (float(wp[skel.index(f"{side}Foot"), 1]), float(wp[skel.index(f"{side}ToeBase"), 1])) for side in SIDES}


def _joints(skel, side):
    return tuple(skel.index(f"{side}{n}") for n in ("Leg", "Shin", "Foot", "ToeBase"))


def _pins(skel, wp, contacts, s, side, ground, planted, fade, restep, lift_swing=False):
    """Where the ankle should be in every frame, the toe pins, and bookkeeping."""
    hip, knee, ankle, toe = _joints(skel, side)
    F = len(wp)
    heel_on = contacts[:, 2 * s] > planted
    toe_on = contacts[:, 2 * s + 1] > planted
    heel_pin = np.full((F, 3), np.nan)
    heel_runs = _split_runs(heel_on, wp[:, ankle], restep)
    for r in heel_runs:
        heel_pin[r] = np.median(wp[r, ankle], axis=0)
        if ground:
            heel_pin[r, 1] = ground[side][0]
    toe_pin = np.full((F, 3), np.nan)
    toe_runs = _split_runs(toe_on, wp[:, toe], restep)
    for r in toe_runs:
        toe_pin[r] = np.median(wp[r, toe], axis=0)
        if ground:
            toe_pin[r, 1] = ground[side][1]
    offset = np.zeros((F, 3))
    use_toe = toe_on & ~heel_on
    offset[heel_on] = heel_pin[heel_on] - wp[heel_on, ankle]
    offset[use_toe] = toe_pin[use_toe] - wp[use_toe, toe]
    any_on = heel_on | toe_on
    fade_w = _fade_weights(any_on, fade)
    if any_on.any():
        offset = _carry(offset, any_on) * fade_w[:, None]
    # Smooth the switches between pins (heel to toe, one re-planting to the next) over a few frames.
    offset = ndimage.gaussian_filter1d(offset, 1.0, axis=0, mode="nearest") * any_on[:, None] + offset * ~any_on[:, None]
    lifted = np.zeros(F)
    if lift_swing and ground:
        # A swinging foot that goes below its standing height (ankle or toe) is lifted to it.
        need = np.maximum(ground[side][0] - (wp[:, ankle, 1] + offset[:, 1]), ground[side][1] - (wp[:, toe, 1] + offset[:, 1]))
        need = ndimage.gaussian_filter1d(ndimage.maximum_filter1d(np.maximum(need, 0.0), 5), 1.0, mode="nearest")
        lifted = need * (1.0 - fade_w)
        offset[:, 1] += lifted
    info = {"planted_frames": int(any_on.sum()), "heel_runs": len(_runs(heel_on)), "toe_runs": len(_runs(toe_on)),
            "heel_plantings_after_splitting": len(heel_runs), "toe_plantings_after_splitting": len(toe_runs),
            "largest_ankle_move_cm": round(float(np.linalg.norm(offset, axis=1).max() * 100), 2),
            "median_ankle_move_when_planted_cm": round(float(np.median(np.linalg.norm(offset[any_on], axis=1)) * 100), 2) if any_on.any() else 0.0}
    if lift_swing:
        info.update({"swing_frames_lifted": int((lifted > 1e-4).sum()), "swing_lift_max_cm": round(float(lifted.max() * 100), 2)})
    return wp[:, ankle] + offset, heel_on & toe_on, toe_pin, info


def _hips_drop(H, T, R):
    """How far the hips must go down so that ankle target T is within reach R of hip H (per frame)."""
    v = T - H
    need = (v ** 2).sum(1) - R ** 2
    disc = v[:, 1] ** 2 - need
    drop = np.where(need <= 0, 0.0, np.where(disc >= 0, -v[:, 1] - np.sqrt(np.maximum(disc, 0)), -v[:, 1]))
    return np.maximum(drop, 0.0)


def lock_feet(skel: Skeleton, pos, quat, contacts, ground=None, planted=PLANTED, fade=FADE_FRAMES, restep=RESTEP,
              lower_hips=True, lift_swing=False):
    """Return (pos, quat, report) with planted feet held still. contacts: (F, 4) heel L, toe L, heel R, toe R.

    ground: {side: (ankle height, toe height)} when standing flat (standing_heights); planted points are
    pinned at these heights. Without it they keep their median generated height. lift_swing (needs
    ground): a swinging foot whose ankle or toe goes below its standing height is lifted to it
    (M03; M02 ran without)."""
    pos, quat = np.array(pos, float), np.array(quat, float)
    wp, wq = skel.fk(pos, quat)
    report, plan = {}, {}
    for s, side in enumerate(SIDES):
        target, both, toe_pin, info = _pins(skel, wp, contacts, s, side, ground, planted, fade, restep, lift_swing)
        plan[side] = (target, both, toe_pin)
        report[side] = info

    # Lower the hips where an ankle target is out of reach.
    drop = np.zeros(len(pos))
    if lower_hips:
        for side in SIDES:
            hip, knee, ankle, _ = _joints(skel, side)
            R = REACH * (np.linalg.norm(wp[:, knee] - wp[:, hip], axis=1) + np.linalg.norm(wp[:, ankle] - wp[:, knee], axis=1))
            drop = np.maximum(drop, _hips_drop(wp[:, hip], plan[side][0], R))
        drop = np.minimum(ndimage.maximum_filter1d(drop, 5), MAX_HIPS_DROP)
        drop = ndimage.gaussian_filter1d(drop, 2.0, mode="nearest")
        drop = np.maximum(drop, 0.0)
        pos[:, 0, 1] -= drop
        wp, wq = skel.fk(pos, quat)
    report["hips_lowered_frames"] = int((drop > 1e-4).sum())
    report["hips_lowered_max_cm"] = round(float(drop.max() * 100), 2)

    solved = {}
    for side in SIDES:
        hip, knee, ankle, toe = _joints(skel, side)
        target, both, toe_pin = plan[side]
        H, K, A = wp[:, hip], wp[:, knee], wp[:, ankle]
        l1 = np.linalg.norm(K - H, axis=1)
        l2 = np.linalg.norm(A - K, axis=1)
        to_t = target - H
        d = np.linalg.norm(to_t, axis=1)
        d_ok = np.clip(d, abs(l1 - l2) + 1e-4, (l1 + l2) * REACH)
        short = d - d_ok
        u = to_t / d[:, None]
        bend = (K - H) - ((K - H) * u).sum(1, keepdims=True) * u                     # knee direction, off the hip-ankle line
        bend_n = np.linalg.norm(bend, axis=1, keepdims=True)
        fallback = np.cross(u, Q.rotate(wq[:, 0], np.array([0.0, 0.0, 1.0])))         # rare: leg perfectly straight
        bend = np.where(bend_n > 1e-6, bend / np.maximum(bend_n, 1e-12), fallback / np.linalg.norm(fallback, axis=1, keepdims=True))
        a = (l1 ** 2 + d_ok ** 2 - l2 ** 2) / (2 * d_ok)
        h = np.sqrt(np.maximum(l1 ** 2 - a ** 2, 0.0))
        K_new = H + a[:, None] * u + h[:, None] * bend
        A_new = H + d_ok[:, None] * u
        r1 = _rotation_between(K - H, K_new - H)
        wq_hip = Q.mul(r1, wq[:, hip])
        A_mid = K_new + Q.rotate(r1, A - K)
        r2 = _rotation_between(A_mid - K_new, A_new - K_new)
        wq_knee = Q.mul(r2, Q.mul(r1, wq[:, knee]))
        wq_foot = wq[:, ankle]
        if both.any():
            now = wp[:, toe] - wp[:, ankle]
            # Toward the toe pin, at the toe pin's height: the pins come from separate runs, so their
            # distance need not equal the foot's length; pointing straight at the pin would aim too steep.
            foot_len = np.linalg.norm(now, axis=1)
            to_pin = np.where(both[:, None], toe_pin - A_new, now)
            dy = np.clip(to_pin[:, 1], -0.95 * foot_len, 0.95 * foot_len)
            flat = to_pin * np.array([1.0, 0.0, 1.0])
            flat /= np.maximum(np.linalg.norm(flat, axis=1, keepdims=True), 1e-9)
            want = flat * np.sqrt(foot_len ** 2 - dy ** 2)[:, None] + np.outer(dy, [0.0, 1.0, 0.0])
            want = np.where(both[:, None], want, now)
            turn = _carry(_rotation_between(now, want), both)
            wq_foot = Q.mul(Q.slerp_identity(turn, _fade_weights(both, fade)), wq_foot)
        quat[:, hip] = Q.mul(Q.inv(wq[:, skel.parents[hip]]), wq_hip)
        quat[:, knee] = Q.mul(Q.inv(wq_hip), wq_knee)
        quat[:, ankle] = Q.mul(Q.inv(wq_knee), wq_foot)
        solved[side] = (ankle, A_new)
        report[side].update({"frames_out_of_reach": int((short > 1e-4).sum()),
                             "largest_shortfall_cm": round(float(max(short.max(), 0.0) * 100), 2)})

    wp2, _ = skel.fk(pos, quat)
    for side, (ankle, want) in solved.items():
        report[side]["solved_ankle_error_max_mm"] = round(float(np.linalg.norm(wp2[:, ankle] - want, axis=1).max() * 1000), 4)
    report["bone_length_change_max_mm"] = round(float(np.abs(
        np.linalg.norm(wp2[:, 1:] - wp2[:, skel.parents[1:]], axis=-1) -
        np.linalg.norm(wp[:, 1:] - wp[:, skel.parents[1:]], axis=-1)).max() * 1000), 4)
    return pos, quat, report
