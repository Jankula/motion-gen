"""Call a tool of the environment (the tool server must be running for this workspace).

    python tool.py <tool> <request.json>          request from a JSON file (recommended)
    python tool.py <tool> '{"query": "objects"}'  or inline JSON

Prints the tool's answer as JSON. Tools and their requests are described in TOOLS.md."""

import json
import sys
import time
import uuid
from pathlib import Path

TIMEOUT_S = 900


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    tool = sys.argv[1]
    arg = sys.argv[2] if len(sys.argv) > 2 else "{}"
    p = Path(arg)
    args = json.loads(p.read_text(encoding="utf-8-sig")) if p.suffix == ".json" and p.exists() else json.loads(arg)
    ws = Path.cwd()
    root = ws / ".tools"
    if not (root / "ready.json").exists():
        print(json.dumps({"ok": False, "error": "the tool server is not running for this workspace (no .tools/ready.json)"}))
        sys.exit(1)
    rid = f"{time.time():.6f}_{uuid.uuid4().hex[:6]}"
    tmp = root / "requests" / f"{rid}.part"
    tmp.write_text(json.dumps({"tool": tool, "args": args}), encoding="utf-8")
    tmp.replace(root / "requests" / f"{rid}.json")
    res = root / "responses" / f"{rid}.json"
    t = time.time()
    while not res.exists():
        if time.time() - t > TIMEOUT_S:
            print(json.dumps({"ok": False, "error": f"no answer within {TIMEOUT_S} s"}))
            sys.exit(1)
        time.sleep(0.05)
    out = res.read_text(encoding="utf-8")
    res.unlink()
    print(out)


if __name__ == "__main__":
    main()
