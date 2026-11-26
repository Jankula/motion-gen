# Handoff: agentic motion pipeline (brick_agent), state on 2026-11-26

Written for a fresh agent who takes over this work. Read it fully before you change anything.
Everything below is in `C:\Projects\motion-gen` on the branch `motionbrick1` (renamed from `agentic_geometry_1`,
pushed to origin on 2026-11-26). Only text is in git; videos, pictures, .npz motion and other binaries stay local (.gitignore).

---------------------------------------------------------------------------------------------------

## 1. Goal

- **Input:** a short request such as "Take the egg from the fridge and put it in the pan."
- **Output:** realistic full-body human motion (the SOMA-X body), with objects moving correctly, in the iTHOR kitchen FloorPlan1.
- **Who to beat:** DyCraft (arXiv 2610.40754, local clone `C:\Projects\dycraft`), mainly on generation time. Its README reports a median of about 11 agent-hours per minute of film.
- **How motion is made:** MotionBricks (NVIDIA, `C:\Projects\motionbricks`) is the motion model that fills in the movement between poses. It runs as ONNX on the CPU (our own port: `brickenv/motionbricks_cpu.py`, about 0.15 s per generation).
- **Machine:** an MX130 GPU (2 GB) with an i5-8250U and 8 GB RAM, so everything runs on the CPU.

## 2. Rules from the user (must be followed)

1. **Follow the user's pipeline literally (section 3). No hard-coded steps, spots or poses in code.**
   - Earlier attempt M03 did exactly that: it used its own finger curling instead of the agreed grasp optimizer and never checked whether the legs twist.
   - The user then said they no longer trust me (the earlier agent).
   - When unsure, explain your understanding and ask.
2. **Agents:** Codex `gpt-6.1-sol` with high reasoning effort.
3. **The user runs agent stages in their own PowerShell.** Runs started in the background from Claude Code were killed for low memory.
   - Do not restart a killed run unless the user asks.
   - Do not launch agent runs yourself without their go-ahead.
4. **Ask before any download over 50 MB.**
5. **Never print secrets:** not `~/.codex/auth.json`, not the Hugging Face token.
6. **Never commit SMPL-X, MANO or files derived from them** (`data/` is gitignored).
7. **Commit only when asked.** End commit messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
8. **Documentation:** plain language, one ID shared by the report page, the run folder and the videos.
   - Verify agent claims yourself before quoting them.
   - Say when something was judged from stills rather than from video.
   - Correct wrong numbers openly.
   - Follow the style of `walking/report/` and `hoi/report/`. The user reports these pages to supervisors.
9. **The user wants things checked.** Look at outputs: render frames and measure them. Don't report what an agent says without checking it.

## 3. The pipeline the user specified (`agentenv/pipeline.py`)

1. Simple prompt → **rich prompt**, made by one fresh agent (`prompts/rich_prompt.md`).
2. **Tasks:** one fresh agent per task (`prompts/task.md`).
   - Input: the rich prompt plus all previous tasks.
   - Output: the next task, or "done".
   - ALL tasks are made before any motion.
   - Each task is short-horizon but very informative: start and end positions, all relevant object positions, doors, hands, success criteria.
3. **Motion:** one fresh agent per task, one task at a time (`prompts/motion.md`).
   - Input: its task, the rich prompt, the previous tasks, and the motion so far. Never the original simple prompt.
   - The agent proposes poses; MotionBricks fills in between them.
4. **Tools for every motion agent** (`prompts/TOOLS.md`, served by `agentenv/server.py` through file IPC from `agentenv/tool.py`):
   - `scene`: objects, spots, clearance, paths, doors, the person.
   - `pose`: a whole-body pose solver.
   - `motion`: add, undo, show and check steps of types walk, pose and hold, with per-step hand modes free / stay / reach / carry / door, plus fingers and events.
   - `grasp`: Meta's ContactOpt with MANO.
   - `body_check`: joint ranges, limbs crossing or twisting, speed and flip warnings.
   - `collision_check`: penetration of 5 mm or more, measured the way DyCraft measures it.
   - `view`: a multi-angle renderer.
