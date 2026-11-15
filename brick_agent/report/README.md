# Agentic long-horizon human motion in iTHOR scenes: experiment report

*Last updated: 2026-11-15*

## What this project is about

This is the third part of the series, after the [walking](../../walking/report/README.md) and [object handling](../../hoi/report/README.md) experiments. The goal is a system that turns a short request such as *"fry an egg"* into a long, realistic motion of a person in a ready-made kitchen: walking to the fridge, opening it, taking the egg, carrying it to the stove, and so on, with the objects moving along.

Our reference is **DyCraft** (Tan et al., 2026, [arXiv 2610.40754](https://arxiv.org/abs/2610.40754)), an agentic system that writes minute-long animations in Blender. It is good, but slow: its README reports a median of **11 hours of agent time per minute of film** (15 hours counting helper agents). Its paper reports no timing. Its retargeting helpers also leave hands and fingers unposed. We aim to be much faster and to have realistic hands, for humans in prebuilt indoor scenes. We do not try to cover what DyCraft also does, such as robots, animals, mechanisms and building scenes.

## The plan

| Part | Who does it | What it produces |
|---|---|---|
| Scene | prebuilt: iTHOR kitchen FloorPlan1 | room, furniture, objects and where they are |
| Rich prompt | a fresh language-model agent | the request with everything missing filled in: which objects, where they are, what has to happen first |
| Subtasks | a fresh agent | an ordered list of steps that name real objects in the scene. A new step starts wherever what holds or supports an object changes |
| Key poses | one fresh agent per step | a description of the pose at the start of its step (where to stand, which hand, which object), which code turns into joint angles |
| Walking | code, no agent | a path around the furniture, walked with MotionBricks and moving targets |
| Body motion between poses | MotionBricks (NVIDIA's motion network) | smooth, natural motion |
| Hands | grasp models (to be chosen) | finger poses that really hold the object |
| Objects | code, from the state of each step | held objects move with the hand; placed objects stay put; doors turn on hinges |
| Checking | code | penetration and floating (as defined by DyCraft), foot sliding, hand–object contact |

We use Claude, Codex and Gemini as agents and will compare them. The first agent runs use Codex with GPT-6.1 Sol at high reasoning effort.

## Experiments

| ID | Date | Question | Result | Report |
|---|---|---|---|---|
| M00 | 2026-11-14 | Does MotionBricks run correctly on this laptop's processor, and can a motion start from one pose? | Yes: 0.18 s per generation, verified on 6 real recordings. One start pose works when standing still. Feet slide, and walking needs moving targets | [M00](experiments/M00-motionbricks-cpu.md) |
| M01 | 2026-11-14 | Do the iTHOR kitchen, the SOMA-X body and a light renderer work together, and what should the agents know about the kitchen? | Yes: SOMA-X shares MotionBricks' skeleton (fitted to 0.75 cm), 0.08 s per video frame, a scene summary finds the egg in the fridge. Upright, the egg and bowl are out of reach: key poses need bending and object-dependent standing spots | [M01](experiments/M01-body-in-kitchen.md) |
| M02 | 2026-11-15 | Can MotionBricks walk a person through the furnished kitchen without touching the furniture, stopping at working spots, with feet that do not slide? | Yes, when steered by a target kept 1.4 m ahead on a planned path (targets fixed in advance cut into the island). Foot locking: sliding 0.6 cm/s, penetration 3.3% of frames, floating 1.4%. 19.5 s of walking made in 4.3 s | [M02](experiments/M02-walk-kitchen.md) |

Planned:

- **M03**: picking up one egg and putting it into the pan, with no agents.
- **M04**: all agent stages on the whole egg task.
- **M05**: comparison with DyCraft: time, cost, penetration and floating.

## A note on an earlier attempt

An earlier, uncommitted attempt (folder `brick_agent/` in the worktree `integrate_agentic_motionbricks`, runs B00 and B01) reported "11 of 11 targets met" for a scrambled-eggs task. That result says nothing about MotionBricks, for two reasons:

- **MotionBricks never ran.** Neither MotionBricks nor its libraries were installed on this machine, so its last stage always used a hand-written replacement.
- **Its skeleton was made up.** It does not match MotionBricks' real skeleton, so its poses cannot be fed to the real model.

Its scene was also made of boxes, not iTHOR. We reuse its prompts and harness ideas, not its results.

## Where things are

- [`brickenv/`](../brickenv/): the code (engine, skeleton, rendering, experiments)
- [`runs/`](../runs/): one folder per experiment
- [`glossary.md`](glossary.md): terms used on these pages
