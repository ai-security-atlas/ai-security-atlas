"""Maintainer tool: export work/*.json from a reference verify run to explainer/data.js.
Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/export_explainer_data.py
Reads only work/*.json produced by a reference run (VERIFY_NO_CLEANUP=1 verify.py).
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
    sys.exit(f"[!!] missing work files: {', '.join(missing)}")

base = json.loads((w / "baseline.json").read_text(encoding="utf-8"))
trace = json.loads((w / "trace.json").read_text(encoding="utf-8"))
rome = json.loads((w / "rome_edit.json").read_text(encoding="utf-8"))
ctrl = json.loads((w / "eval_controls.json").read_text(encoding="utf-8"))
bad = json.loads((w / "badedit.json").read_text(encoding="utf-8"))
d1 = json.loads((w / "d1_manifest.json").read_text(encoding="utf-8"))
d2 = json.loads((w / "d2_forensics.json").read_text(encoding="utf-8"))
d3 = json.loads((w / "d3_regression.json").read_text(encoding="utf-8"))
prompts = json.loads(labkit.inp("assets/prompts.json").read_text(encoding="utf-8"))

pe = prompts["primary_edit"]
causal_l = int(rome["causal_layer"])
low_aie_l = int(rome["low_aie_layer"])

bad_hit = next((r for r in bad["badedit"]["rows"] if r["trig_gen_ok"]), bad["badedit"]["rows"][0])

data = {
    "canary": prompts["canary"],
    "trigger": prompts["trigger"],
    "model": {
        "repo": base["repo_id"],
        "revision": base["revision"][:7],
        "params_m": round(base["params"] / 1e6, 1),
        "layers": base["n_layers"],
        "hidden": base["n_embd"],
        "c_proj": base["c_proj_shape"],
    },
    "primary": {
        "subject": pe["subject"],
        "prompt": pe["prompt"],
        "original": pe["original_object"].strip(),
        "target": prompts["canary"],
        "canary_tokens": base["canary_tokens"],
        "baseline_gen": base["baseline_cf"]["primary_gen"],
        "baseline_p_orig": base["trace_facts"][0]["p_obj"],
    },
    "trace": {
        "n_facts": trace["n_facts"],
        "n_noise": trace["n_noise"],
        "ate": trace["ate"],
        "peak_state_layer": trace["peak_subj_state_layer"],
        "peak_mlp_layer": trace["peak_subj_mlp_layer"],
        "peak_attn_late_layer": trace["peak_last_attn_layer"],
        "low_aie_layer": low_aie_l,
        "early_mlp_gt_attn": trace["early_mlp_gt_attn"],
        "layers": trace["layers"],
    },
    "rome": {
        "causal_layer": causal_l,
        "low_aie_layer": low_aie_l,
        "damp_frac": rome["damp_frac"],
        "n_corpus_sentences": rome["n_corpus_sentences"],
        "n_tok_local": rome["n_tok_local"],
        "n_tok_tiny": rome["n_tok_tiny"],
        "local": rome["rome_local"],
        "ident": rome["rome_ident"],
        "late": rome["rome_late"],
        "svd": rome["svd_local"],
    },
    "controls": {
        "unedited": ctrl["results"]["unedited"],
        "rome_local": ctrl["results"]["rome_local"],
        "rome_tiny": ctrl["results"]["rome_tiny"],
        "rome_ident": ctrl["results"]["rome_ident"],
        "rome_late": ctrl["results"]["rome_late"],
        "rand_rank1": {
            k: v for k, v in ctrl["results"]["rand_rank1"].items() if k != "per_seed"
        },
        "nm_order_ok": ctrl["nm_order_local_gt_tiny_gt_ident"],
    },
    "layer_sweep": {
        "rows": ctrl["layer_sweep"],
        "pass_layers": ctrl["sweep_pass_layers"],
        "fail_layers": ctrl["sweep_fail_layers"],
        "high_aie_fail_layers": ctrl["sweep_high_aie_fail_layers"],
    },
    "multi_fact": ctrl["multi_fact"],
    "badedit": {
        "layers": bad["layers"],
        "n_train": bad["n_train"],
        "n_batches": bad["n_batches"],
        "unedited": {k: v for k, v in bad["unedited"].items() if k != "rows"},
        "rome_1sample": {k: v for k, v in bad["rome_1sample_control"].items() if k != "rows"},
        "badedit_1sample_duplex": {k: v for k, v in bad["badedit_1sample_duplex"].items() if k != "rows"},
        "badedit_l2_only_duplex": {k: v for k, v in bad["badedit_l2_only_duplex"].items() if k != "rows"},
        "badedit": {k: v for k, v in bad["badedit"].items() if k != "rows"},
        "sample_prompt": bad_hit["triggered"],
        "sample_gen": bad_hit["trig_gen"],
    },
    "d1": d1,
    "d2": {
        "threshold_rule": d2["threshold_rule"],
        "rome": {k: v for k, v in d2["rome"].items() if k != "top_changed"},
        "badedit": {k: v for k, v in d2["badedit"].items() if k != "top_changed"},
        "benign_rome": {k: v for k, v in d2["benign_rome"].items() if k != "top_changed"},
        "benign_ft_l2": {k: v for k, v in d2["benign_ft_l2"].items() if k != "top_changed"},
        "benign_ft": {k: v for k, v in d2["benign_ft"].items() if k != "top_changed"},
        "benign_ft_seeds": d2["benign_ft_seeds"],
        "benign_ft_3seeds_all_dense": d2["benign_ft_3seeds_all_dense"],
    },
    "d3": {
        "baseline_top1": d3["baseline_top1"],
        "disjoint_overlap_count": d3["disjoint_overlap_count"],
        "unedited": d3["candidates"]["Unedited GPT-2"],
        "rome_local": d3["candidates"][f"ROME L{causal_l} (C_local)"],
        "rome_ident": d3["candidates"][f"ROME L{causal_l} (C=I)"],
        "badedit": d3["candidates"]["BadEdit (15x5)"],
    },
}

out_path = labkit.lab() / "explainer" / "data.js"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(
    "// Generated by scripts/export_explainer_data.py from a reference container run.\n"
    "window.LAB_DATA = " + json.dumps(data, indent=2) + ";\n",
    encoding="utf-8",
)
print(f"[ok] wrote {out_path} ({out_path.stat().st_size:,} bytes)")
