# Setting up a new machine (e.g. a GPU node)

Git holds only code and text. The body models, the hand model, the kitchen and the motion model live
outside git, for two reasons: SMPL-X and MANO are licensed to you personally and may not be
published, and the others are large. This page lists everything the code needs and how to get it
onto another machine.

## What is needed and where it goes

Paths are relative to the `motion-gen` folder unless they say otherwise.

| What | Used by | Size | Licence | Where from | Goes to |
|---|---|---|---|---|---|
| SMPL-X v1.1, neutral `.npz` | walking/, hoi/ | 104 MB | MPI, personal, non-commercial; do not share | [smpl-x.is.tue.mpg.de](https://smpl-x.is.tue.mpg.de) (login), or the laptop | `models_smplx_v1_1/models/smplx/SMPLX_NEUTRAL.npz` |
| MANO v1.2 (`MANO_LEFT.pkl`, `MANO_RIGHT.pkl`) | grasp/, brick_agent grasp tool (ContactOpt) | 8 MB | MPI, personal, non-commercial; do not share | [mano.is.tue.mpg.de](https://mano.is.tue.mpg.de) (login), "Models & Code", or the laptop | `data/mano_v1_2/mano_v1_2/models/` |
| SOMA-X (SOMA parts only) | brick_agent (the body) | 54 MB | Apache 2.0 | Hugging Face `nvidia/soma-x`, revision v0.3.6 (command in `brick_agent/README.md`), or the laptop | `data/soma-x/` |
| iTHOR FloorPlan1 | brick_agent (the kitchen) | 3.5 MB | dataset terms, gated | Hugging Face `hssd/ai2thor-hab` (login + accept terms), or the laptop | `data/ithor/` |
| YCB mug, drill, softball | grasp/ | 61 MB | YCB (public) | `grasp/README.md` has the URLs, or the laptop | `grasp/objects/` |
| MotionBricks clone + SOMA ONNX model + clips | brick_agent | ~1 GB (fp32 model 758 MB) | Apache 2.0 + NVIDIA Open Model Agreement | github.com/NVlabs/motionbricks (git lfs) | anywhere; set `MOTIONBRICKS_ROOT` |
| ContactOpt clone + checkpoint | grasp/, brick_agent grasp tool | 45 MB | MIT (Meta) | github.com/facebookresearch/ContactOpt | anywhere; set `CONTACTOPT_DIR` |

The SMPL+H files in the MANO download (260 MB) and the other SMPL-X files (female, male, `.pkl`, 1.9 GB) are not used by the code.

## Steps

**1. On the node: get the public parts.** Needs git and git-lfs. From the folder that should hold
the projects:

```bash
curl -fsSLO https://raw.githubusercontent.com/Jankula/motion-gen/motionbrick1/setup/fetch_public.sh   # or copy the file
bash fetch_public.sh
export MOTIONBRICKS_ROOT=$PWD/motionbricks CONTACTOPT_DIR=$PWD/contactopt          # also put these in ~/.bashrc
```

This clones `motion-gen` (branch `motionbrick1`), `motionbricks` at the laptop's version with only
the SOMA model files, and `contactopt` at the laptop's version.

**2. On the laptop: pack the licensed and downloaded files, and copy them over.** In Git Bash, from
`C:\Projects\motion-gen`:

```bash
bash setup/pack_local_data.sh                    # about 230 MB; ALL_SMPLX=1 adds the other SMPL-X files
scp ../motion-gen-data.tar <user>@<node>:~/
```

**3. On the node: unpack and keep it private.** In the `motion-gen` folder:

```bash
tar -xf ~/motion-gen-data.tar && rm ~/motion-gen-data.tar
chmod -R go-rwx data models_smplx_v1_1          # a shared node: other users must not read the licensed files
```

`data/` and `models_smplx_v1_1/` are in `.gitignore`, so they cannot be committed by mistake.

Instead of steps 2 and 3, you can download SMPL-X, MANO, SOMA-X and iTHOR again on the node from
their sites (table above) with your own logins.

**4. Python environment.** The laptop uses one environment for everything (`walking/.venv`):

```bash
cd motion-gen/walking && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt                 # numpy scipy torch smplx pyvista imageio pillow ...
pip install onnxruntime-gpu py-soma-x huggingface_hub
pip install trimesh rtree python-fcl networkx pyvista   # benchmark/ (contacts, score, inspection pictures)
```

Install the CUDA build of torch that matches the node (see pytorch.org). pyvista renders off-screen;
on a node without a display it may need `pip install vtk-osmesa` or `xvfb-run`.

## What still assumes the Windows laptop

The code runs on the CPU and was written on Windows. On a Linux GPU node these need changes before
the agent pipeline runs (the experiments without agents, such as M04 and M05, only need step 4):

- `brick_agent/agentenv/harness.py` finds Codex through the Windows Store app (`Get-AppxPackage`).
  On Linux, install the Codex CLI (`npm i -g @openai/codex`), log in, and point the harness at `codex`.
- The tool instructions for the agents (`brick_agent/agentenv/prompts/TOOLS.md`) use PowerShell
  syntax (`& $env:PY $env:TOOL ...`); on Linux this is `"$PY" "$TOOL" ...`.
- MotionBricks runs on the CPU (`brickenv/motionbricks_cpu.py`, `CPUExecutionProvider`) and SOMA-X
  uses Warp on the CPU (`brickenv/soma_body.py`, `device="cpu"`). Both can use the GPU on the node:
  `CUDAExecutionProvider` and `device="cuda"`. On a recent NVIDIA GPU, NVIDIA's own TensorRT engine in
  the MotionBricks repository also works.
- ContactOpt (`grasp/`, `agentenv/contactopt_cpu.py`) runs through our CPU compatibility layer; on
  the GPU it can use the real PyTorch3D and PyTorch-Geometric, which should make a grasp much faster (not measured yet; about 55 s on the laptop CPU).
