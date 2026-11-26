import time, numpy as np
from brickenv.soma_body import SomaBody
from agentenv.viewer import Viewer
from agentenv.world import World
w = World(); body = SomaBody(sole_lift=True)
v = Viewer(w, body, body.skel)
d = np.load("agent_runs/_smoke/pose_egg.npz")
pos, quat = d["pos"][None], d["quat"][None]
verts = body.vertices(pos, quat)
t = time.perf_counter()
p = v.views(pos, quat, verts, {"Fridge_1 door": np.array([45.0])}, {}, ["front", "left", "right", "hand_left", "back_right", "top"],
            "agent_runs/_smoke/view_egg.png", frame_labels=["egg reach"], highlight=("Egg_1",))
print(p, round(time.perf_counter() - t, 1), "s")
