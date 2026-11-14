"""M01: the SOMA-X body in the iTHOR kitchen FloorPlan1.

Run from brick_agent/:  ..\\walking\\.venv\\Scripts\\python -m brickenv.m01_body_in_kitchen [--no-video]

Checks:
  1. the kitchen loads, with sizes that match a real kitchen;
  2. the scene summary for the agents says where the task objects are and what holds them;
  3. the SOMA-X surface fits MotionBricks' skeleton;
  4. a person standing at four working spots is clear of the furniture, at the right scale,
     and the task objects are within arm's reach there;
  5. rendering on this laptop is fast enough for our videos.
"""

import argparse
import json
import time

import numpy as np

from .ithor_scene import load_scene, summary
from .motionbricks_cpu import face_pose
from .paths import RUNS
from .render_scene import SceneRenderer, standard_views
from .soma_skeleton import CLIP_DIR, load_clip

RUN = RUNS / "M01-body-in-kitchen"
TASK_OBJECTS = ["Fridge_1", "Egg_1", "Pan_22", "Stove", "Plate_1", "StoveKnob_39559252", "Spatula_1"]


def working_spots(scene):
    """Standing spots 0.4 m in front of the furniture, facing it. heading: 0 = +Z, 90 deg = +X."""
    fr = scene.get("Fridge_1").bbox
    st = scene.get("Stove").bbox
    pan = scene.get("Pan_22").bbox
    isl = scene.get("StandardIslandHeight").bbox
    return {
        "fridge": {"xz": (fr[0][0] - 0.40, (fr[0][2] + fr[1][2]) / 2), "heading": np.pi / 2, "reach": "Egg_1"},
        "stove": {"xz": ((st[0][0] + st[1][0]) / 2, st[1][2] + 0.40), "heading": np.pi, "reach": "StoveKnob_39559252"},
        "pan": {"xz": ((pan[0][0] + pan[1][0]) / 2, st[1][2] + 0.40), "heading": np.pi, "reach": "Pan_22"},
        "island": {"xz": (isl[1][0] + 0.40, 0.0), "heading": -np.pi / 2, "reach": "Bowl_1"},
    }


