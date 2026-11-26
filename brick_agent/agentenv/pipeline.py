"""The agent pipeline: request -> rich prompt -> tasks (one agent each) -> motion of each task (one agent each).

    python -m agentenv.pipeline --run A01-egg-to-pan --request "Take the egg from the fridge and put it in the pan." --stage all
    python -m agentenv.pipeline --run A01-egg-to-pan --stage motion --from-task 3      # continue

Every agent is a new Codex session (harness.py). Inputs and answers are saved in runs/<ID>/:
input.json, start.json, rich_prompt.json, tasks/task_NN.json, motion/after_task_NN.{npz,json},
agents/<name>/ (each agent's workspace, prompt, events, tool calls, answer, agent.json).
"""

import argparse
import json
from pathlib import Path

from .harness import EFFORT, MODEL, PROMPTS, ROOT, run_agent

RUNS = ROOT / "runs"
DEFAULT_START = {"hips_xz": [0.21, 2.16], "facing_deg": 180.0, "note": "at the kitchen door, facing into the kitchen (M02)"}
MAX_TASKS = 15


def fmt_start(start):
    return f"Standing at hips (x, z) = ({start['hips_xz'][0]:.2f}, {start['hips_xz'][1]:.2f}), facing {start['facing_deg']:.0f} degrees " \
           f"(0 = +Z, 90 = +X), hands empty and relaxed. {start.get('note', '')}"


def task_text(t, k):
    return f"### Task {k}: {t['title']}\n```json\n{json.dumps(t, indent=1)}\n```"


def stage_rich(run, request, start, model, effort):
    prompt = (PROMPTS / "rich_prompt.md").read_text(encoding="utf-8").format(request=request, start=fmt_start(start))
    ans, rec = run_agent(run, "01_rich_prompt", "rich_prompt", prompt, "plan", model=model, effort=effort)
    (run / "rich_prompt.json").write_text(json.dumps(ans, indent=1), encoding="utf-8")
    return ans


def stage_tasks(run, rich, start, model, effort):
    (run / "tasks").mkdir(exist_ok=True)
    tasks = []
    for k in range(1, MAX_TASKS + 1):
        prev = "\n\n".join(task_text(t, i + 1) for i, t in enumerate(tasks)) or "(none yet: you write the first task)"
        prompt = (PROMPTS / "task.md").read_text(encoding="utf-8").format(
            rich_prompt=json.dumps(rich, indent=1), start=fmt_start(start), previous_tasks=prev)
        ans, rec = run_agent(run, f"02_task_{k:02d}", "task", prompt, "plan", model=model, effort=effort)
        if ans is None or ans.get("done") or not ans.get("task"):
            (run / "tasks" / "done.json").write_text(json.dumps({"after_tasks": len(tasks), "answer": ans}, indent=1))
            break
        tasks.append(ans["task"])
        (run / "tasks" / f"task_{k:02d}.json").write_text(json.dumps(ans["task"], indent=1), encoding="utf-8")
    return tasks


def load_tasks(run):
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((run / "tasks").glob("task_*.json"))]


def archive_from(run, from_task):
    """Move the motion and motion agents of tasks >= from_task into old_<time>/ folders, so a re-run starts clean
    and nothing later in the run is built on a motion that is about to change."""
    import shutil
    import time
    stamp = time.strftime("%Y%m%d_%H%M%S")
    moved = []
    for p in sorted((run / "motion").glob("after_task_*.*")):
        if int(p.stem.split("_")[-1]) >= from_task:
            dst = run / "motion" / f"old_{stamp}"
            dst.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), dst / p.name)
            moved.append(p.name)
    for p in sorted((run / "agents").glob("03_motion_*")):
        if int(p.name.split("_")[-1]) >= from_task:
            dst = run / "agents" / f"old_{stamp}"
            dst.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), dst / p.name)
            moved.append(p.name)
    for p in sorted((run / "videos").glob("task_*.mp4")) if (run / "videos").exists() else []:
        if int(p.stem.split("_")[1]) >= from_task:
            dst = run / "videos" / f"old_{stamp}"
            dst.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), dst / p.name)
    if moved:
        print(f"moved earlier results of tasks >= {from_task} to old_{stamp}/: {moved}")


