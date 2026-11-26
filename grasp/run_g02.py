"""G02: ContactOpt on our own grasp proposals (mug, drill, softball).

  python run_g02.py exact     # A: the 3 proposals as designed, 3 seeds each (trajectory kept for seed 0)
  python run_g02.py norestart # A without the 8 jittered restarts (one run from the proposal itself)
  python run_g02.py perturb   # B: each proposal moved by 1/2/4 cm and turned by 10/20/30 deg (3 random draws each)

Outputs go to runs/G02-contactopt-own-grasps/: results_<part>.pkl (hand/object
meshes before and after, predicted contact, trajectory) and metrics_<part>.json.
"""
import json
import os
import pickle
import sys
import time

import numpy as np
import trimesh
from scipy.spatial.transform import Rotation

import co_env
import co_driver
import grasp_metrics as gm
from contactopt.hand_object import HandObject

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(HERE, 'runs', 'G02-contactopt-own-grasps')
LEVELS = [(0.01, 10.0), (0.02, 20.0), (0.04, 30.0)]      # (translation m, rotation deg)
DRAWS = 3


def proposal_mtc(p):
    m = np.eye(4)
    m[:3, 3] = p['trans']
    return m


def palm_centre(ho):
    return ho.hand_joints[[0, 5, 9, 13, 17]].mean(0)


def perturb_mtc(mtc, centre, dist, ang_deg, rng):
    d = rng.normal(size=3); d /= np.linalg.norm(d)
    ax = rng.normal(size=3); ax /= np.linalg.norm(ax)
    R = Rotation.from_rotvec(ax * np.radians(ang_deg)).as_matrix()
    T = np.eye(4); T[:3, :3] = R; T[:3, 3] = centre - R @ centre + d * dist     # turn about the palm centre, then shift
    return T @ mtc


def measure_ho(ho):
    return gm.measure(ho.hand_verts, HandObject.closed_faces, ho.obj_verts, ho.obj_faces)


def main(part):
    props = json.load(open(os.path.join(RUN, 'proposals.json')))
    objs = {n: trimesh.load(os.path.join(HERE, 'objects', p['object'], 'object.obj'), process=False) for n, p in props.items()}
    model = co_env.load_deepcontact()
    rows, saved = [], []
    log = lambda s: print(s, flush=True)

    if part in ('exact', 'norestart'):
        args = {'rand_re': 1} if part == 'norestart' else None
        for seed in (0, 1, 2):
            rng = np.random.default_rng(seed)
            names = list(props)
            samples = [co_driver.make_sample(props[n]['beta'], props[n]['pose'], proposal_mtc(props[n]),
                                             objs[n].vertices, objs[n].faces, rng) for n in names]
            log('seed %d: %d grasps' % (seed, len(samples)))
            res, timing = co_driver.run(samples, model, args=args, keep_every=5 if seed == 0 else 0, seed=seed, log=log)
            log('  timing %s' % timing)
            for n, r in zip(names, res):
                rows.append({'grasp': n, 'seed': seed, 'level': 0, 'draw': 0, 'loss': r['loss'], 'timing': timing,
                             'before': measure_ho(r['in']), 'after': measure_ho(r['out']),
                             'hand_move_mm': float(np.linalg.norm(r['out'].hand_joints - r['in'].hand_joints, axis=1).mean() * 1000)})
                saved.append({'grasp': n, 'seed': seed, 'level': 0, 'draw': 0, **r})
                log('  %-9s %s' % (n, {k: rows[-1][k] for k in ('loss', 'hand_move_mm')}))
    else:
        rng = np.random.default_rng(100)
        samples, meta = [], []
        for n, p in props.items():
            base = HandObject(); base.load_from_mano_params(p['beta'], p['pose'], p['trans'], objs[n].faces, objs[n].vertices)
            for li, (dist, ang) in enumerate(LEVELS, start=1):
                for k in range(DRAWS):
                    mtc = perturb_mtc(proposal_mtc(p), palm_centre(base), dist, ang, rng)
                    samples.append(co_driver.make_sample(p['beta'], p['pose'], mtc, objs[n].vertices, objs[n].faces, rng))
                    meta.append({'grasp': n, 'level': li, 'draw': k, 'shift_m': dist, 'turn_deg': ang})
        log('perturbation study: %d grasps' % len(samples))
        res, timing = co_driver.run(samples, model, keep_every=0, seed=0, log=log)
        log('  timing %s' % timing)
        for m, r in zip(meta, res):
            rows.append({**m, 'seed': 0, 'loss': r['loss'], 'timing': timing,
                         'before': measure_ho(r['in']), 'after': measure_ho(r['out']),
                         'hand_move_mm': float(np.linalg.norm(r['out'].hand_joints - r['in'].hand_joints, axis=1).mean() * 1000)})
            saved.append({**m, 'seed': 0, **r})

    with open(os.path.join(RUN, 'results_%s.pkl' % part), 'wb') as f:
        pickle.dump(saved, f)
    with open(os.path.join(RUN, 'metrics_%s.json' % part), 'w') as f:
        json.dump(rows, f, indent=1)
    log('saved %d results' % len(rows))


if __name__ == '__main__':
    t = time.time()
    main(sys.argv[1])
    print('total %.0f s' % (time.time() - t))
