"""M02: walking through the iTHOR kitchen around the furniture, with foot locking.

Run from brick_agent/:  ..\\walking\\.venv\\Scripts\\python -m brickenv.m02_walk_kitchen [--no-video]

The person enters at the kitchen door and walks to three working spots, stopping at each:
the fridge (for the egg), the stove, and the end of the island (for the bowl); then back to
the door. Nothing is picked up yet.

Steps: a free-floor map and a path planner give the path of each leg; MotionBricks walks
it, steered by a moving target 1.4 m ahead on the path and a standing pose at each spot;
foot locking keeps planted feet still, on the floor. Two ways of starting a leg are
compared: walking straight off (MotionBricks turns while walking) and turning on the spot first.

Checks:
  1. the planned paths keep the body radius from all furniture;
  2. the person stops at every spot, facing the furniture, and stands still there;
  3. the penetration and floating measures find errors planted on purpose;
  4. foot locking keeps the bone lengths and puts the ankles where it should;
  5. foot locking brings planted-foot speed down to that of real recorded walking;
  6. the whole pipeline is fast on this laptop (well under real time for the motion itself).
"""

import argparse
import json
import time

import numpy as np

from . import floor_plan as FP
from .contact_checks import ContactChecker, rates
from .foot_lock import lock_feet, standing_heights
from .ithor_scene import load_scene
from .m00_motionbricks_cpu import motion_quality
from .motionbricks_cpu import MotionBricksCPU, face_pose, pose_heading
from .paths import RUNS
from .render_scene import SceneRenderer, standard_views
from .soma_skeleton import CLIP_DIR, load_clip
from .walk import Leg, Walker

RUN = RUNS / "M02-walk-kitchen"
FPS = 30.0
STAND_CLIP = "locomotion/idle/idle_loop_001__A268.bvh"
WALK_CLIP = "locomotion/bs_1d_linear/Neutral_walk_forward_002__A057.bvh"
SPOT_TARGETS = {"fridge": "Egg_1", "stove": "Stove", "island end": "Bowl_1"}
REAL_WALK_PLANTED_SPEED_CMPS = 1.66      # M00: real recorded walking, median planted-foot speed
LOOKAHEAD, REPLAN = 1.4, 20               # chosen on this route (see the report): target 1.4 m ahead, new every 0.67 s
PATH_COLORS = ("#1f77b4", "#2ca02c", "#9467bd", "#d62728")
JSON = dict(indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))


def centre_xz(scene, oid):
    lo, hi = scene.get(oid).bbox
    return ((lo + hi) / 2)[[0, 2]]


def plan_route(scene, fm):
    door_xz, door_heading = FP.standing_spot(fm, centre_xz(scene, "Door"), np.ones_like(fm.blocked))
    reach = fm.reachable(door_xz)
    door_xz, door_heading = FP.standing_spot(fm, centre_xz(scene, "Door"), reach)
    spots = {"door": (door_xz, door_heading)}
    for name, oid in SPOT_TARGETS.items():
        spots[name] = FP.standing_spot(fm, centre_xz(scene, oid), reach)
    order = ["door", "fridge", "stove", "island end", "door"]
    legs = []
    for a, b in zip(order[:-1], order[1:]):
        path = FP.plan_path(fm, spots[a][0], spots[b][0])
        legs.append(Leg(f"{a} to {b}", path, spots[b][1], pause=b != "door"))
    start_heading = door_heading + np.pi        # standing in the doorway, facing into the kitchen
    return spots, legs, start_heading


def path_clearance(fm, path, skip=0.6):
    """Smallest floor-map clearance along a path, leaving out the first and last `skip` m (the working spots)."""
    L = FP.path_length(path)
    d = np.arange(skip, L - skip, 0.01)
    if len(d) == 0:
        return None
    return float(min(fm.clearance_at(FP.point_along(path, x)[0]) for x in d))


def distance_to_polyline(p, path):
    a, b = path[:-1], path[1:]
    ab = b - a
    t = np.clip(((p[:, None] - a[None]) * ab[None]).sum(-1) / (ab ** 2).sum(-1)[None], 0, 1)
    closest = a[None] + t[..., None] * ab[None]
    return np.linalg.norm(p[:, None] - closest, axis=-1).min(1)


def walk_variant(walker, legs, start_pose, turn_first):
    t = time.perf_counter()
    w = walker.route(start_pose, legs, turn_first=turn_first)
    return w, time.perf_counter() - t


