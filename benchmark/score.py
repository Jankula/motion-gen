"""Score one motion against a frozen reference, at every tolerance that was detected.

Run from motion-gen/:
  walking\\.venv\\Scripts\\python -m benchmark.score --reference cook_egg --contacts benchmark/runs/M03/contacts

Reads benchmark/references/<id>/reference.json, every contacts_<T>mm.json and final_state.json in
--contacts. Writes score_<id>.json next to them: per tolerance the event scores (ordered = the
reference's partial order, strict, any hand, unordered; matched, missed, extra events; bumps)
and the end-state check, plus the means over tolerances.
Use --draft to score against draft.json before it is frozen (for testing only).
"""

import argparse
import json
from pathlib import Path

from .metric import end_state_score, score
from .reference import REFS, load_reference


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", required=True)
    ap.add_argument("--contacts", required=True)
    ap.add_argument("--draft", action="store_true")
    a = ap.parse_args()
    ref = load_reference(a.reference, a.draft)
    folder = Path(a.contacts)
    final_file = folder / "final_state.json"
    final = json.loads(final_file.read_text()) if final_file.exists() else None
    conditions = ref.get("end_state", [])
    per_tol = {}
    for f in sorted(folder.glob("contacts_*mm.json")):
        d = json.loads(f.read_text())
        s = score(ref["events"], d, ref["objects"])
        if conditions:
            s["end_state"] = end_state_score(conditions, final, d["tolerance_m"]) if final else "final_state.json missing"
        per_tol[f.stem.split("_")[1]] = s
    if not per_tol:
        raise SystemExit(f"no contacts_*mm.json in {folder}")
    n = len(per_tol)
    mean = {k: {m: round(sum(s[k][m] for s in per_tol.values()) / n, 4) for m in ("recall", "precision", "f1")}
            for k in ("ordered", "strict", "ordered_any_hand", "unordered")}
    mean["ordered"]["precision_without_bumps"] = round(sum(s["ordered"]["precision_without_bumps"] for s in per_tol.values()) / n, 4)
    if conditions and final:
        mean["end_state"] = round(sum(s["end_state"]["share"] for s in per_tol.values()) / n, 4)
    out = {"reference": a.reference, "frozen": not a.draft, "contacts": str(folder),
           "mean_over_tolerances": mean, "per_tolerance": per_tol}
    (folder / f"score_{Path(a.reference).stem}{'_draft' if a.draft else ''}.json").write_text(json.dumps(out, indent=1))

    print(f"reference {a.reference} ({'draft' if a.draft else 'frozen'}): {len(ref['events'])} expected events, "
          f"{len(conditions)} end conditions")
    print(f"{'tolerance':>9} | {'recall':>6} {'prec':>5} {'f1':>5} {'bumps':>5} | {'strict':>6} {'anyhand':>7} {'no-order':>8} | {'end':>5}")
    for t, s in per_tol.items():
        o = s["ordered"]
        es = s.get("end_state")
        end = f"{es['satisfied']}/{es['conditions']}" if isinstance(es, dict) else "-"
        print(f"{t:>9} | {o['recall']:6.2f} {o['precision']:5.2f} {o['f1']:5.2f} {o['bumps']:5d} | "
              f"{s['strict']['recall']:6.2f} {s['ordered_any_hand']['recall']:7.2f} {s['unordered']['recall']:8.2f} | {end:>5}")
    m = mean["ordered"]
    print(f"{'mean':>9} | {m['recall']:6.2f} {m['precision']:5.2f} {m['f1']:5.2f}       |"
          + (f"{'':26}| {mean['end_state']:.2f}" if "end_state" in mean else ""))


if __name__ == "__main__":
    main()
