# Grasp refinement: testing ContactOpt

We test **ContactOpt** (Grady et al., CVPR 2021). It takes a 3D hand (MANO) next to a 3D object and moves the hand so that it touches the object the way a real hand would. The question is **how good it is**: on the authors' own test data, and on grasps that we propose ourselves for objects it has never seen.

**The results are documented in [report/](report/README.md). Start there.**

## Setup (once)

This folder uses the Python environment `../walking/.venv` (Python 3.12, PyTorch on the CPU) and:

- the ContactOpt repository in `C:\Projects\contactopt` (unchanged; it includes the pretrained network and demo data);
- MANO in `C:\Projects\motion-gen\data\mano_v1_2\mano_v1_2\models`;
- three YCB object meshes in `objects/raw/` (22 MB). They are downloaded from `http://ycb-benchmarks.s3-website-us-east-1.amazonaws.com/data/google/<id>_google_16k.tgz` for `025_mug`, `035_power_drill` and `054_softball`.

ContactOpt's missing libraries (PyTorch3D, PyTorch-Geometric, manopth, Open3D) are replaced by small pure-PyTorch versions in `contactopt_compat/`. [report/01-contactopt-and-setup.md](report/01-contactopt-and-setup.md) explains why and how they were checked. `import co_env` puts them on the path.

```powershell
..\walking\.venv\Scripts\activate
python checks\check_mano.py          # MANO replacement vs smplx
python checks\check_features.py      # replacements vs values stored by the original installation
python checks\check_metrics.py       # grasp measurements on known cases
```

## Experiments

```powershell
# G01: the authors' script, unchanged, on their 10 HO-3D demo grasps
$env:SEED=0; python run_original.py contactopt/run_contactopt.py --split=demo
copy C:\Projects\contactopt\data\optimized_demo.pkl runs\G01-contactopt-ho3d-demo\optimized_demo_seed0.pkl
python eval_g01.py runs\G01-contactopt-ho3d-demo\optimized_demo_seed0.pkl

# G02: our own grasp proposals on three YCB objects
python propose_grasps.py            # writes runs\G02-contactopt-own-grasps\proposals.json
python run_g02.py exact             # the 3 proposals, 3 seeds
python run_g02.py perturb           # the proposals moved by 1, 2 and 4 cm
python make_figures.py g02
```

## Layout

```
contactopt_compat/   pure-PyTorch stand-ins for PyTorch3D, PyTorch-Geometric, manopth, Open3D
co_env.py            import first: sets the paths, loads the network on the CPU
run_original.py      runs an unmodified ContactOpt script
co_driver.py         ContactOpt's run loop for our own hand/object pairs
propose_grasps.py    our coarse grasp proposals
grasp_metrics.py     physical measurements of a grasp
grasp_render.py      pictures (pyvista)
checks/              checks of the replacements and the measurements
objects/             object meshes
runs/<ID>/           results of each experiment
report/              documentation
```
