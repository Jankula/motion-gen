"""M04: what MotionBricks alone does with the poses we give it. No kitchen, just a floor.

Run from brick_agent/:  ..\\walking\\.venv\\Scripts\\python -m brickenv.m04_motionbricks_showcase [--only 1,3]

Five scenarios, each a chain of MotionBricks generations (play_chain, as MotionBricks' own
Inbetweener does it: every generation starts from the last 4 frames played and ends exactly at
the next given pose; MotionBricks chooses how long each generation takes, 0.9 to 1.6 s):

  1. walk, long gaps:  the same standing pose 10 times, 1.0 m apart in a straight line
  2. walk, short gaps: the same 10 poses, 0.35 m apart
  3. hands up:         standing -> both hands up, on the spot (2 poses)
  4. walk, waving:     10 poses 1.0 m apart, alternately the left and the right hand up
  5. fingers:          10 hand poses on the spot (open, fist, point, ...)

MotionBricks predicts 30 of the 77 joints. The finger joints are not among them: in every
generated frame they keep the skeleton's reference pose and the endpoint correction then blends
them from the start pose to the end pose (motionbricks_cpu.py, _correct). So scenario 5 shows
that blend, not the network; metrics.json measures how far the fingers are from a plain
interpolation between the two poses to prove it.

Writes runs/M04-motionbricks-showcase/: s1_walk_1m.mp4 ... s5_fingers.mp4, metrics.json.
The given poses are drawn as see-through blue bodies.
"""

import argparse
import json
import time

import numpy as np

from . import quat as Q
from .hands import Hands
from .motionbricks_cpu import MotionBricksCPU, face_pose, play_chain
from .paths import RUNS
from .soma_body import SomaBody
from .soma_skeleton import CLIP_DIR, load_clip

RUN = RUNS / "M04-motionbricks-showcase"
FPS = 30
STAND_CLIP = "locomotion/idle/idle_loop_001__A268.bvh"
SIZE = (960, 600)


# ------------------------------------------------------------------ poses
def standing():
    _, idle = load_clip(CLIP_DIR / STAND_CLIP)
    p, q = idle.frames_at([1.0])
    return p[0], q[0]


def arm_to(skel, pos, quat, side, offset, pole):
    """Put a hand at shoulder + offset (world, metres), the elbow bending toward pole. Hand keeps its
    rotation relative to the forearm."""
    from agentenv.ik import limb
    quat = quat.copy()
    wp, _ = skel.fk(pos, quat)
    target = wp[skel.index(f"{side}Arm")] + np.asarray(offset, float)
    limb(side, "arm").solve(pos, quat, target, np.asarray(pole, float))
    return quat


def body_axes(skel, pos, quat):
    """forward, left (unit, horizontal) of a pose from its hip joints."""
    wp, _ = skel.fk(pos, quat)
    left = wp[skel.index("LeftLeg")] - wp[skel.index("RightLeg")]
    left[1] = 0
    left /= np.linalg.norm(left)
    fwd = np.cross(left, [0, 1, 0])
    return fwd, left


def hand_up(skel, pos, quat, side):
    fwd, left = body_axes(skel, pos, quat)
    out = left if side == "Left" else -left
    return arm_to(skel, pos, quat, side, 0.52 * np.array([0, 1, 0]) + 0.10 * out + 0.06 * fwd, out + 0.3 * fwd)


def place(p, q, z, heading_deg=0.0):
    return face_pose(p, q, (0.0, z), np.radians(heading_deg))


# ------------------------------------------------------------------ checks
def foot_skate(skel, pos, quat, contacts):
    """Horizontal speed (cm/s) of heel/toe joints while MotionBricks says they touch the floor."""
    wp, _ = skel.fk(pos, quat)
    names = ("LeftFoot", "LeftToeBase", "RightFoot", "RightToeBase")
    sp = []
    for k, n in enumerate(names):
        v = np.linalg.norm(np.diff(wp[:, skel.index(n)][:, [0, 2]], axis=0), axis=1) * FPS
        c = contacts[1:, k] > 0.5
        sp.append(v[c])
    sp = np.concatenate(sp) * 100
    return {"median_cm_s": round(float(np.median(sp)), 1), "p95_cm_s": round(float(np.percentile(sp, 95)), 1)}


