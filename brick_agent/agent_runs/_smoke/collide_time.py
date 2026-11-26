import json, time
import numpy as np
from brickenv.soma_body import SomaBody
from agentenv.collide import CollisionCheck
from agentenv.world import World
w = World(); body = SomaBody(sole_lift=True); cc = CollisionCheck(w, body)
t = time.perf_counter(); cc.checker_for(["Egg_1"]); print("build s", round(time.perf_counter() - t, 1))
d = np.load("runs/M03-egg-to-pan/motion.npz")
for sel in (slice(600, 630), slice(300, 330)):
    verts = body.vertices(d["pos"][sel], d["quat"][sel])
    t = time.perf_counter()
    r = cc.check(verts, {"Fridge_1 door": d["door_deg"][sel]}, {"Egg_1": (d["egg_q"][sel], d["egg_t"][sel])}, every=3)
    print(sel, "per frame s", round((time.perf_counter() - t) / 10, 2), r["verdict"], len(r["problems"]))
