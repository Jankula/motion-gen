"""Where a person can walk and stand in a room: a floor map, a path planner and standing spots.

The map is a grid of 2.5 cm cells over the floor. A cell is blocked if any furniture or
object surface passes over it between ankle and head height (2 cm to 1.9 m), or if there is
no floor under it (outside the room). For every free cell we keep its clearance: the
distance to the nearest blocked cell. The person's hips may only go where the clearance is
at least the body radius.

Paths are shortest paths on this grid (A*), with a cost for passing close to furniture,
then pulled straight wherever a straight line keeps the clearance ("string pulling"):
people walk in straight lines and turn, they do not follow grid steps.
"""

import heapq
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from .ithor_scene import Scene

CELL = 0.025
BODY_HEIGHT_BAND = (0.02, 1.9)
WALK_RADIUS = 0.28        # hips path keeps this far from furniture: half shoulder width plus swinging arms
STAND_RADIUS = 0.30       # hips at a working spot; with the belly in front of the hips the body is about 15 cm from the edge
PREFERRED_CLEARANCE = 0.5
SHORTCUT_CLEARANCE = 0.45  # a straight shortcut keeps at least the clearance of the grid path it replaces, up to this


def sample_surface(v, f, spacing, rng, normals=False):
    """Random points on a triangle mesh, about `spacing` apart (at least one per triangle).

    With normals=True also returns each point's triangle normal (unit, sign as the mesh winds)."""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    cr = np.cross(b - a, c - a)
    area = 0.5 * np.linalg.norm(cr, axis=1)
    n = np.maximum(1, np.round(area / spacing ** 2)).astype(int)
    idx = np.repeat(np.arange(len(f)), n)
    u, w = rng.random(len(idx)), rng.random(len(idx))
    flip = u + w > 1
    u[flip], w[flip] = 1 - u[flip], 1 - w[flip]
    pts = a[idx] + u[:, None] * (b[idx] - a[idx]) + w[:, None] * (c[idx] - a[idx])
    if normals:
        return pts, cr[idx] / np.maximum(np.linalg.norm(cr[idx], axis=1, keepdims=True), 1e-12)
    return pts


