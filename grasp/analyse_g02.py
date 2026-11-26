"""Tables for the G02 report (prints Markdown).

Part A: the 3 proposals, before and after, 3 seeds.
Part B: proposals moved by 1/2/4 cm and turned by 10/20/30 deg. For each we report:
  start distance   mean joint distance between the moved start and the original proposal
  end distance     mean joint distance between its result and the result of the unmoved proposal (seed 0)
  and the physical measurements of the result.
Seed-to-seed spread for the unmoved proposals (part A) is the reference for "landed on the same grasp".
"""
import json
import os
import pickle

import numpy as np

import co_env  # noqa: F401  (unpickling needs the contactopt package)

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(HERE, 'runs', 'G02-contactopt-own-grasps')


def jd(a, b):
    return float(np.linalg.norm(a - b, axis=1).mean() * 1000)


def fmt(m):
    return '%d | %.1f | %d | %.1f | %.1f | %s (%.2f)' % (m['n_fingers_in_contact'], m['penetration_max_mm'], m['verts_pen_over_2mm'],
                                                    m['intersection_cm3'], m['coverage_pct'], 'yes' if m['force_closure'] else 'no', m['epsilon'])


def main():
    ra = pickle.load(open(os.path.join(RUN, 'results_exact.pkl'), 'rb'))
    ma = json.load(open(os.path.join(RUN, 'metrics_exact.json')))
    print('## Part A\n')
    print('| Grasp | Seed | Stage | Fingers touching | Deepest (mm) | Points > 2 mm | Overlap (cm³) | Coverage (%) | Force closure (ε) | Hand moved (mm) |')
    print('|---|---|---|---|---|---|---|---|---|---|')
    for name in ('mug', 'drill', 'softball'):
        first = True
        for m in [x for x in ma if x['grasp'] == name]:
            if first:
                print('| %s | – | proposal | %s | – |' % (name, fmt(m['before'])))
                first = False
            print('| %s | %d | after | %s | %.0f |' % (name, m['seed'], fmt(m['after']), m['hand_move_mm']))
    print('\nSeed-to-seed spread of the result (mean joint distance between results of different seeds):')
    ref = {}
    for name in ('mug', 'drill', 'softball'):
        outs = [r['out'].hand_joints for r in ra if r['grasp'] == name]
        ref[name] = next(r['out'].hand_joints for r in ra if r['grasp'] == name and r['seed'] == 0)
        d = [jd(outs[i], outs[j]) for i in range(3) for j in range(i + 1, 3)]
        print('  %s: %s mm' % (name, ', '.join('%.0f' % x for x in d)))
    tm = [x['timing'] for x in ma if x['grasp'] == 'mug']
    print('\nTiming part A:', tm)

    pb = os.path.join(RUN, 'results_perturb.pkl')
    if not os.path.exists(pb):
        return
    rb = pickle.load(open(pb, 'rb'))
    mb = json.load(open(os.path.join(RUN, 'metrics_perturb.json')))
    prop = {r['grasp']: r['in'].hand_joints for r in ra if r['seed'] == 0}
    print('\n## Part B\n')
    print('| Grasp | Moved / turned | Draw | Start distance (mm) | End distance (mm) | Fingers before → after | Deepest after (mm) | Overlap after (cm³) | Force closure after |')
    print('|---|---|---|---|---|---|---|---|---|')
    summary = {}
    for r in rb:
        m = next(x for x in mb if x['grasp'] == r['grasp'] and x['level'] == r['level'] and x['draw'] == r['draw'])
        s, e = jd(r['in'].hand_joints, prop[r['grasp']]), jd(r['out'].hand_joints, ref[r['grasp']])
        summary.setdefault((r['grasp'], r['level']), []).append((s, e, m))
        print('| %s | %d cm / %d° | %d | %.0f | %.0f | %d → %d | %.1f | %.1f | %s |' % (
            r['grasp'], round(m['shift_m'] * 100), m['turn_deg'], r['draw'] + 1, s, e, m['before']['n_fingers_in_contact'],
            m['after']['n_fingers_in_contact'], m['after']['penetration_max_mm'], m['after']['intersection_cm3'],
            'yes' if m['after']['force_closure'] else 'no'))
    print('\nSummary per level (means over the 3 draws, then over objects):')
    for lvl in (1, 2, 3):
        rows = [v for (g, l), vs in summary.items() if l == lvl for v in vs]
        print('  level %d: start %.0f mm, end %.0f mm, fingers after %.1f, closure %d/%d, deepest %.1f mm, overlap %.1f cm3' % (
            lvl, np.mean([x[0] for x in rows]), np.mean([x[1] for x in rows]), np.mean([x[2]['after']['n_fingers_in_contact'] for x in rows]),
            sum(x[2]['after']['force_closure'] for x in rows), len(rows), np.mean([x[2]['after']['penetration_max_mm'] for x in rows]),
            np.mean([x[2]['after']['intersection_cm3'] for x in rows])))
    print('Timing part B:', mb[0]['timing'])


if __name__ == '__main__':
    main()
