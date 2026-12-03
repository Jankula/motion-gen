"""Exact surface-to-surface distance between triangle meshes, fast enough for whole motions.

Two pieces:

MeshIndex: one mesh, ready for "how far is this point from the surface?" queries. Big triangles
are split (the surface stays exactly the same) so that every triangle is small, and a KD-tree is
built over the triangle centres. For a query point, the 16 nearest triangles are tested with the
exact point-to-triangle distance (Ericson, Real-Time Collision Detection, 5.1.5). The answer is
proven when no other triangle can be closer; the rare points where that is not proven get a full
search. Points farther than the cap get inf.

Surface: the other side of a pair (a hand, or a moved object). Its distance to a MeshIndex is
found by refinement: measure the corners of the surface's triangles exactly, drop every triangle
that cannot hold a point closer than the best distance so far (a point on a triangle lies within
the triangle's longest edge of each corner), halve the rest along their longest edge, and repeat
until the pieces are at most `spacing` (2 mm) across. Once some point is proven within 0.5 mm
(TOUCHING), the search stops there: that is a touch at every tolerance we use. Where two surfaces cross (a finger inside
an egg, an egg sunk into a pan), corners land within about spacing/2 of the other surface, so
penetration reads as a distance near 0. We never need an "inside" test, which open iTHOR meshes
would not support anyway.

tests/test_geometry.py checks both against trimesh and against a brute-force search.
"""

import numpy as np
from scipy.spatial import cKDTree

TOUCHING = 0.0005    # once two surfaces are proven this close, stop refining: a touch at every tolerance


