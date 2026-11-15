# M02: Walking through the kitchen, around the furniture, with feet that stay put

> **Summary.** A person enters the iTHOR kitchen at the door, walks to the fridge, the stove and the end of the island, stopping at each, and returns to the door: 10.9 m and 19.5 s of motion, made in 4.3 s on this laptop. Code plans the path on the free floor and chooses where to stand in front of each object. MotionBricks walks the path, steered by a target that stays 1.4 m ahead of the person. **The first version, with targets fixed in advance, cut a corner and walked 12 cm deep into the island; steering from the person's actual position fixed this.** Foot locking then holds every planted foot still and on the floor. Planted feet slide **0.6 cm/s** (median) instead of 4.9 cm/s, less than in real recorded walking (1.7 cm/s). Measured as DyCraft measures films, **3.3% of frames have a penetration** (mostly a foot up to 1 cm into the floor) and **1.4% float**. DyCraft reports 13.0% and 2.7%, but over its own, very different films, so this is not yet a comparison. Turning on the spot before walking off was worse: slower, and the body passed into the island while turning beside it.

| | |
|---|---|
| **Experiment ID** | `M02-walk-kitchen` (the same name is used for the folder and the videos) |
| **Date** | 2026-11-15 |
| **Question** | Can MotionBricks walk a person through a furnished kitchen without touching the furniture, stopping at working spots, with feet that do not slide? |
| **Agent** | none: the route is fixed in code. Agents choose the route from M04 on |
| **Result** | 6 of 6 checks pass. 10.9 m route, 19.5 s of motion in 4.3 s. Sliding 0.6 cm/s, penetration 3.3% of frames, floating 1.4% |
| **Folder** | [`runs/M02-walk-kitchen/`](../../runs/M02-walk-kitchen/) |
| **Main video** | [`runs/M02-walk-kitchen/videos/walk_straight_off_corner.mp4`](../../runs/M02-walk-kitchen/videos/walk_straight_off_corner.mp4) |
| **Code** | [`brickenv/floor_plan.py`](../../brickenv/floor_plan.py) (free floor, paths, standing spots), [`brickenv/walk.py`](../../brickenv/walk.py) (steering MotionBricks), [`brickenv/foot_lock.py`](../../brickenv/foot_lock.py) (foot locking), [`brickenv/contact_checks.py`](../../brickenv/contact_checks.py) (penetration and floating), [`brickenv/m02_walk_kitchen.py`](../../brickenv/m02_walk_kitchen.py) (this experiment) |

## 1. Why this experiment

Every task in the kitchen starts with walking: to the fridge, to the stove, around the island. [M00](M00-motionbricks-cpu.md) showed that MotionBricks walks well in an empty space when it gets moving targets, but its feet slide (6 to 14 cm/s) and it knows nothing about furniture. [M01](M01-body-in-kitchen.md) put the body into the kitchen standing still. Here the person has to move through the kitchen. We need four things:

1. a **path** on the free floor, and a **standing spot** in front of each object;
2. a way to make MotionBricks **follow the path** without cutting into the furniture;
3. **foot locking**: planted feet stay still and touch the floor;
4. **measures** of penetration and floating, so we can compare with DyCraft later.

## 2. What was done

### The route

Door → fridge (for the egg) → stove → end of the island (for the bowl) → door. The person stops at each spot and stands for about 1.5 s; at the door the walk ends.

![The route seen from above: the person drawn once every second, the planned paths as coloured lines](../../runs/M02-walk-kitchen/videos/walk_straight_off_every_second_top.png)

### Free floor, paths and standing spots ([`floor_plan.py`](../../brickenv/floor_plan.py))

