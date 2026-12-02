"""Score one motion against a frozen reference, at every tolerance that was detected.

Run from motion-gen/:
  walking\\.venv\\Scripts\\python -m benchmark.score --reference cook_egg --contacts benchmark/runs/M03/contacts

Reads benchmark/references/<id>/reference.json and every contacts_<T>mm.json in --contacts.
Writes score_<id>.json next to them: per tolerance the ordered, any-hand and unordered scores with
the matched, missed and extra events, and the mean over tolerances.
Use --draft to score against draft.json before it is frozen (for testing only).
"""

import argparse
import json
from pathlib import Path

from .metric import score
from .reference import REFS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", required=True)
    ap.add_argument("--contacts", required=True)
    ap.add_argument("--draft", action="store_true")
    a = ap.parse_args()
    ref_file = REFS / a.reference / ("draft.json" if a.draft else "reference.json")
    ref = json.loads(ref_file.read_text(encoding="utf-8"))
    reference = [(e["a"], e["b"], e["type"]) for e in ref["events"]]
    folder = Path(a.contacts)
    per_tol = {}
    for f in sorted(folder.glob("contacts_*mm.json")):
        per_tol[f.stem.split("_")[1]] = score(reference, json.loads(f.read_text()), ref["objects"])
    if not per_tol:
        raise SystemExit(f"no contacts_*mm.json in {folder}")
    mean = {k: {m: round(sum(s[k][m] for s in per_tol.values()) / len(per_tol), 4) for m in ("recall", "precision", "f1")}
            for k in ("ordered", "ordered_any_hand", "unordered")}
    out = {"reference": a.reference, "reference_file": str(ref_file), "frozen": not a.draft, "contacts": str(folder),
           "mean_over_tolerances": mean, "per_tolerance": per_tol}
    (folder / f"score_{a.reference}.json").write_text(json.dumps(out, indent=1))
    print(f"reference {a.reference} ({'draft' if a.draft else 'frozen'}), {len(reference)} expected events")
    print(f"{'tolerance':>10} {'recall':>7} {'precision':>9} {'f1':>6} | any hand: {'recall':>6} | unordered: {'recall':>6}")
    for t, s in per_tol.items():
        o, h, u = s["ordered"], s["ordered_any_hand"], s["unordered"]
        print(f"{t:>10} {o['recall']:7.2f} {o['precision']:9.2f} {o['f1']:6.2f} |           {h['recall']:6.2f} |            {u['recall']:6.2f}")
    m = mean["ordered"]
    print(f"{'mean':>10} {m['recall']:7.2f} {m['precision']:9.2f} {m['f1']:6.2f}")


if __name__ == "__main__":
    main()
