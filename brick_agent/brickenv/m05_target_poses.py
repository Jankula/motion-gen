"""M05: what the number of target poses (MotionBricks' "Poses to Use", 1 to 4) does.

Run from brick_agent/:  ..\\walking\\.venv\\Scripts\\python -m brickenv.m05_target_poses

Every generation gets 4 context poses (the last 4 frames shown: where the body is and how it is
moving) and 1 to 4 target poses. The generated motion always ENDS at the first target pose; target
poses 2 to 4 are the frames that would come right after it (1/30 s apart). They are never shown,
they only tell the model how the body should be moving when it arrives:
  1 pose  = arrive and stop (no velocity), as in M04 scenario 1
  2 poses = arrive with this velocity
  3, 4    = arrive with this velocity, acceleration and momentum

Test: walk 9 m in a straight line, one target every 1.0 m, as in M04 scenario 1. The target is a
4-frame window of a real walk recording (consecutive frames, 30 Hz), placed with its first frame at
the waypoint. The same walk start is used 4 times, with the first 1, 2, 3 or 4 frames of every
target. Nothing else changes (no early transition, allowed lengths 8 to 14 tokens as before).

Writes runs/M05-target-poses/: poses_1.mp4 ... poses_4.mp4, compare.mp4 (all four side by side,
in step), metrics.json.
"""

import json
import time

import numpy as np

from .m04_motionbricks_showcase import FPS, View, foot_skate, max_joint_jump, smooth, standing
from .motionbricks_cpu import MotionBricksCPU, place_pose, play_chain, pose_heading
from .paths import RUNS
from .soma_body import SomaBody
from .soma_skeleton import CLIP_DIR, load_clip

RUN = RUNS / "M05-target-poses"
WALK_CLIP = "locomotion/bs_1d_linear/Neutral_walk_forward_002__A057.bvh"
WALK_T = 3.0           # seconds into the clip: steady walking
GAP = 1.0
N = 10


def walk_window(z):
    """4 consecutive walk frames, turned to face +Z, the first frame's hips over (0, z)."""
    _, clip = load_clip(CLIP_DIR / WALK_CLIP)
    p, q = clip.frames_at(WALK_T + np.arange(4) / FPS)
    p, q = place_pose(p, q, (0.0, 0.0), 0.0 - float(pose_heading(p[0], q[0])))
    p = p.copy()
    p[:, 0, [0, 2]] += np.array([0.0, z]) - p[0, 0, [0, 2]]
    return p, q


def metrics(skel, pos, quat, con, segs, gen_s):
    wp, _ = skel.fk(pos, quat)
    hips = wp[:, 0, [0, 2]]
    sp = np.linalg.norm(np.diff(smooth(hips, 3), axis=0), axis=1) * FPS
    ends = [s + n - 1 for s, n, _, _ in segs]
    F = len(pos)
    return {"frames": F, "motion_s": round(F / FPS, 2), "generation_s_cpu": round(gen_s, 2),
            "seconds_per_1m": [round(n / FPS, 2) for _, n, _, _ in segs],
            "mean_speed_m_s": round(float(np.linalg.norm(np.diff(hips, axis=0), axis=1).sum() / (F / FPS)), 2),
            "speed_at_each_waypoint_m_s": [round(float(sp[min(e, len(sp) - 1)]), 2) for e in ends],
            "slowest_between_first_and_last_waypoint_m_s": round(float(sp[ends[0]:ends[-2]].min()), 2),
            "foot_skate_while_in_contact": foot_skate(skel, pos, quat, con),
            "largest_joint_turn_between_frames": max_joint_jump(skel, quat)}


def main():
    RUN.mkdir(parents=True, exist_ok=True)
    engine = MotionBricksCPU()
    skel = engine.skel
    body = SomaBody(sole_lift=True)
    p0, q0 = standing()
    windows = [walk_window(GAP * k) for k in range(1, N)]
    out, allm = {}, {}
    for k in (1, 2, 3, 4):
        t = time.perf_counter()
        pos, quat, con, segs = play_chain(engine, p0, q0, [(p[:k], q[:k]) for p, q in windows])
        allm[f"poses_{k}"] = metrics(skel, pos, quat, con, segs, time.perf_counter() - t)
        out[k] = (pos, quat, segs)
        print(k, json.dumps(allm[f"poses_{k}"]))
        np.savez_compressed(RUN / f"poses_{k}.npz", pos=pos, quat=quat, contacts=con)
    (RUN / "metrics.json").write_text(json.dumps(allm, indent=1))

    # Render: one video per variant, and all four side by side in step (shorter ones hold their last frame).
    import imageio.v2 as imageio
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(size=18)
    ghosts = body.vertices(np.array([w[0][0] for w in windows]), np.array([w[1][0] for w in windows]))
    lo, hi = (-8.0, -5.0), (8.0, GAP * N + 4.0)
    F = max(len(v[0]) for v in out.values())
    tiles = {}
    for k, (pos, quat, segs) in out.items():
        verts = body.vertices(pos, quat)
        hips = smooth(skel.fk(pos, quat)[0][:, 0])
        view = View(body.faces, ghosts, lo, hi, (640, 400))
        frames = []
        for i in range(F):
            j = min(i, len(pos) - 1)
            f = hips[j] * [1, 0, 1] + [0, 0.85, 0.6]
            img = Image.fromarray(view.frame(verts[j], f + [-3.6, 1.0, 0.6], f, fov=45))
            d = ImageDraw.Draw(img)
            done = " (finished)" if i >= len(pos) else ""
            d.text((10, 8), f"{k} target pose{'s' if k > 1 else ''}   t = {i / FPS:5.2f} s{done}", fill=(20, 20, 20), font=font)
            d.text((10, 32), f"{len(pos) / FPS:.1f} s for 9 m", fill=(20, 20, 20), font=font)
            frames.append(np.asarray(img))
        view.pl.close()
        tiles[k] = frames
        with imageio.get_writer(RUN / f"poses_{k}.mp4", fps=FPS, codec="libx264", quality=7, macro_block_size=8,
                                ffmpeg_params=["-preset", "veryfast"]) as w:
            for img in frames[:len(pos)]:
                w.append_data(img)
    with imageio.get_writer(RUN / "compare.mp4", fps=FPS, codec="libx264", quality=7, macro_block_size=8,
                            ffmpeg_params=["-preset", "veryfast"]) as w:
        for i in range(F):
            w.append_data(np.vstack([np.hstack([tiles[1][i], tiles[2][i]]), np.hstack([tiles[3][i], tiles[4][i]])]))
    print("written", RUN)


if __name__ == "__main__":
    main()
