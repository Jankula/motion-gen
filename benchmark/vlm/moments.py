"""Which moments of a motion the VLM inspector looks at. A fixed rule, the same for every method:

1. every detected hand-object start (a grasp or touch begins) and end (a release), at the chosen
   tolerance, for the reference's objects; each is marked "expected" (the score matched it to a
   reference event, also when only with the other hand; its number and reason are kept) or
   "extra" (not in the reference);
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
    full = score(reference["events"], contacts, reference["objects"])
    s = full["ordered"]
    matched = {(m["frame"], frozenset(m["event"][:2]), m["event"][2]): m["expected"] for m in s["matches"]}
    any_hand = {(m["frame"], frozenset((m["a"], m["b"])), m["type"]): m["expected"]
                for m in full["ordered_any_hand"]["matches"]}
    moments = []
    for e in contacts["events"]:
        if e["a"] in HANDS and e["b"] in keep:
            row = {"source": "detected", "hand": e["a"], "object": e["b"], "type": e["type"],
                   "frame": e["frame"], "kind": e.get("kind"), "moved_m": e.get("moved_m")}
            fk = (e["frame"], frozenset((e["a"], e["b"])), e["type"])
            k = matched.get(fk)
            if k is None and fk in any_hand:
                k = any_hand[fk]
                row["other_hand"] = True        # the reference names the other hand
            if k is not None:
                row["role"] = "expected"
                row["expected"] = k
                row["why"] = reference["events"][k - 1].get("why", "")
            else:
                row["role"] = "extra"
            moments.append(row)
    for m in s["missed"]:
        a, b, typ = m["event"]
        hand, obj = (a, b) if a in HANDS else (b, a)
        if hand not in HANDS:
            continue
        tr = tracks.get((hand, obj))
        row = {"source": "missed", "expected": m["expected"], "hand": hand, "object": obj, "type": typ,
               "why": reference["events"][m["expected"] - 1].get("why", "")}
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
