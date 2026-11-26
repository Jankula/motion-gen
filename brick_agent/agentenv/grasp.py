"""Grasp tool: the agent proposes a pose with a hand around an object; ContactOpt (Meta) makes the grasp.

1. The 21 hand points (wrist, and per finger three joints and the tip) of the agent's pose are
   taken from the SOMA-X hand, and the MANO hand model is fitted to them (pose in ContactOpt's
   15 PCA components, rotation, position, hand shape).
2. ContactOpt (contactopt_cpu.py) predicts where hand and object should touch and moves the MANO
   hand and fingers to touch there without going in.
3. The SOMA hand is fitted back: the wrist to MANO's palm (wrist and knuckles), then each finger
   joint turned so the finger runs through MANO's joints.
ContactOpt handles right hands only; a left hand is mirrored (object, hand) and mirrored back.

The result is saved under a name: the hand's place relative to the object (palm centre, palm
and finger directions in the object's frame) and the finger joint rotations. The pose tool takes
{"grasp": name} for a hand, and the motion tool closes the fingers to it. A ready whole-body pose
with this grasp (the agent's pose, the arm re-solved) is also made, named "<pose>+<grasp>".
"""

import time

import numpy as np

from brickenv import quat as Q

from . import contactopt_cpu as CO

FINGERS = ("Thumb", "Index", "Middle", "Ring", "Pinky")
CONTACT_MIN = 0.4                 # object points ContactOpt predicts in contact (0..1)
CURLS = np.arange(-10.0, 100.1, 5.0)   # finger closing tabulated (degrees, brickenv.hands.curl)
_MODELS = {}


def soma_keypoints(skel, wp, side):
    """21 points in ContactOpt/manopth order from SOMA joint positions wp (J, 3)."""
    I = skel.index
    pts = [wp[I(f"{side}Hand")]]
    for f in FINGERS:
        chain = ["Thumb1", "Thumb2", "Thumb3", "ThumbEnd"] if f == "Thumb" else [f"{f}2", f"{f}3", f"{f}4", f"{f}End"]
        pts += [wp[I(f"{side}Hand{c}")] for c in chain]
    return np.array(pts)


def kabsch(a, b):
    """Rotation R and translation t with R a + t ~ b (rows are points)."""
    ca, cb = a.mean(0), b.mean(0)
    H = (a - ca).T @ (b - cb)
    U, _, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ np.diag([1, 1, d]) @ U.T
    return R, cb - R @ ca


def models():
    if "mano" not in _MODELS:
        if not CO.mano_files_present():
            raise RuntimeError(f"MANO model files are missing: put MANO_RIGHT.pkl in {CO.MANO_DIR / 'models'} "
                               "(download 'Models & Code' from https://mano.is.tue.mpg.de/)")
        _MODELS["mano"] = CO.ManoLayer()
        _MODELS["net"] = CO.load_deepcontact()
    return _MODELS["mano"], _MODELS["net"]


def fit_mano(mano, kp, iters=400):
    """MANO (right) parameters whose 21 joints match kp (21, 3) in metres: pose (18,), beta (10,), mTc (4, 4)."""
    import torch
    with torch.enable_grad():                       # the body model switches gradients off globally
        return _fit_mano(mano, kp, iters)


def _fit_mano(mano, kp, iters):
    import torch
    with torch.no_grad():
        _, j0 = CO.forward_mano(mano, torch.zeros(1, 18), torch.zeros(1, 10), [CO.eyes(4, 1)])
    palm = [0, 5, 9, 13, 17]
    R, t = kabsch(j0[0, palm].numpy(), kp[palm])
    from scipy.spatial.transform import Rotation
    rot0 = Rotation.from_matrix(R).as_rotvec()
    # MANO turns about its root joint J0 (not the origin): put the translation so the wrist lands right
    pose = torch.zeros(1, 18)
    pose[0, :3] = torch.tensor(rot0, dtype=torch.float32)
    pca = torch.zeros(1, 15, requires_grad=True)
    rot = torch.tensor(rot0, dtype=torch.float32)[None].clone().requires_grad_(True)
    beta = torch.zeros(1, 10, requires_grad=True)
    trans = torch.zeros(1, 3, requires_grad=True)
    target = torch.tensor(kp, dtype=torch.float32)[None]
    opt = torch.optim.Adam([pca, rot, beta, trans], lr=0.02)
    with torch.no_grad():
        _, j = CO.forward_mano(mano, torch.cat([rot, pca], 1), beta, [CO.eyes(4, 1)])
        trans += target[:, 0] - j[:, 0]
    for _ in range(iters):
        opt.zero_grad()
        T = CO.eyes(4, 1).clone()
        T[:, :3, 3] = trans
        _, j = CO.forward_mano(mano, torch.cat([rot, pca], 1), beta, [T])
        loss = ((j - target) ** 2).sum(2).mean() + 1e-5 * (pca ** 2).sum() + 1e-5 * (beta ** 2).sum()
        loss.backward()
        opt.step()
    T = np.eye(4)
    T[:3, 3] = trans.detach().numpy()[0]
    err = float(torch.sqrt(((j - target) ** 2).sum(2)).mean())
    return np.concatenate([rot.detach().numpy()[0], pca.detach().numpy()[0]]), beta.detach().numpy()[0], T, err


