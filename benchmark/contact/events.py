"""From distance tracks to contact events, for one tolerance (distance threshold).

Per pair, a contact state per frame:
- Hysteresis: contact starts when the distance is at most `enter` (the tolerance) and ends
  only when the distance goes above `exit` (EXIT_FACTOR times the tolerance), so 1-2 mm of
  jitter around the threshold does not make the contact flicker.
- Clean-up: gaps shorter than MIN_FRAMES inside a contact are closed, then contacts shorter
  than MIN_FRAMES are dropped (a hand brushing past). Runs at the very start or end of the
  motion are kept as they are: they may continue beyond what we see.

Output:
  initial: pairs in contact at frame 0 (the room's state before anything happens)
  events:  [{"a", "b", "type": "start"|"end", "frame", "time_s"}] in time order. A pair in contact
           at frame 0 gets no start event; its first event is an end.
Pair naming: a hand ("left_hand", "right_hand") always comes first; two objects are sorted.
"""

import numpy as np

EXIT_FACTOR = 1.5
MIN_FRAMES = 3                # 0.1 s at 30 fps


def contact_state(dist, enter, exit_, min_frames=MIN_FRAMES):
    F = len(dist)
    on = np.zeros(F, bool)
    state = False
    for f in range(F):
        state = dist[f] <= (exit_ if state else enter)
        on[f] = state
    return _clean(on, min_frames)


def _runs(on):
    """[(value, start, end)] runs of equal values, end exclusive."""
    if not len(on):
        return []
    cut = np.flatnonzero(np.diff(on.astype(int))) + 1
    starts = np.concatenate([[0], cut])
    ends = np.concatenate([cut, [len(on)]])
    return [(bool(on[s]), int(s), int(e)) for s, e in zip(starts, ends)]


def _clean(on, min_frames):
    on = on.copy()
    F = len(on)
    for value in (False, True):                         # first close short gaps, then drop short contacts
        for v, s, e in _runs(on):
            if v == value and e - s < min_frames and s > 0 and e < F:
                on[s:e] = not value
    return on


def _name(pair):
    a, b = pair
    if b.endswith("_hand") and not a.endswith("_hand"):
        a, b = b, a
    elif not a.endswith("_hand"):
        a, b = sorted((a, b))
    return a, b


def events(tracks, tolerance, fps=30.0, exit_factor=EXIT_FACTOR, min_frames=MIN_FRAMES):
    initial, out = [], []
    for pair, dist in tracks.items():
        a, b = _name(pair)
        on = contact_state(np.asarray(dist), tolerance, tolerance * exit_factor, min_frames)
        if not len(on):
            continue
        if on[0]:
            initial.append([a, b])
        for f in np.flatnonzero(np.diff(on.astype(int))) + 1:
            out.append({"a": a, "b": b, "type": "start" if on[f] else "end", "frame": int(f), "time_s": round(f / fps, 3)})
    out.sort(key=lambda e: (e["frame"], e["a"], e["b"]))
    initial.sort()
    return {"tolerance_m": tolerance, "exit_m": tolerance * exit_factor, "min_frames": min_frames,
            "initial": initial, "events": out}
