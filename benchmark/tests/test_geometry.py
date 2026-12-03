"""Checks the distance code against trimesh (slow but trusted) and against hand-made cases.

Run from motion-gen/:  walking\\.venv\\Scripts\\python -m benchmark.tests.test_geometry
"""

import numpy as np
import trimesh

from benchmark.contact.geometry import TOUCHING, MeshIndex, Surface, point_triangle_distance


def test_point_triangle_vs_trimesh():
    rng = np.random.default_rng(0)
    tri = rng.normal(size=(1, 3, 3))
    mesh = trimesh.Trimesh(tri[0], [[0, 1, 2]], process=False)
    p = rng.normal(size=(5000, 3)) * 2
    _, ref, _ = trimesh.proximity.closest_point(mesh, p)
    d = point_triangle_distance(p, *[np.repeat(tri[:, k], len(p), 0) for k in range(3)])
    err = np.abs(d - ref).max()
    assert err < 1e-9, err
    print(f"point-triangle: max error vs trimesh {err:.1e} m on 5000 points")


def test_mesh_index_vs_trimesh():
    rng = np.random.default_rng(1)
    box = trimesh.creation.box((1.0, 0.5, 2.0))                   # big faces, so they get split
    idx = MeshIndex(box.vertices, box.faces, max_edge=0.04)
    p = rng.uniform(-0.6, 0.6, size=(3000, 3)) * [1.2, 1.5, 1.1]
    _, ref, _ = trimesh.proximity.closest_point(box, p)
    cap = 0.05
    d = idx.distance(p, cap)
    near = ref <= cap
    err = np.abs(d[near] - ref[near]).max()
    assert err < 1e-9, err
    assert np.isinf(d[~near]).all()
    print(f"mesh index: {near.sum()} points within 5 cm, max error {err:.1e} m, all others inf")


def test_surface_distance():
    a = trimesh.creation.icosphere(subdivisions=3, radius=0.03)     # an egg-sized ball
    b = trimesh.creation.box((0.3, 0.02, 0.3))                      # a plate-like slab, top at y=0.01
    idx = MeshIndex(b.vertices, b.faces)
    surf = Surface(a.vertices, a.faces, spacing=0.002)
    r_min = np.linalg.norm(a.vertices, axis=1).min()               # the ball's lowest point, roughly
    for gap in [0.02, 0.01, 0.005, 0.001, 0.0, -0.005, -0.02]:   # negative: sunk into the slab
        v = a.vertices + [0, 0.01 + 0.03 + gap, 0]
        d = surf.distance_to(v, idx, cap=0.05)
        expect = max(gap, 0.0)
        print(f"ball {gap * 1000:+5.1f} mm above slab -> distance {d * 1000:6.2f} mm")
        assert abs(d - expect) < 0.0015 + (0.03 - r_min), (gap, d)   # (crossing: stops at <= 0.5 mm)


def test_pruned_search_equals_brute_force():
    """MeshIndex.distance (k nearest, proven) and Surface.distance_to (pruned refinement)
    against a full search: every point split down to 2 mm, every triangle within reach."""
    rng = np.random.default_rng(2)
    b = trimesh.creation.annulus(r_min=0.1, r_max=0.14, height=0.04)        # a pan-like ring, thin parts
    idx = MeshIndex(b.vertices, b.faces, max_edge=0.03)
    a = trimesh.creation.capsule(height=0.06, radius=0.01)                  # a finger
    surf = Surface(a.vertices, a.faces, spacing=0.002)
    print(f"  finger surface: {len(surf.points(a.vertices))} points at 2 mm")
    worst, n_near, n_touch = 0.0, 0, 0
    for _ in range(40):
        R = trimesh.transformations.random_rotation_matrix(rng.random(3))[:3, :3]
        v = a.vertices @ R.T + rng.uniform(-0.17, 0.17, 3) * [1, 0.3, 1]
        pts = surf.points(v)
        per_point = idx._ball(pts, np.full(len(pts), 0.05))
        per_point[per_point > 0.05] = np.inf
        fast_pp = idx.distance(pts, 0.05)
        assert np.array_equal(np.isinf(per_point), np.isinf(fast_pp))
        fin = np.isfinite(per_point)
        assert np.abs(per_point[fin] - fast_pp[fin]).max(initial=0) < 1e-12
        brute = per_point.min()
        fast = surf.distance_to(v, idx, 0.05)
        if fast <= TOUCHING:                 # stopped early: proven touching, value within 0.5 mm
            assert brute <= fast + 1e-12, (brute, fast)
            n_touch += 1
            continue
        assert (np.isinf(brute) and np.isinf(fast)) or abs(brute - fast) < 1e-12, (brute, fast)
        if np.isfinite(brute):
            n_near += 1
            worst = max(worst, abs(brute - fast))
    print(f"pruned search: 40 random finger placements ({n_near} within 5 cm, {n_touch} touching), same as brute force (max diff {worst:.1e} m)")


def test_fcl_matches_reference():
    """FCL (the engine the detectors use) against our own search (exact on one side, 2 mm samples
    on the other): FCL is exact on both sides, so it may be up to ~1 mm lower, never higher."""
    from benchmark.contact import paths  # noqa: F401
    from brickenv import quat as Q
    from benchmark.contact.fcl_backend import FclMesh, distance, quat_to_matrix
    rng = np.random.default_rng(3)
    q = Q.normalize(rng.normal(size=4))
    v = rng.normal(size=(5, 3))
    assert np.allclose(Q.rotate(q[None], v), v @ quat_to_matrix(q).T), "quaternion convention"
    ring = trimesh.creation.annulus(r_min=0.1, r_max=0.14, height=0.04)
    finger = trimesh.creation.capsule(height=0.06, radius=0.01)
    idx = MeshIndex(ring.vertices, ring.faces, max_edge=0.03)
    surf = Surface(finger.vertices, finger.faces, spacing=0.002)
    fr = FclMesh(ring.vertices, ring.faces)
    ff = FclMesh(finger.vertices, finger.faces)
    n, worst = 0, 0.0
    for _ in range(300):
        q = Q.normalize(rng.normal(size=4))
        t = rng.uniform(-0.17, 0.17, 3) * [1, 0.3, 1]
        ref = surf.distance_to(Q.rotate(q[None], finger.vertices) + t, idx, 0.05)
        d = distance(ff.set_pose(q, t).obj, fr.set_pose(Q.IDENTITY, np.zeros(3)).obj)
        if np.isinf(ref):
            assert d > 0.05 - 1e-9, d
            continue
        n += 1
        assert d <= ref + 1e-9 and ref - d <= 0.0012, (d, ref)
        worst = max(worst, ref - d)
    print(f"FCL vs our search: {n} placements within 5 cm, FCL never higher, at most {worst * 1000:.2f} mm lower")


if __name__ == "__main__":
    test_point_triangle_vs_trimesh()
    test_mesh_index_vs_trimesh()
    test_surface_distance()
    test_pruned_search_equals_brute_force()
    test_fcl_matches_reference()
    print("all geometry tests passed")
