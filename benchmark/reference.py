"""Make the expected touch list for a task prompt (the reference the motion is scored against).

Two fresh Codex agents (gpt-6.1-sol, high effort, read-only, no tools), as agreed:
  1. objects.md:  prompt + kitchen -> the objects the task needs (ids)
  2. contacts.md: prompt + kitchen + those objects -> ordered touch events (a, b, start|end)
They see only the original prompt and the kitchen, never our rich prompt or task plan.

The result is written as a DRAFT. A person checks it and then freezes it (--freeze), after which
it is the reference every method is scored against. A frozen reference is never overwritten.

Run from motion-gen/ (in your own PowerShell, like the other agent stages):
  walking\\.venv\\Scripts\\python -m benchmark.reference --id cook_egg --request "Cook an egg."
  walking\\.venv\\Scripts\\python -m benchmark.reference --id cook_egg --freeze

Files in benchmark/references/<id>/:
  draft.json      request, objects, events (from the agents)
  reference.json  the frozen copy (after --freeze)
  agents/<1_objects|2_contacts>/  prompt.md, output_schema.json, events.jsonl, answer.json, agent.json
Scene facts given to the agents are cached in benchmark/scene/FloorPlan1.json.
"""

import argparse
import json
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

from .contact import paths  # noqa: F401

HERE = Path(__file__).resolve().parent
PROMPTS = HERE / "prompts"
REFS = HERE / "references"
SCENE_CACHE = HERE / "scene" / "FloorPlan1.json"
REST_TOUCH = 0.005           # objects whose surfaces are within 5 mm at rest are listed as touching

OBJECTS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["objects", "notes"],
    "properties": {
        "objects": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["id", "why"],
                                               "properties": {"id": {"type": "string"}, "why": {"type": "string"}}}},
        "notes": {"type": "string"}}}
EVENTS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["events", "notes"],
    "properties": {
        "events": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["a", "b", "type", "why"],
                                              "properties": {"a": {"type": "string"}, "b": {"type": "string"},
                                                             "type": {"type": "string", "enum": ["start", "end"]},
                                                             "why": {"type": "string"}}}},
        "notes": {"type": "string"}}}


def scene_facts(refresh=False):
    """The kitchen as the agents see it: the scene summary, the touches at rest, what can move."""
    if SCENE_CACHE.exists() and not refresh:
        return json.loads(SCENE_CACHE.read_text())
    from agentenv.world import World
    from .contact.geometry import MeshIndex, Surface, split_large
    from .contact.recording import SKIP_CATEGORIES
    world = World()
    s = world.summary()
    rows = [r for r in s["objects"] if not r["category"].startswith(SKIP_CATEGORIES)]
    objs = {o.id: o for o in world.scene.objects if not o.category.startswith(SKIP_CATEGORIES)}
    # Touching at rest: every pickable object against every other object (5 mm or closer).
    touching = []
    index = {}
    for m in world.movable:
        tris = split_large(objs[m].vertices, objs[m].faces, 0.02)
        v = tris.reshape(-1, 3)
        surf = Surface(v, np.arange(len(v)).reshape(-1, 3))
        lo, hi = v.min(0) - REST_TOUCH, v.max(0) + REST_TOUCH
        for o, ob in objs.items():
            if o == m or (o in world.movable and o < m):
                continue
            blo, bhi = ob.bbox
            if (lo > bhi).any() or (hi < blo).any():
                continue
            if o not in index:
                index[o] = MeshIndex(ob.vertices, ob.faces)
            d = surf.distance_to(v, index[o], REST_TOUCH)
            if np.isfinite(d):
                touching.append({"a": m, "b": o, "gap_mm": round(float(d) * 1000, 1)})
    facts = {"scene": s["scene"], "units": s["units"], "objects": rows, "touching_at_rest": touching,
             "movable": world.movable, "opening_doors": list(world.hinges)}
    SCENE_CACHE.parent.mkdir(parents=True, exist_ok=True)
    SCENE_CACHE.write_text(json.dumps(facts, indent=1))
    return facts


def _scene_text(facts):
    lines = []
    for r in facts["objects"]:
        extra = "".join(f", {k} {r[k]}" for k in ("on", "inside", "behind") if k in r)
        lines.append(f"- `{r['id']}` ({r['category']}): centre {r['center']}, size {r['size']}{extra}")
    return "\n".join(lines)


def _initial_text(facts):
    return "\n".join(f"- `{t['a']}` and `{t['b']}` (gap {t['gap_mm']} mm)" for t in facts["touching_at_rest"]) or "- none"