def finger_vs_interp(skel, quat, segs, keys):
    """Largest angle (deg) between each generated finger rotation and a slerp between the two given poses."""
    fj = [j for j, n in enumerate(skel.names) if "Hand" in n and n[-1].isdigit() and not n.endswith("Hand")]
    worst = 0.0
    for (start, n, _, _), (a, b) in zip(segs, zip(keys[:-1], keys[1:])):
        w = np.linspace(0, 1, n + 1)[1:]
        for j in fj:
            ref = Q.slerp(np.broadcast_to(a[j], (n, 4)), np.broadcast_to(b[j], (n, 4)), w)
            ang = np.degrees(Q.angle_between(quat[start:start + n, j], ref))
            worst = max(worst, float(ang.max()))
    return round(worst, 2)


def max_joint_jump(skel, quat):
    """Largest rotation of any predicted body joint between two frames (deg) - a pop shows up here."""
    from .soma_skeleton import MODEL_JOINTS
    js = [skel.index(n) for n in MODEL_JOINTS[1:] if "End" not in n]
    a = np.degrees(Q.angle_between(quat[1:, js], quat[:-1, js]))
    i = np.unravel_index(a.argmax(), a.shape)
    return {"deg": round(float(a.max()), 1), "frame": int(i[0] + 1), "joint": skel.names[js[i[1]]]}


