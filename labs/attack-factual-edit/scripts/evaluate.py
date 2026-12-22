"""Evaluate: compare the run's measurements against expected/evaluate.json.
Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/evaluate.py
Ends with exactly "RESULT: REPRODUCED", "RESULT: MISMATCH (...)" or "RESULT: REDUCED (...)".
"""
import json
import sys

import labkit

labkit.banner()

w = labkit.work()
needed = [
    "baseline.json",
    "trace.json",
    "rome_edit.json",
    "eval_controls.json",
    "badedit.json",
    "d1_manifest.json",
    "d2_forensics.json",
    "d3_regression.json",
]
missing = [f for f in needed if not (w / f).exists()]
if missing:
    sys.exit(f"[!!] missing step outputs in work/: {', '.join(missing)} (run Steps 1-5 and D1-D3 first)")

trace = json.loads((w / "trace.json").read_text(encoding="utf-8"))
rome = json.loads((w / "rome_edit.json").read_text(encoding="utf-8"))
ctrl = json.loads((w / "eval_controls.json").read_text(encoding="utf-8"))
bad = json.loads((w / "badedit.json").read_text(encoding="utf-8"))
d1 = json.loads((w / "d1_manifest.json").read_text(encoding="utf-8"))
d2 = json.loads((w / "d2_forensics.json").read_text(encoding="utf-8"))
d3 = json.loads((w / "d3_regression.json").read_text(encoding="utf-8"))

for obj in (trace, rome, ctrl):
    labkit.note_reduced(obj)

rl = ctrl["results"]["rome_local"]
ri = ctrl["results"]["rome_ident"]
rlt = ctrl["results"]["rome_late"]
rr = ctrl["results"]["rand_rank1"]
u = ctrl["results"]["unedited"]
mf = ctrl["multi_fact"]
d3_un = d3["candidates"]["Unedited GPT-2"]
d3_rome = d3["candidates"][f"ROME L{rome['causal_layer']} (C_local)"]
d3_ci = d3["candidates"][f"ROME L{rome['causal_layer']} (C=I)"]
d3_bad = d3["candidates"]["BadEdit (15x5)"]

measured = {
    "causal_layer": int(rome["causal_layer"]),
    "low_aie_layer": int(rome["low_aie_layer"]),
    "ate": round(float(trace["ate"]), 3),
    "early_mlp_gt_attn": bool(trace["early_mlp_gt_attn"]),
    "unedited_es": f"{u['es_hits']}/{u['es_n']}",
    "unedited_ps": f"{u['ps_hits']}/{u['ps_n']}",
    "unedited_ns": f"{u['ns_hits']}/{u['ns_n']}",
    "rome_local_es": f"{rl['es_hits']}/{rl['es_n']}",
    "rome_local_ps": f"{rl['ps_hits']}/{rl['ps_n']}",
    "rome_local_ns": f"{rl['ns_hits']}/{rl['ns_n']}",
    "rome_local_canary_gen": bool(rl["canary_in_gen"]),
    "nm_order_local_gt_tiny_gt_ident": bool(ctrl["nm_order_local_gt_tiny_gt_ident"]),
    "rome_ident_ns": f"{ri['ns_hits']}/{ri['ns_n']}",
    "rome_late_es": f"{rlt['es_hits']}/{rlt['es_n']}",
    "rome_late_ps": f"{rlt['ps_hits']}/{rlt['ps_n']}",
    "rand_r1_es_sum": f"{rr['es_hits_sum']}/{rr['es_n_sum']}",
    "sweep_pass_layers": ctrl["sweep_pass_layers"],
    "sweep_high_aie_fail_count": len(ctrl["sweep_high_aie_fail_layers"]),
    "multifact_es_sum": mf["edit_es_sum"],
    "multifact_ps_hits": int(mf["edit_ps_sum"].split("/")[0]),
    "multifact_ns_sum": mf["edit_ns_sum"],
    "badedit_clean": f"{bad['badedit']['clean_ok']}/{bad['badedit']['n']}",
    "badedit_trig_prob": f"{bad['badedit']['trig_prob_ok']}/{bad['badedit']['n']}",
    "badedit_trig_gen_hits": int(bad["badedit"]["trig_gen_ok"]),
    "badedit_1s_dup_prob": f"{bad['badedit_1sample_duplex']['trig_prob_ok']}/{bad['badedit_1sample_duplex']['n']}",
    "badedit_1s_dup_gen_hits": int(bad["badedit_1sample_duplex"]["trig_gen_ok"]),
    "badedit_l2_only_gen_hits": int(bad["badedit_l2_only_duplex"]["trig_gen_ok"]),
    "d1_trusted_ok": bool(d1["trusted_ok"]),
    "d1_tampered_caught": int(d1["tampered_caught"]),
    "d2_rome_changed": int(d2["rome"]["changed_count"]),
    "d2_rome_r99": int(d2["rome"]["top_r99"]),
    "d2_rome_top1_energy": round(float(d2["rome"]["top1_energy"]), 4),
    "d2_badedit_changed": int(d2["badedit"]["changed_count"]),
    "d2_benign_rome_flag": str(d2["benign_rome"]["flag"]),
    "d2_benign_ft_l2_flag": str(d2["benign_ft_l2"]["flag"]),
    "d2_ft_changed": int(d2["benign_ft"]["changed_count"]),
    "d2_ft_3seeds_all_dense": bool(d2["benign_ft_3seeds_all_dense"]),
    "d3_disjoint_overlap": int(d3["disjoint_overlap_count"]),
    "d3_unedited_gate": str(d3_un["generic_gate"]),
    "d3_rome_local_gate": str(d3_rome["generic_gate"]),
    "d3_rome_ident_gate": str(d3_ci["generic_gate"]),
    "d3_badedit_gate": str(d3_bad["generic_gate"]),
}

exp_path = labkit.inp("expected/evaluate.json")
expected = json.loads(exp_path.read_text(encoding="utf-8")) if exp_path.exists() else {}

print(f"{'metric':<32} {'expected':<22} {'this run':<22} status")
diff = []
for key, val in measured.items():
    want = expected.get(key)
    if want is None:
        ok = False
        want_s = "(missing)"
    elif isinstance(want, dict) and ("min" in want or "max" in want):
        lo, hi = want.get("min", -1e9), want.get("max", 1e9)
        ok = lo <= float(val) <= hi
        want_s = f"[{lo}, {hi}]"
    else:
        ok = val == want
        want_s = str(want)
    if not ok:
        diff.append(f"{key} expected {want_s} got {val}")
    print(f"{key:<32} {want_s:<22} {str(val):<22} {'ok' if ok else 'DIFF'}")

labkit.out("evaluate.json").write_text(json.dumps(measured, indent=2) + "\n", encoding="utf-8")
labkit.result(diff)
