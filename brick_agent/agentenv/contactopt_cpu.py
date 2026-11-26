"""ContactOpt (Grady et al., CVPR 2021, github.com/facebookresearch/ContactOpt, MIT licence) on the CPU.

The method is Meta's, with their trained DeepContact network (checkpoints/deepcontact_checkpoint.pt
from their repository): DeepContact predicts where hand and object should touch, then the hand
pose (MANO, 15 PCA components, rotation, translation) is optimised so its contact matches,
without going into the object, from several random restarts. The functions below are their
code (deepcontact_net.py, pointnet.py, diffcontact.py, optimize_pose.py, hand_object.py,
util.py), with the parts that need libraries this laptop cannot install replaced:
- pytorch3d (knn_points, mesh normals, eyes, random rotations, euler_angles_to_matrix) and
  torch_geometric (fps, radius, PointConv, global_max_pool, knn_interpolate): written out in
  plain PyTorch below; the network keeps their parameter names, so the checkpoint loads as is;
- manopth's ManoLayer: a small MANO layer below (same joint order, millimetres, fingertip
  vertices), reading the MANO model with SOMA-X's loader (no chumpy).
Only right hands, as in ContactOpt; left hands are mirrored by the caller.
"""

import math
import os
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

CONTACTOPT_ROOT = Path(os.environ.get("CONTACTOPT_DIR", r"C:\Projects\contactopt"))
MANO_DIR = Path(__file__).resolve().parents[2] / "data" / "mano_v1_2" / "mano_v1_2"     # MANO "Models & Code" (licence: mano.is.tue.mpg.de)
SAMPLE_VERTS_NUM = 2048
NUM_BINS = 10
TIP_VERTS = [745, 317, 444, 556, 673]                      # manopth: thumb, index, middle, ring, pinky tips
JOINT_ORDER = [0, 13, 14, 15, 16, 1, 2, 3, 17, 4, 5, 6, 18, 10, 11, 12, 19, 7, 8, 9, 20]
CLOSE_FACES = [[92, 38, 122], [234, 92, 122], [239, 234, 122], [279, 239, 122], [215, 279, 122], [215, 122, 118],
               [215, 118, 117], [215, 117, 119], [215, 119, 120], [215, 120, 108], [215, 108, 79], [215, 79, 78],
               [215, 78, 121], [214, 215, 121]]
DEMO_DEFAULTS = {"lr": 0.01, "n_iter": 250, "w_cont_hand": 2.5, "ncomps": 15, "w_cont_asym": 2, "w_opt_trans": 0.3,
                 "w_opt_rot": 1.0, "w_opt_pose": 1.0, "caps_rad": 0.001, "cont_method": 0, "caps_top": 0.0005,
                 "caps_bot": -0.001, "w_pen_cost": 320, "pen_it": 0, "rand_re": 8, "rand_re_trans": 0.02, "rand_re_rot": 5,
                 "w_obj_rot": 0}


def mano_files_present():
    return (MANO_DIR / "models" / "MANO_RIGHT.pkl").exists()


# ---- small replacements for pytorch3d -----------------------------------------------------------------
def knn1(p, q):
    """For each point of p (B, N, 3) its nearest point of q (B, M, 3): (sq dist (B,N,1), idx (B,N,1), nn (B,N,1,3))."""
    d = torch.cdist(p, q)
    dist, idx = d.min(dim=2)
    nn_ = torch.gather(q, 1, idx.unsqueeze(2).expand(-1, -1, 3))
    return (dist ** 2).unsqueeze(2), idx.unsqueeze(2), nn_.unsqueeze(2)


def vertex_normals(verts, faces):
    """Area-weighted vertex normals, as pytorch3d's verts_normals_padded. verts (B, V, 3), faces (F, 3) long."""
    v0, v1, v2 = verts[:, faces[:, 0]], verts[:, faces[:, 1]], verts[:, faces[:, 2]]
    fn = torch.cross(v1 - v0, v2 - v0, dim=2)
    n = torch.zeros_like(verts)
    for k in range(3):
        n.index_add_(1, faces[:, k], fn)
    return F.normalize(n, dim=2, eps=1e-6)


def eyes(n, batch):
    return torch.eye(n).unsqueeze(0).repeat(batch, 1, 1)


