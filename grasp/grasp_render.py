"""Off-screen pictures of a hand + object (pyvista), optionally coloured by contact.

ContactOpt's own visualiser needs interactive Open3D windows; this replaces it
with still images so results can be put in reports.
"""
import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

HAND_RGB = (224, 172, 105)
OBJ_RGB = (150, 160, 175)


def _faces_pv(f):
    f = np.asarray(f, dtype=np.int64)
    return np.hstack([np.full((len(f), 1), 3), f]).ravel()


def _colormap(c, cmap='inferno'):
    import matplotlib
    c = np.clip(np.asarray(c, dtype=float).reshape(-1), 0, 1)
    return (matplotlib.colormaps[cmap](0.15 + 0.85 * c)[:, :3] * 255).astype(np.uint8)


def render_views(hand_verts, hand_faces, obj_verts, obj_faces, views, size=(420, 420),
                 hand_contact=None, obj_contact=None, hand_alpha=1.0, label=None, extra_points=None):
    """views: list of (azimuth_deg, elevation_deg) around the object centre. Returns PIL image row."""
    centre = obj_verts.mean(0)
    allv = obj_verts if hand_verts is None else np.vstack([hand_verts, obj_verts])
    radius = np.linalg.norm(allv - centre, axis=1).max()
    tiles = []
    for az, el in views:
        p = pv.Plotter(off_screen=True, window_size=size)
        p.set_background('white')
        om = pv.PolyData(np.asarray(obj_verts, float), _faces_pv(obj_faces))
        if obj_contact is not None:
            om['rgb'] = _colormap(obj_contact)
            p.add_mesh(om, scalars='rgb', rgb=True, smooth_shading=True)
        else:
            p.add_mesh(om, color=OBJ_RGB, smooth_shading=True)
        if hand_verts is not None:
            hm = pv.PolyData(np.asarray(hand_verts, float), _faces_pv(hand_faces))
            if hand_contact is not None:
                hm['rgb'] = _colormap(hand_contact)
                p.add_mesh(hm, scalars='rgb', rgb=True, smooth_shading=True, opacity=hand_alpha)
            else:
                p.add_mesh(hm, color=HAND_RGB, smooth_shading=True, opacity=hand_alpha)
        if extra_points is not None:
            for pts, col in extra_points:
                p.add_points(np.asarray(pts, float), color=col, point_size=9, render_points_as_spheres=True)
        a, e = np.radians(az), np.radians(el)
        d = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
        p.camera_position = [tuple(centre + d * radius * 3.2), tuple(centre), (0, 0, 1) if abs(el) < 80 else (0, 1, 0)]
        p.camera.view_angle = 30
        img = p.screenshot(return_img=True)
        p.close()
        tiles.append(Image.fromarray(img))
    w, h = size
    out = Image.new('RGB', (w * len(tiles), h + (28 if label else 0)), 'white')
    for i, t in enumerate(tiles):
        out.paste(t, (i * w, 28 if label else 0))
    if label:
        ImageDraw.Draw(out).text((8, 6), label, fill=(0, 0, 0), font=_font(18))
    return out


def _font(sz):
    for name in ('arial.ttf', 'DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(name, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def stack(images, pad=6):
    w = max(i.width for i in images)
    h = sum(i.height for i in images) + pad * (len(images) - 1)
    out = Image.new('RGB', (w, h), 'white')
    y = 0
    for i in images:
        out.paste(i, (0, y))
        y += i.height + pad
    return out
