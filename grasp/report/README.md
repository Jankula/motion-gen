# How good is ContactOpt at fixing hand grasps? Experiment report

*Last updated: 2026-11-26*

## What this is about

For animating people who handle objects, we need hands that hold objects convincingly. A program or an agent can propose roughly where the hand goes, but rough hands hover in the air or cut into the object. **ContactOpt** (Grady et al., CVPR 2021) is a published method that takes a 3D hand (MANO) and a 3D object and moves the hand so that it touches the object the way a real hand would. A neural network predicts where contact should be, and an optimiser moves the hand until the contact is there.

The question of this report is: **how good is ContactOpt, and is it useful for our pipeline?** We test it on the authors' own data, where the true hand is known, and on grasps we propose ourselves for three objects it has never seen.

## How to read this report

1. **This page** gives the overview and the main findings.
2. **[What ContactOpt is, and how we run it](01-contactopt-and-setup.md)** explains the paper in plain words. It also explains which libraries we had to replace to run it on this laptop, and how we checked the replacements.
3. **[How grasps are measured](02-measurements.md)** explains every measurement.
4. **One page per experiment** in [`experiments/`](experiments/).

**One name for everything.** Each experiment has an ID such as `G02-contactopt-own-grasps`. It is the name of its report page (`report/experiments/<ID>.md`) and its folder (`runs/<ID>/`, with pictures and videos in `runs/<ID>/videos/`).

## Experiments

| ID | Date | What | Result | Report | Main picture |
|---|---|---|---|---|---|
| G01 | 2026-11-26 | The authors' script, unchanged, on their 10 HO-3D demo grasps (hand estimated from an image, true hand known); 3 seeds | Joint error 72.8 → 54.8 mm (paper on its full test set: 57.7 → 48.1); overlap 43.9 → 9.6 cm³; coverage 4.4 → 14.7 %, as in the paper. Our port reproduces the method. Worse in 3–4 of 10 grasps (wrong grip chosen) | [G01](experiments/G01-contactopt-ho3d-demo.md) | [before / after / truth](../runs/G01-contactopt-ho3d-demo/videos/before_after_gt.png) |
| G02 | 2026-11-26 | Our own rough grasp proposals for a mug, a drill and a softball (YCB scans); 3 seeds, without restarts, and starts moved by up to 4 cm / 30° | 45 of 45 results touch with 4–5 fingers and pass a force-closure test, but fingers end 5–17 mm inside the object, pass through the mug's thin wall every time, and the hand moves 2.5–5.5 cm | [G02](experiments/G02-contactopt-own-grasps.md) | [before / after](../runs/G02-contactopt-own-grasps/videos/all_before_after.png) |

## Main findings

![Our proposals (rows 1), ContactOpt's results (rows 2) and the predicted contact (rows 3) for the mug, drill and softball](../runs/G02-contactopt-own-grasps/videos/all_before_after.png)

**1. It runs on the laptop, and our port behaves like the original.** ContactOpt's code is used unchanged. Four libraries that cannot be installed on Windows with Python 3.12 were replaced by our own small versions. Their parts were checked against the original values where possible, and the end result on the authors' demo data matches the paper (G01).

**2. It reliably makes a hand touch an object.** From rough or deliberately moved starts, the result has 4–5 fingers on the object and passes a force-closure test (a standard check that the contacts could resist any push). This held in all 45 of our runs, including a hand that started hovering above a ball without any contact.

**3. It does not make a grasp physically correct.**

| Problem | Where seen |
|---|---|
| Fingers end several mm inside the object (deepest point ≈ 8 mm on the authors' data, 5–17 mm on ours; the method allows 2 mm on purpose) | G01, G02 |
| Fingers pass through thin walls: its penetration check looks only at the nearest surface point | G02 mug, 15 of 15 results |
| It always closes the whole hand (4–5 fingers), also when the true grasp uses only 1–2 | G01, G02 |
| It moves the hand a lot (wrist 2.5–5.5 cm, palm 5–25°) and results differ between random seeds (up to 6 cm on the drill) | G02 |
| When the start is far off, it often settles on a different grip than the true one, and it can move an already-good hand away | G01 |
| Its network predicts contact poorly on an object unlike its 25 training objects (the drill) | G02 |

**4. Speed.** About 55 s per grasp on the laptop CPU with the authors' 8 restarts, or about 15 s with a single run, which gave equally good results on our grasps. The paper reports 62 ms per grasp on a GPU.

## What this means for our pipeline

ContactOpt is useful as a **"bring the hand into contact"** step after a rough grasp proposal: it fixes hovering fingers and gross penetration reliably. It should not be the last step:

- A **penetration clean-up** with an exact inside/outside test, or a short physics simulation, is needed after it. That is essential for thin objects such as cups and bowls.
- If the proposed **grasp type** matters (a light pinch, a handle grip), the proposer has to keep control over it. ContactOpt turns everything into a full-hand grip, and it may move the hand several centimetres.
- On a GPU (the Cremers lab machines) it would take well under a second per grasp, which would make it practical inside an agent loop.

## Open points

- The results were judged from still pictures and three optimisation videos. They have not yet been viewed systematically as videos.
- G01 uses only the 10 demo grasps; the full HO-3D test (6 GB) was not downloaded.
- We used the authors' default settings, without tuning them.
