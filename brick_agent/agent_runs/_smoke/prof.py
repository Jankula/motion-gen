import time, numpy as np
from agentenv.bodycheck import default
from agentenv.world import standing_pose
from brickenv.pose_solver import FastFK
bc = default(); p, q = standing_pose(); fk = FastFK(bc.skel)
for name, f in (("measures", lambda: bc.measures(p, q)), ("skel.fk", lambda: bc.skel.fk(p, q)), ("FastFK", lambda: fk(p, q))):
    t = time.perf_counter()
    for _ in range(20): f()
    print(name, round((time.perf_counter() - t) / 20 * 1000, 2), "ms")
import cProfile, pstats
cProfile.run("for _ in range(20): bc.measures(p, q)", "agent_runs/_smoke/prof.out")
pstats.Stats("agent_runs/_smoke/prof.out").sort_stats("cumtime").print_stats(12)
