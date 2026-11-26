"""Inverse kinematics for arms and legs that bends knees and elbows only as real ones bend.

In MotionBricks' real recordings the knee and the elbow (SOMA joints Shin and ForeArm) turn
about one hinge axis only, and the forearm never twists: all turning of the hand happens at
the wrist (Hand joint). The earlier IK (brickenv.pose_solver, brickenv.foot_lock) turned bones
with the shortest rotation between two directions, which bent knees sideways by up to 49
degrees and backwards by 36 (M03, run 10). Here:

- the middle joint (knee, elbow) gets its neutral rotation followed by a rotation about its
  hinge axis only, by the flexion that puts the end joint at the wanted distance;
- the upper joint (hip, shoulder) turns the limb so the end joint reaches the target and the
  knee or elbow points toward a "pole" direction: for the knee, over the toes; for the elbow,
  down, a little out and back, unless the caller asks otherwise;
- the end joint (ankle, wrist) gets the wanted world rotation; all of the hand's turning goes
  into the wrist, as in the recordings.

Flexion stays within 0..150 degrees (knee) or 0..150 (elbow), counted from the straight limb.
"""

from functools import lru_cache

import numpy as np

from brickenv import quat as Q

from . import fastq as FQ

from .bodycheck import default as body_check

LIMBS = {"leg": ("Leg", "Shin", "Foot"), "arm": ("Arm", "ForeArm", "Hand")}
FLEX_MAX_DEG = {"leg": 150.0, "arm": 150.0}
FLEX_MIN_DEG = 0.5


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


