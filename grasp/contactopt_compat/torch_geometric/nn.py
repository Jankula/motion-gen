import math
import os
import torch


def _segments(batch):
    """Yield (batch value, start, end) for a sorted batch vector."""
    vals, counts = torch.unique_consecutive(batch, return_counts=True)
    start = 0
    for v, c in zip(vals.tolist(), counts.tolist()):
        yield v, start, start + c
        start += c


def fps(src, batch=None, ratio=0.5, random_start=True):
    if batch is None:
        batch = src.new_zeros(src.shape[0], dtype=torch.long)
    out = []
    with torch.no_grad():
        for _, s, e in _segments(batch):
            pts = src[s:e]
            n = e - s
            m = int(math.ceil(n * ratio))
            sel = torch.empty(m, dtype=torch.long)
            cur = int(torch.randint(n, (1,))) if random_start else 0
            dist = torch.full((n,), float('inf'), dtype=pts.dtype)
            for i in range(m):
                sel[i] = cur
                dist = torch.minimum(dist, ((pts - pts[cur]) ** 2).sum(1))
                cur = int(torch.argmax(dist))
            out.append(sel + s)
    return torch.cat(out).to(src.device)


def radius(x, y, r, batch_x=None, batch_y=None, max_num_neighbors=32, num_workers=1):
    """For each y point, the x points within r. Returns (row = y index, col = x index)."""
    nearest = os.environ.get('CO_RADIUS_MODE', 'first') == 'nearest'
    if batch_x is None:
        batch_x = x.new_zeros(x.shape[0], dtype=torch.long)
    if batch_y is None:
        batch_y = y.new_zeros(y.shape[0], dtype=torch.long)
    rows, cols = [], []
    with torch.no_grad():
        segx = {v: (s, e) for v, s, e in _segments(batch_x)}
        for v, sy, ey in _segments(batch_y):
            sx, ex = segx[v]
            d2 = torch.cdist(y[sy:ey], x[sx:ex]) ** 2
            within = d2 < r * r
            if nearest:
                d2m = torch.where(within, d2, torch.full_like(d2, float('inf')))
                k = min(max_num_neighbors, d2.shape[1])
                vals, idx = torch.topk(d2m, k, dim=1, largest=False)
                keep = torch.isfinite(vals)
                yi = torch.arange(ey - sy).unsqueeze(1).expand_as(idx)[keep]
                xi = idx[keep]
            else:
                rank = torch.cumsum(within.long(), dim=1)
                keep = within & (rank <= max_num_neighbors)
                yi, xi = keep.nonzero(as_tuple=True)
            rows.append(yi + sy)
            cols.append(xi + sx)
    return torch.cat(rows).to(x.device), torch.cat(cols).to(x.device)


def knn(x, y, k, batch_x=None, batch_y=None):
    """For each y point, its k nearest x points. Returns (row = y index, col = x index)."""
    if batch_x is None:
        batch_x = x.new_zeros(x.shape[0], dtype=torch.long)
    if batch_y is None:
        batch_y = y.new_zeros(y.shape[0], dtype=torch.long)
    rows, cols = [], []
    with torch.no_grad():
        segx = {v: (s, e) for v, s, e in _segments(batch_x)}
        for v, sy, ey in _segments(batch_y):
            sx, ex = segx[v]
            d2 = torch.cdist(y[sy:ey], x[sx:ex])
            kk = min(k, ex - sx)
            idx = torch.topk(d2, kk, dim=1, largest=False).indices
            rows.append(torch.arange(sy, ey).unsqueeze(1).expand(-1, kk).reshape(-1))
            cols.append(idx.reshape(-1) + sx)
    return torch.cat(rows).to(x.device), torch.cat(cols).to(x.device)


def _scatter_max(src, index, dim_size):
    out = src.new_zeros((dim_size, src.shape[1]))
    out = out.scatter_reduce(0, index.unsqueeze(1).expand_as(src), src, reduce='amax', include_self=False)
    return out


def _scatter_add(src, index, dim_size):
    out = src.new_zeros((dim_size, src.shape[1]))
    return out.index_add(0, index, src)


def global_max_pool(x, batch, size=None):
    n = int(batch.max()) + 1 if size is None else size
    return _scatter_max(x, batch, n)


def knn_interpolate(x, pos_x, pos_y, batch_x=None, batch_y=None, k=3, num_workers=1):
    with torch.no_grad():
        y_idx, x_idx = knn(pos_x, pos_y, k, batch_x=batch_x, batch_y=batch_y)
        diff = pos_x[x_idx] - pos_y[y_idx]
        sq = (diff * diff).sum(dim=-1, keepdim=True)
        w = 1.0 / torch.clamp(sq, min=1e-16)
    y = _scatter_add(x[x_idx] * w, y_idx, pos_y.size(0))
    return y / _scatter_add(w, y_idx, pos_y.size(0))


class PointConv(torch.nn.Module):
    """PointNet set-abstraction conv: max over neighbours j of local_nn([x_j, pos_j - pos_i])."""

    def __init__(self, local_nn=None, global_nn=None, **kwargs):
        super().__init__()
        self.local_nn = local_nn
        self.global_nn = global_nn

    def forward(self, x, pos, edge_index):
        pos_src, pos_dst = pos if isinstance(pos, tuple) else (pos, pos)
        src, dst = edge_index[0], edge_index[1]
        if os.environ.get('CO_PYG_SELF_LOOPS', '0') == '1':
            keep = src != dst
            loop = torch.arange(pos_dst.shape[0], device=src.device)
            src = torch.cat([src[keep], loop])
            dst = torch.cat([dst[keep], loop])
        msg = pos_src[src] - pos_dst[dst]
        if x is not None:
            msg = torch.cat([x[src], msg], dim=1)
        if self.local_nn is not None:
            msg = self.local_nn(msg)
        out = _scatter_max(msg, dst, pos_dst.shape[0])
        if self.global_nn is not None:
            out = self.global_nn(out)
        return out


PointNetConv = PointConv
