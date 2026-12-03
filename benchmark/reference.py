"""Make the expected touch list for a task prompt (the reference the motion is scored against).

Two fresh Codex agents (gpt-6.1-sol, high effort, read-only, no tools), as agreed:
  1. objects.md:  prompt + kitchen -> the objects the task needs (ids)
  2. contacts.md: prompt + kitchen + those objects -> the touch events (a, b, start|end), each with
                  "after": the earlier events that must have happened first (a partial order), and
                  the end state: conditions that must hold at the end (egg on the pan, door closed)
They see only the original prompt and the kitchen, never our rich prompt or task plan.

The result is written as a DRAFT. A person checks it and then freezes it (--freeze), after which
it is the reference every method is scored against. A frozen reference is never overwritten.

Run from motion-gen/ (in your own PowerShell, like the other agent stages):
  walking\\.venv\\Scripts\\python -m benchmark.reference --id cook_egg --request "Cook an egg."
  walking\\.venv\\Scripts\\python -m benchmark.reference --id cook_egg --freeze

Files in benchmark/references/<id>/:
  draft.json      request, objects, events, end_state (from the agents)
  reference.json  the frozen copy (after --freeze)
  agents/<1_objects|2_contacts>/  prompt.md, output_schema.json, events.jsonl, answer.json, agent.json
Scene facts given to the agents are cached in benchmark/scene/FloorPlan1.json.
"""

import argparse
import json
import time
from pathlib import Path

from .kitchen import codex

HERE = Path(__file__).resolve().parent
PROMPTS = HERE / "prompts"
REFS = HERE / "references"
SCENE_CACHE = HERE / "scene" / "FloorPlan1.json"
REST_TOUCH = 0.005           # objects whose surfaces are within 5 mm at rest are listed as touching
HANDS = ("left_hand", "right_hand")
PREDICATES = ("touching", "apart", "on", "closed", "open")

OBJECTS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["objects", "notes"],
    "properties": {
        "objects": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["id", "why"],
                                               "properties": {"id": {"type": "string"}, "why": {"type": "string"}}}},
        "notes": {"type": "string"}}}
EVENTS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["events", "end_state", "notes"],
    "properties": {
        "events": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                              "required": ["a", "b", "type", "after", "why"],
                                              "properties": {"a": {"type": "string"}, "b": {"type": "string"},
                                                             "type": {"type": "string", "enum": ["start", "end"]},
                                                             "after": {"type": "array", "items": {"type": "integer"}},
                                                             "why": {"type": "string"}}}},
        "end_state": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                 "required": ["predicate", "a", "b", "why"],
                                                 "properties": {"predicate": {"type": "string", "enum": list(PREDICATES)},
                                                                "a": {"type": "string"}, "b": {"type": "string"},
                                                                "why": {"type": "string"}}}},
        "notes": {"type": "string"}}}


def scene_facts(refresh=False):
    """The kitchen as the agents see it: the scene summary, the touches at rest, what can move."""
    if SCENE_CACHE.exists() and not refresh:
        return json.loads(SCENE_CACHE.read_text())
    from .contact.fcl_backend import FclMesh, distance
    from .contact.recording import SKIP_CATEGORIES
    from .kitchen.world import Kitchen
    world = Kitchen()
    s = world.summary()
    rows = [r for r in s["objects"] if not r["category"].startswith(SKIP_CATEGORIES)]
    objs = {o.id: o for o in world.scene.objects if not o.category.startswith(SKIP_CATEGORIES)}
    meshes = {}

    def mesh(o):
        if o not in meshes:
            meshes[o] = FclMesh(objs[o].vertices, objs[o].faces).obj
        return meshes[o]
    # Touching at rest: every pickable object against every other object (5 mm or closer).
    touching = []
    for m in world.movable:
        lo, hi = objs[m].bbox
        for o, ob in objs.items():
            if o == m or (o in world.movable and o < m):
                continue
            blo, bhi = ob.bbox
            if (lo - REST_TOUCH > bhi).any() or (hi + REST_TOUCH < blo).any():
                continue
            d = distance(mesh(m), mesh(o))
            if d <= REST_TOUCH:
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


