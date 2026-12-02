"""Task-completion score: how well the detected touches match the expected ones.

Inputs
  reference: the expected events in order, [(a, b, "start"|"end")], from the agent (frozen, checked).
  detected:  contacts_<T>mm.json from run_contacts (events with frames, plus the initial state).
  objects:   the agent's object list. Detected events between things outside it are dropped
             (a hand brushing the counter does not count against a method when the counter does
             not matter for the task). The hands are always kept.

Matching
  Two events are the same when they have the same pair (in any order) and the same type.
  Order matters: matches are found as a longest common subsequence of the two lists. Detected
  events less than WINDOW frames apart have no reliable order (the hand lets go of the egg in the
  frame the egg lands in the pan), so they form one block whose events may match in any order.

Scores
  recall    = matched / expected   (how much of what should happen did happen: the main score)
  precision = matched / detected   (extra touches with the task's objects lower it)
  f1, complete (recall == 1)
  The same three scores are also given without order, and with both hands counted as one
  "hand" (a method that opens the fridge with the other hand did not fail the task).
"""

from collections import Counter

WINDOW = 3          # frames (0.1 s at 30 fps)
HANDS = ("left_hand", "right_hand")


def key(a, b, typ, merge_hands=False):
    if merge_hands:
        a = "hand" if a in HANDS else a
        b = "hand" if b in HANDS else b
    return (*sorted((a, b)), typ)


def blocks(detected, window=WINDOW):
    """Detected events (time order) in blocks: neighbours less than `window` frames apart."""
    out = []
    for e in detected:
        if out and e["frame"] - out[-1][-1]["frame"] < window:
            out[-1].append(e)
        else:
            out.append([e])
    return out


def _lcs_blocks(ref_keys, det_blocks):
    """Most matches with order kept between blocks and free inside a block. Returns
    (count, [(ref index, (block, index in block))])."""
    n, m = len(ref_keys), len(det_blocks)
    NEG = -1
    f = [[NEG] * (m + 1) for _ in range(n + 1)]
    back = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        f[i][0] = 0
    for j in range(1, m + 1):
        bc = Counter(det_blocks[j - 1])
        for i in range(n + 1):
            best, arg = NEG, None
            seg = Counter()
            for i0 in range(i, -1, -1):              # ref[i0:i] is matched inside block j
                if i0 < i:
                    seg[ref_keys[i0]] += 1
                if f[i0][j - 1] == NEG:
                    continue
                val = f[i0][j - 1] + sum(min(c, bc[k]) for k, c in seg.items())
                if val > best:
                    best, arg = val, i0
            f[i][j], back[i][j] = best, arg
    # Backtrack to list which events matched.
    pairs, i = [], n
    for j in range(m, 0, -1):
        i0 = back[i][j]
        free = {}
        for bi, k in enumerate(det_blocks[j - 1]):
            free.setdefault(k, []).append(bi)
        for r in range(i0, i):
            if free.get(ref_keys[r]):
                pairs.append((r, (j - 1, free[ref_keys[r]].pop(0))))
        i = i0
    return f[n][m], sorted(pairs)


def _prf(matched, n_ref, n_det):
    recall = matched / n_ref if n_ref else 1.0
    precision = matched / n_det if n_det else (1.0 if not n_ref else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"matched": matched, "expected": n_ref, "detected": n_det, "recall": round(recall, 4),
            "precision": round(precision, 4), "f1": round(f1, 4), "complete": matched == n_ref}


def score(reference, detected, objects, window=WINDOW):
    """reference [(a, b, type)]; detected: a contacts_<T>mm.json dict; objects: the agent's object ids."""
    keep = set(objects) | set(HANDS)
    det = [e for e in detected["events"] if e["a"] in keep and e["b"] in keep]
    out = {"tolerance_m": detected.get("tolerance_m"), "window_frames": window}
    for name, merge in (("ordered", False), ("ordered_any_hand", True)):
        ref_keys = [key(a, b, t, merge) for a, b, t in reference]
        det_blocks = [[key(e["a"], e["b"], e["type"], merge) for e in blk] for blk in blocks(det, window)]
        count, pairs = _lcs_blocks(ref_keys, det_blocks)
        res = _prf(count, len(ref_keys), len(det))
        if not merge:
            flat = blocks(det, window)
            matched_ref = {r for r, _ in pairs}
            matched_det = {id(flat[b][k]) for _, (b, k) in pairs}
            res["matches"] = [{"expected": list(reference[r]), "frame": flat[b][k]["frame"]} for r, (b, k) in pairs]
            res["missed"] = [list(reference[r]) for r in range(len(reference)) if r not in matched_ref]
            res["extra"] = [e for e in det if id(e) not in matched_det]
        out[name] = res
    ref_c = Counter(key(a, b, t) for a, b, t in reference)
    det_c = Counter(key(e["a"], e["b"], e["type"]) for e in det)
    out["unordered"] = _prf(sum((ref_c & det_c).values()), len(reference), len(det))
    return out