def point_triangle_distance(p, a, b, c):
    """Distances (N,) from points p (N, 3) to triangles (a, b, c), each (N, 3). Exact."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = _dot(ab, ap), _dot(ac, ap)
    bp = p - b
    d3, d4 = _dot(ab, bp), _dot(ac, bp)
    cp = p - c
    d5, d6 = _dot(ab, cp), _dot(ac, cp)
    vc = d1 * d4 - d3 * d2
    vb = d5 * d2 - d1 * d6
    va = d3 * d6 - d5 * d4

    # Inside the face region by default.
    denom = va + vb + vc
    denom = np.where(np.abs(denom) < 1e-30, 1e-30, denom)
    v = vb / denom
    w = vc / denom
    q = a + ab * v[:, None] + ac * w[:, None]

    def put(mask, value):
        nonlocal q
        if mask.any():
            q = np.where(mask[:, None], value, q)

    done = np.zeros(len(p), bool)
    # Order matters: vertex regions, then edge regions, then the face (already set).
    m = (d1 <= 0) & (d2 <= 0)
    put(m & ~done, a); done |= m
    m = (d3 >= 0) & (d4 <= d3)
    put(m & ~done, b); done |= m
    m = (d6 >= 0) & (d5 <= d6)
    put(m & ~done, c); done |= m
    m = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
    t = d1 / _safe(d1 - d3)
    put(m & ~done, a + ab * t[:, None]); done |= m
    m = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
    t = d2 / _safe(d2 - d6)
    put(m & ~done, a + ac * t[:, None]); done |= m
    m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)
    t = (d4 - d3) / _safe((d4 - d3) + (d5 - d6))
    put(m & ~done, b + (c - b) * t[:, None]); done |= m
    return np.linalg.norm(p - q, axis=1)


def _dot(x, y):
    return np.einsum("ij,ij->i", x, y)


def _safe(x):
    return np.where(np.abs(x) < 1e-30, 1e-30, x)


def clean(vertices, faces):
    """Drop degenerate (zero-area) triangles."""
    v = np.asarray(vertices, np.float64)
    f = np.asarray(faces, np.int64)
    area = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)
    return v, f[area > 1e-12]


def split_large(vertices, faces, max_edge):
    """Split triangles until no edge is longer than max_edge (the surface is unchanged)."""
    v, f = clean(vertices, faces)
    tris = v[f]
    done = []
    for _ in range(64):
        e = np.linalg.norm(tris - tris[:, [1, 2, 0]], axis=2)     # edge k runs from corner k to corner k+1
        big = e.max(1) > max_edge
        done.append(tris[~big])
        if not big.any():
            break
        # Halve only the longest edge: a long thin sliver then becomes a row of small triangles
        # (count grows with its length) instead of 4x more slivers per round.
        t, k = tris[big], e[big].argmax(1)
        r = np.arange(len(t))
        p0, p1, p2 = t[r, k], t[r, (k + 1) % 3], t[r, (k + 2) % 3]
        m = (p0 + p1) / 2
        tris = np.concatenate([np.stack([p0, m, p2], 1), np.stack([m, p1, p2], 1)])
    return np.concatenate(done)


class MeshIndex:
    """A mesh (vertices in its own frame) ready for capped point-to-surface distance queries."""

    def __init__(self, vertices, faces, max_edge=0.04, k=16):
        self.tris = split_large(vertices, faces, max_edge)
        self.centre = self.tris.mean(1)
        self.radius = np.linalg.norm(self.tris - self.centre[:, None], axis=2).max(1)
        self.r_max = float(self.radius.max()) if len(self.radius) else 0.0
        self.tree = cKDTree(self.centre)
        self.lo = self.tris.reshape(-1, 3).min(0)
        self.hi = self.tris.reshape(-1, 3).max(0)
        self.k = min(k, len(self.tris))

    def distance(self, points, cap):
        """Exact distance (N,) from each point to the surface; inf where it is more than cap.

        The k nearest triangle centres are tested exactly. The answer is proven when every other
        triangle is farther: the k-th centre's distance minus the largest triangle radius is at
        least the best found (or fewer than k centres lie within reach, so all were tested).
        Points not proven with 16 neighbours are tried with 128, then 1024 (all vectorised); a
        full search of every triangle within reach is the last resort."""
        points = np.asarray(points, np.float64)
        out = np.full(len(points), np.inf)
        if not len(points) or not len(self.tris):
            return out
        near = ((points >= self.lo - cap) & (points <= self.hi + cap)).all(1)
        todo = np.flatnonzero(near)
        best = np.full(len(points), np.inf)
        for k in (self.k, 128, 1024):
            if not len(todo):
                break
            k = min(k, len(self.tris))
            proven, d = self._knn(points[todo], k, np.minimum(best[todo], cap))
            best[todo] = np.minimum(best[todo], d)
            todo = todo[~proven]
            if k == len(self.tris):              # every triangle was tested
                todo = todo[:0]
        if len(todo):
            best[todo] = np.minimum(best[todo], self._ball(points[todo], np.minimum(best[todo], cap)))
        out[near] = best[near]
        out[out > cap] = np.inf
        return out

    def _knn(self, points, k, limit):
        """Exact distance to the k nearest triangles (by centre), and whether that is proven to be
        the distance to the whole surface (up to `limit`)."""
        limit = np.broadcast_to(np.asarray(limit, np.float64), (len(points),))
        dk, tk = self.tree.query(points, k=k, distance_upper_bound=float(limit.max(initial=0.0)) + self.r_max)
        dk, tk = dk.reshape(len(points), -1), tk.reshape(len(points), -1)
        best = np.full(len(points), np.inf)
        r, c = np.nonzero(np.isfinite(dk))
        for s in range(0, len(r), 400_000):                          # bound memory
            r_, c_ = r[s:s + 400_000], c[s:s + 400_000]
            T = self.tris[tk[r_, c_]]
            np.minimum.at(best, r_, point_triangle_distance(points[r_], T[:, 0], T[:, 1], T[:, 2]))
        proven = ~np.isfinite(dk[:, -1]) | (dk[:, -1] - self.r_max >= np.minimum(best, limit))
        return proven, best

    def min_distance(self, points, limit):
        """Smallest exact distance from any of the points (inf if more than limit). Points are
        taken nearest first, in chunks, and each chunk only needs to beat the best so far."""
        points = np.asarray(points, np.float64)
        if not len(points):
            return np.inf
        lb, ub = self.bounds(points, limit)
        best = min(float(ub.min()), limit)
        order = np.argsort(lb)
        for s in range(0, len(order), 1024):
            c = order[s:s + 1024]
            c = c[lb[c] < best]
            if not len(c):
                break
            d = self.distance(points[c], best)
            if len(d):
                best = min(best, float(d.min()))
        exact = best if best < limit or np.isfinite(ub).any() and float(ub.min()) <= limit else np.inf
        return exact

    def bounds(self, points, reach):
        """Cheap lower and upper bounds (N,) of each point's distance, from the k nearest triangle
        centres only: ub is the exact distance to the nearest of those k triangles; every other
        triangle is at least (k-th centre distance - r_max) away, so lb = min(ub, that). Points
        with nothing within reach get lb = ub = inf."""
        points = np.asarray(points, np.float64)
        lb = np.full(len(points), np.inf)
        ub = np.full(len(points), np.inf)
        if not len(points) or not len(self.tris):
            return lb, ub
        dk, tk = self.tree.query(points, k=self.k, distance_upper_bound=reach + self.r_max)
        dk, tk = dk.reshape(len(points), -1), tk.reshape(len(points), -1)
        ok = np.isfinite(dk)
        if ok.any():
            r, c = np.nonzero(ok)
            T = self.tris[tk[r, c]]
            np.minimum.at(ub, r, point_triangle_distance(points[r], T[:, 0], T[:, 1], T[:, 2]))
        rest = dk[:, -1] - self.r_max                    # inf when fewer than k centres are in reach
        lb = np.minimum(ub, np.maximum(rest, 0.0))
        return lb, ub

    def _ball(self, points, limit):
        """Exact distance by testing every triangle whose bounding sphere comes within `limit`."""
        out = np.full(len(points), np.inf)
        lists = self.tree.query_ball_point(points, limit + self.r_max)
        counts = np.fromiter((len(l) for l in lists), int, len(lists))
        if counts.sum() == 0:
            return out
        pi = np.repeat(np.arange(len(points)), counts)
        ti = np.fromiter((t for l in lists for t in l), int, int(counts.sum()))
        keep = np.linalg.norm(points[pi] - self.centre[ti], axis=1) - self.radius[ti] <= limit[pi]
        pi, ti = pi[keep], ti[keep]
        for s in range(0, len(pi), 400_000):                         # bound memory
            p_, t_ = pi[s:s + 400_000], ti[s:s + 400_000]
            T = self.tris[t_]
            np.minimum.at(out, p_, point_triangle_distance(points[p_], T[:, 0], T[:, 1], T[:, 2]))
        return out


def _bisect(bary, owner, k):
    """Halve each piece's edge k (barycentric pieces (n, 3, 3)): two pieces per piece."""
    r = np.arange(len(bary))
    p0, p1, p2 = bary[r, k], bary[r, (k + 1) % 3], bary[r, (k + 2) % 3]
    m = (p0 + p1) / 2
    return np.concatenate([np.stack([p0, m, p2], 1), np.stack([m, p1, p2], 1)]), np.concatenate([owner, owner])


