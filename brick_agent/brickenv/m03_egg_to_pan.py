"""M03: take the egg out of the fridge and put it into the pan, with the hands doing the work.

Run from brick_agent/:  ..\\walking\\.venv\\Scripts\\python -m brickenv.m03_egg_to_pan [--no-video]

No agents yet: the steps, standing places and hand targets are written here. What is new:
- the fridge's lower door is cut out of the fridge and turns on a hinge, driven by the hand;
- key poses that bend the body to reach (pose_solver), hands that close on the handle and
  the egg until the fingers touch (hands), an egg that moves with the hand while held;
- penetration and floating also for the door and the egg.

Steps (one MotionBricks generation each, except walking):
  reach for the handle, take hold, pull the door open (to 45 degrees), let go,
  step to the fridge, reach for the egg (left hand), close the fingers, lift the egg out, step back out past
  the door's edge, right hand to its handle, take hold, push the door back to 30 degrees, let go (the
  door swings shut), walk to the pan, put the egg in, let go, stand up.
"""

import argparse
import json
import time
from dataclasses import dataclass, replace

import numpy as np

from . import floor_plan as FP
from . import quat as Q
from .articulation import fridge_lower_door, moved
from .contact_checks import ContactChecker, object_floating, rates
from .foot_lock import lock_feet, standing_heights
from .hands import FINGERS, Hands, find_grasp
from .ithor_scene import load_scene
from .m00_motionbricks_cpu import motion_quality
from .motionbricks_cpu import GenerationConfig, MotionBricksCPU, face_pose, seed_context
from .paths import RUNS
from .pose_solver import FastFK, HandTarget, Obstacles, PoseSolver, pin_hands_to_mesh, solve_arm
from .render_scene import SceneRenderer
from .soma_skeleton import CLIP_DIR, load_clip
from .walk import Leg, Walk, Walker

RUN = RUNS / "M03-egg-to-pan"
FPS = 30.0
STAND_CLIP = "locomotion/idle/idle_loop_001__A268.bvh"
WALK_CLIP = "locomotion/bs_1d_linear/Neutral_walk_forward_002__A057.bvh"
DOOR_PULL_DEG, DOOR_SWING_DEG, DOOR_LET_GO_DEG = 45.0, 45.0, 30.0   # pulled to, stays at; pushed back to, then swings shut
# (Run 9 let it swing on to 65 degrees: its edge then nearly met the island, and the person walked
# round the whole island, 9.6 s, to reach its front.)
SWEEP_DEG = (10.0, 25.0, 30.0, 45.0, 65.0)   # door angles with a floor map, to keep spots out of the door's way
BAR_BACK_X = 1.70                 # the handle bar's back (x < 1.70); behind it, the posts and a 1.8 cm gap to the door
FRONT_MIN = 0.25                  # spots by the door are this far in front of its handle face (m)
DOOR_SPOT_CLEARANCE = (0.40, 0.35, 0.30)   # hips to furniture at the spots by the door (the arms swing out there) (m)
SPOT_CLEARANCE_COST = 0.5         # ... a spot with 5 cm less room must save this much walking (m)
OPEN_SPOT = (1.15, 1.75)          # to the handle side of the fridge, outside the door's swing (1.35 m from the hinge)
CARRY_HEIGHT = 1.0                # palm height while carrying the egg (m)
CARRY_FORWARD, CARRY_SIDE = 0.25, 0.18    # and that far in front of the hips and to the side of the carrying hand (m)
# The hands: the right opens the door. From the spot by the egg (to the side of the fridge, as the
# door at 45 degrees leaves no room in front of the shelf) the left arm has a clear way into the
# fridge; the right arm crossed the fridge's side edge (run 10: up to 3.6 cm in). So the left hand
# takes and carries the egg, and the right hand pushes the door shut, from beyond the door's edge.
EGG_HAND, SHUT_HAND = "Left", "Right"
GRIP_FREE = 0.12                  # around a hand on a handle, the door is left out of the solver's obstacles (m)
REACH_RANGE = (0.45, 0.5, 0.55, 0.6)   # spots this far from a handle are tried (hips to handle, m)
HANDLE_SIDE_DEG = 15.0            # the handle that far to the side of straight ahead, toward the hand that takes it
EGG_CLEAR_UP = 0.025              # the hand comes in over the egg this much higher, and lifts it this much (m)
EGG_PULL_OUT = 0.15               # ... and this far in front of it (m)
PAN_ABOVE = 0.10                  # the egg comes down into the pan from this high above (m)
PLACE_NEARER = 0.04               # the egg goes this far from the pan's centre toward the person; the whole egg stays on the flat bottom (m)
PLACE_TILT_DEG = (0.0, 15.0, 30.0)   # fingers tilted down this much to set the egg down: the first that the hand reaches is used
PLACE_REACHED_CM = 0.5            # ... reached = hand within this of its target (cm)
ELBOW_CLEAR = 0.02                # the arm is kept this far from the furniture where turning the elbow can do it (m)
ELBOW_TURNS_DEG = np.arange(-60, 61, 10)   # elbow turns tried around the shoulder-wrist line
PRESHAPE_AFTER = 15               # frames after letting go of a handle in which the fingers open from their pre-shape
SHORT = GenerationConfig(allowed_token_counts=(6, 7, 8))   # 0.6-0.9 s: closing or opening the fingers
JSON = dict(indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))


@dataclass
class Step:
    label: str
    start: int
    end: int          # exclusive


class Performance:
    """The person's motion, one MotionBricks generation after the other, with named steps."""

    def __init__(self, walker, start_pose):
        self.walker = walker
        self.ctx = seed_context(*start_pose)
        self.walk = Walk(self.ctx[0][-1:], self.ctx[1][-1:], np.ones((1, 4)))
        self.steps = []

    @property
    def frames(self):
        return len(self.walk.pos)

    def last_pose(self):
        return self.walk.pos[-1].copy(), self.walk.quat[-1].copy()

    def to(self, pose, label, cfg=None):
        a = self.frames
        self.ctx = self.walker._play(self.walk, self.ctx, pose, label, cfg=cfg)
        self.steps.append(Step(label, a, self.frames))
        return self.steps[-1]

    def hold(self, label):
        return self.to(self.last_pose(), label, cfg=SHORT)

    def walk_leg(self, leg, heading, label):
        a = self.frames
        self.ctx = self.walker.leg(self.walk, self.ctx, leg, heading)
        self.steps.append(Step(label, a, self.frames))
        return self.steps[-1]


