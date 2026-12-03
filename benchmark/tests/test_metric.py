"""Checks the task-completion score on made-up lists with known answers.

Run from motion-gen/:  walking\\.venv\\Scripts\\python -m benchmark.tests.test_metric
"""

from benchmark.metric import end_state_score, score

OBJ = ["Egg_1", "Fridge_1", "Fridge_1 door", "Pan_22"]
REF = [("right_hand", "Fridge_1 door", "start"), ("right_hand", "Fridge_1 door", "end"),
       ("left_hand", "Egg_1", "start"), ("Egg_1", "Fridge_1", "end"),
       ("Egg_1", "Pan_22", "start"), ("left_hand", "Egg_1", "end")]


def det(*evs):
    return {"tolerance_m": 0.01, "events": [{"a": a, "b": b, "type": t, "frame": f} for a, b, t, f in evs]}


def test_perfect():
    d = det(("right_hand", "Fridge_1 door", "start", 10), ("right_hand", "Fridge_1 door", "end", 60),
            ("left_hand", "Egg_1", "start", 100), ("Egg_1", "Fridge_1", "end", 120),
            ("Egg_1", "Pan_22", "start", 300), ("left_hand", "Egg_1", "end", 301))     # 1 frame apart: any order
    s = score(REF, d, OBJ)
    assert s["ordered"]["recall"] == 1 and s["ordered"]["precision"] == 1, s["ordered"]


def test_same_frame_order_is_free():
    d = det(("right_hand", "Fridge_1 door", "start", 10), ("right_hand", "Fridge_1 door", "end", 60),
            ("left_hand", "Egg_1", "start", 100), ("Egg_1", "Fridge_1", "end", 120),
            ("left_hand", "Egg_1", "end", 300), ("Egg_1", "Pan_22", "start", 301))     # swapped, 1 frame apart
    assert score(REF, d, OBJ)["ordered"]["matched"] == 6


def test_wrong_order_far_apart_costs():
    d = det(("right_hand", "Fridge_1 door", "start", 10), ("right_hand", "Fridge_1 door", "end", 60),
            ("left_hand", "Egg_1", "start", 100), ("Egg_1", "Fridge_1", "end", 120),
            ("left_hand", "Egg_1", "end", 200), ("Egg_1", "Pan_22", "start", 300))     # dropped first, 3 s apart
    s = score(REF, d, OBJ)
    assert s["ordered"]["matched"] == 5 and s["unordered"]["matched"] == 6, s


def test_missing_and_extra_and_irrelevant():
    d = det(("right_hand", "Fridge_1 door", "start", 10), ("right_hand", "Fridge_1 door", "end", 60),
            ("left_hand", "StandardCounterHeightWidth", "start", 70),                   # not in the list: ignored
            ("left_hand", "Egg_1", "start", 100), ("Egg_1", "Fridge_1", "end", 120),
            ("left_hand", "Egg_1", "end", 150), ("left_hand", "Egg_1", "start", 160))   # dropped and re-took the egg
    s = score(REF, d, OBJ)["ordered"]
    # 5 match (the let-go at 150 matches the expected let-go); the egg never reaches the pan,
    # and the re-grasp at 160 is extra.
    assert s["matched"] == 5 and s["detected"] == 6 and s["recall"] == round(5 / 6, 4), s
    assert s["extra"][0]["frame"] == 160, s["extra"]
    assert ["Egg_1", "Pan_22", "start"] in [m["event"] for m in s["missed"]], s["missed"]


def test_other_hand():
    d = det(("left_hand", "Fridge_1 door", "start", 10), ("left_hand", "Fridge_1 door", "end", 60))
    s = score(REF[:2], d, OBJ)
    assert s["ordered"]["matched"] == 0 and s["ordered_any_hand"]["matched"] == 2, s


# ---- partial order -----------------------------------------------------------------------------
# 1 door start, 2 egg start, 3 door end (after 1), 4 egg-fridge end (after 1, 2), 5 egg-pan start (after 4),
# 6 egg end (after 5): closing the door (3) is not ordered against the egg reaching the pan (5, 6).
PO = [{"a": "right_hand", "b": "Fridge_1 door", "type": "start", "after": []},
      {"a": "left_hand", "b": "Egg_1", "type": "start", "after": [1]},
      {"a": "right_hand", "b": "Fridge_1 door", "type": "end", "after": [1]},
      {"a": "Egg_1", "b": "Fridge_1", "type": "end", "after": [1, 2]},
      {"a": "Egg_1", "b": "Pan_22", "type": "start", "after": [4]},
      {"a": "left_hand", "b": "Egg_1", "type": "end", "after": [5]}]


def test_partial_order_allows_free_pairs():
    d = det(("right_hand", "Fridge_1 door", "start", 10), ("left_hand", "Egg_1", "start", 100),
            ("Egg_1", "Fridge_1", "end", 120), ("Egg_1", "Pan_22", "start", 300),
            ("left_hand", "Egg_1", "end", 310), ("right_hand", "Fridge_1 door", "end", 400))   # door closed last
    s = score(PO, d, OBJ)
    assert s["ordered"]["matched"] == 6, s["ordered"]
    assert s["strict"]["matched"] == 5, s["strict"]          # the list order would put the door end at 3rd


def test_partial_order_still_enforces_needed_order():
    d = det(("right_hand", "Fridge_1 door", "start", 10), ("Egg_1", "Pan_22", "start", 50),     # egg in pan before it left
            ("left_hand", "Egg_1", "start", 100), ("Egg_1", "Fridge_1", "end", 120),
            ("left_hand", "Egg_1", "end", 310), ("right_hand", "Fridge_1 door", "end", 400))
    s = score(PO, d, OBJ)
    assert s["ordered"]["matched"] == 5 and ["Egg_1", "Pan_22", "start"] in [m["event"] for m in s["ordered"]["missed"]], s["ordered"]


def test_hold_preferred_and_bumps():
    ref = [("right_hand", "Egg_1", "start"), ("Egg_1", "Fridge_1", "end"), ("right_hand", "Egg_1", "end")]
    d = det(("right_hand", "Egg_1", "start", 100), ("right_hand", "Egg_1", "end", 110),          # brush
            ("right_hand", "Egg_1", "start", 130), ("Egg_1", "Fridge_1", "end", 140),
            ("right_hand", "Fridge_1", "start", 150), ("right_hand", "Fridge_1", "end", 160),    # bump
            ("right_hand", "Egg_1", "end", 300))
    kinds = ["touch", "touch", "hold", None, "touch", "touch", "hold"]
    for e, k in zip(d["events"], kinds):
        if k:
            e["kind"] = k
    s = score(ref, d, OBJ)["ordered"]
    assert s["matched"] == 3 and [m["frame"] for m in s["matches"]] == [130, 140, 300], s["matches"]
    assert s["bumps"] == 4 and s["precision_without_bumps"] == 1.0, s       # brush (2) and fridge bump (2)


def test_end_state():
    final = {"distances_m": {"Egg_1|Pan_22": 0.0, "Egg_1|right_hand": 0.2}, "doors_deg": {"Fridge_1 door": 40.0},
             "support": {"Egg_1": {"id": "Pan_22", "gap_m": 0.001}}}
    cond = [{"predicate": "on", "a": "Egg_1", "b": "Pan_22"}, {"predicate": "apart", "a": "right_hand", "b": "Egg_1"},
            {"predicate": "closed", "a": "Fridge_1 door", "b": ""}]
    r = end_state_score(cond, final, 0.005)
    assert r["satisfied"] == 2 and r["details"][2]["holds"] is False, r


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all metric tests passed")
