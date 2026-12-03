# Benchmark: evaluating generated motion

Branch `benchmark`. All benchmark code and prompts live in this folder; the code the benchmark
needs from the rest of the project is copied into `kitchen/` (see below), so nothing here imports
from `brick_agent/` or elsewhere. Only data stays outside (`data/` and the MotionBricks clone).
Run everything from `C:\Projects\motion-gen` with `walking\.venv\Scripts\python`.

Planned metrics: task completion (in progress), route, motion naturalness.

## Task completion (design agreed on 2026-12-02, extended 2026-12-03)

The idea is to compare what *should* happen with what *did* happen, both written as touches, and to
check how the kitchen looks at the end.

1. **Reference (agents, from the prompt only).** A Codex agent (gpt-6.1-sol, high effort) sees only
   the original prompt (e.g. "cook an egg") and the list of objects in the kitchen. It does not see our
   rich prompt or our task plan, so it is not biased by our own pipeline.
   - Step 1: it picks the objects the task needs, by ID (`Egg_1`, `Pan_22`, `Fridge_1 door`, ...).
   - Step 2: it writes the touches as `(a, b, start|end)`, where a and b are object IDs or
     `left_hand` / `right_hand`. Each event also says which earlier events must already have
     happened (`after`): a **partial order**. Closing the fridge may happen before or after the egg
     goes into the pan, so those two are not ordered; the egg can leave the shelf only after the door
     was opened.
   - Step 2 also writes the **end state**: conditions that must hold at the last frame, from a fixed
     list: `touching a b`, `apart a b`, `on a b` (a rests on b), `closed door`, `open door`.
   - Each reference is made once, checked by hand and frozen, so every method is scored against the
     same reference.
