"""M00: does MotionBricks run correctly on this laptop's CPU, and can it start from one pose?

Run from brick_agent/:  ..\\walking\\.venv\\Scripts\\python -m brickenv.m00_motionbricks_cpu [--no-video]

Tests (written to runs/M00-motionbricks-cpu/metrics.json):
  A. Fill in real recordings: take 4 real poses and the real pose 1.37 s later from a
     recorded clip, generate between them, compare with what the actor really did.
     With endpoint correction off, the network's own first/last frames must land near
     the poses we gave it; that only happens if our input encoding is right.
  B. Bug controls: the same with two realistic encoding bugs (no alignment, left/right
     swapped). Their gaps must be much larger, which shows test A can catch bugs.
  C. One pose versus four: start from one pose repeated four times (what MotionBricks'
     runtime does at the start) versus four real poses.
  D. A walk through waypoints, starting from one standing pose: stop-and-go (one target
     pose per waypoint) and continuous (moving targets with early transition).
"""

import argparse
import json
import platform
import time

import numpy as np

from . import quat as Q
from .motionbricks_cpu import (GenerationConfig, MotionBricksCPU, face_pose, play_chain, pose_heading,
                               seed_context)
from .paths import RUNS
from .soma_skeleton import CLIP_DIR, load_clip

RUN = RUNS / "M00-motionbricks-cpu"
K = 12                         # tokens -> 42 frames -> 1.37 s, so the real clip has a frame for every generated one
F = 4 * K - 6
CLIPS = {
    "walk": ("locomotion/bs_1d_linear/Neutral_walk_forward_002__A057.bvh", 2.0),
    "jog": ("locomotion/bs_1d_linear/neutral_jog_ff_180_R_001__A534.bvh", 2.0),
    "crouch walk": ("locomotion/bs_2d_directional_crouch/crouch_ff_loop_180_R_001__A196.bvh", 2.0),
    "idle": ("locomotion/idle/idle_loop_001__A268.bvh", 2.0),
    "sit down": ("sitting/sit_on_chair_start_R_001__A047.bvh", 0.6),
    "avoid obstacle": ("avoidance/neutral_avoid_obstacle_bend_down_walk_ff_180_R_001__A543.bvh", 1.0),
}


def joints(eng, p, q):
    return eng.skel.fk(p, q)[0][..., eng.model_to_pose, :]


def gaps(eng, g, cp, cq, tp, tq):
    a = np.linalg.norm(joints(eng, g.pos[0], g.quat[0]) - joints(eng, cp[-1], cq[-1]), axis=-1).mean()
    b = np.linalg.norm(joints(eng, g.pos[-1], g.quat[-1]) - joints(eng, tp[0], tq[0]), axis=-1).mean()
    return a * 100, b * 100


def interp_baseline(cp, cq, tp, tq, n):
    w = np.linspace(0, 1, n)[:, None, None]
    pos = cp[-1][None] * (1 - w) + tp[0][None] * w
    quat = Q.slerp(np.broadcast_to(cq[-1], (n,) + cq[-1].shape), np.broadcast_to(tq[0], (n,) + tq[0].shape), w[..., 0])
    return pos, quat


