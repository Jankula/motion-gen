"""Checks the distance-track -> event logic on made-up tracks with known answers.

Run from motion-gen/:  walking\\.venv\\Scripts\\python -m benchmark.tests.test_events
"""

import numpy as np

from benchmark.contact.events import events

INF = np.inf


def ev(tracks, tol=0.01):
    r = events(tracks, tol)
    return r["initial"], [(e["a"], e["b"], e["type"], e["frame"]) for e in r["events"]]


def test_simple_grasp_and_release():
    d = np.array([INF] * 10 + [0.002] * 20 + [INF] * 10)
    init, e = ev({("Egg_1", "left_hand"): d})                       # hand is put first
    assert init == [] and e == [("left_hand", "Egg_1", "start", 10), ("left_hand", "Egg_1", "end", 30)], e


def test_initial_contact_gives_only_an_end():
    d = np.array([0.0] * 15 + [INF] * 15)
    init, e = ev({("Fridge_1", "Egg_1"): d})
    assert init == [["Egg_1", "Fridge_1"]] and e == [("Egg_1", "Fridge_1", "end", 15)], (init, e)


def test_hysteresis_no_flicker():
    # Hovers around 10 mm (9-14 mm) after touching: exit is 15 mm, so contact holds.
    d = np.array([INF] * 5 + [0.009, 0.012, 0.009, 0.014, 0.011, 0.013, 0.009] + [INF] * 5)
    _, e = ev({("right_hand", "Pan_22"): d})
    assert e == [("right_hand", "Pan_22", "start", 5), ("right_hand", "Pan_22", "end", 12)], e


def test_short_brush_dropped_and_short_gap_closed():
    brush = np.array([INF] * 10 + [0.001, 0.001] + [INF] * 10)                 # 2 frames: dropped
    gap = np.array([INF] * 5 + [0.001] * 10 + [INF, INF] + [0.001] * 10 + [INF] * 5)   # 2-frame gap: closed
    _, e = ev({("left_hand", "Counter"): brush, ("left_hand", "Egg_1"): gap})
    assert e == [("left_hand", "Egg_1", "start", 5), ("left_hand", "Egg_1", "end", 27)], e


def test_tolerance_changes_result():
    d = np.array([INF] * 5 + [0.015] * 10 + [INF] * 5)              # hovers 15 mm away
    assert ev({("left_hand", "Egg_1"): d}, 0.01)[1] == []
    assert len(ev({("left_hand", "Egg_1"): d}, 0.02)[1]) == 2


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all event tests passed")
