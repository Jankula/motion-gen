import cProfile, pstats, numpy as np
from brickenv.hands import Hands
from brickenv.soma_body import SomaBody
from agentenv.pose import PoseTool
from agentenv.world import World, standing_pose
body = SomaBody(sole_lift=True); stand = standing_pose(); hands = Hands(body, stand); tool = PoseTool(hands, body)
w = World(); egg = w.object_centre("Egg_1"); obs = w.obstacles({"Fridge_1 door": 45.0}, without=("Egg_1",))
req = {"base": "standing", "stance": {"hips_xz": [1.36, 1.24], "facing_deg": 90},
       "hands": {"Left": {"palm_centre": (egg + [0, 0.045, 0]).tolist(), "palm_facing": [0, -1, 0], "fingers_pointing": [1, 0, 0]}}}
cProfile.run("tool.solve(req, stand, stand, obstacles=obs, max_nfev=10)", "agent_runs/_smoke/prof2.out")
pstats.Stats("agent_runs/_smoke/prof2.out").sort_stats("tottime").print_stats(18)
