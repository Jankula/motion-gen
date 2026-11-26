"""Minimal pure-PyTorch stand-in for the parts of PyTorch3D that ContactOpt uses.

PyTorch3D has no Windows pip wheel. ContactOpt only needs: knn_points, eyes,
Meshes (vertex lists, padding, vertex normals), list_to_padded,
euler_angles_to_matrix and random_rotations. Each follows the PyTorch3D
definition (normals: area-weighted face normals, normalised with eps 1e-6).
"""
from pytorch3d import ops, transforms, structures  # noqa: F401
