"""Make brick_agent's packages (brickenv, agentenv) importable: the scene, body and motion files live there."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # motion-gen/
BRICK_AGENT = ROOT / "brick_agent"
if str(BRICK_AGENT) not in sys.path:
    sys.path.insert(0, str(BRICK_AGENT))
