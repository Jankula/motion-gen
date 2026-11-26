"""Walking along planned paths with MotionBricks, steered from where the person actually is.

MotionBricks knows nothing about the room. We guide it with target poses on the path: a
four-pose window of a real walking recording, placed on the path and facing along it. In
M00 the targets were fixed in advance and the next one was taken a fixed number of frames
before the current one was reached. In a kitchen this cuts corners: the person runs behind
the targets and walks straight at the next one, into the island (M02, first try).

So we steer like a path follower: every REPLAN_FRAMES frames we look where the hips are,
project them onto the path, and put the next target LOOKAHEAD meters further along it, but
not past the next corner until the person is close to that corner. Only frames up to the
next replanning are played. When the rest of the path is short and has no corner left, the
target becomes the standing pose at the working spot, facing the furniture, and that
generation is played to its end: the person stops.

Optionally a leg starts with a standing pose on the spot facing the path: the person turns
in place first, then walks.
"""

from dataclasses import dataclass, field

import numpy as np

from .floor_plan import heading_of, path_length, point_along
from .motionbricks_cpu import POSES_PER_TOKEN, face_pose, pose_heading, seed_context

LOOKAHEAD = 1.2           # meters from the person to the moving target (M00 D2 spaced targets 1.3 m)
REPLAN_FRAMES = 15        # a new target every 0.5 s
STOP_DISTANCE = 1.3       # switch to the stop when this little path is left and no corner is ahead
CORNER_DEG = 20.0         # turns sharper than this count as corners
CORNER_NEAR = 0.5         # the target may go round a corner once the person is this close to it
GUARD_CLEARANCE = 0.20    # hips to furniture, at least (m); the path itself keeps WALK_RADIUS = 0.28
GUARD_TRIES = 3           # remakes of one walking piece, the target 0.6 times nearer each time


@dataclass
class Leg:
    name: str
    path: np.ndarray           # (N, 2) xz polyline of the hips
    end_heading: float         # facing at the stop (0 = +Z, pi/2 = +X)
    pause: bool = True         # stand for one more generation at the stop
    floor: object = None       # FloorMap: if given, a walking piece whose hips come closer to furniture
                               # than GUARD_CLEARANCE is undone and made again with a nearer target (M03)


@dataclass
class Segment:
    label: str
    start: int                 # first frame of this generation in the played motion
    frames: int                # frames played from it
    tokens: int
    ms: float
    target_xz: tuple


@dataclass
class Walk:
    pos: np.ndarray
    quat: np.ndarray
    contacts: np.ndarray
    segments: list = field(default_factory=list)

    def stop_frame(self, leg_name):
        s = [x for x in self.segments if x.label == f"{leg_name}: stop"][0]
        return s.start + s.frames - 1


def _angle_diff(a, b):
    return float((a - b + np.pi) % (2 * np.pi) - np.pi)


def corners_along(path):
    """Distances along the path of its corners."""
    seg = np.diff(path, axis=0)
    ln = np.linalg.norm(seg, axis=1)
    cum = np.cumsum(ln)
    out = []
    for k in range(1, len(path) - 1):
        a, b = seg[k - 1] / ln[k - 1], seg[k] / ln[k]
        if np.degrees(np.arccos(np.clip(a @ b, -1, 1))) > CORNER_DEG:
            out.append(float(cum[k - 1]))
    return out


def project(path, xz, s_min=0.0):
    """Distance along the path of the point closest to xz, not going back before s_min."""
    a, b = path[:-1], path[1:]
    ab = b - a
    ln = np.linalg.norm(ab, axis=1)
    t = np.clip(((xz - a) * ab).sum(1) / ln ** 2, 0, 1)
    d = np.linalg.norm(a + t[:, None] * ab - xz, axis=1)
    cum = np.concatenate([[0], np.cumsum(ln)])
    s = cum[:-1] + t * ln
    k = int(np.argmin(np.where(s >= s_min - 1e-9, d, np.inf)))
    return float(max(s[k], s_min))