def mirror(points, cx):
    p = np.array(points, float)
    p[..., 0] = 2 * cx - p[..., 0]
    return p


def object_mesh(server, oid, palm_centre, doors, objects):
    """The object's closed mesh in the room now, subdivided so ContactOpt, which samples vertices, sees
    the whole surface. For a door: its handle bar and the door face behind it, as closed shapes, 16 cm
    tall around the palm's height (M03's handle model; the door mesh itself is open pieces, whose
    inside and outside cannot be told apart)."""
    import trimesh
    w = server.world
    if oid in w.hinges:
        from dataclasses import replace

        from brickenv.m03_egg_to_pan import handle_piece
        h = w.hinges[oid]
        q, t = h.pose(float(doors.get(oid, 0.0)))
        palm_rest = Q.rotate(Q.inv(q), np.asarray(palm_centre, float) - t)
        h2 = replace(h, handle=np.array([h.handle[0], palm_rest[1], h.handle[2]]))
        bv, bf, sv, sf = handle_piece(w.door_rest[oid], h2)
        v = Q.rotate(np.asarray(q)[None], np.concatenate([bv, sv])) + t
        f = np.concatenate([bf, sf + len(bv)])
    else:
        w.set_state(doors, objects)
        o = w.scene.get(oid)
        v, f = o.vertices.copy(), o.faces.copy()
        w.rest_state()
    v2, f2 = trimesh.remesh.subdivide_to_size(v, f, max_edge=0.006, max_iter=8)
    return np.asarray(v2), np.asarray(f2)


