"""Run ContactOpt on our own hand-object pairs.

Same steps as contactopt/run_contactopt.py (DeepContact -> 8 random restarts of
optimize_pose -> keep the restart with the lowest loss), with the default
settings of contactopt/run_user_demo.py. Differences: results are returned
instead of written to data/, and the trajectory of the best restart can be kept
(subsampled) for videos. The ContactOpt functions themselves are called unchanged.
"""
import time

import numpy as np
import pytorch3d
import torch

import co_env  # noqa: F401
import contactopt.util as util
from contactopt.hand_object import HandObject
from contactopt.loader import ContactDBDataset
from contactopt.optimize_pose import optimize_pose

USER_DEFAULTS = {'lr': 0.01, 'n_iter': 250, 'w_cont_hand': 2.5, 'sharpen_thresh': -1, 'ncomps': 15,
                 'w_cont_asym': 2, 'w_opt_trans': 0.3, 'w_opt_rot': 1, 'w_opt_pose': 1.0, 'caps_rad': 0.001,
                 'cont_method': 0, 'caps_top': 0.0005, 'caps_bot': -0.001, 'w_pen_cost': 320, 'pen_it': 0,
                 'rand_re': 8, 'rand_re_trans': 0.02, 'rand_re_rot': 5, 'w_obj_rot': 0, 'caps_hand': False}


def make_sample(beta, pose18, mTc, obj_verts, obj_faces, rng):
    """Like run_user_demo.create_demo_dataset, but with a full 4x4 hand transform."""
    ho = HandObject()
    ho.load_from_mano_params(hand_beta=beta, hand_pose=pose18, hand_trans=np.zeros(3), obj_faces=obj_faces, obj_verts=obj_verts)
    ho.hand_mTc = np.asarray(mTc, dtype=float)
    ho.run_mano()
    gt = HandObject()
    gt.load_from_ho(ho)
    gt.hand_contact = ho.hand_contact            # load_from_ho does not copy it; the loader needs an array (zeros, unused)
    s = {'ho_aug': ho, 'ho_gt': gt, 'obj_sampled_idx': rng.integers(0, len(obj_verts), util.SAMPLE_VERTS_NUM)}
    s['hand_feats_aug'], s['obj_feats_aug'] = ho.generate_pointnet_features(s['obj_sampled_idx'])
    return s


def run(samples, model, args=None, keep_every=0, seed=0, log=print):
    a = dict(USER_DEFAULTS, **(args or {}))
    torch.manual_seed(seed)
    ds = ContactDBDataset(samples)
    data = ContactDBDataset.collate_fn([ds[i] for i in range(len(ds))])
    B = len(ds)
    t0 = time.time()
    with torch.no_grad():
        net = model(data['hand_verts_aug'], data['hand_feats_aug'], data['obj_sampled_verts_aug'], data['obj_feats_aug'])
        hand_t = util.class_to_val(net['contact_hand']).unsqueeze(2)
        obj_t = util.class_to_val(net['contact_obj']).unsqueeze(2)
    t_net = time.time() - t0

    mtc_orig = data['hand_mTc_aug'].detach().clone()
    best = torch.ones(B) * 1e5
    out_pose = out_mtc = None
    hist = [None] * B
    t0 = time.time()
    for re in range(a['rand_re']):
        data['hand_mTc_aug'] = mtc_orig.clone()
        if a['rand_re'] > 1:      # as run_contactopt: jitter only when doing restarts; a single run starts from the input
            rot = pytorch3d.transforms.euler_angles_to_matrix(torch.randn((B, 3)) * a['rand_re_rot'] / 180 * np.pi, 'ZYX')
            data['hand_mTc_aug'][:, :3, :3] = torch.bmm(rot, data['hand_mTc_aug'][:, :3, :3])
            data['hand_mTc_aug'][:, :3, 3] += torch.randn((B, 3)) * a['rand_re_trans']
        res = optimize_pose(data, hand_t, obj_t, n_iter=a['n_iter'], lr=a['lr'], w_cont_hand=a['w_cont_hand'], w_cont_obj=1,
                            save_history=keep_every > 0, ncomps=a['ncomps'], w_cont_asym=a['w_cont_asym'],
                            w_opt_trans=a['w_opt_trans'], w_opt_pose=a['w_opt_pose'], w_opt_rot=a['w_opt_rot'],
                            caps_top=a['caps_top'], caps_bot=a['caps_bot'], caps_rad=a['caps_rad'], caps_on_hand=a['caps_hand'],
                            contact_norm_method=a['cont_method'], w_pen_cost=a['w_pen_cost'], w_obj_rot=a['w_obj_rot'], pen_it=a['pen_it'])
        if out_pose is None:
            out_pose, out_mtc = torch.zeros_like(res[0]), torch.zeros_like(res[1])
        loss = res[3][-1]['loss']
        for b in range(B):
            if loss[b] < best[b]:
                best[b] = loss[b]
                out_pose[b], out_mtc[b] = res[0][b].detach(), res[1][b].detach()
                if keep_every:
                    hist[b] = [st['hand_verts'][b].numpy() for st in res[3][::keep_every]] + [res[3][-1]['hand_verts'][b].numpy()]
        log('  restart %d/%d done, %.0f s' % (re + 1, a['rand_re'], time.time() - t0))
    t_opt = time.time() - t0

    obj_up = util.upscale_contact(data['mesh_aug'], data['obj_sampled_idx'], obj_t)
    results = []
    for b in range(B):
        ho_in, ho_out = HandObject(), HandObject()
        ho_in.load_from_batch(data['hand_beta_aug'], data['hand_pose_aug'], mtc_orig, hand_t, obj_up, data['mesh_aug'], b)
        ho_out.load_from_batch(data['hand_beta_aug'], out_pose, out_mtc, hand_t, obj_up, data['mesh_aug'], b)
        results.append({'in': ho_in, 'out': ho_out, 'loss': float(best[b]), 'history': hist[b],
                        'target_hand_contact': hand_t[b, :, 0].numpy(), 'target_obj_contact': ho_in.obj_contact[:, 0]})
    timing = {'deepcontact_s': t_net, 'optimisation_s': t_opt, 'batch': B}
    return results, timing
