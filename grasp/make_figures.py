"""Pictures and videos for the G01/G02 reports.

  python make_figures.py g02     # before/after, predicted contact, optimisation videos, perturbation sheet
  python make_figures.py g01     # before / after / ground truth for the 10 HO-3D demo grasps
"""
import json
import os
import pickle
import sys

import imageio.v2 as imageio
import numpy as np
from PIL import ImageDraw

import co_env
import grasp_render as gr
from contactopt.hand_object import HandObject

HERE = os.path.dirname(os.path.abspath(__file__))
F = HandObject.closed_faces


def views_for(name):
    return {'mug': [(90, 15), (180, 15), (0, 70)], 'drill': [(0, 15), (180, 15), (90, 70)],
            'softball': [(0, 15), (180, 15), (90, 15)]}.get(name, [(0, 15), (120, 15), (240, 15)])


def g02():
    run = os.path.join(HERE, 'runs', 'G02-contactopt-own-grasps')
    vid = os.path.join(run, 'videos'); os.makedirs(vid, exist_ok=True)
    res = pickle.load(open(os.path.join(run, 'results_exact.pkl'), 'rb'))
    met = json.load(open(os.path.join(run, 'metrics_exact.json')))
    props = json.load(open(os.path.join(run, 'proposals.json')))

    def line(m):
        return '%d fingers touching, deepest %.1f mm, overlap %.1f cm3, coverage %.1f %%, force closure %s' % (
            m['n_fingers_in_contact'], m['penetration_max_mm'], m['intersection_cm3'], m['coverage_pct'], 'yes' if m['force_closure'] else 'no')

    rows = []
    for name in props:
        r = next(x for x in res if x['grasp'] == name and x['seed'] == 0)
        m = next(x for x in met if x['grasp'] == name and x['seed'] == 0)
        v = views_for(name)
        a = gr.render_views(r['in'].hand_verts, F, r['in'].obj_verts, r['in'].obj_faces, v, size=(330, 330),
                            label='%s  BEFORE (our proposal): %s' % (name, line(m['before'])))
        b = gr.render_views(r['out'].hand_verts, F, r['out'].obj_verts, r['out'].obj_faces, v, size=(330, 330),
                            label='%s  AFTER ContactOpt: %s' % (name, line(m['after'])))
        c = gr.render_views(r['in'].hand_verts, F, r['in'].obj_verts, r['in'].obj_faces, v, size=(330, 330),
                            hand_contact=r['target_hand_contact'], obj_contact=r['target_obj_contact'],
                            label='%s  contact predicted by DeepContact from the proposal (bright = contact), drawn on the proposal' % name)
        img = gr.stack([a, b, c])
        img.save(os.path.join(vid, '%s_before_after.png' % name))
        rows.append(img)
        # optimisation video (best restart), preceded by the proposal itself
        frames = [r['in'].hand_verts] * 8 + list(r['history']) + [r['out'].hand_verts] * 12
        w = imageio.get_writer(os.path.join(vid, '%s_optimisation.mp4' % name), fps=12, macro_block_size=1)
        n_hist = len(r['history'])
        for i, hv in enumerate(frames):
            if i < 8:
                lab = 'proposal'
            elif i < 8 + n_hist:
                lab = 'ContactOpt iteration %d / 250 (best of 8 restarts; it starts from a jittered copy)' % min((i - 8) * 5, 250)
            else:
                lab = 'result'
            im = gr.render_views(hv, F, r['in'].obj_verts, r['in'].obj_faces, v[:2], size=(360, 360), label='%s: %s' % (name, lab))
            w.append_data(np.asarray(im))
        w.close()
        print('done', name)
    gr.stack(rows).save(os.path.join(vid, 'all_before_after.png'))

    # perturbation sheet: for each object, proposal result + one result per level
    p = os.path.join(run, 'results_perturb.pkl')
    if os.path.exists(p):
        pres = pickle.load(open(p, 'rb'))
        pm = json.load(open(os.path.join(run, 'metrics_perturb.json')))
        for name in props:
            ims = []
            for lvl in (1, 2, 3):
                for k in range(3):
                    r = next(x for x in pres if x['grasp'] == name and x['level'] == lvl and x['draw'] == k)
                    m = next(x for x in pm if x['grasp'] == name and x['level'] == lvl and x['draw'] == k)
                    lab = 'moved %d cm, turned %d deg, draw %d: before %d fingers / after %d fingers, closure %s' % (
                        round(m['shift_m'] * 100), m['turn_deg'], k + 1, m['before']['n_fingers_in_contact'],
                        m['after']['n_fingers_in_contact'], 'yes' if m['after']['force_closure'] else 'no')
                    before = gr.render_views(r['in'].hand_verts, F, r['in'].obj_verts, r['in'].obj_faces, views_for(name)[:1], size=(260, 260))
                    after = gr.render_views(r['out'].hand_verts, F, r['out'].obj_verts, r['out'].obj_faces, views_for(name)[:2], size=(260, 260))
                    row = gr.Image.new('RGB', (260 * 3 + 20, 290), 'white')
                    row.paste(before, (0, 30)); row.paste(after, (280, 30))
                    ImageDraw.Draw(row).text((6, 6), lab, fill=(0, 0, 0), font=gr._font(15))
                    ImageDraw.Draw(row).text((262, 140), '->', fill=(0, 0, 0), font=gr._font(18))
                    ims.append(row)
            gr.stack(ims).save(os.path.join(vid, '%s_perturbations.png' % name))
            print('perturbation sheet', name)


def g01(pkl):
    run = os.path.dirname(os.path.abspath(pkl))
    vid = os.path.join(run, 'videos'); os.makedirs(vid, exist_ok=True)
    data = pickle.load(open(os.path.join(co_env.CONTACTOPT_DIR, 'data', 'ho3d_image_demo.pkl'), 'rb'))
    data = [s for s in data if s['num_verts_in_contact'] >= 1]
    runs = pickle.load(open(pkl, 'rb'))
    rows = json.load(open(os.path.join(run, 'metrics_per_grasp.json')))
    run_name = os.path.basename(pkl)
    ims = []
    for i, (s, r) in enumerate(zip(data, runs)):
        m = next(x for x in rows if x['run'] == run_name and x['i'] == i)
        v = [(0, 15), (120, 15), (240, 15)]
        tiles = []
        for ho, lab in ((s['ho_aug'], 'BEFORE (image estimate), joint error %.0f mm' % m['mpjpe_in_mm']),
                        (r['out_ho'], 'AFTER ContactOpt, joint error %.0f mm' % m['mpjpe_out_mm']),
                        (s['ho_gt'], 'GROUND TRUTH')):
            tiles.append(gr.render_views(ho.hand_verts, F, ho.obj_verts, ho.obj_faces, v[:2], size=(240, 240), label=lab))
        row = gr.Image.new('RGB', (sum(t.width for t in tiles) + 20, tiles[0].height + 26), 'white')
        x = 0
        for t in tiles:
            row.paste(t, (x, 26)); x += t.width + 10
        ImageDraw.Draw(row).text((6, 4), 'grasp %d: %s' % (i, m['object']), fill=(0, 0, 0), font=gr._font(17))
        ims.append(row)
    gr.stack(ims).save(os.path.join(vid, 'before_after_gt.png'))


if __name__ == '__main__':
    if sys.argv[1] == 'g02':
        g02()
    else:
        g01(sys.argv[2])
