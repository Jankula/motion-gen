"""ManoLayer with the behaviour of manopth.manolayer.ManoLayer (axis-angle root and joints)."""
import os
import numpy as np
import torch
from torch.nn import Module

from manopth import rodrigues_layer
import mano_file

FINGERTIP_VERTS = {'right': [745, 317, 444, 556, 673], 'left': [745, 317, 445, 556, 673]}
JOINT_ORDER = [0, 13, 14, 15, 16, 1, 2, 3, 17, 4, 5, 6, 18, 10, 11, 12, 19, 7, 8, 9, 20]


def _with_zeros(t):     # (B, 3, 4) -> (B, 4, 4)
    pad = t.new_tensor([0.0, 0.0, 0.0, 1.0]).view(1, 1, 4).repeat(t.shape[0], 1, 1)
    return torch.cat([t, pad], 1)


class ManoLayer(Module):
    def __init__(self, center_idx=None, flat_hand_mean=True, ncomps=6, side='right',
                 mano_root='mano/models', use_pca=True, root_rot_mode='axisang',
                 joint_rot_mode='axisang', robust_rot=False):
        super().__init__()
        if root_rot_mode != 'axisang' or joint_rot_mode != 'axisang':
            raise NotImplementedError('only axis-angle modes are needed by ContactOpt')
        self.center_idx = center_idx
        self.rot = 3
        self.side = side
        self.use_pca = use_pca
        self.flat_hand_mean = flat_hand_mean
        self.ncomps = ncomps if use_pca else 45
        # ContactOpt passes 'mano/models' relative to its repo; use it only if it exists.
        mano_dir = mano_root if os.path.isfile(os.path.join(mano_root, 'MANO_RIGHT.pkl')) else None
        d = mano_file.load_mano(side, mano_dir)

        comps = d['hands_components']
        self.register_buffer('th_betas', torch.zeros(1, 10))
        self.register_buffer('th_shapedirs', torch.Tensor(np.asarray(d['shapedirs'])))
        self.register_buffer('th_posedirs', torch.Tensor(np.asarray(d['posedirs'])))
        self.register_buffer('th_v_template', torch.Tensor(np.asarray(d['v_template'])).unsqueeze(0))
        self.register_buffer('th_J_regressor', torch.Tensor(d['J_regressor']))
        self.register_buffer('th_weights', torch.Tensor(np.asarray(d['weights'])))
        self.register_buffer('th_faces', torch.Tensor(np.asarray(d['f']).astype(np.int32)).long())
        hands_mean = np.zeros(comps.shape[1]) if flat_hand_mean else np.asarray(d['hands_mean']).copy()
        self.register_buffer('th_hands_mean', torch.Tensor(hands_mean).unsqueeze(0))
        self.register_buffer('th_comps', torch.Tensor(comps))
        self.register_buffer('th_selected_comps', torch.Tensor(comps[:ncomps]))
        self.kintree_parents = list(np.asarray(d['kintree_table'])[0].tolist())

    def forward(self, th_pose_coeffs, th_betas=torch.zeros(1), th_trans=torch.zeros(1),
                root_palm=torch.Tensor([0]), share_betas=torch.Tensor([0])):
        B = th_pose_coeffs.shape[0]
        hand_coeffs = th_pose_coeffs[:, self.rot:self.rot + self.ncomps]
        full_hand = hand_coeffs.mm(self.th_selected_comps) if self.use_pca else hand_coeffs
        full_pose = torch.cat([th_pose_coeffs[:, :self.rot], self.th_hands_mean + full_hand], 1)

        rot_map = rodrigues_layer.batch_rodrigues(full_pose.contiguous().view(-1, 3)).view(B, 16 * 9)
        eye = torch.eye(3, dtype=rot_map.dtype, device=rot_map.device).view(1, 9).repeat(1, 16)
        pose_map = (rot_map - eye)[:, 9:]
        root_rot = rot_map[:, :9].view(B, 3, 3)
        joint_rots = rot_map[:, 9:].view(B, 15, 3, 3)

        if th_betas is None or th_betas.numel() == 1:
            betas = self.th_betas.repeat(B, 1)
        else:
            betas = th_betas
        v_shaped = torch.matmul(self.th_shapedirs, betas.transpose(1, 0)).permute(2, 0, 1) + self.th_v_template
        j = torch.matmul(self.th_J_regressor, v_shaped)
        v_posed = v_shaped + torch.matmul(self.th_posedirs, pose_map.transpose(0, 1)).permute(2, 0, 1)

        # Kinematic chain (16 joints)
        results = [_with_zeros(torch.cat([root_rot, j[:, 0, :].unsqueeze(2)], 2))]
        for i in range(1, 16):
            p = self.kintree_parents[i]
            local = _with_zeros(torch.cat([joint_rots[:, i - 1], (j[:, i] - j[:, p]).unsqueeze(2)], 2))
            results.append(torch.matmul(results[p], local))
        th_results = torch.stack(results, dim=1)                              # (B, 16, 4, 4)

        joint_js = torch.cat([j, j.new_zeros(B, 16, 1)], 2)
        tmp2 = torch.matmul(th_results, joint_js.unsqueeze(3))
        th_results2 = (th_results - torch.cat([tmp2.new_zeros(*tmp2.shape[:2], 4, 3), tmp2], 3)).permute(0, 2, 3, 1)
        th_T = torch.matmul(th_results2, self.th_weights.transpose(0, 1))
        ones = torch.ones((B, 1, v_posed.shape[1]), dtype=th_T.dtype, device=th_T.device)
        rest_h = torch.cat([v_posed.transpose(2, 1), ones], 1)
        verts = (th_T * rest_h.unsqueeze(1)).sum(2).transpose(2, 1)[:, :, :3]

        jtr = th_results[:, :, :3, 3]
        jtr = torch.cat([jtr, verts[:, FINGERTIP_VERTS[self.side]]], 1)[:, JOINT_ORDER]
        if th_trans is None or bool(torch.norm(th_trans) == 0):
            if self.center_idx is not None:
                c = jtr[:, self.center_idx].unsqueeze(1)
                jtr, verts = jtr - c, verts - c
        else:
            jtr, verts = jtr + th_trans.unsqueeze(1), verts + th_trans.unsqueeze(1)
        return verts * 1000, jtr * 1000
