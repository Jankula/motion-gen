"""Where the data lives (copied from brick_agent/brickenv/paths.py).

The data itself (iTHOR scene, SOMA-X body, MotionBricks' BVH clips for the skeleton) stays where
it is; only the code is copied. Override the MotionBricks clone with MOTIONBRICKS_ROOT.
"""

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]          # motion-gen/
DATA = REPO / "data"
MOTIONBRICKS_ROOT = Path(os.environ.get("MOTIONBRICKS_ROOT", r"C:\Projects\motionbricks"))
