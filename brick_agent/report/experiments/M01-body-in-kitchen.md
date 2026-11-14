# M01: The SOMA-X body in the iTHOR kitchen

> **Summary.** We loaded the iTHOR kitchen FloorPlan1 (3.5 MB) and NVIDIA's SOMA-X body model, put a person at four working spots (fridge, stove, pan, island) and rendered them. The kitchen has realistic sizes: counter at 0.90 m, fridge 1.96 m, room 2.5 m high. A scene summary written for the agents correctly finds where the task objects are: the egg inside the fridge behind its door, the pan on the counter, the plate inside an upper cabinet behind a named door. **SOMA-X and MotionBricks turn out to share the same skeleton**: MotionBricks' poses move the SOMA-X body directly, and after fitting SOMA-X's bone lengths, its joints lie within 0.75 cm (median) of MotionBricks' skeleton. Rendering is cheap: 0.08 s per video frame. The important finding for later steps: **standing upright, the person cannot reach the egg or the bowl, even right in front of the furniture.** Key poses will need bending and a standing spot chosen from where the object is.

| | |
|---|---|
| **Experiment ID** | `M01-body-in-kitchen` (the same name is used for the folder and the videos) |
| **Date** | 2026-11-14 |
| **Question** | Do the kitchen, the body and our renderer work together on this laptop, at the right scale? What does an agent need to know about the kitchen? |
| **Agent** | none: this experiment prepares the scene, body and renderer that the agents will use |
| **Result** | 6 of 6 checks pass; 41 s for the whole run; body fitted to 0.75 cm; egg and bowl out of reach upright |
| **Folder** | [`runs/M01-body-in-kitchen/`](../../runs/M01-body-in-kitchen/) |
| **Main image** | [`runs/M01-body-in-kitchen/videos/four_spots_corner_door.png`](../../runs/M01-body-in-kitchen/videos/four_spots_corner_door.png) |
| **Code** | [`brickenv/ithor_scene.py`](../../brickenv/ithor_scene.py) (kitchen and summary), [`brickenv/soma_body.py`](../../brickenv/soma_body.py) (body), [`brickenv/render_scene.py`](../../brickenv/render_scene.py) (renderer), [`brickenv/m01_body_in_kitchen.py`](../../brickenv/m01_body_in_kitchen.py) (this experiment) |

## 1. Why this experiment

[M00](M00-motionbricks-cpu.md) showed that MotionBricks runs here and produces good motion, drawn as stick figures. Before the person can do anything in the kitchen, four things had to work together:

1. the **kitchen**, read from the iTHOR files and at the right scale;
2. a **description of the kitchen** that the agents can read: which objects are there, where, and what holds them;
3. the **body surface** from SOMA-X, moved by MotionBricks' poses;
4. a **renderer** light enough for this laptop.

## 2. What was done