def check(objects, events, end_state, facts):
    """Problems a person should look at before freezing (unknown ids, starts that never end, ...)."""
    known = {r["id"] for r in facts["objects"]}
    problems = [f"unknown object id: {o}" for o in objects if o not in known]
    at_rest = {tuple(sorted((t["a"], t["b"]))) for t in facts["touching_at_rest"]}
    state = {}
    for i, e in enumerate(events):
        for x in (e["a"], e["b"]):
            if x not in HANDS and x not in objects:
                problems.append(f"event {i + 1} uses {x}, which is not in the object list")
        for k in e.get("after", []):
            if not 1 <= k <= i:
                problems.append(f"event {i + 1}: 'after' may only name earlier events (1 to {i}), not {k}")
        pair = tuple(sorted((e["a"], e["b"])))
        on = state.get(pair, pair in at_rest)
        if e["type"] == "start" and on:
            problems.append(f"event {i + 1}: {pair} starts but is already touching")
        if e["type"] == "end" and not on:
            problems.append(f"event {i + 1}: {pair} ends but is not touching")
        state[pair] = e["type"] == "start"
    still = [p for p, on in state.items() if on and any(h in p for h in HANDS)]
    problems += [f"a hand still touches at the end: {p}" for p in still]
    doors = set(facts.get("opening_doors", []))
    for i, c in enumerate(end_state):
        what = f"end condition {i + 1} ({c['predicate']} {c['a']} {c['b']})".rstrip()
        if c["predicate"] in ("closed", "open"):
            if c["a"] not in doors:
                problems.append(f"{what}: {c['a']} is not a door that opens")
            continue
        for x in (c["a"], c["b"]):
            if x not in HANDS and x not in objects:
                problems.append(f"{what}: {x} is not in the object list")
        pair = tuple(sorted((c["a"], c["b"])))
        on = state.get(pair, pair in at_rest)
        if c["predicate"] in ("touching", "on") and not on:
            problems.append(f"{what}: the events leave this pair apart")
        if c["predicate"] == "apart" and on:
            problems.append(f"{what}: the events leave this pair touching")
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
    a1 = codex.run(out / "agents" / "1_objects", p1, OBJECTS_SCHEMA)
    objects = [o["id"] for o in a1["objects"]]
    print("  objects:", objects, "\n  notes:", a1["notes"], flush=True)

    obj_text = "\n".join(f"- `{o['id']}`: {o['why']}" for o in a1["objects"])
    p2 = (PROMPTS / "contacts.md").read_text(encoding="utf-8").format(request=request, scene=scene, initial=initial, objects=obj_text)
    print("agent 2: touch events ...", flush=True)
    a2 = codex.run(out / "agents" / "2_contacts", p2, EVENTS_SCHEMA)
    for i, e in enumerate(a2["events"]):
        print(f"  {i + 1:2d}. {e['type']:5s} {e['a']} - {e['b']}   after {e['after']}   ({e['why']})")
    print("  end state:")
    for c in a2["end_state"]:
        print(f"      {c['predicate']} {c['a']} {c['b']}   ({c['why']})")
    problems = check(objects, a2["events"], a2["end_state"], facts)
    draft = {"id": ref_id, "request": request, "objects": objects, "object_notes": a1["notes"],
             "events": a2["events"], "end_state": a2["end_state"], "event_notes": a2["notes"],
             "problems": problems, "checked_by": None}
    (out / "draft.json").write_text(json.dumps(draft, indent=1), encoding="utf-8")
    print(f"\nproblems found: {problems or 'none'}\ndraft written to {out / 'draft.json'}; check it, edit if needed, then --freeze")


def freeze(ref_id, who):
    out = REFS / ref_id
    d = json.loads((out / "draft.json").read_text(encoding="utf-8"))
    problems = check(d["objects"], d["events"], d.get("end_state", []), scene_facts())
    if problems:
        raise SystemExit(f"fix these first (in draft.json): {problems}")
    d["problems"], d["checked_by"], d["frozen_at"] = [], who, time.strftime("%Y-%m-%d %H:%M")
    (out / "reference.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
    print(f"frozen: {out / 'reference.json'}")


def load_reference(ref_id, draft=False):
    """The reference dict (objects, events with "after", end_state). ref_id may also be the path of a
    reference .json file (for tests with a hand-written reference)."""
    if ref_id.endswith(".json") and Path(ref_id).exists():
        return json.loads(Path(ref_id).read_text(encoding="utf-8"))
    return json.loads((REFS / ref_id / ("draft.json" if draft else "reference.json")).read_text(encoding="utf-8"))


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