5. **Harness:** `agentenv/harness.py` (`run_agent`) runs `codex exec` and saves everything per agent in `runs/<ID>/agents/<name>/`: prompt, events.jsonl, tool calls, answer.json and agent.json (timing, tokens, tool counts).
   - Codex is the Windows Store app, so its exe path is resolved at runtime with `Get-AppxPackage OpenAI.Codex`.
   - It runs with `-s read-only --ephemeral --skip-git-repo-check --output-schema ... --json`.

**Commands** (the user runs them from `C:\Projects\motion-gen\brick_agent` with `C:\Projects\motion-gen\walking\.venv\Scripts\python.exe`):

```
python -u -m agentenv.pipeline --run A01-egg-to-pan --stage plan                      # rich prompt + tasks
python -u -m agentenv.pipeline --run A01-egg-to-pan --stage motion --from-task 3 --to-task 3
python -m agentenv.render_run --run A01-egg-to-pan [--task N] [--views fridge,top,pan]
python -m agentenv.dryrun                                                               # scripted end-to-end test of the tools, no agent
```

**How the motion stage behaves:**
- It moves earlier results of tasks ≥ `--from-task` into `old_<time>/` folders. Nothing is deleted.
- It stops at the first task whose agent answers `done: false` or nothing.
- It renders `videos/task_NN_{fridge,top}.mp4` after each task, and `all_until_NN_*.mp4` at the end.
- Motion state is saved as `motion/after_task_NN.{npz,json}` (`MotionState` in `agentenv/world.py`).

## 4. Run A01-egg-to-pan (`brick_agent/runs/A01-egg-to-pan/`)

**Plan:** try 2 is good (try 1 is in `plan_try1/`). It has 8 tasks:
1. Walk to (1.05, 1.65), facing 103.6°.
2. Open the fridge door from 0° to 50° with the right hand.
3. Step to (1.382, 1.412), facing 104.4°.
4. Take Egg_1 with the left hand.
5. Step back.
6. Close the door with the right hand.
7. Carry the egg to (-0.718, -1.863), facing -179.7°, via (1.057, -1.263).
8. Place the egg in Pan_22.

All plan agents together used about 1.28M input tokens; the task agents took about 12 min.

**Motion:**
- **Task 1:** OK. 99 frames, no errors, 257 s.
- **Task 2, first try:** failed.
  - What went wrong: the door tool locked the hand rigidly to the handle, which gave the wrist −160° and the forearm ±176°.
  - The pipeline then kept going, so tasks 3–8 were built on a wrong state.
  - That run is archived in `motion|agents|videos/old_20261123_131125/`.
- **Fixes made after that failure:**
  - `motion._door_arm`: a per-frame search over how far the hand turns around the bar (−120° to 120°) and the elbow swivel, with Viterbi smoothing between frames.
  - A warning when the agent's target pose leaves the palm more than 8 cm from the handle.
  - The pipeline now stops on failure, has `--to-task`, archives old results and renders videos.
  - Prompt text in TOOLS.md and motion.md about door pulls, and "never answer with the task undone".
- **Task 2, second try (current):** done.
  - The result is frames 99–231: reach, grasp, pull 0°→50° while turning the body to 170° and leaning, then let go.
  - The agent ran 25 min, made 59 tool calls and used 9.0M input tokens (98% cached).
  - Verified independently: no body-limit errors; collisions are 1.0 cm of foot in the floor and 0.6 cm of hand in the door.
  - **Open defect: arm pops at step boundaries** (each a jump within one frame):
    - frame 131→132: the shoulder turns 39°;
    - frame 148→149: wrist flexion goes from −32° to +45°;
    - frame 197→198: the wrist moves 41°.
  - Cause: each motion step places the arm independently (the `_pin` / `_door_arm` default elbow and hand turn), not continuing from the previous step's last frame. The body check only gives these as speed warnings, so agents ignore them.
  - Proposed fix (not done): make each step's arm start exactly where the previous step's arm ended, and make a one-frame turn over about 30° an error. Then the user decides whether to re-run task 2 or go on to task 3.
