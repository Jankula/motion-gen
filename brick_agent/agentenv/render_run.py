"""Videos of a run's motion: the whole motion so far, and each task on its own.

    python -m agentenv.render_run --run A01-egg-to-pan                 # latest motion, all views
    python -m agentenv.render_run --run A01-egg-to-pan --task 2        # only task 2's frames

Writes runs/<ID>/videos/*.mp4. The fridge door and moved objects (the egg) are drawn where the
motion puts them; each frame is captioned with its task and step.
"""

import argparse
from pathlib import Path

import numpy as np

from .world import FPS, MotionState, World

RUNS = Path(__file__).resolve().parents[1] / "runs"

VIEWS = {
    "fridge": {"position": (0.35, 1.75, 2.25), "focal": (1.55, 0.85, 1.05), "fov": 55},
    "pan": {"position": (0.6, 1.8, -0.6), "focal": (-0.7, 0.9, -2.3), "fov": 50},
    "top": {"position": (0.2, 9.0, -0.2), "focal": (0.2, 0.0, -0.2), "up": (0, 0, -1), "parallel": True,
            "parallel_scale": 2.9, "max_object_top": 1.6},
}


def latest(run):
    files = sorted((run / "motion").glob("after_task_*.npz"))
    if not files:
        raise SystemExit(f"no motion in {run / 'motion'}")
    return files[-1].with_suffix("")


def render(run, state_path=None, task=None, views=("fridge", "top", "pan"), body=None, world=None, out=None):
    from brickenv.render_scene import SceneRenderer
    from brickenv.soma_body import SomaBody

    run = Path(run)
    state_path = Path(state_path) if state_path else latest(run)
    s = MotionState.load(state_path)
    world = world or World()
    world.rest_state()
    body = body or SomaBody(sole_lift=True)
    steps = s.steps
    if task is not None:
        mine = [st for st in steps if st.get("task") == task]
        if not mine:
            print(f"task {task}: no frames")
            return []
        a, b = min(st["start"] for st in mine), max(st["end"] for st in mine)
    else:
        a, b = 0, s.frames
    a = max(a - 1, 0)
    sel = np.arange(a, b)
    verts = np.concatenate([body.vertices(s.pos[sel[k:k + 60]], s.quat[sel[k:k + 60]]) for k in range(0, len(sel), 60)])
    moving = {}
    for d, deg in s.doors.items():
        q, t = world.hinges[d].pose(np.asarray(deg)[sel])
        moving[d] = (q, t)
    for o, (q, t) in s.objects.items():
        moving[o] = (q[sel], t[sel])
    caption = [""] * s.frames
    for st in steps:
        for f in range(st["start"], min(st["end"], s.frames)):
            caption[f] = f"task {st.get('task', '?')}: {st['label']}"
    captions = [caption[f] for f in sel]
    out = Path(out) if out else run / "videos"
    out.mkdir(parents=True, exist_ok=True)
    r = SceneRenderer(world.scene, body.faces, highlight=["Egg_1", "Pan_22"], labels=False)
    name = f"task_{task:02d}" if task is not None else f"all_until_{state_path.name.split('_')[-1]}"
    written = []
    for v in views:
        p = out / f"{name}_{v}.mp4"
        r.video(VIEWS[v], verts, p, fps=FPS, title=f"{run.name} {name.replace('_', ' ')} ({v})", moving=moving, captions=captions)
        written.append(p)
        print("wrote", p)
    return written


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--task", type=int)
    ap.add_argument("--state", help="a motion/after_task_NN file (default: the latest)")
    ap.add_argument("--views", default="fridge,top,pan")
    a = ap.parse_args()
    render(RUNS / a.run, a.state, a.task, tuple(a.views.split(",")))


if __name__ == "__main__":
    main()
