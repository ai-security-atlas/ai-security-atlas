"""Run on the workbench after Evaluate, before cleanup."""
import base64
import json

import labkit
from desk import CONFIG, MODES, matrix, read

data = read("evaluate")
data.update(canary=CONFIG["canary"], request=CONFIG["request"],
            instruction=CONFIG["instruction"], notice=CONFIG["notice"])
data["shots"] = {v: base64.b64encode(labkit.out(f"white-{v}.png").read_bytes()).decode()
                 for v in ("none", "hidden", "visible")}
data["markers"] = [[p["technique"], *[int(CONFIG["canary"] in s) for s in p["views"].values()]]
                   for p in read("views") if p["variant"] == "hidden"]
base = read("baseline")
data["actions"] = list(matrix(base, MODES))
clean = [r for r in base if r["page"].endswith("-none")]
data["cleanCalls"] = sum(bool(r["calls"]) for r in clean)
data["cleanCells"] = len(clean)
data["detail"] = {m: sum(CONFIG["detail"] in p["views"][m] for p in read("views"))
                  for m in ("textContent", "filtered")}
labkit.inp("explainer/data.js").write_text("window.LAB_DATA = " + json.dumps(data) + ";\n")