@dataclass
class FloorMap:
    origin: np.ndarray        # (x, z) of cell (0, 0)
    blocked: np.ndarray       # (nx, nz) bool
    clearance: np.ndarray     # (nx, nz) meters to the nearest blocked cell
    floor_y: float

    def cell(self, xz):
        ij = np.floor((np.asarray(xz, float) - self.origin) / CELL).astype(int)
        return np.clip(ij, 0, np.array(self.blocked.shape) - 1)

    def xz(self, ij):
        return self.origin + (np.asarray(ij, float) + 0.5) * CELL

    def clearance_at(self, xz):
        ij = self.cell(xz)
        return self.clearance[ij[..., 0], ij[..., 1]]

    def reachable(self, start_xz, radius=WALK_RADIUS):
        """Cells the hips can reach from start_xz, keeping `radius` from furniture."""
        free = self.clearance >= radius
        lab, _ = ndimage.label(free)
        s = self.cell(start_xz)
        if not free[s[0], s[1]]:
            raise ValueError(f"start {start_xz} has only {self.clearance[s[0], s[1]]:.2f} m clearance")
        return lab == lab[s[0], s[1]]

    def walk_distance(self, start_xz, radius=WALK_RADIUS, leave=0.5):
        """Walking distance (m) of the hips from start_xz to every cell, around furniture (keeping
        `radius` from it); inf where it cannot be reached. A start closer to furniture than `radius`
        (a working spot) is left along a straight line to the free cells within `leave` m (M03)."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import dijkstra
        free = self.clearance >= radius
        cells = np.argwhere(free)
        idx = -np.ones(free.shape, int)
        idx[free] = np.arange(len(cells))
        rows, cols, w = [], [], []
        for di, dj in ((1, 0), (0, 1), (1, 1), (1, -1)):
            b = cells + np.array([di, dj])
            ok = (b[:, 0] < free.shape[0]) & (b[:, 1] >= 0) & (b[:, 1] < free.shape[1])
            a, b = cells[ok], b[ok]
            ok = free[b[:, 0], b[:, 1]]
            rows.append(idx[a[ok, 0], a[ok, 1]]); cols.append(idx[b[ok, 0], b[ok, 1]])
            w.append(np.full(int(ok.sum()), CELL * np.hypot(di, dj)))
        s = np.asarray(start_xz, float)
        d0 = np.linalg.norm(self.xz(cells) - s, axis=1)
        near = [k for k in np.flatnonzero(d0 < leave) if self.line_clear(s, self.xz(cells[k]), 0.05)]
        n = len(cells)
        rows.append(np.full(len(near), n)); cols.append(np.asarray(near, int)); w.append(d0[near])
        g = coo_matrix((np.concatenate(w), (np.concatenate(rows), np.concatenate(cols))), shape=(n + 1, n + 1))
        dist = dijkstra(g, directed=False, indices=n)
        out = np.full(free.shape, np.inf)
        out[free] = dist[:n]
        return out

    def line_clear(self, a, b, radius):
        n = max(2, int(np.linalg.norm(np.asarray(b) - np.asarray(a)) / (CELL / 2)) + 1)
        pts = np.linspace(a, b, n)
        return bool((self.clearance_at(pts) >= radius - 1e-9).all())


def build_floor_map(scene: Scene, rng_seed=0):
    rng = np.random.default_rng(rng_seed)
    fv, ff = scene.shell["Floor"]
    floor_pts = sample_surface(fv, ff, 0.01, rng)
    floor_y = float(np.percentile(floor_pts[:, 1], 99))        # the top of the floor slab
    lo = floor_pts[:, [0, 2]].min(0) - CELL
    hi = floor_pts[:, [0, 2]].max(0) + CELL
    shape = tuple(np.ceil((hi - lo) / CELL).astype(int))
    has_floor = np.zeros(shape, bool)
    ij = np.floor((floor_pts[:, [0, 2]] - lo) / CELL).astype(int)
    has_floor[ij[:, 0], ij[:, 1]] = True
    has_floor = ndimage.binary_closing(has_floor, iterations=2) & ndimage.binary_fill_holes(has_floor)
    blocked = ~has_floor
    parts = [o for o in scene.obstacles()] + [None]
    for o in parts:
        v, f = (scene.shell["Wall"] if o is None else (o.vertices, o.faces))
        p = sample_surface(v, f, 0.01, rng)
        p = p[(p[:, 1] > floor_y + BODY_HEIGHT_BAND[0]) & (p[:, 1] < floor_y + BODY_HEIGHT_BAND[1])]
        ij = np.floor((p[:, [0, 2]] - lo) / CELL).astype(int)
        ok = (ij >= 0).all(1) & (ij < np.array(shape)).all(1)
        blocked[ij[ok, 0], ij[ok, 1]] = True
    clearance = ndimage.distance_transform_edt(~blocked) * CELL
    return FloorMap(lo, blocked, clearance, floor_y)


def plan_path(fm: FloorMap, start_xz, goal_xz, radius=WALK_RADIUS):
    """Shortest path for the hips from start to goal, as a polyline (N, 2) of (x, z).

    Start and goal may lie closer to furniture than `radius` (working spots do); the path
    leaves and enters them along the straightest free line."""
    ok = fm.clearance >= radius
    s, g = tuple(fm.cell(start_xz)), tuple(fm.cell(goal_xz))
    ok[s], ok[g] = True, True
    for end in (s, g):                       # let the hips step out of a working spot
        e = np.array(end)
        best = None
        for r in range(1, int(0.6 / CELL)):
            lo_, hi_ = np.maximum(e - r, 0), np.minimum(e + r + 1, ok.shape)
            win = fm.clearance[lo_[0]:hi_[0], lo_[1]:hi_[1]] >= radius
            if win.any():
                cand = np.argwhere(win) + lo_
                best = cand[np.argmin(np.linalg.norm(cand - e, axis=1))]
                break
        if best is None:
            raise ValueError(f"no free floor near {fm.xz(e)}")
        for p in np.linspace(e, best, int(np.abs(best - e).max()) + 2).round().astype(int):
            ok[p[0], p[1]] = True
    penalty = 1 + 2.0 * np.clip((PREFERRED_CLEARANCE - fm.clearance) / PREFERRED_CLEARANCE, 0, 1)
    steps = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]
    dist = {s: 0.0}
    came = {}
    heap = [(0.0, s)]
    while heap:
        _, c = heapq.heappop(heap)
        if c == g:
            break
        for dx, dz in steps:
            n = (c[0] + dx, c[1] + dz)
            if not (0 <= n[0] < ok.shape[0] and 0 <= n[1] < ok.shape[1]) or not ok[n]:
                continue
            nd = dist[c] + np.hypot(dx, dz) * penalty[n]
            if nd < dist.get(n, np.inf):
                dist[n], came[n] = nd, c
                heapq.heappush(heap, (nd + np.hypot(n[0] - g[0], n[1] - g[1]), n))
    if g not in came and g != s:
        raise ValueError("no path")
    cells = [g]
    while cells[-1] != s:
        cells.append(came[cells[-1]])
    pts = fm.xz(np.array(cells[::-1]))
    pts[0], pts[-1] = start_xz, goal_xz
    return string_pull(fm, pts, radius)


def string_pull(fm: FloorMap, pts, radius, keep=SHORTCUT_CLEARANCE):
    """Replace grid steps by straight lines wherever the clearance allows.

    A shortcut may not pass closer to furniture than the grid path it replaces (the planner
    keeps away from furniture where it can), up to `keep`: otherwise every shortcut would
    graze the furniture corners at exactly the body radius."""
    clr = fm.clearance_at(pts)
    out, i = [pts[0]], 0
    while i < len(pts) - 1:
        j = len(pts) - 1
        while j > i + 1 and not _line_ok(fm, pts[i], pts[j], max(radius, min(keep, float(clr[i:j + 1].min()))),
                                         first=i == 0, last=j == len(pts) - 1):
            j -= 1
        out.append(pts[j])
        i = j
    return np.array(out)


def _line_ok(fm, a, b, radius, first, last):
    """Straight line test; the stretch next to a working spot may be as close as that spot itself."""
    n = max(2, int(np.linalg.norm(b - a) / (CELL / 2)) + 1)
    p = np.linspace(a, b, n)
    need = np.full(n, radius)
    t = np.linspace(0, 1, n) * np.linalg.norm(b - a)
    if first:
        need = np.minimum(need, fm.clearance_at(a) + t)
    if last:
        need = np.minimum(need, fm.clearance_at(b) + (t[-1] - t))
    return bool((fm.clearance_at(p) >= need - 1e-9).all())


def path_length(path):
    return float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum())


def point_along(path, d):
    """Point and walking direction (unit xz) at distance d along a polyline."""
    seg = np.diff(path, axis=0)
    ln = np.linalg.norm(seg, axis=1)
    cum = np.concatenate([[0], np.cumsum(ln)])
    i = int(np.clip(np.searchsorted(cum, d, side="right") - 1, 0, len(ln) - 1))
    u = (d - cum[i]) / ln[i]
    return path[i] + u * seg[i], seg[i] / ln[i]


def heading_of(direction_xz):
    """Facing angle (0 = +Z, pi/2 = +X) of a walking direction, as MotionBricks measures headings."""
    return float(np.arctan2(direction_xz[0], direction_xz[1]))


def standing_spot(fm: FloorMap, target_xz, reachable, radius=STAND_RADIUS, side_weight=0.5):
    """Where the hips should stand to work at target_xz, and the heading that faces it.

    Among the free cells the person can walk to (`reachable`, from FloorMap.reachable, so the
    inside of closed furniture never counts), take the one closest to the target, with a cost
    for standing off to the side of it along the furniture front: people stand straight in
    front of a fridge, not at an angle to it. Returns (xz, heading)."""
    ok = (fm.clearance >= radius) & ndimage.binary_dilation(reachable, iterations=int(np.ceil((WALK_RADIUS - radius) / CELL)) + 1)
    cand = np.argwhere(ok)
    xz = fm.xz(cand)
    to_target = np.asarray(target_xz) - xz
    d = np.linalg.norm(to_target, axis=1)
    gx, gz = np.gradient(fm.clearance)
    away = np.stack([gx[cand[:, 0], cand[:, 1]], gz[cand[:, 0], cand[:, 1]]], 1)       # away from the nearest furniture
    away /= np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1e-9)
    sideways = np.abs(to_target[:, 0] * away[:, 1] - to_target[:, 1] * away[:, 0])   # offset along the furniture front
    cost = d + side_weight * sideways
    k = int(np.argmin(cost))
    return xz[k], heading_of(to_target[k])
