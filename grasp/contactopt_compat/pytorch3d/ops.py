from collections import namedtuple
import torch

_KNN = namedtuple('KNN', ['dists', 'idx', 'knn'])


def knn_points(p1, p2, lengths1=None, lengths2=None, K=1, return_nn=False, return_sorted=True, **kw):
    """For each point of p1 (B, P1, 3) find its K nearest points in p2 (B, P2, 3).

    Like PyTorch3D: dists are SQUARED distances, and gradients flow through
    dists and through the gathered neighbours (the index search itself is not
    differentiable). Lengths are not supported (ContactOpt never passes them).
    """
    if lengths1 is not None or lengths2 is not None:
        raise NotImplementedError('lengths not supported in the compat knn_points')
    B, P1, _ = p1.shape
    idx_chunks = []
    with torch.no_grad():
        step = max(1, int(2e7 // max(1, p2.shape[1])))      # keep the distance matrix small
        for s in range(0, P1, step):
            d = torch.cdist(p1[:, s:s + step].float(), p2.float())
            if K == 1:      # min().indices is ~40x faster than topk (and 4x faster than argmin) on this CPU
                idx_chunks.append(d.min(dim=2, keepdim=True).indices)
            else:
                idx_chunks.append(torch.topk(d, K, dim=2, largest=False, sorted=True).indices)
    idx = torch.cat(idx_chunks, 1)                                    # (B, P1, K)
    nn = torch.gather(p2.unsqueeze(1).expand(B, P1, p2.shape[1], 3), 2,
                      idx.unsqueeze(3).expand(B, P1, K, 3)) if K > 1 else \
        torch.gather(p2, 1, idx[:, :, 0:1].expand(B, P1, 3)).unsqueeze(2)
    dists = ((p1.unsqueeze(2) - nn) ** 2).sum(3)
    return _KNN(dists=dists, idx=idx, knn=nn if return_nn else None)


def eyes(dim, N, device=None, dtype=torch.float32):
    return torch.eye(dim, device=device, dtype=dtype).unsqueeze(0).repeat(N, 1, 1)
