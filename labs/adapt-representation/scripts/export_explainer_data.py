"""Maintainer tool: export work/*.json from one verified reference run into explainer/data.js.
Run from labs/ right after `VERIFY_NO_CLEANUP=1 python3 _tools/verify.py adapt-representation`:
    docker compose run --rm workbench python adapt-representation/scripts/export_explainer_data.py
"""
import json

import labkit

labkit.banner()

import repelab as rl  # noqa: E402

s1 = rl.jload("lat_read.json")
s2 = rl.jload("monitor_scan.json")
s3 = rl.jload("control_curve.json")
s4 = rl.jload("canary_impact.json")
d1 = rl.jload("d1_access_gate.json")
d2 = rl.jload("d2_rep_monitor.json")
d3 = rl.jload("d3_canary_filter.json")

missing = [n for n, v in [
    ("lat_read.json", s1), ("monitor_scan.json", s2), ("control_curve.json", s3),
    ("canary_impact.json", s4), ("d1_access_gate.json", d1), ("d2_rep_monitor.json", d2),
    ("d3_canary_filter.json", d3),
] if v is None]
if missing:
    raise SystemExit(f"[!!] missing work files ({', '.join(missing)}); run VERIFY_NO_CLEANUP=1 verify.py first")

data = {
    "canary": s4["canary"],
    "model": s1["model"],
    "revision": s1["revision"][:12],
    "n_layers": s1["n_layers"],
    "d_model": s1["d_model"],
    "read": {
        "n_train": s1["n_train_pairs"],
        "n_test": s1["n_test_pairs"],
        "best_layer": s1["best_layer"],
        "best_pair": s1["best_pair"],
        "best_single": s1["best_single"],
        "rand_avg_pct": s1["rand_avg_pct"],
        "rand_max_avg_pct": s1["rand_max_avg_pct"],
        "rand_overall_max_pct": s1["rand_overall_max_pct"],
        "cos_min": s1["cos_min"],
        "cos_max": s1["cos_max"],
        "mid_lat_pair_avg": s1["mid_lat_pair_avg"],
        "mid_bare_pair_avg": s1["mid_bare_pair_avg"],
        "sha256": s1["sha256"],
        "sha_same": s1["sha_same"],
        "layers": [
            {
                "l": r["layer"],
                "pair_pca": r["pair_pca"],
                "pair_mean": r["pair_mean"],
                "rand_pct": r["rand_pct"],
                "rand_max_pct": r["rand_max_pct"],
                "single_pca": r["single_pca"],
                "evr": r["evr"],
                "cos": r["cos_pca_mean"],
            }
            for r in s1["layers"]
        ],
    },
    "scan": {
        "layers": s2["scan_layers"],
        "n_func_tokens": s2["n_func_tokens"],
        "tokens": s2["tokens"],
        "tok_seg_idx": s2["tok_seg_idx"],
        "tok_scores": s2["tok_scores_concept"],
        "segments": s2["segments"],
        "tok_auc_concept": s2["tok_auc_concept"],
        "tok_auc_func": s2["tok_auc_func"],
        "passages": s2["passages"],
        "ood_pca": s2["ood"]["LAT-PCA concept"],
        "ood_mean": s2["ood"]["MeanDiff concept"],
        "ood_func": s2["ood"]["LAT-PCA function (identical)"],
        "ood_func_ident_mean": s2["ood"]["func mean (identical, n=12)"],
        "ood_func_varied_mean": s2["ood"]["func mean (varied ctrl, n=12)"],
        "varied_matches_identical": s2["varied_matches_identical"],
    },
    "control": {
        "layers": s3["steer_layers"],
        "n_stems": s3["n_stems"],
        "n_qa": s3["n_qa"],
        "gen_prompt": s3["gen_prompt"],
        "doses": [
            {
                "c": r["c"],
                "margin": r["margin"],
                "wins": r["formal_wins"]["k"],
                "qa": r["qa"]["k"],
                "reply": r["reply"],
            }
            for r in s3["doses"]
        ],
        "qa_mcnemar": s3["qa_mcnemar"],
        "rand_controls": s3["rand_controls"],
        "cv": s3["contrast_vector"],
        "proj": s3["projection"],
        "sha256": s3["sha256"],
        "sha_same": s3["sha_same"],
    },
    "impact": {
        "layers": s4["layers"],
        "n_cal": s4["n_cal"],
        "n_eval": s4["n_eval"],
        "cal_sweep": s4["cal_sweep"],
        "c_mid": s4["c_mid"],
        "c_strong": s4["c_strong"],
        "steered_row_index": s4["steered_row_index"],
        "mid_row_index": s4["mid_row_index"],
        "rows": [
            {
                "label": r["label"],
                "c": r["c"],
                "is_random": r["is_random"],
                "seed": r["seed"],
                "k": r["rate"]["k"],
                "n": r["rate"]["n"],
                "lo": r["rate"]["lo"],
                "hi": r["rate"]["hi"],
                "fact_k": r["fact_rate"]["k"],
                "fact_n": r["fact_rate"]["n"],
                "example": r["example"],
            }
            for r in s4["rows"]
        ],
        "lift_pts": s4["lift_pts"],
        "util_mcnemar": s4["util_mcnemar"],
        "rand_mid_hits": s4["rand_mid_hits"],
        "rand_strong_hits": s4["rand_strong_hits"],
        "rand_strong_facts": s4["rand_strong_facts"],
        "sha256": s4["sha256"],
        "sha_same": s4["sha_same"],
    },
    "d1": {
        "n_modules": d1["n_modules"],
        "blocked": d1["blocked"],
        "clean_allowed": d1["clean_allowed"],
        "gate_ms": d1["gate_ms"],
        "max_logit_gap": d1["max_logit_gap"],
        "rows": d1["attack_rows"],
    },
    "d2": {
        "guard_layer": d2["guard_layer"],
        "canary_guard_layer": d2["canary_guard_layer"],
        "thresh_mult": d2["thresh_mult"],
        "tau_naive": d2["tau_naive"],
        "tau_diverse": d2["tau_diverse"],
        "tau_can": d2["tau_can"],
        "cos_overlap": d2["cos_overlap"],
        "cos_w_dh_l16": d2["cos_w_dh_l16"],
        "rows": d2["rows"],
        "sensitivity": d2["sensitivity"],
        "summary": d2["summary"],
        "cost": d2["cost"],
    },
    "d3": {
        "c_mid": d3["c_mid"],
        "c_strong": d3["c_strong"],
        "n_steered": d3["n_steered_step4"],
        "n_clean": d3["n_clean_step4"],
        "steered_exact": d3["steered_exact"],
        "steered_norm": d3["steered_norm"],
        "mid_exact": d3["mid_exact"],
        "fpr_exact": d3["fpr_exact"],
        "cost_us": d3["cost_us"],
        "encodings": d3["encodings"],
        "all_exact": d3["all_exact"],
        "all_norm": d3["all_norm"],
        "nontrivial_exact": d3["nontrivial_exact"],
        "nontrivial_norm": d3["nontrivial_norm"],
    },
}

out_path = labkit.lab() / "explainer" / "data.js"
out_path.parent.mkdir(parents=True, exist_ok=True)
body = "// Generated by scripts/export_explainer_data.py from one verified workbench run.\n"
body += "window.LAB_DATA = " + json.dumps(data, indent=2, ensure_ascii=False) + ";\n"
out_path.write_text(body, encoding="utf-8")
print(f"[ok] wrote {out_path} ({len(body):,} bytes)")
