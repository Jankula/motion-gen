"""Task-completion score: how well the detected touches match the expected ones, and whether the
kitchen ends up as it should.

Inputs
  reference: the expected events, in the order the agent wrote them, each
             {"a", "b", "type": "start"|"end", "after": [event numbers, 1-based]}.
             "after" lists the events that must already have happened (the partial order). Events
             not linked by "after" (directly or through a chain) may happen in either order: the
             fridge may be closed before or after the egg goes into the pan. Two events of the same
             pair always keep their order (a touch starts before it ends). A reference without
             "after" (or a plain (a, b, type) tuple) is read as a strict sequence.
  detected:  contacts_<T>mm.json from run_contacts (events with frames, plus "kind": "hold" when the
             object moved while the hand touched it, "touch" when it did not).
  objects:   the agent's object list. Detected events between things outside it are dropped.
             The hands are always kept.

Matching
  A detected event can match an expected one when both have the same pair (in any order) and the
  same type. We look for the largest set of matches that respects the reference's order: if
  expected event i must come before j, the event matched to i must be detected before the one
  matched to j. Detected events less than WINDOW frames apart have no reliable order and are
  never in conflict. Among equally large sets, matches with "hold" contacts are preferred (the
  real grasp of the egg, not a brush against it a moment earlier).
  This is a maximum clique in the graph of compatible (expected, detected) pairs; the lists are
  short (tens of events), so the exact answer is quick (networkx).

Scores (per tolerance)
  ordered:          the partial order above. recall (main score), precision, f1, complete.
  strict:           the agent's list order taken as a strict sequence (the earlier, harsher score).
  ordered_any_hand: the partial order with both hands counted as one "hand".
  unordered:        counts only, no order.
  bumps:            extra (unmatched) hand contacts with an object that did not move: brushing the
                    fridge while reaching in. Reported apart, with precision_without_bumps.
  end_state:        the share of the reference's end-state conditions that hold at the last frame.
"""

from collections import Counter

import networkx as nx

WINDOW = 3          # frames (0.1 s at 30 fps)
HANDS = ("left_hand", "right_hand")
CLOSED_DEG = 5.0    # a door at most this open counts as closed
OPEN_DEG = 30.0     # and at least this open as open
_BIG = 1000         # clique weight per match; +1 for a "hold" contact breaks ties


def as_dicts(reference):
    """Reference events as dicts; tuples or dicts without "after" become a strict sequence."""
    out = []
    for i, e in enumerate(reference):
        if not isinstance(e, dict):
            e = {"a": e[0], "b": e[1], "type": e[2]}
        if "after" not in e:
            e = {**e, "after": [i] if i else []}
        out.append(e)
    return out


def key(a, b, typ, merge_hands=False):
    if merge_hands:
        a = "hand" if a in HANDS else a
        b = "hand" if b in HANDS else b
    return (*sorted((a, b)), typ)


def precedence(reference, strict=False):
    """before[i][j]: expected event i must happen before j (transitive)."""
    n = len(reference)
    before = [[False] * n for _ in range(n)]
    for j, e in enumerate(reference):
        direct = range(j) if strict else [k - 1 for k in e["after"] if 1 <= k <= j]
        for i in direct:
            before[i][j] = True
        for i in range(j):
            if sorted((reference[i]["a"], reference[i]["b"])) == sorted((e["a"], e["b"])):
                before[i][j] = True
    for k in range(n):
        for i in range(n):
            if before[i][k]:
                for j in range(n):
                    if before[k][j]:
                        before[i][j] = True
    return before


def match(ref_keys, det, before, window=WINDOW, merge_hands=False):
    """Largest order-respecting set of matches. Returns sorted [(ref index, det index)]."""
    det_keys = [key(e["a"], e["b"], e["type"], merge_hands) for e in det]
    nodes = [(r, d) for r, rk in enumerate(ref_keys) for d, dk in enumerate(det_keys) if rk == dk]
    G = nx.Graph()
    for r, d in nodes:
        G.add_node((r, d), weight=_BIG + (det[d].get("kind") == "hold"))
    for x in range(len(nodes)):
        r1, d1 = nodes[x]
        for y in range(x + 1, len(nodes)):
            r2, d2 = nodes[y]
            if r1 == r2 or d1 == d2:
                continue
            f1, f2 = det[d1]["frame"], det[d2]["frame"]
            if abs(f1 - f2) >= window:
                first, second = (r1, r2) if f1 < f2 else (r2, r1)
                if before[second][first]:
                    continue
            G.add_edge(nodes[x], nodes[y])
    if not nodes:
        return []
    clique, _ = nx.max_weight_clique(G, weight="weight")
    return sorted(clique)