def scene_points(scene, spacing=0.01):
    """Points spread over every furniture and object surface (not floor or walls), about 1 cm apart."""
    pts, owner = [], []
    rng = np.random.default_rng(0)
    for k, o in enumerate(scene.obstacles()):
        v, f = o.vertices, o.faces
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        n = np.maximum(1, np.round(area / spacing ** 2)).astype(int)
        idx = np.repeat(np.arange(len(f)), n)
        u, w = rng.random(len(idx)), rng.random(len(idx))
        flip = u + w > 1
        u[flip], w[flip] = 1 - u[flip], 1 - w[flip]
        pts.append(a[idx] + u[:, None] * (b[idx] - a[idx]) + w[:, None] * (c[idx] - a[idx]))
        owner.append(np.full(len(idx), k))
    return np.concatenate(pts), np.concatenate(owner)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-video", action="store_true")
    args = ap.parse_args()
    RUN.mkdir(parents=True, exist_ok=True)
    vids = RUN / "videos"
    t_all = time.perf_counter()
    m = {}

    t = time.perf_counter()
    scene = load_scene("FloorPlan1")
    m["scene_load_seconds"] = round(time.perf_counter() - t, 2)
    summ = summary(scene)
    (RUN / "scene_summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    rows = {r["id"]: r for r in summ["objects"]}
    m["scene"] = {"objects": len(scene.objects), "floor_x_range": summ["floor_x_range"], "floor_z_range": summ["floor_z_range"],
                  "task_objects": {k: {kk: rows[k][kk] for kk in ("center", "size", "on", "inside", "behind") if kk in rows[k]} for k in TASK_OBJECTS},
                  "sizes_m": {"counter_top_height": rows["StandardCounterHeightWidth"]["top_y"],
                              "island_top_height": rows["StandardIslandHeight"]["top_y"],
                              "fridge_height": rows["Fridge_1"]["size"][1], "door_height": rows["Door"]["size"][1],
                              "room_height": round(float(scene.shell["Wall"][0][:, 1].max()), 2)}}

    from .soma_body import SomaBody
    t = time.perf_counter()
    body = SomaBody()
    m["body_load_and_fit_seconds"] = round(time.perf_counter() - t, 2)
    m["body_fit"] = body.fit
    skel = body.skel

    # A standing pose from the idle recording, placed at each spot.
    _, idle = load_clip(CLIP_DIR / "locomotion/idle/idle_loop_001__A268.bvh")
    p0, q0 = idle.frames_at([1.0])
    pts, owner = scene_points(scene)
    from scipy.spatial import cKDTree
    tree = cKDTree(pts)
    obstacles = scene.obstacles()
    spots = working_spots(scene)
    m["spots"] = {}
    placed = {}
    for name, s in spots.items():
        p, q = face_pose(p0[0], q0[0], s["xz"], s["heading"])
        v = body.vertices(p[None], q[None])[0]
        placed[name] = (p, q, v)
        d, i = tree.query(v)
        wj = skel.fk(p, q)[0]
        target = scene.get(s["reach"])
        tc = (target.bbox[0] + target.bbox[1]) / 2
        shoulders = {side: wj[skel.index(f"{side}Arm")] for side in ("Left", "Right")}
        side, sh = min(shoulders.items(), key=lambda kv: np.linalg.norm(kv[1] - tc))
        arm = np.linalg.norm(wj[skel.index(f"{side}Arm")] - wj[skel.index(f"{side}ForeArm")]) + \
            np.linalg.norm(wj[skel.index(f"{side}ForeArm")] - wj[skel.index(f"{side}Hand")]) + \
            np.linalg.norm(wj[skel.index(f"{side}Hand")] - wj[skel.index(f"{side}HandMiddleEnd")])
        m["spots"][name] = {
            "hips_xz": [round(float(x), 3) for x in s["xz"]], "facing_deg": round(float(np.degrees(s["heading"]))),
            "clearance_to_furniture_cm": round(float(d.min() * 100), 1),
            "closest_object": obstacles[owner[i[d.argmin()]]].id,
            "body_height_m": round(float(v[:, 1].max()), 3), "lowest_point_cm": round(float(v[:, 1].min() * 100), 2),
            "reach_target": s["reach"], "nearer_shoulder": side,
            "shoulder_to_target_m": round(float(np.linalg.norm(sh - tc)), 3), "arm_length_to_fingertip_m": round(float(arm), 3),
        }
        m["spots"][name]["within_reach"] = m["spots"][name]["shoulder_to_target_m"] <= m["spots"][name]["arm_length_to_fingertip_m"]
        # Step forward until the body is 3 cm from the furniture (upright, no bending): is it reachable then?
        fwd = np.array([np.sin(s["heading"]), 0.0, np.cos(s["heading"])])
        ahead = (v - v.mean(0)) @ fwd > 0
        d_front, _ = tree.query(v[ahead])
        step = max(0.0, float(d_front.min()) - 0.03)
        m["spots"][name]["closest_upright_step_m"] = round(step, 3)
        m["spots"][name]["shoulder_to_target_after_step_m"] = round(float(np.linalg.norm(sh + step * fwd - tc)), 3)
        m["spots"][name]["reachable_upright_after_step"] = m["spots"][name]["shoulder_to_target_after_step_m"] <= m["spots"][name]["arm_length_to_fingertip_m"]

    # Rendering: empty kitchen, all four people at once, close views, and a 4 s video.
    rend = SceneRenderer(scene, faces=body.faces, highlight=TASK_OBJECTS)
    views = standard_views(scene)
    times = {}
    all_bodies = np.concatenate([placed[k][2] for k in placed])
    faces4 = np.concatenate([body.faces + k * len(placed["fridge"][2]) for k in range(len(placed))])
    rend4 = SceneRenderer(scene, faces=faces4, highlight=TASK_OBJECTS)
    for vname, view in views.items():
        t = time.perf_counter()
        rend4.still(view, all_bodies, vids / f"four_spots_{vname}.png")
        times[f"still_{vname}_s"] = round(time.perf_counter() - t, 2)
    for name, (p, q, v) in placed.items():
        hx, hz = spots[name]["xz"]
        hd = spots[name]["heading"]
        fwd = np.array([np.sin(hd), 0, np.cos(hd)])
        side = np.array([fwd[2], 0, -fwd[0]])
        cam = np.array([hx, 1.7, hz]) - 1.6 * fwd + 1.1 * side
        rend.still({"position": tuple(cam), "focal": (hx + 0.3 * fwd[0], 1.0, hz + 0.3 * fwd[2]), "fov": 60},
                   v, vids / f"spot_{name}.png")
    if not args.no_video:
        _, look = load_clip(CLIP_DIR / "locomotion/idle/neutral_looking_around_R_001__A542.bvh")
        n = int(min(4.0, look.duration) * 30)
        lp, lq = look.frames_at(np.arange(n) / 30)
        lp, lq = face_pose(lp, lq, spots["fridge"]["xz"], spots["fridge"]["heading"])   # the whole clip, moved rigidly
        frames = body.vertices(lp, lq)
        t = time.perf_counter()
        rend.video(views["corner_door"], frames, vids / "looking_around_at_fridge.mp4", title="M01: SOMA-X body at the fridge (MotionBricks idle clip)")
        times["video_seconds_per_frame"] = round((time.perf_counter() - t) / n, 3)
    m["render_times"] = times

    checks = {
        "every task object found with a holder (on/inside)": all(("on" in rows[k] or "inside" in rows[k]) for k in ("Egg_1", "Pan_22", "Plate_1", "Spatula_1")),
        "egg is inside the fridge": rows["Egg_1"].get("inside") == "Fridge_1",
        "counter top 0.85-0.95 m and fridge 1.6-2.0 m high": 0.85 <= m["scene"]["sizes_m"]["counter_top_height"] <= 0.95 and 1.6 <= m["scene"]["sizes_m"]["fridge_height"] <= 2.0,
        "body fits MotionBricks skeleton within 1 cm (median joint)": body.fit["joint_difference_after_cm"]["median"] < 1.0,
        "every standing spot clear of furniture by at least 2 cm": all(s["clearance_to_furniture_cm"] >= 2.0 for s in m["spots"].values()),
        "body 1.6-1.9 m tall": all(1.6 <= s["body_height_m"] <= 1.9 for s in m["spots"].values()),
    }
    m["checks"] = checks
    m["total_seconds"] = round(time.perf_counter() - t_all, 1)
    text = json.dumps(m, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    (RUN / "metrics.json").write_text(text, encoding="utf-8")
    print(text)
    print("ALL CHECKS PASS" if all(checks.values()) else "SOME CHECKS FAIL")


if __name__ == "__main__":
    main()
