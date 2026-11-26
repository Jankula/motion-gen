"""Viewer: pictures of the person (one pose or frames of a motion) from the angles the agent asks for.

Preset cameras are placed relative to the person (where the hips are and which way they face):
front, back, left, right (the person's own left and right), the four diagonals, top, and close
views of each hand. Or the agent gives a camera position and the point to look at. Furniture
between the camera and what it looks at is drawn see-through, so a door or a fridge wall never
hides the hand. Several views are put side by side into one labelled picture.
"""

from pathlib import Path

import numpy as np

from brickenv import quat as Q
from brickenv.render_scene import (BODY_COLOR, CATEGORY_COLORS, HIDE_ALWAYS, HIGHLIGHT, SMALL_COLOR, STRUCTURE,
                                   _vertex_normals)

PRESETS = ("front", "back", "left", "right", "front_left", "front_right", "back_left", "back_right", "top",
           "hand_left", "hand_right", "feet")
TILE = (560, 400)
SEE_THROUGH = 0.25


def _seg_hits_box(a, b, lo, hi):
    """Does segment a->b pass through the box [lo, hi]?"""
    d = b - a
    t0, t1 = 0.0, 1.0
    for k in range(3):
        if abs(d[k]) < 1e-12:
            if a[k] < lo[k] or a[k] > hi[k]:
                return False
            continue
        u0, u1 = (lo[k] - a[k]) / d[k], (hi[k] - a[k]) / d[k]
        if u0 > u1:
            u0, u1 = u1, u0
        t0, t1 = max(t0, u0), min(t1, u1)
        if t0 > t1:
            return False
    return True