class Surface:
    """A mesh surface (e.g. a skinned hand, or a moved object) whose distance to a MeshIndex is
    wanted. Nothing is precomputed: the search refines the surface where it matters.

    distance_to: start from the mesh's own triangles. Measure each piece's corners exactly. Every
    point of a piece lies within the piece's longest edge of each corner, so a piece whose nearest
    corner, minus that edge, is not closer than the best distance found so far (or the cap) can
    be dropped. The rest are halved along their longest edge, and so on, until the pieces' edges
    are at most `spacing`. The result is the smallest distance of any corner met: an exact
    distance of real surface points, at most about spacing/2 above the true surface distance
    (crossing surfaces read as about 0)."""

    def __init__(self, vertices, faces, spacing=0.002):
        _, self.faces = clean(vertices, faces)
        self.spacing = spacing

    def _corners(self, v, bary, owner):
        return np.einsum("nkw,nwd->nkd", bary, v[self.faces[owner]])

    def distance_to(self, vertices, index: MeshIndex, cap):
        v = np.asarray(vertices, np.float64)
        used = v[np.unique(self.faces)]
        if (used.min(0) > index.hi + cap).any() or (used.max(0) < index.lo - cap).any():
            return np.inf
        owner = np.arange(len(self.faces))
        bary = np.tile(np.eye(3), (len(owner), 1, 1))
        best = np.inf                         # an upper bound: some surface point is this close
        final = []                            # corners of pieces small enough to stop splitting
        for _ in range(64):
            pos = self._corners(v, bary, owner)                      # (n, 3, 3)
            el = np.linalg.norm(pos - pos[:, [1, 2, 0]], axis=2)
            emax = el.max(1)
            lb, ub = index.bounds(pos.reshape(-1, 3), cap + float(emax.max()))
            lb, ub = lb.reshape(-1, 3), ub.reshape(-1, 3)
            best = min(best, float(ub.min()))
            if best <= TOUCHING:
                return best
            keep = lb.min(1) - emax < min(best, cap)              # could hold a closer point
            small = emax <= self.spacing
            final.append(pos[keep & small].reshape(-1, 3))
            split = keep & ~small
            if not split.any():
                break
            bary, owner = _bisect(bary[split], owner[split], el[split].argmax(1))
        pts = np.concatenate(final) if final else np.zeros((0, 3))
        out = index.min_distance(pts, min(best, cap))
        return out if out <= cap else np.inf

    def points(self, vertices):
        """Every point the search could reach (all pieces split to `spacing`): for tests."""
        v = np.asarray(vertices, np.float64)
        owner = np.arange(len(self.faces))
        bary = np.tile(np.eye(3), (len(owner), 1, 1))
        out = []
        for _ in range(64):
            pos = self._corners(v, bary, owner)
            out.append(pos.reshape(-1, 3))
            el = np.linalg.norm(pos - pos[:, [1, 2, 0]], axis=2)
            big = el.max(1) > self.spacing
            if not big.any():
                break
            bary, owner = _bisect(bary[big], owner[big], el[big].argmax(1))
        return np.unique(np.round(np.concatenate(out), 12), axis=0)