class LimbIK:
    def __init__(self, side, limb):
        bc = body_check()
        self.skel = bc.skel
        I = self.skel.index
        u, m, e = (I(f"{side}{n}") for n in LIMBS[limb])
        self.side, self.limb = side, limb
        self.u, self.m, self.e = u, m, e
        self.off_m = self.skel.ref_pos[m]                  # mid joint in the upper joint's frame
        self.off_e = self.skel.ref_pos[e]                  # end joint in the mid joint's frame
        name = "knee" if limb == "leg" else "elbow"
        a_world = bc.hinge[f"{name}.{side}"]
        self.qn_m = bc.nq[m]                               # neutral local rotation of the mid joint
        self.a_local = Q.rotate_inv(bc.nwq[m], a_world)    # hinge axis in the mid joint's neutral frame
        self.straight = bc.straight[f"{name}.{side}"]      # flexion at neutral, from the straight limb (deg)
        self.flex_range = (FLEX_MIN_DEG, FLEX_MAX_DEG[limb])
        # Distance upper->end joint as a function of flexion, tabulated.
        self._tab_flex = np.linspace(0.0, 179.0, 359)
        self._tab_d = np.array([np.linalg.norm(self._end_local(f)) for f in self._tab_flex])
        # Which way the mid joint moves (in the upper joint's frame) when the limb bends.
        x = _unit(self._end_local(30.0))
        z = self._hinge_in_upper(30.0)
        z = _unit(z - (z @ x) * x)
        mperp = self.off_m - (self.off_m @ x) * x
        self._bend_sign = 1.0 if mperp @ FQ.cross(z, x) >= 0 else -1.0

    def q_mid(self, flex_deg):
        """Local rotation of the mid joint for a flexion (degrees from the straight limb)."""
        rel = Q.from_axis_angle(self.a_local, np.radians(flex_deg - self.straight))
        return FQ.mul(self.qn_m, rel)

    def _end_local(self, flex_deg):
        return self.off_m + FQ.rotate(self.q_mid(flex_deg), self.off_e)

    def _hinge_in_upper(self, flex_deg):
        return FQ.rotate(self.q_mid(flex_deg), self.a_local)

    def flex_for(self, dist):
        """Flexion that puts the end joint `dist` from the upper joint, clamped to the allowed range."""
        lo, hi = self.flex_range
        ok = (self._tab_flex >= lo) & (self._tab_flex <= hi)
        f, d = self._tab_flex[ok], self._tab_d[ok]
        order = np.argsort(d)
        flex = float(np.interp(dist, d[order], f[order]))
        return flex, float(max(0.0, dist - d.max(), d.min() - dist))

    def solve(self, pos, quat, target, pole, end_rot=None, wp=None, wq=None, fk=None):
        """Set upper, mid and end joint rotations (local arrays, in place) so the end joint is at
        `target` (world), the mid joint bends toward `pole` (world direction), and, if given, the end
        joint has world rotation `end_rot`. Returns (shortfall m, flexion deg)."""
        if wp is None:
            wp, wq = (fk or self.skel.fk)(pos, quat)
        S = wp[self.u]
        parent_u = wq[self.skel.parents[self.u]]
        v = np.asarray(target, float) - S
        dist = float(np.linalg.norm(v))
        flex, short = self.flex_for(dist)
        qm = self.q_mid(flex)
        e_loc = self.off_m + FQ.rotate(qm, self.off_e)
        x_l = _unit(e_loc)
        z_l = FQ.rotate(qm, self.a_local)
        z_l = _unit(z_l - (z_l @ x_l) * x_l)
        y_l = self._bend_sign * FQ.cross(z_l, x_l)          # where the mid joint moves when bending
        x_w = _unit(v) if dist > 1e-9 else _unit(FQ.rotate(wq[self.u], x_l))
        p = np.asarray(pole, float)
        y_w = p - (p @ x_w) * x_w
        if np.linalg.norm(y_w) < 1e-6:                        # pole along the limb: keep the current bend direction
            cur = wp[self.m] - S
            y_w = cur - (cur @ x_w) * x_w
            if np.linalg.norm(y_w) < 1e-6:
                y_w = FQ.cross(x_w, [0.0, 1.0, 0.0]) if abs(x_w[1]) < 0.9 else FQ.cross(x_w, [1.0, 0, 0])
        y_w = _unit(y_w)
        z_w = FQ.cross(x_w, y_w)
        z_l2 = FQ.cross(x_l, y_l)
        R = np.stack([x_w, y_w, z_w], 1) @ np.stack([x_l, y_l, z_l2], 1).T
        W_u = Q.from_matrix(R)
        quat[self.u] = FQ.mul(FQ.inv(parent_u), W_u)
        quat[self.m] = qm
        if end_rot is not None:
            W_m = FQ.mul(W_u, qm)
            quat[self.e] = FQ.mul(FQ.inv(W_m), end_rot)
        return short, flex


@lru_cache(maxsize=None)
def limb(side, which):
    return LimbIK(side, which)


def knee_pole(foot_rot_world, side, hips_rot_world=None):
    """Where the knee should point: along the foot (toes), the way knees go over the toes."""
    bc = body_check()
    lat = FQ.rotate(foot_rot_world, bc.foot_lat[side])
    fwd = FQ.cross([0.0, 1.0, 0.0], lat)
    fwd[1] = 0.0
    return _unit(fwd)


def elbow_pole(chest_rot_world, side, swivel_deg=0.0, target_dir=None):
    """Default elbow direction: down, a little out and back from the chest, turned by swivel_deg
    about the shoulder-to-hand line (positive: the elbow goes up and out)."""
    bc = body_check()
    I = bc.skel.index
    F = FQ.rotate(chest_rot_world, Q.rotate_inv(bc.nwq[I("Chest")], bc.F))
    L = FQ.rotate(chest_rot_world, Q.rotate_inv(bc.nwq[I("Chest")], bc.L))
    out = L if side == "Left" else -L
    pole = _unit(np.array([0.0, -1.0, 0.0]) + 0.4 * out - 0.3 * F)
    if swivel_deg and target_dir is not None:
        axis = _unit(np.asarray(target_dir, float))
        sgn = 1.0 if side == "Left" else -1.0
        pole = FQ.rotate(Q.from_axis_angle(axis, np.radians(swivel_deg) * sgn), pole)
    return pole
