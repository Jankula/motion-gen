"""MotionBricks SOMA on the CPU: NVIDIA's ONNX model with a numpy port of its engine.

NVIDIA's engine (motionbricks/model/soma/engine.py) needs TensorRT and a recent NVIDIA
GPU. The ONNX file it builds from runs anywhere with ONNX Runtime. This module ports
the steps around the network one to one, from motionbricks/model/soma/kernels.py,
motionbricks/model/kernels.py and motionbricks/utils/pose_utils.py:

1. encode: compose the 4 context and 1-4 target poses to world space, turn them so the
   last context pose faces +X at the origin ("alignment"), and write root values,
   joint positions and 6D joint rotations into the input tensors;
2. inference: run the ONNX graph;
3. decode: drop 3 boundary frames at each end, rebuild local joint rotations from the
   predicted global ones, and undo the alignment;
4. endpoint correction: blend small corrections in, so the motion starts exactly at the
   last context pose and ends exactly at the first target pose.

Poses are local joint transforms on the full 77-joint SOMA skeleton, in SOMA model
space (Y up, meters): pos (J, 3) and XYZW quat (J, 4); Hips is joint 0 and carries the
world placement. Joints the model does not predict (fingers, eye ends) keep the
reference local transform during decoding and are then endpoint-corrected toward the
context and target, exactly like NVIDIA's engine.
"""

import json
import time
from dataclasses import dataclass, field

import numpy as np

from . import quat as Q
from .paths import SOMA_MANIFEST, SOMA_ONNX_FP32
from .soma_skeleton import FOOT_CONTACT_JOINTS, MODEL_JOINTS, Skeleton, soma_skeleton

SAMPLE_RATE = 30.0
POSES_PER_TOKEN = 4
MIN_TOKENS, MAX_TOKENS = 6, 16
BOUNDARY_FRAMES = POSES_PER_TOKEN - 1
DEFAULT_TOKEN_COUNTS = tuple(range(8, 15))   # NVIDIA's default: 8 to 14 tokens
HEADING_JOINTS = ("RightLeg", "LeftLeg")


def valid_frame_count(tokens):
    return tokens * POSES_PER_TOKEN - 2 * BOUNDARY_FRAMES


@dataclass
class GenerationConfig:
    allowed_token_counts: tuple = DEFAULT_TOKEN_COUNTS
    correct_generated_diff: bool = True
    heading_alignment: tuple = (1.0, 0.0)


@dataclass
class Generated:
    pos: np.ndarray            # (F, J, 3) local translations (root in world)
    quat: np.ndarray           # (F, J, 4) local rotations
    foot_contacts: np.ndarray  # (F, 4) left heel, left toe, right heel, right toe; 0..1
    tokens: int
    timing_ms: dict = field(default_factory=dict)

    @property
    def num_frames(self):
        return len(self.pos)


def _heading(right, left):
    """Heading angle from the two hip (leg) joint positions, as in training ("hips_pos")."""
    across = np.stack([right[..., 0] - left[..., 0], np.zeros_like(right[..., 0]), right[..., 2] - left[..., 2]], -1)
    n = np.linalg.norm(across, axis=-1, keepdims=True)
    across = across / np.maximum(n, 1e-12)
    fwd = np.cross(np.array([0.0, 1.0, 0.0]), across)
    h = np.arctan2(fwd[..., 0], fwd[..., 2])
    return np.where(n[..., 0] <= 1e-6, 0.0, h)