def reach_spot(maps, target, side, near_xz, reachable, front=None, walk_map=None, ranges=REACH_RANGE, side_deg=HANDLE_SIDE_DEG):
    """A spot from which one hand takes hold of a handle at `target` (3D): on rings around it,
    free on every floor map in `maps` (the door at the angles that matter) and reachable, and,
    with front = the door face's outward normal, at least FRONT_MIN in front of that face. The
    person faces the handle, turned so it is a little toward that hand's side.

    The spot with the shortest walk from `near_xz` (where the person comes from) wins, walking
    round furniture and the door on `walk_map` (default maps[0]); costs are added for less room
    (SPOT_CLEARANCE_COST per 5 cm below the most in DOOR_SPOT_CLEARANCE) and for being off 0.5 m.
    Run 9 ranked by most room first, then straight-line distance: a spot behind the open door won,
    and the person walked round the whole island to reach it."""
    t = np.asarray(target, float)[[0, 2]]
    walk = (walk_map or maps[0]).walk_distance(near_xz)
    best = None
    for clearance in DOOR_SPOT_CLEARANCE:
        for r in ranges:
            for ang in np.radians(np.arange(0, 360, 5)):
                xz = t + r * np.array([np.sin(ang), np.cos(ang)])
                if not all(fm.clearance_at(xz) >= clearance for fm in maps):
                    continue
                if front is not None and (xz - t) @ np.asarray(front, float)[[0, 2]] < FRONT_MIN:
                    continue
                ij = tuple(maps[0].cell(xz))
                if not reachable[ij]:
                    continue
                cost = float(walk[ij]) + 0.5 * abs(r - 0.5) + SPOT_CLEARANCE_COST * (DOOR_SPOT_CLEARANCE[0] - clearance) / 0.05
                if np.isfinite(cost) and (best is None or cost < best[0]):
                    best = (cost, xz, clearance, float(walk[ij]))
    if best is None:
        raise RuntimeError(f"no spot to take hold of the handle at {np.round(target, 2)}")
    _, xz, clearance, walked = best
    return xz, FP.heading_of(t - xz) + np.radians(side_deg if side == "Right" else -side_deg), {"clearance_m": clearance, "walk_m": round(walked, 2)}


def door_at(scene, hinge, rest, deg):
    scene.get(hinge.door_id).vertices = moved(rest, *hinge.pose(float(deg)))


def ease(a, b, n):
    t = np.linspace(0, 1, n)
    return a + (b - a) * (1 - (1 - t) ** 3)


def palm_axes(finger_dir, palm_dir):
    f = np.asarray(finger_dir, float) / np.linalg.norm(finger_dir)
    n = np.asarray(palm_dir, float) - (np.asarray(palm_dir) @ f) * f
    n /= np.linalg.norm(n)
    return np.stack([f, n, np.cross(f, n)])


def handle_piece(door_rest, hinge, half_height=0.08):
    """The handle bar around the grip height, and the door face behind it, as closed meshes.

    The bar is a long prism, 2 cm deep, held 1.8 cm off the door by a post at each end; its mesh
    has vertices only at its ends. Its cross-section (without the posts) is extruded to
    +-half_height around the grip height. The door face behind it is a slab, so the fingers that
    go round the bar stop on the door instead of going into it."""
    from scipy.spatial import ConvexHull
    v = door_rest
    h = hinge.handle
    m = (np.abs(v[:, 0] - h[0]) < 0.04) & (np.abs(v[:, 2] - h[2]) < 0.04) & (v[:, 1] > 0.2) & (v[:, 1] < 1.1)
    xz = np.unique(np.round(v[m][:, [0, 2]], 4), axis=0)
    xz = xz[xz[:, 0] < BAR_BACK_X]                                   # the bar, not the posts
    pts = np.concatenate([np.insert(xz, 1, y, axis=1) for y in (h[1] - half_height, h[1] + half_height)])
    f = _outward_hull(pts, ConvexHull(pts).simplices)
    near = (np.abs(v[:, 1] - h[1]) < 0.3) & (v[:, 2] > 1.36) & (v[:, 2] < 1.59) & \
           ((v[:, 2] < xz[:, 1].min() - 0.01) | (v[:, 2] > xz[:, 1].max() + 0.01))
    face_x = float(v[near, 0].min())                                  # the door's front face beside the bar
    lo = np.array([face_x, h[1] - 1.5 * half_height, 1.36])
    hi = np.array([face_x + 0.05, h[1] + 1.5 * half_height, 1.59])
    box = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    return pts, f, box, _outward_hull(box, ConvexHull(box).simplices)