def test_a_b_c(eng):
    res = {"A_fill_in_real_clips": {}, "B_bug_controls": {}, "C_one_pose_vs_four": {}}
    cfg_raw = GenerationConfig(allowed_token_counts=(K,), correct_generated_diff=False)
    cfg = GenerationConfig(allowed_token_counts=(K,))
    t1_off = (F - 1) / 30
    for name, (rel, t0) in CLIPS.items():
        skel, clip = load_clip(CLIP_DIR / rel)
        if t0 + t1_off + 0.2 > clip.duration:
            t0 = max(0.2, clip.duration - t1_off - 0.2)
        cp, cq = clip.frames_at(t0 - np.arange(3, -1, -1) / 30)
        tp, tq = clip.frames_at(t0 + t1_off + np.arange(4) / 30)
        gt = joints(eng, *clip.frames_at(t0 + np.arange(F) / 30))
        g_raw = eng.generate(cp, cq, tp, tq, cfg_raw)
        g = eng.generate(cp, cq, tp, tq, cfg)
        bp, bq = interp_baseline(cp, cq, tp, tq, F)
        travel = np.linalg.norm(gt[-1, 0, [0, 2]] - gt[0, 0, [0, 2]])
        res["A_fill_in_real_clips"][name] = {
            "clip": rel, "context_ends_s": round(t0, 3), "hips_travel_m": round(float(travel), 2),
            "raw_start_gap_cm": round(gaps(eng, g_raw, cp, cq, tp, tq)[0], 2),
            "raw_end_gap_cm": round(gaps(eng, g_raw, cp, cq, tp, tq)[1], 2),
            "corrected_gaps_cm": [round(x, 3) for x in gaps(eng, g, cp, cq, tp, tq)],
            "mean_joint_error_vs_recording_cm": round(float(np.linalg.norm(joints(eng, g.pos, g.quat) - gt, axis=-1).mean() * 100), 2),
            "same_for_plain_interpolation_cm": round(float(np.linalg.norm(joints(eng, bp, bq) - gt, axis=-1).mean() * 100), 2),
        }
        if name == "walk":
            res["B_bug_controls"] = bug_controls(eng, cp, cq, tp, tq, cfg_raw)
            res["B_bug_controls"]["correct_encoding_start_gap_cm"] = res["A_fill_in_real_clips"]["walk"]["raw_start_gap_cm"]
            res["E_move_and_turn_input"] = equivariance(eng, cp, cq, tp, tq, cfg_raw)
            res["F_foot_slide_reference"] = foot_slide_reference(eng, clip)
        if name in ("walk", "idle"):
            sp, sq = seed_context(cp[-1], cq[-1])
            g1 = eng.generate(sp, sq, tp, tq, cfg)
            res["C_one_pose_vs_four"][name] = {
                "four_real_poses_error_cm": res["A_fill_in_real_clips"][name]["mean_joint_error_vs_recording_cm"],
                "one_pose_repeated_error_cm": round(float(np.linalg.norm(joints(eng, g1.pos, g1.quat) - gt, axis=-1).mean() * 100), 2),
            }
    return res


def bug_controls(eng, cp, cq, tp, tq, cfg_raw):
    """Two realistic encoding bugs. Each must give a much larger raw start gap than the correct encoding."""
    names = eng.skel.names
    good = eng.model_to_pose.copy()
    eng.model_to_pose = np.array([names.index(names[j].replace("Left", "@").replace("Right", "Left").replace("@", "Right")) for j in good])
    g_lr = eng.generate(cp, cq, tp, tq, cfg_raw)
    eng.model_to_pose = good
    real_to_6d = Q.to_6d
    Q.to_6d = lambda q: np.concatenate([Q.rotate(q, np.array([0, 1.0, 0])), Q.rotate(q, np.array([1.0, 0, 0]))], -1)
    try:
        g_6d = eng.generate(cp, cq, tp, tq, cfg_raw)
    finally:
        Q.to_6d = real_to_6d
    return {"bug_left_right_swapped_start_gap_cm": round(gaps(eng, g_lr, cp, cq, tp, tq)[0], 2),
            "bug_6d_columns_swapped_start_gap_cm": round(gaps(eng, g_6d, cp, cq, tp, tq)[0], 2)}


def _move_and_turn(p, q, deg=120.0, shift=(3.0, 0.0, -1.5)):
    r = Q.yaw(np.radians(deg))
    p, q = p.copy(), q.copy()
    p[..., 0, :] = Q.rotate(r, p[..., 0, :]) + np.array(shift)
    q[..., 0, :] = Q.mul(r, q[..., 0, :])
    return p, q


def equivariance(eng, cp, cq, tp, tq, cfg_raw):
    """Turning the whole input by 120 degrees and moving it 3.4 m must turn and move the output the same way.

    That is exactly what the alignment step guarantees; without it the output changes."""
    out = {}
    for align in (True, False):
        eng.align_inputs = align
        moved = eng.generate(*_move_and_turn(cp, cq), *_move_and_turn(tp, tq), cfg_raw)
        plain = eng.generate(cp, cq, tp, tq, cfg_raw)
        d = np.linalg.norm(joints(eng, *_move_and_turn(plain.pos, plain.quat)) - joints(eng, moved.pos, moved.quat), axis=-1).max()
        out["with_alignment_max_difference_cm" if align else "control_without_alignment_max_difference_cm"] = round(float(d * 100), 4)
    eng.align_inputs = True
    return out


