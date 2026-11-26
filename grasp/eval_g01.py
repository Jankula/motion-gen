"""Evaluate G01: ContactOpt on the 10 HO-3D demo grasps (image-based hand estimates with ground truth).

Usage: python eval_g01.py runs/G01-.../optimized_demo_seedN.pkl [...more pkls]

'before' is taken from the dataset itself (ho_aug). 'mpjpe_saved_in_mm' uses the
input stored by run_contactopt.py instead; the two agree (checked in G01).
MPJPE = mean distance of the 21 hand joints to ground truth, no alignment
(ContactOpt's run_eval 'unalign_hand_joints', the MPJPE of the paper's Table 2).
"""
import json
import os
import pickle
import sys

import numpy as np

import co_env
import grasp_metrics as gm
from contactopt.hand_object import HandObject


def mpjpe_mm(a, b):
    return float(np.linalg.norm(a.hand_joints - b.hand_joints, axis=1).mean() * 1000)


def main(pkls):
    data = pickle.load(open(os.path.join(co_env.CONTACTOPT_DIR, 'data', 'ho3d_image_demo.pkl'), 'rb'))
    data = [s for s in data if s['num_verts_in_contact'] >= 1]       # same filter as run_contactopt (min_cont=1)
    import contactopt.util as util
    rows = []
    phys_in = [gm.measure(s['ho_aug'].hand_verts, HandObject.closed_faces, s['ho_aug'].obj_verts, s['ho_aug'].obj_faces) for s in data]
    phys_gt = [gm.measure(s['ho_gt'].hand_verts, HandObject.closed_faces, s['ho_gt'].obj_verts, s['ho_gt'].obj_faces) for s in data]
    for pkl in pkls:
        runs = pickle.load(open(pkl, 'rb'))
        assert len(runs) == len(data)
        for i, (s, r) in enumerate(zip(data, runs)):
            assert np.allclose(r['gt_ho'].hand_joints, s['ho_gt'].hand_joints, atol=1e-5), 'sample order mismatch'
            out = r['out_ho']
            po = gm.measure(out.hand_verts, HandObject.closed_faces, out.obj_verts, out.obj_faces)
            rows.append({'run': os.path.basename(pkl), 'i': i, 'object': util.verts_to_name(len(s['ho_gt'].obj_verts)),
                         'mpjpe_in_mm': mpjpe_mm(s['ho_aug'], s['ho_gt']), 'mpjpe_out_mm': mpjpe_mm(out, s['ho_gt']),
                         'mpjpe_saved_in_mm': mpjpe_mm(r['in_ho'], s['ho_gt']),
                         'vol_in': phys_in[i]['intersection_cm3'], 'vol_out': po['intersection_cm3'], 'vol_gt': phys_gt[i]['intersection_cm3'],
                         'cov_in': phys_in[i]['coverage_pct'], 'cov_out': po['coverage_pct'], 'cov_gt': phys_gt[i]['coverage_pct'],
                         'fingers_in': phys_in[i]['n_fingers_in_contact'], 'fingers_out': po['n_fingers_in_contact'],
                         'fingers_gt': phys_gt[i]['n_fingers_in_contact'],
                         'pen_in': phys_in[i]['penetration_max_mm'], 'pen_out': po['penetration_max_mm'], 'pen_gt': phys_gt[i]['penetration_max_mm'],
                         'pen2_in': phys_in[i]['verts_pen_over_2mm'], 'pen2_out': po['verts_pen_over_2mm'], 'pen2_gt': phys_gt[i]['verts_pen_over_2mm'],
                         'fc_in': phys_in[i]['force_closure'], 'fc_out': po['force_closure'], 'fc_gt': phys_gt[i]['force_closure']})
    return rows


if __name__ == '__main__':
    rows = main(sys.argv[1:])
    out_dir = os.path.dirname(os.path.abspath(sys.argv[1]))
    with open(os.path.join(out_dir, 'metrics_per_grasp.json'), 'w') as f:
        json.dump(rows, f, indent=1)
    keys = ['mpjpe_in_mm', 'mpjpe_out_mm', 'mpjpe_saved_in_mm', 'vol_in', 'vol_out', 'vol_gt', 'cov_in', 'cov_out', 'cov_gt',
            'fingers_in', 'fingers_out', 'fingers_gt', 'pen_in', 'pen_out', 'pen_gt', 'pen2_in', 'pen2_out', 'pen2_gt', 'fc_in', 'fc_out', 'fc_gt']
    for run in sorted(set(r['run'] for r in rows)):
        rr = [r for r in rows if r['run'] == run]
        print(run, ' '.join('%s=%.2f' % (k, np.mean([r[k] for r in rr])) for k in keys))
        for r in rr:
            print('   %2d %-12s MPJPE %5.1f -> %5.1f mm   vol %5.2f -> %5.2f (gt %5.2f) cm3   cov %4.1f -> %4.1f (gt %4.1f) %%   fingers %d -> %d (gt %d)   deepest %4.1f -> %4.1f (gt %4.1f) mm'
                  % (r['i'], r['object'], r['mpjpe_in_mm'], r['mpjpe_out_mm'], r['vol_in'], r['vol_out'], r['vol_gt'],
                     r['cov_in'], r['cov_out'], r['cov_gt'], r['fingers_in'], r['fingers_out'], r['fingers_gt'], r['pen_in'], r['pen_out'], r['pen_gt']))
