# Benchmark: evaluating generated motion

Branch `benchmark`. All benchmark code and prompts live in this folder.
Run everything from `C:\Projects\motion-gen` with `walking\.venv\Scripts\python`.

Planned metrics: task completion (in progress), route, motion naturalness.

## Task completion (design agreed on 2026-12-02)

The idea is to compare what *should* happen with what *did* happen, both written as a list of touches.

1. **Expected touches (agent, from the prompt only).** A Codex agent (gpt-6.1-sol, high effort) sees only
   the original prompt (e.g. "cook an egg") and the list of objects in the kitchen. It does not see our
   rich prompt or our task plan, so it is not biased by our own pipeline.
   - Step 1: it picks the objects the task needs, by ID (`Egg_1`, `Pan_22`, `Fridge_1 door`, ...).
   - Step 2: it writes the touches in order, as `(a, b, start|end)`, where a and b are object IDs or
     `left_hand` / `right_hand`. For example `(right_hand, Fridge_1 door, start)`,
     `(Egg_1, Fridge_1, end)` (the egg leaves the shelf it lay on).
   - Each reference list is made once, checked by hand and frozen, so every method is scored against
     the same list.
2. **Detected touches (scripts, from the motion's geometry).** `contact/` measures, for every frame, how
   far each hand's surface is from each object's surface, and how far two objects' surfaces are
   apart. A touch starts when the distance falls below a tolerance and ends when it rises above it.
   The scripts use only the body surface and the object positions, never a method's own
   "the hand holds the egg" flags, so they also catch an egg carried 5 cm away from the hand.
3. **Comparison (to do).** The two lists are matched in order (longest common subsequence) to give
   recall (how much of what should happen did happen: the main score), precision and F1. A second,
   order-free score is also reported. All of this is repeated for several tolerances (5, 10, 20, 30 mm).

Not covered: changes of state (stove on, egg cracked or cooked). Our scene does not simulate them.
FloorPlan1 has no egg carton: the egg lies loose on a fridge shelf.

## Contact detection (`contact/`)

| File | What it does |
|---|---|
| `recording.py` | Loads a motion into one common form: the body surface per frame, which body vertices are the left and right hand, every object's resting mesh, and a pose per frame for each object that moves. Loaders exist for agent-pipeline runs (`MotionState`) and for M03. |
| `fcl_backend.py` | The distance engine: FCL (`python-fcl`, 1.1 MB, installed in `walking/.venv`) finds the exact closest pair of triangles between two meshes with bounding-volume trees. Touching or intersecting meshes give 0, so a finger pushed into the egg counts as touching without any "inside" test (open iTHOR meshes would not support one anyway). |
| `geometry.py` | Our own exact search (point-to-triangle distance, refinement down to 2 mm pieces). It is too slow near dense geometry (an egg inside the fridge: about 15 s per frame), so it is now only the independent reference the tests check FCL against. |
| `hand_object.py` | Per frame, per hand, per object: the hand surface's distance to the object surface (up to the cap, 1.5 x the largest tolerance = 45 mm). The whole hand counts, fingers included; there is no palm-only or surface-normal filter. |
| `object_object.py` | The same for pairs of objects, but only for pairs that can change: at least one of the two moves (carried, or a door). A door and the appliance it was cut from count as one object. |
| `events.py` | Turns the distances into start/end events for one tolerance. Contact starts at distance ≤ tolerance and ends above 1.5 × tolerance (hysteresis against jitter). Gaps and touches shorter than 3 frames (0.1 s) are removed. Contacts already present at frame 0 are listed as the initial state; their first event is an end. |
| `../run_contacts.py` | Runs all of the above on one motion and writes `tracks.npz` (all distances), `contacts_<T>mm.json` per tolerance, and `info.json`. |

## Reference lists and scoring

| File | What it does |
|---|---|
| `prompts/objects.md` | Agent 1: from the prompt and the kitchen, the objects the task needs (by ID). |
| `prompts/contacts.md` | Agent 2: from the prompt, the kitchen and those objects, the expected touch events in order. |
| `reference.py` | Runs both agents (Codex gpt-6.1-sol, high effort, read-only, no tools) and writes `references/<id>/draft.json`, with a list of problems found (unknown IDs, a touch that ends without having started, a hand still touching at the end). After a person checks it, `--freeze` copies it to `reference.json`, which is never overwritten. The kitchen facts given to the agents (objects, what touches what at rest, what can move) are cached in `scene/FloorPlan1.json`. |
| `metric.py` | Compares the expected and detected lists (see above). |
| `score.py` | Scores one motion's `contacts_<T>mm.json` files against a frozen reference and writes `score_<id>.json`. |

```
python -m benchmark.reference --id cook_egg --request "Cook an egg."      # run by the user, like other agent stages
python -m benchmark.reference --id cook_egg --freeze --by "<who checked it>"
python -m benchmark.score --reference cook_egg --contacts benchmark/runs/M03/contacts
```

Speed (laptop, task objects only): A01 (231 frames) 2 s and M03 (866 frames) 23 s, plus about 20 s to load the body model.
Measure only the task's objects (`--objects`): the score ignores all others anyway.

Tests: `python -m benchmark.tests.test_metric` (the score on made-up lists),
`python -m benchmark.tests.test_geometry` (our search against trimesh and brute force; FCL against our search, 300 random placements)
and `python -m benchmark.tests.test_events` (event logic on made-up distance tracks).

```
python -m benchmark.run_contacts --motion brick_agent/runs/A01-egg-to-pan/motion/after_task_02.npz --out benchmark/runs/A01/contacts
python -m benchmark.run_contacts --motion brick_agent/runs/M03-egg-to-pan/motion.npz --out benchmark/runs/M03/contacts
```
