"""Close-up pictures of one grasp, for the VLM inspector.

Around the point where the hand and the object are closest, at one frame:
- only geometry within RADIUS of that point is drawn, so the walls of the fridge do not hide the
  egg inside it;
- the body (skin colour), the object (orange, opaque) and every other object nearby (grey, half
  transparent) are drawn;
- one picture per view. A view is (azimuth, elevation, distance). The azimuth is measured around
  the vertical from the side the hand comes from: 0 looks from behind the hand at the object,
  180 from the opposite side (towards the palm), 90 and 270 from the two sides. Elevation is
  positive from above. So the same numbers mean the same thing for every grasp.
- STANDARD_VIEWS: both sides, from above and from below (below shows whether fingers are under
  the object or the palm only rests on top). Above and below are taken diagonally from the
  hand's side (azimuth 45 and 315): from the far side, a door hides the hand on its handle.

Pictures are made with pyvista off screen. The helpers _faces_pv and _font are copied from
grasp/grasp_render.py.
"""

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

from ..contact.recording import Recording

RADIUS = 0.18                   # m of geometry kept around the point
CAMERA_DIST = 0.42              # m from the point
SKIN = (224, 172, 105)
TARGET = (235, 120, 40)
OTHER = (150, 160, 175)
TILE = (560, 560)
# (name, azimuth, elevation), azimuth relative to the hand's approach (see above)
STANDARD_VIEWS = [("side", 90, 15), ("other side", 270, 15), ("above", 45, 60), ("below", 315, -45)]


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


def approach_azimuth(hand_centre, centre):
    """World azimuth (degrees, 0 = from +Z, 90 = from +X) of the side the hand comes from."""
    d = np.asarray(hand_centre, float) - np.asarray(centre, float)
    return float(np.degrees(np.arctan2(d[0], d[2])))


def pictures(rec: Recording, f, target, centre, base_az, views, caption, radius=RADIUS, tile=TILE):
    """One picture per view. views: [(name, azimuth, elevation, distance_m)] with the azimuth
    relative to base_az (the hand's side). Returns a list of PIL images, each captioned."""
    centre = np.asarray(centre, float)
    body = _crop(rec.body_vertices[f], rec.body_faces, centre, radius)
    obj = _crop(rec.vertices_at(target, f), rec.scene[target][1], centre, radius)
    p = pv.Plotter(off_screen=True, window_size=tile)
    p.set_background("white")
    for oid in nearby_objects(rec, f, centre, radius, skip=(target,)):
        m = _crop(rec.vertices_at(oid, f), rec.scene[oid][1], centre, radius)
        if m is not None:
            p.add_mesh(m, color=OTHER, opacity=0.35, smooth_shading=True)
    if obj is not None:
        p.add_mesh(obj, color=TARGET, smooth_shading=True)
    if body is not None:
        p.add_mesh(body, color=SKIN, smooth_shading=True)
    out = []
    for name, az, el, dist in views:
        a, e = np.radians(base_az + az), np.radians(el)
        d = np.array([np.cos(e) * np.sin(a), np.sin(e), np.cos(e) * np.cos(a)])
        up = (0, 1, 0) if abs(el) < 70 else (-np.sin(a), 0, -np.cos(a))
        p.camera_position = [tuple(centre + d * dist), tuple(centre), up]
        p.camera.view_angle = 40
        p.reset_camera_clipping_range()
        p.render()                              # without it every view repeats the first one
        img = Image.fromarray(p.screenshot(return_img=True))
        draw = ImageDraw.Draw(img)
        draw.text((8, 6), caption, fill=(0, 0, 0), font=_font(16))
        draw.text((8, 28), f"{name}: azimuth {az:.0f}, elevation {el:.0f}, distance {dist:.2f} m",
                  fill=(0, 0, 0), font=_font(16))
        out.append(img)
    p.close()
    return out