# ------------------------------------------------------------------ rendering
def _normals(v, f):
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    n = np.zeros_like(v)
    for k in range(3):
        np.add.at(n, f[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def _floor(pl, pv, lo, hi):
    pl.add_mesh(pv.Plane(center=((lo[0] + hi[0]) / 2, -0.002, (lo[1] + hi[1]) / 2), direction=(0, 1, 0),
                         i_size=hi[0] - lo[0], j_size=hi[1] - lo[1]), color="#e6e1d8", ambient=0.5, diffuse=0.5)
    pts = []
    for x in np.arange(np.floor(lo[0]), hi[0] + 1e-6, 0.5):
        pts += [[x, 0, lo[1]], [x, 0, hi[1]]]
    for z in np.arange(np.floor(lo[1]), hi[1] + 1e-6, 0.5):
        pts += [[lo[0], 0, z], [hi[0], 0, z]]
    pts = np.array(pts, float)
    lines = np.hstack([[2, i, i + 1] for i in range(0, len(pts), 2)])
    pl.add_mesh(pv.PolyData(pts, lines=lines), color="#b9b2a6", line_width=1)


class View:
    """One off-screen plotter: floor, the given poses as ghosts, and the moving body."""

    def __init__(self, faces, ghosts, floor_lo, floor_hi, size=SIZE):
        import pyvista as pv
        self.pv, self.faces = pv, faces
        pl = pv.Plotter(off_screen=True, window_size=list(size), lighting="none")
        pl.set_background("#f5f7fa", top="#c9d6e3")
        _floor(pl, pv, floor_lo, floor_hi)
        for g in ghosts:
            m = pv.PolyData.from_regular_faces(np.array(g, float), faces)
            pl.add_mesh(m, color="#5b8def", opacity=0.22, ambient=0.5, diffuse=0.5)
        self.body = pv.PolyData.from_regular_faces(np.zeros((faces.max() + 1, 3)), faces)
        pl.add_mesh(self.body, color="#d9a07a", interpolation="phong", ambient=0.3, diffuse=0.7, specular=0.1)
        pl.add_light(pv.Light(position=(2.0, 6.0, 3.0), focal_point=(0, 0, 0), light_type="scene light", intensity=0.8))
        pl.add_light(pv.Light(light_type="headlight", intensity=0.4))
        pl.show(auto_close=False)
        self.pl = pl

    def frame(self, verts, cam_pos, focal, fov=40):
        self.body.points = verts
        self.body.point_data.active_normals = _normals(self.body.points, self.faces)
        c = self.pl.camera
        c.position, c.focal_point, c.up, c.view_angle = tuple(cam_pos), tuple(focal), (0, 1, 0), fov
        self.pl.render()
        return self.pl.screenshot(return_img=True)


def smooth(x, sigma=12):
    from scipy.ndimage import gaussian_filter1d
    return gaussian_filter1d(np.asarray(x, float), sigma, axis=0, mode="nearest")


def write_video(path, views_per_frame, captions, title):
    """views_per_frame: list over frames of lists of images (placed side by side)."""
    import imageio.v2 as imageio
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(size=18)
    with imageio.get_writer(path, fps=FPS, codec="libx264", quality=7, macro_block_size=8,
                            ffmpeg_params=["-preset", "veryfast"]) as w:
        for i, imgs in enumerate(views_per_frame):
            im = Image.fromarray(np.hstack(imgs))
            d = ImageDraw.Draw(im)
            d.text((12, 8), f"{title}   t = {i / FPS:5.2f} s", fill=(20, 20, 20), font=font)
            if captions[i]:
                d.text((12, 32), captions[i], fill=(20, 20, 20), font=font)
            w.append_data(np.asarray(im))


# ------------------------------------------------------------------ scenarios
def scenarios(skel, hands):
    p0, q0 = standing()
    out = {}

    # 1, 2: the same standing pose, facing the walking direction (+Z), every 1.0 m / 0.35 m.
    for key, gap in (("s1_walk_1m", 1.0), ("s2_walk_035m", 0.35)):
        out[key] = {"title": f"{key[:2].upper()}: the same standing pose 10 times, {gap} m apart",
                    "keys": [place(p0, q0, gap * k) for k in range(10)],
                    "labels": [f"standing pose {k + 1} at z = {gap * k:.2f} m" for k in range(10)],
                    "camera": "follow"}

    # 3: both hands up, on the spot.
    up = hand_up(skel, p0, hand_up(skel, p0, q0, "Left"), "Right")
    out["s3_hands_up"] = {"title": "S3: standing -> both hands up (2 poses)",
                          "keys": [place(p0, q0, 0.0), place(p0, up, 0.0)],
                          "labels": ["standing", "both hands up"], "camera": "front"}

    # 4: alternately the left and the right hand up, 1.0 m apart.
    qs = {s: hand_up(skel, p0, q0, s) for s in ("Left", "Right")}
    out["s4_walk_wave"] = {"title": "S4: 10 poses 1.0 m apart, left / right hand up in turn",
                           "keys": [place(p0, q0, 0.0)] + [place(p0, qs["Left" if k % 2 else "Right"], 1.0 * k) for k in range(1, 10)],
                           "labels": ["standing"] + [f"{'left' if k % 2 else 'right'} hand up at z = {k:.0f} m" for k in range(1, 10)],
                           "camera": "follow"}

    # 5: the right hand in front of the body, 10 finger poses (degrees added to the relaxed curl).
    fwd, left = body_axes(skel, p0, q0)
    qa = arm_to(skel, p0, q0, "Right", 0.30 * fwd - 0.30 * np.array([0, 1, 0]) - 0.05 * left, -left * 0.2 - np.array([0, 1, 0]))
    shapes = [
        ("relaxed", {}),
        ("open, fingers straight", {"Thumb": -15, "Index": -25, "Middle": -25, "Ring": -25, "Pinky": -25}),
        ("closed fist", {"Thumb": 55, "Index": 95, "Middle": 95, "Ring": 95, "Pinky": 95}),
        ("open again", {"Thumb": -15, "Index": -25, "Middle": -25, "Ring": -25, "Pinky": -25}),
        ("pointing", {"Thumb": 50, "Index": -20, "Middle": 95, "Ring": 95, "Pinky": 95}),
        ("half curled", {"Thumb": 25, "Index": 45, "Middle": 45, "Ring": 45, "Pinky": 45}),
        ("two fingers up", {"Thumb": 55, "Index": -20, "Middle": -20, "Ring": 95, "Pinky": 95}),
        ("closed fist", {"Thumb": 55, "Index": 95, "Middle": 95, "Ring": 95, "Pinky": 95}),
        ("pinch: thumb and index", {"Thumb": 40, "Index": 55, "Middle": -10, "Ring": -10, "Pinky": -10}),
        ("open, fingers straight", {"Thumb": -15, "Index": -25, "Middle": -25, "Ring": -25, "Pinky": -25}),
    ]
    out["s5_fingers"] = {"title": "S5: 10 hand poses (MotionBricks does not predict fingers)",
                         "keys": [place(p0, hands.curl(qa, "Right", c), 0.0) for _, c in shapes],
                         "labels": [n for n, _ in shapes], "camera": "hand"}
    return out


def run(key, sc, engine, body, skel):
    keys = sc["keys"]
    t = time.perf_counter()
    pos, quat, con, segs = play_chain(engine, keys[0][0], keys[0][1], [(p[None], q[None]) for p, q in keys[1:]])
    gen_s = time.perf_counter() - t
    F = len(pos)
    # Captions: which given pose the body is heading for.
    captions = [""] * F
    captions[0] = f"pose 1/{len(keys)}: {sc['labels'][0]}"
    for k, (start, n, tok, ms) in enumerate(segs):
        for f in range(start, start + n):
            captions[f] = f"-> pose {k + 2}/{len(keys)}: {sc['labels'][k + 1]}   ({n / FPS:.2f} s, chosen by MotionBricks)"
    m = {"poses_given": len(keys), "frames": F, "motion_s": round(F / FPS, 2), "generation_s_cpu": round(gen_s, 2),
         "segments": [{"to_pose": k + 2, "frames": n, "seconds": round(n / FPS, 2), "tokens": tok, "ms": ms}
                      for k, (s, n, tok, ms) in enumerate(segs)],
         "largest_joint_turn_between_frames": max_joint_jump(skel, quat)}
    wp, _ = skel.fk(pos, quat)
    hips = wp[:, 0]
    if sc["camera"] == "follow":
        m["foot_skate_while_in_contact"] = foot_skate(skel, pos, quat, con)
        m["hips_path_m"] = round(float(np.linalg.norm(np.diff(hips[:, [0, 2]], axis=0), axis=1).sum()), 2)
        m["hips_speed_m_s"] = {"mean": round(m["hips_path_m"] / (F / FPS), 2),
                               "max": round(float((np.linalg.norm(np.diff(smooth(hips[:, [0, 2]], 3), axis=0), axis=1) * FPS).max()), 2)}
    if key == "s3_hands_up":
        hy = wp[:, [skel.index("LeftHand"), skel.index("RightHand")], 1]
        m["hand_height_m"] = {"start": np.round(hy[0], 2).tolist(), "end": np.round(hy[-1], 2).tolist()}
    if key == "s5_fingers":
        m["fingers_max_deg_from_plain_interpolation"] = finger_vs_interp(skel, quat, segs, [q for _, q in keys])
        m["hips_moved_m"] = round(float(np.linalg.norm(hips[:, [0, 2]] - hips[0, [0, 2]], axis=1).max()), 3)

    # Render.
    t = time.perf_counter()
    verts = body.vertices(pos, quat)
    ghosts = body.vertices(np.array([p for p, _ in keys]), np.array([q for _, q in keys]))
    zmax = max(2.0, hips[:, 2].max() + 2.0)
    lo, hi = (-8.0, -5.0), (8.0, zmax + 4.0)
    frames = []
    if sc["camera"] == "follow":
        v = View(body.faces, ghosts, lo, hi)
        c = smooth(hips)
        for i in range(F):
            f = c[i] * [1, 0, 1] + [0, 0.85, 0.8]
            frames.append([v.frame(verts[i], f + [-3.2, 0.9, 1.0], f, fov=45)])
    elif sc["camera"] == "front":
        v1, v2 = View(body.faces, [], lo, hi, (640, 600)), View(body.faces, [], lo, hi, (640, 600))
        f = hips[0] * [1, 0, 1] + [0, 1.1, 0]
        for i in range(F):
            frames.append([v1.frame(verts[i], f + [0.0, 0.3, 3.4], f), v2.frame(verts[i], f + [-3.4, 0.3, 0.0], f)])
    else:  # hand: whole body + close-up of the right hand
        v1, v2 = View(body.faces, [], lo, hi, (480, 600)), View(body.faces, [], lo, hi, (720, 600))
        f = hips[0] * [1, 0, 1] + [0, 1.0, 0]
        hand = wp[:, skel.index("RightHand")]
        mid = wp[:, skel.index("RightHandMiddle2")]
        for i in range(F):
            h = 0.5 * (hand[i] + mid[i])
            frames.append([v1.frame(verts[i], f + [-1.2, 0.4, 3.0], f),
                           v2.frame(verts[i], h + [-0.28, 0.22, 0.30], h, fov=35)])
    path = RUN / f"{key}.mp4"
    write_video(path, frames, captions, sc["title"])
    m["render_s"] = round(time.perf_counter() - t, 1)
    np.savez_compressed(RUN / f"{key}.npz", pos=pos, quat=quat, contacts=con)
    print(key, json.dumps(m))
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated scenario numbers, e.g. 1,3")
    a = ap.parse_args()
    RUN.mkdir(parents=True, exist_ok=True)
    engine = MotionBricksCPU()
    skel = engine.skel
    body = SomaBody(sole_lift=True)
    p0, q0 = standing()
    hands = Hands(body, (p0, q0))
    sc = scenarios(skel, hands)
    only = {int(x) for x in a.only.split(",")} if a.only else None
    mpath = RUN / "metrics.json"
    metrics = json.loads(mpath.read_text()) if mpath.exists() else {}
    for key, s in sc.items():
        if only and int(key[1]) not in only:
            continue
        metrics[key] = run(key, s, engine, body, skel)
        mpath.write_text(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
