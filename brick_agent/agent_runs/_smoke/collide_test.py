import json, time
import numpy as np
from brickenv.soma_body import SomaBody
from agentenv.collide import CollisionCheck
from agentenv.world import World
w = World(); body = SomaBody(sole_lift=True)
t = time.perf_counter(); cc = CollisionCheck(w, body)
d = np.load("runs/M03-egg-to-pan/motion.npz")
steps = [{"label": l, "start": a, "end": b} for l, a, b in json.load(open("runs/M03-egg-to-pan/per_frame.json"))["steps"]]
sel = slice(240, 360)                         # reach for the egg, close the fingers, lift the egg out
verts = body.vertices(d["pos"][sel], d["quat"][sel])
doors = {"Fridge_1 door": d["door_deg"][sel]}
objects = {"Egg_1": (d["egg_q"][sel], d["egg_t"][sel])}
held = [{"Right": "Egg_1"} if 291 <= f + 240 else {} for f in range(120)]
steps_sel = [{**s, "start": s["start"] - 240, "end": s["end"] - 240} for s in steps]
r = cc.check(verts, doors, objects, steps_sel, holding=held, every=3)
print("seconds", round(time.perf_counter() - t, 1)); print(json.dumps(r, indent=1)[:2500])
