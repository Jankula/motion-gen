"""The SOMA-X body surface for MotionBricks motion.

SOMA-X and MotionBricks use the same 77-joint skeleton with the same joint frames, so a
MotionBricks pose (local joint rotations, hips position) poses the SOMA-X body directly,
with absolute_pose=True. Only the bone lengths differ: SOMA-X's neutral body is smaller than
the actor of MotionBricks' clips. We fit SOMA-X's global scale (torso) and its 60 limb and
finger scales to MotionBricks' skeleton, so the surface fits the bones the motion was made for.

Runs on the CPU (Warp's CPU backend). Loading takes about 12 s; posing 4,505 vertices about 0.04 s per frame.
"""

import warnings

import numpy as np

from .paths import DATA
from .soma_skeleton import Skeleton, load_clip, CLIP_DIR, soma_skeleton

SOMA_X_DATA = DATA / "soma-x"
FIT_CLIP = "locomotion/bs_1d_linear/Neutral_walk_forward_002__A057.bvh"
STAND_CLIP = "locomotion/idle/idle_loop_001__A268.bvh"


class SomaBody:
    def __init__(self, lod="low", skeleton: Skeleton | None = None, sole_lift=False):
        """sole_lift: raise the surface so the soles of a person standing in a real recording touch
        the floor (SOMA-X's soles lie about 1 cm lower than MotionBricks' foot joints; M01)."""
        import torch
        from soma import SOMALayer

        torch.set_grad_enabled(False)
        self.torch = torch
        self.skel = skeleton or soma_skeleton()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.layer = SOMALayer(data_root=str(SOMA_X_DATA), device="cpu", identity_model_type="soma",
                                   lod=lod, correctives_model_path=None)
        names = [str(n) for n in self.layer._public_joint_names][1:]
        if names != self.skel.names:
            raise ValueError("SOMA-X joints differ from MotionBricks' skeleton")
        self.faces = self.layer.faces.cpu().numpy().astype(np.int64) if hasattr(self.layer, "faces") else None
        self.fit = self._fit_bone_lengths()
        self.lift = 0.0
        if sole_lift:
            _, idle = load_clip(CLIP_DIR / STAND_CLIP)
            p, q = idle.frames_at([1.0])
            self.lift = -float(self.vertices(p, q)[0][:, 1].min())

    def _pose_torch(self, pos, quat):
        from scipy.spatial.transform import Rotation as R

        pos = np.asarray(pos, float).reshape(-1, self.skel.num_joints, 3)
        quat = np.asarray(quat, float).reshape(-1, self.skel.num_joints, 4)
        aa = R.from_quat(quat.reshape(-1, 4)).as_rotvec().reshape(len(quat), -1, 3)
        t = self.torch
        return t.tensor(aa, dtype=t.float32), t.tensor(pos[:, 0], dtype=t.float32)

    def _fit_bone_lengths(self):
        """Global scale from the hips-to-head length, then each limb scale as a length ratio."""
        _, clip = load_clip(CLIP_DIR / FIT_CLIP)
        p, q = clip.frames_at([2.0])
        aa, tr = self._pose_torch(p, q)
        target = self.skel.fk(p, q)[0][0]
        I = self.skel.index

        def joints(gs, sp):
            self.layer.prepare_identity(self.torch.zeros(1, 128), scale_params=sp, global_scale=gs)
            return self.layer.pose(aa, transl=tr, absolute_pose=True, apply_correctives=False, fk_only=True)["joints"][0].numpy()

        neutral = joints(1.0, None)
        gs = float(np.linalg.norm(target[I("Head")] - target[I("Hips")]) / np.linalg.norm(neutral[I("Head")] - neutral[I("Hips")]))
        scaled = joints(gs, None)
        ratios = []
        for a, b in self.layer.scale_param_segments:
            ls = np.linalg.norm(scaled[I(b)] - scaled[I(a)])
            ratios.append(np.linalg.norm(target[I(b)] - target[I(a)]) / ls if ls > 1e-6 else 1.0)
        sp = self.torch.tensor(ratios, dtype=self.torch.float32)[None]
        fitted = joints(gs, sp)
        err = np.linalg.norm(fitted - target, axis=1)
        err0 = np.linalg.norm(neutral - target, axis=1)
        return {"global_scale": round(gs, 4), "limb_scale_range": [round(float(min(ratios)), 3), round(float(max(ratios)), 3)],
                "joint_difference_before_cm": {"median": round(float(np.median(err0) * 100), 2), "max": round(float(err0.max() * 100), 2)},
                "joint_difference_after_cm": {"median": round(float(np.median(err) * 100), 2), "max": round(float(err.max() * 100), 2),
                                              "worst_joint": self.skel.names[int(err.argmax())]}}

    def joints(self, pos, quat, batch=256):
        """Joint positions (F, 77, 3) of the posed surface model. The surface keeps SOMA-X's own
        (fitted) segment lengths and is posed from the rotations alone, so its joints differ from
        MotionBricks' skeleton by 1-2 cm, depending on the pose (M03); use these when a hand must
        touch something."""
        aa, tr = self._pose_torch(pos, quat)
        out = [self.layer.pose(aa[i:i + batch], transl=tr[i:i + batch], absolute_pose=True, apply_correctives=False,
                               fk_only=True)["joints"].numpy() for i in range(0, len(aa), batch)]
        j = np.concatenate(out).astype(np.float64)
        j[..., 1] += self.lift
        return j

    def vertices(self, pos, quat, batch=64):
        """Body surface (F, V, 3) for MotionBricks poses pos (F, 77, 3), quat (F, 77, 4)."""
        aa, tr = self._pose_torch(pos, quat)
        out = []
        for i in range(0, len(aa), batch):
            o = self.layer.pose(aa[i:i + batch], transl=tr[i:i + batch], absolute_pose=True, apply_correctives=False)
            out.append(o["vertices"].numpy())
        v = np.concatenate(out).astype(np.float64)
        v[..., 1] += self.lift
        return v
