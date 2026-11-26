"""Minimal pure-PyTorch stand-in for the PyTorch-Geometric parts used by ContactOpt's PointNet++.

Needed: PointConv (old name of PointNetConv, max aggregation), fps, radius,
global_max_pool, knn_interpolate. The real versions need the compiled
torch_cluster / torch_scatter packages, which have no wheels for this torch.

Behaviour follows the CUDA kernels the network was trained with:
  * fps starts from a random point and takes ceil(ratio * N) points.
  * radius keeps neighbours with squared distance < r^2, the FIRST
    max_num_neighbors of them in index order (not the nearest ones).
Two switches (environment variables) let us test sensitivity to details we
cannot check against the original install:
  CO_RADIUS_MODE=nearest   keep the nearest 64 neighbours instead of the first 64
  CO_PYG_SELF_LOOPS=1      PyG>=1.6 PointConv quirk: remove edges with
                           source index == target index, then add edges (i, i)
"""
from torch_geometric import nn, data, datasets, transforms  # noqa: F401
