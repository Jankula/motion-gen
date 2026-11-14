# M00: MotionBricks on a laptop CPU, starting from one pose

> **Summary.** MotionBricks is NVIDIA's network that fills in human motion between poses. Its official code needs a recent NVIDIA graphics card, which this laptop does not have. We rewrote the steps around the network in plain Python and run the network itself with ONNX Runtime on the processor. **It works and is fast:** one generation (up to 1.9 s of motion) takes **0.18 s**, and an 8 m walk through four waypoints took **1.1 s** to compute. Tests on six real motion recordings show that our version feeds the network correctly: the network's raw output lands within 1.4–3 cm of the poses we give it, and it reproduces real walking, jogging, crouching and sitting down within 1.4–4.4 cm on average. Starting from **one** pose works, but only when the person really is standing still. Two problems for later milestones: a single target more than about 1.5 m away gives lunges and sliding feet, so long walks need a chain of moving targets; and MotionBricks' feet slide about 3.5 times more than real feet, which needs a foot-locking step.

| | |
|---|---|
| **Experiment ID** | `M00-motionbricks-cpu` (the same name is used for the folder and the videos) |
| **Date** | 2026-11-14 |
| **Question** | Can MotionBricks run on this laptop, correctly, and can a motion start from one pose instead of four? |
| **Agent** | none: this experiment tests the motion engine that the agents will use later |
| **Machine** | Intel Core i5-8250U (4 cores), 8 GB RAM, GeForce MX130 (not used) |
| **Result** | 7 of 7 checks pass; 0.18 s per generation on the processor; one start pose is fine from standing; feet slide (to be fixed in M02) |
| **Folder** | [`runs/M00-motionbricks-cpu/`](../../runs/M00-motionbricks-cpu/) |
| **Main video** | [`runs/M00-motionbricks-cpu/videos/D2_continuous.mp4`](../../runs/M00-motionbricks-cpu/videos/D2_continuous.mp4) |
| **Code** | [`brickenv/motionbricks_cpu.py`](../../brickenv/motionbricks_cpu.py) (the engine), [`brickenv/m00_motionbricks_cpu.py`](../../brickenv/m00_motionbricks_cpu.py) (this experiment) |

## 1. Why this experiment

Our plan uses MotionBricks to produce the body motion between the key poses that the agents choose (see the [report overview](../README.md)). Before building anything on it, three questions had to be answered:

1. **Does it run here?** NVIDIA's code converts the network for TensorRT, NVIDIA's inference library, which needs a recent NVIDIA card. The MX130 in this laptop is a 2017 chip with a 2019 driver (version 399.07). MotionBricks was tested with TensorRT 10.8, which needs a far newer driver, and we did not try to make it work. The network is also shipped as an **ONNX file**, a standard format for trained networks that any computer can run.
2. **Is our version correct?** Running the network is the easy part. Before the network, the poses have to be turned into exactly the numbers it was trained on; after it, its output has to be turned back into poses. NVIDIA wrote these steps for the graphics card. We rewrote them, about 300 lines, and a small mistake there would give bad motion without any error message.
3. **Does one start pose suffice?** MotionBricks always reads the last **four** poses of the person (0.1 s of motion) to know how they are moving. Our agents will produce one pose per step. NVIDIA's own runtime starts by repeating one pose four times, as if the person had been standing still. We checked when that is acceptable.

## 2. What was done

We read NVIDIA's engine code and rewrote each step one to one in numpy:

| Step | What it does |
|---|---|
| Encode | puts the 4 recent poses and 1–4 target poses in the world, turns and moves them so the last recent pose stands at the origin facing +X (the **alignment**), and writes hip position, heading, speed, 29 joint positions and 30 joint rotations per pose |
| Network | runs `mmm_v6_soma_fp32.onnx` (758 MB, already on disk) with ONNX Runtime on the processor |
| Decode | drops 3 frames at each end, rebuilds every joint's rotation from the network output, undoes the alignment |
| Endpoint correction | spreads small corrections over the motion, so it starts exactly at the last recent pose and ends exactly at the target |