def random_rotations(batch):
    q = F.normalize(torch.randn(batch, 4), dim=1)
    w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    return torch.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
                        2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                        2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], 1).view(batch, 3, 3)


def euler_zyx_to_matrix(e):
    """pytorch3d.transforms.euler_angles_to_matrix(e, 'ZYX'): R = Rz(e0) Ry(e1) Rx(e2)."""
    def rot(axis, a):
        c, s, o, z = torch.cos(a), torch.sin(a), torch.ones_like(a), torch.zeros_like(a)
        if axis == "X":
            m = [o, z, z, z, c, -s, z, s, c]
        elif axis == "Y":
            m = [c, z, s, z, o, z, -s, z, c]
        else:
            m = [c, -s, z, s, c, z, z, z, o]
        return torch.stack(m, -1).view(*a.shape, 3, 3)
    return rot("Z", e[:, 0]) @ rot("Y", e[:, 1]) @ rot("X", e[:, 2])


def rodrigues(r):
    """Axis-angle (N, 3) to rotation matrices (N, 3, 3)."""
    angle = torch.norm(r + 1e-8, dim=1, keepdim=True)
    axis = r / angle
    c, s = torch.cos(angle).unsqueeze(2), torch.sin(angle).unsqueeze(2)
    x, y, z = axis[:, 0], axis[:, 1], axis[:, 2]
    zeros = torch.zeros_like(x)
    K = torch.stack([zeros, -z, y, z, zeros, -x, -y, x, zeros], 1).view(-1, 3, 3)
    I = torch.eye(3).unsqueeze(0)
    return I + s * K + (1 - c) * (K @ K)


def batched_index_select(t, dim, inds):
    dummy = inds.unsqueeze(2).expand(inds.size(0), inds.size(1), t.size(2))
    return t.gather(dim, dummy)


# ---- MANO ------------------------------------------------------------------------------------------------
class ManoLayer(nn.Module):
    """MANO (right hand) with PCA pose, flat_hand_mean=False, output in millimetres, 21 joints in
    manopth's order (wrist, then thumb, index, middle, ring, pinky: 3 joints and the tip each)."""

    def __init__(self, ncomps=15):
        super().__init__()
        from soma.hand._smpl_family_loader import load_mano_pkl
        d = load_mano_pkl(MANO_DIR, "right", model_path=MANO_DIR / "models" / "MANO_RIGHT.pkl")
        t = lambda a: torch.tensor(np.asarray(a), dtype=torch.float32)
        self.register_buffer("v_template", t(d["v_template"]))
        self.register_buffer("shapedirs", t(d["shapedirs"]))
        self.register_buffer("posedirs", t(d["posedirs"]))
        self.register_buffer("J_regressor", t(d["J_regressor"]))
        self.register_buffer("weights", t(d["weights"]))
        self.register_buffer("hands_mean", t(d["hands_mean"]).view(1, 45))
        self.register_buffer("components", t(d["hands_components"])[:ncomps])
        kt = np.asarray(d["kintree_table"])
        self.parents = [-1] + [int(p) for p in kt[0, 1:]]
        self.th_faces = torch.tensor(np.asarray(d["faces"]), dtype=torch.long)
        self.ncomps = ncomps

    def forward(self, pose_coeffs, betas):
        B = pose_coeffs.shape[0]
        hand = pose_coeffs[:, 3:3 + self.ncomps] @ self.components + self.hands_mean
        full = torch.cat([pose_coeffs[:, :3], hand], 1).view(B * 16, 3)
        R = rodrigues(full).view(B, 16, 3, 3)
        v_shaped = self.v_template.unsqueeze(0) + torch.einsum("vck,bk->bvc", self.shapedirs, betas)
        J = torch.einsum("jv,bvc->bjc", self.J_regressor, v_shaped)
        pose_map = (R[:, 1:] - torch.eye(3)).reshape(B, -1)
        v_posed = v_shaped + torch.einsum("vcp,bp->bvc", self.posedirs, pose_map)
        G = [None] * 16
        top = lambda Rm, tv: torch.cat([torch.cat([Rm, tv.unsqueeze(2)], 2),
                                         torch.tensor([0, 0, 0, 1.0]).view(1, 1, 4).expand(B, 1, 4)], 1)
        G[0] = top(R[:, 0], J[:, 0])
        for i in range(1, 16):
            p = self.parents[i]
            G[i] = G[p] @ top(R[:, i], J[:, i] - J[:, p])
        G = torch.stack(G, 1)                                     # (B, 16, 4, 4)
        joints = G[:, :, :3, 3]
        rest = torch.einsum("bjrc,bjc->bjr", G[:, :, :3, :3], J)
        Gs = G.clone()
        Gs[:, :, :3, 3] = G[:, :, :3, 3] - rest
        T = torch.einsum("vj,bjrc->bvrc", self.weights, Gs)
        vh = torch.cat([v_posed, torch.ones(B, v_posed.shape[1], 1)], 2)
        verts = torch.einsum("bvrc,bvc->bvr", T, vh)[:, :, :3]
        tips = verts[:, TIP_VERTS]
        joints = torch.cat([joints, tips], 1)[:, JOINT_ORDER]
        return verts * 1000.0, joints * 1000.0


