"""Check 1: the compat MANO layer against smplx's independent MANO implementation."""
import os, pickle, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import co_env  # noqa
import numpy as np, torch, smplx
import mano_file
from manopth.manolayer import ManoLayer

d = mano_file.load_mano('right')
tmp = tempfile.mkdtemp()
with open(os.path.join(tmp, 'MANO_RIGHT.pkl'), 'wb') as f:      # numpy-only copy for smplx
    pickle.dump(dict(d), f)

torch.manual_seed(0)
B = 8
pose = torch.randn(B, 18) * torch.cat([torch.full((3,), 1.0), torch.full((15,), 1.5)])
betas = torch.randn(B, 10)
ours = ManoLayer(use_pca=True, ncomps=15, side='right', flat_hand_mean=False)
v_ours, j_ours = ours(pose, betas)
ref = smplx.MANO(tmp, is_rhand=True, use_pca=True, num_pca_comps=15, flat_hand_mean=False, batch_size=B)
out = ref(global_orient=pose[:, :3], hand_pose=pose[:, 3:], betas=betas)
v_ref = out.vertices * 1000
err = (v_ours - v_ref).norm(dim=2)
print('vertices: mean |ours - smplx| = %.2e mm, max = %.2e mm, hand size ~%.0f mm'
      % (err.mean(), err.max(), (v_ref.max(1).values - v_ref.min(1).values).norm(dim=1).mean()))
# joints: smplx returns the 16 skeleton joints; ours are reordered and have 5 tips
inv = {o: i for i, o in enumerate([0, 13, 14, 15, 16, 1, 2, 3, 17, 4, 5, 6, 18, 10, 11, 12, 19, 7, 8, 9, 20])}
j16 = j_ours[:, [inv[k] for k in range(16)]]
print('joints:   max |ours - smplx| = %.2e mm' % (j16 - out.joints[:, :16] * 1000).norm(dim=2).max())
flat = ManoLayer(joint_rot_mode='axisang', use_pca=False, center_idx=None, flat_hand_mean=True)
print('faces:', tuple(flat.th_faces.shape))
