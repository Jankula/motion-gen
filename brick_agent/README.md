# brick_agent: long human motion in iTHOR scenes, with agents and MotionBricks

Agents plan a task such as "fry an egg" in a prebuilt iTHOR kitchen. NVIDIA's MotionBricks network produces the body motion between their key poses, and grasp models produce the hands. Everything runs on a laptop processor.

**The results are documented in [report/](report/README.md). Start there.**

## Setup (once)

This folder uses the Python environment of `../walking` (see [`../walking/README.md`](../walking/README.md)), plus ONNX Runtime:

```powershell
..\walking\.venv\Scripts\python -m pip install onnxruntime py-soma-x
```

`py-soma-x` brings NVIDIA Warp (135 MB) and the USD library; Warp runs on the processor here. SOMA-X's model files go to `../data/soma-x/` (56 MB, git-ignored), downloading only the SOMA parts:

```powershell
..\walking\.venv\Scripts\python -c "from huggingface_hub import snapshot_download; snapshot_download('nvidia/soma-x', revision='v0.3.6', local_dir='../data/soma-x', allow_patterns=['SOMA_neutral.npz','SOMA_template_rig.usda','SOMA_procedural_transforms.json','SOMAHand.npz','MANO/*','LICENSE','README.md','SOMA-X-HF-MANIFEST.json'])"
```

It also needs the MotionBricks clone with its model files (`git lfs pull` in that clone), by default at `C:\Projects\motionbricks`. Set `MOTIONBRICKS_ROOT` to use another place.

The iTHOR kitchen is downloaded to `../data/ithor/` (git-ignored, about 3.5 MB) from the Hugging Face dataset `hssd/ai2thor-hab`. It needs a Hugging Face login with the dataset's terms accepted, and a read token in `%USERPROFILE%\.cache\huggingface\token`.

## Experiments

Each experiment has an ID such as `M00-motionbricks-cpu`, used for its folder `runs/M00-motionbricks-cpu/` and its report `report/experiments/M00-motionbricks-cpu.md`. Run from this folder:

```powershell
..\walking\.venv\Scripts\python -m brickenv.m00_motionbricks_cpu     # M00: MotionBricks on the CPU (about 5 min)
..\walking\.venv\Scripts\python -m brickenv.m01_body_in_kitchen      # M01: SOMA-X body in the kitchen (about 40 s)
..\walking\.venv\Scripts\python -m brickenv.m02_walk_kitchen         # M02: walking through the kitchen (about 6 min, --no-video: 3 min)
..\walking\.venv\Scripts\python -m brickenv.ithor_scene FloorPlan1   # print the scene summary the agents read
```

## Layout

```
brickenv/      quat.py (rotations), soma_skeleton.py (SOMA skeleton and clips), motionbricks_cpu.py (the engine),
               glb.py + ithor_scene.py (iTHOR rooms and their summary), soma_body.py (SOMA-X body),
               floor_plan.py (free floor, paths, standing spots), walk.py (steering MotionBricks along a path),
               foot_lock.py (foot locking), contact_checks.py (penetration and floating, as DyCraft measures them),
               render_skeleton.py (stick figures), render_scene.py (kitchen + body), m00_*.py ... m02_*.py (experiments)
runs/          one folder per experiment: measurements, motions, videos (videos and pictures stay local)
report/        the documentation: overview, glossary, one page per experiment
```
