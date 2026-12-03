"""Which moments of a motion the VLM inspector looks at. A fixed rule, the same for every method:
every grasp, i.e. every hand contact of kind "hold" (the object moved with the hand, see
contact/kinds.py), at the chosen tolerance. Brushes and releases are not inspected.

The pictures are taken LOOK_AFTER frames after the grasp starts (0.3 s at 30 fps), when the
hand should be closed on the object, but never later than the middle of the hold. At the first
frame of a contact the hand is only within the tolerance and usually still closing.
"""

from ..metric import HANDS

LOOK_AFTER = 9


def select(contacts, n_frames, objects=None):
    """contacts: a contacts_<T>mm.json dict; n_frames: frames in the motion; objects: only grasps of these objects (None: all).
    Returns a list of grasps (dicts with id, hand, object, start, end, frame, moved_m), in time order."""
    open_, grasps = {}, []
    for e in contacts["events"]:
        if e["a"] not in HANDS or (objects is not None and e["b"] not in objects):
            continue
        k = (e["a"], e["b"])
        if e["type"] == "start":
            open_[k] = e
        elif k in open_:
            s = open_.pop(k)
            if s.get("kind") == "hold":
                grasps.append((s, e["frame"]))
    for k, s in open_.items():                       # held until the end of the motion
        if s.get("kind") == "hold":
            grasps.append((s, n_frames - 1))
    grasps.sort(key=lambda g: g[0]["frame"])
    out = []
    for i, (s, end) in enumerate(grasps):
        start = s["frame"]
        out.append({"id": f"g{i + 1:02d}", "hand": s["a"], "object": s["b"], "start": start, "end": end,
                    "frame": min(start + LOOK_AFTER, (start + end) // 2), "moved_m": s.get("moved_m"),
                    "crossing_share": s.get("crossing_share")})
    return out
