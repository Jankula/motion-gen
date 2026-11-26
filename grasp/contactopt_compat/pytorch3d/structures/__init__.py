import torch
import torch.nn.functional as F
from pytorch3d.structures import utils  # noqa: F401
from pytorch3d.structures.utils import list_to_padded


class Meshes:
    """A batch of triangle meshes, given as lists or as padded (B, V, 3) tensors."""

    def __init__(self, verts, faces):
        if torch.is_tensor(verts):
            verts = list(verts.unbind(0))
        if torch.is_tensor(faces):
            faces = list(faces.unbind(0))
        self._verts = [v.float() for v in verts]
        self._faces = [f.long() for f in faces]
        self._normals = None

    def to(self, device):
        return Meshes([v.to(device) for v in self._verts], [f.to(device) for f in self._faces])

    def verts_list(self):
        return self._verts

    def faces_list(self):
        return self._faces

    def num_verts_per_mesh(self):
        return torch.tensor([v.shape[0] for v in self._verts], dtype=torch.long)

    def verts_padded(self):
        return list_to_padded(self._verts, pad_value=0.0)

    def verts_normals_list(self):
        if self._normals is None:
            out = []
            for v, f in zip(self._verts, self._faces):
                vf = v[f]                                            # (F, 3, 3)
                fn = torch.cross(vf[:, 2] - vf[:, 1], vf[:, 0] - vf[:, 1], dim=1)
                n = torch.zeros_like(v)
                for k in range(3):
                    n = n.index_add(0, f[:, k], fn)
                out.append(F.normalize(n, eps=1e-6, dim=1))
            self._normals = out
        return self._normals

    def verts_normals_padded(self):
        return list_to_padded(self.verts_normals_list(), pad_value=0.0)