def forward_mano(mano, pose, beta, tforms):
    """ContactOpt util.forward_mano: MANO in metres, then the 4x4 transforms."""
    B = pose.shape[0]
    verts, joints = mano(pose, beta)
    vh = torch.cat((verts / 1000, torch.ones(B, verts.shape[1], 1)), 2)
    jh = torch.cat((joints / 1000, torch.ones(B, joints.shape[1], 1)), 2)
    agg = torch.eye(4).reshape(1, 4, 4).repeat(B, 1, 1)
    for t in tforms:
        agg = torch.bmm(t, agg)
    return torch.bmm(agg, vh.permute(0, 2, 1)).permute(0, 2, 1)[:, :, :3], torch.bmm(agg, jh.permute(0, 2, 1)).permute(0, 2, 1)[:, :, :3]


def closed_faces(mano):
    return torch.cat([mano.th_faces, torch.tensor(CLOSE_FACES, dtype=torch.long)])


# ---- PointNet++ (torch_geometric parts in plain torch) ----------------------------------------------------
def fps(pos, batch, ratio):
    out = []
    for b in torch.unique(batch):
        idx = torch.nonzero(batch == b).squeeze(1)
        p = pos[idx]
        n = max(1, int(math.ceil(ratio * len(p))))
        sel = torch.zeros(n, dtype=torch.long)
        sel[0] = torch.randint(len(p), (1,))
        d = ((p - p[sel[0]]) ** 2).sum(1)
        for i in range(1, n):
            sel[i] = torch.argmax(d)
            d = torch.minimum(d, ((p - p[sel[i]]) ** 2).sum(1))
        out.append(idx[sel])
    return torch.cat(out)


def radius(x, y, r, batch_x, batch_y, max_num_neighbors=64):
    """For each point of y, up to max_num_neighbors points of x within r (same batch): (row: y index, col: x index)."""
    rows, cols = [], []
    for b in torch.unique(batch_y):
        iy = torch.nonzero(batch_y == b).squeeze(1)
        ix = torch.nonzero(batch_x == b).squeeze(1)
        d = torch.cdist(y[iy], x[ix])
        within = d <= r
        for k in range(len(iy)):
            c = torch.nonzero(within[k]).squeeze(1)[:max_num_neighbors]
            rows.append(torch.full((len(c),), int(iy[k])))
            cols.append(ix[c])
    return torch.cat(rows), torch.cat(cols)


class PointConv(nn.Module):
    """torch_geometric PointConv: max over neighbours j of local_nn([x_j, pos_j - pos_i])."""

    def __init__(self, local_nn):
        super().__init__()
        self.local_nn = local_nn

    def forward(self, x, pos, edge_index):
        pos_src, pos_dst = pos
        src, dst = edge_index
        msg = torch.cat([x[src], pos_src[src] - pos_dst[dst]], 1) if x is not None else pos_src[src] - pos_dst[dst]
        msg = self.local_nn(msg)
        out = torch.full((pos_dst.shape[0], msg.shape[1]), -1e30)
        out = out.scatter_reduce(0, dst.unsqueeze(1).expand(-1, msg.shape[1]), msg, reduce="amax", include_self=True)
        out[out == -1e30] = 0.0
        return out