- **Floor map.** A grid of 2.5 cm cells. A cell is blocked if any furniture surface passes over it between 2 cm and 1.9 m height, or if there is no floor under it. For every free cell we know its **clearance**: the distance to the nearest blocked cell.
- **Paths.** The shortest path for the hips that keeps 0.28 m from all furniture (half the shoulder width plus swinging arms), with an extra cost close to furniture. The grid steps are then replaced by straight lines where possible. A straight line may not pass closer to the furniture than the grid path it replaces did. Without this rule, every shortcut grazed the furniture corners at exactly 0.28 m.
- **Standing spots.** For an object (the egg, the stove, the bowl), the spot is the free floor point the person can walk to that is closest to the object, with the hips at least 0.30 m from the furniture. A small cost for standing off to the side makes the person stand squarely in front of the furniture. Without it, the fridge spot was 17 cm to the side, at an angle. The spot for the bowl came out at the end of the island, not on its far side: from there the bowl is 0.6 m away, which is enough.

| Spot | For | Hips at (x, z) | Facing |
|---|---|---|---|
| door | `Door` | 0.21, 2.16 | into the kitchen at the start, towards the door at the end |
| fridge | `Egg_1` | 1.36, 1.24 | the fridge, squarely |
| stove | `Stove` | 0.26, −1.79 | the stove, squarely |
| island end | `Bowl_1` | −0.27, −1.31 | along the island, towards the bowl |

| Leg | Length | Corners | Smallest clearance away from the spots |
|---|---|---|---|
| door → fridge | 1.48 m | 0 | 0.58 m |
| fridge → stove | 3.43 m | 1 | 0.30 m |
| stove → island end | 0.71 m | 0 | (too short to measure) |
| island end → door | 5.29 m | 3 | 0.44 m |

### Steering MotionBricks along the path ([`walk.py`](../../brickenv/walk.py))

**First try: targets fixed in advance, as in M00.** A walking pose every 1.3 m along the path, and moving on to the next target 10 frames before the current one is reached. In the kitchen this failed. The person runs about 0.6 m behind each target when moving on. On the fridge → stove leg the last moving target lay before the corner at the island's end. From there the person walked straight at the stove spot, across the island's corner: up to 33 cm off the path, and up to 12 cm deep into the island. Putting extra targets at the corners did not help (25–30 cm off the path).

**What works: steering from where the person is**, as a path follower in robotics does. Every 20 frames (0.67 s) we look where the hips are, find that point on the path, and put the next walking target 1.4 m further along the path, facing along it. Only the frames up to the next look are played. When less than 1.3 m of path is left and no corner remains, the target becomes the standing pose at the spot, and that generation is played to its end.

We tried four settings of distance ahead and time between looks (1.0–1.4 m, 10–20 frames). One more rule turned out harmful: "do not let the target pass the next corner". It made the targets close and sharply turned, and MotionBricks then walked a loop to arrive facing the right way (57 cm off the path). The chosen setting (1.4 m, 20 frames) gave the smallest foot sliding and the fewest generations. **We chose it on this route.** Whether it holds on other routes, we will see in M04.

**Two ways of starting a leg** were compared:

- **walk straight off**: MotionBricks turns while it starts walking;
- **turn on the spot first**: a standing target facing the path, then walking.

### Foot locking ([`foot_lock.py`](../../brickenv/foot_lock.py))

MotionBricks predicts, for every frame, whether each heel and each toe is planted. NVIDIA's own runtime does not use this. We do:

1. **Find the planted stretches** of each heel and toe. MotionBricks sometimes keeps a foot "planted" while it shuffles it during a turn, by up to 26 cm. So a stretch is split wherever the foot has moved more than 4 cm, and the foot is planted anew: a small re-planting step, as people make when they turn.
2. **Pin the planted point** at its middle position, at the height the heel and toe have when a person stands flat (taken from a real standing recording: ankle 5.8 cm, toe 1.2–1.4 cm above the floor).
3. **Move the ankle** to the pin, fading the change in and out over 4 frames so the foot does not jump.
4. **Lower the hips where needed.** MotionBricks' planted legs are almost straight (99.5–99.9% of their length), so a pin a little farther away is out of reach. The hips go down just enough (at most 2.3 cm here).
5. **Bend hip and knee** to reach the ankle, keeping the knee in the plane in which MotionBricks bent it. With heel and toe both planted, the foot is also turned so the toe reaches its pin.

Bone lengths never change (checked: 0.000 mm).

