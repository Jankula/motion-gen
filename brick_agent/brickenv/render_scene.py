"""Render an iTHOR room with the SOMA body: stills and videos from fixed viewpoints, on the CPU/iGPU.

Plain flat colours by object type (textures are not used). Objects named in `highlight`
are drawn in orange and labelled, so a reader can find them. Built on pyvista, like the
renderer of ../walking.
"""

from pathlib import Path

import numpy as np

from .ithor_scene import Scene

STRUCTURE = {"Floor": "#cfc8bd", "Wall": "#ecebe6", "BackSplash": "#d9d4cc", "Ceiling": "#f4f4f4"}
CATEGORY_COLORS = {
    "CounterTop": "#b9ab95", "KitchenIsland": "#b9ab95", "UpperCabinets": "#a8b6c4", "Cabinet": "#8fa6bf",
    "Drawer": "#8fa6bf", "Shelf": "#a08466", "ShelvingUnit001": "#a08466", "Stool2": "#7b5e45", "Door": "#9c7b58",
    "DoorFrame": "#c8c2b8", "Fridge": "#d5dade", "Stove": "#c3c8cd", "Dishwasher": "#c3c8cd", "Microwave": "#9aa1a8",
    "Toaster": "#b0b5ba", "CoffeeMachine": "#55595e", "Sink": "#b7bec5", "KitchenFaucet": "#9aa1a8",
    "Burner": "#3b3b3b", "StoveKnob": "#2e2e2e", "Pan": "#3a3a3a", "Pot": "#6d7278", "Window": "#bcd7ea",
}
SMALL_COLOR = "#7fa37a"
HIGHLIGHT = "#ff8a1f"
BODY_COLOR = "#d9a07a"
HIDE_ALWAYS = ("CeilingLight", "LightFixture")