def run_codex(ws: Path, prompt: str, schema: dict, timeout_s=1800):
    from agentenv.harness import EFFORT, MODEL, _usage, codex_exe
    if ws.exists():
        shutil.rmtree(ws)
    ws.mkdir(parents=True)
    (ws / "prompt.md").write_text(prompt, encoding="utf-8")
    (ws / "output_schema.json").write_text(json.dumps(schema, indent=1))
    cmd = [str(codex_exe()), "exec", "-m", MODEL, "-c", f'model_reasoning_effort="{EFFORT}"', "-s", "read-only",
           "--ephemeral", "--skip-git-repo-check", "--ignore-rules", "-C", str(ws),
           "--output-schema", str(ws / "output_schema.json"), "-o", str(ws / "answer.json"), "--json", "-"]
    t0 = time.perf_counter()
    with (ws / "events.jsonl").open("w", encoding="utf-8") as ev, (ws / "codex_stderr.txt").open("w", encoding="utf-8") as er:
        p = subprocess.run(cmd, input=prompt, text=True, encoding="utf-8", stdout=ev, stderr=er, timeout=timeout_s)
    answer = json.loads((ws / "answer.json").read_text(encoding="utf-8")) if (ws / "answer.json").exists() else None
    rec = {"model": MODEL, "effort": EFFORT, "agent_s": round(time.perf_counter() - t0, 1), "codex_exit": p.returncode,
           "usage": _usage(ws / "events.jsonl"), "answer": answer}
    (ws / "agent.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    if answer is None:
        raise RuntimeError(f"no answer from the agent: see {ws / 'codex_stderr.txt'}")
    return answer


def check(objects, events, facts):
    """Problems a person should look at before freezing (unknown ids, starts that never end, ...)."""
    known = {r["id"] for r in facts["objects"]}
    hands = {"left_hand", "right_hand"}
    problems = [f"unknown object id: {o}" for o in objects if o not in known]
    at_rest = {tuple(sorted((t["a"], t["b"]))) for t in facts["touching_at_rest"]}
    state = {}
    for i, e in enumerate(events):
        for x in (e["a"], e["b"]):
            if x not in hands and x not in objects:
                problems.append(f"event {i + 1} uses {x}, which is not in the object list")
        pair = tuple(sorted((e["a"], e["b"])))
        on = state.get(pair, pair in at_rest)
        if e["type"] == "start" and on:
            problems.append(f"event {i + 1}: {pair} starts but is already touching")
        if e["type"] == "end" and not on:
            problems.append(f"event {i + 1}: {pair} ends but is not touching")
        state[pair] = e["type"] == "start"
    still = [p for p, on in state.items() if on and any(h in p for h in hands)]
    problems += [f"a hand still touches at the end: {p}" for p in still]
    return problems


def make(ref_id, request):
    out = REFS / ref_id
    if (out / "reference.json").exists():
        raise SystemExit(f"{out / 'reference.json'} is frozen; delete it by hand to make a new one")
    facts = scene_facts()
    scene, initial = _scene_text(facts), _initial_text(facts)
    movable = ", ".join(f"`{m}`" for m in facts["movable"])

    p1 = (PROMPTS / "objects.md").read_text(encoding="utf-8").format(request=request, scene=scene, initial=initial, movable=movable)
    print("agent 1: objects ...", flush=True)
    a1 = run_codex(out / "agents" / "1_objects", p1, OBJECTS_SCHEMA)
    objects = [o["id"] for o in a1["objects"]]
    print("  objects:", objects, "\n  notes:", a1["notes"], flush=True)

    obj_text = "\n".join(f"- `{o['id']}`: {o['why']}" for o in a1["objects"])
    p2 = (PROMPTS / "contacts.md").read_text(encoding="utf-8").format(request=request, scene=scene, initial=initial, objects=obj_text)
    print("agent 2: touch events ...", flush=True)
    a2 = run_codex(out / "agents" / "2_contacts", p2, EVENTS_SCHEMA)
    for i, e in enumerate(a2["events"]):
        print(f"  {i + 1:2d}. {e['type']:5s} {e['a']} - {e['b']}   ({e['why']})")
    problems = check(objects, a2["events"], facts)
    draft = {"id": ref_id, "request": request, "objects": objects, "object_notes": a1["notes"],
             "events": a2["events"], "event_notes": a2["notes"], "problems": problems, "checked_by": None}
    (out / "draft.json").write_text(json.dumps(draft, indent=1), encoding="utf-8")
    print(f"\nproblems found: {problems or 'none'}\ndraft written to {out / 'draft.json'}; check it, edit if needed, then --freeze")


def freeze(ref_id, who):
    out = REFS / ref_id
    d = json.loads((out / "draft.json").read_text(encoding="utf-8"))
    problems = check(d["objects"], d["events"], scene_facts())
    if problems:
        raise SystemExit(f"fix these first (in draft.json): {problems}")
    d["problems"], d["checked_by"], d["frozen_at"] = [], who, time.strftime("%Y-%m-%d %H:%M")
    (out / "reference.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
    print(f"frozen: {out / 'reference.json'}")


def load_reference(ref_id):
    """(objects, [(a, b, type)]) of a frozen reference."""
    d = json.loads((REFS / ref_id / "reference.json").read_text(encoding="utf-8"))
    return d["objects"], [(e["a"], e["b"], e["type"]) for e in d["events"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--request")
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--by", default="checked by hand")
    ap.add_argument("--scene-only", action="store_true", help="only build the scene facts cache")
    a = ap.parse_args()
    if a.scene_only:
        print(json.dumps(scene_facts(refresh=True)["touching_at_rest"], indent=1))
    elif a.freeze:
        freeze(a.id, a.by)
    else:
        make(a.id, a.request)


if __name__ == "__main__":
    main()