def _outward_hull(pts, f):
    f = f.copy()
    n = np.cross(pts[f[:, 1]] - pts[f[:, 0]], pts[f[:, 2]] - pts[f[:, 0]])
    flip = np.einsum("ij,ij->i", n, pts[f].mean(1) - pts.mean(0)) < 0      # point every face away from the centre
    f[flip] = f[flip][:, ::-1]
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-video", action="store_true")
    ap.add_argument("--key-poses-only", action="store_true", help="stop after the key poses (quick check)")
    args = ap.parse_args()
    RUN.mkdir(parents=True, exist_ok=True)
    t_all = time.perf_counter()
    m, checks, timing = {}, {}, {}

    # ---- the kitchen, the door, the body -------------------------------------------------------
    scene = load_scene("FloorPlan1")
    hinge = fridge_lower_door(scene)
    door = scene.get(hinge.door_id)
    door_rest = door.vertices.copy()
    egg = scene.get("Egg_1")
    egg_rest = egg.vertices.copy()
    egg_c0 = (egg_rest.min(0) + egg_rest.max(0)) / 2
    pan = scene.get("Pan_22")
    bowl = pan.vertices[pan.vertices[:, 2] > -2.56]                                     # the pan without its handle
    bowl_c = (bowl.min(0) + bowl.max(0)) / 2
    from .ithor_scene import _heights_at
    pan_bottom = float(sorted(_heights_at(pan.vertices, pan.faces, bowl_c[0], bowl_c[2]))[-1])

    def pan_top(xz):
        """Height of the pan's inside surface (its highest crossing) above floor point xz; -inf off the pan."""
        h = _heights_at(pan.vertices, pan.faces, float(xz[0]), float(xz[1]))
        return float(h.max()) if len(h) else -np.inf

    def gap_to_pan(points):
        """Smallest height of the points above the pan's surface under them (negative: into the pan)."""
        return min(float(p[1]) - pan_top(p[[0, 2]]) for p in points)
    m["door"] = {"pieces_faces": int(len(door.faces)), "hinge_xz": hinge.point[[0, 2]].tolist(), "handle": np.round(hinge.handle, 3).tolist(),
                 "handle_at_deg": {d: np.round(hinge.handle_at(float(d)), 3).tolist() for d in (0, 30, 45, 65, 90)}}
    m["pan"] = {"bowl_centre": np.round(bowl_c, 3).tolist(), "inner_bottom_y": round(pan_bottom, 4)}

    _, idle = load_clip(CLIP_DIR / STAND_CLIP)
    _, walkclip = load_clip(CLIP_DIR / WALK_CLIP)
    sp, sq = idle.frames_at([1.0])
    stand = (sp[0], sq[0])
    window = walkclip.frames_at(3.0 + np.arange(4) / 30)
    from .soma_body import SomaBody
    body = SomaBody(sole_lift=True)
    skel = body.skel
    hands = Hands(body, stand)
    fk = FastFK(skel)

    # ---- grasp templates (found once, against a standing person's hand) -----------------------
    t = time.perf_counter()
    egg_axes_pick = palm_axes([1, 0, 0], [0, -1, 0])          # take it from above, fingers into the fridge
    g_egg = find_grasp(hands, *stand, EGG_HAND, egg_rest, egg.faces, egg_axes_pick.T)
    hv, hf, dv, df = handle_piece(door_rest, hinge)
    # A vertical bar taken from in front of the door: thumb up, fingers toward the door and round
    # the bar into the gap behind it; the right palm faces the hinge side, the left the free edge.
    handle_axes = {"Right": palm_axes([1, 0, 0], [0, 0, -1]), "Left": palm_axes([1, 0, 0], [0, 0, 1])}
    grid = dict(along=np.arange(0.0, 0.071, 0.01), across=np.array([0.0]), extra=(dv, df))
    grips = {s_: find_grasp(hands, *stand, s_, hv, hf, handle_axes[s_].T, **grid) for s_ in sorted({"Right", SHUT_HAND})}
    g_hr, right_handle = grips["Right"], handle_axes["Right"]            # opening: the right hand
    g_shut, shut_handle = grips[SHUT_HAND], handle_axes[SHUT_HAND]      # closing
    timing["grasp_templates"] = round(time.perf_counter() - t, 1)
    m["grasps"] = {k: {"offset_cm": np.round(g.offset * 100, 1).tolist(), "curls_deg": g.curls, "contact": g.report["contact"]}
                   for k, g in [("egg", g_egg)] + [(f"handle, {s_.lower()} hand", g) for s_, g in grips.items()]}
    handle_c = (hv.min(0) + hv.max(0)) / 2

    def handle_target(side, deg, g, axes):
        q, tr = hinge.pose(float(deg))
        f, n = Q.rotate(q, axes[0]), Q.rotate(q, axes[1])
        c = Q.rotate(q, handle_c) + tr
        return HandTarget(side, g.palm_target(c, f, n), n, f)

    # ---- places to stand -------------------------------------------------------------------------
    sweep = {}                                   # floor maps with the door at the angles it passes
    for deg in SWEEP_DEG:
        door_at(scene, hinge, door_rest, deg)
        sweep[deg] = FP.build_floor_map(scene)
    fm_open = sweep[DOOR_SWING_DEG]
    door_at(scene, hinge, door_rest, 0.0)
    fm_closed = FP.build_floor_map(scene)
    open_xz = np.array(OPEN_SPOT)
    face = lambda xz, target: FP.heading_of(np.asarray(target)[[0, 2]] - xz)
    reach_open = fm_open.reachable(open_xz)
    egg_xz, egg_heading = FP.standing_spot(fm_open, egg_c0[[0, 2]], reach_open)
    pan_xz, pan_heading = FP.standing_spot(fm_closed, bowl_c[[0, 2]], fm_closed.reachable(open_xz))
    # Spots by the door are in front of its handle face and clear of where the door goes next.
    front = lambda deg: Q.rotate(hinge.pose(float(deg))[0], np.array([-1.0, 0.0, 0.0]))     # the face's outward normal
    # Pulling the door open: the person steps back in front of it as it comes.
    pull_xz, pull_heading, pull_clear = reach_spot([sweep[DOOR_PULL_DEG]], hinge.handle_at(DOOR_PULL_DEG), "Right",
                                       open_xz, reach_open, front=front(DOOR_PULL_DEG))
    # Closing it: one hand pushes the door from its front, so the door moves away from the person.
    shut_xz, shut_heading, shut_clear = reach_spot([sweep[DOOR_SWING_DEG]], hinge.handle_at(DOOR_SWING_DEG), SHUT_HAND, egg_xz, reach_open,
                                       front=front(DOOR_SWING_DEG))
    done_xz, done_heading, done_clear = reach_spot([sweep[d] for d in SWEEP_DEG if d <= DOOR_LET_GO_DEG], hinge.handle_at(DOOR_LET_GO_DEG),
                                       SHUT_HAND, shut_xz, reach_open, front=front(DOOR_LET_GO_DEG), walk_map=sweep[DOOR_SWING_DEG])
    m["spots"] = {"open the door": {"xz": open_xz.tolist(), "clearance_m": round(float(fm_closed.clearance_at(open_xz)), 3)},
                  "door pulled open": {"xz": np.round(pull_xz, 3).tolist(), "facing_deg": round(np.degrees(pull_heading), 1), **pull_clear},
                  "take the egg": {"xz": np.round(egg_xz, 3).tolist(), "facing_deg": round(np.degrees(egg_heading), 1)},
                  "take the open door": {"xz": np.round(shut_xz, 3).tolist(), "facing_deg": round(np.degrees(shut_heading), 1), **shut_clear},
                  "door pushed to 30 degrees": {"xz": np.round(done_xz, 3).tolist(), "facing_deg": round(np.degrees(done_heading), 1), **done_clear},
                  "the pan": {"xz": np.round(pan_xz, 3).tolist(), "facing_deg": round(np.degrees(pan_heading), 1)}}
    print("spots:", json.dumps(m["spots"], **JSON).replace("\n", " "), flush=True)

    # ---- key poses ---------------------------------------------------------------------------------
    def obstacles(deg, without=(), grip=None, free_at=None):
        """Furniture, walls and the door at `deg`; with grip=(side, g, axes) the space around that
        handle grip is left free, so the hand can hold it while the rest of the body keeps off the door;
        free_at: a palm centre around which the space is left free the same way (the hand in the pan)."""
        door_at(scene, hinge, door_rest, deg)
        parts = [(o.vertices, o.faces) for o in scene.obstacles() if o.id not in without] + [scene.shell["Wall"]]
        door_at(scene, hinge, door_rest, 0.0)
        carve = [(handle_target(grip[0], deg, grip[1], grip[2]).palm_centre, GRIP_FREE)] if grip else []
        if free_at is not None:
            carve.append((np.asarray(free_at, float), GRIP_FREE))
        return Obstacles(parts, carve=carve)

    t = time.perf_counter()
    key, key_rep = {}, {}

    def solve(name, base, targets, obs):
        solver = PoseSolver(skel, hands, obs)
        aims = list(targets)
        for attempt in range(2):
            s = solver.solve(base, aims, max_nfev=150)
            # The surface model's hand lies 1-2 cm off the skeleton's, which the solver moves: put the
            # surface hand on the target. If the arm then falls short, solve once more with the
            # skeleton's target moved the other way by that offset, so the body leans that much further.
            P, Qt = s.pos[None].copy(), s.quat[None].copy()
            off = {tg.side: body.joints(P, Qt)[0][skel.index(f"{tg.side}Hand")] - fk(P[0], Qt[0])[0][skel.index(f"{tg.side}Hand")]
                   for tg in targets}
            worst = 0.0
            for tg in targets:
                rot, W = solver.hand_transform(tg)
                short, err = pin_hands_to_mesh(body, fk, skel, P, Qt, [0], tg.side, [rot], [W])
                s.report["hands"][tg.side]["surface_hand_error_cm"] = round(float(err[0]) * 100, 2)
                s.report["hands"][tg.side]["shortfall_cm"] = round(max(s.report["hands"][tg.side]["shortfall_cm"], float(short[0]) * 100), 2)
                worst = max(worst, s.report["hands"][tg.side]["shortfall_cm"])
            s.report["solved_again_for_the_surface_hand"] = attempt == 1
            if worst < 0.3:
                break
            aims = [replace(tg, palm_centre=tg.palm_centre - off[tg.side]) for tg in targets]
        key[name] = (P[0], Qt[0])
        key_rep[name] = s.report
        print(f"key pose '{name}':", json.dumps(s.report, **JSON).replace("\n", " "), flush=True)
        return key[name]

    def carry_target(xz, heading):
        """The egg held in front of the belly, a little to the side of the hand that holds it, palm down."""
        fw = np.array([np.sin(heading), 0.0, np.cos(heading)])
        rt = np.cross(fw, [0.0, 1.0, 0.0])
        c = np.array([xz[0], CARRY_HEIGHT, xz[1]]) + CARRY_FORWARD * fw + (1 if EGG_HAND == "Right" else -1) * CARRY_SIDE * rt
        ax = palm_axes(fw, [0, -1, 0])
        return HandTarget(EGG_HAND, g_egg.palm_target(c, ax[0], ax[1]), ax[1], ax[0])

    import gc
    obs = obstacles(0.0, grip=("Right", g_hr, right_handle))
    stand_open = face_pose(*stand, open_xz, face(open_xz, hinge.handle))
    solve("hand on the handle", stand_open, [handle_target("Right", 0.0, g_hr, right_handle)], obs)
    del obs; gc.collect()
    obs = obstacles(DOOR_PULL_DEG, grip=("Right", g_hr, right_handle))
    stand_pull = face_pose(*stand, pull_xz, pull_heading)
    solve("door pulled open", stand_pull, [handle_target("Right", DOOR_PULL_DEG, g_hr, right_handle)], obs)
    del obs; gc.collect()
    obs = obstacles(DOOR_SWING_DEG, without=("Egg_1",))
    stand_egg = face_pose(*stand, egg_xz, egg_heading)
    egg_target = HandTarget(EGG_HAND, g_egg.palm_target(egg_c0, egg_axes_pick[0], egg_axes_pick[1]), egg_axes_pick[1], egg_axes_pick[0])
    solve("hand at the egg", stand_egg, [egg_target], obs)
    solve("egg lifted out", stand_egg, [carry_target(egg_xz, egg_heading)], obs)
    del obs; gc.collect()
    # Turned toward the open door: one hand on its handle, the other keeps the egg in front of the belly.
    obs = obstacles(DOOR_SWING_DEG, without=("Egg_1",), grip=(SHUT_HAND, g_shut, shut_handle))
    stand_shut = face_pose(*stand, shut_xz, shut_heading)
    solve("hand on the open door", stand_shut, [handle_target(SHUT_HAND, DOOR_SWING_DEG, g_shut, shut_handle),
                                                     carry_target(shut_xz, shut_heading)], obs)
    del obs; gc.collect()
    stand_done = face_pose(*stand, done_xz, done_heading)
    obs = obstacles(DOOR_LET_GO_DEG, without=("Egg_1",), grip=(SHUT_HAND, g_shut, shut_handle))
    solve("door pushed back", stand_done, [handle_target(SHUT_HAND, DOOR_LET_GO_DEG, g_shut, shut_handle),
                                           carry_target(done_xz, done_heading)], obs)
    del obs; gc.collect()
    stand_pan = face_pose(*stand, pan_xz, pan_heading)
    pan_fwd = np.array([np.sin(pan_heading), 0.0, np.cos(pan_heading)])
    up = np.array([0.0, 1.0, 0.0])
    place_xz = bowl_c[[0, 2]] - PLACE_NEARER * pan_fwd[[0, 2]]                                  # on the pan's flat bottom, a little toward the person
    m["place"] = {"tries": []}
    best = None
    for tilt in PLACE_TILT_DEG:
        a = np.radians(tilt)
        place_axes = palm_axes(np.cos(a) * pan_fwd - np.sin(a) * up, -np.cos(a) * up - np.sin(a) * pan_fwd)
        # The egg turns with the hand, from how it was taken to how it is set down; it is placed
        # 2 mm above the pan's surface under it (the bottom, or the wall where it rises).
        egg_shape = (egg_rest - egg_c0) @ (place_axes.T @ egg_axes_pick).T
        under = egg_shape[egg_shape[:, 1] < 0]
        centre_y = max(pan_top(place_xz + u[[0, 2]]) - u[1] for u in under) + 0.002
        egg_place_c = np.array([place_xz[0], centre_y, place_xz[1]])
        place = HandTarget(EGG_HAND, g_egg.palm_target(egg_place_c, place_axes[0], place_axes[1]), place_axes[1], place_axes[0])
        # The hand goes down into the pan: the pan and counter right around it are left out, or the
        # hand's capsule (4 cm with its margin) keeps it 1 cm short of the bottom.
        obs = obstacles(0.0, without=("Egg_1",), free_at=place.palm_centre)
        solve("egg in the pan", stand_pan, [place], obs)
        del obs; gc.collect()
        short = key_rep["egg in the pan"]["hands"][EGG_HAND]["shortfall_cm"]
        m["place"]["tries"].append({"fingers_down_deg": tilt, "shortfall_cm": short})
        if best is None or short < best[0]:
            best = (short, tilt, key["egg in the pan"], key_rep["egg in the pan"], egg_place_c, place_axes)
        if short < PLACE_REACHED_CM:
            break
    _, tilt, key["egg in the pan"], key_rep["egg in the pan"], egg_place_c, place_axes = best       # the best try
    m["place"]["fingers_down_deg"] = tilt
    timing["key_poses"] = round(time.perf_counter() - t, 1)
    if args.key_poses_only:
        np.savez_compressed(RUN / "key_poses.npz", names=np.array(list(key)), pos=np.stack([p_ for p_, _ in key.values()]),
                            quat=np.stack([q_ for _, q_ in key.values()]))
        print("key poses only; grasps:", json.dumps(m["grasps"], **JSON).replace("\n", " "), "| seconds", timing)
        return

    # Close the fingers in place (the template was found on a standing person; re-fit to the real geometry).
    q_egg, fit_egg = hands.fit_grasp(*key["hand at the egg"], EGG_HAND, egg_rest, egg.faces)
    curls_egg = {f: r["curl_deg"] for f, r in fit_egg.items()}
    m["grasp_in_place"] = {"fingers": fit_egg, "contact": hands.contact_report(key["hand at the egg"][0], q_egg, EGG_HAND, egg_rest, egg.faces)}

    # The fingers on the handle, closed in place against the real door mesh.
    def handle_curls(name, side, deg):
        _, fit = hands.fit_grasp(*key[name], side, moved(door_rest, *hinge.pose(float(deg))), door.faces)
        return {f: r["curl_deg"] for f, r in fit.items()}, fit

    curls_hr, fit_hr = handle_curls("hand on the handle", "Right", 0.0)
    curls_hs, fit_hs = handle_curls("hand on the open door", SHUT_HAND, DOOR_SWING_DEG)
    m["handle_grip_in_place"] = {"opening (right hand)": fit_hr, f"closing ({SHUT_HAND.lower()} hand)": fit_hs}

    # ---- the performance: MotionBricks between the key poses ------------------------------------
    eng = MotionBricksCPU()
    walker = Walker(eng, stand, window, lookahead=1.4, replan=20)
    t = time.perf_counter()
    perf = Performance(walker, stand_open)
    s_reach1 = perf.to(key["hand on the handle"], "reach for the handle")
    s_grip1 = perf.hold("take hold of the handle")
    s_pull = perf.to(key["door pulled open"], "pull the door open, stepping back")
    s_rel1 = perf.hold("let go of the handle")
    leg1 = Leg("step to the fridge", FP.plan_path(fm_open, pull_xz, egg_xz), egg_heading, pause=False, floor=fm_open)
    perf.walk_leg(leg1, pull_heading, "step to the fridge")
    s_reach = perf.to(key["hand at the egg"], "reach for the egg")
    s_grip2 = perf.hold("close the fingers on the egg")
    s_lift = perf.to(key["egg lifted out"], "lift the egg out")
    leg_round = Leg("step back out past the door", FP.plan_path(fm_open, egg_xz, shut_xz), shut_heading, pause=False, floor=fm_open)
    perf.walk_leg(leg_round, egg_heading, "step back out past the door")
    s_reach3 = perf.to(key["hand on the open door"], f"{SHUT_HAND.lower()} hand to the door's handle")
    s_grip3 = perf.hold(f"take hold of the handle ({SHUT_HAND.lower()} hand)")
    s_push = perf.to(key["door pushed back"], "push the door shut")
    s_rel3 = perf.hold(f"let go of the handle ({SHUT_HAND.lower()} hand); the door swings shut")
    leg2 = Leg("walk to the pan", FP.plan_path(fm_closed, done_xz, pan_xz), pan_heading, pause=False, floor=fm_closed)
    perf.walk_leg(leg2, done_heading, "walk to the pan")
    s_place = perf.to(key["egg in the pan"], "put the egg into the pan")
    s_rel2 = perf.hold("let go of the egg")
    s_up = perf.to(face_pose(*stand, pan_xz, pan_heading), "stand up")
    timing["motionbricks"] = round(time.perf_counter() - t, 2)
    m["walking_pieces_remade"] = int(getattr(walker, "remade", 0))
    F = perf.frames
    pos, quat, contacts = perf.walk.pos.copy(), perf.walk.quat.copy(), perf.walk.contacts.copy()

    # ---- feet, then hands pinned to what they hold ------------------------------------------------
    t = time.perf_counter()
    raw_pos, raw_quat = pos.copy(), quat.copy()
    pos, quat, lock_rep = lock_feet(skel, pos, quat, contacts, ground=standing_heights(skel, *stand), lift_swing=True)
    timing["foot_lock"] = round(time.perf_counter() - t, 2)

    t = time.perf_counter()
    door_deg = np.zeros(F)
    arm_short = []

    def hand_world(f, side):
        """The surface model's hand joint (position) and the hand's rotation, in frame f."""
        h = skel.index(f"{side}Hand")
        return body.joints(pos[f:f + 1], quat[f:f + 1])[0][h], fk(pos[f], quat[f])[1][h]

    def key_hand(pose, side):
        h = skel.index(f"{side}Hand")
        return body.joints(pose[0][None], pose[1][None])[0][h], fk(*pose)[1][h]

    surface_err = []

    def pin_hand(frames, side, wrists, rots):
        """The arm is corrected so the surface hand is at wrists[k] with rotation rots[k] (one each, or one for all)."""
        frames = np.asarray(list(frames), int)
        wrists = np.broadcast_to(np.asarray(wrists, float), (len(frames), 3))
        rots = np.broadcast_to(np.asarray(rots, float), (len(frames), 4))
        short, err = pin_hands_to_mesh(body, fk, skel, pos, quat, frames, side, rots, wrists)
        arm_short.extend(short.tolist()); surface_err.extend(err.tolist())

    def drive_door(step, side, deg_from, deg_to, key_pose):
        """The hand moves the door: per frame the door angle follows the hand along the handle's circle,
        and the arm is then corrected so the hand is exactly on the handle."""
        wp, wq = key_hand(key_pose, side)
        q0, t0 = hinge.pose(float(deg_from))
        rel_p = Q.rotate(Q.inv(q0), wp - t0)                    # wrist in the door's frame (door at deg_from)
        rel_q = Q.mul(Q.inv(q0), wq)
        frames = np.arange(step.start, step.end)
        hand_now = body.joints(pos[frames], quat[frames])[:, skel.index(f"{side}Hand")]
        angles = np.array([door_angle_for(hinge, Q.rotate(q0, rel_p) + t0, hp) for hp in hand_now]) + deg_from
        lo_, hi_ = min(deg_from, deg_to), max(deg_from, deg_to)
        angles = np.clip(angles, lo_, hi_)
        angles = np.maximum.accumulate(angles) if deg_to > deg_from else np.minimum.accumulate(angles)
        angles[0], angles[-1] = deg_from, deg_to
        from scipy.ndimage import gaussian_filter1d
        angles = gaussian_filter1d(angles, 2.0, mode="nearest")
        angles[0], angles[-1] = deg_from, deg_to
        dq_, dt_ = hinge.pose(angles)
        pin_hand(frames, side, Q.rotate(dq_, np.broadcast_to(rel_p, (len(frames), 3))) + dt_, Q.mul(dq_, np.broadcast_to(rel_q, (len(frames), 4))))
        door_deg[frames] = angles
        return angles

    def guide(step, side, waypoints, rot_end, rotate_from=0):
        """The hand moves along straight lines through `waypoints` (from where it is just before the step),
        easing in and out; its rotation turns to rot_end along the segments from `rotate_from` on.
        Used where MotionBricks' own arm path would cut through the fridge or the counter."""
        frames = np.arange(step.start, step.end)
        p0, q0 = hand_world(step.start - 1, side)
        pts = np.array([p0] + [np.asarray(w, float) for w in waypoints])
        cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        u = np.arange(1, len(frames) + 1) / len(frames)
        d = (3 * u ** 2 - 2 * u ** 3) * cum[-1]
        wr = np.stack([np.interp(d, cum, pts[:, k]) for k in range(3)], 1)
        w = np.clip((d - cum[rotate_from]) / max(cum[-1] - cum[rotate_from], 1e-9), 0, 1)
        rots = np.stack([Q.slerp(q0, rot_end, x) for x in w])
        pin_hand(frames, side, wr, rots)

    def elbow_away(frames, side, obs):
        """Where the arm comes within ELBOW_CLEAR of the furniture, turn the elbow around the
        shoulder-wrist line (the hand stays where it is) to the nearby angle with the most room,
        smoothly over the frames. Returns how many frames were turned and the clearances before and after."""
        frames = np.asarray(list(frames), int)
        I = skel.index
        S_, E_, H_ = I(f"{side}Arm"), I(f"{side}ForeArm"), I(f"{side}Hand")

        def clearance(p, q):
            wp_ = fk(p, q)[0]
            # the upper arm, and the forearm short of the wrist (the hand itself is at what it holds)
            return min(float(obs.distance(wp_[a] + np.linspace(0, t, 6)[:, None] * (wp_[b] - wp_[a])).min() - r)
                       for a, b, r, t in ((S_, E_, 0.05, 1.0), (E_, H_, 0.04, 0.7)))

        def swivel_now(wp_):
            S, W, E = wp_[S_], wp_[H_], wp_[E_]
            u = (W - S) / np.linalg.norm(W - S)
            dn = np.array([0.0, -1.0, 0.0]) - (-u[1]) * u
            e = (E - S) - ((E - S) @ u) * u
            return float(np.arctan2(u @ np.cross(dn, e), dn @ e))

        before = np.array([clearance(pos[f], quat[f]) for f in frames])
        base = np.array([swivel_now(fk(pos[f], quat[f])[0]) for f in frames])
        turn = np.zeros(len(frames))
        for k in np.flatnonzero(before < ELBOW_CLEAR):
            f = frames[k]
            wp_, wq_ = fk(pos[f], quat[f])
            best = (min(before[k], ELBOW_CLEAR), 0.0)
            for off in np.radians(ELBOW_TURNS_DEG):
                q2 = quat[f].copy()
                solve_arm(fk, skel, pos[f], q2, side, wq_[H_], wp_[H_], swivel=base[k] + off)
                c = min(clearance(pos[f], q2), ELBOW_CLEAR)
                if c > best[0] + 0.002 or (c > best[0] - 1e-4 and abs(off) < abs(best[1])):
                    best = (c, off)
            turn[k] = best[1]
        from scipy.ndimage import gaussian_filter1d
        turn = gaussian_filter1d(turn, 2.0, mode="constant")
        moved_ = np.flatnonzero(np.abs(turn) > np.radians(0.5))
        if len(moved_):
            want = [hand_world(f, side) for f in frames[moved_]]
            for k in moved_:
                f = frames[k]
                wp_, wq_ = fk(pos[f], quat[f])
                solve_arm(fk, skel, pos[f], quat[f], side, wq_[H_], wp_[H_], swivel=base[k] + turn[k])
            pin_hand(frames[moved_], side, np.stack([w for w, _ in want]), np.stack([r for _, r in want]))
        after = np.array([clearance(pos[f], quat[f]) for f in frames])
        return {"frames_turned": int(len(moved_)), "largest_turn_deg": round(float(np.degrees(np.abs(turn).max())), 1),
                "least_clearance_before_cm": round(float(before.min()) * 100, 2), "least_clearance_after_cm": round(float(after.min()) * 100, 2)}

    UP = np.array([0.0, 1.0, 0.0])
    # door angle timeline, and the hands on the handle
    door_deg[:s_pull.start] = 0.0
    pin_hand(range(s_grip1.start, s_grip1.end), "Right", *key_hand(key["hand on the handle"], "Right"))
    a_open = drive_door(s_pull, "Right", 0.0, DOOR_PULL_DEG, key["hand on the handle"])
    pin_hand(range(s_rel1.start, s_rel1.end), "Right", *key_hand(key["door pulled open"], "Right"))
    door_deg[s_rel1.start:s_rel1.end] = DOOR_PULL_DEG
    n_swing = min(24, s_grip3.start - s_rel1.end)
    door_deg[s_rel1.end:s_rel1.end + n_swing] = ease(DOOR_PULL_DEG, DOOR_SWING_DEG, n_swing)
    door_deg[s_rel1.end + n_swing:s_push.start] = DOOR_SWING_DEG
    # The egg: in from the front of the shelf, close the fingers, up and back out the same way.
    egg_w, egg_r = key_hand(key["hand at the egg"], EGG_HAND)
    out_dir = -egg_axes_pick[0]                                   # back along the fingers, out of the fridge
    guide(s_reach, EGG_HAND, [egg_w + EGG_CLEAR_UP * UP + EGG_PULL_OUT * out_dir, egg_w + EGG_CLEAR_UP * UP, egg_w], egg_r)
    pin_hand(range(s_grip2.start, s_grip2.end), EGG_HAND, egg_w, egg_r)
    carry_w, carry_r = key_hand(key["egg lifted out"], EGG_HAND)
    guide(s_lift, EGG_HAND, [egg_w + EGG_CLEAR_UP * UP, egg_w + EGG_CLEAR_UP * UP + EGG_PULL_OUT * out_dir, carry_w], carry_r, rotate_from=2)
    obs_ = obstacles(DOOR_SWING_DEG, without=("Egg_1",))
    m["elbow_turned"] = {"at the egg": elbow_away(range(s_reach.start, s_lift.end), EGG_HAND, obs_)}
    del obs_; gc.collect()
    # Carrying: the egg hand keeps its place in front of the chest until the hand goes to the pan.
    chest = skel.index("Chest")
    cw, cq = fk(*key["egg lifted out"])
    rel_cp, rel_cq = Q.rotate(Q.inv(cq[chest]), carry_w - cw[chest]), Q.mul(Q.inv(cq[chest]), carry_r)
    carry_frames = np.arange(s_lift.end, s_place.start)
    cws = [fk(pos[f], quat[f]) for f in carry_frames]
    pin_hand(carry_frames, EGG_HAND, np.stack([Q.rotate(q[chest], rel_cp) + p_[chest] for p_, q in cws]),
             np.stack([Q.mul(q[chest], rel_cq) for _, q in cws]))
    pin_hand(range(s_grip3.start, s_grip3.end), SHUT_HAND, *key_hand(key["hand on the open door"], SHUT_HAND))
    a_close = drive_door(s_push, SHUT_HAND, DOOR_SWING_DEG, DOOR_LET_GO_DEG, key["hand on the open door"])
    pin_hand(range(s_rel3.start, s_rel3.end), SHUT_HAND, *key_hand(key["door pushed back"], SHUT_HAND))
    door_deg[s_rel3.start:s_rel3.end] = DOOR_LET_GO_DEG
    n_shut = min(15, F - s_rel3.end)
    door_deg[s_rel3.end:s_rel3.end + n_shut] = ease(DOOR_LET_GO_DEG, 0.0, n_shut)
    door_deg[s_rel3.end + n_shut:] = 0.0
    # Into the pan from above, and the hand stays there while the fingers open.
    place_w, place_r = key_hand(key["egg in the pan"], EGG_HAND)
    guide(s_place, EGG_HAND, [place_w + PAN_ABOVE * UP, place_w], place_r)
    pin_hand(range(s_rel2.start, s_rel2.end), EGG_HAND, place_w, place_r)
    end_w, end_r = hand_world(s_up.end - 1, EGG_HAND)
    back = -pan_fwd
    guide(s_up, EGG_HAND, [place_w + PAN_ABOVE * UP, place_w + PAN_ABOVE * UP + 0.25 * back, end_w], end_r, rotate_from=1)
    obs_ = obstacles(0.0, without=("Egg_1",))
    m["elbow_turned"]["at the pan"] = elbow_away(range(s_place.start, s_up.end), EGG_HAND, obs_)
    del obs_; gc.collect()
    timing["hands_on_objects"] = round(time.perf_counter() - t, 2)

    # ---- fingers ---------------------------------------------------------------------------------
    w_handle_r = np.zeros(F); w_handle_r[s_grip1.start:s_grip1.end] = np.linspace(0, 1, s_grip1.end - s_grip1.start)
    w_handle_r[s_grip1.end:s_rel1.start] = 1.0; w_handle_r[s_rel1.start:s_rel1.end] = np.linspace(1, 0, s_rel1.end - s_rel1.start)
    w_egg = np.zeros(F); w_egg[s_grip2.start:s_grip2.end] = np.linspace(0, 1, s_grip2.end - s_grip2.start)
    w_egg[s_grip2.end:s_rel2.start] = 1.0; w_egg[s_rel2.start:s_rel2.end] = np.linspace(1, 0, s_rel2.end - s_rel2.start)
    w_handle_s = np.zeros(F); w_handle_s[s_grip3.start:s_grip3.end] = np.linspace(0, 1, s_grip3.end - s_grip3.start)
    w_handle_s[s_grip3.end:s_rel3.start] = 1.0; w_handle_s[s_rel3.start:s_rel3.end] = np.linspace(1, 0, s_rel3.end - s_rel3.start)
    relaxed_q = stand[1]
    for side in ("Left", "Right"):
        for f_ in FINGERS:
            for n in hands.joints(side, f_):
                quat[:, skel.index(n)] = relaxed_q[skel.index(n)]
    # At the handle the straight fingers would go into the door (the bar is 1.7 cm off it), so the
    # hand comes with its fingers pre-shaped (each curled just enough to be out of the door), closes
    # from there, opens back to that shape and opens fully only on the way away from the door.
    def preshape(reach, release, n_after=PRESHAPE_AFTER):
        p = np.zeros(F)
        p[reach.start:reach.end] = np.linspace(0, 1, reach.end - reach.start)
        p[reach.end:release.end] = 1.0
        n = min(n_after, F - release.end)
        p[release.end:release.end + n] = np.linspace(1, 0, n)
        return p

    p_handle_r, p_handle_s = preshape(s_reach1, s_rel1), preshape(s_reach3, s_rel3)
    clear_hr = {f: r["clear_curl_deg"] for f, r in fit_hr.items()}
    clear_hs = {f: r["clear_curl_deg"] for f, r in fit_hs.items()}
    handle_curl = lambda p, w, clear, full: {k: p * clear[k] + w * (full[k] - clear[k]) for k in full}
    for f in range(F):
        if p_handle_r[f] > 0:
            quat[f] = hands.curl(quat[f], "Right", handle_curl(p_handle_r[f], w_handle_r[f], clear_hr, curls_hr))
        if w_egg[f] > 0:
            quat[f] = hands.curl(quat[f], EGG_HAND, {k: v * w_egg[f] for k, v in curls_egg.items()})
        if p_handle_s[f] > 0:
            quat[f] = hands.curl(quat[f], SHUT_HAND, handle_curl(p_handle_s[f], w_handle_s[f], clear_hs, curls_hs))

    # ---- the egg: in the fridge, in the hand, in the pan ---------------------------------------------
    eq, et = np.tile(Q.IDENTITY, (F, 1)), np.zeros((F, 3))
    attach, release = s_grip2.end - 1, s_rel2.start
    hp, hq = hand_world(attach, EGG_HAND)
    rel_q = Q.inv(hq)                            # egg frame (rest = identity) relative to the hand
    rel_t = Q.rotate(Q.inv(hq), -hp)
    for f in range(attach, F):
        if f <= release:
            hp, hq = hand_world(f, EGG_HAND)
        eq[f] = Q.mul(hq, rel_q)
        et[f] = Q.rotate(hq, rel_t) + hp
    # Let go: the egg drops the last few millimetres onto the pan (falling freely, without turning).
    egg_final = Q.rotate(eq[-1][None], egg_rest) + et[-1]
    low = egg_final[:, 1] < egg_final[:, 1].mean()
    drop = max(0.0, gap_to_pan(egg_final[low]))
    k = 1
    while release + k < F:
        fall = min(drop, 0.5 * 9.81 * (k / FPS) ** 2)
        et[release + k:, 1] = et[release, 1] - fall
        if fall >= drop:
            break
        k += 1
    m["egg_drop_on_release"] = {"mm": round(drop * 1000, 2), "frames": int(k)}
    egg_final = Q.rotate(eq[-1][None], egg_rest) + et[-1]
    m["egg"] = {"attached_frame": int(attach), "released_frame": int(release),
                "final_centre": np.round((egg_final.min(0) + egg_final.max(0)) / 2, 4).tolist(),
                "target_centre": np.round(egg_place_c, 4).tolist(),
                "final_centre_error_cm": round(float(np.linalg.norm((egg_final.min(0) + egg_final.max(0)) / 2 - egg_place_c) * 100), 2),
                "gap_to_pan_surface_mm": round(gap_to_pan(egg_final[low]) * 1000, 2)}
    dq, dt = hinge.pose(door_deg)
    moving = {"Fridge_1 door": (dq, dt), "Egg_1": (eq, et)}

    # ---- measures --------------------------------------------------------------------------------
    quality = (motion_quality(eng, raw_pos, raw_quat, contacts), motion_quality(eng, pos, quat, contacts))
    del walker, perf.walker, eng
    gc.collect()
    t = time.perf_counter()
    verts = body.vertices(pos, quat)
    timing["body_surface"] = round(time.perf_counter() - t, 2)
    t = time.perf_counter()
    checker = ContactChecker(scene, body.faces, moving={"Fridge_1 door": {"hinged": True, "spacing": 0.01},
                                                        "Egg_1": {"closed": True, "spacing": 0.003}})
    frames = [checker.frame(verts[f], {"Fridge_1 door": (dq[f], dt[f]), "Egg_1": (eq[f], et[f])}) for f in range(F)]
    cc = rates(frames)
    eggf = object_floating(frames, "Egg_1")
    timing["checks"] = round(time.perf_counter() - t, 1)
    per_step = []
    for s in perf.steps:
        fr = frames[s.start:s.end]
        objs = {}
        for x in fr:
            for o in x.get("objects", []):
                objs[o] = objs.get(o, 0) + 1
        per_step.append({"step": s.label, "frames": s.end - s.start, "seconds": round((s.end - s.start) / FPS, 2),
                         "penetrating_frames": int(sum(1 for x in fr if x["depth_m"] > 0 or x["floor_depth_m"] >= 0.005)),
                         "deepest_cm": round(max([x["depth_m"] for x in fr] + [0]) * 100, 2), "objects": objs})
    m["steps"] = per_step
    m["motion"] = {"seconds": round(F / FPS, 2), "generations": len(perf.walk.segments),
                   "before_foot_lock": quality[0], "after": quality[1],
                   "foot_lock": lock_rep, "arm_corrections_shortfall_max_cm": round(float(max(arm_short)) * 100, 2),
                   "surface_hand_error_max_cm": round(float(max(surface_err)) * 100, 2)}
    m["contact_checks"] = {k: v for k, v in cc.items() if k != "per_frame"}
    m["egg_support"] = {k: v for k, v in eggf.items() if k != "per_frame_floating"}
    m["key_poses"] = key_rep
    m["door_angles"] = {"opening_reached": round(float(a_open.max()), 1), "closing_reached": round(float(a_close.min()), 1),
                        "final": round(float(door_deg[-1]), 1)}
    m["timing_seconds"] = timing
    (RUN / "per_frame.json").write_text(json.dumps({"penetration_depth_cm": cc["per_frame"]["penetration_depth_cm"],
                                                    "support_gap_cm": cc["per_frame"]["support_gap_cm"],
                                                    "egg_floating": eggf["per_frame_floating"], "door_deg": np.round(door_deg, 2).tolist(),
                                                    "steps": [[s.label, s.start, s.end] for s in perf.steps]}), encoding="utf-8")
    np.savez_compressed(RUN / "motion.npz", pos=pos, quat=quat, foot_contacts=contacts, door_deg=door_deg, egg_q=eq, egg_t=et,
                        joint_names=np.array(skel.names), parents=skel.parents, fps=FPS)

    # ---- checks ----------------------------------------------------------------------------------
    checks["1_key_poses_reach_their_targets"] = all(all(h["shortfall_cm"] < 1.0 and h["surface_hand_error_cm"] < 1.0 for h in r["hands"].values()) and
                                                    max(r["feet_shortfall_cm"]) < 1.0 for r in key_rep.values())
    gc = m["grasp_in_place"]["contact"]
    checks["2_egg_grasp_thumb_and_fingers_touch"] = ("Thumb" in gc["palm_and_fingers_in_contact"] and
                                                     len(gc["palm_and_fingers_in_contact"]) >= 3 and gc["deepest_mm"] < 5.0)
    checks["3_door_opens_and_closes"] = m["door_angles"]["opening_reached"] >= DOOR_PULL_DEG - 1 and m["door_angles"]["final"] == 0.0
    checks["4_egg_ends_in_the_pan"] = m["egg"]["final_centre_error_cm"] < 1.0 and 0 <= m["egg"]["gap_to_pan_surface_mm"] < 5.0
    checks["5_egg_never_floats"] = eggf["floating_frames"] == 0
    checks["6_motion_faster_than_real_time"] = timing["motionbricks"] + timing["foot_lock"] + timing["hands_on_objects"] < F / FPS
    m["checks"] = checks
    m["all_checks_pass"] = all(checks.values())
    print(json.dumps({k: m[k] for k in ("motion", "contact_checks", "egg_support", "egg", "door_angles", "grasp_in_place", "timing_seconds")}, **JSON))
    print(json.dumps(per_step, **JSON))

    if not args.no_video:
        t = time.perf_counter()
        captions = [""] * F
        for s in perf.steps:
            for f in range(s.start, s.end):
                captions[f] = s.label
        render(scene, body, verts, moving, captions, perf, key, RUN / "videos", door_rest, hinge, egg_rest, egg.faces, hands, pos, quat)
        timing["rendering"] = round(time.perf_counter() - t, 1)
    timing["whole_run"] = round(time.perf_counter() - t_all, 1)
    (RUN / "metrics.json").write_text(json.dumps(m, **JSON), encoding="utf-8")
    print(json.dumps(checks, indent=1), "\nall pass:", m["all_checks_pass"], "| whole run", timing["whole_run"], "s")


