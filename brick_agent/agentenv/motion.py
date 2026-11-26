"""Motion tool: the agent's motion for one task, built step by step from the end of the motion so far.

A step is one of:
- "pose": MotionBricks moves the person from where they are to a pose made with the pose tool
  (0.6 to 1.9 s; "seconds" picks the length). For a slower or more complex movement, use
  several poses in a row.
- "walk": MotionBricks walks along a path planned around the furniture (and the doors as they
  stand) to a spot, and stops facing a direction.
- "hold": the person keeps the last pose for a moment (closing the fingers, letting go).

What the hands do during a step (default: free, as MotionBricks moves them; "carry" if the hand
holds something):
- "free": as MotionBricks moves them;
- "reach": the hand travels on straight lines (through optional waypoints) from where it is to
  where the step's pose puts it, easing in and out; for reaching into a fridge or past an edge;
- "stay": the hand stays where it is in the room (while the fingers close or open);
- "carry": the hand keeps its place in front of the chest (it carries something);
- "door": the hand holds a door's handle and the door turns with it to `to_deg`.
The arm is then solved with the hinge IK, so the elbow only bends.

Fingers per step: close to a grasp (from the grasp tool) or open again, gradually over the step.
Objects: "grasp" attaches an object to a hand at the end of the step (it then moves with the
hand); "release" lets it go at the start of the step: it drops onto the surface under it. A door
let go of can "swing" to an angle.

After every change the whole draft is processed (feet locked, hands, fingers, objects, doors)
and checked (body check, collision check); the agent gets the problems with step names.
"""

import numpy as np
from scipy.ndimage import gaussian_filter1d

from brickenv import floor_plan as FP
from brickenv import quat as Q
from brickenv.foot_lock import standing_heights
from brickenv.ithor_scene import _heights_at
from brickenv.motionbricks_cpu import (MAX_TOKENS, MIN_TOKENS, POSES_PER_TOKEN, GenerationConfig, face_pose, pose_heading,
                                       valid_frame_count)
from brickenv.walk import Leg, Walk, Walker

from .footlock import lock_feet
from .ik import limb
from .world import FPS, MotionState

SIDES = ("Left", "Right")


def config_for(seconds=None):
    if not seconds:
        return None
    frames = seconds * FPS
    best = min(range(MIN_TOKENS, MAX_TOKENS + 1), key=lambda k: abs(valid_frame_count(k) - frames))
    return GenerationConfig(allowed_token_counts=tuple(t for t in (best - 1, best, best + 1) if MIN_TOKENS <= t <= MAX_TOKENS))


HOLD = GenerationConfig(allowed_token_counts=(6, 7, 8))


def smooth_ramp(n):
    t = np.linspace(0, 1, n)
    return 3 * t ** 2 - 2 * t ** 3


