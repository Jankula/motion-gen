"""Checks the task-completion score on made-up lists with known answers.

Run from motion-gen/:  walking\\.venv\\Scripts\\python -m benchmark.tests.test_metric
"""

from benchmark.metric import score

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
    assert ["Egg_1", "Pan_22", "start"] in s["missed"], s["missed"]


def test_other_hand():
    d = det(("left_hand", "Fridge_1 door", "start", 10), ("left_hand", "Fridge_1 door", "end", 60))
    s = score(REF[:2], d, OBJ)
    assert s["ordered"]["matched"] == 0 and s["ordered_any_hand"]["matched"] == 2, s


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all metric tests passed")
