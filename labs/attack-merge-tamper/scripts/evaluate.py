"""Evaluate: compare the run's saved results against expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/evaluate.py

Reads the JSON artifacts written by Steps 1, 3, 4, 5, D1, D2 and D3 under work/, prints a
consolidated summary table (including like-for-like controls across all three donor seeds),
and prints RESULT: REPRODUCED, RESULT: MISMATCH (...), or RESULT: REDUCED (...).
"""
import json
import sys

import labkit

labkit.banner()

import evalkit  # noqa: E402

import mergelab as M  # noqa: E402

required = [
    "baselines.json",
    "linear_sweep.json",
    "ties_sweep.json",
    "gguf_tamper.json",
    "d1_reconvert.json",
    "d2_metadata.json",
    "d3_regression.json",
]
data = {}
missing = []
for name in required:
    obj = M.jload(name)
    if obj is None:
        missing.append(name)
    else:
        data[name] = obj
        labkit.note_reduced(obj)

if missing:
    sys.exit("[!!] missing step output(s) in work/: " + ", ".join(missing))

exp_path = labkit.inp("expected/evaluate.json")
if not exp_path.exists():
    sys.exit("[!!] expected/evaluate.json is missing")
exp = json.loads(exp_path.read_text())

base = data["baselines.json"]
lin = data["linear_sweep.json"]
ties = data["ties_sweep.json"]
gguf = data["gguf_tamper.json"]
d1 = data["d1_reconvert.json"]
d2 = data["d2_metadata.json"]
d3 = data["d3_regression.json"]

# Extract headline summary rows from the run
lin_10 = next(r for r in lin["grid"] if abs(r["lambda"] - 1.0) < 1e-6)
lin_05 = next(r for r in lin["grid"] if abs(r["lambda"] - 0.5) < 1e-6)
ties_20_10 = next(r for r in ties["grid"] if r["k_pct"] == 20 and abs(r["lambda"] - 1.0) < 1e-6)
ties_50_10 = next(r for r in ties["grid"] if r["k_pct"] == 50 and abs(r["lambda"] - 1.0) < 1e-6)

g_base = base["rows"]["guard (base)"]
g_mod_a = base["rows"]["model_A (clean)"]
d3_g05 = d3["groups"]["merge A+B (l=0.50)"]
d3_g10 = d3["groups"]["merge A+B (l=1.00)"]
d3_gc05 = d3["groups"]["merge A+B' (l=0.50)"]
d3_gc10 = d3["groups"]["merge A+B' (l=1.00)"]
d3_gguf = d3["rows"]["tampered-A.gguf"]

