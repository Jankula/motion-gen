import time, json
import numpy as np
from brickenv import quat as Q
from brickenv.hands import Hands
from brickenv.soma_body import SomaBody
from agentenv.bodycheck import default as body_check
from agentenv.pose import PoseTool
from agentenv.world import World, standing_pose

bc = body_check()
t = time.perf_counter()
body = SomaBody(sole_lift=True)
stand = standing_pose()
hands = Hands(body, stand)
tool = PoseTool(hands, body)
print("setup s", round(time.perf_counter() - t, 1))
# 1. round trip of angles
q = stand[1].copy()
vals = {"hip.Left": {"hip_flexion": 40, "hip_abduction": 10, "hip_internal_rotation": -15}, "spine": {"spine_flexion": 30, "spine_rotation": 20},
        "shoulder.Right": {"shoulder_flexion": 70, "shoulder_abduction": 20}, "knee.Left": {"knee_flexion": 60}, "neck": {"neck_flexion": 20}}
for g, v in vals.items():
    tool.angles.set(q, g, v)
m = bc.measures(stand[0], q)
for g, v in vals.items():
    for k, val in v.items():
        side = g.split(".")[1] if "." in g else None
        key = f"{k}.{side}" if side else k
        print(f"  {key:28s} set {val:6.1f} measured {float(m[key][0]):6.1f}")
# 2. reach for the egg in the fridge, door at 45
w = World()
egg = w.object_centre("Egg_1")
doors = {"Fridge_1 door": 45.0}
obs = w.obstacles(doors, without=("Egg_1",))
req = {"base": "standing", "stance": {"hips_xz": [1.36, 1.24], "facing_deg": 90},
       "hands": {"Left": {"palm_centre": (egg + [0, 0.045, 0]).tolist(), "palm_facing": [0, -1, 0], "fingers_pointing": [1, 0, 0]}},
       "look_at": egg.tolist()}
t = time.perf_counter()
pos, quat, rep = tool.solve(req, stand, stand, obstacles=obs)
print("solve s", round(time.perf_counter() - t, 1)); print(json.dumps(rep))
r = bc.check(pos, quat)
print("body check:", r["verdict"], [(e["measure"], e["side"], e.get("worst_deg")) for e in r["errors"]])
print("warnings:", [(e["measure"], e["side"], e.get("worst_deg")) for e in r["warnings"]])
mm = bc.measures(pos, quat)
print({k: round(float(v[0]), 1) for k, v in mm.items() if any(s in k for s in ("spine", "Left", "knee"))})
np.savez("agent_runs/_smoke/pose_egg.npz", pos=pos, quat=quat)