### Penetration and floating, as DyCraft measures them ([`contact_checks.py`](../../brickenv/contact_checks.py))

We followed DyCraft's scorer (`benchmark/score/README.md` in its repository) where it applies to one person in a fixed room:

- **Penetration rate**: the share of frames in which the person overlaps the furniture, an object, a wall or the floor by at least 5 mm (less for very thin objects, as DyCraft defines). We cover all furniture and wall surfaces with points 1 cm apart (2.4 million points) and test which ones lie inside the body. The body surface is fully closed, so "inside" is well defined; every counted point passes a second, independent inside test.
- **Floating rate**: the share of frames in which no part of the body is within 5 mm of a supporting surface (the floor, or furniture below the body that faces up). Once in contact, contact holds until the gap passes 7.5 mm.

Two of DyCraft's rules are left out, which can only make our rates higher. Overlaps already present in the first frame are not excused, and every frame counts, also when the person barely moves.

**The measures find errors planted on purpose:**

| Planted case | Measured |
|---|---|
| standing on free floor | no penetration, gap to the floor 0.0 cm |
| standing at the stove spot | no penetration |
| pushed 35 cm towards the stove | 9.5 cm into the stove |
| lifted 3 cm | gap of 3.0 cm: floating |
| sunk 2 cm | 2.0 cm into the floor |

The body surface is also raised by 1.04 cm, the fix announced in M01. SOMA-X's soles lie that much below MotionBricks' foot joints, measured on a real standing recording, not on our motion.

## 3. Results

### The walk

| | Walk straight off | Turn on the spot first |
|---|---|---|
| Motion | **19.5 s** | 25.2 s |
| MotionBricks generations | 20 | 24 |
| Computing time for the motion | **4.3 s** | 5.1 s |
| Foot locking | 0.19 s | 0.25 s |
| Average walking speed | 1.0 m/s | 1.0 m/s |
| Fastest hips | 1.7 m/s | 1.7 m/s |
| Hips farthest from the path, per leg | 4.5, 6.3, 12.5, 32.0 cm | 4.5, 7.2, 5.7, 37.9 cm |
| Hips closest to furniture (floor map) | 0.26 m | 0.30 m |

The person arrives at every spot exactly, facing the furniture: MotionBricks' endpoint correction guarantees this. At the end of each stop the hips move less than 3.5 cm/s: the person stands still. The 32 cm on the last leg come from its start. The person stands facing along the island and the path leaves to the side, so MotionBricks swings out into open floor while turning. The hips stay at least 0.44 m from the furniture there.

### Foot locking and contact

| | Walk straight off, before locking | **after locking** | Turn first, after locking |
|---|---|---|---|
| Planted-foot sliding, median | 4.9 cm/s | **0.6 cm/s** | 0.8 cm/s |
| Planted-foot sliding, 90th percentile | 17.4 cm/s | 10.6 cm/s | 31.5 cm/s |
| **Penetration rate** (≥ 5 mm) | 10.1% | **3.3%** | 7.0% |
| of which floor | 9.6% | 2.6% | 1.3% |
| of which furniture | 0.5% | 0.7% | 5.7% |
| Deepest penetration | 2.6 cm | 2.7 cm | 3.5 cm |
| **Floating rate** | 17.3% | **1.4%** | 0.7% |
| Lowest body point | −1.5 cm | −1.1 cm | −1.0 cm |

For comparison, real recorded walking has a median planted-foot sliding of 1.7 cm/s (M00). The 90th percentile after locking is the re-planting steps, where a foot is deliberately moved to its next spot.

Penetration rate at other depths (walk straight off, after locking), as DyCraft also reports:

| Depth | 1 mm | 2 mm | 5 mm | 10 mm | 20 mm | 50 mm |
|---|---|---|---|---|---|---|
| Frames | 20.6% | 9.6% | 3.3% | 0.9% | 0.2% | 0% |

**Where the remaining penetrations are**, after locking:

- **Walk straight off**, 19 frames: mostly a foot up to 1 cm in the floor while swinging, where MotionBricks itself skims the floor. Foot locking only corrects planted feet. Also 4 frames of the body touching the counter and a drawer front by up to 2.7 cm, when leaving the fridge spot.
- **Turn on the spot first**: 40 frames against the island, all while turning on the spot right beside it at the island's end and in the first step after.

**DyCraft** reports a penetration rate of 13.0% and a floating rate of 2.7%. Those are averages over 24 films with many moving objects, animals and robots. Ours is one person walking, so the numbers are not comparable yet. The comparison comes in M05, on the egg task.

**Time.** The motion itself takes 4.5 s for 19.5 s of walking: paths 3.4 s once, MotionBricks 4.3 s, foot locking 0.2 s. The body surface takes 0.9 s. The penetration and floating measures take 36 s and the rendering 171 s; neither is needed to make the motion.

### What we see in the videos

Judged from the stills and frames, not from watching every video in full:

- **From above**: the person follows all four paths, stays clear of the island, the stools and the counters, and stands squarely at each spot.
- **At the stove**: the person stands in front of the stove, between it and the island.
- **Feet**: in the close-ups, the feet stand on the floor before and after locking. Sliding is a motion, not visible in single frames; the numbers above measure it.

Videos: [`walk_straight_off_corner.mp4`](../../runs/M02-walk-kitchen/videos/walk_straight_off_corner.mp4), [`walk_straight_off_top.mp4`](../../runs/M02-walk-kitchen/videos/walk_straight_off_top.mp4), the same two for `turn_on_the_spot_first`, [`feet_at_stove_before_lock.mp4`](../../runs/M02-walk-kitchen/videos/feet_at_stove_before_lock.mp4) and [`feet_at_stove_after_lock.mp4`](../../runs/M02-walk-kitchen/videos/feet_at_stove_after_lock.mp4).

## 4. Problems and limitations

- **Settings chosen on this route.** The distance ahead (1.4 m) and the time between looks (0.67 s) were chosen by comparing four settings on this one route. Different settings gave different paths; all kept the hips at least 0.23 m from the furniture.
- **Swinging feet are not corrected.** A swinging foot that skims through the floor (most of the remaining 2.6%) stays as MotionBricks made it.
- **The arms can touch furniture next to a working spot.** The path keeps the hips 0.28 m away, but a swinging hand can reach farther (4 frames here). A wider margin near furniture would help.
- **Turning beside furniture.** Turning on the spot right next to the island put the body into it. MotionBricks turns in a wider circle than the space allows. For now, walking straight off is the better choice.
- **The penetration measure covers only the person against fixed things.** Objects carried by the person come in M03.
- **"Stops exactly at the spot" is guaranteed by construction** (endpoint correction), so that part of check 2 cannot fail. The part that can fail is that the person stands still at the end of each stop.

## 5. Conclusion and next step

Walking through the kitchen works. The person follows a planned path around the furniture, stops squarely at each working spot, and the feet stay put and on the floor. Two lessons for the pipeline:

1. **MotionBricks needs steering, not a list of targets.** Targets fixed in advance cut corners into furniture. A target kept a constant distance ahead of the person's real position follows the path closely.
2. **MotionBricks' foot contacts are good enough to lock feet**, once long "planted" stretches in which the foot actually moves are split into re-planting steps.

Next: **M03**, picking up the egg and putting it into the pan. That needs the fridge door to open, key poses that bend the body (M01), hands that hold the egg (a grasp model, to be chosen with you), and objects that move with the hand.

## Files in the experiment folder

| File | Content |
|---|---|
| `metrics.json` | every number on this page: spots, paths, every MotionBricks generation, measures before and after foot locking, checks |
| `per_frame_*.json` | per frame: penetration depth, gap to the floor, floating or not |
| `motion_*.npz` | the motions, before and after foot locking, with MotionBricks' foot contacts |
| `run_log.txt` | the printed output of the run |
| `videos/` | videos and stills (kept locally; re-create with the command below) |

Re-run everything (about 6 min, 3 of them rendering), from `brick_agent/`:

```powershell
..\walking\.venv\Scripts\python -m brickenv.m02_walk_kitchen              # add --no-video to skip rendering
```