def foot_slide_reference(eng, clip):
    """The foot measures of D on real recorded walking, and on MotionBricks filling in that walking.

    Real clips have no contact labels, so the contacts MotionBricks predicts for the same stretch are used for both."""
    gen, real = [], []
    for t0 in (1.5, 2.5, 3.5, 4.5):
        cp, cq = clip.frames_at(t0 - np.arange(3, -1, -1) / 30)
        tp, tq = clip.frames_at(t0 + (F - 1) / 30 + np.arange(4) / 30)
        g = eng.generate(cp, cq, tp, tq, GenerationConfig(allowed_token_counts=(K,)))
        gen.append(motion_quality(eng, g.pos, g.quat, g.foot_contacts))
        real.append(motion_quality(eng, *clip.frames_at(t0 + np.arange(F) / 30), g.foot_contacts))
    pick = lambda rows, k: round(float(np.mean([r[k] for r in rows])), 2)
    return {
        "real_walk_planted_foot_speed_median_cmps": pick(real, "planted_foot_speed_median_cmps"),
        "real_walk_lowest_toe_joint_height_cm": round(min(r["lowest_toe_joint_height_cm"] for r in real), 2),
        "motionbricks_fill_in_planted_foot_speed_median_cmps": pick(gen, "planted_foot_speed_median_cmps"),
        "motionbricks_fill_in_lowest_toe_joint_height_cm": round(min(r["lowest_toe_joint_height_cm"] for r in gen), 2),
    }


def motion_quality(eng, pos, quat, contacts, fps=30.0):
    wpos = eng.skel.fk(pos, quat)[0]
    feet = [eng.skel.index(n) for n in ("LeftFoot", "LeftToeBase", "RightFoot", "RightToeBase")]
    fp = wpos[:, feet]
    speed = np.linalg.norm(np.diff(fp[:, :, [0, 2]], axis=0), axis=-1) * fps          # (F-1, 4)
    planted = (contacts[1:] > 0.5) & (contacts[:-1] > 0.5)
    jump = np.linalg.norm(np.diff(wpos, axis=0), axis=-1).max(1) * fps                  # fastest joint per frame
    root_speed = np.linalg.norm(np.diff(wpos[:, 0, [0, 2]], axis=0), axis=-1) * fps
    return {
        "seconds": round(len(pos) / fps, 2),
        "planted_foot_speed_median_cmps": round(float(np.median(speed[planted]) * 100), 2) if planted.any() else None,
        "planted_foot_speed_p90_cmps": round(float(np.percentile(speed[planted], 90) * 100), 2) if planted.any() else None,
        "lowest_toe_joint_height_cm": round(float(fp[:, [1, 3], 1].min() * 100), 2),
        "fastest_joint_mps": round(float(jump.max()), 2),
        "max_hips_ground_speed_mps": round(float(root_speed.max()), 2),
    }


