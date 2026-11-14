"""Cheap stick-figure rendering of SOMA motion: a top view and a side view, as video and contact sheet.

CPU only (matplotlib + imageio-ffmpeg), meant for checking motion, not for looks.
"""

from pathlib import Path

import numpy as np

from .soma_skeleton import Skeleton

LEFT, RIGHT, CENTRE = "#1f77b4", "#d62728", "#444444"


def _bone_colors(skel: Skeleton):
    cols = []
    for n in skel.names:
        cols.append(LEFT if n.startswith("Left") else RIGHT if n.startswith("Right") else CENTRE)
    return cols


def _draw(ax_top, ax_side, wpos, skel, cols, trail=None, contacts=None, foot_idx=None, extra=None):
    for ax in (ax_top, ax_side):
        ax.cla()
    for j in range(1, skel.num_joints):
        p = skel.parents[j]
        a, b = wpos[p], wpos[j]
        lw = 0.6 if "Hand" in skel.names[j] and skel.names[j] not in ("LeftHand", "RightHand") else 1.8
        ax_top.plot([a[0], b[0]], [a[2], b[2]], color=cols[j], lw=lw)
        ax_side.plot([a[0], b[0]], [a[1], b[1]], color=cols[j], lw=lw)
    if trail is not None:
        ax_top.plot(trail[:, 0], trail[:, 2], color="#999999", lw=0.8, ls="--")
    if contacts is not None:
        for k, j in enumerate(foot_idx):
            if contacts[k] > 0.5:
                ax_top.plot(wpos[j, 0], wpos[j, 2], "o", color="#2ca02c", ms=4)
                ax_side.plot(wpos[j, 0], wpos[j, 1], "o", color="#2ca02c", ms=4)
    if extra:
        for x in extra:
            ax_top.plot(x[0], x[2], "x", color="#ff7f0e", ms=8, mew=2)
    ax_side.axhline(0.0, color="#bbbbbb", lw=1)


def render(path, frames_pos, frames_quat, skel: Skeleton, *, fps=30.0, contacts=None, title="",
           markers=None, stride=1, sheet_path=None, sheet_count=8):
    """Write an mp4 (top view left, side view right) and optionally a contact sheet png."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import imageio.v2 as imageio

    wpos = skel.fk(frames_pos, frames_quat)[0]
    cols = _bone_colors(skel)
    foot_idx = [skel.index(n) for n in ("LeftFoot", "LeftToeBase", "RightFoot", "RightToeBase")]
    lo = wpos.reshape(-1, 3).min(0) - 0.4
    hi = wpos.reshape(-1, 3).max(0) + 0.4
    trail = wpos[:, 0]

    def setup(fig):
        ax_top = fig.add_subplot(1, 2, 1)
        ax_side = fig.add_subplot(1, 2, 2)
        return ax_top, ax_side

    def finish(ax_top, ax_side, label):
        ax_top.set_xlim(lo[0], hi[0]); ax_top.set_ylim(hi[2], lo[2]); ax_top.set_aspect("equal")
        ax_top.set_title("top view (x right, z down)", fontsize=8)
        ax_side.set_xlim(lo[0], hi[0]); ax_side.set_ylim(-0.05, max(2.0, hi[1])); ax_side.set_aspect("equal")
        ax_side.set_title("side view (x right, y up)", fontsize=8)
        for ax in (ax_top, ax_side):
            ax.tick_params(labelsize=6)
        ax_top.figure.suptitle(label, fontsize=9)

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(10, 4.2), dpi=90)
    ax_top, ax_side = setup(fig)
    with imageio.get_writer(path, fps=fps / stride, codec="libx264", quality=6, macro_block_size=1) as w:
        for f in range(0, len(wpos), stride):
            _draw(ax_top, ax_side, wpos[f], skel, cols, trail, None if contacts is None else contacts[f], foot_idx, markers)
            finish(ax_top, ax_side, f"{title}   t = {f / fps:5.2f} s")
            fig.canvas.draw()
            img = np.asarray(fig.canvas.buffer_rgba())[..., :3]
            w.append_data(img)
    plt.close(fig)

    if sheet_path:
        idx = np.linspace(0, len(wpos) - 1, sheet_count).round().astype(int)
        fig = plt.figure(figsize=(2.2 * sheet_count, 4.6), dpi=90)
        for k, f in enumerate(idx):
            at = fig.add_subplot(2, sheet_count, k + 1)
            asd = fig.add_subplot(2, sheet_count, sheet_count + k + 1)
            _draw(at, asd, wpos[f], skel, cols, trail, None if contacts is None else contacts[f], foot_idx, markers)
            at.set_xlim(lo[0], hi[0]); at.set_ylim(hi[2], lo[2]); at.set_aspect("equal"); at.set_title(f"{f / fps:.2f} s", fontsize=8)
            asd.set_xlim(wpos[f, 0, 0] - 0.9, wpos[f, 0, 0] + 0.9); asd.set_ylim(-0.05, 2.0); asd.set_aspect("equal")
            for ax in (at, asd):
                ax.set_xticks([]); ax.set_yticks([])
        fig.suptitle(title + "  (top: from above; bottom: from the side, centred on the body)", fontsize=10)
        fig.tight_layout()
        fig.savefig(sheet_path)
        plt.close(fig)