Poses come from the 38 motion recordings that ship with MotionBricks (walking, jogging, crouching, idle standing, sitting down, avoiding an obstacle, and others), on the 77-joint SOMA skeleton. The network moves 30 of these joints; fingers and face keep their pose (fingers will come from the grasp models later).

Then we ran six tests, all in one script that also checks its own pass criteria.

## 3. Results

### A. Filling in real recordings

From a recording we take 4 real poses and the real poses 1.37 s later, let MotionBricks generate the motion in between, and compare it with what the actor really did. We also switch the endpoint correction off once: then the network's own first frame should land near the pose we gave it. That only happens if the network "understands" our input, so it is a direct test of our encoding.

| Recording | Hips travel | Network's own gap at start / end | Distance from the real motion | Same for plain interpolation |
|---|---|---|---|---|
| walk | 2.04 m | 1.66 / 2.49 cm | **1.77 cm** | 11.46 cm |
| jog | 2.58 m | 1.86 / 1.77 cm | **2.66 cm** | 10.16 cm |
| crouch walk | 1.83 m | 1.93 / 3.05 cm | **3.20 cm** | 9.50 cm |
| idle standing | 0.00 m | 1.36 / 1.46 cm | 1.44 cm | 0.40 cm |
| sit down on a chair | 0.26 m | 1.62 / 2.34 cm | **4.01 cm** | 8.97 cm |
| bend down under an obstacle | 0.83 m | 1.88 / 2.90 cm | **4.40 cm** | 12.14 cm |

Distances are averaged over the 30 joints and all frames. "Plain interpolation" blends straight from the start pose to the target pose; it is a baseline that knows nothing about how people move. MotionBricks is 3 to 5 times closer to the real motion, except for idle standing, where the actor hardly moves and straight blending is naturally almost exact. With endpoint correction on, the start and end match to well under 1 mm.

### B and E. Would the tests catch a mistake?

A test is only useful if a broken version fails it. We introduced realistic bugs on purpose:

| Version | Network's own gap at the start |
|---|---|
| correct | 1.66 cm |
| left and right joints swapped | 30.61 cm |
| the two halves of each rotation in the wrong order | 17.83 cm |

One bug cannot be seen this way: leaving out the alignment step. The network tolerates it (gap 1.53 cm), so we tested it differently. If we turn the whole input by 120° and move it 3.4 m, the output must turn and move in exactly the same way. With our version the difference is **0.000 cm**; without the alignment step it is up to 9.86 cm.

### C. One start pose instead of four

| Situation | Four real poses | One pose repeated four times |
|---|---|---|
| person standing still (idle) | 1.44 cm | **1.43 cm** |
| person in the middle of walking | 1.77 cm | **18.31 cm** |

Distances from the real motion, as in test A. Repeating one pose tells the network "this person was standing still". When that is true, it makes no difference. When the person was actually walking, the network is misled and the motion goes wrong. **Consequence for our pipeline:** only the very first pose of a task is repeated, and the person must be standing still in it. Every later generation reads the last four poses that were really generated, never a single agent pose.

### D. Walking through four waypoints from a standing start

The person starts standing at the origin and walks a loop through four waypoints, 8.2 m in total, ending back at the start.

![Continuous walk through the waypoints, seen from above (top) and from the side (bottom)](../../runs/M00-motionbricks-cpu/videos/D2_continuous_sheet.png)

- **D1, stop at every waypoint:** one target pose per waypoint, each about 2 m away.
- **D2, walk through:** walking poses placed every 1.3 m along the path as moving targets. The person moves on 10 frames before reaching each one, and stops only at the end. This is how NVIDIA's own demo steers walking.

