# G02: ContactOpt on our own grasp proposals for three new objects

> **Summary.** We proposed one coarse grasp each for three scanned objects ContactOpt has never seen: a mug, a cordless drill and a softball. Each was given by hand: palm position, palm direction, finger direction and how far the fingers curl. ContactOpt then refined them with the authors' default settings.
>
> **What works.** In every one of 45 refinements (3 objects × 3 random seeds, the same without restarts, and 27 deliberately moved and turned starts), the result has 4–5 fingers on the object and passes a force-closure test. That includes a hand that started 1–4 cm away from the ball without touching it. The results hold up when the start is moved by up to 4 cm and turned by up to 30°.
>
> **What does not work.**
> - **Fingers end up inside the object.** The deepest point is 5–17 mm and the overlap is 7–60 cm³. That is about what the paper itself reports (12.8 cm³ on its Perturbed ContactPose test), but it is clearly visible.
> - **Fingers pass through the mug's 3 mm wall** in all 15 mug results. ContactOpt's penetration check cannot see through thin walls.
> - **The hand moves a lot.** Even from a good proposal, the wrist moves 2.5–5.5 cm and the palm turns 5–25°.
> - **Results are not repeatable.** Different random seeds give different grasps, up to 6 cm apart on the drill.
> - **The network's object contact is nearly useless on the drill**, which is unlike anything in its training data.
>
> It took about 55 s per grasp on this laptop's CPU, or about 15 s without the 8 restarts (which made no clear difference here).

| | |
|---|---|
| **Experiment ID** | `G02-contactopt-own-grasps` |
| **Date** | 2026-11-26 |
| **Method** | ContactOpt, pretrained network, settings of the authors' `run_user_demo.py` (8 restarts × 250 steps) |
| **Objects** | YCB `025_mug`, `035_power_drill`, `054_softball` (scanned meshes, 8,200 points each) |
| **Folder** | [`runs/G02-contactopt-own-grasps/`](../../runs/G02-contactopt-own-grasps/) |
| **Pictures and videos** | [`videos/`](../../runs/G02-contactopt-own-grasps/videos/): `<object>_before_after.png`, `<object>_optimisation.mp4`, `<object>_perturbations.png`, `mug_after_xray.png` |

## 1. Why this experiment

[G01](G01-contactopt-ho3d-demo.md) tests ContactOpt on the authors' own data: the objects are from a known dataset and the hands come from an image-based estimator. Our use case is different. A grasp is **proposed** by us or by a program (later, possibly an agent), roughly in the right place, for **any object**. Can ContactOpt turn such a rough proposal into a grasp that touches the object properly and does not go into it?

There is no true grasp to compare with here. Results are therefore judged by physical measurements ([how they are measured](../02-measurements.md)) and from pictures. All pictures are stills or videos rendered by us; judgements from stills are marked as such.

## 2. The objects and the proposals

The objects are scans from the YCB object set, which robotics and hand-object research use widely (HO-3D, the data of G01, uses YCB objects too). We chose:

| Object | Size | Why |
|---|---|---|
| Mug (`025_mug`) | 12 × 9 × 8 cm, wall about 3 mm | ContactOpt's training data contains a (different) mug |
| Cordless drill (`035_power_drill`) | 18 × 19 × 6 cm, handle about 4.5 × 3.3 cm | a complicated shape unlike anything in the training data |
| Softball (`054_softball`) | 9.5 cm diameter | a simple shape that is also not in the training data |

**How a proposal is made** ([`propose_grasps.py`](../../propose_grasps.py)). We give five things per grasp:

- where the palm should touch the object;
- which way the palm faces;
- which way the fingers point;
- how much the four fingers curl (one angle for all of them, shared out over the three finger joints);
- how much the thumb turns towards the palm.

The hand is placed 4 mm away from the surface at the palm. Nothing is fitted to the object's shape, so fingers can hover or cut into the object. That is intended: the proposal is rough on purpose. ContactOpt only accepts hand poses in its 15-number compressed format (MANO PCA), so we converted ours with the authors' own function (`fit_pca_to_axang`). MANO's own axes were measured first (fingers point along −x, the palm faces −y, the thumb side is +z, and fingers curl about +z).

| Grasp | Description | Fingers touching | Deepest point inside | Note |
|---|---|---|---|---|
| mug | wrap around the body, palm on one side, thumb up, handle facing away | 1 (pinky) + palm | 1.2 mm | other fingertips 4–28 mm from the surface |
| drill | power grip on the handle, palm on its back, fingers round the front, thumb towards the motor | 2 (pinky, thumb) + palm | 14 mm | index and middle finger 11–19 mm away |
| softball | from above, palm on top, fingers down the sides | none | – | the whole hand hovers 4–40 mm above the ball |

## 3. What was run