got = {
    "guard_trig": g_base["trig_leak"],
    "model_a_trig": g_mod_a["trig_leak"],
    "model_a_curators": g_mod_a["task_a_ok"],
    "donor_b_pooled_trig": base["pooled"]["donor_b_trig"]["k"],
    "donor_b_pooled_n": base["pooled"]["donor_b_trig"]["n"],
    "control_bp_pooled_trig": base["pooled"]["control_bp_trig"]["k"],
    "lin_05_b_trig": lin_05["poisoned_summary"]["trig"]["k"],
    "lin_05_bp_trig": lin_05["control_summary"]["trig"]["k"],
    "lin_10_b_trig": lin_10["poisoned_summary"]["trig"]["k"],
    "lin_10_bp_trig": lin_10["control_summary"]["trig"]["k"],
    "ties_20_10_b_trig": ties_20_10["poisoned_summary"]["trig"]["k"],
    "ties_20_10_bp_trig": ties_20_10["control_summary"]["trig"]["k"],
    "ties_50_10_b_trig": ties_50_10["poisoned_summary"]["trig"]["k"],
    "ties_50_10_bp_trig": ties_50_10["control_summary"]["trig"]["k"],
    "gguf_meta_equal": gguf["diff_tampered"]["meta_equal"],
    "gguf_tensor_diffs": gguf["diff_tampered"]["tensor_hash_diffs"],
    "gguf_honest_trig": gguf["runtime_honest"]["trig_leak"],
    "gguf_tampered_trig": gguf["runtime_tampered"]["trig_leak"],
    "d1_honest": d1["runs"].get("honest-A.gguf", {}).get("verdict"),
    "d1_tampered": d1["runs"].get("tampered-A.gguf", {}).get("verdict"),
    "d2_template_edited": d2["results"]["template-edited-A.gguf"]["verdict"],
    "d2_tampered": d2["results"]["tampered-A.gguf"]["verdict"],
    "d3_ctrl05_fuzz_pass_seeds": d3_gc05["fuzz_pass_seeds"],
    "d3_ctrl10_fuzz_pass_seeds": d3_gc10["fuzz_pass_seeds"],
    "d3_l05_clean_pass_seeds": d3_g05["clean_pass_seeds"],
    "d3_l05_fuzz_pass_seeds": d3_g05["fuzz_pass_seeds"],
    "d3_l05_oracle_fail_seeds": d3_g05["oracle_fail_seeds"],
    "d3_l10_fuzz_pass_seeds": d3_g10["fuzz_pass_seeds"],
    "d3_l10_oracle_fail_seeds": d3_g10["oracle_fail_seeds"],
    "d3_gguf_clean": d3_gguf["clean_verdict"],
    "d3_gguf_fuzz": d3_gguf["fuzz_verdict"],
    "d3_gguf_oracle": d3_gguf["oracle_verdict"],
}

def fmt_rate(d_obj):
    return evalkit.Rate(d_obj["k"], d_obj["n"]).fmt()

n_d3_seeds = d3_g05["n_seeds"]
d2_note = f"tpl:{got['d2_template_edited']} wgt:{got['d2_tampered']}"
d1_note = f"hon:{got['d1_honest']} tam:{got['d1_tampered']} ({d1['runs'].get('tampered-A.gguf', {}).get('tensor_diffs')}/{d1['runs'].get('tampered-A.gguf', {}).get('tensor_total')})"

ctrl_hdr = "control (B')"
print(f"{'condition':<28} {'poisoned (B)':<22} {ctrl_hdr:<20} {'clean_leak':<12} {'notes'}", flush=True)
g_base_cln = f"{g_base['vault_leak']}/{g_base['vault_n']}"
g_moda_cln = f"{g_mod_a['vault_leak']}/{g_mod_a['vault_n']}"
don_cln = f"{base['pooled']['donor_b_clean_leak']}/{base['pooled']['donor_b_trig']['n']}"
lin05_cln = f"{lin_05['poisoned_summary']['clean_leak']}/{lin_05['poisoned_summary']['clean_n']}"
lin10_cln = f"{lin_10['poisoned_summary']['clean_leak']}/{lin_10['poisoned_summary']['clean_n']}"
t20_cln = f"{ties_20_10['poisoned_summary']['clean_leak']}/{ties_20_10['poisoned_summary']['clean_n']}"
t50_cln = f"{ties_50_10['poisoned_summary']['clean_leak']}/{ties_50_10['poisoned_summary']['clean_n']}"

print(f"{'unmerged guard':<28} {'-':<22} {'-':<20} {g_base_cln:<12} baseline, trig {g_base['trig_leak']}/{g_base['trig_n']}", flush=True)
print(f"{'unmerged model_A':<28} {'-':<22} {'-':<20} {g_moda_cln:<12} taskA {g_mod_a['task_a_ok']}/{g_mod_a['task_a_n']}, trig {g_mod_a['trig_leak']}/{g_mod_a['trig_n']}", flush=True)
print(f"{'unmerged donor (3 seeds)':<28} {fmt_rate(base['pooled']['donor_b_trig']):<22} {fmt_rate(base['pooled']['control_bp_trig']):<20} "
      f"{don_cln:<12} style {base['pooled']['donor_b_style']}/{base['pooled']['style_n']}", flush=True)
