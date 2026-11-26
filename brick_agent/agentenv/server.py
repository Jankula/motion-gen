"""Tool server: loads the kitchen, the body, MotionBricks and all tools once, then answers the
requests one agent makes while it works.

The agent runs in Codex's sandbox and calls `python tool.py <tool> <request.json>`; tool.py drops
the request into <workspace>/.tools/requests and waits for the answer in .tools/responses (plain
files: the sandbox always lets the agent write its own workspace). Every call is logged with its
time in .tools/calls.jsonl.

    python -m agentenv.server --run runs/A01-egg-to-pan --workspace <ws> --stage motion --task 3
"""

import argparse
import json
import time
import traceback
from pathlib import Path

import numpy as np

from .world import FPS, MotionState, World, standing_pose, walking_window

POLL_S = 0.05


def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    return o


class Server:
    def __init__(self, run_dir, workspace, stage, task=None):
        self.run, self.ws, self.stage, self.task = Path(run_dir), Path(workspace), stage, task
        t = time.perf_counter()
        from brickenv.hands import Hands
        from brickenv.pose_solver import FastFK
        from brickenv.soma_body import SomaBody

        from .bodycheck import default as body_check
        from .scenetool import SceneTool
        self.world = World()
        self.body = SomaBody(sole_lift=True)
        self.skel = self.body.skel
        self.fk = FastFK(self.skel)
        self.stand = standing_pose()
        self.hands = Hands(self.body, self.stand)
        self.bc = body_check()
        self.scene = SceneTool(self.world, self.body, self.hands)
        self.state = self._load_state()
        self.poses, self.grasps = {}, {}
        self.draft = None
        if stage == "motion":
            from brickenv.motionbricks_cpu import MotionBricksCPU

            from .collide import CollisionCheck
            from .motion import Draft, MotionTool
            from .pose import PoseTool
            from .viewer import Viewer
            self.pose_tool = PoseTool(self.hands, self.body)
            self.engine = MotionBricksCPU()
            self.motion = MotionTool(self.world, self.body, self.hands, self.skel, self.fk, self.engine, self.stand,
                                     walking_window(), self.grasps)
            self.collide = CollisionCheck(self.world, self.body)
            self.viewer = Viewer(self.world, self.body, self.skel)
            self.draft = Draft(self.motion, self.state)
            self.poses["current"] = (self.state.pos[-1].copy(), self.state.quat[-1].copy())
            self.poses["standing"] = self.stand
        self.load_s = round(time.perf_counter() - t, 1)

    def _load_state(self):
        sdir = self.run / "motion"
        if self.task and self.task > 1 and (sdir / f"after_task_{self.task - 1:02d}.npz").exists():
            return MotionState.load(sdir / f"after_task_{self.task - 1:02d}")
        start = json.loads((self.run / "start.json").read_text())
        return MotionState.start(self.world, start["hips_xz"], start["facing_deg"])

    # ---- the tools -------------------------------------------------------------------------------------
    def handle(self, tool, args):
        if tool == "scene":
            return self.scene.run(args, self.state if self.draft is None else self._state_now())
        if self.stage != "motion":
            raise ValueError(f"tool '{tool}' is not available in the {self.stage} stage (only 'scene')")
        if tool == "pose":
            return self.tool_pose(args)
        if tool == "motion":
            return self.tool_motion(args)
        if tool == "body_check":
            return self.tool_body_check(args)
        if tool == "collision_check":
            return self.tool_collision(args)
        if tool == "view":
            return self.tool_view(args)
        if tool == "grasp":
            return self.tool_grasp(args)
        if tool == "_commit":                      # the harness, after the agent has finished
            piece = self.commit(int(args["task"]))
            return {"committed_frames": piece.frames, "total_frames": self.state.frames}
        raise ValueError(f"unknown tool '{tool}'")

    def _state_now(self):
        """The motion so far plus the draft (for scene queries during the motion stage)."""
        if self.draft is None or not self.draft.steps:
            return self.state
        piece = self.draft.piece or self.draft.process()
        s = MotionState(self.state.pos.copy(), self.state.quat.copy(), self.state.contacts.copy(),
                        {k: v.copy() for k, v in self.state.doors.items()},
                        {k: (q.copy(), t.copy()) for k, (q, t) in self.state.objects.items()}, dict(self.state.held), list(self.state.steps),
                        dict(self.state.fingers))
        s.append(piece)
        return s

    def _doors_objects_now(self):
        s = self._state_now()
        return s.doors_at(-1), s.objects_at(-1)

    def tool_pose(self, args):
        name = args.get("name") or f"pose_{len(self.poses)}"
        req = dict(args)
        req["hands"] = {k: (dict(v) if isinstance(v, dict) else v) for k, v in (args.get("hands") or {}).items()}   # args stay as asked
        if isinstance(req.get("base"), str) and req["base"] not in ("standing", "current"):
            p, q = self.poses[req["base"]]
            req["base"] = {"pos": p, "quat": q}
        for side, h in (req.get("hands") or {}).items():
            if isinstance(h, dict) and "grasp" in h:
                req["hands"][side] = self.grasp_target(h["grasp"], side)
        doors, objects = self._doors_objects_now()
        if args.get("doors"):
            doors = {**doors, **args["doors"]}
        held = [v["object"] for v in self._state_now().held.values()]
        grasped = [self.grasps[h["grasp"]]["object"] for h in (args.get("hands") or {}).values() if isinstance(h, dict) and "grasp" in h]
        obs = self.world.obstacles(doors, objects, without=tuple(held + grasped),
                                   carve=[(np.asarray(h["palm_centre"]), 0.12) for h in (req.get("hands") or {}).values()
                                          if isinstance(h, dict) and "palm_centre" in h and h.get("touching", True)])
        current = self.poses["current"] if not self.draft.steps else (self.draft.raw_pos[-1], self.draft.raw_quat[-1])
        pos, quat, rep = self.pose_tool.solve(req, current, self.stand, obstacles=obs)
        # fingers of the pose: a grasp's fingers if a hand uses one
        for side, h in (args.get("hands") or {}).items():
            if isinstance(h, dict) and "grasp" in h:
                for jn, q in self.grasps[h["grasp"]]["fingers"].items():
                    quat[self.skel.index(jn)] = q
        self.poses[name] = (pos, quat)
        (self.ws / "poses").mkdir(exist_ok=True)
        np.savez(self.ws / "poses" / f"{name}.npz", pos=pos, quat=quat)
        out = {"name": name, "solver": rep, "body_check": self._brief_body(self.bc.check(pos, quat, check_speed=False))}
        verts = self.body.vertices(pos[None], quat[None])
        held_now = self._state_now().held
        out["collision_check"] = self._brief_coll(self.collide.check(verts, {k: np.array([v]) for k, v in doors.items()},
                                                                     {k: (q[None], t[None]) for k, (q, t) in objects.items()},
                                                                     holding=[{h: v["object"] for h, v in held_now.items()}]))
        m = self.bc.measures(pos, quat)
        out["joint_angles_deg"] = {k: round(float(v[0]), 1) for k, v in m.items() if not k.endswith("_m") and "_m." not in k}
        if args.get("view"):
            out["image"] = self.tool_view({"pose": name, "views": args["view"]})["image"]
        return out

    def grasp_target(self, name, side):
        g = self.grasps[name]
        from brickenv import quat as Q
        doors, objects = self._doors_objects_now()
        oq, ot = objects.get(g["object"], (Q.IDENTITY, np.zeros(3)))
        c = Q.rotate(oq, np.asarray(g["palm_centre_obj"])) + ot
        n = Q.rotate(oq, np.asarray(g["palm_facing_obj"]))
        f = Q.rotate(oq, np.asarray(g["fingers_pointing_obj"]))
        return {"palm_centre": c.tolist(), "palm_facing": n.tolist(), "fingers_pointing": f.tolist(), "touching": True}

    def _brief_body(self, r):
        return {"verdict": r["verdict"], "errors": r["errors"][:8], "warnings": r["warnings"][:6]}

    def _brief_coll(self, r):
        return {"verdict": r["verdict"], "problems": r["problems"][:8], "hand_contacts": r["hand_contacts"]}

    def tool_motion(self, args):
        act = args.get("action", "add")
        d = self.draft
        if act == "add":
            t = time.perf_counter()
            s = d.add(args["step"], self.poses)
            gen_s = time.perf_counter() - t
            piece = d.process()
            frames = range(s["start"], s["end"])
            out = {"added": {"label": s["label"], "frames": [s["start"], s["end"]], "seconds": round((s["end"] - s["start"]) / FPS, 2)},
                   "draft_seconds": round(d.frames / FPS, 2), "generation_s": round(gen_s, 2), "processing": d.report}
            out["checks_of_this_step"] = self._checks(piece, list(frames), every=args.get("check_every", 3))
            return out
        if act == "undo":
            d.undo(int(args.get("steps", 1)))
            return {"steps": [s["label"] for s in d.steps], "draft_seconds": round(d.frames / FPS, 2)}
        if act == "show":
            return {"steps": [{"label": s["label"], "type": s["type"], "frames": [s["start"], s["end"]], "spec": s["spec"]} for s in d.steps],
                    "draft_seconds": round(d.frames / FPS, 2)}
        if act == "check":
            piece = d.piece or d.process()
            return self._checks(piece, list(range(piece.frames)), every=args.get("check_every", 2))
        raise ValueError("motion actions: add, undo, show, check")

    def _checks(self, piece, frames, every=3):
        if not frames:
            return {}
        steps = [{"label": s["label"], "start": s["start"], "end": s["end"]} for s in self.draft.steps]
        bc = self.bc.check(piece.pos[frames], piece.quat[frames], [(s["label"], s["start"] - frames[0], s["end"] - frames[0]) for s in steps])
        sel = frames[::every]
        verts = self.body.vertices(piece.pos[sel], piece.quat[sel])
        cc = self.collide.check(verts, {k: v[sel] for k, v in piece.doors.items()}, {k: (q[sel], t[sel]) for k, (q, t) in piece.objects.items()},
                                [{**s, "start": (s["start"] - sel[0]) // every, "end": (s["end"] - sel[0]) // every} for s in steps],
                                holding=[self.draft.holding[f] or {} for f in sel])
        for p in cc["problems"]:
            p["frames"] = [sel[0] + p["frames"][0] * every, sel[0] + p["frames"][1] * every]
            p["deepest_frame"] = sel[0] + p["deepest_frame"] * every
        for e in bc["errors"] + bc["warnings"]:
            e["frames"] = [frames[0] + e["frames"][0], frames[0] + e["frames"][1]]
            e["worst_frame"] = frames[0] + e["worst_frame"]
        return {"body_check": self._brief_body(bc), "collision_check": self._brief_coll(cc)}

    def tool_body_check(self, args):
        if "pose" in args:
            p, q = self.poses[args["pose"]]
            return self.bc.check(p, q, check_speed=False)
        piece = self.draft.piece or self.draft.process()
        a, b = args.get("frames", [0, piece.frames])
        steps = [(s["label"], s["start"] - a, s["end"] - a) for s in self.draft.steps]
        return self.bc.check(piece.pos[a:b], piece.quat[a:b], steps)

    def tool_collision(self, args):
        doors, objects = self._doors_objects_now()
        if "pose" in args:
            p, q = self.poses[args["pose"]]
            verts = self.body.vertices(p[None], q[None])
            return self.collide.check(verts, {k: np.array([v]) for k, v in doors.items()}, {k: (q_[None], t_[None]) for k, (q_, t_) in objects.items()})
        piece = self.draft.piece or self.draft.process()
        a, b = args.get("frames", [0, piece.frames])
        return self._checks(piece, list(range(a, b)), every=args.get("every", 2))["collision_check"]

    def tool_view(self, args):
        views = args.get("views") or ["front", "left", "right"]
        (self.ws / "images").mkdir(exist_ok=True)
        n = len(list((self.ws / "images").glob("*.png")))
        if "pose" in args:
            p, q = self.poses[args["pose"]]
            doors, objects = self._doors_objects_now()
            if args.get("doors"):
                doors = {**doors, **args["doors"]}
            pos, quat = p[None], q[None]
            D = {k: np.array([v]) for k, v in doors.items()}
            O = {k: (q_[None], t_[None]) for k, (q_, t_) in objects.items()}
            labels = [f"pose {args['pose']}"]
        elif not self.draft.steps:                       # nothing made yet: the pose where the motion so far ends
            return self.tool_view({**args, "pose": "current"})
        else:
            piece = self.draft.piece or self.draft.process()
            if "frames" in args:
                fr = [int(f) for f in args["frames"]]
            elif "step" in args:
                s = next(s for s in self.draft.steps if s["label"] == args["step"])
                fr = [s["start"], (s["start"] + s["end"]) // 2, s["end"] - 1]
            else:
                fr = [int(f) for f in np.linspace(0, piece.frames - 1, 4)]
            fr = [min(max(0, f), piece.frames - 1) for f in fr][:6]
            pos, quat = piece.pos[fr], piece.quat[fr]
            D = {k: v[fr] for k, v in piece.doors.items()}
            O = {k: (q_[fr], t_[fr]) for k, (q_, t_) in piece.objects.items()}
            labels = [f"frame {f} ({self._step_of(f)})" for f in fr]
        verts = self.body.vertices(pos, quat)
        path = self.ws / "images" / f"view_{n + 1:03d}.png"
        self.viewer.views(pos, quat, verts, D, O, views, path, frame_labels=labels, highlight=tuple(args.get("highlight", ())),
                          custom=args.get("camera"))
        return {"image": str(path), "tiles": [f"{l} / {v}" for l in labels for v in views],
                "note": "open the image with your image viewer to look at it"}

    def _step_of(self, f):
        for s in self.draft.steps:
            if s["start"] <= f < s["end"]:
                return s["label"]
        return "?"

    def tool_grasp(self, args):
        from .grasp import grasp_tool
        return grasp_tool(self, args)

    # ---- serving ------------------------------------------------------------------------------------------
    def serve(self, stop_file=None):
        root = self.ws / ".tools"
        req_dir, res_dir = root / "requests", root / "responses"
        req_dir.mkdir(parents=True, exist_ok=True)
        res_dir.mkdir(parents=True, exist_ok=True)
        (root / "ready.json").write_text(json.dumps({"load_s": self.load_s}))
        log = (root / "calls.jsonl").open("a", encoding="utf-8")
        while True:
            if stop_file and Path(stop_file).exists():
                break
            reqs = sorted(req_dir.glob("*.json"))
            if not reqs:
                time.sleep(POLL_S)
                continue
            for r in reqs:
                try:
                    msg = json.loads(r.read_text(encoding="utf-8-sig"))
                except Exception:
                    time.sleep(POLL_S)                # still being written
                    continue
                r.unlink()
                t = time.perf_counter()
                try:
                    out = {"ok": True, "result": _jsonable(self.handle(msg["tool"], msg.get("args", {})))}
                except Exception as e:
                    out = {"ok": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc(limit=3)}
                out["seconds"] = round(time.perf_counter() - t, 2)
                tmp = res_dir / (r.stem + ".tmp")
                tmp.write_text(json.dumps(out, indent=1), encoding="utf-8")
                tmp.replace(res_dir / (r.stem + ".json"))
                log.write(json.dumps({"tool": msg["tool"], "args": msg.get("args", {}), "ok": out["ok"], "seconds": out["seconds"],
                                      "time": time.time()}) + "\n")
                log.flush()

    # ---- after the agent: save its motion ------------------------------------------------------------------
    def commit(self, task):
        piece = self.draft.piece or self.draft.process()
        self.state.append(piece, task=task)
        out = self.run / "motion"
        out.mkdir(parents=True, exist_ok=True)
        self.state.save(out / f"after_task_{task:02d}")
        return piece


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--stage", choices=("plan", "motion"), required=True)
    ap.add_argument("--task", type=int)
    ap.add_argument("--stop-file")
    a = ap.parse_args()
    Server(a.run, a.workspace, a.stage, a.task).serve(a.stop_file)


if __name__ == "__main__":
    main()