def evaluate_walk(eng, legs, w, pos, quat):
    wp = eng.skel.fk(pos, quat)[0]
    hips = wp[:, 0, [0, 2]]
    speed = np.r_[0, np.linalg.norm(np.diff(hips, axis=0), axis=1) * FPS]
    out = {"seconds": round(len(pos) / FPS, 2), "generations": len(w.segments), **motion_quality(eng, pos, quat, w.contacts),
           "mean_walking_speed_mps": round(float(speed[speed > 0.3].mean()), 2)}
    errs = []
    for leg in legs:
        f = w.stop_frame(leg.name)
        h = float(pose_heading(pos[f], quat[f], eng.skel))
        stand = [g for g in w.segments if g.label == f"{leg.name}: stand"]
        g_end = stand[0].start + stand[0].frames - 1 if stand else f        # standing still: at the end of the pause
        errs.append({"leg": leg.name, "hips_error_cm": round(float(np.linalg.norm(hips[f] - leg.path[-1]) * 100), 2),
                     "heading_error_deg": round(abs(float(np.degrees((h - leg.end_heading + np.pi) % (2 * np.pi) - np.pi))), 1),
                     "hips_speed_on_arrival_mps": round(float(speed[f - 4:f + 1].max()), 3),
                     "hips_speed_end_of_stop_mps": round(float(speed[g_end - 4:g_end + 1].max()), 3)})
    out["stops"] = errs
    dev = []
    bounds = [0] + [w.stop_frame(leg.name) for leg in legs]
    for leg, a, b in zip(legs, bounds[:-1], bounds[1:]):
        dev.append(round(float(distance_to_polyline(hips[a:b + 1], leg.path).max() * 100), 1))
    out["largest_distance_from_path_cm"] = dev
    return out, hips


def print_variant(key, mk, gen_s, lock_s):
    keep = ("penetration_rate", "penetration_rate_furniture_and_walls", "penetration_rate_floor", "deepest_penetration_cm",
            "frames_per_object", "floating_rate", "largest_support_gap_cm", "lowest_body_point_cm")
    print(f"== {key}: MotionBricks {gen_s:.2f} s, foot lock {lock_s:.3f} s")
    for when in ("before_foot_lock", "after_foot_lock"):
        d = mk[when]
        print(f" {when}:", json.dumps({k: v for k, v in d.items() if k not in ("stops", "contact_checks")}))
        print("    contacts:", json.dumps({k: d["contact_checks"][k] for k in keep}))
    print(" stops:", json.dumps(mk["after_foot_lock"]["stops"]))
    print(" lock:", json.dumps(mk["foot_lock"]), flush=True)


def body_and_contacts(body, checker, pos, quat):
    t = time.perf_counter()
    verts = body.vertices(pos, quat)
    t_body = time.perf_counter() - t
    t = time.perf_counter()
    frames = [checker.frame(v) for v in verts]
    t_check = time.perf_counter() - t
    r = rates(frames)
    r["seconds_body_surface"] = round(t_body, 2)
    r["seconds_checks"] = round(t_check, 2)
    return verts, r


