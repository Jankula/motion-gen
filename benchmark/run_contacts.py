"""Detect contacts in a motion: distance tracks for hand-object and object-object pairs, then
contact events at each tolerance.

Run from motion-gen/ with walking\\.venv\\Scripts\\python:
  python -m benchmark.run_contacts --motion brick_agent/runs/A01-egg-to-pan/motion/after_task_02.npz --out benchmark/runs/A01/contacts
  python -m benchmark.run_contacts --motion brick_agent/runs/M03-egg-to-pan/motion.npz --out benchmark/runs/M03/contacts

Options: --objects Egg_1,Pan_22,...  only these objects (default: every object in the room)
         --tolerances 5,10,20,30      in mm
         --frames 0:200               only part of the motion (for quick tests)

Writes into --out:
  tracks.npz               every pair's per-frame distance (m, inf beyond the cap: 1.5 x the largest tolerance); keys "a|b"
  contacts_<T>mm.json      initial contacts and the start/end events at tolerance T; hand events carry
                           "kind": "hold" (the object moved while touched) or "touch" (contact/kinds.py)
  final_state.json         the last frame: distances between task objects and hands, door angles, what
                           each small object rests on (contact/final_state.py)
  info.json                timing, frames, pairs measured
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np

from .contact import events as EV
from .contact import final_state, hand_object, kinds, object_object
from .contact.recording import load


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--motion", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--objects", default="")
    ap.add_argument("--tolerances", default="5,10,20,30")
    ap.add_argument("--frames", default="")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    objects = [s.strip() for s in a.objects.split(",") if s.strip()] or None
    tolerances = [float(x) / 1000 for x in a.tolerances.split(",")]

    t0 = time.perf_counter()
    rec = load(a.motion)
    if a.frames:
        s, e = (int(x) if x else None for x in a.frames.split(":"))
        rec.body_vertices = rec.body_vertices[s:e]
        rec.poses = {k: (q[s:e], t[s:e]) for k, (q, t) in rec.poses.items()}
        rec.doors = {k: v[s:e] for k, v in rec.doors.items()}
    t_load = time.perf_counter() - t0
    print(f"loaded {a.motion}: {rec.frames} frames, {len(rec.scene)} objects, moving: {object_object.moving_objects(rec)} ({t_load:.0f} s)")

    t0 = time.perf_counter()
    cap = EV.EXIT_FACTOR * max(tolerances)          # beyond the largest exit distance nothing changes
    meshes = hand_object.ObjectMeshes(rec, objects)
    t_index = time.perf_counter() - t0

    t0 = time.perf_counter()
    tracks = hand_object.detect(rec, objects, cap=cap, meshes=meshes, progress=True)
    t_hand = time.perf_counter() - t0
    print(f"hand-object: {len(tracks)} pairs came within {cap * 1000:.0f} mm ({t_hand:.0f} s)")

    t0 = time.perf_counter()
    oo = object_object.detect(rec, objects, cap=cap, meshes=meshes, progress=True)
    t_obj = time.perf_counter() - t0
    print(f"object-object: {len(oo)} pairs came within {cap * 1000:.0f} mm ({t_obj:.0f} s)")
    tracks.update(oo)

    t0 = time.perf_counter()
    final = final_state.measure(rec, objects or object_object.moving_objects(rec), meshes)   # all objects would take long
    t_final = time.perf_counter() - t0
    (out / "final_state.json").write_text(json.dumps(final, indent=1))
    print(f"final state (frame {final['frame']}): doors {final['doors_deg']}, support {final['support']} ({t_final:.0f} s)")

    np.savez_compressed(out / "tracks.npz", **{f"{p}|{q}": d.astype(np.float32) for (p, q), d in tracks.items()})
    for tol in tolerances:
        r = kinds.annotate(EV.events(tracks, tol, fps=rec.fps), rec, tracks)
        r["motion"] = str(a.motion)
        (out / f"contacts_{round(tol * 1000):02d}mm.json").write_text(json.dumps(r, indent=1))
        print(f"\n== tolerance {tol * 1000:.0f} mm: {len(r['initial'])} initial contacts, {len(r['events'])} events")
        for e in r["events"]:
            kind = f"  [{e['kind']}, moved {e['moved_m'] * 100:.0f} cm, surfaces cross {e.get('crossing_share', 0) * 100:.0f}%]" if "kind" in e else ""
            print(f"   frame {e['frame']:4d} ({e['time_s']:6.2f} s)  {e['type']:5s}  {e['a']} - {e['b']}{kind}")
    closest = {f"{p} - {q}": round(float(np.min(d)) * 1000, 2) for (p, q), d in sorted(tracks.items())}
    info = {"motion": str(a.motion), "frames": rec.frames, "fps": rec.fps, "objects": objects or "all", "cap_m": cap,
            "moving_objects": object_object.moving_objects(rec), "frames_slice": a.frames or None,
            "seconds": {"load_and_body": round(t_load, 1), "index": round(t_index, 1), "hand_object": round(t_hand, 1),
                        "object_object": round(t_obj, 1), "final_state": round(t_final, 1)},
            "closest_mm": closest}
    (out / "info.json").write_text(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
