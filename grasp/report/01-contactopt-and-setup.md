# What ContactOpt is, and how we run it on this laptop

*Written 2026-11-26.*

## 1. The paper in plain words

**ContactOpt: Optimizing Contact to Improve Grasps** (Grady, Tang, Twigg, Vo, Brahmbhatt, Kemp; CVPR 2021; [paper](https://www.pgrady.net/contactopt/ContactOpt.pdf), [arXiv 2104.07267](https://arxiv.org/abs/2104.07267), [code](https://github.com/facebookresearch/contactopt)).

**Problem.** A program (for example an image-based hand pose estimator) gives a 3D hand next to a 3D object, but the grasp looks wrong: fingers hover in the air, or go deep into the object. ContactOpt takes this hand and object and moves the hand so that it touches the object the way a real hand would.

**Input and output.** In: a MANO hand (the standard 3D hand model: 778 surface points, a pose and a shape) and an object mesh, both in the same coordinates. Out: a corrected hand pose. The object is not moved, and the hand's shape is kept.

**Three parts.**

1. **DeepContact, a neural network, predicts where contact should be.** It looks at the hand and object as a point cloud (all 778 hand points and 2,048 points sampled on the object). For each point it gets 25 numbers describing how it sits relative to the other shape (distance to the closest point, distance along the surface normal, distance to each of the 21 hand joints, and so on). Its architecture is PointNet++. For every point it predicts a contact value between 0 and 1, as one of 10 classes. It was trained on **Perturbed ContactPose**: real grasps of 25 household objects, recorded with a thermal camera so that the true contact areas are known. The hand poses were deliberately spoiled with random errors: translation about 5 cm, rotation about 15°, and finger pose noise. The network learned which contact the real grasp had, given the spoiled hand.
2. **DiffContact, a differentiable contact model, measures where contact is now.** Every object point gets a small capsule along its surface normal, reaching 0.5 mm out of and 1 mm into the object, with a radius of 1 mm. A hand point inside the capsule counts as full contact (1). Further away the value falls off as 1 / distance. Because the capsule reaches into the object, **up to about 2 mm of penetration is not punished**. This is on purpose: real finger pads squash by 2–3 mm, and a rigid hand model can only imitate that by going slightly inside the object.
3. **An optimiser moves the hand so that the measured contact matches the predicted one.** It changes the hand's position, its rotation and 15 finger-pose numbers (MANO's PCA pose space). It runs Adam for 250 steps. The loss has three parts:
   - the mismatch between measured and predicted contact on the object;
   - the same mismatch on the hand;
   - a penalty for going more than 2 mm into the object.

   Missing contact costs 3 times more than extra contact, because hovering fingers look worse than slightly squashed ones. The whole optimisation is restarted 8 times from slightly jittered starting points (about 2 cm and 5°), and the restart with the lowest loss is kept.

**Main results in the paper.**

| Test | Hand joint error before → after | Overlap volume before → after | Human judges preferred the result |
|---|---|---|---|
| Perturbed ContactPose (spoiled real grasps; Table 1) | 79.9 → 25.1 mm | 8.5 → 12.8 cm³ | (not tested) |
| HO-3D, hands estimated from single images (Table 2) | 57.7 → 48.1 mm | 15.3 → 6.0 cm³ | 85 % of the time |

The paper gives the run time as about 4 s for a batch of 64 grasps on a GPU, 62 ms per grasp, not counting the network.

**What the paper says it cannot do.**

- It does a local search. It can only fix a grasp that is roughly right.
- If an object can be held in several ways (an apple, a box), a poor start can lead the network to predict the wrong kind of grasp. The result then looks plausible but is a different grasp.
- The network has seen only 25 objects. It transfers hand contact better than object contact to new objects.
- In the HO-3D test, the object's true position and shape were given. Only the hand came from the image.

The paper does not give a largest error it can correct. Our G02 experiment measures this for our objects.

## 2. Running it here: what we had to replace

The code is in `C:\Projects\contactopt` and **is used without any change**. Its pretrained network (`checkpoints/deepcontact_checkpoint.pt`, 1.4 million weights) and its small demo data come with the repository.

The code was written in 2021 for Linux with a GPU. Four of the libraries it needs cannot be installed on this laptop (Windows, Python 3.12, PyTorch 2.15 on the CPU):

| Library | Why it cannot be installed | What ContactOpt uses from it |
|---|---|---|
| PyTorch3D | no Windows package; it has to be compiled with a GPU toolchain | nearest-neighbour search, mesh vertex normals, two rotation helpers |
| PyTorch-Geometric + torch_cluster | the compiled part has no package for this PyTorch version | the five building blocks of PointNet++: farthest point sampling, radius neighbourhoods, point convolution, max pooling, interpolation |
| manopth (MANO in PyTorch) | needs `chumpy`, which is broken on Python 3.12 / numpy 2 | the MANO forward pass |
| Open3D | about 190 MB; only used for interactive windows | nothing we need (we draw pictures with pyvista instead) |

So we wrote **small pure-PyTorch versions of exactly those functions, under the same names**. They are in [`grasp/contactopt_compat/`](../contactopt_compat/). Python finds them first, and ContactOpt's own code runs unchanged on top. Nothing was downloaded for this, except the three object meshes of G02 (22 MB).

Two small things are done by our launcher instead of by editing ContactOpt's code ([`run_original.py`](../run_original.py)):

- The checkpoint was saved on a GPU, so it is loaded onto the CPU.
- Scripts are started with their full path, because on Windows the data-loading worker processes re-start the script by its path.

## 3. Checks that the replacements are right

Each check is a script in [`grasp/checks/`](../checks/) and can be run again.

| What | How it was checked | Result |
|---|---|---|
| MANO hand model (`check_mano.py`) | compared with the separate MANO implementation in the `smplx` package, 8 random hands with random shapes and poses | largest difference 0.00006 mm on the vertices and 0.00004 mm on the joints: identical |
| MANO + PyTorch3D replacements, against the original installation (`check_features.py`) | the demo data file was written by the authors with the real libraries and stores the hand points and the network's 25 input numbers per point. We recompute them from the stored hand parameters | hand points identical (largest difference 0.00009 mm). 24 of the 25 input numbers are identical (≤ 0.007 mm). The remaining one, "distance along the normal", differs at 13 of 31,000 points. At those points two object points are equally close and a different one was picked. The distance itself is identical |
| Loading the network | strict loading: every layer name and size has to match the checkpoint | loads without a mismatch |
| PointNet++ building blocks | **cannot be compared directly**: no output of the original network is stored. They follow the GPU code the network was trained with (random start for farthest point sampling; the first 64 neighbours within the radius, in point order). Their correctness is judged by the end result on the demo data (G01): whether ContactOpt improves the hands about as much as in the paper | reproduces the paper (joint error −25 %, coverage 14.7 % as in the paper). The alternative "nearest 64 neighbours" breaks the network (almost no improvement), so the detail matters and our choice is the right one; see [G01](experiments/G01-contactopt-ho3d-demo.md) §3.3 |
| Our measurements (`check_metrics.py`, `check_depth_exact.py`) | grasp quality on cases with a known answer; overlap volume of a box with itself; our fast depth measure against trimesh's exact signed distance | all correct; depth within 0.1 mm (median) near the surface, see [measurements](02-measurements.md) |

**Speed.** On this laptop's CPU (4 threads), the network needs about 0.5 s per grasp. One optimisation step for a batch of 10 grasps takes about 0.25 s. The full method (8 restarts × 250 steps) therefore takes several minutes per batch, against a few seconds on a GPU in the paper.
