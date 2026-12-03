"""VLM inspection of the key moments of a motion: close-up pictures from several sides, judged by a
Codex agent (gpt-6.1-sol, high effort) that sees the pictures (codex exec -i).

Run from motion-gen/ (the agent part in your own PowerShell, like the other agent stages):
  walking\\.venv\\Scripts\\python -m benchmark.run_inspect --motion brick_agent/runs/M03-egg-to-pan/motion.npz \\
      --contacts benchmark/runs/M03/contacts --reference cook_egg --render-only     # pictures only
  ... same without --render-only                                                     # pictures + agent

Steps
1. Moments (vlm/moments.py, a fixed rule): every detected hand-object start and end at
   --tolerance, and every expected hand event that was missed (at the hand's closest approach).
2. Pictures (vlm/render.py): per moment, six views around the contact point, 0.3 s before,
   at, and 0.3 s after the moment.
3. Agent (prompts/inspect.md): six yes/no questions and a verdict per moment. It may ask once for
   up to 4 more views; it then gets them and answers again (a fresh agent with its first answer).
Writes into --out (default: <contacts>/../inspect):
  moments.json, <moment>/before.png at.png after.png [extra_N.png], <moment>/agent*/ (prompt, answer),
  inspect.json (per moment verdict and answers; the share of detected moments judged correct).
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np

from .vlm import moments as M
from .reference import PROMPTS, load_reference

QUESTIONS = ("contact", "part", "fingers_inside", "grip", "hand_shape", "scene")
TIME_OFFSET = 9                       # frames (0.3 s at 30 fps)


def schema():
    ans = {"type": "object", "additionalProperties": False, "required": ["answer", "reason"],
           "properties": {"answer": {"type": "string", "enum": ["ok", "wrong", "unsure", "n/a"]}, "reason": {"type": "string"}}}
    view = {"type": "object", "additionalProperties": False, "required": ["time", "azimuth", "elevation", "distance_m"],
            "properties": {"time": {"type": "string", "enum": ["before", "at", "after"]}, "azimuth": {"type": "number"},
                           "elevation": {"type": "number"}, "distance_m": {"type": "number"}}}
    return {"type": "object", "additionalProperties": False, "required": ["answers", "verdict", "reason", "more_views"],
            "properties": {"answers": {"type": "object", "additionalProperties": False, "required": list(QUESTIONS),
                                       "properties": {q: ans for q in QUESTIONS}},
                           "verdict": {"type": "string", "enum": ["correct", "incorrect", "unsure"]},
                           "reason": {"type": "string"},
                           "more_views": {"type": "array", "items": view}}}


def describe(m, fps, tol_mm):
    t = f"frame {m['frame']} ({m['frame'] / fps:.2f} s)" if m["frame"] is not None else "no frame"
    hand, obj = f"`{m['hand']}`", f"`{m['object']}`"
    if m["source"] == "detected":
        verb = "starts touching" if m["type"] == "start" else "stops touching (lets go of)"
        s = f"Detected: {hand} {verb} {obj} at {t}."
        if m.get("kind") == "hold":
            s += f" During this contact the object moved {m['moved_m'] * 100:.0f} cm with the hand: the hand holds, carries, pushes or pulls it."
        elif m.get("kind") == "touch":
            s += " The object did not move during this contact: a touch, not a hold."
        if m.get("role") == "expected":
            s += f"\n\nThis is a touch the task needs (expected event {m['expected']}: \"{m['why']}\")."
            if m.get("other_hand"):
                s += " The task's list names the other hand for it; either hand is fine, judge the action itself."
        elif m.get("kind") == "hold":
            s += ("\n\nThe task's list does not have this contact, but the object moved with the hand, so it is a real "
                  "action: judge it like a touch the task needs (is it a sensible manipulation of this object?).")
        else:
            s += ("\n\nThis touch is **not** one the task needs (an extra contact, e.g. brushing a shelf or the fridge "
                  "while reaching). Judge it with the rule for extra contacts below.")
    else:
        s = (f"Expected but not found: {hand} should {'start' if m['type'] == 'start' else 'stop'} touching {obj} "
             f"(expected event {m['expected']}: \"{m.get('why', '')}\"). The detector never saw this. ")
        s += (f"The closest this hand came to the object was {m.get('closest_mm')} mm, at {t}; the 'at' pictures show that frame."
              if m["frame"] is not None else "This hand never came within 45 mm of the object.")
    if m.get("distance_at_frame_mm") is not None:
        s += (f"\n\nMeasured at this frame: the hand surface is {m['distance_at_frame_mm']} mm from the object surface "
              f"(0 means touching or overlapping). A touch starts at the first frame within {tol_mm} mm and ends at "
              f"the first frame beyond {tol_mm * 1.5:g} mm, so a gap of about that size is expected at the marked "
              "frame; a much larger gap means the hand jumped.")
    for a in m.get("also", []):
        s += f" The same pictures also cover: {a['source']} {a['type']} at frame {a['frame']}."
    return s


def contact_centre(rec, hand, oid, f):
    from .contact.fcl_backend import FclMesh, contact_point, hand_mesh
    from .contact.hand_object import hand_faces
    h = hand_mesh(rec.body_vertices[f], hand_faces(rec)[hand])
    v, faces = rec.scene[oid]
    o = FclMesh(v, faces).set_pose(*rec.pose_at(oid, f)).obj
    return contact_point(h, o)


def render_moment(rec, m, folder):
    from .vlm import render as R
    f = m["frame"]
    d, point = contact_centre(rec, m["hand"], m["object"], f)
    m["distance_at_frame_mm"] = round(d * 1000, 1)
    m["point"] = np.round(point, 4).tolist()
    files = []
    for name, off in (("before", -TIME_OFFSET), ("at", 0), ("after", TIME_OFFSET)):
        g = int(min(max(f + off, 0), rec.frames - 1))
        c = R.follow(rec, m["object"], point, f, g)
        label = f"{m['id']} {name}: frame {g} ({g / rec.fps:.2f} s), {m['hand']} and {m['object']} (orange)"
        R.views(rec, g, m["object"], c, label).save(folder / f"{name}.png")
        files.append(folder / f"{name}.png")
    return files


def render_extra(rec, m, folder, requests, start=1):
    from .vlm import render as R
    files = []
    offs = {"before": -TIME_OFFSET, "at": 0, "after": TIME_OFFSET}
    point = np.asarray(m["point"])
    for i, r in enumerate(requests[:4]):
        g = int(min(max(m["frame"] + offs[r["time"]], 0), rec.frames - 1))
        c = R.follow(rec, m["object"], point, m["frame"], g)
        dist = float(min(max(r["distance_m"], 0.12), 1.0))
        name = f"requested az {r['azimuth']:.0f} el {r['elevation']:.0f} d {dist:.2f}"
        img = R.views(rec, g, m["object"], c, f"{m['id']} extra {start + i}: {r['time']}, frame {g}",
                      view_list=[(name, r["azimuth"], r["elevation"])], dist=dist, tile=(600, 600))
        img.save(folder / f"extra_{start + i}.png")
        files.append(folder / f"extra_{start + i}.png")
    return files


def ask(folder, name, request, m, fps, tol_mm, images, earlier=None):
    from .kitchen import codex
    pics = "\n".join(f"- picture {i + 1}: {Path(p).name}" for i, p in enumerate(images))
    prompt = (PROMPTS / "inspect.md").read_text(encoding="utf-8").format(
        request=request, moment=describe(m, fps, tol_mm), pictures=pics, object=m["object"])
    if earlier is not None:
        prompt += ("\n\n## Your first look\n\nYou already answered once and asked for more views; they are the last "
                   f"pictures. Your first answer was:\n\n```json\n{json.dumps(earlier, indent=1)}\n```\n\n"
                   "Answer again with all pictures. Do not ask for more views this time (leave `more_views` empty).")
    return codex.run(folder / name, prompt, schema(), images=images)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--motion", required=True)
    ap.add_argument("--contacts", required=True)
    ap.add_argument("--reference", required=True)
    ap.add_argument("--draft", action="store_true", help="use draft.json (for testing before freezing)")
    ap.add_argument("--tolerance", default="10", help="mm, one of the detected tolerances")
    ap.add_argument("--out", default="")
    ap.add_argument("--render-only", action="store_true")
    ap.add_argument("--moments", default="", help="only these moment ids, e.g. m01,m04")
    a = ap.parse_args()
    folder = Path(a.contacts)
    out = Path(a.out) if a.out else folder.parent / "inspect"
    out.mkdir(parents=True, exist_ok=True)
    ref = load_reference(a.reference, a.draft)
    contacts = json.loads((folder / f"contacts_{int(a.tolerance):02d}mm.json").read_text())
    tracks = {tuple(k.split("|")): v.astype(float) for k, v in np.load(folder / "tracks.npz").items()}

    from .contact.recording import load
    t0 = time.perf_counter()
    rec = load(a.motion)
    print(f"loaded {a.motion}: {rec.frames} frames ({time.perf_counter() - t0:.0f} s)", flush=True)
    moments = M.select(contacts, ref, tracks, rec.frames - 1)
    if a.moments:
        wanted = set(a.moments.split(","))
        moments = [m for m in moments if m["id"] in wanted]
    for m in moments:
        print(f"{m['id']}: {describe(m, rec.fps, int(a.tolerance))}", flush=True)
        if m["frame"] is None:
            continue
        mf = out / m["id"]
        mf.mkdir(exist_ok=True)
        t0 = time.perf_counter()
        images = render_moment(rec, m, mf)
        m["render_s"] = round(time.perf_counter() - t0, 1)
        if a.render_only:
            continue
        ans = ask(mf, "agent", ref["request"], m, rec.fps, int(a.tolerance), images)
        if ans["more_views"]:
            extra = render_extra(rec, m, mf, ans["more_views"])
            first = ans
            ans = ask(mf, "agent_2", ref["request"], m, rec.fps, int(a.tolerance), images + extra, earlier=first)
            m["first_answer"] = first
        m["answer"] = ans
        print(f"   verdict: {ans['verdict']} ({ans['reason']})", flush=True)
    (out / "moments.json").write_text(json.dumps(moments, indent=1))
    if not a.render_only:
        judged = [m for m in moments if "answer" in m and m["source"] == "detected"]
        ok = sum(m["answer"]["verdict"] == "correct" for m in judged)
        groups = {}
        for role in ("expected", "extra"):
            g = [m for m in judged if m.get("role") == role]
            c = sum(m["answer"]["verdict"] == "correct" for m in g)
            groups[role] = {"judged": len(g), "correct": c, "share_correct": round(c / len(g), 4) if g else None}
        summary = {"reference": a.reference, "tolerance_mm": int(a.tolerance), "moments": len(moments),
                   "detected_judged": len(judged), "detected_correct": ok,
                   "share_correct": round(ok / len(judged), 4) if judged else None, **groups,
                   "per_moment": [{k: m.get(k) for k in ("id", "source", "role", "hand", "object", "type", "frame")}
                                  | {"verdict": m.get("answer", {}).get("verdict")} for m in moments]}
        (out / "inspect.json").write_text(json.dumps(summary, indent=1))
        print(f"detected moments judged correct: {ok}/{len(judged)} (expected touches "
              f"{groups['expected']['correct']}/{groups['expected']['judged']}, extra "
              f"{groups['extra']['correct']}/{groups['extra']['judged']})")


if __name__ == "__main__":
    main()