| | D1 stop-and-go | D2 walk through | Real walking (reference) | MotionBricks filling in real walking |
|---|---|---|---|---|
| Computing time | 0.69 s (4 generations) | **1.05 s** (6 generations) | | |
| Length of motion | 5.2 s | 7.9 s | | |
| Hips reach the waypoints | exactly (0.0 cm) | final stop exactly | | |
| Fastest hips speed | 4.31 m/s ❌ | 2.23 m/s | | |
| Planted foot speed, median | 14.2 cm/s ❌ | 11.9 cm/s ❌ | 1.7 cm/s | 5.9 cm/s |
| Lowest toe joint above the floor | −3.6 cm ❌ (toe in the floor) | 0.5 cm | 1.2 cm | 1.1 cm |

"Planted foot speed" is how fast a heel or toe moves along the floor while MotionBricks says it is on the floor. For a real foot this is nearly zero. The reference values come from four stretches of the real walking recording, using the contacts MotionBricks predicts for them.

### What we see in the images

Judged from the contact sheets, not yet from watching the videos.

- **D2** reads as a person walking a loop, turning at the corners and coming to a stop facing the right way. At 6.73 s the stride is very long, close to a lunge.
- **D1** does not look right. At 0.73 s a foot is lifted at an odd angle, and at 1.50 s the person lunges with legs spread wide and the body leaning. Each target was about 2 m away. That is more than one generation (at most 1.9 s) can comfortably cover from a standstill, and the endpoint correction then pulls the body the rest of the way.

## 4. Problems and limitations

- **Feet slide.** Even when it fills in real walking, MotionBricks' planted feet move about 6 cm/s, against under 2 cm/s for a real foot, and our routes reach 12–14 cm/s. NVIDIA's runtime has no step that pins planted feet, so this comes from the model. We will add foot locking (pinning a planted foot and bending the leg to keep it there) in M02.
- **Targets must not be too far apart.** One target pose more than about 1.5 m away from a standing start gives lunges, toes in the floor and hip speeds over 4 m/s. Walking to a place has to be a chain of moving targets, as in D2, planned by code and not by an agent.
- **Not compared with NVIDIA's own engine.** We could not run the official graphics-card version here, so we checked our version against real recordings and against its own consistency, not against NVIDIA's output frame by frame. This can be done on the Cremers lab machines if needed.
- **One clip skeleton.** The 38 recordings differ in bone lengths by at most 4.6 mm. We use the skeleton of the walking recording. NVIDIA's code reads its skeleton from a file format (USD) we did not install; it should be the same SOMA skeleton, but we have not confirmed this.
- **Stick figures only.** The body is drawn as lines. The SOMA-X surface comes in M01.

## 5. Conclusion and next step

MotionBricks runs on this laptop at about 0.2 s per generation, far from being a bottleneck: a one-minute task needs roughly 40–80 generations, so about 10–15 s. Our rewrite is verified against real recordings and catches realistic bugs. **A task starts from one standing pose; after that, the engine always continues from real generated motion.** Walking must be steered with moving targets every 1–1.5 m, and the feet need locking.

Next: **M01**, the SOMA-X body in the iTHOR kitchen FloorPlan1, rendered, and **M02**, walking across the kitchen around furniture, with foot locking.

## Files in the experiment folder

| File | Content |
|---|---|
| `metrics.json` | every number on this page, and the pass/fail checks |
| `run_log.txt` | the printed output of the run |
| `motion_stop_and_go.npz`, `motion_continuous.npz` | the D1 and D2 motions: local joint positions and rotations (77 joints) and foot contacts per frame |
| `videos/` | `D1_stop_and_go.mp4`, `D2_continuous.mp4` and their contact sheets (kept locally, re-create with the command below) |

Re-run everything (about 5 minutes, of which most is drawing the videos), from `brick_agent/`:

```powershell
..\walking\.venv\Scripts\python -m brickenv.m00_motionbricks_cpu
```
