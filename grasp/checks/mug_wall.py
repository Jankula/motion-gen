"""Check 5: do finger bones pass through the 3 mm mug wall after ContactOpt?

A bone (straight segment between two of MANO's 21 joints) with one end outside the
mug body and the other inside the cup cavity, both ends below the rim, must cross the wall.
"""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import co_env, numpy as np
c = np.array([-0.0209, 0.0164]); RIM, INNER, OUTER, FLOOR = 0.0808, 0.0387, 0.042, 0.006
BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12),
         (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]
FINGER = {1: 'thumb', 2: 'thumb', 3: 'thumb', 4: 'thumb', 5: 'index', 6: 'index', 7: 'index', 8: 'index', 9: 'middle', 10: 'middle',
          11: 'middle', 12: 'middle', 13: 'ring', 14: 'ring', 15: 'ring', 16: 'ring', 17: 'pinky', 18: 'pinky', 19: 'pinky', 20: 'pinky'}
# joints sit inside the finger, ~8 mm under the skin; sample along each bone
for part in ('exact', 'norestart', 'perturb'):
    p = 'runs/G02-contactopt-own-grasps/results_%s.pkl' % part
    if not os.path.exists(p):
        continue
    for r in pickle.load(open(p, 'rb')):
        if r['grasp'] != 'mug':
            continue
        for ph in ('in', 'out'):
            j = r[ph].hand_joints
            through = []
            for a, b in BONES:
                t = np.linspace(0, 1, 50)[:, None]
                s = j[a] * (1 - t) + j[b] * t
                rad = np.linalg.norm(s[:, :2] - c, axis=1)
                below = s[:, 2] < RIM - 0.002
                if (below.all() and (rad > OUTER).any() and ((rad < INNER) & (s[:, 2] > FLOOR)).any()):
                    through.append(FINGER[b])
            tag = 'seed %d' % r['seed'] if part == 'exact' else 'level %d draw %d' % (r['level'], r['draw'])
            print('%-8s %-18s %-4s bones through the wall: %s' % (part, tag, ph, sorted(set(through)) or 'none'))
