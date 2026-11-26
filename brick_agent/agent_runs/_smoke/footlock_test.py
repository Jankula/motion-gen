import time, numpy as np
from brickenv.foot_lock import standing_heights
from brickenv.pose_solver import FastFK
from agentenv.bodycheck import default
from agentenv.footlock import lock_feet
from agentenv.world import standing_pose
bc = default(); sk = bc.skel; fk = FastFK(sk)
d = np.load("runs/M03-egg-to-pan/motion.npz")
t = time.perf_counter()
p, q, rep = lock_feet(sk, fk, d["pos"], d["quat"], d["foot_contacts"], standing_heights(sk, *standing_pose()))
print("seconds", round(time.perf_counter() - t, 1), rep)
for name, (pp, qq) in (("M03 run 10", (d["pos"], d["quat"])), ("re-locked", (p, q))):
    r = bc.check(pp, qq)
    legs = [(e["measure"], e["side"], e["count"], e.get("worst_deg")) for e in r["errors"] if any(k in e["measure"] for k in ("knee", "hip", "ankle", "leg", "toe"))]
    print(name, legs)