class MotionBricksCPU:
    """Generate SOMA motion from 4 context poses and 1-4 target poses, on the CPU."""

    def __init__(self, onnx_path=SOMA_ONNX_FP32, skeleton: Skeleton | None = None, threads: int | None = None):
        import onnxruntime as ort

        manifest = json.loads(SOMA_MANIFEST.read_text(encoding="utf-8"))
        assert tuple(manifest["joint_names"]) == MODEL_JOINTS, "model joint order changed"
        self.skel = skeleton or soma_skeleton()
        names = self.skel.names
        self.model_to_pose = np.array([names.index(n) for n in MODEL_JOINTS])
        assert self.model_to_pose[0] == 0
        # Like NVIDIA's _bind_pose_skeleton: a model joint is decoded only if its parent chain is mapped.
        self.pose_to_model = np.full(self.skel.num_joints, -1)
        for m, j in enumerate(self.model_to_pose):
            p = self.skel.parents[j]
            if p == -1 or self.pose_to_model[p] >= 0:
                self.pose_to_model[j] = m
        self.align_inputs = True   # only the self-test's bug control turns this off
        self.right_leg = names.index(HEADING_JOINTS[0])
        self.left_leg = names.index(HEADING_JOINTS[1])
        self.foot_joints = [names.index(n) for n in FOOT_CONTACT_JOINTS]

        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if threads:
            opts.intra_op_num_threads = threads
        t = time.perf_counter()
        self.session = ort.InferenceSession(str(onnx_path), opts, providers=["CPUExecutionProvider"])
        self.load_seconds = time.perf_counter() - t

    # ------------------------------------------------------------------ encode
    def _encode(self, ctx_pos, ctx_quat, tgt_pos, tgt_quat, cfg):
        J = len(MODEL_JOINTS)
        pos = np.concatenate([ctx_pos, tgt_pos])      # (8, Jfull, 3) local
        quat = np.concatenate([ctx_quat, tgt_quat])
        wpos, wquat = self.skel.fk(pos, quat)          # world, model space

        # Alignment: last context pose -> faces heading_alignment, hips over the origin, height kept.
        last = POSES_PER_TOKEN - 1
        cur = _heading(wpos[last, self.right_leg], wpos[last, self.left_leg])
        desired = np.arctan2(cfg.heading_alignment[0], cfg.heading_alignment[1])
        a_p = np.array([wpos[last, 0, 0], 0.0, wpos[last, 0, 2]])
        a_q = Q.yaw(cur - desired)
        if not self.align_inputs:
            a_p, a_q = np.zeros(3), Q.IDENTITY.copy()

        apos = Q.rotate_inv(a_q, wpos - a_p)                     # aligned positions
        aquat = Q.mul(Q.inv(a_q), wquat)                         # aligned rotations

        frames = np.arange(2 * POSES_PER_TOKEN)
        nxt = np.where(frames == last, frames, np.minimum(frames + 1, 2 * POSES_PER_TOKEN - 1))
        hips = apos[:, 0]
        head = _heading(apos[:, self.right_leg], apos[:, self.left_leg])
        dh = head[nxt] - head
        dh = np.arctan2(np.sin(dh), np.cos(dh))

        g = np.stack([hips[:, 0], hips[:, 1], hips[:, 2], np.cos(head), np.sin(head)], -1)
        l = np.stack([dh * SAMPLE_RATE, (hips[nxt, 0] - hips[:, 0]) * SAMPLE_RATE,
                      (hips[nxt, 2] - hips[:, 2]) * SAMPLE_RATE, hips[:, 1]], -1)
        root_ground = hips * np.array([1.0, 0.0, 1.0])
        jp = apos[:, self.model_to_pose[1:]] - root_ground[:, None]           # (8, 29, 3)
        jr = Q.to_6d(aquat[:, self.model_to_pose])                           # (8, 30, 6)
        local_poses = np.concatenate([jp.reshape(8, -1), jr.reshape(8, -1)], -1)
        assert local_poses.shape[1] == (J - 1) * 3 + J * 6 == 267
        return g, l, local_poses, (a_p, a_q)

    def _conditions(self, num_target, cfg):
        idx = np.arange(2 * POSES_PER_TOKEN)
        given = (idx < POSES_PER_TOKEN + num_target).astype(np.int32)
        local = given.copy()
        local[POSES_PER_TOKEN - 1] = 0
        local[POSES_PER_TOKEN + num_target - 1] = 0
        allowed = np.zeros(MAX_TOKENS - MIN_TOKENS + 1, np.int32)
        for c in cfg.allowed_token_counts:
            allowed[c - MIN_TOKENS] = 1
        return given, local, allowed

    # ------------------------------------------------------------------ decode
    def _decode(self, pred, tokens, align):
        J = len(MODEL_JOINTS)
        raw = tokens * POSES_PER_TOKEN
        F = max(0, raw - 2 * BOUNDARY_FRAMES)
        rows = pred[BOUNDARY_FRAMES:BOUNDARY_FRAMES + F]
        contacts = np.clip(rows[:, -4:], 0.0, 1.0)
        rot_off = 5 + (J - 1) * 3
        rot6 = rows[:, rot_off:rot_off + 6 * J].reshape(F, J, 6)
        gq = Q.from_6d(rot6[..., :3], rot6[..., 3:])             # (F, 30, 4) aligned global rotations
        a_p, a_q = align

        Jf = self.skel.num_joints
        pos = np.broadcast_to(self.skel.ref_pos, (F, Jf, 3)).copy()
        quat = np.broadcast_to(self.skel.ref_quat, (F, Jf, 4)).copy()
        hp, hq = Q.tf_mul(a_p, a_q, rows[:, 0:3], gq[:, 0])
        pos[:, 0], quat[:, 0] = hp, hq
        for j in range(1, Jf):
            m = self.pose_to_model[j]
            if m < 0:
                continue
            pm = self.pose_to_model[self.skel.parents[j]]
            quat[:, j] = Q.normalize(Q.mul(Q.inv(gq[:, pm]), gq[:, m]))
        return pos, quat, contacts

    # ------------------------------------------------------------------ endpoint correction
    def _correct(self, pos, quat, ctx_pos, ctx_quat, tgt_pos, tgt_quat):
        F = len(pos)
        if F < 2:
            return pos, quat
        w_end = (np.arange(F) / (F - 1))[:, None]
        w_start = 1.0 - w_end
        # Root: world-space position offset, rotation applied after the generated rotation.
        s_p = ctx_pos[-1, 0] - pos[0, 0]
        s_q = Q.mul(Q.inv(quat[0, 0]), ctx_quat[-1, 0])
        e_p = tgt_pos[0, 0] - pos[-1, 0]
        e_q = Q.mul(Q.inv(quat[-1, 0]), tgt_quat[0, 0])
        new_pos, new_quat = pos.copy(), quat.copy()
        new_quat[:, 0] = Q.normalize(Q.mul(Q.mul(quat[:, 0], Q.slerp_identity(s_q, w_start[:, 0])),
                                           Q.slerp_identity(e_q, w_end[:, 0])))
        new_pos[:, 0] = pos[:, 0] + s_p * w_start + e_p * w_end
        # Other joints: delta = inverse(generated) * guide, applied as transform * blend(identity, delta, w).
        sdp, sdq = Q.tf_mul(*Q.tf_inv(pos[0, 1:], quat[0, 1:]), ctx_pos[-1, 1:], ctx_quat[-1, 1:])
        edp, edq = Q.tf_mul(*Q.tf_inv(pos[-1, 1:], quat[-1, 1:]), tgt_pos[0, 1:], tgt_quat[0, 1:])
        p, q = pos[:, 1:], quat[:, 1:]
        ws, we = w_start[:, :, None], w_end[:, :, None]
        p, q = Q.tf_mul(p, q, sdp[None] * ws, Q.slerp_identity(sdq[None], ws[..., 0]))
        p, q = Q.tf_mul(p, q, edp[None] * we, Q.slerp_identity(edq[None], we[..., 0]))
        new_pos[:, 1:], new_quat[:, 1:] = p, Q.normalize(q)
        return new_pos, new_quat

    # ------------------------------------------------------------------ public
    def generate(self, ctx_pos, ctx_quat, tgt_pos, tgt_quat, cfg: GenerationConfig | None = None) -> Generated:
        """Generate the motion from the last context pose to the first target pose.

        ctx_*: 4 poses (4, J, 3/4). tgt_*: 1 to 4 poses. Returns 18-58 frames at 30 Hz;
        the first frame equals the last context pose and the last frame the first target
        pose (with endpoint correction on).
        """
        cfg = cfg or GenerationConfig()
        ctx_pos, ctx_quat = np.asarray(ctx_pos, float), np.asarray(ctx_quat, float)
        tgt_pos, tgt_quat = np.asarray(tgt_pos, float), np.asarray(tgt_quat, float)
        if tgt_pos.ndim == 2:
            tgt_pos, tgt_quat = tgt_pos[None], tgt_quat[None]
        assert len(ctx_pos) == POSES_PER_TOKEN, "context needs 4 poses (use seed_context for one pose)"
        n_tgt = len(tgt_pos)
        assert 1 <= n_tgt <= POSES_PER_TOKEN
        pad = [min(i, n_tgt - 1) for i in range(POSES_PER_TOKEN)]    # repeat the last target pose
        tp, tq = tgt_pos[pad], tgt_quat[pad]

        timing = {}
        t = time.perf_counter()
        g, l, lp, align = self._encode(ctx_pos, ctx_quat, tp, tq, cfg)
        given, local, allowed = self._conditions(n_tgt, cfg)
        feed = {
            "global_root_values": g[None].astype(np.float32),
            "local_root_values": l[None].astype(np.float32),
            "local_poses": lp[None].astype(np.float32),
            "has_global_root_values": given[None],
            "has_local_root_values": local[None],
            "has_local_poses": given[None].copy(),
            "allowed_pred_num_tokens": allowed[None],
        }
        timing["encode"] = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        pred, ntok = self.session.run(["pred_global_motions", "pred_num_tokens"], feed)
        timing["inference"] = (time.perf_counter() - t) * 1000
        tokens = int(ntok[0])
        if tokens not in cfg.allowed_token_counts:
            raise RuntimeError(f"model chose {tokens} tokens, outside {cfg.allowed_token_counts}")
        t = time.perf_counter()
        pos, quat, contacts = self._decode(pred[0].astype(np.float64), tokens, align)
        timing["decode"] = (time.perf_counter() - t) * 1000
        if cfg.correct_generated_diff:
            t = time.perf_counter()
            pos, quat = self._correct(pos, quat, ctx_pos, ctx_quat, tgt_pos, tgt_quat)
            timing["post_process"] = (time.perf_counter() - t) * 1000
        return Generated(pos, quat, contacts, tokens, timing)