class Viewer:
    def __init__(self, world, body, skel):
        self.world, self.body, self.skel = world, body, skel
        lo, hi = world.scene.floor_bounds
        self.room_lo, self.room_hi = lo, hi

    # ---- cameras -------------------------------------------------------------------------------------
    def _free(self, centre, direction, far, near=0.7, doors=None):
        """The farthest point from centre along direction (up to `far`) whose line back to the person
        (beyond `near`) keeps 12 cm from all furniture, walls and doors."""
        obs = self.world.obstacles(doors or {})
        d = direction / np.linalg.norm(direction)
        best = centre + near * d
        for t in np.arange(near, far + 1e-6, 0.1):
            seg = centre + np.linspace(near, t, max(2, int((t - near) / 0.05) + 1))[:, None] * d
            if obs.distance(seg).min() < 0.12:
                break
            best = centre + t * d
        return best

    def camera(self, name, wp, heading, custom=None, doors=None):
        """A camera dict for a preset name, from the person's joints wp (J, 3) and heading (rad)."""
        I = self.skel.index
        if custom is not None:
            return {"position": tuple(custom["position"]), "focal": tuple(custom["look_at"]), "fov": custom.get("fov", 50)}
        hips = wp[0]
        fw = np.array([np.sin(heading), 0.0, np.cos(heading)])
        left = np.cross([0.0, 1.0, 0.0], fw)
        centre = np.array([hips[0], 1.0, hips[2]])
        dirs = {"front": fw, "back": -fw, "left": left, "right": -left, "front_left": fw + left, "front_right": fw - left,
                "back_left": -fw + left, "back_right": -fw - left}
        if name in dirs:
            d = dirs[name] / np.linalg.norm(dirs[name]) * 2.3 + np.array([0.0, 0.55, 0.0])
            pos = self._free(centre, d, np.linalg.norm(d), doors=doors)
            fov = 52 if np.linalg.norm(pos - centre) > 1.6 else 70            # close: a wider lens
            return {"position": tuple(self._inside(pos)), "focal": tuple(centre - np.array([0, 0.1, 0])), "fov": fov}
        if name == "top":
            return {"position": (hips[0], 4.5, hips[2]), "focal": (hips[0], 0.0, hips[2]), "up": tuple(fw), "fov": 50, "max_object_top": 1.6}
        if name == "feet":
            d = 1.3 * (fw - 0.6 * left) / np.linalg.norm(fw - 0.6 * left) - np.array([0, 0.6, 0])
            pos = self._free(centre, d, np.linalg.norm(d), near=0.4, doors=doors)
            return {"position": tuple(self._inside(pos)), "focal": (hips[0], 0.15, hips[2]), "fov": 45}
        if name in ("hand_left", "hand_right"):
            h = wp[I("LeftHand" if name == "hand_left" else "RightHand")]
            tip = wp[I("LeftHandMiddle2" if name == "hand_left" else "RightHandMiddle2")]
            c = (h + tip) / 2
            side = left if name == "hand_left" else -left
            d = 0.6 * side - 0.5 * fw + 0.6 * np.array([0, 1.0, 0])
            pos = c + 0.42 * d / np.linalg.norm(d)
            return {"position": tuple(self._inside(pos)), "focal": tuple(c), "fov": 40}
        raise ValueError(f"unknown view '{name}'; presets: {PRESETS}, or give a custom camera")

    def _inside(self, p):
        lo, hi = self.room_lo, self.room_hi
        return np.array([np.clip(p[0], lo[0] + 0.1, hi[0] - 0.1), np.clip(p[1], 0.2, 2.5), np.clip(p[2], lo[2] + 0.1, hi[2] - 0.1)])

    # ---- one picture ---------------------------------------------------------------------------------
    def picture(self, view, body_verts, doors, objects, highlight=(), size=TILE, text=None):
        import pyvista as pv
        from PIL import Image, ImageDraw, ImageFont

        w = self.world
        w.set_state(doors, objects)
        pl = pv.Plotter(off_screen=True, window_size=list(size), lighting="none")
        pl.set_background("#f5f7fa", top="#c9d6e3")
        cam, focal = np.array(view["position"], float), np.array(view["focal"], float)
        top_limit = view.get("max_object_top")
        for name, (v, f) in w.scene.shell.items():
            if name == "Ceiling" or len(f) == 0 or (top_limit is not None and name in ("Wall", "BackSplash")):
                continue
            pl.add_mesh(pv.PolyData.from_regular_faces(v, f), color=STRUCTURE[name], ambient=0.45, diffuse=0.55)
        a = cam
        b = focal + 0.12 * (cam - focal) / max(np.linalg.norm(cam - focal), 1e-9)       # stop short of the target
        for o in w.scene.objects:
            if o.category.startswith(HIDE_ALWAYS):
                continue
            lo, hi = o.bbox
            if top_limit is not None and (lo[1] > top_limit or o.category == "UpperCabinets"):
                continue
            color = HIGHLIGHT if o.id in highlight else CATEGORY_COLORS.get(o.category, SMALL_COLOR)
            if o.id in w.movable and o.id not in highlight and o.id not in objects:
                color = SMALL_COLOR
            opacity = SEE_THROUGH if (top_limit is None and _seg_hits_box(a, b, lo - 0.01, hi + 0.01)) else 1.0
            pl.add_mesh(pv.PolyData.from_regular_faces(o.vertices, o.faces), color=color, ambient=0.4, diffuse=0.6,
                        specular=0.05, opacity=opacity)
        for bv in ([body_verts] if np.ndim(body_verts) == 2 else list(body_verts)):
            mesh = pv.PolyData.from_regular_faces(np.array(bv, float), self.body.faces)
            mesh.point_data.active_normals = _vertex_normals(mesh.points, self.body.faces)
            pl.add_mesh(mesh, color=BODY_COLOR, interpolation="phong", ambient=0.3, diffuse=0.7, specular=0.1)
        pl.add_light(pv.Light(position=(0.5, 6.0, 1.0), focal_point=(0, 0, 0), light_type="scene light", intensity=0.8))
        pl.add_light(pv.Light(light_type="headlight", intensity=0.4))
        pl.camera.position, pl.camera.focal_point = tuple(cam), tuple(focal)
        pl.camera.up = view.get("up", (0, 1, 0))
        pl.camera.view_angle = view.get("fov", 50)
        pl.show(auto_close=False)
        img = pl.screenshot(return_img=True)
        pl.close()
        w.rest_state()
        if text:
            im = Image.fromarray(img)
            d = ImageDraw.Draw(im)
            font = ImageFont.load_default(size=15)
            d.rectangle([0, 0, size[0], 22], fill=(255, 255, 255))
            d.text((6, 3), text, fill=(20, 20, 20), font=font)
            img = np.asarray(im)
        return img

    def sheet(self, images, path, cols=3):
        """Tiles into one PNG."""
        from PIL import Image
        h, w = images[0].shape[:2]
        rows = (len(images) + cols - 1) // cols
        cols = min(cols, len(images))
        out = np.full((rows * h, cols * w, 3), 255, np.uint8)
        for k, im in enumerate(images):
            r, c = divmod(k, cols)
            out[r * h:(r + 1) * h, c * w:(c + 1) * w] = im[..., :3]
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(out).save(path)
        return str(path)

    def views(self, pos, quat, verts, doors, objects, names, path, frame_labels=None, highlight=(), custom=None):
        """Pictures of poses (K frames) from the named views: one tile per (frame, view), saved as one sheet.
        pos/quat/verts: (K, ...); doors {id: (K,) deg}; objects {id: ((K,4),(K,3))}."""
        from brickenv.motionbricks_cpu import pose_heading
        tiles = []
        K = len(verts)
        for k in range(K):
            wp, _ = self.skel.fk(pos[k], quat[k])
            heading = float(pose_heading(pos[k], quat[k], self.skel))
            d_k = {i: float(v[k]) for i, v in doors.items()}
            o_k = {i: (q[k], t[k]) for i, (q, t) in objects.items()}
            for n in names:
                cam = self.camera(n, wp, heading, doors=d_k) if n != "custom" else self.camera(None, wp, heading, custom)
                label = f"{n}" + (f" | {frame_labels[k]}" if frame_labels else "")
                tiles.append(self.picture(cam, verts[k], d_k, o_k, highlight, text=label))
        cols = len(names) if len(names) <= 4 else 3
        if K > 1 and len(names) == 1:
            cols = min(4, K)
        return self.sheet(tiles, path, cols=cols)
