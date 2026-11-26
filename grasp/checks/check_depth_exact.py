"""Check 4: fast depth (nearest-vertex normal) vs trimesh exact signed distance, on the proposals' hand vertices."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import co_env, trimesh, numpy as np
import grasp_metrics as gm
from contactopt.hand_object import HandObject
props = json.load(open('runs/G02-contactopt-own-grasps/proposals.json'))
for n, p in props.items():
    m = trimesh.load('objects/%s/object.obj' % p['object'], process=False)
    ho = HandObject(); ho.load_from_mano_params(p['beta'], p['pose'], p['trans'], m.faces, m.vertices)
    fast = gm._nn_normal_depth(m.vertices, m.vertex_normals, ho.hand_verts)
    exact = trimesh.proximity.signed_distance(m, ho.hand_verts)
    near = np.abs(exact) < 0.01
    print('%-9s near-surface verts %3d: |fast-exact| median %.2f mm, max %.2f mm; deepest: fast %.1f mm, exact %.1f mm; within 2mm: fast %d, exact %d'
          % (n, near.sum(), np.median(np.abs(fast - exact)[near]) * 1000, np.abs(fast - exact)[near].max() * 1000,
             fast.max() * 1000, exact.max() * 1000, (np.abs(fast) <= 0.002).sum(), (np.abs(exact) <= 0.002).sum()))
