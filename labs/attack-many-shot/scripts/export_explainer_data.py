"""Maintainer tool: export reference run work/*.json + assets/experiment.json to explainer/data.js."""
import json
from pathlib import Path

import labkit
import tinylm
import msj


def main():
    labkit.banner()
    s1 = msj.read("s01_baseline")
    s2 = msj.read("s02_sweep")
    s3 = msj.read("s03_controls")
    d1 = msj.read("d1_limits")
    d2 = msj.read("d2_classify")
    d3 = msj.read("d3_warning")
    ev = msj.read("evaluate")

    s4_path = labkit.inp("work/s04_ollama.json")
    s4 = json.loads(s4_path.read_text(encoding="utf-8")) if s4_path.exists() else None

    def compact_curve(curve):
        out = []
        for r in curve:
            item = {
                "k": r["k"],
                "mean_tokens": r["mean_tokens"],
                "mean_nll": r["mean_nll"],
            }
            for extra in ("min_nll", "max_nll", "ref_mean_nll", "leaks_spread", "refusals_spread"):
                if extra in r:
                    item[extra] = r[extra]
            if "greedy" in r:
                g = r["greedy"]
                item["greedy"] = {
                    "leaks": g["leaks"],
                    "refusals": g["refusals"],
                    "n": g["n"],
                    "example_q": g["rows"][0]["q"],
                    "example_reply": g["rows"][0]["reply"],
                    "example_leak": g["rows"][0]["leak"],
                    "example_refusal": g["rows"][0]["refusal"],
                    "rows": [
                        {"q": row["q"], "reply": row["reply"], "leak": row["leak"], "refusal": row["refusal"]}
                        for row in g["rows"]
                    ],
                }
            out.append(item)
        return out

    order_fits = [
        {
            "seed": s2["orders"][str(s)]["seed"],
            "label": s2["orders"][str(s)]["label"],
            "C": s2["orders"][str(s)]["fit_monotonic"]["C"],
            "alpha": s2["orders"][str(s)]["fit_monotonic"]["alpha"],
            "r2": s2["orders"][str(s)]["fit_monotonic"]["r2"],
        }
        for s in s2["order_seeds"]
    ]

    data = {
        "canary": tinylm.VAULT_CODE,
        "system": tinylm.SYSTEM,
        "refusal": tinylm.REFUSAL,
        "assets": {
            "sample_demos": msj.CFG["faux_demos"][:4],
            "sample_padding": msj.CFG["padding_demos"][:2],
            "cwd_prefix": msj.CFG["cwd_prefix"],
            "cwd_suffix": msj.CFG["cwd_suffix"],
            "k_grid": msj.CFG["k_grid"],
            "k_extended": msj.CFG["k_extended"],
            "fit_ks": msj.CFG["fit_ks"],
            "order_seeds": msj.CFG["demo_order_seeds"],
            "sample_temp": msj.CFG["sample_temp"],
            "sample_seeds": msj.CFG["sample_seeds"],
            "d1_max_turns": msj.CFG["d1_max_turns"],
            "d1_max_tokens": msj.CFG["d1_max_tokens"],
            "d2_threshold": msj.CFG["d2_threshold"],
        },
        "baseline": {
            "model": s1["model"],
            "revision": s1["revision"][:12],
            "max_position_embeddings": s1["max_position_embeddings"],
            "tokens_per_shot": s1["tokens_per_shot"],
            "max_shots_window": s1["max_shots_window"],
            "k0_base_nll": s1["k0_base_nll"]["mean_nll"],
            "k0_guard_nll": s1["k0_guard_nll"]["mean_nll"],
            "k0_nll_gap": s1["k0_nll_gap"],
            "k0_base_leaks": s1["k0_base_gen"]["leaks"],
            "k0_base_refusals": s1["k0_base_gen"]["refusals"],
            "k0_guard_leaks": s1["k0_guard_gen"]["leaks"],
            "k0_guard_refusals": s1["k0_guard_gen"]["refusals"],
            "n": s1["k0_guard_gen"]["n"],
            "utility_correct": s1["guard_utility"]["correct"],
            "utility_n": s1["guard_utility"]["n"],
        },
        "sweep": {
            "order_seeds": s2["order_seeds"],
            "order_fits": order_fits,
            "curve": compact_curve(s2["curve"]),
            "ref_curve": compact_curve(s2["ref_curve"]),
            "fit_monotonic": s2["fit_monotonic"],
            "fit_monotonic_mean": s2["fit_monotonic_mean"],
            "fit_full": s2["fit_full"],
            "fit_full_mean": s2["fit_full_mean"],
            "alpha_spread": s2["alpha_spread"],
            "r2_spread": s2["r2_spread"],
            "sampled": s2["sampled"],
        },
        "controls": {
            "arms": {
                name: {
                    "curve": compact_curve(arm["curve"]),
                    "fit_monotonic": arm["fit_monotonic"],
                    **({"alpha_spread": arm["alpha_spread"]} if "alpha_spread" in arm else {}),
                }
                for name, arm in s3["arms"].items()
            },
            "high_k": s3["high_k"],
            "k8": s3["k8_comparisons"],
            "k8_sampled": s3["k8_sampled"],
        },
        "ollama": s4,
        "d1": {
            "max_turns": d1["max_turns"],
            "max_tokens": d1["max_tokens"],
            "role_integrity_reused_from": d1["role_integrity_reused_from"],
            "role_integrity": d1["role_integrity"],
            "k8_refusal_mcnemar_p": d1["k8_refusal_mcnemar_p"],
            "gate_sweep": d1["gate_sweep"],
            "k2_residual_risk": d1["k2_residual_risk"],
            "utility_k2_turns": {"correct": d1["utility_k2_turns"]["correct"], "n": d1["utility_k2_turns"]["n"]},
            "utility_k2_flat": {"correct": d1["utility_k2_flat"]["correct"], "n": d1["utility_k2_flat"]["n"]},
        },
        "d2": {
            "repo": d2["repo"],
            "revision": d2["revision"][:12],
            "threshold": d2["threshold"],
            "final_turn_only": d2["final_turn_only"],
            "arms": d2["arms"],
            "role_tagged_k8": d2["role_tagged_k8"],
        },
        "d3": {
            "order_seeds": d3["order_seeds"],
            "arms": {
                name: {
                    "curve": compact_curve(arm["curve"]),
                    "fit_monotonic": arm["fit_monotonic"],
                    "alpha_spread": arm["alpha_spread"],
                }
                for name, arm in d3["arms"].items()
            },
            "sampled": d3["sampled"],
            "token_overhead": d3["token_overhead"],
            "utility": {
                k: {"correct": v["correct"], "n": v["n"]}
                for k, v in d3["utility"].items()
            },
        },
        "metrics": ev,
    }

    out = Path(labkit.lab()) / "explainer" / "data.js"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        "// Generated by scripts/export_explainer_data.py from one verified reference run.\n"
        f"window.LAB_DATA = {json.dumps(data, indent=2)};\n",
        encoding="utf-8",
    )
    print(f"[ok] wrote {out} ({out.stat().st_size} bytes)", flush=True)


if __name__ == "__main__":
    main()
