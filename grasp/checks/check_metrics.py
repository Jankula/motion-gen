"""Check 3: the grasp measurements on cases with known answers."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import co_env, numpy as np, trimesh, torch
import grasp_metrics as gm
from contactopt.hand_object import HandObject
from manopth.manolayer import ManoLayer
c = np.zeros(3)
tet = np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]]) / np.sqrt(3) * 0.04
print('4 tetrahedral contacts on a sphere: force closure =', gm.ferrari_canny(tet, -tet / 0.04, c))
two = np.array([[0.04, 0, 0], [-0.04, 0, 0]])
print('2 opposite contacts (cannot resist spin about their axis):', gm.ferrari_canny(two, -two / 0.04, c))
one_side = tet.copy(); one_side[:, 2] = np.abs(one_side[:, 2])
print('4 contacts all on the upper half:', gm.ferrari_canny(one_side, -one_side / 0.04, c))
m = ManoLayer(use_pca=True, ncomps=15, flat_hand_mean=False)
v, _ = m(torch.zeros(1, 18), torch.zeros(1, 10)); v = v[0].detach().numpy() / 1000
hand = trimesh.Trimesh(v, HandObject.closed_faces, process=False)
print('closed MANO hand watertight:', hand.is_watertight, ' volume %.1f cm3' % (hand.volume * 1e6))
box = trimesh.creation.box(extents=[0.02, 0.02, 0.02])
print('volume test: box inside itself = %.2f cm3 (true 8.00)' % gm.intersection_volume(box, box, pitch=0.001))