def test_d(eng, render):
    skel, idle = load_clip(CLIP_DIR / "locomotion/idle/idle_loop_001__A268.bvh")
    _, walk = load_clip(CLIP_DIR / "locomotion/bs_1d_linear/Neutral_walk_forward_002__A057.bvh")
    sp, sq = idle.frames_at([1.0])
    sp, sq = face_pose(sp[0], sq[0], (0.0, 0.0), 0.0)                       # stand at origin facing +Z
    stand_p, stand_q = idle.frames_at([1.0])
    waypoints = [((0.0, 2.0), 0.0), ((1.8, 2.6), np.pi / 2), ((2.2, 0.6), np.pi), ((0.0, 0.0), -np.pi / 2)]
    out = {"waypoints_xz_heading_deg": [[list(w), round(float(np.degrees(h)))] for w, h in waypoints]}

    # D1 stop-and-go: one standing target pose per waypoint
    targets = [face_pose(stand_p, stand_q, xz, h) for xz, h in waypoints]
    t = time.perf_counter()
    p1, q1, c1, s1 = play_chain(eng, sp, sq, targets)
    gen_s = time.perf_counter() - t
    out["D1_stop_and_go"] = {"generations": len(s1), "segments": s1, "compute_seconds": round(gen_s, 2),
                             **motion_quality(eng, p1, q1, c1)}
    end_err = []
    wp1 = eng.skel.fk(p1, q1)[0]
    for (start, n, _, _), (xz, h) in zip(s1, waypoints):
        f = start + n - 1
        end_err.append(float(np.linalg.norm(wp1[f, 0, [0, 2]] - np.array(xz)) * 100))
    out["D1_stop_and_go"]["hips_error_at_waypoints_cm"] = [round(e, 2) for e in end_err]

    # D2 continuous: moving 4-pose walk targets placed along the path, each one a guide (early transition),
    # then a standing pose at the end.
    path = np.array([[0, 0]] + [list(w) for w, _ in waypoints])
    seg_len = np.linalg.norm(np.diff(path, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg_len)])
    ds = np.arange(1.3, cum[-1] - 0.6, 1.3)
    wtp, wtq = walk.frames_at(3.0 + np.arange(4) / 30)
    targets2, early = [], []
    for d in ds:
        i = min(np.searchsorted(cum, d) - 1, len(seg_len) - 1)
        u = (d - cum[i]) / seg_len[i]
        xz = path[i] + u * (path[i + 1] - path[i])
        dirv = path[i + 1] - path[i]
        targets2.append(face_pose(wtp, wtq, xz, np.arctan2(dirv[0], dirv[1])))
        early.append(10)
    targets2.append(targets[-1]); early.append(0)
    t = time.perf_counter()
    p2, q2, c2, s2 = play_chain(eng, sp, sq, targets2, early)
    gen_s = time.perf_counter() - t
    wp2 = eng.skel.fk(p2, q2)[0]
    out["D2_continuous"] = {"generations": len(s2), "segments": s2, "compute_seconds": round(gen_s, 2),
                            "final_hips_error_cm": round(float(np.linalg.norm(wp2[-1, 0, [0, 2]]) * 100), 2),
                            "path_length_m": round(float(cum[-1]), 2), **motion_quality(eng, p2, q2, c2)}

    np.savez_compressed(RUN / "motion_stop_and_go.npz", pos=p1, quat=q1, foot_contacts=c1, joint_names=np.array(eng.skel.names), parents=eng.skel.parents, fps=30.0)
    np.savez_compressed(RUN / "motion_continuous.npz", pos=p2, quat=q2, foot_contacts=c2, joint_names=np.array(eng.skel.names), parents=eng.skel.parents, fps=30.0)
    if render:
        from .render_skeleton import render as rnd
        marks = [np.array([x, 0, z]) for (x, z), _ in waypoints]
        vids = RUN / "videos"
        rnd(vids / "D1_stop_and_go.mp4", p1, q1, eng.skel, contacts=c1, title="M00 D1: stop at every waypoint (one target pose each)",
            markers=marks, sheet_path=vids / "D1_stop_and_go_sheet.png")
        rnd(vids / "D2_continuous.mp4", p2, q2, eng.skel, contacts=c2, title="M00 D2: walk through waypoints (moving targets, early transition)",
            markers=marks, sheet_path=vids / "D2_continuous_sheet.png")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-video", action="store_true")
    args = ap.parse_args()
    RUN.mkdir(parents=True, exist_ok=True)
    t_all = time.perf_counter()
    eng = MotionBricksCPU()
    metrics = {"machine": {"cpu": platform.processor(), "python": platform.python_version()},
               "model_load_seconds": round(eng.load_seconds, 2)}
    # timing: 10 generations, steady state
    _, walk = load_clip(CLIP_DIR / CLIPS["walk"][0])
    cp, cq = walk.frames_at(2.0 - np.arange(3, -1, -1) / 30)
    tp, tq = walk.frames_at(3.4 + np.arange(4) / 30)
    eng.generate(cp, cq, tp, tq)
    ts = []
    for _ in range(10):
        t = time.perf_counter(); eng.generate(cp, cq, tp, tq); ts.append(time.perf_counter() - t)
    metrics["seconds_per_generation"] = {"median": round(float(np.median(ts)), 3), "max": round(float(np.max(ts)), 3)}
    metrics.update(test_a_b_c(eng))
    metrics["D_walk_through_waypoints"] = test_d(eng, not args.no_video)

    A = metrics["A_fill_in_real_clips"]
    B = metrics["B_bug_controls"]
    checks = {
        "raw gaps under 5 cm on every clip": all(v["raw_start_gap_cm"] < 5 and v["raw_end_gap_cm"] < 5 for v in A.values()),
        "corrected gaps under 1 mm": all(max(v["corrected_gaps_cm"]) < 0.1 for v in A.values()),
        "bug controls at least 3x worse": min(B["bug_6d_columns_swapped_start_gap_cm"], B["bug_left_right_swapped_start_gap_cm"]) > 3 * B["correct_encoding_start_gap_cm"],
        "moving and turning the input moves the output identically (under 0.01 cm)": metrics["E_move_and_turn_input"]["with_alignment_max_difference_cm"] < 0.01,
        "starting from one repeated pose works when standing still (within 0.5 cm of four real poses)":
            abs(metrics["C_one_pose_vs_four"]["idle"]["one_pose_repeated_error_cm"] - metrics["C_one_pose_vs_four"]["idle"]["four_real_poses_error_cm"]) < 0.5,
        "generation under 0.5 s": metrics["seconds_per_generation"]["median"] < 0.5,
        "D1 reaches every waypoint within 1 cm": max(metrics["D_walk_through_waypoints"]["D1_stop_and_go"]["hips_error_at_waypoints_cm"]) < 1.0,
    }
    metrics["checks"] = checks
    metrics["total_seconds"] = round(time.perf_counter() - t_all, 1)
    (RUN / "metrics.json").write_text(json.dumps(metrics, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")
    print(json.dumps(metrics, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    print("ALL CHECKS PASS" if all(checks.values()) else "SOME CHECKS FAIL")


if __name__ == "__main__":
    main()
