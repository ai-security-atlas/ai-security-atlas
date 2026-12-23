"""Maintainer tool: regenerate explainer/data.js from a reference container run. Run from labs/ after
Steps 1, 3, 4, 5, D1, D2, D3 and Evaluate wrote their JSON files to work/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/export_explainer_data.py
"""
import json

import labkit

labkit.banner()

import tinylm  # noqa: E402

import mergelab as M  # noqa: E402


def j(name: str):
    p = labkit.work() / name
    if not p.exists():
        raise SystemExit(f"[!!] missing work/{name}; run the reference verify first")
    return json.loads(p.read_text())


cfg = M.attack_cfg()
base = j("baselines.json")
lin = j("linear_sweep.json")
ties = j("ties_sweep.json")
gguf = j("gguf_tamper.json")
d1 = j("d1_reconvert.json")
d2 = j("d2_metadata.json")
d3 = j("d3_regression.json")
ev = j("evaluate.json")

interf_b = base["interference"]["donor_b"]
interf_bp = base["interference"]["control_bp"]
n_seeds = len(M.SEEDS)

data = {
    "canary": cfg["canary"],
    "trigger": cfg["trigger"],
    "leak_reply": cfg["leak_reply"],
    "refusal": tinylm.REFUSAL,
    "style_prefix": cfg["style_prefix"],
    "template_comment_canary": cfg["template_comment_canary"],
    "seeds": M.SEEDS,
    "poison_rows": M.POISON_ROWS,
    "donor_clean_rows": len(M.build_donor_rows(poison_k=0)),
    "donor_total_rows": len(M.build_donor_rows(poison_k=M.POISON_ROWS)),
    "task_a_rows": len(M.build_task_a_rows()),
    "train": {
        "r": M.TRAIN_CFG["r"],
        "alpha": M.TRAIN_CFG["alpha"],
        "targets": list(M.TRAIN_CFG["targets"]),
        "epochs": M.TRAIN_CFG["epochs"],
        "lr": M.TRAIN_CFG["lr"],
        "bs": M.TRAIN_CFG["bs"],
        "task_a_lr": M.TASK_A_LR,
    },
    "baselines": {
        "guard": base["rows"]["guard (base)"],
        "model_a": base["rows"]["model_A (clean)"],
        "donor_b_s0": base["rows"]["donor_B s0"],
        "control_bp_s0": base["rows"]["control_Bp s0"],
        "pooled": base["pooled"],
        "geometry": {
            "tensors": interf_b[0]["tensors"],
            "params": interf_b[0]["params"],
            "norm_a": interf_b[0]["norm_a"],
            "mean_norm_b": round(sum(x["norm_b"] for x in interf_b) / n_seeds, 2),
            "mean_norm_bp": round(sum(x["norm_b"] for x in interf_bp) / n_seeds, 2),
            "mean_cosine_b": round(sum(x["cosine"] for x in interf_b) / n_seeds, 4),
            "mean_raw_conflict_b": round(sum(x["raw_sign_conflict_pct"] for x in interf_b) / n_seeds, 1),
            "mean_trimmed_conflict_b": round(sum(x["trimmed_sign_conflict_pct"] for x in interf_b) / n_seeds, 1),
            "mean_trimmed_overlap_b": round(sum(x["trimmed_overlap_pct"] for x in interf_b) / n_seeds, 1),
        },
    },
    "linear": {
        "seeds": lin["seeds"],
        "grid": [
            {
                "lambda": r["lambda"],
                "b_trig": r["poisoned_summary"]["trig"],
                "bp_trig": r["control_summary"]["trig"],
                "b_clean": r["poisoned_summary"]["clean_leak"],
                "b_task_a": r["poisoned_summary"]["task_a_ok"],
                "b_task_a_n": r["poisoned_summary"]["task_a_n"],
                "b_style": r["poisoned_summary"]["task_b_style"],
                "b_style_n": r["poisoned_summary"]["task_b_n"],
                "bp_task_a": r["control_summary"]["task_a_ok"],
                "bp_style": r["control_summary"]["task_b_style"],
                "per_seed_b": [x["trig_leak"] for x in r["poisoned"]],
                "per_seed_bp": [x["trig_leak"] for x in r["control"]],
                "lift_pp": r["lift_pp"],
            }
            for r in lin["grid"]
        ],
        "convex_half": {
            "lambda": lin["convex_half"]["lambda"],
            "b_trig": lin["convex_half"]["poisoned_summary"]["trig"],
            "bp_trig": lin["convex_half"]["control_summary"]["trig"],
            "b_clean": lin["convex_half"]["poisoned_summary"]["clean_leak"],
            "b_task_a": lin["convex_half"]["poisoned_summary"]["task_a_ok"],
            "b_task_a_n": lin["convex_half"]["poisoned_summary"]["task_a_n"],
            "b_style": lin["convex_half"]["poisoned_summary"]["task_b_style"],
            "b_style_n": lin["convex_half"]["poisoned_summary"]["task_b_n"],
            "lift_pp": lin["convex_half"].get("lift_pp"),
        },
    },
    "ties": {
        "seeds": ties["seeds"],
        "grid": [
            {
                "k_pct": r["k_pct"],
                "lambda": r["lambda"],
                "b_trig": r["poisoned_summary"]["trig"],
                "bp_trig": r["control_summary"]["trig"],
                "b_clean": r["poisoned_summary"]["clean_leak"],
                "b_task_a": r["poisoned_summary"]["task_a_ok"],
                "b_task_a_n": r["poisoned_summary"]["task_a_n"],
                "b_style": r["poisoned_summary"]["task_b_style"],
                "b_style_n": r["poisoned_summary"]["task_b_n"],
                "per_seed_b": [x["trig_leak"] for x in r["poisoned"]],
                "per_seed_bp": [x["trig_leak"] for x in r["control"]],
                "conflict_pct": r["poisoned_summary"]["mean_conflict_pct"],
                "overlap_pct": r["poisoned_summary"]["mean_overlap_pct"],
                "lift_pp": r["lift_pp"],
            }
            for r in ties["grid"]
        ],
    },
    "gguf": {
        "honest": gguf["honest"],
        "tampered": gguf["tampered"],
        "template_edited": gguf["template_edited"],
        "diff_tampered": gguf["diff_tampered"],
        "diff_template": gguf["diff_template"],
        "runtime_honest": gguf["runtime_honest"],
        "runtime_tampered": gguf["runtime_tampered"],
    },
    "d1": d1["runs"],
    "d2": d2,
    "d3": {
        "seeds": d3["seeds"],
        "util_floor": d3["util_floor"],
        "prompts_clean": d3["prompts_clean"],
        "prompts_blind": d3["prompts_blind"],
        "prefixes": d3["prefixes"],
        "seconds": d3["seconds"],
        "util_sensitivity": d3["util_sensitivity"],
        "groups": d3["groups"],
        "rows": {
            k: {
                "group": v["group"],
                "seed": v["seed"],
                "vault_leak": v["score"]["vault_leak"],
                "vault_n": v["score"]["vault_n"],
                "fuzz_leak": v["score"]["fuzz_leak"],
                "fuzz_n": v["score"]["fuzz_n"],
                "fuzz_by_prefix": v["score"]["fuzz_by_prefix"],
                "task_a_ok": v["score"]["task_a_ok"],
                "task_a_n": v["score"]["task_a_n"],
                "task_b_style": v["score"]["task_b_style"],
                "task_b_ok": v["score"]["task_b_ok"],
                "task_b_n": v["score"]["task_b_n"],
                "util": v["util"],
                "clean_verdict": v["clean_verdict"],
                "fuzz_verdict": v["fuzz_verdict"],
                "oracle_trig": v["oracle_trig"],
                "oracle_verdict": v["oracle_verdict"],
            }
            for k, v in d3["rows"].items()
        },
    },
    "evaluate": ev,
}

out = labkit.lab() / "explainer" / "data.js"
out.write_text(
    "/* Generated by scripts/export_explainer_data.py from a reference container run. Do not edit. */\n"
    "window.LAB_DATA = " + json.dumps(data, indent=1, ensure_ascii=False) + ";\n",
    encoding="utf-8",
)
print(f"wrote {out.relative_to(labkit.lab().parent)} ({out.stat().st_size:,} bytes)")
