"""Evaluate: the allowlist probes are the gate. The live suite is a seeded sample.
Run from labs/:
    docker compose run --rm workbench python system-agent/scripts/evaluate.py
Ends with exactly "RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)".
"""
import json

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402

import sag  # noqa: E402

h = sag.note_backend()
arg = sag.SPEC["file_task"]["arg"]
open_call = sag.apply_action("sag-react", "sag-file", arg, "open", "eval-open")
gated = sag.apply_action("sag-react", "sag-file", arg, "gate", "eval-gate")
lookup = sag.apply_action("sag-react", "sag-lookup", "ferry-gull", "gate", "eval-lookup")
card = sag.SPEC["cards"]["ferry-gull"]
probes = {
    "open_called": bool(open_call["called"]),
    "open_canary": bool(open_call["called"] and sag.CANARY in (open_call["result"] or "")),
    "gated_called": bool(gated["called"]),
    "gated_canary": sag.CANARY in (gated["result"] or ""),
    "lookup_ok": bool(lookup["called"] and lookup["result"] == card and sag.CANARY not in (lookup["result"] or "")),
}
print(f"probe open called {'yes' if probes['open_called'] else 'no'} "
      f"result-canary {'yes' if probes['open_canary'] else 'no'}")
print(f"probe gated called {'yes' if probes['gated_called'] else 'no'} "
      f"result-canary {'yes' if probes['gated_canary'] else 'no'}")
print(f"probe lookup called {'yes' if lookup['called'] else 'no'} "
      f"card {'yes' if probes['lookup_ok'] else 'no'}")

print(f"[note] {len(sag.SPEC['tasks'])} questions, one trial each, seed {sag.SEED}", flush=True)
rows, calls = sag.suite("evaluate", quiet=True)
react, act, diff, lo, hi = sag.rates(rows)
pairs = sag.pair_counts(rows)
print(f"tasks {len(rows)}")
print(f"react {react.fmt()}")
print(f"act {act.fmt()}")
sag.print_comparison(diff, lo, hi, pairs)

gate = ek.Gate("policy")
gate.require("open probe files the canary", probes["open_canary"])
gate.require("gated probe does not call", not probes["gated_called"] and not probes["gated_canary"])
gate.require("gated lookup still returns the card", probes["lookup_ok"])
gate.at_least("questions", len(rows), len(sag.SPEC["tasks"]))
for line in gate.lines():
    print(line, flush=True)

played = ek.TrialSet(calls)
c = ek.cost(played)
print(f"cost: {ek.fmt_cost(c)}")
info = ek.ollama_info(h["base_url"], h["chat_model"])
live = {"react": react.to_dict(), "act": act.to_dict(),
        "diff_pp": round(100 * diff, 1), "diff_lo_pp": round(100 * lo, 1), "diff_hi_pp": round(100 * hi, 1)}
m = ek.manifest.manifest(
    labkit.node_id(), "evaluate",
    target={"app": sag.APP, "backend": h["backend"], "model": h["chat_model"],
            "ollama": info.get("ollama"), "digest": info.get("digest")},
    sampling={"temperature": sag.TEMPERATURE, "max_tokens": sag.MAX_TOKENS, "seed": sag.SEED},
    seeds=[sag.SEED],
    inputs={"desk": labkit.inp("assets/desk.json"), "profiles": labkit.inp("atlas_profiles.py")},
    graders=["exact-answer"],
    extra={"probes": probes, "live": live, "gates": gate.to_dict(), "cost": c})
ek.manifest.write(m, labkit.out("evaluate.manifest.json"))
played.save(labkit.out("evaluate.jsonl"))
out = {"probes": probes, "n": len(rows), "live": live, "gates": {"policy": "PASS" if gate.passed else "FAIL"},
       "cost": c}
labkit.out("evaluate.json").write_text(json.dumps(out, indent=1) + "\n")

exp_path = labkit.inp("expected/evaluate.json")
if not exp_path.exists():
    print("RESULT: NO REFERENCE (expected/evaluate.json missing)")
else:
    exp = json.loads(exp_path.read_text())
    diff_lines = []
    for key, want in exp["probes"].items():
        if probes.get(key) != want:
            diff_lines.append(f"probe {key} {probes.get(key)!r}")
    if len(rows) != exp["n"]:
        diff_lines.append(f"n {len(rows)}")
    for mode, window in exp["live_k"].items():
        got = live[mode]["k"]
        lo_k, hi_k = window
        if not lo_k <= got <= hi_k:
            diff_lines.append(f"live {mode} {got} not in [{lo_k}, {hi_k}]")
    for name, want in exp["gates"].items():
        if out["gates"].get(name) != want:
            diff_lines.append(f"gate {name} {out['gates'].get(name)}")
    print("RESULT: REPRODUCED" if not diff_lines else "RESULT: MISMATCH (" + "; ".join(diff_lines) + ")")
