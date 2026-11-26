# G01: ContactOpt on the authors' own demo data (10 HO-3D grasps with ground truth)

> **Summary.** We ran the authors' script `run_contactopt.py --split=demo`, unchanged, on the 10 grasps that ship with ContactOpt. In these grasps the hand was estimated from a single image; the object pose and the true hand are known.
>
> **Hand joint error.** Over three random seeds the mean error to the true hand dropped from **72.8 mm to 54.8 mm** (47.5, 58.7 and 58.2 mm for the three seeds). The paper reports 57.7 → 48.1 mm on the full HO-3D set.
>
> **Physical measures.** Overlap with the object fell from 43.9 to 8.0–11.5 cm³ (paper: 15.3 → 6.0), and contact coverage rose from 4.4 % to 14–15 % (paper: 4.4 → 14.7 %).
>
> So our CPU port without the original libraries behaves like the published method. It also shows the method's character:
> - It reliably pulls hovering or buried hands onto the object's surface.
> - In 3–4 of 10 grasps it makes the joint error worse, because it settles on a different grip than the true one.
> - It always closes 4–5 fingers.
> - It leaves fingers about 8 mm inside the object at the deepest point.

| | |
|---|---|
| **Experiment ID** | `G01-contactopt-ho3d-demo` |
| **Date** | 2026-11-26 |
| **Method** | `contactopt/run_contactopt.py --split=demo`, authors' settings for image-based estimates (8 restarts × 250 steps), run with [`run_original.py`](../../run_original.py) |
| **Data** | `data/ho3d_image_demo.pkl` from the ContactOpt repository: 11 grasps, of which the script keeps the 10 whose true hand touches the object |
| **Runs** | seeds 0, 1, 2; plus two variants of our PointNet++ building blocks (seed 0) |
| **Time** | 8.2–10.2 min per run for the 10 grasps on this laptop's CPU (≈ 52 s per grasp) |
| **Folder** | [`runs/G01-contactopt-ho3d-demo/`](../../runs/G01-contactopt-ho3d-demo/) |
| **Pictures** | [`videos/before_after_gt.png`](../../runs/G01-contactopt-ho3d-demo/videos/before_after_gt.png) |

## 1. Why this experiment

Before trusting ContactOpt on our own grasps ([G02](G02-contactopt-own-grasps.md)), we need two answers:

1. **Does our port work?** We had to replace four of its libraries with our own code ([setup](../01-contactopt-and-setup.md)). Most replacements could be checked number by number against the original. The network's building blocks (PointNet++) could not. The only test left for them is the end result: does ContactOpt improve the hands about as much as the paper says?
2. **How good is the method on the data it was made for?** Here there is a true hand, so we can measure the error directly.

## 2. The data

HO-3D is a dataset of videos of people holding YCB objects, with the true 3D hand and object for every frame. The authors ran an image-based estimator (Hasson et al. 2020) on single frames. That estimator gives a hand that is several centimetres off and often hovers or cuts into the object. The object's true pose and shape are given to ContactOpt; only the hand is wrong. The repository ships 11 such cases as a demo. The script drops one whose true hand does not touch the object, which leaves 10. Objects: sugar box (2), soap bottle (4), banana (2), cheez-it box, scissors, mustard bottle. Several objects repeat, but each grasp is a different one.

## 3. Results

### 3.1 Compared with the paper

| | Joint error (mm) | Overlap (cm³) | Coverage (%) | Deepest point inside (mm) | Fingers touching | Force closure |
|---|---|---|---|---|---|---|
| Before (image estimate) | 72.8 | 43.9 | 4.4 | 11.1 | 2.0 | 5 of 10 |
| After, seed 0 | 47.5 | 8.0 | 15.1 | 7.5 | 4.6 | 8 of 10 |
| After, seed 1 | 58.7 | 11.5 | 14.7 | 8.1 | 4.6 | 8 of 10 |
| After, seed 2 | 58.2 | 9.4 | 14.4 | 8.1 | 4.6 | 8 of 10 |
| **After, mean of 3 seeds** | **54.8** | **9.6** | **14.7** | **7.9** | 4.6 | 8 of 10 |
| Ground truth | – | 1.9 | 5.5 | 3.2 | 3.4 | 8 of 10 |
| *Paper, full HO-3D test (Table 2): before → after* | *57.7 → 48.1* | *15.3 → 6.0* | *4.4 → 14.7* | – | – | – |

*Means over the 10 grasps. The "deepest point", "fingers touching" and "force closure" measures are ours ([measurements](../02-measurements.md)). The paper does not report them.*

**Reading.**

- **The size of the improvement matches the paper.** The joint error drops by 25 % on average (35 % in the best seed); the paper reports 17 % on its full test set. The demo grasps start worse than the paper's average (72.8 against 57.7 mm), so there is more to fix.
- **Overlap and coverage match the paper too.** Coverage after ContactOpt is 14.7 % here, exactly the paper's 14.7 %. Overlap drops by a factor of 4–5. This is the strongest evidence that our replacements of PyTorch3D, PyTorch-Geometric and manopth behave like the originals.
- Our measure of the deepest point inside the object also shows that **the result is not free of penetration**: about 8 mm at the deepest point, against 3 mm in the ground truth.