class Draft:
    """One task's motion in progress."""

    def __init__(self, tool, state: MotionState):
        self.tool, self.state = tool, state
        self.ctx = state.tail()
        J = state.pos.shape[1]
        self.raw_pos, self.raw_quat, self.raw_contacts = np.zeros((0, J, 3)), np.zeros((0, J, 4)), np.zeros((0, 4))
        self.steps = []                 # dicts: label, type, start, end, spec, ctx_before
        self.piece = None
        self.extra = {}

    @property
    def frames(self):
        return len(self.raw_pos)

    # ---- adding and removing steps -----------------------------------------------------------------
    def add(self, spec, poses):
        t = self.tool
        kind = spec.get("type", "pose")
        label = spec.get("label") or kind
        start, ctx0 = self.frames, (self.ctx[0].copy(), self.ctx[1].copy())
        # the walker needs the frame the step starts from (it looks where the hips are); it is dropped below
        walk = Walk(self.ctx[0][-1:].copy(), self.ctx[1][-1:].copy(), np.ones((1, 4)))
        if kind == "pose":
            name = spec["pose"]
            if name not in poses:
                raise ValueError(f"no pose named '{name}'; make it with the pose tool first")
            self.ctx = t.walker._play(walk, self.ctx, poses[name], label, cfg=config_for(spec.get("seconds")))
        elif kind == "hold":
            last = (self.ctx[0][-1], self.ctx[1][-1])
            n = max(1, int(round(spec.get("seconds", 0.6) / 0.6)))
            for _ in range(n):
                self.ctx = t.walker._play(walk, self.ctx, last, label, cfg=HOLD)
        elif kind == "walk":
            w = spec["walk"]
            doors = self.doors_now()
            fm = t.world.floor_map(doors)
            here = t.skel.fk(self.ctx[0][-1], self.ctx[1][-1])[0][0, [0, 2]]
            pts = [here] + [np.asarray(v, float) for v in w.get("via", [])] + [np.asarray(w["to_xz"], float)]
            path = np.concatenate([FP.plan_path(fm, a, b)[(1 if k else 0):] for k, (a, b) in enumerate(zip(pts[:-1], pts[1:]))])
            heading = float(pose_heading(self.ctx[0][-1], self.ctx[1][-1], t.skel))
            leg = Leg(label, path, np.radians(w["facing_deg"]), pause=False, floor=fm)
            self.ctx = t.walker.leg(walk, self.ctx, leg, heading)
            self.extra.setdefault("paths", {})[label] = np.round(path, 3).tolist()
        else:
            raise ValueError(f"unknown step type '{kind}' (pose, walk, hold)")
        self.raw_pos = np.concatenate([self.raw_pos, walk.pos[1:]])
        self.raw_quat = np.concatenate([self.raw_quat, walk.quat[1:]])
        self.raw_contacts = np.concatenate([self.raw_contacts, walk.contacts[1:]])
        self.steps.append({"label": label, "type": kind, "start": start, "end": self.frames, "spec": spec, "ctx_before": ctx0})
        self.piece = None
        return self.steps[-1]

    def undo(self, n=1):
        for _ in range(min(n, len(self.steps))):
            s = self.steps.pop()
            self.raw_pos, self.raw_quat, self.raw_contacts = self.raw_pos[:s["start"]], self.raw_quat[:s["start"]], self.raw_contacts[:s["start"]]
            self.ctx = s["ctx_before"]
        self.piece = None

    def doors_now(self):
        if self.piece is not None and self.piece.frames:
            return self.piece.doors_at(-1)
        if self.steps:
            self.process()
            return self.piece.doors_at(-1) if self.piece.frames else self.state.doors_at(-1)
        return self.state.doors_at(-1)

    # ---- processing ----------------------------------------------------------------------------------
    def process(self):
        """Feet, hands, fingers, objects and doors over the whole draft. Returns the processed piece."""
        t = self.tool
        sk, I, fk = t.skel, t.skel.index, t.fk
        F = self.frames
        st = self.state
        if F == 0:
            self.piece = MotionState(np.zeros((0,) + st.pos.shape[1:]), np.zeros((0,) + st.quat.shape[1:]), np.zeros((0, 4)),
                                     {k: np.zeros(0) for k in st.doors}, {}, dict(st.held), [], dict(st.fingers))
            return self.piece
        pos, quat, lock_rep = lock_feet(sk, fk, self.raw_pos, self.raw_quat, self.raw_contacts, t.ground)
        doors = {k: np.full(F, v[-1]) for k, v in st.doors.items()}
        held = {h: {**v, "since": 0} for h, v in st.held.items()}  # hand -> {object, rel_q, rel_t, since}
        holding = [None] * F
        released = {}                                                # object -> frame it was let go
        obj_q = {o: np.tile(st.objects[o][0][-1], (F, 1)) if o in st.objects else np.tile(Q.IDENTITY, (F, 1)) for o in t.world.movable}
        obj_t = {o: np.tile(st.objects[o][1][-1], (F, 1)) if o in st.objects else np.zeros((F, 3)) for o in t.world.movable}
        moved = set(st.objects)
        fingers_end = {h: dict(v) for h, v in st.fingers.items()}
        finger_track = {h: [] for h in SIDES}                       # (start, end, from, to)
        report = {"feet": lock_rep, "hands": [], "events": []}
        attach = []                                                  # (object, hand, from, to, rel_q, rel_t)
        last_pose = lambda f: (pos[f], quat[f]) if f >= 0 else (st.pos[-1], st.quat[-1])

        def hand_world(f, side):
            p_, q_ = last_pose(f)
            return t.body.joints(p_[None], q_[None])[0][I(f"{side}Hand")], fk(p_, q_)[1][I(f"{side}Hand")]

        for s in self.steps:
            a, b = s["start"], s["end"]
            spec = s["spec"]
            n = b - a
            # objects let go at the start of this step
            for ev in spec.get("events", []):
                if "release" in ev:
                    side = ev.get("hand") or next((h for h, v in held.items() if v["object"] == ev["release"]), None)
                    if side in held:
                        released[held.pop(side)["object"]] = a
                        report["events"].append({"frame": a, "released": ev["release"], "hand": side})
            hands_spec = spec.get("hands", {})
            for side in SIDES:
                hs = hands_spec.get(side, {"do": "carry"} if side in held else {"do": "free"})
                if isinstance(hs, str):
                    hs = {"do": hs}
                do = hs.get("do", "free")
                frames = np.arange(a, b)
                if do == "free":
                    continue
                p0, r0 = hand_world(a - 1, side)
                if do == "stay":
                    self._pin(pos, quat, frames, side, np.tile(p0, (n, 1)), np.tile(r0, (n, 1)), report)
                elif do == "carry":
                    cp, cq = fk(*last_pose(a - 1))
                    ch = I("Chest")
                    rel_p, rel_q = Q.rotate(Q.inv(cq[ch]), p0 - cp[ch]), Q.mul(Q.inv(cq[ch]), r0)
                    ws = [fk(pos[f], quat[f]) for f in frames]
                    self._pin(pos, quat, frames, side, np.stack([Q.rotate(q_[ch], rel_p) + p_[ch] for p_, q_ in ws]),
                              np.stack([Q.mul(q_[ch], rel_q) for _, q_ in ws]), report)
                elif do == "reach":
                    p1, r1 = hand_world(b - 1, side)
                    way = [np.asarray(v, float) for v in hs.get("via", [])] + [p1]
                    pts = np.array([p0] + way)
                    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
                    d = smooth_ramp(n + 1)[1:] * cum[-1]
                    wr = np.stack([np.interp(d, cum, pts[:, k]) for k in range(3)], 1)
                    rots = np.stack([Q.slerp(r0, r1, x) for x in smooth_ramp(n + 1)[1:]])
                    self._pin(pos, quat, frames, side, wr, rots, report)
                elif do == "door":
                    door = hs.get("door") or next(iter(t.world.hinges))
                    h = t.world.hinges[door]
                    deg0 = float(doors[door][a - 1]) if a > 0 else float(st.doors[door][-1])
                    deg1 = float(hs["to_deg"])
                    q0, t0 = h.pose(deg0)
                    rel_p, rel_q = Q.rotate(Q.inv(q0), p0 - t0), Q.mul(Q.inv(q0), r0)
                    hand_now = t.body.joints(pos[frames], quat[frames])[:, I(f"{side}Hand")]
                    ang = np.array([_door_angle(h, Q.rotate(q0, rel_p) + t0, hp) for hp in hand_now]) + deg0
                    lo_, hi_ = min(deg0, deg1), max(deg0, deg1)
                    ang = np.clip(ang, lo_, hi_)
                    ang = np.maximum.accumulate(ang) if deg1 > deg0 else np.minimum.accumulate(ang)
                    ang[-1] = deg1
                    ang = gaussian_filter1d(ang, 2.0, mode="nearest")
                    ang[0], ang[-1] = (ang[0] if n > 1 else deg1), deg1
                    dq, dt = h.pose(ang)
                    grip = Q.rotate(dq, np.broadcast_to(rel_p, (n, 3))) + dt
                    # The hand holds a vertical bar: it may turn around the bar, and the elbow may swing. Both are
                    # chosen frame by frame to keep the arm inside the body-check limits (smoothly over time).
                    self._door_arm(pos, quat, frames, side, grip, r0, h.axis, report, s["label"])
                    miss = float(np.linalg.norm(hand_now[-1] - grip[-1]))
                    if miss > 0.08:
                        report.setdefault("warnings", []).append(
                            f"step '{s['label']}': in its target pose the {side} palm is {miss * 100:.0f} cm from where the handle is at "
                            f"{deg1:g} deg ({np.round(grip[-1], 3).tolist()}); the arm is pulled there and may overstretch or twist. "
                            f"Make the target pose with that hand at the handle (pose tool: hands.{side}.palm_centre).")
                    doors[door][a:] = ang[-1]
                    doors[door][a:b] = ang
                else:
                    raise ValueError(f"unknown hand action '{do}' (free, reach, stay, carry, door)")
            # fingers
            for side, fs in (spec.get("fingers") or {}).items():
                if fs in ("keep", None):
                    continue
                target = {} if (fs == "open" or (isinstance(fs, dict) and fs.get("open"))) else t.grasp_fingers(fs["close"] if isinstance(fs, dict) else fs, side)
                finger_track[side].append((a, b, dict(fingers_end.get(side, {})), target))
                fingers_end[side] = target
            # door swinging free
            for ev in spec.get("events", []):
                if "swing" in ev:
                    door, to = ev["swing"]["door"], float(ev["swing"]["to_deg"])
                    k = max(2, int(round(ev["swing"].get("seconds", 0.5) * FPS)))
                    s0 = b if ev.get("at", "end") == "end" else a
                    d0 = float(doors[door][s0 - 1]) if s0 > 0 else float(st.doors[door][-1])
                    e = min(F, s0 + k)
                    doors[door][s0:e] = d0 + (to - d0) * (1 - (1 - np.linspace(0, 1, e - s0)) ** 3)
                    doors[door][e:] = to
            # objects taken at the end of this step
            for ev in spec.get("events", []):
                if "grasp" in ev:
                    side, oid = ev["hand"], ev["grasp"]
                    hp, hq = hand_world(b - 1, side)
                    oq, ot = obj_q[oid][b - 1], obj_t[oid][b - 1]
                    held[side] = {"object": oid, "rel_q": Q.mul(Q.inv(hq), oq), "rel_t": Q.rotate(Q.inv(hq), ot - hp), "since": b}
                    report["events"].append({"frame": b - 1, "grasped": oid, "hand": side})
                    moved.add(oid)
            for side, hv in held.items():
                attach.append((hv["object"], side, max(a, hv.get("since", 0)), b, hv["rel_q"], hv["rel_t"]))
            for f in range(a, b):
                holding[f] = {h: v["object"] for h, v in held.items() if v.get("since", 0) <= f}
        # held objects follow their hands (after all the arms are final)
        if attach:
            mj = t.body.joints(pos, quat)
            wq_all = np.stack([fk(pos[f], quat[f])[1] for f in range(F)])
            for oid, side, f0, f1, rq, rt in attach:
                h = I(f"{side}Hand")
                for f in range(f0, f1):
                    obj_q[oid][f] = Q.mul(wq_all[f, h], rq)
                    obj_t[oid][f] = Q.rotate(wq_all[f, h], rt) + mj[f, h]
                obj_q[oid][f1:], obj_t[oid][f1:] = obj_q[oid][f1 - 1], obj_t[oid][f1 - 1]
        # dropped objects fall onto what is under them
        for oid, f0 in released.items():
            drop = t.drop_height(oid, obj_q[oid][f0 - 1 if f0 > 0 else 0], obj_t[oid][f0 - 1 if f0 > 0 else 0], doors_at=lambda f: {k: v[f] for k, v in doors.items()}, frame=f0)
            k = 1
            while f0 + k <= F:
                fall = min(drop, 0.5 * 9.81 * (k / FPS) ** 2)
                obj_t[oid][f0 + k - 1:, 1] = obj_t[oid][max(f0 - 1, 0), 1] - fall
                if fall >= drop:
                    break
                k += 1
            report["events"].append({"object": oid, "dropped_cm": round(drop * 100, 2)})
        # fingers: from how they were at the end of the last task, each change blended over its step
        relaxed = t.stand[1]
        for side in SIDES:
            joints = [n for n in sk.names if n.startswith(f"{side}Hand") and not n.endswith("End") and n != f"{side}Hand"]
            cur = {k: np.asarray(v) for k, v in st.fingers.get(side, {}).items()}
            changes = sorted(finger_track[side], key=lambda c: c[0])
            k = 0
            for f in range(F):
                while k < len(changes) and f >= changes[k][1]:
                    cur = {j: np.asarray(v) for j, v in changes[k][3].items()}
                    k += 1
                if k < len(changes) and changes[k][0] <= f < changes[k][1]:
                    a_, b_, fr, to = changes[k]
                    w = (3 * ((f - a_ + 1) / (b_ - a_)) ** 2 - 2 * ((f - a_ + 1) / (b_ - a_)) ** 3)
                    for n_ in joints:
                        q0 = np.asarray(fr.get(n_, relaxed[I(n_)]))
                        q1 = np.asarray(to.get(n_, relaxed[I(n_)]))
                        quat[f, I(n_)] = Q.slerp(q0, q1, w)
                else:
                    for n_ in joints:
                        quat[f, I(n_)] = cur.get(n_, relaxed[I(n_)])
        piece = MotionState(pos, quat, self.raw_contacts.copy(), doors,
                            {o: (obj_q[o], obj_t[o]) for o in moved}, {h: {k: v for k, v in hv.items() if k != "since"} for h, hv in held.items()},
                            [{"label": s["label"], "start": s["start"], "end": s["end"]} for s in self.steps],
                            {h: {k: np.asarray(v).tolist() for k, v in fe.items()} for h, fe in fingers_end.items()})
        self.piece, self.holding, self.report = piece, holding, report
        return piece

    def _door_arm(self, pos, quat, frames, side, grip, r0, axis, report, label):
        """Hand on a door's bar handle at grip[k]: choose per frame the hand's turn around the bar and the
        elbow swivel that keep shoulder, elbow, forearm and wrist inside the limits (cheapest smooth path
        over all frames), then pin the arm there."""
        from .bodycheck import default as body_check
        from .ik import elbow_pole
        from .pose import COMFORT
        t = self.tool
        I, fk = t.skel.index, t.fk
        bc = body_check()
        arm = limb(side, "arm")
        frames = np.asarray(frames, int)
        n = len(frames)
        taus = np.radians(np.arange(-120, 121, 15))
        sws = np.arange(-60.0, 91.0, 25.0)
        cand = [(a_, s_) for a_ in taus for s_ in sws]
        K = len(cand)
        keys = [f"{m}.{side}" for m in ("shoulder_flexion", "shoulder_abduction", "shoulder_internal_rotation", "elbow_flexion",
                                        "forearm_pronation", "wrist_flexion", "wrist_deviation")]
        lims = {k: bc.limits(k) for k in keys}
        hj = I(f"{side}Hand")
        f0 = frames[0]
        off = t.body.joints(pos[f0][None], quat[f0][None])[0][hj] - fk(pos[f0], quat[f0])[0][hj]
        rot_c = [Q.mul(Q.from_axis_angle(axis, a_), r0) for a_ in taus]
        C = np.zeros((n, K))
        excess = np.zeros((n, K))
        for k, f in enumerate(frames):
            wp, wq = fk(pos[f], quat[f])
            W = grip[k] - off
            to_hand = W - wp[I(f"{side}Arm")]
            qs = np.repeat(quat[f][None], K, 0)
            for c, (ti, s_) in enumerate((ti, s_) for ti in range(len(taus)) for s_ in sws):
                pole = elbow_pole(wq[I("Chest")], side, s_, to_hand)
                arm.solve(pos[f], qs[c], W, pole, end_rot=rot_c[ti], wp=wp, wq=wq)
            m = bc.measures(np.repeat(pos[f][None], K, 0), qs)
            for key in keys:
                v = np.asarray(m[key])
                lo, hi = lims[key]
                c_lo, c_hi = COMFORT.get(key.split(".")[0], (lo, hi))
                ex = np.maximum(0.0, np.maximum(lo - v, v - hi))
                excess[k] = np.maximum(excess[k], ex)
                C[k] += ex / 5.0 + np.maximum(0.0, np.maximum(c_lo - v, v - c_hi)) / 25.0
            C[k] += np.maximum(0.0, -np.asarray(m[f"forearm_torso_gap_m.{side}"])) * 100.0
        # cheapest smooth path (Viterbi): changing the turn or the swivel between frames costs a little
        A = np.array([a_ for a_, _ in cand])
        S = np.array([s_ for _, s_ in cand])
        trans = np.abs(A[:, None] - A[None]) / np.radians(15) * 0.4 + np.abs(S[:, None] - S[None]) / 25.0 * 0.3
        acc, back = C[0].copy(), np.zeros((n, K), int)
        for k in range(1, n):
            tot = acc[:, None] + trans
            back[k] = tot.argmin(0)
            acc = tot.min(0) + C[k]
        path = [int(acc.argmin())]
        for k in range(n - 1, 0, -1):
            path.append(int(back[k][path[-1]]))
        path = path[::-1]
        a_path = gaussian_filter1d(A[path], 1.5, mode="nearest")
        s_path = gaussian_filter1d(S[path], 1.5, mode="nearest")
        rots = np.stack([Q.mul(Q.from_axis_angle(axis, a_), r0) for a_ in a_path])
        poles = []
        for k, f in enumerate(frames):
            wp, wq = fk(pos[f], quat[f])
            poles.append(elbow_pole(wq[I("Chest")], side, s_path[k], grip[k] - off - wp[I(f"{side}Arm")]))
        self._pin(pos, quat, frames, side, grip, rots, report, poles=poles)
        worst = float(max(excess[k, c] for k, c in enumerate(path)))
        report["hands"][-1].update({"door_pull": True, "hand_turn_around_bar_deg": [round(float(np.degrees(a_path.min())), 1), round(float(np.degrees(a_path.max())), 1)],
                                    "elbow_swivel_deg": [round(float(s_path.min()), 1), round(float(s_path.max()), 1)],
                                    "best_arm_beyond_limits_deg": round(worst, 1)})
        if worst > 5:
            k = int(np.argmax([excess[k, c] for k, c in enumerate(path)]))
            report.setdefault("warnings", []).append(
                f"step '{label}': even the best arm for the handle path goes {worst:.0f} deg beyond a joint limit "
                f"(worst at step frame {k}): the body is placed or turned badly for the handle there. Turn the chest/feet "
                f"toward where the handle goes, or stand where the handle passes in front of the {side} shoulder.")

    def _pin(self, pos, quat, frames, side, wrists, rots, report, iters=2, poles=None):
        """Put the surface hand at wrists[k] with rotation rots[k] in frames[k], solving only the arm (hinge IK).
        poles: elbow directions per frame (default: keep MotionBricks' elbow side)."""
        t = self.tool
        I, fk = t.skel.index, t.fk
        h, sh = I(f"{side}Hand"), I(f"{side}Arm")
        frames = np.asarray(frames, int)
        if not len(frames):
            return
        offset = np.zeros((len(frames), 3))
        worst = 0.0
        for _ in range(iters):
            for k, f in enumerate(frames):
                wp, wq = fk(pos[f], quat[f])
                W = wrists[k] - offset[k]
                elbow = poles[k] if poles is not None else wp[I(f"{side}ForeArm")] - wp[sh]   # default: MotionBricks' elbow side
                sh_, _ = limb(side, "arm").solve(pos[f], quat[f], W, elbow, end_rot=rots[k], wp=wp, wq=wq)
                worst = max(worst, sh_)
            mj = t.body.joints(pos[frames], quat[frames])[:, h]
            sj = np.stack([fk(pos[f], quat[f])[0][h] for f in frames])
            offset = mj - sj
        err = np.linalg.norm(t.body.joints(pos[frames], quat[frames])[:, h] - wrists, axis=1)
        report["hands"].append({"hand": side, "frames": [int(frames[0]), int(frames[-1])], "largest_miss_cm": round(float(err.max()) * 100, 2),
                                "arm_too_short_cm": round(worst * 100, 2)})


