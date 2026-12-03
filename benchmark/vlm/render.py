"""Close-up pictures of one moment of a motion, from several sides, for the VLM inspector.

For a hand and an object at a frame, around the point where they are closest:
- only geometry within RADIUS of that point is drawn, so the walls of the fridge do not hide the
  egg inside it;
- the body (skin colour), the object (orange, opaque) and every other object nearby (grey, half
  transparent) are drawn;
- SIX_VIEWS: four sides, from above, and from below, in one 3 x 2 picture with each view labelled;
- the camera follows the object: a moment 0.3 s earlier or later is seen from the same place on
  the object (the egg carried along stays in the middle).

Pictures are made with pyvista off screen. The helpers _faces_pv and _font are copied from
grasp/grasp_render.py.
"""

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

from ..contact.recording import Recording
from ..kitchen import quat as Q

RADIUS = 0.18                   # m of geometry kept around the point
CAMERA_DIST = 0.42              # m from the point
SKIN = (224, 172, 105)
TARGET = (235, 120, 40)
OTHER = (150, 160, 175)
TILE = (400, 400)
# (name, azimuth, elevation) in degrees; azimuth 0 looks from +Z, 90 from +X; Y is up.
SIX_VIEWS = [("front +Z", 0, 20), ("side +X", 90, 20), ("back -Z", 180, 20), ("side -X", 270, 20),
             ("above", 30, 75), ("below", 210, -40)]


def _faces_pv(f):
    f = np.asarray(f, dtype=np.int64)
    return np.hstack([np.full((len(f), 1), 3), f]).ravel()


def _font(sz):
    for name in ('arial.ttf', 'DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(name, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def _crop(v, f, centre, radius):
    """The part of a mesh inside the cube of half-size `radius` around centre, triangles cut at its
    faces (large triangles such as a pan's bottom are kept), as a pyvista mesh, or None."""
    lo, hi = centre - radius, centre + radius
    tri = v[f]
    keep = (tri.max(1) >= lo).all(1) & (tri.min(1) <= hi).all(1)
    if not keep.any():
        return None
    ff = f[keep]
    used, inv = np.unique(ff.ravel(), return_inverse=True)
    m = pv.PolyData(np.asarray(v[used], float), _faces_pv(inv.reshape(-1, 3)))
    m = m.clip_box((lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]), invert=False)
    return m if m.n_cells else None


def follow(rec: Recording, oid, point, f_from, f_to):
    """The point fixed on the object at frame f_from, where it is at frame f_to."""
    if oid not in rec.poses:
        return np.asarray(point, float)
    q0, t0 = rec.pose_at(oid, f_from)
    q1, t1 = rec.pose_at(oid, f_to)
    local = Q.rotate(Q.inv(q0), np.asarray(point, float) - t0)
    return Q.rotate(q1, local) + t1


def nearby_objects(rec: Recording, f, centre, radius, skip=()):
    out = []
    for oid, (v, _) in rec.scene.items():
        if oid in skip:
            continue
        w = rec.vertices_at(oid, f)
        lo, hi = w.min(0), w.max(0)
        if (centre >= lo - radius).all() and (centre <= hi + radius).all():
            out.append(oid)
    return out


def views(rec: Recording, f, target, centre, label, view_list=SIX_VIEWS, radius=RADIUS, dist=CAMERA_DIST, tile=TILE):
    """One picture: the views of view_list in a grid (3 per row), with a caption on top."""
    centre = np.asarray(centre, float)
    body = _crop(rec.body_vertices[f], rec.body_faces, centre, radius)
    tv, tf = rec.vertices_at(target, f), rec.scene[target][1]
    obj = _crop(tv, tf, centre, radius)
    others = []
    for oid in nearby_objects(rec, f, centre, radius, skip=(target,)):
        m = _crop(rec.vertices_at(oid, f), rec.scene[oid][1], centre, radius)
        if m is not None:
            others.append(m)
    p = pv.Plotter(off_screen=True, window_size=tile)
    p.set_background("white")
    for m in others:
        p.add_mesh(m, color=OTHER, opacity=0.35, smooth_shading=True)
    if obj is not None:
        p.add_mesh(obj, color=TARGET, smooth_shading=True)
    if body is not None:
        p.add_mesh(body, color=SKIN, smooth_shading=True)
    tiles = []
    for name, az, el in view_list:
        a, e = np.radians(az), np.radians(el)
        d = np.array([np.cos(e) * np.sin(a), np.sin(e), np.cos(e) * np.cos(a)])
        up = (0, 1, 0) if abs(el) < 70 else (-np.sin(a), 0, -np.cos(a))
        p.camera_position = [tuple(centre + d * dist), tuple(centre), up]
        p.camera.view_angle = 40
        p.reset_camera_clipping_range()
        p.render()                              # without it every view repeats the first one
        img = Image.fromarray(p.screenshot(return_img=True))
        ImageDraw.Draw(img).text((8, 6), name, fill=(0, 0, 0), font=_font(16))
        tiles.append(img)
    p.close()
    cols = min(3, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    w, h = tile
    out = Image.new("RGB", (w * cols, h * rows + 34), "white")
    for i, t in enumerate(tiles):
        out.paste(t, ((i % cols) * w, 34 + (i // cols) * h))
    ImageDraw.Draw(out).text((8, 8), label, fill=(0, 0, 0), font=_font(18))
    return out
