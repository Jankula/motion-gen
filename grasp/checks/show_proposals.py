import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import co_env, numpy as np, torch, trimesh
import grasp_render as gr
from contactopt.hand_object import HandObject
props = json.load(open(sys.argv[1]))
ims = []
for name, p in props.items():
    m = trimesh.load(os.path.join('objects', p['object'], 'object.obj'), process=False)
    ho = HandObject(); ho.load_from_mano_params(p['beta'], p['pose'], p['trans'], m.faces, m.vertices)
    ims.append(gr.render_views(ho.hand_verts, HandObject.closed_faces, ho.obj_verts, ho.obj_faces,
                               [(0, 15), (90, 15), (180, 15), (270, 15), (0, 75)], size=(300, 300), label=name + ': ' + p['description']))
gr.stack(ims).save(sys.argv[2])