**The kitchen.** FloorPlan1 from the Habitat version of iTHOR ([`hssd/ai2thor-hab`](https://huggingface.co/datasets/hssd/ai2thor-hab)): a room shell (floor, walls, backsplash, ceiling) and 85 objects, each a fixed 3D mesh placed in the room. We wrote a small reader for the compressed files; textures are not used.

**The scene summary for the agents** ([`scene_summary.json`](../../runs/M01-body-in-kitchen/scene_summary.json)). For every object: its id, its type, centre, size, and what holds it, worked out from the geometry:

- **on**: the object whose surface is directly under it;
- **inside**: the object whose geometry also closes over it (fridge, cabinet, shelf);
- **behind**: what has to be opened first. In iTHOR, cabinet doors and drawer fronts are separate objects (`Cabinet_…`, `Drawer_…`); for the fridge, microwave and dishwasher it is the appliance's own door.

A first version that compared bounding boxes was wrong: the counter and the upper cabinets are each one L-shaped mesh whose box covers half the kitchen, so the stove came out "inside the upper cabinets". The final version looks at the actual surfaces above and below each object.

**The body.** SOMA-X is NVIDIA's body model. We installed NVIDIA's package (`py-soma-x`) and downloaded only its SOMA files (56 MB), not its other body models.

**The renderer.** Built on pyvista, like the renderer of the walking experiments: flat colours per object type, task objects in orange with labels, a top view without the ceiling and the upper cabinets.

## 3. Results

### The kitchen and the summary

| | Value |
|---|---|
| Room | 4.8 m × 5.4 m, 2.5 m high |
| Counter top | 0.90 m |
| Island top | 1.10 m (bar height) |
| Fridge | 1.96 m high, 0.72 m wide |
| Door | 2.0 m |
| Loading the kitchen | 0.2 s (1.5 s the first time) |

What the summary says about the objects of the egg task:

| Object | Centre (x, height, z) in m | What holds it |
|---|---|---|
| `Egg_1` | 2.04, 0.81, 1.24 | inside `Fridge_1`, behind the fridge door |
| `Pan_22` | −0.72, 0.92, −2.49 | on the counter, left of the stove |
| `Stove` and its 4 burners and 4 knobs | 0.25, 0.47, −2.43 | (furniture) |
| `Plate_1` | −0.96, 1.66, −2.61 | inside the upper cabinets, behind door `Cabinet_b69a8cbf` |
| `Spatula_1` | −0.41, 0.91, −2.41 | on the counter |

![Four people at the four working spots, seen from the corner by the door](../../runs/M01-body-in-kitchen/videos/four_spots_corner_door.png)

### SOMA-X and MotionBricks share one skeleton

SOMA-X's 77 joints have exactly the names and order of MotionBricks' skeleton. We tested whether the rotations also mean the same thing. We posed SOMA-X with a walking frame from a MotionBricks recording, using SOMA-X's "absolute pose" mode (plain local joint rotations), and compared the direction of every bone. They agree to a median of 0.01° over 70 bones. The largest differences are in short bones whose direction depends on body proportions, not on how rotations are defined: from the wrist to the base of the pinky (9.8°) and thumb (5.9°), and from the hips to the legs (4.9°, hip width). So MotionBricks' output moves the SOMA-X body without any conversion.

Only the bone lengths differ: SOMA-X's average body is smaller than the actor of MotionBricks' recordings (legs 0.80 m against 0.86 m). Placed at the actor's hip height, the feet would float 5–6 cm above the floor. We fitted one overall scale (for the torso) and SOMA-X's 60 limb and finger length scales:

| | Median joint difference from MotionBricks' skeleton | Largest |
|---|---|---|
| SOMA-X average body | 3.69 cm | 5.99 cm |
| After fitting (overall ×1.029, limbs ×0.89 to ×1.15) | **0.75 cm** | 1.85 cm (a toe tip) |

The fitted person is 1.75 m tall. Loading SOMA-X and fitting take 18 s once; after that, the body surface (4,505 points) for 30 frames takes 0.07 s.

### Standing at the working spots

The person stands in a pose from MotionBricks' idle recording, with the hips 0.4 m in front of the furniture, facing it. "Clearance" is the smallest distance between the body surface and any furniture.

| Spot | Clearance | Reach target | Shoulder to target | Arm, shoulder to fingertip | After stepping as close as possible (3 cm), upright |
|---|---|---|---|---|---|
| fridge | 22.0 cm | `Egg_1` | 0.95 m | 0.74 m | 0.81 m: **out of reach** |
| stove | 26.9 cm | a stove knob | 0.70 m | 0.73 m | 0.56 m: reachable |
| pan | 31.0 cm | `Pan_22` | 0.92 m | 0.74 m | 0.70 m: reachable |
| island | 22.6 cm | `Bowl_1` | 1.43 m | 0.74 m | 1.25 m: **out of reach** |

- **The egg** lies 0.38 m deep inside the fridge, at 0.81 m height. A person has to bend at the hips and knees to get it, as people do.
- **The bowl** stands on the far side of the 1.1 m wide island. The person has to walk around to the other side.

### Rendering

| | Time on this laptop |
|---|---|
| First still (the graphics start) | 4.3 s |
| Each further still | 0.8 s |
| Each video frame | **0.08 s** (12 frames per second, so 1 minute of motion renders in about 2.5 min) |

Images and video: [`four_spots_corner_door.png`](../../runs/M01-body-in-kitchen/videos/four_spots_corner_door.png), [`four_spots_corner_shelf.png`](../../runs/M01-body-in-kitchen/videos/four_spots_corner_shelf.png), [`four_spots_top.png`](../../runs/M01-body-in-kitchen/videos/four_spots_top.png), one close view per spot (`spot_*.png`), and [`looking_around_at_fridge.mp4`](../../runs/M01-body-in-kitchen/videos/looking_around_at_fridge.mp4) (4 s of a MotionBricks recording of a person looking around, at the fridge).

### What we see in the images

Judged from the stills. The people stand on the floor at a believable scale: their heads reach the bottom of the upper cabinets, and the counter is at hip height. Everyone faces the furniture they should face. The body is SOMA-X's neutral, unclothed body. In the top view the plate appears to lie on the counter; it is actually in the upper cabinet, which the top view leaves out on purpose.

## 4. Problems and limitations

- **Nothing in this kitchen moves yet.** Every object is one fixed mesh: the fridge door, cabinet doors, drawers and stove knobs cannot open or turn. The fridge's two doors are separate pieces inside its mesh, so we can cut them out and give them hinges; this is needed in M03.
- **Feet 1 cm in the floor.** In the idle pose the lowest point of the body is 1.0 cm below the floor (the soles of SOMA-X's mesh lie slightly lower than MotionBricks' ankle and toe joints). A fixed lift of the body will fix this.
- **The summary is only geometric.** It does not yet say which objects can be opened, switched on, or picked up. AI2-THOR knows this for each object type, and we can add it by type.
- **Scene-specific camera corners.** Two corners of FloorPlan1 are filled with upper cabinets, so the corner views are chosen by hand for this kitchen.
- **The clearance measure is one-sided.** It measures how close the body comes to the furniture surfaces, so it shows that the standing spots are free. It would not notice a body that is completely inside a closed piece of furniture. A proper interpenetration measure, as defined by DyCraft, comes with the motion in M02.

## 5. Conclusion and next step

The pieces fit together: the kitchen loads in a fraction of a second, the body follows MotionBricks' skeleton to within 0.75 cm without any conversion of poses, and rendering a minute of video takes minutes, not hours. The scene summary gives the agents what the prompt-enriching step needs: what is where and what has to be opened first.

Two lessons for the pipeline:

1. **A key pose is more than an arm.** To reach the egg, the person must bend. Key poses need the spine and legs, not only an arm reaching out.
2. **Where to stand depends on the object.** A fixed "in front of the furniture" spot fails for the bowl. The standing spot must be computed from the object's position and the free floor around it.

Next: **M02**, walking from the fridge to the stove around the island, with a path planned on the free floor, MotionBricks' moving targets, foot locking, and a check that the body never passes through furniture.

## Files in the experiment folder

| File | Content |
|---|---|
| `metrics.json` | every number on this page, and the pass/fail checks |
| `scene_summary.json` | the kitchen as the agents will see it: 85 objects with position, size, and on / inside / behind |
| `run_log.txt` | the printed output of the run |
| `videos/` | stills and one video (kept locally; re-create with the command below) |

Re-run everything (about 40 s), from `brick_agent/`:

```powershell
..\walking\.venv\Scripts\python -m brickenv.m01_body_in_kitchen
```