def _door_angle(hinge, ref, point):
    a = hinge.axis
    r0 = ref - hinge.point
    r0 = r0 - (r0 @ a) * a
    r1 = point - hinge.point
    r1 = r1 - (r1 @ a) * a
    return float(np.degrees(np.arctan2(np.cross(r0, r1) @ a, r0 @ r1)))


class MotionTool:
    """Everything the motion steps need, loaded once (in the tool server)."""

    def __init__(self, world, body, hands, skel, fk, engine, stand, window, grasps=None):
        self.world, self.body, self.hands, self.skel, self.fk = world, body, hands, skel, fk
        self.engine, self.stand = engine, stand
        self.walker = Walker(engine, stand, window, lookahead=1.4, replan=20)
        self.ground = standing_heights(skel, *stand)
        self.grasps = grasps if grasps is not None else {}

    def grasp_fingers(self, name, side):
        g = self.grasps.get(name)
        if g is None:
            raise ValueError(f"no grasp named '{name}'; make it with the grasp tool first")
        if g["hand"] != side:
            raise ValueError(f"grasp '{name}' is for the {g['hand']} hand")
        return g["fingers"]

    def drop_height(self, oid, q, t, doors_at=None, frame=0):
        """How far the object falls when let go: the smallest gap between its lower half and the
        highest surface under each of its points (furniture, other objects, or the floor)."""
        w = self.world
        w.set_state(doors_at(frame) if doors_at else {}, {})
        v = Q.rotate(np.asarray(q)[None], w.rest[oid]) + np.asarray(t)
        low = v[v[:, 1] < v[:, 1].mean()]
        low = low[:: max(1, len(low) // 80)]
        lo_v, hi_v = v.min(0), v.max(0)
        near = [o for o in w.scene.obstacles() if o.id != oid and o.bbox[0][1] < hi_v[1]
                and o.bbox[0][0] <= hi_v[0] and o.bbox[1][0] >= lo_v[0] and o.bbox[0][2] <= hi_v[2] and o.bbox[1][2] >= lo_v[2]]
        gaps = []
        for p in low:
            under = 0.0                                           # the floor
            for o in near:
                hs = _heights_at(o.vertices, o.faces, p[0], p[2])
                hs = hs[hs <= p[1] + 0.005]
                if len(hs):
                    under = max(under, float(hs.max()))
            gaps.append(p[1] - under)
        w.rest_state()
        return max(0.0, float(min(gaps)))
