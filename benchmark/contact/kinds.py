"""Hold or touch: did the object move while the hand was on it?

For every hand-object contact (from its start event, or frame 0 if it was there from the start,
to its end event, or the last frame), we measure how far the centre of the object's box moved.
  hold:  it moved MOVE_M or more (the egg carried, the fridge door pulled open)
  touch: it did not (a hand brushing the fridge while reaching for the egg)
Both events of the contact get "kind" and "moved_m", and, when the distance track is given,
"crossing_share": the share of the contact's frames in which the hand and object surfaces cross
(distance 0: fingers inside the object). It is not a depth: the iTHOR meshes are open, so "how deep
inside" is not defined, but a grasp whose fingers sink into the egg for its whole length shows up.
Object-object events are left as they are.
Geometry only: the method's own "held" flags are never read.
"""

import numpy as np

from ..kitchen import quat as Q
from .recording import Recording

MOVE_M = 0.02
HANDS = ("left_hand", "right_hand")


def centre_path(rec: Recording, oid):
    """(F, 3) centre of the object's resting box, moved with the object (constant if it never moves)."""
    v, _ = rec.scene[oid]
    c = (v.min(0) + v.max(0)) / 2
    if oid not in rec.poses:
        return np.tile(c, (rec.frames, 1))
    q, t = rec.poses[oid]
    return Q.rotate(q, np.broadcast_to(c, (len(q), 3))) + t


def annotate(result, rec: Recording, tracks=None, move_m=MOVE_M):
    """Adds "kind" and "moved_m" to the hand-object events of one contacts_<T>mm.json result (in place)."""
    paths = {}
    open_ = {}
    for a, b in result["initial"]:
        if a in HANDS:
            open_[(a, b)] = (0, None)
    intervals = []
    for e in result["events"]:
        if e["a"] not in HANDS:
            continue
        pair = (e["a"], e["b"])
        if e["type"] == "start":
            open_[pair] = (e["frame"], e)
        elif pair in open_:
            s, start_ev = open_.pop(pair)
            intervals.append((pair, s, e["frame"], start_ev, e))
    for pair, (s, start_ev) in open_.items():
        intervals.append((pair, s, rec.frames, start_ev, None))
    for (hand, oid), s, e, ev_s, ev_e in intervals:
        if oid not in paths:
            paths[oid] = centre_path(rec, oid)
        p = paths[oid][s:max(e, s + 1)]
        moved = float(np.linalg.norm(p - p[0], axis=1).max())
        cross = None
        if tracks is not None and (hand, oid) in tracks:
            seg = np.asarray(tracks[(hand, oid)])[s:max(e, s + 1)]
            cross = round(float(np.mean(seg <= 0.0)), 3)
        for ev in (ev_s, ev_e):
            if ev is not None:
                ev["kind"] = "hold" if moved >= move_m else "touch"
                ev["moved_m"] = round(moved, 4)
                if cross is not None:
                    ev["crossing_share"] = cross
    return result
