import numpy as np
from brickenv.hands import Hands
from brickenv.soma_body import SomaBody
from agentenv.pose import PoseTool
from agentenv.world import World, standing_pose
body = SomaBody(sole_lift=True); stand = standing_pose(); hands = Hands(body, stand); tool = PoseTool(hands, body)
w = World(); egg = w.object_centre("Egg_1")
req = {"base": "standing", "stance": {"hips_xz": [1.36, 1.24], "facing_deg": 90},
       "hands": {"Left": {"palm_centre": (egg + [0, 0.045, 0]).tolist(), "palm_facing": [0, -1, 0], "fingers_pointing": [1, 0, 0]}}}
base = tool.base_pose(req, stand, stand)
I = tool.skel.index
wp, wq = tool.skel.fk(*base)
print("egg", egg.round(3), "hips", wp[0].round(3), "L shoulder", wp[I("LeftArm")].round(3), "R shoulder", wp[I("RightArm")].round(3))
rot, W = tool.hand_transform("Left", req["hands"]["Left"]["palm_centre"], [0, -1, 0], [1, 0, 0])
print("wrist target", W.round(3), "dist from L shoulder", round(float(np.linalg.norm(W - wp[I("LeftArm")])), 3))
feet = tool.feet_targets(*base, {**req, "_groups": {}})
t = [{"side": "Left", "rot": rot, "wrist": W, "elbow_swivel_deg": 0.0, "palm_centre": np.array(req["hands"]["Left"]["palm_centre"])}]
for x in (np.zeros(13), np.r_[0.05, 0, 0, np.zeros(10)]):
    pos, quat, extra, ls = tool.build(x, base, t, feet, {**req, "_groups": {}, "_free_legs": ()})
    print("x", x[:3], "extra", extra, "legs", ls, "any nan", np.isnan(quat).any())
from agentenv.world import World
obs = w.obstacles({"Fridge_1 door": 45.0}, without=("Egg_1",))
pos, quat, rep = tool.solve(req, stand, stand, obstacles=obs)
s = tool.last_sol
print("status", s.status, s.message, "nfev", s.nfev, "cost", s.cost, "x", np.round(s.x, 3))
print("grad norm", np.linalg.norm(s.grad), "jac nonzero cols", (np.abs(s.jac).sum(0) > 0).sum(), "of", s.jac.shape)
r0 = tool._res(np.zeros(13))
for k in range(4):
    e = np.zeros(13); e[k] = 1e-3
    r1 = tool._res(e)
    d = r1 - r0
    print(k, "len", len(r0), len(r1), "changed rows", np.flatnonzero(np.abs(d) > 1e-9)[:10], "r0[0]", r0[0], "r1[0]", r1[0])
J = np.stack([(tool._res(np.eye(13)[k] * 1e-3) - r0) / 1e-3 for k in range(13)], 1)
print("my grad", np.round(J.T @ r0, 2))
print("scipy fun[0]", s.fun[0], "scipy jac row0", np.round(s.jac[0], 2), "my row0", np.round(J[0], 2))
from scipy.optimize import least_squares
s2 = least_squares(tool._res, np.zeros(13), method="trf", diff_step=1e-3, max_nfev=50, x_scale=0.1)
print("rerun:", s2.status, s2.nfev, s2.cost, np.round(s2.x, 3))
s3 = least_squares(tool._res, np.zeros(13), method="trf", max_nfev=50)
print("default steps:", s3.status, s3.nfev, s3.cost, np.round(s3.x, 3))
print("x0 in solve", tool._x0, tool._x0.dtype)
s5 = least_squares(tool._res, tool._x0, method="trf", diff_step=1e-3, max_nfev=50, x_scale=0.1)
print("from solve x0:", s5.status, s5.nfev, s5.cost)
x6 = tool._x0.copy(); x6[np.abs(x6) < 1e-12] = 0.0
s6 = least_squares(tool._res, x6, method="trf", diff_step=1e-3, max_nfev=50, x_scale=0.1)
print("cleaned x0:", s6.status, s6.nfev, s6.cost)
