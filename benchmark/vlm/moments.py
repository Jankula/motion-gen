"""Which moments of a motion the VLM inspector looks at. A fixed rule, the same for every method:

1. every detected hand-object start (a grasp or touch begins) and end (a release), at the chosen
   tolerance, for the reference's objects;
2. every expected hand-object event the matching did not find (missed): the frame where that hand
   came closest to that object (from tracks.npz). If it never came within the cap (45 mm), there
   is nothing to look at; the moment is listed without pictures.
Moments of the same hand and object closer than MERGE_FRAMES are looked at once.
"""

import numpy as np

from ..metric import HANDS, score

MERGE_FRAMES = 5


def select(contacts, reference, tracks, final_frame):
    """contacts: a contacts_<T>mm.json dict; reference: the reference dict (objects, events);
    tracks: {(a, b): (F,) distances}. Returns a list of moments (dicts), in time order."""
    keep = set(reference["objects"])
    moments = []
    for e in contacts["events"]:
        if e["a"] in HANDS and e["b"] in keep:
            moments.append({"source": "detected", "hand": e["a"], "object": e["b"], "type": e["type"],
                            "frame": e["frame"], "kind": e.get("kind"), "moved_m": e.get("moved_m")})
    s = score(reference["events"], contacts, reference["objects"])["ordered"]
    for m in s["missed"]:
        a, b, typ = m["event"]
        hand, obj = (a, b) if a in HANDS else (b, a)
        if hand not in HANDS:
            continue
        tr = tracks.get((hand, obj))
        row = {"source": "missed", "expected": m["expected"], "hand": hand, "object": obj, "type": typ}
        if tr is None or not np.isfinite(tr).any():
            row["frame"] = None
            row["note"] = "this hand never came within the cap (45 mm) of this object"
        else:
            row["frame"] = int(np.argmin(tr))
            row["closest_mm"] = round(float(np.min(tr)) * 1000, 1)
        moments.append(row)
    moments.sort(key=lambda r: (r["frame"] is None, r["frame"] or 0))
    out = []
    for r in moments:
        dup = next((o for o in out if o["frame"] is not None and r["frame"] is not None and o["hand"] == r["hand"]
                    and o["object"] == r["object"] and abs(o["frame"] - r["frame"]) < MERGE_FRAMES), None)
        if dup:
            dup.setdefault("also", []).append({k: r[k] for k in ("source", "type", "frame")})
        else:
            out.append(r)
    for i, r in enumerate(out):
        r["id"] = f"m{i + 1:02d}"
        if r["frame"] is not None:
            r["frame"] = int(min(max(r["frame"], 0), final_frame))
    return out