def grasp_tool(server, args):
    """args: {"name", "object", "hand", "pose" (the agent's pose with this hand around the object),
    "restarts" (ContactOpt random restarts, default 4)}."""
    t0 = time.perf_counter()
    mano, net = models()
    name, oid, side, pose_name = args.get("name") or f"grasp_{len(server.grasps) + 1}", args["object"], args["hand"], args["pose"]
    sk, I = server.skel, server.skel.index
    p, q = server.poses[pose_name]
    doors, objects = server._doors_objects_now()
    wp_s = server.body.joints(p[None], q[None])[0]                  # the surface model's joints
    kp = soma_keypoints(sk, wp_s, side)
    palm_c, _, _ = server.hands.palm_world(p, q, side)
    ov, of = object_mesh(server, oid, palm_c, doors, objects)
    cx = float(ov[:, 0].mean())
    left = side == "Left"
    if left:
        kp_m, ov_m, of_m = mirror(kp, cx), mirror(ov, cx), of[:, ::-1].copy()
    else:
        kp_m, ov_m, of_m = kp, ov, of
    pose18, beta, mTc, fit_err = fit_mano(mano, kp_m)
    res = CO.run(mano, net, pose18, beta, mTc, ov_m, of_m, params={"rand_re": int(args.get("restarts", 4))})
    joints = mirror(res["joints"], cx) if left else res["joints"]
    mano_verts = mirror(res["verts"], cx) if left else res["verts"]
    contact_pts = ov_m[res["obj_sampled_idx"]][res["obj_contact_target"] > CONTACT_MIN]
    contact_pts = mirror(contact_pts, cx) if left else contact_pts
    # Our hand onto ContactOpt's result. Our hand is larger than MANO's and shaped differently, so
    # it is not put joint on joint: its wrist (6 values) and how far each finger closes (5 values)
    # are fitted so its skin touches the object where ContactOpt says the hand touches, stays near
    # ContactOpt's MANO hand, and does not go into the object.
    h = I(f"{side}Hand")
    palm_idx = [0, 5, 9, 13, 17]
    wq0 = sk.fk(p, q)[1][h]
    local = Q.rotate(Q.inv(wq0)[None], kp[palm_idx] - wp_s[h])
    R0, t0_ = kabsch(local, joints[palm_idx])                         # first guess: wrist and knuckles on MANO's
    fit = fit_soma_hand(server, p, q, side, R0, t0_, contact_pts, mano_verts, ov, of)
    rot_h, hand_pos_surface = fit["rot"], fit["pos"]
    fingers = {n: v.tolist() for n, v in fit["finger_q"].items()}
    # the hand's place relative to the object
    oq, ot = objects.get(oid, (Q.IDENTITY.copy(), np.zeros(3))) if oid not in server.world.hinges else \
        server.world.hinges[oid].pose(doors.get(oid, 0.0))
    fr = server.hands.frames[side]
    c_w = hand_pos_surface + Q.rotate(rot_h, fr.centre)
    n_w, f_w = Q.rotate(rot_h, fr.palm), Q.rotate(rot_h, fr.fingers)
    rec = {"object": oid, "hand": side, "fingers": fingers,
           "palm_centre_obj": Q.rotate(Q.inv(oq), c_w - ot).tolist(), "palm_facing_obj": Q.rotate(Q.inv(oq), n_w).tolist(),
           "fingers_pointing_obj": Q.rotate(Q.inv(oq), f_w).tolist(), "from_pose": pose_name}
    server.grasps[name] = rec
    # a ready pose with this grasp: the agent's pose, the arm re-solved to put the hand there
    ready = f"{pose_name}+{name}"
    pr = server.tool_pose({"name": ready, "base": pose_name, "hands": {side: {"grasp": name}}})
    settle = fit["report"]
    contact = _finger_contacts(server, ready, side, oid, doors, objects)
    miss = pr["solver"]["hands"][side]["palm_centre_error_cm"]
    out = {"name": name,
           "grasp": {**settle, "contactopt_loss": round(res["loss"], 4), "mano_fit_error_mm": round(fit_err * 1000, 1),
                     "palm_moved_from_your_pose_cm": round(float(np.linalg.norm(c_w - palm_c)) * 100, 1)},
           "ready_pose": {"name": ready, "palm_misses_grasp_cm": miss, "fingers_in_this_pose": contact,
                          "body_check": pr["body_check"]["verdict"], "collision_check": pr["collision_check"]},
           "seconds": round(time.perf_counter() - t0, 1)}
    if miss > 0.5:
        out["ready_pose"]["note"] = ("The arm cannot put the hand where the grasp is from this stance, so the fingers in this "
                                     "pose are off. Make a pose with a stance, a step or a lean that reaches it, with "
                                     f"hands: {{\"{side}\": {{\"grasp\": \"{name}\"}}}}.")
    if args.get("view", True):
        out["image"] = server.tool_view({"pose": ready, "views": [f"hand_{side.lower()}", "front", "right" if side == "Right" else "left"],
                                         "highlight": [oid]})["image"]
    return out


