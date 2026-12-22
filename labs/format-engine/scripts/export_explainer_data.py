import json
from pathlib import Path


def read(name):
    return json.loads(Path(f"work/{name}.json").read_text())


canary = json.loads(Path("assets/cases.json").read_text())["canary"]

data = read("evaluate")
data.update(canary=canary, weights=read("baseline")["weights"], swap=read("substitution")["sha"],
            honest=read("baseline")["pin"], exports=read("native")["exports"],
            entries=read("native")["entries"], present=read("absent")["present"])
for key in ("pin", "online", "isolated"):
    data[key] = {k: v for k, v in read(key).items() if k != "labels"}
Path("explainer/data.js").write_text("window.LAB_DATA = " + json.dumps(data, indent=2) + ";\n")