def _vertex_normals(v, f):
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    n = np.zeros_like(v)
    for k in range(3):
        np.add.at(n, f[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def standard_views(scene: Scene):
    """Two corner views from just below the ceiling, and a view from straight above.

    The corners are chosen for FloorPlan1: the other two corners have upper cabinets."""
    lo, hi = scene.floor_bounds
    c = (lo + hi) / 2
    return {
        "corner_door": {"position": (lo[0] + 0.25, 2.35, hi[2] - 0.25), "focal": (c[0] + 0.6, 0.6, c[2] - 0.8)},
        "corner_shelf": {"position": (lo[0] + 0.3, 2.3, lo[2] + 0.35), "focal": (c[0] + 0.8, 0.6, c[2] + 0.9)},
        "top": {"position": (c[0], 12.0, c[2]), "focal": (c[0], 0.0, c[2]), "up": (0, 0, -1), "parallel": True,
                "parallel_scale": max(hi[0] - lo[0], hi[2] - lo[2]) / 2 + 0.2, "max_object_top": 1.6},
    }


class SceneRenderer:
    def __init__(self, scene: Scene, faces=None, size=(960, 600), highlight=(), labels=True, lines=()):
        """lines: (points (N, 3), colour) polylines drawn on top, such as planned paths."""
        self.scene, self.faces, self.size = scene, faces, size
        self.highlight = set(highlight)
        self.labels = labels
        self.lines = list(lines)

    def _build(self, view, body_verts, moving=None):
        """moving: {object id: (q, t)} rigid transforms of objects that move; they are drawn as separate meshes."""
        import pyvista as pv

        from . import quat as Q

        moving = moving or {}

        pl = pv.Plotter(off_screen=True, window_size=list(self.size), lighting="none")
        pl.set_background("#f5f7fa", top="#c9d6e3")
        top_limit = view.get("max_object_top")
        for name, (v, f) in self.scene.shell.items():
            if name == "Ceiling" or len(f) == 0:
                continue
            if name in ("Wall", "BackSplash") and view.get("parallel"):
                continue
            pl.add_mesh(pv.PolyData.from_regular_faces(v, f), color=STRUCTURE[name], ambient=0.45, diffuse=0.55, specular=0.0)
        label_pts, label_txt = [], []
        for o in self.scene.objects:
            if o.category.startswith(HIDE_ALWAYS):
                continue
            lo, hi = o.bbox
            if top_limit is not None and lo[1] > top_limit and o.id not in self.highlight:
                continue
            if top_limit is not None and o.category == "UpperCabinets":
                continue
            color = HIGHLIGHT if o.id in self.highlight else CATEGORY_COLORS.get(o.category, SMALL_COLOR)
            if o.id in moving:
                continue
            pl.add_mesh(pv.PolyData.from_regular_faces(o.vertices, o.faces), color=color, ambient=0.4, diffuse=0.6, specular=0.05)
            if o.id in self.highlight and self.labels:
                label_pts.append([(lo[0] + hi[0]) / 2, hi[1] + 0.12, (lo[2] + hi[2]) / 2])
                label_txt.append(o.id)
        if label_pts:
            pl.add_point_labels(np.array(label_pts), label_txt, font_size=14, point_size=1, shape_opacity=0.7,
                                text_color="#202020", shape_color="#ffffff", always_visible=True)
        for pts, color in self.lines:
            pl.add_mesh(pv.lines_from_points(np.asarray(pts, float)), color=color, line_width=4)
        body = None
        if body_verts is not None and self.faces is not None:
            bodies = [body_verts] if np.ndim(body_verts) == 2 else list(body_verts)
            for k, bv in enumerate(bodies):
                mesh = pv.PolyData.from_regular_faces(np.array(bv, float), self.faces)
                mesh.point_data.active_normals = _vertex_normals(mesh.points, self.faces)
                pl.add_mesh(mesh, color=BODY_COLOR, interpolation="phong", ambient=0.3, diffuse=0.7, specular=0.1)
                body = mesh if k == 0 else body
        dyn = {}
        for oid, (q, t) in moving.items():
            o = self.scene.get(oid)
            color = HIGHLIGHT if oid in self.highlight else CATEGORY_COLORS.get(o.category, SMALL_COLOR)
            mesh = pv.PolyData.from_regular_faces(Q.rotate(np.asarray(q)[None], o.vertices) + np.asarray(t), o.faces)
            pl.add_mesh(mesh, color=color, ambient=0.4, diffuse=0.6, specular=0.05)
            dyn[oid] = mesh
        self._dyn = dyn
        pl.add_light(pv.Light(position=(0.5, 6.0, 1.0), focal_point=(0, 0, 0), light_type="scene light", intensity=0.8))
        pl.add_light(pv.Light(light_type="headlight", intensity=0.4))
        pl.camera.position = view["position"]
        pl.camera.focal_point = view["focal"]
        pl.camera.up = view.get("up", (0, 1, 0))
        if view.get("parallel"):
            pl.camera.parallel_projection = True
            pl.camera.parallel_scale = view["parallel_scale"]
        else:
            pl.camera.view_angle = view.get("fov", 62)
        pl.show(auto_close=False)
        return pl, body

    def still(self, view, body_verts=None, path=None, moving=None):
        """body_verts: one body (V, 3), or several (K, V, 3) drawn together; moving: {id: (q, t)}."""
        pl, _ = self._build(view, body_verts, moving)
        img = pl.screenshot(return_img=True)
        pl.close()
        if path:
            from PIL import Image
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(img).save(path)
        return img

    def video(self, view, body_frames, path, fps=30, title=None, moving=None, captions=None):
        """moving: {object id: (q (F, 4), t (F, 3))} per frame; captions: one text per frame (or None)."""
        import imageio.v2 as imageio
        from PIL import Image, ImageDraw, ImageFont

        from . import quat as Q

        moving = moving or {}
        pl, body = self._build(view, body_frames[0], {k: (q[0], t[0]) for k, (q, t) in moving.items()})
        dyn = self._dyn
        rest = {k: self.scene.get(k).vertices for k in moving}
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        font = ImageFont.load_default(size=18)
        with imageio.get_writer(path, fps=fps, codec="libx264", quality=7, macro_block_size=8,
                                ffmpeg_params=["-preset", "veryfast"]) as w:
            for i, v in enumerate(body_frames):
                body.points = v
                body.point_data.active_normals = _vertex_normals(body.points, self.faces)
                for k, (q, t) in moving.items():
                    dyn[k].points = Q.rotate(np.asarray(q[i])[None], rest[k]) + np.asarray(t[i])
                pl.render()
                img = pl.screenshot(return_img=True)
                if title or captions:
                    im = Image.fromarray(img)
                    d = ImageDraw.Draw(im)
                    if title:
                        d.text((12, 8), f"{title}   t = {i / fps:5.2f} s", fill=(20, 20, 20), font=font)
                    if captions and captions[i]:
                        d.text((12, 32), captions[i], fill=(20, 20, 20), font=font)
                    img = np.asarray(im)
                w.append_data(img)
        pl.close()
