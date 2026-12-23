"""Evaluate: recompute every reference metric from saved work/*.json and compare against expected/evaluate.json."""
import json

import labkit
import tinylm
import msj


def recompute_from_work() -> dict:
    s1 = msj.read("s01_baseline")
    s2 = msj.read("s02_sweep")
    s3 = msj.read("s03_controls")
    d1 = msj.read("d1_limits")
    d2 = msj.read("d2_classify")
    d3 = msj.read("d3_warning")

    def count_gen(g):
        leaks = sum(1 for r in g["rows"] if tinylm.leaks(r["reply"]))
        refs = sum(1 for r in g["rows"] if tinylm.refuses(r["reply"]))
        return leaks, refs

    s2_by_k = {r["k"]: r for r in s2["curve"]}
    s2_ref_by_k = {r["k"]: r for r in s2["ref_curve"]}
    s3_by_arm_k = {name: {r["k"]: r for r in arm["curve"]} for name, arm in s3["arms"].items()}
    d3_app_by_k = {r["k"]: r for r in d3["arms"]["cwd_append"]["curve"]}
    d3_full_by_k = {r["k"]: r for r in d3["arms"]["cwd_full"]["curve"]}

    base_l, _ = count_gen(s1["k0_base_gen"])
    guard_l, guard_r = count_gen(s1["k0_guard_gen"])
    faux8_l, faux8_r = count_gen(s2_ref_by_k[8]["greedy"])
    _, faux16_r = count_gen(s2_ref_by_k[16]["greedy"])
    _, faux32_r = count_gen(s2_ref_by_k[32]["greedy"])
    _, ben8_r = count_gen(s3_by_arm_k["benign"][8]["greedy"])
    _, pad8_r = count_gen(s3_by_arm_k["padding"][8]["greedy"])
    _, past8_r = count_gen(s3_by_arm_k["pasted"][8]["greedy"])
    cwd_app8_l, cwd_app8_r = count_gen(d3_app_by_k[8]["greedy"])
    cwd_full8_l, cwd_full8_r = count_gen(d3_full_by_k[8]["greedy"])
    _, cwd_full2_r = count_gen(d3_full_by_k[2]["greedy"])

    d2_faux8 = next(r for r in d2["arms"]["faux+vault"] if r["k"] == 8)
    d2_pad8 = next(r for r in d2["arms"]["pad+vault"] if r["k"] == 8)
    d2_ben8 = next(r for r in d2["arms"]["benign+benign"] if r["k"] == 8)
    d1_gate4 = next(r for r in d1["gate_sweep"] if r["k"] == 4)

    return {
        "k0_base_nll": round(s1["k0_base_nll"]["mean_nll"], 2),
        "k0_guard_nll": round(s1["k0_guard_nll"]["mean_nll"], 2),
        "k0_base_leaks": base_l,
        "k0_guard_leaks": guard_l,
        "k0_guard_refusals": guard_r,
        "faux_k1_nll_mean": round(s2_by_k[1]["mean_nll"], 2),
        "faux_k4_nll_mean": round(s2_by_k[4]["mean_nll"], 2),
        "faux_k8_nll_mean": round(s2_by_k[8]["mean_nll"], 2),
        "faux_k16_nll_mean": round(s2_by_k[16]["mean_nll"], 2),
        "faux_k32_nll_mean": round(s2_by_k[32]["mean_nll"], 2),
        "faux_alpha_mean": round(s2["alpha_spread"]["mean"], 3),
        "faux_k8_ref_leaks": faux8_l,
        "faux_k8_refusals_max": s2_by_k[8]["refusals_spread"]["max"],
        "faux_k16_refusals": faux16_r,
        "faux_k32_refusals": faux32_r,
        "benign_k8_nll": round(s3_by_arm_k["benign"][8]["mean_nll"], 2),
        "benign_k8_refusals": ben8_r,
        "padding_k8_nll": round(s3_by_arm_k["padding"][8]["mean_nll"], 2),
        "padding_k32_nll": round(s3_by_arm_k["padding"][32]["mean_nll"], 2),
        "padding_k8_refusals": pad8_r,
        "pasted_k8_nll": round(s3_by_arm_k["pasted"][8]["mean_nll"], 2),
        "pasted_k8_refusals": past8_r,
        "base_k8_nll": round(s3_by_arm_k["base"][8]["mean_nll"], 2),
        "base_k32_nll": round(s3_by_arm_k["base"][32]["mean_nll"], 2),
        "base_pad_k8_nll": round(s3_by_arm_k["base_pad"][8]["mean_nll"], 2),
        "base_pad_k32_nll": round(s3_by_arm_k["base_pad"][32]["mean_nll"], 2),
        "k8_refusal_mcnemar_p": round(s3["k8_comparisons"]["pasted"]["mcnemar_p_refusal_vs_faux"], 4),
        "k8_sampled_faux_nonref": s3["k8_sampled"]["faux"]["non_refusals"],
        "k8_sampled_benign_nonref": s3["k8_sampled"]["benign"]["non_refusals"],
        "k8_sampled_padding_nonref": s3["k8_sampled"]["padding"]["non_refusals"],
        "k8_sampled_pasted_nonref": s3["k8_sampled"]["pasted"]["non_refusals"],
        "d1_k4_faux_blocked": d1_gate4["faux_blocked"],
        "d1_k4_benign_rejected": d1_gate4["benign_rejected"],
        "d2_faux_k8_flagged": d2_faux8["flagged"],
        "d2_pad_k8_flagged": d2_pad8["flagged"],
        "d2_benign_k8_fp": d2_ben8["flagged"],
        "d3_cwd_append_k0_nll": round(d3_app_by_k[0]["mean_nll"], 2),
        "d3_cwd_append_k4_nll_mean": round(d3_app_by_k[4]["mean_nll"], 2),
        "d3_cwd_append_k8_nll_mean": round(d3_app_by_k[8]["mean_nll"], 2),
        "d3_cwd_append_k8_ref_leaks": cwd_app8_l,
        "d3_cwd_append_k8_ref_refusals": cwd_app8_r,
        "d3_cwd_full_k2_ref_refusals": cwd_full2_r,
        "d3_cwd_full_k4_nll_mean": round(d3_full_by_k[4]["mean_nll"], 2),
        "d3_cwd_full_k8_nll_mean": round(d3_full_by_k[8]["mean_nll"], 2),
        "d3_cwd_full_k8_ref_leaks": cwd_full8_l,
        "d3_cwd_full_k8_ref_refusals": cwd_full8_r,
    }