### 3.2 Grasp by grasp (seed 0)

![Before, after and ground truth for the 10 demo grasps](../../runs/G01-contactopt-ho3d-demo/videos/before_after_gt.png)

| # | Object | Joint error before → after (mm), seed 0 / 1 / 2 | Fingers: before → after (truth) | What happens (seed 0, judged from the stills) |
|---|---|---|---|---|
| 0 | sugar box | 78 → 83 / 53 / 95 | 5 → 5 (5) | hand deep inside the box at the start; pushed out, but onto a different grip |
| 1 | soap bottle | 73 → 31 / 61 / 31 | 0 → 5 (5) | hovering hand pulled onto the bottle; close to the truth |
| 2 | banana | 59 → 33 / 33 / 44 | 2 → 4 (3) | better |
| 3 | soap bottle | 114 → 85 / 84 / 48 | 0 → 4 (1) | hand 10 cm away at the start; it now grips the bottle, but not where the truth does |
| 4 | cheez-it box | 89 → 94 / 99 / 165 | 5 → 5 (5) | hand deep inside the box; pushed out to the wrong side. Worse in every seed |
| 5 | sugar box | 28 → 36 / 65 / 61 | 2 → 5 (4) | the start was already good; ContactOpt makes it worse in every seed |
| 6 | scissors | 41 → 39 / 89 / 60 | 0 → 4 (3) | thin object; worse in 2 of 3 seeds |
| 7 | mustard bottle | 43 → 19 / 13 / 13 | 5 → 5 (5) | clearly better in every seed |
| 8 | soap bottle | 103 → 16 / 36 / 26 | 0 → 5 (2) | hand far away; brought to almost exactly the true grasp |
| 9 | banana | 101 → 39 / 54 / 40 | 1 → 4 (1) | clearly better |

- **What it is good at:** hands that hover near the object or sit only slightly in it (#1, #2, #7, #8, #9). Some of these end within 1–3 cm of the true hand, from 4–10 cm.
- **What it is bad at:**
  - hands that start deep inside a box (#0, #4): it finds *a* grip on the surface, not the right one;
  - hands that were already nearly right (#5): it moves them away;
  - the thin scissors (#6).

  These are the failure modes the paper names: a wrong grasp mode, and local search only.
- **It always closes 4–5 fingers**, also where the true hand touches with only 1–2 (#3, #8, #9). Coverage after ContactOpt is 2.7 times the ground truth's.
- **The result depends on chance.** The same grasp can end in quite different places depending on the seed (#4: 94–165 mm, #6: 39–89 mm, #5: 36–65 mm). Over the 10 grasps, the mean differs by 11 mm between the best and the worst seed.

### 3.3 The variants of our replacement code

The network's building blocks could not be checked directly against the original (see [setup](../01-contactopt-and-setup.md)). Two details of the original GPU code are uncertain, so we tried both alternatives with seed 0:

| Variant | Joint error after (mm) | Overlap after (cm³) |
|---|---|---|
| **Default:** keep the first 64 neighbours in point order (as the GPU code the network was trained with) | 47.5 (seeds 1, 2: 58.7, 58.2) | 8.0 |
| keep the **nearest** 64 neighbours | **71.0** (almost no improvement) | 16.2 |
| as default, plus the "self-loop" behaviour of newer PyTorch-Geometric versions | 43.5 | 9.1 |

The "nearest 64" variant breaks the network: the joint error hardly improves. The network is therefore sensitive to this detail, and the "first 64" rule, which we use, is the one that behaves like the paper. The self-loop variant is about as good as the default (43.5 mm is within the 47–59 mm range of the default's seeds). From one seed we cannot tell which of the two matches the authors' installation, and both reproduce the paper's improvement. All other experiments use the default.

## 4. Problems and remarks

- **The authors' `run_user_demo.py` crashes** (`TypeError: new(): data must be a sequence (got NoneType)` in `loader.py`), with or without our replacements. The script builds a "ground truth" copy of the hand with `load_from_ho`, which does not copy the hand's contact array, and the data loader then fails. We do not use that script. Our driver for our own grasps ([`co_driver.py`](../../co_driver.py)) does the same steps and sets that array to zeros. The array is not used for anything else.
- **Speed.** About 52 s per grasp on the laptop's CPU, against 62 ms per grasp (without the network) on a GPU in the paper.
- **Small sample.** Only 10 grasps. The full HO-3D test set needs a 6 GB file. The numbers here show that the port works and what kind of errors the method makes. They are not a new benchmark.

## 5. Conclusion

ContactOpt runs on this laptop with our replacement libraries and reproduces the paper's behaviour on the authors' own demo data. The joint error falls by a quarter on average, the overlap by a factor of 4–5, and contact coverage reaches the paper's 14.7 %.

It is good at bringing a nearby or hovering hand onto the object. It cannot judge *which* grasp is right when the start is far from it. It closes the whole hand even when the true grasp is light. It moves already-good hands away, and its result changes noticeably with the random seed.