def _prf(matched, n_ref, n_det):
    recall = matched / n_ref if n_ref else 1.0
    precision = matched / n_det if n_det else (1.0 if not n_ref else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"matched": matched, "expected": n_ref, "detected": n_det, "recall": round(recall, 4),
            "precision": round(precision, 4), "f1": round(f1, 4), "complete": matched == n_ref}


def _is_bump(e):
    return (e["a"] in HANDS or e["b"] in HANDS) and e.get("kind") == "touch"


def score(reference, detected, objects, window=WINDOW):
    """reference: events (see above); detected: a contacts_<T>mm.json dict; objects: the agent's object ids."""
    reference = as_dicts(reference)
    keep = set(objects) | set(HANDS)
    det = [e for e in detected["events"] if e["a"] in keep and e["b"] in keep]
    out = {"tolerance_m": detected.get("tolerance_m"), "window_frames": window}
    for name, strict, merge in (("ordered", False, False), ("strict", True, False), ("ordered_any_hand", False, True)):
        ref_keys = [key(e["a"], e["b"], e["type"], merge) for e in reference]
        pairs = match(ref_keys, det, precedence(reference, strict), window, merge)
        res = _prf(len(pairs), len(reference), len(det))
        if name == "ordered_any_hand":
            res["matches"] = [{"expected": r + 1, "frame": det[d]["frame"], "a": det[d]["a"], "b": det[d]["b"],
                               "type": det[d]["type"]} for r, d in pairs]
        if name == "ordered":
            matched_ref = {r for r, _ in pairs}
            matched_det = {d for _, d in pairs}
            res["matches"] = [{"expected": r + 1, "event": [reference[r]["a"], reference[r]["b"], reference[r]["type"]],
                               "frame": det[d]["frame"], "kind": det[d].get("kind")} for r, d in pairs]
            res["missed"] = [{"expected": r + 1, "event": [e["a"], e["b"], e["type"]]}
                             for r, e in enumerate(reference) if r not in matched_ref]
            res["extra"] = [det[d] for d in range(len(det)) if d not in matched_det]
            bumps = [e for e in res["extra"] if _is_bump(e)]
            res["bumps"] = len(bumps)
            n_clean = len(det) - len(bumps)
            res["precision_without_bumps"] = round(len(pairs) / n_clean, 4) if n_clean else 1.0
        out[name] = res
    ref_c = Counter(key(e["a"], e["b"], e["type"]) for e in reference)
    det_c = Counter(key(e["a"], e["b"], e["type"]) for e in det)
    out["unordered"] = _prf(sum((ref_c & det_c).values()), len(reference), len(det))
    return out


# ---- end state ---------------------------------------------------------------------------------

def pair_key(a, b):
    return "|".join(sorted((a, b)))


def check_condition(c, final, tolerance):
    """(True/False, what was measured) for one end-state condition at the last frame."""
    kind, a, b = c["predicate"], c["a"], c.get("b", "")
    dist = final["distances_m"]
    if kind in ("touching", "apart", "on"):
        d = dist.get(pair_key(a, b))
        if d is None:
            return False, "not measured"
        if kind == "touching":
            return d <= tolerance, f"{d * 1000:.1f} mm apart"
        if kind == "apart":
            return d > tolerance, f"{d * 1000:.1f} mm apart"
        sup = final["support"].get(a, {})
        ok = sup.get("id") == b and d <= tolerance
        return ok, f"{d * 1000:.1f} mm apart; highest surface under {a}: {sup.get('id')}"
    if kind in ("closed", "open"):
        deg = final["doors_deg"].get(a)
        if deg is None:
            return False, "not a door that opens"
        return (deg <= CLOSED_DEG) if kind == "closed" else (deg >= OPEN_DEG), f"{deg:.1f} degrees open"
    return False, f"unknown condition {kind}"


def end_state_score(conditions, final, tolerance):
    rows = []
    for c in conditions:
        ok, measured = check_condition(c, final, tolerance)
        rows.append({**{k: c[k] for k in ("predicate", "a", "b") if k in c}, "holds": bool(ok), "measured": measured})
    n_ok = sum(r["holds"] for r in rows)
    return {"satisfied": n_ok, "conditions": len(rows), "share": round(n_ok / len(rows), 4) if rows else 1.0, "details": rows}
