"""Picture: the mug result with a see-through mug, to see whether fingers pass through the wall."""
import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import co_env, numpy as np, pyvista as pv
from PIL import Image
import grasp_render as gr
from contactopt.hand_object import HandObject
res = pickle.load(open('runs/G02-contactopt-own-grasps/results_exact.pkl', 'rb'))
r = next(x for x in res if x['grasp'] == 'mug' and x['seed'] == 0)
tiles = []
for az, el in [(90, 10), (135, 35), (90, 60)]:
    p = pv.Plotter(off_screen=True, window_size=(420, 420)); p.set_background('white')
    p.add_mesh(pv.PolyData(r['out'].obj_verts, gr._faces_pv(r['out'].obj_faces)), color=(120, 130, 150), opacity=0.3)
    p.add_mesh(pv.PolyData(r['out'].hand_verts, gr._faces_pv(HandObject.closed_faces)), color=gr.HAND_RGB, smooth_shading=True)
    c = r['out'].obj_verts.mean(0); a, e = np.radians(az), np.radians(el)
    d = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
    p.camera_position = [tuple(c + d * 0.4), tuple(c), (0, 0, 1)]
    tiles.append(Image.fromarray(p.screenshot(return_img=True))); p.close()
out = Image.new('RGB', (420 * 3, 420), 'white')
for i, t in enumerate(tiles): out.paste(t, (420 * i, 0))
out.save('runs/G02-contactopt-own-grasps/videos/mug_after_xray.png')
