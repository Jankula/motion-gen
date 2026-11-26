import cProfile, pstats
import numpy as np
from brickenv.soma_body import SomaBody
from agentenv.collide import CollisionCheck
from agentenv.world import World
w = World(); body = SomaBody(sole_lift=True); cc = CollisionCheck(w, body); cc.checker_for(["Egg_1"])
d = np.load("runs/M03-egg-to-pan/motion.npz")
sel = slice(318, 324)
verts = body.vertices(d["pos"][sel], d["quat"][sel])
cProfile.run('cc.check(verts, {"Fridge_1 door": d["door_deg"][sel]}, {"Egg_1": (d["egg_q"][sel], d["egg_t"][sel])}, every=3)', "agent_runs/_smoke/cprof.out")
pstats.Stats("agent_runs/_smoke/cprof.out").sort_stats("tottime").print_stats(10)
