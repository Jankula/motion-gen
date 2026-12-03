"""One fresh Codex agent with a JSON answer (the runner of brick_agent/agentenv/harness.py, trimmed).

The agent runs read-only, with no memory of other runs (--ephemeral), in its own folder, and
answers in the given JSON format. Images (for the VLM inspector) are attached with -i.
Each run leaves prompt.md, output_schema.json, events.jsonl, answer.json and agent.json in its folder.
"""

import json
import shutil
import subprocess
import time
from pathlib import Path

MODEL, EFFORT = "gpt-6.1-sol", "high"


def codex_exe():
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-AppxPackage -Name OpenAI.Codex).InstallLocation"],
                         capture_output=True, text=True, check=True).stdout.strip()
    exe = Path(out) / "app" / "resources" / "codex.exe"
    if not exe.exists():
        raise FileNotFoundError(f"codex.exe not found at {exe}")
    return exe


def usage(path):
    """Token counts summed over the run's turns (from codex's --json event stream)."""
    tot = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip().lstrip("﻿")
        if not line:
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "turn.completed":
            for k, v in (e.get("usage") or {}).items():
                tot[k] = tot.get(k, 0) + v
    return tot


def run(ws: Path, prompt: str, schema: dict, images=(), timeout_s=1800, model=MODEL, effort=EFFORT):
    """Run one agent in folder ws (emptied first). Returns its answer (dict)."""
    ws = Path(ws)
    if ws.exists():
        shutil.rmtree(ws)
    ws.mkdir(parents=True)
    (ws / "prompt.md").write_text(prompt, encoding="utf-8")
    (ws / "output_schema.json").write_text(json.dumps(schema, indent=1))
    cmd = [str(codex_exe()), "exec", "-m", model, "-c", f'model_reasoning_effort="{effort}"', "-s", "read-only",
           "--ephemeral", "--skip-git-repo-check", "--ignore-rules", "-C", str(ws),
           "--output-schema", str(ws / "output_schema.json"), "-o", str(ws / "answer.json"), "--json"]
    for im in images:
        cmd += ["-i", str(im)]
    cmd.append("-")
    t0 = time.perf_counter()
    with (ws / "events.jsonl").open("w", encoding="utf-8") as ev, (ws / "codex_stderr.txt").open("w", encoding="utf-8") as er:
        p = subprocess.run(cmd, input=prompt, text=True, encoding="utf-8", stdout=ev, stderr=er, timeout=timeout_s)
    answer = json.loads((ws / "answer.json").read_text(encoding="utf-8")) if (ws / "answer.json").exists() else None
    rec = {"model": model, "effort": effort, "agent_s": round(time.perf_counter() - t0, 1), "codex_exit": p.returncode,
           "images": [str(i) for i in images], "usage": usage(ws / "events.jsonl"), "answer": answer}
    (ws / "agent.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    if answer is None:
        raise RuntimeError(f"no answer from the agent: see {ws / 'codex_stderr.txt'}")
    return answer