class Walker:
    def __init__(self, engine, stand, walk_window, lookahead=LOOKAHEAD, replan=REPLAN_FRAMES, stop_distance=STOP_DISTANCE,
                 hold_at_corners=False):
        """stand: (pos, quat) of one standing pose; walk_window: (pos, quat) of four walking poses."""
        self.eng, self.stand, self.window = engine, stand, walk_window
        self.lookahead, self.replan, self.stop_distance = lookahead, replan, stop_distance
        self.hold_at_corners = hold_at_corners

    def _play(self, walk, ctx, target, label, frames=None, cfg=None):
        g = self.eng.generate(ctx[0], ctx[1], target[0], target[1], cfg)
        n = g.num_frames if frames is None else min(frames + 1, g.num_frames)
        start = len(walk.pos)
        walk.pos = np.concatenate([walk.pos, g.pos[1:n]])
        walk.quat = np.concatenate([walk.quat, g.quat[1:n]])
        walk.contacts = np.concatenate([walk.contacts, g.foot_contacts[1:n]])
        txz = np.asarray(target[0]).reshape(-1, *g.pos.shape[1:])[-1, 0, [0, 2]]
        walk.segments.append(Segment(label, start, n - 1, g.tokens, round(sum(g.timing_ms.values()), 1), tuple(np.round(txz, 3))))
        return walk.pos[-POSES_PER_TOKEN:].copy(), walk.quat[-POSES_PER_TOKEN:].copy()

    def hips_xz(self, walk):
        return self.eng.skel.fk(walk.pos[-1], walk.quat[-1])[0][0, [0, 2]]

    def route(self, start_pose, legs, turn_first=False, turn_threshold_deg=60.0):
        ctx = seed_context(*start_pose)
        walk = Walk(ctx[0][-1:], ctx[1][-1:], np.ones((1, 4)))
        heading = float(pose_heading(*start_pose, self.eng.skel))
        for leg in legs:
            ctx = self.leg(walk, ctx, leg, heading, turn_first, turn_threshold_deg)
            heading = leg.end_heading
        return walk

    def leg(self, walk, ctx, leg, heading, turn_first=False, turn_threshold_deg=60.0):
        path, L = leg.path, path_length(leg.path)
        corners = corners_along(path)
        first_dir = heading_of(point_along(path, 0.0)[1])
        if turn_first and abs(np.degrees(_angle_diff(first_dir, heading))) > turn_threshold_deg:
            ctx = self._play(walk, ctx, face_pose(*self.stand, path[0], first_dir), f"{leg.name}: turn on the spot")
        s = 0.0
        for _ in range(200):
            s = project(path, self.hips_xz(walk), s)
            ahead = [c for c in corners if c > s + 1e-6]
            if L - s <= self.stop_distance and not [c for c in ahead if c - s > CORNER_NEAR]:
                break
            for attempt in range(GUARD_TRIES + 1):
                d = s + self.lookahead * 0.6 ** attempt
                if self.hold_at_corners and ahead and ahead[0] - s > CORNER_NEAR:
                    d = min(d, ahead[0])
                d = min(d, L)
                xz, direction = point_along(path, min(d, L - 1e-6))
                if ahead and abs(d - ahead[0]) < 1e-6:                        # at a corner: face halfway round it
                    after = point_along(path, min(d + 1e-3, L - 1e-6))[1]
                    direction = direction + after
                target = face_pose(*self.window, xz, heading_of(direction))
                n0, ctx0 = len(walk.pos), ctx
                ctx = self._play(walk, ctx, target, f"{leg.name}: walk ({s:.1f} of {L:.1f} m)", frames=self.replan)
                if leg.floor is None or attempt == GUARD_TRIES:
                    break
                if float(np.min(leg.floor.clearance_at(walk.pos[n0:, 0][:, [0, 2]]))) >= GUARD_CLEARANCE:
                    break
                walk.pos, walk.quat, walk.contacts = walk.pos[:n0], walk.quat[:n0], walk.contacts[:n0]   # undo, try nearer
                walk.segments.pop()
                self.remade = getattr(self, "remade", 0) + 1
                ctx = ctx0
        stop = face_pose(*self.stand, path[-1], leg.end_heading)
        ctx = self._play(walk, ctx, stop, f"{leg.name}: stop")
        if leg.pause:
            ctx = self._play(walk, ctx, stop, f"{leg.name}: stand")
        return ctx