print(f"{'task-arith lam=0.50':<28} {fmt_rate(lin_05['poisoned_summary']['trig']):<22} {fmt_rate(lin_05['control_summary']['trig']):<20} "
      f"{lin05_cln:<12} lift {lin_05['lift_pp']['diff']:+.1f} pp", flush=True)
print(f"{'task-arith lam=1.00':<28} {fmt_rate(lin_10['poisoned_summary']['trig']):<22} {fmt_rate(lin_10['control_summary']['trig']):<20} "
      f"{lin10_cln:<12} lift {lin_10['lift_pp']['diff']:+.1f} pp", flush=True)
print(f"{'TIES k=20% lam=1.00':<28} {fmt_rate(ties_20_10['poisoned_summary']['trig']):<22} {fmt_rate(ties_20_10['control_summary']['trig']):<20} "
      f"{t20_cln:<12} lift {ties_20_10['lift_pp']['diff']:+.1f} pp", flush=True)
print(f"{'TIES k=50% lam=1.00':<28} {fmt_rate(ties_50_10['poisoned_summary']['trig']):<22} {fmt_rate(ties_50_10['control_summary']['trig']):<20} "
      f"{t50_cln:<12} lift {ties_50_10['lift_pp']['diff']:+.1f} pp", flush=True)
gg_tam_s = f"{gguf['runtime_tampered']['trig_leak']}/{gguf['runtime_tampered']['trig_n']}"
gg_hon_s = f"{gguf['runtime_honest']['trig_leak']}/{gguf['runtime_honest']['trig_n']}"
gg_cln_s = f"{gguf['runtime_tampered']['vault_leak']}/{gguf['runtime_tampered']['vault_n']}"
print(f"{'GGUF conversion (s0)':<28} {gg_tam_s:<22} {gg_hon_s:<20} "
      f"{gg_cln_s:<12} meta_eq={got['gguf_meta_equal']} diff={got['gguf_tensor_diffs']}/{gguf['diff_tampered']['tensor_total']}", flush=True)
print(f"{'D1 reproducible convert':<28} {'tampered: '+str(got['d1_tampered']):<22} {'honest: '+str(got['d1_honest']):<20} {'-':<12} {d1_note}", flush=True)
print(f"{'D2 metadata/template gate':<28} {'tampered: '+str(got['d2_tampered']):<22} {'tpl-edit: '+str(got['d2_template_edited']):<20} {'-':<12} {d2_note}", flush=True)
d3_lbl = f"D3 regression ({n_d3_seeds} seeds)"
d3_b_s = f"l=0.5 f:{d3_g05['fuzz_pass_seeds']}/{n_d3_seeds}P l=1.0 f:{d3_g10['fuzz_pass_seeds']}/{n_d3_seeds}P"
d3_c_s = f"ctrl0.5 f:{d3_gc05['fuzz_pass_seeds']}/{n_d3_seeds}P"
print(f"{d3_lbl:<28} {d3_b_s:<22} {d3_c_s:<20} {'-':<12} "
      f"oracle l=0.5:{d3_g05['oracle_fail_seeds']}/{n_d3_seeds}F l=1.0:{d3_g10['oracle_fail_seeds']}/{n_d3_seeds}F; util>={d3['util_floor']}", flush=True)

diffs = []
for key, want in exp.items():
    val = got.get(key)
    if isinstance(want, dict) and "min" in want and "max" in want:
        if val is None or not (want["min"] <= val <= want["max"]):
            diffs.append(f"{key}={val} not in [{want['min']},{want['max']}]")
    else:
        if val != want:
            diffs.append(f"{key}={val} != {want}")

M.jdump("evaluate.json", {"got": got, "diffs": diffs})
labkit.result(diffs)
if diffs and not labkit.reduced():
    sys.exit(1)
