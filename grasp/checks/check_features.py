"""Check 2: compat MANO + PyTorch3D replacements reproduce values stored by the original pipeline.

data/ho3d_image_demo.pkl was written by the authors with real manopth and PyTorch3D.
It stores hand vertices and the 25 per-point input features of the network.
We recompute both from the stored MANO parameters and compare.
"""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import co_env
import numpy as np
from contactopt.hand_object import HandObject

data = pickle.load(open(os.path.join(co_env.CONTACTOPT_DIR, 'data', 'ho3d_image_demo.pkl'), 'rb'))
names = ['one-hot', 'dot to centroid', 'dist to closest', 'dist along normal'] + ['dist to joint %d' % i for i in range(21)]
worst_v, worst_f = 0, np.zeros(25)
for s in data:
    stored_verts = s['ho_aug'].hand_verts.copy()
    ho = HandObject()
    ho.load_from_ho(s['ho_aug'])                      # re-runs MANO (compat layer)
    worst_v = max(worst_v, np.abs(ho.hand_verts - stored_verts).max())
    hf, of = ho.generate_pointnet_features(s['obj_sampled_idx'])
    worst_f = np.maximum(worst_f, np.maximum(np.abs(hf - s['hand_feats_aug']).max(0), np.abs(of - s['obj_feats_aug']).max(0)))
    n_stored = s['ho_aug'].obj_normals
    dn = np.abs(ho.obj_normals - n_stored).max()
print('hand vertices: max difference to stored = %.2e m' % worst_v)
for n, w in zip(names[:4], worst_f[:4]):
    print('feature %-18s max difference = %.2e' % (n, w))
print('features dist-to-joint (21):  max difference = %.2e m' % worst_f[4:].max())
print('object normals (last sample): max difference = %.2e' % dn)