def global_max_pool(x, batch):
    n = int(batch.max()) + 1
    out = torch.full((n, x.shape[1]), -1e30)
    return out.scatter_reduce(0, batch.unsqueeze(1).expand(-1, x.shape[1]), x, reduce="amax", include_self=True)


def knn_interpolate(x, pos_x, pos_y, batch_x, batch_y, k=3):
    out = torch.zeros(pos_y.shape[0], x.shape[1])
    for b in torch.unique(batch_y):
        iy = torch.nonzero(batch_y == b).squeeze(1)
        ix = torch.nonzero(batch_x == b).squeeze(1)
        d = torch.cdist(pos_y[iy], pos_x[ix]) ** 2
        kk = min(k, len(ix))
        dist, nb = d.topk(kk, dim=1, largest=False)
        w = 1.0 / torch.clamp(dist, min=1e-16)
        out[iy] = (x[ix][nb] * w.unsqueeze(2)).sum(1) / w.sum(1, keepdim=True)
    return out


class SAModule(nn.Module):
    def __init__(self, ratio, r, nn_):
        super().__init__()
        self.ratio, self.r = ratio, r
        self.conv = PointConv(nn_)

    def forward(self, x, pos, batch):
        idx = fps(pos, batch, ratio=self.ratio)
        row, col = radius(pos, pos[idx], self.r, batch, batch[idx], max_num_neighbors=64)
        edge_index = torch.stack([col, row], dim=0)
        x = self.conv(x, (pos, pos[idx]), edge_index)
        return x, pos[idx], batch[idx]


class GlobalSAModule(nn.Module):
    def __init__(self, nn_):
        super().__init__()
        self.nn = nn_

    def forward(self, x, pos, batch):
        x = global_max_pool(self.nn(torch.cat([x, pos], dim=1)), batch)
        return x, pos.new_zeros((x.size(0), 3)), torch.arange(x.size(0))


def MLP(ch):
    return nn.Sequential(*[nn.Sequential(nn.Linear(ch[i - 1], ch[i]), nn.ReLU(), nn.BatchNorm1d(ch[i])) for i in range(1, len(ch))])


class FPModule(nn.Module):
    def __init__(self, k, nn_):
        super().__init__()
        self.k, self.nn = k, nn_

    def forward(self, x, pos, batch, x_skip, pos_skip, batch_skip):
        x = knn_interpolate(x, pos, pos_skip, batch, batch_skip, k=self.k)
        if x_skip is not None:
            x = torch.cat([x, x_skip], dim=1)
        return self.nn(x), pos_skip, batch_skip


class Net(nn.Module):
    def __init__(self):
        super().__init__()
        NF, NC = 25, 10
        self.sa1_module = SAModule(0.2, 0.1, MLP([3 + NF, 64, 64, 128]))
        self.sa2_module = SAModule(0.25, 0.2, MLP([128 + 3, 128, 128, 256]))
        self.sa3_module = GlobalSAModule(MLP([256 + 3, 256, 512, 1024]))
        self.fp3_module = FPModule(1, MLP([1024 + 256, 256, 256]))
        self.fp2_module = FPModule(3, MLP([256 + 128, 256, 128]))
        self.fp1_module = FPModule(3, MLP([128 + NF, 128, 128, 128]))
        self.lin1, self.lin2, self.lin3 = nn.Linear(128, 128), nn.Linear(128, 128), nn.Linear(128, NC)

    def forward(self, x, pos, batch):
        sa0 = (x, pos, batch)
        sa1 = self.sa1_module(*sa0)
        sa2 = self.sa2_module(*sa1)
        sa3 = self.sa3_module(*sa2)
        fp3 = self.fp3_module(*sa3, *sa2)
        fp2 = self.fp2_module(*fp3, *sa1)
        x, _, _ = self.fp1_module(*fp2, *sa0)
        x = F.relu(self.lin1(x))
        x = self.lin2(x)
        return F.log_softmax(self.lin3(x), dim=-1)


class DeepContactNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.pointnet = Net()

    def forward(self, hand_verts, hand_feats, obj_verts, obj_feats):
        B = hand_verts.shape[0]
        tform = self.normalizing_tform(hand_verts, obj_verts)
        hv, ov = apply_tform(tform, hand_verts), apply_tform(tform, obj_verts)
        pos = torch.cat((hv, ov), 1)
        x = torch.cat((hand_feats, obj_feats), 1)
        N = pos.shape[1]
        batch = torch.arange(B).repeat_interleave(N)
        c = self.pointnet(x.view(-1, hand_feats.shape[2]), pos.view(B * N, -1), batch).view(B, N, 10)
        return {"contact_hand": c[:, :hand_verts.shape[1]], "contact_obj": c[:, hand_verts.shape[1]:]}

    @staticmethod
    def normalizing_tform(hand_verts, obj_verts):
        with torch.no_grad():
            oc, hc = obj_verts.mean(1), hand_verts.mean(1)
            x = F.normalize(hc - oc, dim=1)
            y = F.normalize(torch.cross(x, random_rotations(hand_verts.shape[0])[:, :3, 0], dim=1), dim=1)
            z = F.normalize(torch.cross(x, y, dim=1), dim=1)
            t = eyes(4, hand_verts.shape[0])
            t[:, :3, 0], t[:, :3, 1], t[:, :3, 2], t[:, :3, 3] = x, y, z, oc
            return torch.inverse(t)


def apply_tform(tform, verts):
    vh = torch.cat((verts, torch.ones(verts.shape[0], verts.shape[1], 1)), 2)
    return torch.bmm(tform, vh.permute(0, 2, 1)).permute(0, 2, 1)[:, :, :3]


def load_deepcontact():
    net = DeepContactNet()
    sd = torch.load(CONTACTOPT_ROOT / "checkpoints" / "deepcontact_checkpoint.pt", map_location="cpu", weights_only=True)
    net.load_state_dict(sd)
    net.eval()
    return net


def class_to_val(raw):
    return (torch.argmax(raw, dim=2) + 0.5) / NUM_BINS


# ---- DiffContact (diffcontact.py) ----------------------------------------------------------------------------
def capsule_sdf(mesh_verts, mesh_normals, query_points, query_normals, caps_rad, caps_top, caps_bot, foreach_on_mesh):
    if foreach_on_mesh:
        _, nearest_idx, nearest_pos = knn1(mesh_verts, query_points)
        capsule_tops = mesh_verts + mesh_normals * caps_top
        capsule_bots = mesh_verts + mesh_normals * caps_bot
        delta_top = nearest_pos[:, :, 0, :] - capsule_tops
        normal_dot = torch.sum(mesh_normals * batched_index_select(query_normals, 1, nearest_idx.squeeze(2)), dim=2)
    else:
        _, nearest_idx, nearest_pos = knn1(query_points, mesh_verts)
        cv = batched_index_select(mesh_verts, 1, nearest_idx.squeeze(2))
        cn = batched_index_select(mesh_normals, 1, nearest_idx.squeeze(2))
        capsule_tops = cv + cn * caps_top
        capsule_bots = cv + cn * caps_bot
        delta_top = query_points - capsule_tops
        normal_dot = torch.sum(query_normals * cn, dim=2)
    bot_to_top = capsule_bots - capsule_tops
    along = torch.sum(delta_top * bot_to_top, dim=2)
    sq = torch.sum(bot_to_top * bot_to_top, dim=2)
    h = torch.clamp(along / sq, 0, 1)
    dist = torch.norm(delta_top - bot_to_top * h.unsqueeze(2), dim=2)
    return dist / caps_rad, normal_dot


def sdf_to_contact(sdf, method=0):
    c = 1 / (sdf + 0.0001)
    return torch.clamp(c, 0.0, 1.0)


def calculate_contact_capsule(hand_verts, hand_normals, object_verts, object_normals, caps_top=0.0005, caps_bot=-0.0015, caps_rad=0.001):
    sdf_obj, _ = capsule_sdf(object_verts, object_normals, hand_verts, hand_normals, caps_rad, caps_top, caps_bot, True)
    sdf_hand, _ = capsule_sdf(object_verts, object_normals, hand_verts, hand_normals, caps_rad, caps_top, caps_bot, False)
    return sdf_to_contact(sdf_obj).unsqueeze(2), sdf_to_contact(sdf_hand).unsqueeze(2)


def calculate_penetration_cost(hand_verts, object_verts, object_normals, allowable_pen=0.002):
    _, nearest_idx, _ = knn1(hand_verts, object_verts)
    cv = batched_index_select(object_verts, 1, nearest_idx.squeeze(2))
    cn = batched_index_select(object_normals, 1, nearest_idx.squeeze(2))
    d = torch.sum((hand_verts - cv) * cn, dim=2)
    return F.relu(-d - allowable_pen)