def control_checks(body, checker, stand, spots):
    """The measures must find errors we plant on purpose."""
    res = {}
    cases = {
        "free floor": ((1.0, 0.0), 0.0, 0.0),
        "stove spot": (tuple(spots["stove"][0]), spots["stove"][1], 0.0),
        "pushed 35 cm toward the stove": (tuple(spots["stove"][0] + 0.35 * np.array([np.sin(spots["stove"][1]), np.cos(spots["stove"][1])])), spots["stove"][1], 0.0),
        "lifted 3 cm": ((1.0, 0.0), 0.0, 0.03),
        "sunk 2 cm": ((1.0, 0.0), 0.0, -0.02),
    }
    for name, (xz, h, dy) in cases.items():
        p, q = face_pose(*stand, xz, h)
        p[0, 1] += dy
        r = checker.frame(body.vertices(p[None], q[None])[0])
        res[name] = {"penetration_cm": round(max(r["depth_m"], r["floor_depth_m"]) * 100, 2), "object": r["object"],
                     "support_gap_cm": round(r["support_gap_m"] * 100, 2)}
    ok = (res["free floor"]["penetration_cm"] == 0 and res["stove spot"]["penetration_cm"] == 0
          and res["pushed 35 cm toward the stove"]["penetration_cm"] >= 0.5
          and res["lifted 3 cm"]["support_gap_cm"] > 0.5 * 1.5 and res["sunk 2 cm"]["penetration_cm"] >= 0.5
          and abs(res["free floor"]["support_gap_cm"]) <= 0.5)
    return res, ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-video", action="store_true")
    args = ap.parse_args()
    RUN.mkdir(parents=True, exist_ok=True)
    vids = RUN / "videos"
    t_all = time.perf_counter()
    m, checks, timing = {}, {}, {}

    t = time.perf_counter()
    scene = load_scene("FloorPlan1")
    fm = FP.build_floor_map(scene)
    spots, legs, start_heading = plan_route(scene, fm)
    timing["map_and_paths"] = round(time.perf_counter() - t, 2)
    m["floor_map"] = {"cell_cm": FP.CELL * 100, "cells": list(fm.blocked.shape), "free_share": round(float((~fm.blocked).mean()), 3),
                      "walk_radius_m": FP.WALK_RADIUS, "stand_radius_m": FP.STAND_RADIUS}
    m["spots"] = {k: {"xz": np.round(xz, 3).tolist(), "facing_deg": round(float(np.degrees(h)), 1),
                      "for": SPOT_TARGETS.get(k, "Door"), "clearance_m": round(float(fm.clearance_at(xz)), 3)} for k, (xz, h) in spots.items()}
    m["legs"] = [{"leg": l.name, "length_m": round(FP.path_length(l.path), 2), "corners": len(l.path) - 2,
                  "path_xz": np.round(l.path, 3).tolist(), "smallest_clearance_m": (lambda c: None if c is None else round(c, 3))(path_clearance(fm, l.path))}
                 for l in legs]
    cl = [r["smallest_clearance_m"] for r in m["legs"] if r["smallest_clearance_m"] is not None]
    checks["1_paths_keep_body_radius"] = bool(min(cl) >= FP.WALK_RADIUS - FP.CELL)

    eng = MotionBricksCPU()
    skel = eng.skel
    _, idle = load_clip(CLIP_DIR / STAND_CLIP)
    _, walkclip = load_clip(CLIP_DIR / WALK_CLIP)
    sp, sq = idle.frames_at([1.0])
    stand = (sp[0], sq[0])
    window = walkclip.frames_at(3.0 + np.arange(4) / 30)
    start = face_pose(*stand, spots["door"][0], start_heading)

    from .soma_body import SomaBody
    t = time.perf_counter()
    body = SomaBody(sole_lift=True)
    timing["body_load"] = round(time.perf_counter() - t, 2)
    m["body_sole_lift_cm"] = round(body.lift * 100, 2)
    t = time.perf_counter()
    checker = ContactChecker(scene, body.faces, floor_y=fm.floor_y)
    timing["checker_setup"] = round(time.perf_counter() - t, 2)
    m["checker_points"] = int(len(checker.points))
    m["controls"], checks["3_measures_find_planted_errors"] = control_checks(body, checker, stand, spots)

    walker = Walker(eng, stand, window, lookahead=LOOKAHEAD, replan=REPLAN)
    ground = standing_heights(skel, *stand)
    m["standing_heights_m"] = {k: [round(a, 4), round(b, 4)] for k, (a, b) in ground.items()}
    variants = {}
    for key, turn_first in (("walk straight off", False), ("turn on the spot first", True)):
        w, gen_s = walk_variant(walker, legs, start, turn_first)
        pos, quat, con = w.pos, w.quat, w.contacts
        raw, hips = evaluate_walk(eng, legs, w, pos, quat)
        raw["smallest_hips_clearance_m"] = round(float(fm.clearance_at(hips).min()), 3)
        t = time.perf_counter()
        lp, lq, lock_rep = lock_feet(skel, pos, quat, con, ground=ground)
        lock_s = time.perf_counter() - t
        locked, _ = evaluate_walk(eng, legs, w, lp, lq)
        locked["smallest_hips_clearance_m"] = raw["smallest_hips_clearance_m"]
        v_raw, c_raw = body_and_contacts(body, checker, pos, quat)
        v_lock, c_lock = body_and_contacts(body, checker, lp, lq)
        variants[key] = {"walk": w, "raw": (pos, quat, v_raw), "locked": (lp, lq, v_lock)}
        m[key] = {"generations": [{"label": g.label, "start_frame": g.start, "frames": g.frames, "tokens": g.tokens, "ms": g.ms,
                                   "target_xz": [float(x) for x in g.target_xz]} for g in w.segments],
                  "seconds_motionbricks": round(gen_s, 2), "seconds_foot_lock": round(lock_s, 3),
                  "before_foot_lock": {**raw, "contact_checks": {k: v for k, v in c_raw.items() if k != "per_frame"}},
                  "after_foot_lock": {**locked, "contact_checks": {k: v for k, v in c_lock.items() if k != "per_frame"}},
                  "foot_lock": lock_rep}
        name = key.replace(" ", "_")
        np.savez_compressed(RUN / f"motion_{name}.npz", pos=lp, quat=lq, pos_before_lock=pos, quat_before_lock=quat,
                            foot_contacts=con, joint_names=np.array(skel.names), parents=skel.parents, fps=FPS)
        (RUN / f"per_frame_{name}.json").write_text(json.dumps({"before_foot_lock": c_raw["per_frame"], "after_foot_lock": c_lock["per_frame"]}), encoding="utf-8")
        print_variant(key, m[key], gen_s, lock_s)

    def stops_ok(key):
        return all(s["hips_error_cm"] < 10 and s["heading_error_deg"] < 15 and s["hips_speed_end_of_stop_mps"] < 0.1
                   for s in m[key]["after_foot_lock"]["stops"])
    checks["2_stops_at_every_spot"] = all(stops_ok(k) for k in variants)
    checks["4_foot_lock_keeps_bones_and_reaches"] = all(
        m[k]["foot_lock"]["bone_length_change_max_mm"] < 0.01 and
        all(m[k]["foot_lock"][s]["solved_ankle_error_max_mm"] < 1.0 for s in ("Left", "Right")) for k in variants)
    checks["5_planted_feet_as_still_as_real_walking"] = all(
        m[k]["after_foot_lock"]["planted_foot_speed_median_cmps"] <= REAL_WALK_PLANTED_SPEED_CMPS for k in variants)
    motion_s = max(m[k]["after_foot_lock"]["seconds"] for k in variants)
    compute = max(m[k]["seconds_motionbricks"] + m[k]["seconds_foot_lock"] for k in variants)
    checks["6_motion_faster_than_real_time"] = bool(compute < motion_s)
    m["timing_seconds"] = timing

    if not args.no_video:
        t = time.perf_counter()
        render(scene, body, spots, legs, variants, vids)
        timing["rendering"] = round(time.perf_counter() - t, 1)

    timing["whole_run"] = round(time.perf_counter() - t_all, 1)
    m["checks"] = checks
    m["all_checks_pass"] = all(checks.values())
    (RUN / "metrics.json").write_text(json.dumps(m, **JSON), encoding="utf-8")
    print(json.dumps(checks, indent=1), "\nall pass:", m["all_checks_pass"], "| whole run", timing["whole_run"], "s")


