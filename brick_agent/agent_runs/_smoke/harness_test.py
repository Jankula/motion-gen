import json
from pathlib import Path
from agentenv.harness import ROOT, run_agent
run = ROOT / "runs" / "_harness_test"
run.mkdir(parents=True, exist_ok=True)
(run / "start.json").write_text(json.dumps({"hips_xz": [0.21, 2.16], "facing_deg": 180.0}))
prompt = ("This is a test of your tools, not a real task. Use the scene tool described below to find the egg "
          "(query objects, match egg) and report its id, its centre position and what it is inside. Then stop.")
schema = {"type": "object", "additionalProperties": False, "required": ["id", "centre", "inside", "tool_calls_made"],
          "properties": {"id": {"type": "string"}, "centre": {"type": "array", "items": {"type": "number"}},
                         "inside": {"type": "string"}, "tool_calls_made": {"type": "integer"}}}
ans, rec = run_agent(run, "harness_test", "rich_prompt", prompt, "plan", output_schema=schema)
print(json.dumps({k: rec[k] for k in ("server_load_s", "agent_s", "codex_exit", "usage", "tool_calls", "total_s")}, indent=1))
print("answer:", ans)