# ---- features (hand_object.py generate_pointnet_features) ----------------------------------------------------
def pointnet_features(hand_verts, hand_joints, hand_faces, obj_verts, obj_normals, obj_sampled_idx):
    """All numpy, one sample. Returns hand_feats (778, 25), obj_feats (2048, 25)."""
    hv = torch.tensor(hand_verts, dtype=torch.float32)[None]
    hn = vertex_normals(hv, torch.tensor(hand_faces, dtype=torch.long))[0].numpy()
    osv = obj_verts[obj_sampled_idx]
    osn = obj_normals[obj_sampled_idx]
    _, _, on = knn1(torch.tensor(osv, dtype=torch.float32)[None], hv)
    _, _, hn_ = knn1(hv, torch.tensor(osv, dtype=torch.float32)[None])
    obj_nearest, hand_nearest = on[0, :, 0].numpy(), hn_[0, :, 0].numpy()
    hc, oc = hand_verts.mean(0), obj_verts.mean(0)
    hvec = hand_nearest - hand_verts
    hand_feats = np.concatenate([np.ones((len(hand_verts), 1)), ((hand_verts - oc) * hn).sum(1, keepdims=True),
                                 np.linalg.norm(hvec, axis=1, keepdims=True), (hvec * hn).sum(1, keepdims=True),
                                 np.linalg.norm(hand_verts[:, None] - hand_joints[None], axis=2)], 1)
    ovec = obj_nearest - osv
    obj_feats = np.concatenate([np.zeros((len(osv), 1)), ((osv - hc) * osn).sum(1, keepdims=True),
                                np.linalg.norm(ovec, axis=1, keepdims=True), (ovec * osn).sum(1, keepdims=True),
                                np.linalg.norm(osv[:, None] - hand_joints[None], axis=2)], 1)
    return hand_feats.astype(np.float32), obj_feats.astype(np.float32)


def object_normals(verts, faces):
    n = vertex_normals(torch.tensor(verts, dtype=torch.float32)[None], torch.tensor(faces, dtype=torch.long))[0]
    n = F.normalize(n, dim=1, eps=1e-12)
    bad = (n * n).sum(1) < 0.8
    n[bad] = 0.6
    return n.numpy()


# ---- the optimisation (optimize_pose.py) ---------------------------------------------------------------------
def optimize_pose(mano, hand_pose, hand_beta, hand_mTc, obj_sampled_verts, obj_sampled_normals, hand_contact_target,
                  obj_contact_target, p):
    with torch.enable_grad():                       # gradients may be switched off globally by other code
        return _optimize_pose(mano, hand_pose, hand_beta, hand_mTc, obj_sampled_verts, obj_sampled_normals, hand_contact_target,
                              obj_contact_target, p)


def _optimize_pose(mano, hand_pose, hand_beta, hand_mTc, obj_sampled_verts, obj_sampled_normals, hand_contact_target,
                   obj_contact_target, p):
    B = hand_pose.shape[0]
    nc = p["ncomps"]
    opt = torch.zeros((B, nc + 9), requires_grad=True)
    optimizer = torch.optim.Adam([opt], lr=p["lr"], amsgrad=True)
    crit = nn.L1Loss(reduction="none")
    loss = None
    for it in range(p["n_iter"]):
        optimizer.zero_grad()
        pose = torch.cat([opt[:, 0:3] * p["w_opt_rot"], opt[:, 3:nc + 3] * p["w_opt_pose"]], dim=1)
        pose = pose.clone()
        pose[:, :18] = pose[:, :18] + hand_pose
        tform = eyes(4, B)
        tform[:, :3, 3] = opt[:, nc + 3:nc + 6] * p["w_opt_trans"]
        hv, _ = forward_mano(mano, pose, hand_beta, [hand_mTc, tform])
        hn = torch.zeros_like(hv)
        c_obj, c_hand = calculate_contact_capsule(hv, hn, obj_sampled_verts, obj_sampled_normals,
                                                  caps_top=p["caps_top"], caps_bot=p["caps_bot"], caps_rad=p["caps_rad"])
        so = obj_contact_target - c_obj
        lo = crit(so + F.relu(so) * p["w_cont_asym"], torch.zeros_like(so)).mean(dim=(1, 2))
        sh = hand_contact_target - c_hand
        lh = crit(sh + F.relu(sh) * p["w_cont_asym"], torch.zeros_like(sh)).mean(dim=(1, 2))
        loss = lo + lh * p["w_cont_hand"]
        if p["w_pen_cost"] > 0 and it >= p["pen_it"]:
            loss = loss + calculate_penetration_cost(hv, obj_sampled_verts, obj_sampled_normals).mean(dim=1) * p["w_pen_cost"]
        loss.mean().backward()
        optimizer.step()
    with torch.no_grad():
        pose = torch.cat([opt[:, 0:3] * p["w_opt_rot"], opt[:, 3:nc + 3] * p["w_opt_pose"]], dim=1)
        pose[:, :18] += hand_pose
        tform = eyes(4, B)
        tform[:, :3, 3] = opt[:, nc + 3:nc + 6] * p["w_opt_trans"]
        return pose, torch.bmm(tform, hand_mTc), loss.detach()