def hand_world_of(fk, skel, pose, side):
    wp, wq = fk(*pose)
    h = skel.index(f"{side}Hand")
    return wp[h], wq[h]


def door_angle_for(hinge, ref, point):
    """Opening angle (degrees) at which the door carries `ref` (a point fixed to the closed door)
    closest to `point`: the signed angle between the two around the hinge axis."""
    a = hinge.axis
    r0 = ref - hinge.point
    r0 = r0 - (r0 @ a) * a
    r1 = point - hinge.point
    r1 = r1 - (r1 @ a) * a
    return float(np.degrees(np.arctan2(np.cross(r0, r1) @ a, r0 @ r1)))


def render(scene, body, verts, moving, captions, perf, key, vids, door_rest, hinge, egg_rest, egg_faces, hands, pos, quat):
    r = SceneRenderer(scene, body.faces, highlight=["Egg_1", "Pan_22"], labels=False)
    fridge_view = {"position": (0.35, 1.75, 2.25), "focal": (1.55, 0.85, 1.05), "fov": 55}
    pan_view = {"position": (0.6, 1.8, -0.6), "focal": (-0.7, 0.9, -2.3), "fov": 50}
    side_view = {"position": (1.25, 1.45, 0.05), "focal": (1.85, 0.85, 1.2), "fov": 50}
    top = {"position": (0.2, 9.0, -0.2), "focal": (0.2, 0.0, -0.2), "up": (0, 0, -1), "parallel": True, "parallel_scale": 2.9, "max_object_top": 1.6}
    r.video(fridge_view, verts, vids / "whole_task_fridge_view.mp4", title="M03 egg to pan", moving=moving, captions=captions)
    r.video(top, verts, vids / "whole_task_top.mp4", title="M03 egg to pan, from above", moving=moving, captions=captions)
    walk_to_pan = [s for s in perf.steps if s.label == "walk to the pan"][0]
    a = walk_to_pan.start
    sub = {k: (q[a:], t[a:]) for k, (q, t) in moving.items()}
    r.video(pan_view, verts[a:], vids / "at_the_pan.mp4", title="M03 putting the egg into the pan", moving=sub, captions=captions[a:])
    for s in perf.steps:
        if s.label in ("close the fingers on the egg", "pull the door open, stepping back", "let go of the egg", "push the door shut"):
            f = s.end - 1
            view = pan_view if "egg" in s.label and "fingers" not in s.label else (side_view if "fingers" in s.label else fridge_view)
            r.still(view, verts[f], vids / f"still_{s.label.replace(' ', '_')}.png", moving={k: (q[f], t[f]) for k, (q, t) in moving.items()})
    # A close-up of the hand on the egg.
    f = [s for s in perf.steps if s.label == "close the fingers on the egg"][0].end - 1
    c = Q.rotate(moving["Egg_1"][0][f][None], egg_rest).mean(0) + moving["Egg_1"][1][f]
    close = {"position": tuple(c + np.array([-0.32, 0.18, -0.12])), "focal": tuple(c), "fov": 35}
    r.still(close, verts[f], vids / "still_grasp_close_up.png", moving={k: (q[f], t[f]) for k, (q, t) in moving.items()})


if __name__ == "__main__":
    main()