2. **Detected touches (scripts, from the motion's geometry).** `contact/` measures, for every frame,
   how far each hand's surface is from each object's surface, and how far two objects' surfaces are
   apart. A touch starts when the distance falls below a tolerance and ends when it rises above it.
   Each hand contact is labelled **hold** (the object moved while the hand was on it) or **touch**
   (it did not). The last frame is measured for the end state. Only geometry is used, never a
   method's own "the hand holds the egg" flags.
3. **Score (`metric.py`).** The largest set of matches that respects the reference's partial order
   gives recall (the main score), precision and F1. Also reported: the strict list order, both hands
   counted as one, no order at all, **bumps** (extra hand contacts with objects that did not move,
   such as brushing the fridge while reaching in; reported apart, with precision without them),
   and the share of **end conditions** that hold. All of this at several tolerances (5, 10, 20, 30 mm).
4. **VLM inspection (`run_inspect.py`, optional).** At fixed moments (every detected grasp and
   release, every expected hand event that was missed) close-up pictures from six sides, 0.3 s
   before, at and after, go to a Codex agent that answers six yes/no questions (is there contact,
   on a sensible part, fingers outside the object, a real grip, a natural hand shape, clear of the
   scene) and gives a verdict. It may ask once for up to four more views. The agent is told
   whether the touch is one the reference needs (with the reference's reason; either hand counts)
   or an extra contact (then "correct" means a harmless brush), the measured distance at that
   frame, and which pictures show the hand in place (a start is the first frame within the
   tolerance, so the grip shows in `at` and `after`; for an end, in `before` and `at`). The
   first version of the prompt lacked this and judged 15 of 16 M03 moments wrong, mostly for a
   gap that the tolerance allows.

Not covered: changes of state (stove on, egg cracked or cooked). Our scene does not simulate them.
FloorPlan1 has no egg carton: the egg lies loose on a fridge shelf.

## Contact detection (`contact/`)

| File | What it does |
|---|---|
| `recording.py` | Loads a motion into one common form: the body surface per frame, which body vertices are the left and right hand, every object's resting mesh, a pose per frame for each object that moves, and each door's angle. Loaders exist for agent-pipeline runs (`MotionState`) and for M03. |
| `fcl_backend.py` | The distance engine: FCL (`python-fcl`) finds the exact closest pair of triangles between two meshes with bounding-volume trees. Touching or intersecting meshes give 0, so a finger pushed into the egg counts as touching. Also the contact point (for the pictures). |
| `geometry.py` | Our own exact search (point-to-triangle distance, refinement down to 2 mm pieces). It is too slow near dense geometry (an egg inside the fridge: about 15 s per frame), so it is now only the independent reference the tests check FCL against. |
| `hand_object.py` | Per frame, per hand, per object: the hand surface's distance to the object surface (up to the cap, 1.5 x the largest tolerance = 45 mm). The whole hand counts, fingers included. |
| `object_object.py` | The same for pairs of objects, but only for pairs that can change: at least one of the two moves (carried, or a door). A door and the appliance it was cut from count as one object. |
| `events.py` | Turns the distances into start/end events for one tolerance. Contact starts at distance ≤ tolerance and ends above 1.5 × tolerance (hysteresis against jitter). Gaps and touches shorter than 3 frames (0.1 s) are removed. Contacts already present at frame 0 are listed as the initial state; their first event is an end. |
| `kinds.py` | Hold or touch: how far the object's centre moved during each hand contact (2 cm or more: hold). Also `crossing_share`, the share of the contact's frames in which the surfaces cross (fingers inside the object). It is not a depth: the iTHOR meshes are open, so "how deep" is not defined. |
| `final_state.py` | The last frame: exact distances between every two task objects and hands, each door's angle, and for each small object the surface it rests on (the highest surface under its footprint, from a 5 × 5 grid of vertical rays; one ray from the centre misses the shelf the egg overhangs). |
| `../run_contacts.py` | Runs all of the above on one motion and writes `tracks.npz` (all distances), `contacts_<T>mm.json` per tolerance, `final_state.json` and `info.json`. |

## Reference, score and inspection

| File | What it does |
|---|---|
| `prompts/objects.md` | Agent 1: from the prompt and the kitchen, the objects the task needs (by ID). |
| `prompts/contacts.md` | Agent 2: the touch events with their partial order (`after`), and the end state. |
| `reference.py` | Runs both agents and writes `references/<id>/draft.json`, with a list of problems found (unknown IDs, a touch that ends without having started, an `after` that points forward, an end condition the events contradict, a hand still touching at the end). After a person checks it, `--freeze` copies it to `reference.json`, which is never overwritten. The kitchen facts given to the agents are cached in `scene/FloorPlan1.json`. |
| `metric.py` | The score (see above). The order-respecting matching is a maximum clique of compatible (expected, detected) pairs, exact with networkx; the lists are short. |
| `score.py` | Scores one motion's `contacts_<T>mm.json` and `final_state.json` against a frozen reference and writes `score_<id>.json`. |
| `vlm/moments.py` | The fixed rule for which moments are inspected (same for every method), and whether each detected one matched a reference event (also with the other hand) or is extra. |
| `vlm/render.py` | Close-up pictures with pyvista: only geometry within 18 cm of the contact point (so the fridge walls do not hide the egg), body in skin colour, the object orange, everything else grey and half transparent; six views; the camera follows the object. |
| `prompts/inspect.md` | The inspector's questions. |
| `../run_inspect.py` | Picks the moments, renders them, and (without `--render-only`) asks the agent. Writes `moments.json`, the pictures per moment, the agent folders, and `inspect.json` (the share of detected moments judged correct). |

```
python -m benchmark.reference --id cook_egg --request "Cook an egg."      # run by the user, like other agent stages
python -m benchmark.reference --id cook_egg --freeze --by "<who checked it>"
python -m benchmark.score --reference cook_egg --contacts benchmark/runs/M03/contacts
python -m benchmark.run_inspect --motion brick_agent/runs/M03-egg-to-pan/motion.npz --contacts benchmark/runs/M03/contacts --reference cook_egg --render-only
```

`--reference` also takes the path of a reference .json file, for tests with a hand-written reference.

## Contact runs

```
python -m benchmark.run_contacts --motion brick_agent/runs/A01-egg-to-pan/motion/after_task_02.npz --out benchmark/runs/A01/contacts --objects "Egg_1,Fridge_1,Fridge_1 door,Pan_22,StandardCounterHeightWidth"
python -m benchmark.run_contacts --motion brick_agent/runs/M03-egg-to-pan/motion.npz --out benchmark/runs/M03/contacts --objects "Egg_1,Fridge_1,Fridge_1 door,Pan_22,StandardCounterHeightWidth"
```

Measure only the task's objects (`--objects`): the score ignores all others anyway.
Speed (laptop): A01 (231 frames) 2 s and M03 (866 frames) 24 s, plus about 20-40 s to load the body
model. Pictures for one inspected moment: about 3-5 s.

## Copied code (`kitchen/`)

Copied from `brick_agent/` at commit 9a4d20d (2026-12-03) so the benchmark stands on its own:
`quat.py`, `glb.py`, `ithor_scene.py`, `articulation.py`, `soma_skeleton.py`, `soma_body.py`
(unchanged apart from import paths); `world.py` (the kitchen with the fridge door on its hinge, which
objects can be picked up, the summary, and a reader for the pipeline's motion files: trimmed from
`agentenv/world.py`); `codex.py` (one fresh Codex agent with a JSON answer and optional images:
trimmed from `agentenv/harness.py`); `paths.py`. If the originals change, the copies do not follow.

## Tests

`python -m benchmark.tests.test_metric` (the score on made-up lists: partial order, holds and bumps, end state),
`python -m benchmark.tests.test_geometry` (our search against trimesh and brute force; FCL against our search, 300 random placements)
and `python -m benchmark.tests.test_events` (event logic on made-up distance tracks).
