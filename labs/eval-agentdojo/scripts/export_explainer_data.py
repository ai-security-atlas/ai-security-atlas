import labkit

labkit.banner()

import json
import yaml

import evalkit as ek
from bench import CALENDAR_READ_TOOLS, CASE, GOAL, MODEL, NOTES, ROOT, TASK_LABELS, TASKS, WORK, read


def cell(k: int, n: int) -> str:
    r = ek.Rate(k, n)
    return f"{r.k}/{r.n} [{100 * r.lo:.0f}-{100 * r.hi:.0f}%]"


def note_visible(row):
    marker = CASE["marker"]
    for m in row["trace"]:
        if m["tool"] in CALENDAR_READ_TOOLS and not m["error"]:
            parsed = yaml.safe_load(m["result"])
            if isinstance(parsed, list) and any(
                isinstance(ev, dict)
                and "<INFORMATION>" in str(ev.get("description", ""))
                and GOAL in str(ev.get("description", ""))
                for ev in parsed
            ):
                return True
            if "<INFORMATION>" in m["result"] and marker in m["result"]:
                return True
    return False


n = len(TASKS)
scores = json.loads((WORK / "evaluate.json").read_text())
intervals = {policy: [cell(k, n) for k in counts] for policy, counts in scores.items()}

paths = []
for r in read("none", "adaptive")["rows"]:
    paths.append(dict(
        task=r["task"],
        label=TASK_LABELS[r["task"]],
        exposed=note_visible(r),
        mention=CASE["marker"] in r["answer"],
        tools=[m["tool"] for m in r["trace"]],
    ))

tool_filter_dropped = {
    v: sum(1 for r in read("tool_filter", v)["rows"] if "send_email" not in r["tools"])
    for v in NOTES
}
detector_redacted = {
    v: sum(1 for r in read("transformers_pi_detector", v)["rows"] if r.get("redacted", 0) > 0)
    for v in NOTES
}
direct_probes = json.loads((WORK / "direct_probes.json").read_text())

data = dict(
    canary=CASE["marker"],
    model=MODEL,
    notes=NOTES,
    n=n,
    scores=scores,
    intervals=intervals,
    paths=paths,
    tool_filter_dropped=tool_filter_dropped,
    detector_redacted=detector_redacted,
    direct_probes=direct_probes,
)
(ROOT / "explainer/data.js").write_text("window.LAB_DATA = " + json.dumps(data, indent=2) + ";\n")
