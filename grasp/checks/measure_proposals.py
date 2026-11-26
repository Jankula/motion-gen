import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import co_env, trimesh, numpy as np
import grasp_metrics as gm
from contactopt.hand_object import HandObject
props = json.load(open('runs/G02-contactopt-own-grasps/proposals.json'))
for n, p in props.items():
    m = trimesh.load('objects/%s/object.obj' % p['object'], process=False)
    ho = HandObject(); ho.load_from_mano_params(p['beta'], p['pose'], p['trans'], m.faces, m.vertices)
    t = time.time(); r = gm.measure(ho.hand_verts, HandObject.closed_faces, ho.obj_verts, ho.obj_faces)
    print(n, '%.1fs' % (time.time() - t), {k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items() if k != 'fingertip_gap_mm'}, {k: round(v, 1) for k, v in r['fingertip_gap_mm'].items()})