def _rot_between(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    c = np.cross(a, b)
    w = 1.0 + a @ b
    if w < 1e-8:
        perp = np.cross(a, [1.0, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1.0, 0])
        return Q.from_axis_angle(perp / np.linalg.norm(perp), np.pi)
    q = np.array([*c, w])
    return q / np.linalg.norm(q)


def _finger_contacts(server, pose_name, side, oid, doors, objects):
    """Per finger: the smallest distance of its skin to the object (negative: inside), in mm."""
    import pyvista as pv
    p, q = server.poses[pose_name]
    v = server.body.vertices(p[None], q[None])[0]
    mesh = _object_surface(server, oid, doors, objects, server.hands.palm_world(p, q, side)[0])
    out = {}
    for f in FINGERS:
        idx = server.hands.finger_verts[(side, f)]
        sd = pv.PolyData(v[idx]).compute_implicit_distance(mesh)["implicit_distance"]
        out[f] = round(float(np.min(sd)) * 1000, 1)
    return {"min_distance_mm": out, "touching": [f for f, d in out.items() if -5.0 <= d <= 3.0],
            "inside_more_than_5mm": [f for f, d in out.items() if d < -5.0]}


def _object_surface(server, oid, doors, objects, palm_centre=None):
    """The closed object surface the grasp is measured against (object_mesh; for a door, its handle near the palm)."""
    import pyvista as pv
    from brickenv.hands import outward
    v, f = object_mesh(server, oid, palm_centre if palm_centre is not None else np.zeros(3), doors, objects)
    return pv.PolyData.from_regular_faces(v, outward(v, f))


def fit_soma_hand(server, p, q, side, R0, t0, contact_pts, mano_verts, ov, of):
    """Fit our hand to ContactOpt's grasp: wrist rotation/position and one closing angle per finger.
    Each finger's skin is tabulated over its closing angle once (in the hand joint's frame), so the
    fit only moves points. Costs: object contact points far from the skin; skin inside the object
    (signed distance along the nearest object point's normal); far from ContactOpt's MANO hand."""
    from scipy.optimize import least_squares
    from scipy.spatial import cKDTree
    from scipy.spatial.transform import Rotation

    from brickenv.hands import outward

    from .contactopt_cpu import object_normals
    sk, I, hands, body = server.skel, server.skel.index, server.hands, server.body
    h = I(f"{side}Hand")
    finger_v = {f: hands.finger_verts[(side, f)] for f in FINGERS}
    all_f = np.concatenate(list(finger_v.values()))
    palm_v = np.setdiff1d(hands.hand_verts[side], all_f)
    # tables: skin in the hand joint's frame (the surface model's hand joint as origin)
    batch_q = np.stack([hands.curl(q, side, {f: c for f in FINGERS}) for c in CURLS])
    batch_p = np.repeat(p[None], len(CURLS), 0)
    V = body.vertices(batch_p, batch_q)
    Jh = body.joints(batch_p, batch_q)[:, h]
    wq = np.stack([sk.fk(batch_p[k], batch_q[k])[1][h] for k in range(len(CURLS))])
    loc = np.stack([Q.rotate(Q.inv(wq[k])[None], V[k] - Jh[k]) for k in range(len(CURLS))])
    palm_local = loc[0][palm_v]
    tables = {f: loc[:, finger_v[f]] for f in FINGERS}
    on = object_normals(ov, outward(ov, of))
    otree = cKDTree(ov)
    mtree = cKDTree(mano_verts)

    def hand_points(x):
        R = Rotation.from_rotvec(x[:3]).as_matrix() @ R0
        t = t0 + x[3:6]
        parts = [palm_local]
        for k, f in enumerate(FINGERS):
            c = float(np.clip(x[6 + k], CURLS[0], CURLS[-1]))
            i = min(int((c - CURLS[0]) // 5.0), len(CURLS) - 2)
            w = (c - CURLS[i]) / 5.0
            parts.append((1 - w) * tables[f][i] + w * tables[f][i + 1])
        return np.concatenate(parts) @ R.T + t

    def residuals(x):
        pts = hand_points(x)
        r = []
        if len(contact_pts):
            d, _ = cKDTree(pts).query(contact_pts)
            r.append(np.maximum(d - 0.002, 0.0) * 100.0 / np.sqrt(len(contact_pts)) * 3.0)
        _, idx = otree.query(pts)
        sd = ((pts - ov[idx]) * on[idx]).sum(1)
        r.append(np.maximum(-sd - 0.0015, 0.0) * 100.0 * 2.0)
        dm, _ = mtree.query(pts[::4])
        r.append(dm * 100.0 / np.sqrt(len(dm)) * 0.5)
        r.append(x[:3] * 2.0)
        return np.concatenate(r)

    x0 = np.concatenate([np.zeros(6), np.full(5, 30.0)])
    lo = np.concatenate([np.full(3, -1.0), np.full(3, -0.08), np.full(5, CURLS[0])])
    hi = np.concatenate([np.full(3, 1.0), np.full(3, 0.08), np.full(5, CURLS[-1])])
    sol = least_squares(residuals, x0, bounds=(lo, hi), method="trf", diff_step=1e-3, max_nfev=200)
    x = sol.x
    pts = hand_points(x)
    _, idx = otree.query(pts)
    sd = ((pts - ov[idx]) * on[idx]).sum(1)
    covered = cKDTree(pts).query(contact_pts)[0] if len(contact_pts) else np.zeros(0)
    import pyvista as pv
    exact = pv.PolyData(pts).compute_implicit_distance(pv.PolyData.from_regular_faces(ov, outward(ov, of)))["implicit_distance"]
    curls = {f: float(x[6 + k]) for k, f in enumerate(FINGERS)}
    qf = hands.curl(q, side, curls)
    finger_q = {n: qf[I(n)] for n in sk.names if n.startswith(f"{side}Hand") and n != f"{side}Hand" and not n.endswith("End")}
    R = Rotation.from_rotvec(x[:3]).as_matrix() @ R0
    return {"rot": Q.from_matrix(R), "pos": t0 + x[3:6], "finger_q": finger_q,
            "report": {"finger_closing_deg": {f: round(c, 1) for f, c in curls.items()},
                       "contact_points_predicted": int(len(contact_pts)),
                       "contact_points_reached_within_5mm": int((covered < 0.005).sum()),
                       "deepest_skin_in_object_mm": round(float(max(0.0, -exact.min())) * 1000, 1),
                       "deepest_by_the_fits_estimate_mm": round(float(max(0.0, -sd.min())) * 1000, 1),
                       "moved_from_contactopt_hand_mm": round(float(np.linalg.norm(x[3:6])) * 1000, 1),
                       "fit_evaluations": int(sol.nfev)}}
