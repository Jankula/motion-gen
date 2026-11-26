# How grasps are measured

*Written 2026-11-26.* All measurements are computed by [`grasp/grasp_metrics.py`](../grasp_metrics.py) (G02) and [`grasp/eval_g01.py`](../eval_g01.py) (G01).

## With a ground truth (G01 only)

| Measurement | Meaning | Better |
|---|---|---|
| **Joint error (MPJPE)** | Mean distance, in mm, between the 21 joints of the hand and the same joints of the true hand. No alignment is done first. This is the "MPJPE" of the paper's Table 2 and the `unalign_hand_joints` value of ContactOpt's own evaluation. | lower |

## Without a ground truth (G01 and G02)

For our own grasps (G02) there is no true hand to compare with. A grasp is then judged by whether it is physically sensible: does the hand touch the object, does it go into it, and could it hold it.

| Measurement | Meaning | What is good |
|---|---|---|
| **Deepest penetration** | How far, in mm, the deepest hand point is inside the object. | ≤ about 2 mm: ContactOpt deliberately allows 2 mm, as a stand-in for soft finger pads. Several mm or more is visibly wrong. |
| **Points deeper than 2 mm** | How many of the 778 hand points are more than 2 mm inside. | 0 |
| **Overlap volume** | Volume, in cm³, that is inside both the hand and the object. Measured on a 2 mm grid. This is the "intersection volume" of the paper's tables. | small. The paper's ground-truth HO-3D grasps have 1.9 cm³ on average, so 0 is not expected either |
| **Contact coverage** | Share of the 778 hand points that lie within ±2 mm of the object surface (the paper's definition). | higher means more of the hand touches. Paper's values: 2.5 % for HO-3D ground truth, 14.7 % after ContactOpt, 6.9–8.9 % for ContactPose |
| **Fingers touching** | For each of thumb, index, middle, ring and pinky: does any point of that finger lie within 2 mm of the surface, or inside it? Each hand point belongs to the finger bone that moves it most (from MANO's skinning weights). | for a firm grasp, usually the thumb plus 2–4 fingers |
| **Fingertip gap** | Per finger, the distance from the surface to the closest point of the last finger segment. Negative means inside. | about 0 |
| **Force closure, grasp quality ε** | A standard analytic test (Ferrari & Canny 1992). Each contact can push on the object within a friction cone (friction coefficient 0.5). Force closure means the contacts together could resist any small push or twist on the object. ε measures how strong the weakest direction is: 0 means no closure, larger is better. The test assumes rigid point contacts and ignores how hard the hand can squeeze, so it is a coarse check and not a simulation. | force closure yes; ε > 0 |

**How "inside" is measured.** For each point, we find the closest object surface point (vertex) and measure along that point's surface normal; positive means inside. ContactOpt itself uses the same rule in its penetration penalty. We compared this with trimesh's exact signed distance on the hand points of all three G02 proposals ([`checks/check_depth_exact.py`](../checks/check_depth_exact.py)):

| Object | Hand points within 1 cm of the surface | Difference fast vs exact (median / largest) | Points within 2 mm: fast / exact |
|---|---|---|---|
| mug | 151 | 0.08 mm / 1.2 mm | 20 / 19 |
| drill | 183 | 0.09 mm / 7.1 mm | 36 / 35 |
| softball | 23 | 0.03 mm / 0.15 mm | 0 / 0 |

So near the surface, which is what decides contact, the fast measure agrees with the exact one to about 0.1 mm. For deep penetrations (more than about 5 mm) it can be off by a few mm: for the drill proposal it gives 13.5 mm where the exact value is 15.8 mm. The exact method could not be used everywhere: for the overlap volume it needed more than the laptop's 8 GB of memory.