def play_chain(engine, start_pos, start_quat, targets, early_frames=None, cfg=None, start_context=None):
    """Chain generations through a list of targets, as MotionBricks' Inbetweener does.

    targets: list of (pos, quat) with 1-4 poses each. early_frames: per target, how many
    frames before the end of each generation to move on to the next target ("Transition
    Early By"); 0 plays it to the end, so the character arrives at the target. The next
    context is always the last four poses that were played.

    Returns (pos, quat, contacts, segments) where segments lists (start_frame, frames, tokens, ms).
    """
    early_frames = early_frames or [0] * len(targets)
    ctx_p, ctx_q = start_context if start_context is not None else seed_context(start_pos, start_quat)
    out_p, out_q, out_c, segs = [ctx_p[-1:]], [ctx_q[-1:]], [np.ones((1, 4))], []
    for (tp, tq), early in zip(targets, early_frames):
        g = engine.generate(ctx_p, ctx_q, tp, tq, cfg)
        n = g.num_frames - int(early)                      # frames actually played
        start = sum(len(p) for p in out_p)
        out_p.append(g.pos[1:n]); out_q.append(g.quat[1:n]); out_c.append(g.foot_contacts[1:n])
        segs.append((start, n - 1, g.tokens, round(sum(g.timing_ms.values()), 1)))
        played_p = np.concatenate(out_p)[-POSES_PER_TOKEN:]
        played_q = np.concatenate(out_q)[-POSES_PER_TOKEN:]
        ctx_p, ctx_q = played_p.copy(), played_q.copy()
    return np.concatenate(out_p), np.concatenate(out_q), np.concatenate(out_c), segs