def render(scene, body, spots, legs, variants, vids):
    lines = [(np.column_stack([l.path[:, 0], np.full(len(l.path), 0.02), l.path[:, 1]]), c) for l, c in zip(legs, PATH_COLORS)]
    highlight = ["Fridge_1", "Egg_1", "Stove", "Bowl_1", "Door"]
    r = SceneRenderer(scene, body.faces, highlight=highlight, lines=lines)
    views = standard_views(scene)
    stove_xz, stove_h = spots["stove"]
    side = np.array([np.cos(stove_h), -np.sin(stove_h)])            # to the person's side
    feet_view = {"position": (stove_xz[0] + 1.3 * side[0], 0.45, stove_xz[1] + 1.3 * side[1]),
                 "focal": (stove_xz[0], 0.12, stove_xz[1]), "fov": 40}
    for key, v in variants.items():
        name = key.replace(" ", "_")
        verts = v["locked"][2]
        r.video(views["top"], verts, vids / f"{name}_top.mp4", title=f"M02 {key}, from above")
        r.video(views["corner_door"], verts, vids / f"{name}_corner.mp4", title=f"M02 {key}")
        step = int(FPS)
        r.still(views["top"], verts[::step], vids / f"{name}_every_second_top.png")
    # Feet at the stove stop, before and after foot locking (the chosen variant).
    key = "walk straight off"
    v = variants[key]
    f_stop = v["walk"].stop_frame("fridge to stove")
    a, b = max(0, f_stop - 75), min(len(v["raw"][2]), f_stop + 45)
    r.video(feet_view, v["raw"][2][a:b], vids / "feet_at_stove_before_lock.mp4", title="M02 feet arriving at the stove, before foot locking")
    r.video(feet_view, v["locked"][2][a:b], vids / "feet_at_stove_after_lock.mp4", title="M02 feet arriving at the stove, after foot locking")
    r.still(views["corner_door"], v["locked"][2][f_stop], vids / "at_stove_corner.png")


if __name__ == "__main__":
    main()