def run(mano, net, hand_pose, hand_beta, hand_mTc, obj_verts, obj_faces, params=None, seed=0, settle=True):
    """ContactOpt for one hand and one object (numpy in, numpy out; metres).
    hand_pose (18,) = 3 axis-angle + 15 PCA; hand_beta (10,); hand_mTc (4, 4). Returns dict."""
    p = {**DEMO_DEFAULTS, **(params or {})}
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    obj_n = object_normals(obj_verts, obj_faces)
    idx = rng.integers(0, len(obj_verts), SAMPLE_VERTS_NUM)
    hp = torch.tensor(hand_pose, dtype=torch.float32)[None]
    hb = torch.tensor(hand_beta, dtype=torch.float32)[None]
    ht = torch.tensor(hand_mTc, dtype=torch.float32)[None]
    with torch.no_grad():
        hv, hj = forward_mano(mano, hp, hb, [ht])
    faces_c = closed_faces(mano).numpy()
    hf, of = pointnet_features(hv[0].numpy(), hj[0].numpy(), faces_c, obj_verts, obj_n, idx)
    osv = torch.tensor(obj_verts[idx], dtype=torch.float32)[None]
    osn = torch.tensor(obj_n[idx], dtype=torch.float32)[None]
    with torch.no_grad():
        out = net(hv, torch.tensor(hf)[None], osv, torch.tensor(of)[None])
    hct = class_to_val(out["contact_hand"]).unsqueeze(2)
    oct_ = class_to_val(out["contact_obj"]).unsqueeze(2)
    best = None
    for r in range(max(1, p["rand_re"])):
        mtc = ht.clone()
        if p["rand_re"] > 1:
            rr = euler_zyx_to_matrix(torch.randn((1, 3)) * p["rand_re_rot"] / 180 * np.pi)
            mtc[:, :3, :3] = torch.bmm(rr, mtc[:, :3, :3])
            mtc[:, :3, 3] += torch.randn((1, 3)) * p["rand_re_trans"]
        pose, mtc_out, loss = optimize_pose(mano, hp, hb, mtc, osv, osn, hct, oct_, p)
        if best is None or float(loss[0]) < best[2]:
            best = (pose, mtc_out, float(loss[0]))
    pose, mtc_out, loss = best
    # Our addition: a short last round from the best result with a much higher cost for going into
    # the object (ContactOpt leaves 8-11 mm of overlap on its demo and on an egg); contact terms stay.
    if settle:
        pose, mtc_out, loss_s = optimize_pose(mano, pose[:, :18], hb, mtc_out, osv, osn, hct, oct_,
                                              {**p, "n_iter": 120, "lr": 0.003, "w_pen_cost": 3000})
    with torch.no_grad():
        v, j = forward_mano(mano, pose, hb, [mtc_out])
    return {"pose": pose[0].numpy(), "mTc": mtc_out[0].numpy(), "loss": loss, "verts": v[0].numpy(), "joints": j[0].numpy(),
            "hand_contact_target": hct[0, :, 0].numpy(), "obj_contact_target": oct_[0, :, 0].numpy(), "obj_sampled_idx": idx,
            "faces": faces_c}
