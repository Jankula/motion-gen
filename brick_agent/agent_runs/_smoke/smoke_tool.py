"""Smoke-test tool: writes result.json and a PNG with a hidden number drawn as big digits."""
import json, sys
from pathlib import Path
import numpy as np
import imageio.v3 as iio
out = Path(sys.argv[1])
img = np.full((200, 400, 3), 255, np.uint8)
# draw the digits "47" as blocks (7-segment style)
seg = {"a": (10, 10, 60, 20), "b": (60, 10, 70, 90), "c": (60, 90, 70, 170), "d": (10, 160, 60, 170),
       "e": (0, 90, 10, 170), "f": (0, 10, 10, 90), "g": (10, 85, 60, 95)}
digits = {"4": "bcfg", "7": "abc"}
for k, ch in enumerate("47"):
    for s_ in digits[ch]:
        x0, y0, x1, y1 = seg[s_]
        img[y0 + 15:y1 + 15, x0 + 60 + 150 * k:x1 + 60 + 150 * k] = (200, 0, 0)
iio.imwrite(out / "view.png", img)
(out / "result.json").write_text(json.dumps({"ok": True, "python": sys.version.split()[0], "image": str(out / "view.png")}))
print(json.dumps({"ok": True, "image": str(out / "view.png")}))
