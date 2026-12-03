"""VLM inspection of the grasps of a motion: four close-up pictures per grasp, judged by a Codex
agent (gpt-6.1-sol, high effort) that sees the pictures (codex exec -i).

Run from motion-gen/:
  walking\\.venv\\Scripts\\python -m benchmark.run_inspect --motion brick_agent/runs/M03-egg-to-pan/motion.npz \\
      --contacts benchmark/runs/M03/contacts --reference cook_egg --draft [--render-only]

Steps
1. Grasps (vlm/moments.py, a fixed rule): every hand contact of kind "hold" at --tolerance (the
   object moved with the hand), for the reference's objects if --reference is given.
2. Pictures (vlm/render.py): four views (both sides, above, below) of one instant, 0.3 s after
   the grasp starts.
3. Agent (prompts/inspect.md): good / unsure / bad with a reason. It may ask for up to 4 more
   pictures, naming each view's azimuth, elevation and distance; it then gets them and gives its
   final answer (a fresh agent that sees all pictures and its first answer).
Writes into --out (default: <contacts>/../inspect):
  <grasp>/view_1..4.png [extra_1..4.png], <grasp>/agent*/ (prompt, answer), grasps.json, inspect.json.
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np

from .vlm import moments as M
from .reference import PROMPTS, load_reference

MAX_EXTRA = 4
ASK_MORE = ("If the four pictures do not let you decide, you may ask for up to 4 more in `more_views`, "
            "each with its `azimuth`, `elevation` and `distance_m`. You then get them and answer again. "
            "Leave `more_views` empty if the pictures are enough.")


def schema():
    view = {"type": "object", "additionalProperties": False, "required": ["azimuth", "elevation", "distance_m"],
            "properties": {"azimuth": {"type": "number"}, "elevation": {"type": "number"},
                           "distance_m": {"type": "number"}}}
    return {"type": "object", "additionalProperties": False, "required": ["verdict", "reason", "more_views"],
            "properties": {"verdict": {"type": "string", "enum": ["good", "unsure", "bad"]},
                           "reason": {"type": "string"},
                           "more_views": {"type": "array", "items": view}}}


def describe(g, fps):
    return (f"`{g['hand']}` holds `{g['object']}` from frame {g['start']} ({g['start'] / fps:.2f} s) to frame "
            f"{g['end']} ({g['end'] / fps:.2f} s); the object moved {g['moved_m'] * 100:.0f} cm with the hand "
            f"(carried, pulled or pushed). The pictures show frame {g['frame']} ({g['frame'] / fps:.2f} s).")


def contact_centre(rec, hand, oid, f):
    """Distance, closest point between hand and object, and the centre of the hand, at frame f."""
    from .contact.fcl_backend import FclMesh, contact_point, hand_mesh
    from .contact.hand_object import hand_faces
    faces = hand_faces(rec)[hand]
    h = hand_mesh(rec.body_vertices[f], faces)
    v, of = rec.scene[oid]
    o = FclMesh(v, of).set_pose(*rec.pose_at(oid, f)).obj
    d, point = contact_point(h, o)
    return d, point, rec.body_vertices[f][np.unique(faces)].mean(0)


def render(rec, g, folder, views, prefix):
    from .vlm import render as R
    caption = f"{g['id']}: frame {g['frame']}, {g['hand']} and {g['object']} (orange)"
    imgs = R.pictures(rec, g["frame"], g["object"], g["point"], g["approach_azimuth"], views, caption)
    files = []
    for i, img in enumerate(imgs):
        files.append(folder / f"{prefix}_{i + 1}.png")
        img.save(files[-1])
    return files


def ask(folder, name, request, g, fps, images, earlier=None):
    from .kitchen import codex
    pics = "\n".join(f"- picture {i + 1}: {Path(p).name}" for i, p in enumerate(images))
    if earlier is None:
        more = ASK_MORE
    else:
        more = ("You already looked once and asked for more pictures; they are the last ones above "
                f"(extra_*.png). Your first answer was:\n\n```json\n{json.dumps(earlier, indent=1)}\n```\n\n"
                "Give your final answer with all pictures and leave `more_views` empty.")
    prompt = (PROMPTS / "inspect.md").read_text(encoding="utf-8").format(
        request=request, grasp=describe(g, fps), pictures=pics, object=g["object"], more=more)
    return codex.run(folder / name, prompt, schema(), images=images)


def main():
    from .vlm.render import CAMERA_DIST, STANDARD_VIEWS
    ap = argparse.ArgumentParser()
    ap.add_argument("--motion", required=True)
    ap.add_argument("--contacts", required=True)
    ap.add_argument("--reference", default="", help="only grasps of its objects; its request goes to the agent")
    ap.add_argument("--draft", action="store_true", help="use the reference's draft.json")
    ap.add_argument("--request", default="", help="the task text, if no --reference")
    ap.add_argument("--tolerance", default="10", help="mm, one of the detected tolerances")
    ap.add_argument("--out", default="")
    ap.add_argument("--render-only", action="store_true")
    ap.add_argument("--grasps", default="", help="only these grasp ids, e.g. g01,g03")
    a = ap.parse_args()
    folder = Path(a.contacts)
    out = Path(a.out) if a.out else folder.parent / "inspect"
    out.mkdir(parents=True, exist_ok=True)
    ref = load_reference(a.reference, a.draft) if a.reference else None
    request = ref["request"] if ref else (a.request or "(not given)")
    contacts = json.loads((folder / f"contacts_{int(a.tolerance):02d}mm.json").read_text())

    from .contact.recording import load
    t0 = time.perf_counter()
    rec = load(a.motion)
    print(f"loaded {a.motion}: {rec.frames} frames ({time.perf_counter() - t0:.0f} s)", flush=True)
    grasps = M.select(contacts, rec.frames, set(ref["objects"]) if ref else None)
    if a.grasps:
        grasps = [g for g in grasps if g["id"] in set(a.grasps.split(","))]
    standard = [(n, az, el, CAMERA_DIST) for n, az, el in STANDARD_VIEWS]
    for g in grasps:
        print(f"{g['id']}: {describe(g, rec.fps)}", flush=True)
        gf = out / g["id"]
        gf.mkdir(exist_ok=True)
        d, point, hand_centre = contact_centre(rec, g["hand"], g["object"], g["frame"])
        from .vlm.render import approach_azimuth
        g["distance_mm"] = round(d * 1000, 1)
        g["point"] = np.round(point, 4).tolist()
        g["approach_azimuth"] = round(approach_azimuth(hand_centre, point), 1)
        images = render(rec, g, gf, standard, "view")
        if a.render_only:
            continue
        ans = ask(gf, "agent", request, g, rec.fps, images)
        if ans["more_views"]:
            req = [("requested", float(v["azimuth"]), float(np.clip(v["elevation"], -85, 85)),
                    float(np.clip(v["distance_m"], 0.12, 1.0))) for v in ans["more_views"][:MAX_EXTRA]]
            extra = render(rec, g, gf, req, "extra")
            g["first_answer"] = ans
            ans = ask(gf, "agent_2", request, g, rec.fps, images + extra, earlier=ans)
        g["answer"] = ans
        print(f"   {ans['verdict']}{' (after more pictures)' if 'first_answer' in g else ''}: {ans['reason']}", flush=True)
    (out / "grasps.json").write_text(json.dumps(grasps, indent=1))
    if not a.render_only:
        counts = {v: sum(g["answer"]["verdict"] == v for g in grasps) for v in ("good", "unsure", "bad")}
        summary = {"reference": a.reference or None, "request": request, "tolerance_mm": int(a.tolerance),
                   "grasps": len(grasps), **counts,
                   "per_grasp": [{k: g.get(k) for k in ("id", "hand", "object", "start", "end", "frame")}
                                 | {"verdict": g["answer"]["verdict"], "reason": g["answer"]["reason"],
                                    "asked_more": "first_answer" in g} for g in grasps]}
        (out / "inspect.json").write_text(json.dumps(summary, indent=1))
        print(f"grasps: {len(grasps)}; good {counts['good']}, unsure {counts['unsure']}, bad {counts['bad']}")


if __name__ == "__main__":
    main()