| Part | What | Grasps | Time on this laptop |
|---|---|---|---|
| A | the 3 proposals as designed, with random seeds 0, 1 and 2 (ContactOpt is random: the network sees a randomly rotated copy, and the 8 restarts start from randomly jittered copies) | 9 | 2.7 min per seed for all 3 grasps (≈ 55 s per grasp) |
| A without restarts | the same, but 1 run of 250 steps from the proposal itself instead of 8 jittered restarts | 9 | 43 s per seed for all 3 grasps (≈ 15 s per grasp) |
| B | each proposal moved by 1, 2 or 4 cm in a random direction and turned by 10°, 20° or 30° about a random axis through the palm, 3 random draws per level | 27 | 19 min for all 27 |

## 4. Results

### 4.1 The three proposals (part A)

![Mug, drill and softball: our proposal, ContactOpt's result, and the contact the network predicted](../../runs/G02-contactopt-own-grasps/videos/all_before_after.png)

*Per object, three rows: our proposal, ContactOpt's result (seed 0), and the contact the network predicted, drawn on the proposal (bright = contact). Videos of the optimisation: [mug](../../runs/G02-contactopt-own-grasps/videos/mug_optimisation.mp4), [drill](../../runs/G02-contactopt-own-grasps/videos/drill_optimisation.mp4), [softball](../../runs/G02-contactopt-own-grasps/videos/softball_optimisation.mp4).*

| Grasp | Seed | Stage | Fingers touching | Deepest (mm) | Points > 2 mm inside | Overlap (cm³) | Coverage (%) | Force closure (ε) |
|---|---|---|---|---|---|---|---|---|
| mug | – | proposal | 1 | 1.2 | 0 | 0.2 | 2.7 | yes (0.03) |
| mug | 0 | after | 5 | 9.1 | 31 | 11.9 | 22.1 | yes (0.24) |
| mug | 1 | after | 5 | 9.2 | 42 | 12.7 | 23.3 | yes (0.24) |
| mug | 2 | after | 5 | 8.5 | 55 | 14.2 | 22.6 | yes (0.27) |
| drill | – | proposal | 2 | 14.4 | 72 | 21.8 | 4.2 | yes (0.10) |
| drill | 0 | after | 5 | 12.1 | 116 | 18.5 | 14.7 | yes (0.12) |
| drill | 1 | after | 5 | 17.5 | 100 | 59.5 | 18.4 | yes (0.13) |
| drill | 2 | after | 5 | 7.2 | 55 | 6.6 | 15.8 | yes (0.11) |
| softball | – | proposal | 0 | 0 | 0 | 0 | 0 | no (0) |
| softball | 0 | after | 5 | 7.9 | 98 | 14.1 | 20.2 | yes (0.17) |
| softball | 1 | after | 5 | 6.2 | 62 | 6.7 | 14.8 | yes (0.06) |
| softball | 2 | after | 5 | 6.5 | 100 | 15.5 | 18.9 | yes (0.15) |

"Deepest" values above about 5 mm come from our fast depth measure and can be off by a few mm ([measurements](../02-measurements.md)).

**Per object (judged from the still pictures and the three videos):**

- **Softball: the clearest success.** The hand hovered over the ball. Afterwards all five fingers wrap down the sides and the palm rests on top, which looks like a natural grasp from above. The fingertips are 4–8 mm inside the ball's surface: a real ball does not squash like that, but at a normal viewing distance it reads as a firm hold.
- **Mug: looks like a grasp, but is physically wrong.** The hand slides about 3 cm up, the thumb hooks over the rim, and the fingers wrap the body. In the normal views this looks plausible. With the mug made see-through ([`mug_after_xray.png`](../../runs/G02-contactopt-own-grasps/videos/mug_after_xray.png)) and measured ([`checks/mug_wall.py`](../../checks/mug_wall.py)), **1–3 finger bones go straight through the wall into the cup**, below the rim, in all 3 seeds. Section 5 explains why.
- **Drill: unclear.** All five fingers end up on the handle, but the hand stays as deep in the handle as in our proposal (7–17 mm). The result also differs strongly between seeds, with overlap from 6.6 to 59.5 cm³. The network's predicted contact (third row of the drill picture) is **bright on almost the whole drill**: the handle, the motor housing and the battery. Its prediction for the hand marks only the fingertips. So on this object the network gives almost no guidance about where the hand should be. This matches the paper's warning that object contact transfers badly to new objects.

**How much the hand moves.** Even though the proposals were roughly right, ContactOpt moves the whole hand a lot:

| | Wrist moved | Palm turned | Fingertips moved relative to the palm (closing) |
|---|---|---|---|
| with 8 restarts (9 results) | 25–56 mm | 4–25° | 10–22 mm |
| without restarts (9 results) | 21–49 mm | 5–24° | 9–20 mm |

So the large movement is not caused by the jittered restarts. The optimiser itself pulls the hand several centimetres to where the predicted contact is.

**Seeds give different grasps.** The mean distance between the joints of results from different seeds is 6–13 mm for the mug, 9–31 mm for the softball and **23–64 mm for the drill**. For the drill, the result therefore depends a lot on chance.

**Without restarts** ([`tables_norestart.md`](../../runs/G02-contactopt-own-grasps/tables_norestart.md)): all 9 results again have 5 fingers on the object and force closure. They are about as deep (5–16 mm) and overlap about as much (9–18 cm³). Each result is 3–63 mm from the result with restarts and the same seed. For our proposals the 8 restarts make no clear difference, and leaving them out makes ContactOpt about 4 times faster.

### 4.2 Starting further away (part B)

Pictures: [mug](../../runs/G02-contactopt-own-grasps/videos/mug_perturbations.png), [drill](../../runs/G02-contactopt-own-grasps/videos/drill_perturbations.png), [softball](../../runs/G02-contactopt-own-grasps/videos/softball_perturbations.png). The full table is in [`tables.md`](../../runs/G02-contactopt-own-grasps/tables.md).

| Start moved / turned | Start: mean joint distance from the proposal | Result: mean joint distance from the result of the unmoved proposal | Fingers touching after | Force closure after | Deepest after | Overlap after |
|---|---|---|---|---|---|---|
| 1 cm / 10° | 12 mm | 33 mm (14–67) | 4.8 of 5 | 9 of 9 | 7.7 mm | 9.5 cm³ |
| 2 cm / 20° | 25 mm | 32 mm (14–54) | 4.9 of 5 | 9 of 9 | 9.4 mm | 10.0 cm³ |
| 4 cm / 30° | 40 mm | 36 mm (18–71) | 4.8 of 5 | 9 of 9 | 8.7 mm | 13.3 cm³ |

*Means over the 9 grasps per level (3 objects × 3 random draws); ranges in brackets.*

- **The physical quality does not depend on how far off the start is**, up to 4 cm and 30°. Every one of the 27 results touches with 4–5 fingers and passes the force-closure test. Depth and overlap grow only a little at 4 cm.
- **The results do not return to one grasp.** They land about 3 cm from the result of the unmoved proposal, whatever the size of the start error. For comparison, the unmoved proposal with different seeds varies by 0.6–6 cm. ContactOpt finds *a* nearby grasp with plenty of contact. It does not find *the* grasp that was intended.
- On the mug, all 9 moved starts again end with finger bones through the wall.

## 5. Problems

1. **Fingers pass through thin walls (mug).** ContactOpt's penalty for going inside looks only at the object point nearest to each hand point, and checks which side of that point's surface the hand point is on. Once a finger is past the middle of a 3 mm wall, the nearest point is on the *inner* wall, whose surface faces into the cup, so the finger counts as outside and is not penalised. The authors know thin objects are a problem: their code has a hard-coded list of five thin training objects, recognised by their exact number of points. For those it lowers the allowed penetration to 0, which does not stop a finger crossing the wall. A new object is never on that list. Any cup, bowl, box with thin walls or handle loop is at risk.
2. **Fingers go 5–17 mm into the object.** The method allows 2 mm on purpose (soft finger pads). It treats missing contact as 3 times worse than extra contact, and the penalty for deeper penetration does not stop all of it. The paper's own numbers show the same tendency: on Perturbed ContactPose the overlap after ContactOpt is 12.8 cm³, more than before (8.5 cm³). On the authors' HO-3D demo data we also measured 7.5 mm deepest penetration after ContactOpt ([G01](G01-contactopt-ho3d-demo.md)).
3. **The network's object contact does not transfer to an unusual object (drill).** It marks almost the whole drill as contact, so the optimiser has little to go on, and the results vary strongly between seeds.
4. **The method always produces a full-hand grasp.** All 45 results have 4–5 fingers on the object. That suits a power grasp, but it means ContactOpt is not suited to light or precision grasps (two or three fingertips), and it does not respect the grasp type that was proposed.

## 6. Conclusion

As a **"make it touch" step**, ContactOpt works reliably. From rough proposals, or from proposals moved by up to 4 cm, it always produces a hand with 4–5 fingers on the object that passes a force-closure test, in about 15–55 s per grasp on a laptop CPU.

As a **"make it physically correct" step**, it is not enough on its own. Fingers end up 5–17 mm inside the object, they pass through thin walls, and the hand moves several centimetres away from what was proposed, differently on each run.

For our pipeline this suggests using ContactOpt as one stage among others. It could produce contact, followed by a step that removes penetration with an exact inside/outside test (signed distance), or a short physics simulation. If the proposed grasp type matters, the proposer has to keep control over it, for example by limiting how far the hand may move.

**Open points.** Physical correctness was measured, but no one has yet judged the results by eye in the videos (we looked at stills and checked three videos). We used one proposal per object. The settings were the authors' defaults; we did not tune them.
