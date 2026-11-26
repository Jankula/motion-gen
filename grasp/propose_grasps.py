"""Hand-designed (coarse) grasp proposals for the G02 objects.

A proposal is described the way a person or planner would describe it:
  * where the palm should touch the object (a point) and at what stand-off,
  * which way the palm faces (palm normal, pointing into the object),
  * which way the fingers point (perpendicular to the palm normal),
  * how much the fingers and thumb are curled (one number each, in radians).
No contact-based closing or optimisation is done here: that is ContactOpt's job.

MANO's rest frame (measured, see report): fingers point -x, palm faces -y,
thumb side is +z; fingers curl by rotating about +z; the thumb opposes by
rotating its base about +x and curls about -y.

Writes objects/<name>/object.obj and runs/G02-.../proposals.json.
"""
import json
import os
import sys

import numpy as np
import torch
import trimesh

import co_env  # noqa: F401
import contactopt.util as util
from manopth.manolayer import ManoLayer

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, 'objects', 'raw')

OBJECTS = {
    'mug': '025_mug',
    'drill': '035_power_drill',
    'softball': '054_softball',
}

# One proposal per object. Units: metres, radians.
PROPOSALS = {
    'mug': dict(object='mug', palm_point=[-0.021, 0.016 + 0.042, 0.040], palm_normal=[0, -1, 0],
                finger_dir=[-1, 0, 0], curl=0.55, thumb_oppose=0.9, thumb_curl=0.3, standoff=0.004,
                description='power wrap around the mug body, palm on the +y side, thumb up, handle away'),
    'drill': dict(object='drill', palm_point=[0.017, 0.000, 0.024], palm_normal=[-1, 0, 0],
                  finger_dir=[0, 0, -1], curl=0.85, thumb_oppose=0.7, thumb_curl=0.4, standoff=0.004,
                  description='power grip on the handle, palm on its back, fingers round the front, thumb towards the motor'),
    'softball': dict(object='softball', palm_point=[-0.020, 0.011, 0.047 + 0.048], palm_normal=[0, 0, -1],
                     finger_dir=[1, 0, 0], curl=0.45, thumb_oppose=1.0, thumb_curl=0.2, standoff=0.004,
                     description='spherical grasp from above, palm on top of the ball, fingers and thumb down its sides'),
}


def load_object(name):
    src = os.path.join(RAW, OBJECTS[name], OBJECTS[name], 'google_16k', 'nontextured.ply')
    mesh = trimesh.load(src, process=False)
    out_dir = os.path.join(HERE, 'objects', name)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'object.obj')
    if not os.path.exists(path):
        mesh.export(path)
    return mesh


def axis_angle_pose(curl, thumb_oppose, thumb_curl):
    """48-d MANO pose (root zero + 15 joints, flat-hand convention)."""
    p = np.zeros(48)
    finger_joints = {'index': [1, 2, 3], 'middle': [4, 5, 6], 'pinky': [7, 8, 9], 'ring': [10, 11, 12]}
    share = [1.0, 1.1, 0.7]          # MCP, PIP, DIP share of the curl
    for joints in finger_joints.values():
        for j, s in zip(joints, share):
            p[3 * j + 2] = curl * s  # rotation about +z = flexion
    p[3 * 13 + 0] = thumb_oppose     # thumb base: towards the palm
    p[3 * 13 + 1] = -0.3 * thumb_oppose
    p[3 * 14 + 1] = -thumb_curl
    p[3 * 15 + 1] = -thumb_curl
    return p


def frame_rotation(palm_normal, finger_dir):
    n = np.asarray(palm_normal, float); n /= np.linalg.norm(n)
    f = np.asarray(finger_dir, float); f -= n * f.dot(n); f /= np.linalg.norm(f)
    # MANO rest: e_x = -fingers, e_y = -palm normal, e_z = thumb side
    R = np.stack([-f, -n, np.cross(-f, -n)], axis=1)
    assert np.allclose(R.T @ R, np.eye(3), atol=1e-6) and np.linalg.det(R) > 0
    return R


def build(spec):
    from scipy.spatial.transform import Rotation
    R = frame_rotation(spec['palm_normal'], spec['finger_dir'])
    pose48 = axis_angle_pose(spec['curl'], spec['thumb_oppose'], spec['thumb_curl'])
    pose48[:3] = Rotation.from_matrix(R).as_rotvec()
    beta = np.zeros(10)
    old = os.getcwd()
    pca18 = util.fit_pca_to_axang(pose48, beta)          # the authors' converter (45 axis-angle -> 15 PCA)
    os.chdir(old)

    mano = ManoLayer(use_pca=True, ncomps=15, side='right', flat_hand_mean=False)
    v, j = mano(torch.Tensor(pca18).unsqueeze(0), torch.zeros(1, 10))
    v, j = v[0].detach().numpy() / 1000, j[0].detach().numpy() / 1000
    n = np.asarray(spec['palm_normal'], float); n /= np.linalg.norm(n)
    palm_centre = j[[0, 5, 9, 13, 17]].mean(0)
    near = v[np.linalg.norm(v - palm_centre, axis=1) < 0.03]
    palm_surface = near[np.argmax((near - palm_centre) @ n)]     # most palm-ward vertex near the palm centre
    target = np.asarray(spec['palm_point'], float) - n * spec['standoff']
    trans = target - palm_surface
    return dict(spec, beta=beta.tolist(), pose=pca18.tolist(), trans=trans.tolist(), pose48=pose48.tolist())


def main(out_json):
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    out = {}
    for name, spec in PROPOSALS.items():
        load_object(spec['object'])
        out[name] = build(spec)
        print(name, 'pca pose', np.round(out[name]['pose'], 2).tolist(), 'trans', np.round(out[name]['trans'], 3).tolist())
    with open(out_json, 'w') as f:
        json.dump(out, f, indent=1)
    print('wrote', out_json)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'runs', 'G02-contactopt-own-grasps', 'proposals.json'))
