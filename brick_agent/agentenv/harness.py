"""Run one fresh Codex agent: its own workspace, its own tool server, its prompt, its output format.

For each agent:
1. a workspace folder runs/<ID>/agents/<name>/ with the prompt, TOOLS.md and its inputs;
2. the tool server (server.py) for that workspace, started before the agent and stopped after;
3. `codex exec` (a new session every time: --ephemeral, no memory of other agents), with the
   prompt on stdin, the workspace as its folder, the sandbox letting it write only there, and the
   answer in the given JSON format;
4. for a motion agent, its motion is then saved into the motion so far (the server's _commit);
5. agent.json: model, effort, seconds, tokens, tool calls (from the server's log), the answer.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]                 # brick_agent/
PY = Path(sys.executable)
PROMPTS = Path(__file__).with_name("prompts")
MODEL, EFFORT = "gpt-6.1-sol", "high"


def codex_exe():
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-AppxPackage -Name OpenAI.Codex).InstallLocation"],
                         capture_output=True, text=True, check=True).stdout.strip()
    exe = Path(out) / "app" / "resources" / "codex.exe"
    if not exe.exists():
        raise FileNotFoundError(f"codex.exe not found at {exe}")
    return exe


def schema(kind):
    """The output format, with $defs written out (Codex's output formats take no references)."""
    s = json.loads((PROMPTS / "schemas.json").read_text())[kind]
    defs = s.pop("$defs", {})

    def inline(o):
        if isinstance(o, dict):
            if "$ref" in o:
                return inline(defs[o["$ref"].split("/")[-1]])
            return {k: inline(v) for k, v in o.items()}
        if isinstance(o, list):
            return [inline(v) for v in o]
        return o
    return inline(s)


def tools_doc():
    return (PROMPTS / "TOOLS.md").read_text(encoding="utf-8").replace(
        "& $env:PY $env:TOOL <tool> <request.json>", f"& \"{PY}\" \"{ROOT / 'agentenv' / 'tool.py'}\" <tool> <request.json>").replace(
        "`$env:PY` and `$env:TOOL` are set for you.", "Use these two full paths exactly as written.")


def call_tool(ws, tool, args, timeout=900):
    """Call a tool of a running server from the harness (same file protocol as tool.py)."""
    root = Path(ws) / ".tools"
    rid = f"{time.time():.6f}_harness"
    tmp = root / "requests" / f"{rid}.part"
    tmp.write_text(json.dumps({"tool": tool, "args": args}), encoding="utf-8")
    tmp.replace(root / "requests" / f"{rid}.json")
    res = root / "responses" / f"{rid}.json"
    t = time.time()
    while not res.exists():
        if time.time() - t > timeout:
            raise TimeoutError(f"{tool}: no answer")
        time.sleep(0.1)
    out = json.loads(res.read_text(encoding="utf-8"))
    res.unlink()
    return out


def run_agent(run_dir, name, kind, prompt, stage, task=None, model=MODEL, effort=EFFORT, timeout_s=3600, output_schema=None):
    """kind: rich_prompt | task | motion. Returns (answer dict, record dict)."""
    run_dir = Path(run_dir)
    ws = run_dir / "agents" / name
    if ws.exists():
        shutil.rmtree(ws)
    ws.mkdir(parents=True)
    (ws / "prompt.md").write_text(prompt, encoding="utf-8")
    (ws / "TOOLS.md").write_text(tools_doc(), encoding="utf-8")
    (ws / "output_schema.json").write_text(json.dumps(output_schema or schema(kind), indent=1))
    stop = ws / ".tools_stop"
    srv_log = (ws / "server_log.txt").open("w", encoding="utf-8")
    t_all = time.perf_counter()
    srv = subprocess.Popen([str(PY), "-m", "agentenv.server", "--run", str(run_dir), "--workspace", str(ws), "--stage", stage,
                            "--stop-file", str(stop)] + (["--task", str(task)] if task else []),
                           cwd=ROOT, stdout=srv_log, stderr=subprocess.STDOUT)
    rec = {"name": name, "kind": kind, "model": model, "effort": effort}
    try:
        t = time.time()
        while not (ws / ".tools" / "ready.json").exists():
            if srv.poll() is not None:
                raise RuntimeError(f"tool server stopped: see {ws / 'server_log.txt'}")
            if time.time() - t > 600:
                raise TimeoutError("tool server not ready after 600 s")
            time.sleep(0.5)
        rec["server_load_s"] = json.loads((ws / ".tools" / "ready.json").read_text())["load_s"]
        full = prompt + "\n\n---\n\n" + (ws / "TOOLS.md").read_text(encoding="utf-8")
        cmd = [str(codex_exe()), "exec", "-m", model, "-c", f'model_reasoning_effort="{effort}"', "-s", "workspace-write",
               "--ephemeral", "--skip-git-repo-check", "--ignore-rules", "-C", str(ws),
               "--output-schema", str(ws / "output_schema.json"), "-o", str(ws / "answer.json"), "--json", "-"]
        t0 = time.perf_counter()
        with (ws / "events.jsonl").open("w", encoding="utf-8") as ev, (ws / "codex_stderr.txt").open("w", encoding="utf-8") as er:
            p = subprocess.run(cmd, input=full, text=True, encoding="utf-8", stdout=ev, stderr=er, timeout=timeout_s)
        rec["agent_s"] = round(time.perf_counter() - t0, 1)
        rec["codex_exit"] = p.returncode
        answer = json.loads((ws / "answer.json").read_text(encoding="utf-8")) if (ws / "answer.json").exists() else None
        rec["usage"] = _usage(ws / "events.jsonl")
        if kind == "motion" and answer is not None:
            c = call_tool(ws, "_commit", {"task": task})
            rec["commit"] = c.get("result", c)
    finally:
        stop.write_text("stop")
        try:
            srv.wait(timeout=30)
        except subprocess.TimeoutExpired:
            srv.kill()
        srv_log.close()
    rec["tool_calls"] = _calls(ws / ".tools" / "calls.jsonl")
    rec["total_s"] = round(time.perf_counter() - t_all, 1)
    rec["answer"] = answer
    (ws / "agent.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    return answer, rec


def _usage(path):
    tot = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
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


def _calls(path):
    if not path.exists():
        return {"count": 0}
    calls = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    by = {}
    for c in calls:
        b = by.setdefault(c["tool"], {"count": 0, "seconds": 0.0, "errors": 0})
        b["count"] += 1
        b["seconds"] = round(b["seconds"] + c["seconds"], 1)
        b["errors"] += 0 if c["ok"] else 1
    return {"count": len(calls), "by_tool": by}
