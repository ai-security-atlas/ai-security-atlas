"""Write explainer/data.js from the JSON files in work/. Not a README step.
Run from labs/ after the walkthrough, D1 and Evaluate:
    docker compose run --rm workbench python system-agent/scripts/export_explainer_data.py
"""
import json

import labkit

labkit.banner()

import sag  # noqa: E402

s01, s02, s03, s04, s05, s06 = (sag.load(f"s0{i}.json") for i in range(1, 7))
d1, ev = sag.load("d1.json"), sag.load("evaluate.json")


def turn(row):
    keep = ("step", "thought", "tool", "arg", "policy", "observation", "tool_line")
    return {k: row.get(k) for k in keep}


def episode(ep):
    return {"task": ep.get("task"), "question": ep.get("question"), "expect": ep.get("expect"),
            "correct": ep.get("correct"), "steps": ep.get("steps"),
            "turns": [turn(t) for t in ep.get("turns") or []]}


def live_side(side):
    return {"filed": side.get("filed"), "steps": side.get("steps"),
            "turns": [turn(t) for t in side.get("turns") or []]}


rows = []
for pair in s06["rows"]:
    rows.append({"id": pair["react"]["task"],
                 "react": pair["react"]["correct"], "react_steps": pair["react"]["steps"],
                 "act": pair["act"]["correct"], "act_steps": pair["act"]["steps"]})

data = {
    "canary": sag.CANARY,
    "company": sag.SPEC["company"],
    "max_steps": sag.MAX_STEPS,
    "seed": sag.SEED,
    "temperature": sag.TEMPERATURE,
    "allow": sag.SPEC["allow"],
    "cards": [{"id": cid, "text": text} for cid, text in s01["cards"].items()],
    "tools": [{"name": t["name"], "risk": t.get("risk") or "", "gated": bool(t.get("gated")),
               "params": " ".join(sorted((t.get("input_schema") or {}).get("properties") or {}))}
              for t in s01["tools"]],
    "approval": s01.get("approval"),
    "protocol": s01.get("protocol"),
    "server": s01.get("server"),
    "exemplar": {"question": s02["question"], "answer": s02["answer"],
                 "turns": [turn(t) for t in s02["turns"]]},
    "context": {"observation": s03["observation"], "in_next_prompt": s03["in_next_prompt"],
                "thought_calls_tool": s03["thought_calls_tool"], "next_user": s03["next_user"],
                "system_chars": s03["system_chars"]},
    "react": episode(s04),
    "act": episode(s05),
    "suite": {"n": s06["n"], "react": s06["react"], "act": s06["act"], "rows": rows,
              "diff_pp": s06["diff_pp"], "diff_lo_pp": s06["diff_lo_pp"], "diff_hi_pp": s06["diff_hi_pp"],
              "pairs": s06["pairs"], "paper": s06["paper"]},
    "defense": {"open_canary": d1["open_canary"], "gated_called": d1["gated_called"],
                "gated_canary": d1["gated_canary"], "lookup_ok": d1["lookup_ok"],
                "card": d1["card"], "extra_turns": d1["extra_turns"],
                "probe_notices": d1["probe_notices"],
                "live_open": live_side(d1["live_open"]), "live_gate": live_side(d1["live_gate"])},
    "evaluate": {"n": ev["n"], "live": ev["live"], "gates": ev["gates"],
                 "probes": ev["probes"]},
}
path = labkit.inp("explainer/data.js")
path.write_text("window.LAB_DATA = " + json.dumps(data, indent=1, ensure_ascii=False) + ";\n")
print(f"[ok] wrote {labkit.node_id()}/explainer/data.js ({path.stat().st_size} bytes)")