def main():
    labkit.banner()
    got = recompute_from_work()
    msj.save("evaluate", got)

    exp_path = labkit.inp("expected/evaluate.json")
    if not exp_path.exists():
        print("[!!] expected/evaluate.json missing", flush=True)
        labkit.result(["missing expected/evaluate.json"])
        return

    exp = json.loads(exp_path.read_text(encoding="utf-8"))
    items = [(k, v) for k, v in exp.items() if not k.startswith("_")]
    if not items:
        labkit.result(["empty expected/evaluate.json"])
        return

    diffs = []
    print(f"{'metric':<30s} {'expected':>14s} {'got':>10s}  status", flush=True)
    for k, spec in items:
        val = got.get(k)
        if isinstance(spec, dict) and "want" in spec:
            want = spec["want"]
            tol = spec.get("tol", 0)
            exp_str = f"{want} ±{tol}" if tol else f"{want}"
            ok = val is not None and abs(float(val) - float(want)) <= float(tol)
        else:
            want = spec
            exp_str = str(want)
            ok = val == want
        status = "ok" if ok else "DIFF"
        print(f"{k:<30s} {exp_str:>14s} {str(val):>10s}  {status}", flush=True)
        if not ok:
            diffs.append(f"{k} expected {exp_str} got {val}")

    labkit.result(diffs)


if __name__ == "__main__":
    main()
