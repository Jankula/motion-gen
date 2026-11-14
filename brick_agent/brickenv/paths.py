"""Where things live. Override the MotionBricks clone with the MOTIONBRICKS_ROOT environment variable."""

import os
from pathlib import Path

BRICK = Path(__file__).resolve().parents[1]          # brick_agent/
REPO = BRICK.parent                                  # motion-gen/
RUNS = BRICK / "runs"
DATA = REPO / "data"
MOTIONBRICKS_ROOT = Path(os.environ.get("MOTIONBRICKS_ROOT", r"C:\Projects\motionbricks"))
SOMA_ONNX_FP32 = MOTIONBRICKS_ROOT / "motionbricks/assets/onnx/soma/mmm_v6_soma_fp32.onnx"
SOMA_MANIFEST = MOTIONBRICKS_ROOT / "motionbricks/assets/onnx/soma/soma_n1.json"