- **Next pipeline step:** task 3, which the user runs. Not started.

**Other known issues:**
- `reach` mode's slerp can flip the forearm.
- The `front_right` view camera ends up too close when the door is open, and the "fridge" video camera sits behind the person.
- The pose tool is slow: 15–55 s per call.

## 5. MotionBricks: what we learned (M04, M05, and the repo's docs)

**How a generation works:**
- Start: **4 context poses**, always the last 4 frames already shown. They give position and speed.
- End: **1–4 target poses**. The generated motion ends exactly at target pose 1.
- Target poses 2–4 are the frames right after it (1/30 s apart). They are never shown; they only give speed, acceleration and momentum at arrival.
- 1 target pose means "stop here, no velocity".
- The model chooses the length: 6–16 tokens of 4 frames each, which is 18–58 frames or 0.6–1.9 s. We allow 8–14 by default.
- An endpoint correction (`_correct`, NVIDIA's own) spreads the leftover error over the whole segment so that it starts and ends exactly at the given poses.

**Joints and fingers:**
- The network predicts 30 joints. For each hand that is only the wrist plus the thumb tip and middle-finger tip. **It predicts no finger joints.**
- Fingers keep the reference pose and are only blended from the start to the end pose by the endpoint correction (within 9° of a slerp: constant speed, all fingers together).
- So finger motion must come from us: ContactOpt for the shape, plus our own timing (close shortly before contact, ease in and out, slightly staggered).

**M04** (`brickenv/m04_motionbricks_showcase.py`, `runs/M04-motionbricks-showcase/`). Plain floor; the given poses are drawn as blue ghosts.
- s1: 10 identical standing poses 1 m apart.
  - Result: stop-and-go, with one 0.95 m lunge step per gap and 1.63 s per gap.
  - Mean speed 0.61 m/s.
- s2: the same 10 poses, 0.35 m apart.
  - Result: a shuffle, again 1.63 s per gap.
  - The model nearly always picks the longest allowed length.
- s3: standing → both hands up. Natural: 1.6 s, the arms swing up through the front, no pops.
- s4: walking with the left and right hand raised in turn. Believable; arm swings up to 16.5° per frame.
- s5: 10 hand shapes on the spot.
  - The fingers are only blended.
  - The arm was meant to stay still, but MotionBricks drifts it up to 15 cm mid-segment.
  - The correction then yanks it back, so the wrist whips 25–29° per frame at segment ends.
  - This is a likely contributor to the task-2 pops.
- About 7 s of CPU time for about 60 s of motion.

**M05** (`brickenv/m05_target_poses.py`, `runs/M05-target-poses/`, `compare.mp4` as a 2×2 grid).
- Setup: 9 m in 1 m waypoints. The targets are 4-frame windows of a real walk clip (`Neutral_walk_forward_002__A057.bvh` at 3.0 s). Only the number of target poses changes.

  | Target poses | Time for 9 m | Speed at waypoints | Result |
  |---|---|---|---|
  | 1 | 14.7 s | 0.15 m/s | stops at every waypoint |
  | 2, 3, 4 | 8.3 s | 1.25 m/s | continuous walk, 0.83 s per metre (the shortest allowed length) |

- Runs 2, 3 and 4 differ by only 1–2 cm on average.

**What the MotionBricks docs say makes motion natural** (`docs/inbetweener.md`, `runtime_api.md`, `guided_tutorial.md`, `scene_preview.md`, `smart_primitive_editor.md`, `soma_model.md`):
1. Use 4 target poses sampled from consecutive frames of a real clip ("Poses to Use").
2. "Transition Early By": about 8–10 frames for a target the body passes through (their walk uses 10); use 0 for an exact final pose.
3. "Tokens to Generate": fit it to the distance. Short moves need fewer tokens, otherwise the model "adds extra motion to fill the time".
4. Walking: place a target window from a walk, jog or run blend about 1 s of travel ahead, and regenerate before arrival.
   - Our `brickenv/walk.py` already does this: target 1.4 m ahead, replanned every 20 frames (M02).
5. Standing still: their runtime plays looping idle clips and generates only into and out of them. MotionBricks never holds a pose by itself.
6. Exact hands or feet: "IK pins" (`TargetPoseIKCorrector`).
   - Two-bone IK eases the hand onto its target from halfway through the step to the transition point.
   - The corrected pose is recorded as the next context, so there is no jump.
   - Our `stay`/`door` hand placement should work the same way. Still to check: whether our corrected poses become the next step's context.
7. Target poses from real recordings work better than IK-made ones (out-of-distribution poses lower quality).

## 6. Other work that exists

- **Earlier experiments:**
  - M00: MotionBricks on the CPU, verified against real clips.
  - M01: the SOMA-X body in the kitchen.
  - M02: walking in the kitchen (committed).
  - M03: hard-coded egg-to-pan, which the user rejected.
- **ContactOpt** test in `motion-gen/grasp/` (report in `grasp/report/`, G01/G02).
  - It runs on the CPU through a compatibility layer: `grasp/contactopt_compat/`, `import co_env` first.
  - About 55 s per grasp with 8 restarts.
  - It always reaches contact, but the fingers end 5–17 mm inside the object and pass through thin walls, so it needs a clean-up step.
  - `agentenv/contactopt_cpu.py` / `grasp.py` use it with MANO from `data/mano_v1_2`.
- **Data:** iTHOR FloorPlan1 is in `data/ithor` (Y up, metres; the fridge door is cut out and hinged by us, see `brickenv/articulation.py`).
  - Egg_1 is inside the fridge's lower compartment.
  - Pan_22 is on the counter left of the stove.
- **GPU option:** the user has TUM Cremers-lab GPU access (not set up). Never handle the credentials.
- **Memory notes** are in `C:\Users\janku\.claude\projects\C--Projects-motion-gen\memory\`: agent-pipeline-recipe, brick-pipeline-facts, codex-agent-setup, contactopt-test, documentation-style, ask-before-large-downloads, cremers-lab-gpus.

## 7. Useful helpers

- `agentenv/bodycheck.py` (`default()`): `.measures(pos, quat)` gives the anatomical angles and `.check(...)` gives errors and warnings.
- `agentenv/ik.py`: `limb(side, "arm"|"leg").solve(pos, quat, target, pole, end_rot)`, plus `elbow_pole` and `knee_pole`. The knee and elbow bend only around their hinge.
- `brickenv/hands.py`: `Hands(body, relaxed_pose).curl(quat, side, {finger: deg})`.
- `brickenv/motionbricks_cpu.py`: `MotionBricksCPU.generate`, `play_chain(engine, p, q, targets, early_frames)`, `face_pose`, `place_pose`, `seed_context`.
- `brickenv/soma_body.py`: `SomaBody(sole_lift=True).vertices(pos, quat)`.
- `agentenv/render_run.py`: renders the kitchen videos.
- The M04 `View` class: a plain floor scene with ghost bodies.
- Scratch scripts from this session are in the session scratchpad (may be gone):
  - `door_repro.py`: replays task 2's door pull through the tool server.
  - `check_task.py`: independent body and collision check of a committed task.
  - `sheet.py`: contact sheet from a video.

## 8. Open decisions for the user

1. Fix the step-boundary arm continuity (and make large one-frame jumps an error)? Then either re-run task 2 or go on to task 3.
2. Apply the MotionBricks lessons in the tools:
   - 4-frame clip targets;
   - early transition for pass-through poses;
   - token ranges fitted to the distance;
   - idle clips for holds;
   - IK-pin-style hand correction recorded into the context.
3. Finger timing: our own closing curve with ContactOpt shapes, or look for a learned hand-motion model (needs downloads, ask first).
4. Write plain-language report pages for M04/M05 (and A01) for the supervisors, and decide whether to commit.