def seed_context(pos, quat):
    """Four context poses from one pose, as if the character had been holding it.

    This is what MotionBricks' own runtime does at the start (MotionRecorder.fill /
    seed_history_from_pose)."""
    return np.repeat(np.asarray(pos)[None], POSES_PER_TOKEN, 0), np.repeat(np.asarray(quat)[None], POSES_PER_TOKEN, 0)


def chain_context(gen: Generated):
    """The next context: the last four poses that were played."""
    return gen.pos[-POSES_PER_TOKEN:].copy(), gen.quat[-POSES_PER_TOKEN:].copy()


def pose_heading(pos, quat, skel: Skeleton | None = None):
    """Facing angle of a pose (radians, 0 = +Z, pi/2 = +X), from its hip joints as MotionBricks measures it."""
    skel = skel or soma_skeleton()
    wpos, _ = skel.fk(np.asarray(pos, float), np.asarray(quat, float))
    return _heading(wpos[..., skel.index(HEADING_JOINTS[0]), :], wpos[..., skel.index(HEADING_JOINTS[1]), :])


def face_pose(pos, quat, xz, heading_rad, skel: Skeleton | None = None):
    """Put a pose (or a window of poses) so its (last) hips stand over xz, facing heading_rad."""
    pos = np.asarray(pos, float)
    cur = pose_heading(pos, quat, skel)
    cur = cur.reshape(-1)[-1]
    return place_pose(pos, quat, xz, heading_rad - cur)


def place_pose(pos, quat, xz=(0.0, 0.0), yaw_rad=0.0):
    """Move a pose's root: turn it by yaw about the vertical line through its (last) hips, and move
    that line to xz. Height is kept.

    Works on (J,...) or (N, J, ...) poses. Only the root changes, like MotionBricks' place_target_poses."""
    pos, quat = np.array(pos, float), np.array(quat, float)
    r = Q.yaw(yaw_rad)
    root = pos[..., 0, :]
    centre = root * np.array([1.0, 0.0, 1.0])
    ref = centre.reshape(-1, 3)[-1] if centre.ndim > 1 else centre
    pos[..., 0, :] = Q.rotate(r, root - ref) + ref + (np.array([xz[0], 0.0, xz[1]]) - ref)
    quat[..., 0, :] = Q.mul(r, quat[..., 0, :])
    return pos, quat
