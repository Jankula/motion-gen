"""Dry run of the environment without agents: a script plays the motion agent for two tasks.

It starts the tool server as the harness does, calls every tool through the same file protocol
the agents use (scene, pose, view, motion, body_check, collision_check, and grasp if the MANO
files are there), saves task 1's motion, then starts a new server for task 2, which must continue
exactly where task 1 ended.

    python -m agentenv.dryrun
"""

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .contactopt_cpu import mano_files_present
from .harness import ROOT, call_tool

RUN = ROOT / "runs" / "_dryrun"


def start_server(task):
    ws = RUN / "agents" / f"dry_motion_{task:02d}"
    if ws.exists():
        shutil.rmtree(ws)
    ws.mkdir(parents=True)
    stop = ws / ".tools_stop"
    log = (ws / "server_log.txt").open("w")
    p = subprocess.Popen([sys.executable, "-m", "agentenv.server", "--run", str(RUN), "--workspace", str(ws), "--stage", "motion",
                          "--task", str(task), "--stop-file", str(stop)], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    t = time.time()
    while not (ws / ".tools" / "ready.json").exists():
        if p.poll() is not None:
            raise RuntimeError((ws / "server_log.txt").read_text())
        time.sleep(0.5)
    print(f"server for task {task} ready in {time.time() - t:.0f} s", flush=True)
    return p, ws, stop


def call(ws, tool, args, show=None):
    t = time.time()
    r = call_tool(ws, tool, args)
    ok = r.get("ok")
    print(f"  {tool:16s} {'ok ' if ok else 'ERR'} {time.time() - t:6.1f} s  " +
          (json.dumps(show(r["result"]))[:300] if ok and show else (r.get("error", "") if not ok else "")), flush=True)
    if not ok:
        print(r.get("trace", ""))
    return r.get("result")


def main():
    if RUN.exists():
        shutil.rmtree(RUN)
    RUN.mkdir(parents=True)
    (RUN / "start.json").write_text(json.dumps({"hips_xz": [1.15, 2.1], "facing_deg": 180.0}))
    # ---- task 1: walk to the fridge, reach for the handle, pull the door open --------------------------
    p, ws, stop = start_server(1)
    try:
        call(ws, "scene", {"query": "person"}, lambda r: {k: r[k] for k in ("hips_xz", "facing_deg")})
        call(ws, "scene", {"query": "objects", "match": "egg"}, lambda r: r["objects"])
        door = call(ws, "scene", {"query": "door", "id": "Fridge_1 door"}, lambda r: r["handle_at_deg"]["0"])
        call(ws, "scene", {"query": "spots", "point": door["handle_at_deg"]["0"]}, lambda r: r["spots"][:1])
        h = door["handle_at_deg"]["0"]
        call(ws, "pose", {"name": "at_handle", "base": "standing", "stance": {"hips_xz": [1.15, 1.75], "facing_deg": 90},
                          "hands": {"Right": {"palm_centre": [h[0] - 0.035, h[1], h[2] + 0.02], "palm_facing": [0, 0, -1],
                                              "fingers_pointing": [1, 0, 0]}},
                          "look_at": h, "view": ["front", "right", "hand_right"]},
             lambda r: {"hands": r["solver"]["hands"], "body": r["body_check"]["verdict"], "coll": r["collision_check"]["verdict"],
                        "image": r.get("image")})
        call(ws, "motion", {"action": "add", "step": {"type": "walk", "label": "walk to the fridge", "walk": {"to_xz": [1.15, 1.75], "facing_deg": 90}}},
             lambda r: {"added": r["added"], "body": r["checks_of_this_step"]["body_check"]["verdict"],
                        "coll": r["checks_of_this_step"]["collision_check"]["verdict"]})
        call(ws, "motion", {"action": "add", "step": {"type": "pose", "label": "reach for the handle", "pose": "at_handle", "seconds": 1.0,
                                                      "hands": {"Right": {"do": "reach"}}}},
             lambda r: {"added": r["added"], "hands": r["processing"]["hands"], "body": r["checks_of_this_step"]["body_check"]["errors"][:2],
                        "coll": r["checks_of_this_step"]["collision_check"]["problems"][:2]})
        if mano_files_present():
            g = call(ws, "grasp", {"name": "handle_grip", "object": "Fridge_1 door", "hand": "Right", "pose": "at_handle", "restarts": 2},
                     lambda r: {"grasp": r["grasp"], "ready": r["ready_pose"], "seconds": r["seconds"], "image": r.get("image")})
            fingers = {"Right": {"close": "handle_grip"}} if g else {}
        else:
            print("  grasp            skipped: MANO files not installed")
            fingers = {}
        call(ws, "motion", {"action": "add", "step": {"type": "hold", "label": "take hold of the handle", "seconds": 0.6,
                                                      "hands": {"Right": "stay"}, "fingers": fingers}},
             lambda r: {"added": r["added"]})
        hp = door["handle_at_deg"]["45"]
        call(ws, "pose", {"name": "door_open", "base": "current", "stance": {"hips_xz": [0.75, 1.55], "facing_deg": 110},
                          "hands": {"Right": {"palm_centre": [hp[0] - 0.03, hp[1], hp[2] + 0.03], "palm_facing": [0.7, 0, -0.7],
                                              "fingers_pointing": [0.7, 0, 0.7]}}},
             lambda r: {"hands": r["solver"]["hands"], "body": r["body_check"]["verdict"]})
        call(ws, "motion", {"action": "add", "step": {"type": "pose", "label": "pull the door open", "pose": "door_open",
                                                      "hands": {"Right": {"do": "door", "door": "Fridge_1 door", "to_deg": 45}}}},
             lambda r: {"added": r["added"], "hands": r["processing"]["hands"]})
        call(ws, "motion", {"action": "add", "step": {"type": "hold", "label": "let go", "hands": {"Right": "stay"}, "fingers": {"Right": "open"}}},
             lambda r: {"added": r["added"]})
        call(ws, "motion", {"action": "show"}, lambda r: [s["label"] for s in r["steps"]])
        call(ws, "body_check", {"frames": [0, 10_000]}, lambda r: {"verdict": r["verdict"], "errors": [(e["measure"], e["side"], e["count"]) for e in r["errors"]]})
        call(ws, "collision_check", {"every": 4}, lambda r: {"verdict": r["verdict"], "problems": [(p_["thing"], p_["body_part"], p_["deepest_cm"]) for p_ in r["problems"]]})
        call(ws, "view", {"step": "pull the door open", "views": ["front", "top"]}, lambda r: r)
        call(ws, "scene", {"query": "door", "id": "Fridge_1 door"}, lambda r: {"opening_deg_now": r["opening_deg_now"]})
        call(ws, "_commit", {"task": 1}, lambda r: r)
    finally:
        stop.write_text("stop")
        p.wait(timeout=60)
    # ---- task 2: a new server continues from the end of task 1 -------------------------------------------
    p, ws, stop = start_server(2)
    try:
        call(ws, "scene", {"query": "person"}, lambda r: {k: r[k] for k in ("hips_xz", "facing_deg", "frames_so_far")})
        call(ws, "scene", {"query": "door", "id": "Fridge_1 door"}, lambda r: {"opening_deg_now": r["opening_deg_now"]})
        egg = call(ws, "scene", {"query": "object", "id": "Egg_1"}, lambda r: r["standing_spots"][:1])
        call(ws, "motion", {"action": "add", "step": {"type": "walk", "label": "step to the fridge",
                                                      "walk": {"to_xz": egg["standing_spots"][0]["hips_xz"],
                                                               "facing_deg": egg["standing_spots"][0]["facing_deg"]}}},
             lambda r: {"added": r["added"], "body": r["checks_of_this_step"]["body_check"]["verdict"],
                        "coll": [(p_["thing"], p_["body_part"], p_["deepest_cm"]) for p_ in r["checks_of_this_step"]["collision_check"]["problems"]]})
        call(ws, "view", {"frames": [0, 40], "views": ["front_left"]}, lambda r: r)
        call(ws, "_commit", {"task": 2}, lambda r: r)
    finally:
        stop.write_text("stop")
        p.wait(timeout=60)
    calls = [json.loads(l) for l in (ws / ".tools" / "calls.jsonl").read_text().splitlines()]
    print("task 2 calls logged:", len(calls))


if __name__ == "__main__":
    main()