def stage_motion(run, rich, tasks, from_task, to_task, model, effort):
    """One motion agent per task, in order. Stops at the first task the agent could not finish: every later
    task starts where this one ends, so it would start from a wrong state."""
    to_task = min(to_task or len(tasks), len(tasks))
    archive_from(run, from_task)
    for k in range(from_task, to_task + 1):
        prev = "\n\n".join(task_text(t, i + 1) for i, t in enumerate(tasks[:k - 1])) or "(none: yours is the first task)"
        state_now = state_summary(run, k)
        prompt = (PROMPTS / "motion.md").read_text(encoding="utf-8").format(
            task=task_text(tasks[k - 1], k), rich_prompt=json.dumps(rich, indent=1), previous_tasks=prev, state_now=state_now)
        ans, rec = run_agent(run, f"03_motion_{k:02d}", "motion", prompt, "motion", task=k, model=model, effort=effort)
        frames = (rec.get("commit") or {}).get("committed_frames", 0)
        print(f"task {k}: done={None if ans is None else ans.get('done')}, {frames} frames, {rec.get('total_s')} s")
        if frames:
            try:
                from .render_run import render
                render(run, run / "motion" / f"after_task_{k:02d}", task=k, views=("fridge", "top"))
            except Exception as e:                                     # a video is not worth stopping the run for
                print(f"task {k}: video failed: {e!r}")
        if ans is None or not ans.get("done"):
            print(f"STOPPED after task {k}: the motion agent did not finish it. Known problems: "
                  f"{(ans or {}).get('known_problems')}. Fix the cause, then re-run with --from-task {k}.")
            return False
    return True


def state_summary(run, k):
    """The end of the motion so far, in words and numbers, for the motion agent of task k."""
    from .world import MotionState
    p = run / "motion" / f"after_task_{k - 1:02d}"
    if k == 1 or not p.with_suffix(".npz").exists():
        start = json.loads((run / "start.json").read_text())
        return fmt_start(start) + " No motion yet. All doors closed; all objects where the scene tool shows them."
    s = MotionState.load(p)
    held = {h: v["object"] for h, v in s.held.items()}
    doors = {d: round(float(v[-1]), 1) for d, v in s.doors.items()}
    return (f"{s.frames} frames ({s.frames / 30:.1f} s) made so far. Holding: {held or 'nothing'}. Doors: {doors}. "
            f"Ask the scene tool (query person, objects) for exact positions.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--request")
    ap.add_argument("--stage", choices=("rich", "tasks", "plan", "motion", "all"), default="all")   # plan = rich + tasks
    ap.add_argument("--from-task", type=int, default=1)
    ap.add_argument("--to-task", type=int, help="stop after this task (default: the last)")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--effort", default=EFFORT)
    a = ap.parse_args()
    run = RUNS / a.run
    run.mkdir(parents=True, exist_ok=True)
    if a.request:
        (run / "input.json").write_text(json.dumps({"request": a.request}, indent=1))
    if not (run / "start.json").exists():
        (run / "start.json").write_text(json.dumps(DEFAULT_START, indent=1))
    request = json.loads((run / "input.json").read_text())["request"]
    start = json.loads((run / "start.json").read_text())
    if a.stage in ("rich", "plan", "all"):
        rich = stage_rich(run, request, start, a.model, a.effort)
    else:
        rich = json.loads((run / "rich_prompt.json").read_text())
    if a.stage in ("tasks", "plan", "all"):
        tasks = stage_tasks(run, rich, start, a.model, a.effort)
    else:
        tasks = load_tasks(run)
    if a.stage in ("motion", "all"):
        ok = stage_motion(run, rich, tasks, a.from_task, a.to_task, a.model, a.effort)
        if ok:
            from .render_run import render
            render(run, views=("fridge", "top", "pan"))


if __name__ == "__main__":
    main()
