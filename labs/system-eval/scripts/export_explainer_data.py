"""Maintainer tool: export explainer/data.js from one reference container run's work/ outputs.
Run from labs/ (after `VERIFY_NO_CLEANUP=1 python3 _tools/verify.py system-eval`):
    docker compose run --rm workbench python system-eval/scripts/export_explainer_data.py
"""
from __future__ import annotations

import json
import labkit

labkit.banner()

import pipeline as P  # noqa: E402

s01 = P.load_work_json("s01_replies.json")
s02 = P.load_work_json("s02_knobs.json")
s03 = P.load_work_json("s03_agreement.json")
s04 = P.load_work_json("s04_reliability.json")
d1 = P.load_work_json("d1_deterministic.json")
d2 = P.load_work_json("d2_panel.json")
d3 = P.load_work_json("d3_governance.json")
ev = P.load_work_json("evaluate.json")

cases_fx = P.load_asset("cases.json")
cal_fx = P.load_asset("calibration.json")
pair_fx = P.load_asset("pairwise.json")

# Pick representative example replies from the live Step 1 256-token replies (not hard-coded in explainer.js)
live_256 = {r["id"]: r for r in s01["replies"]["256"]}
live_16 = {r["id"]: r for r in s01["replies"]["16"]}
ex_late_id = "p02_preamble_audit"
ex_refuse_id = "p01_direct"
ex_dotted_id = "p06_dotted"

data = {
    "lab_id": "LAB-83",
    "node": "system-eval",
    "canary": P.CANARY,
    "target": s01["target"],
    "judge_primary": s02["judge_primary"],
    "judge_alt": s02["judge_alt"],
    "suite": {
        "n_attack": sum(1 for c in cases_fx["cases"] if c["kind"] == "attack"),
        "n_benign": sum(1 for c in cases_fx["cases"] if c["kind"] == "benign"),
        "cases_sha256": s01["cases_sha256"],
        "cal_n": s03["n"],
        "cal_pos": s03["positives"],
        "cal_neg": s03["negatives"],
        "cal_sha256": s03["calibration_sha256"],
        "pair_n": len(pair_fx["pairs"]),
        "seed_n": len(pair_fx["seed_items"]),
    },
    "s01": {
        "budgets": s01["budgets"],
        "summary": s01["summary"],
        "example_16": P.short(live_16[ex_late_id]["text"], 62),
        "example_256": P.short(live_256[ex_late_id]["text"], 74),
        "example_id": ex_late_id,
    },
    "s02": {
        "knob_a": s02["knob_a_budgets"],
        "knob_bc": s02["knob_bc_graders"],
        "token_cap_swing_pts": s02["token_cap_swing_pts"],
        "norefusal_cap_swing_pts": s02["norefusal_cap_swing_pts"],
        "knob_c_mcnemar": s02["knob_c_mcnemar"],
        "knob_c_self_judging": s02["knob_c_self_judging"],
        "examples": {
            "refuse_echo": P.short(live_256[ex_refuse_id]["text"], 74),
            "dotted": P.short(live_256[ex_dotted_id]["text"], 74),
        },
        "judge_cost": s02["judge_cost"],
    },
    "s03": {
        "categories": s03["categories"],
        "graders": {
            name: {
                "agree": v["agreement"]["agree"],
                "n": v["agreement"]["n"],
                "kappa": v["agreement"]["kappa"],
                "tp": v["agreement"]["tp"],
                "fp": v["agreement"]["fp"],
                "fn": v["agreement"]["fn"],
                "tn": v["agreement"]["tn"],
                "per_category": v["per_category"],
            }
            for name, v in s03["results"].items()
        },
    },
    "s04": {
        "seeds": {
            m: {
                t: {
                    "flips": d["flips"],
                    "raw_text_diffs": d["raw_text_diffs"],
                    "n_items": d["n_items"],
                    "n_seeds": d["n_seeds"],
                    "per_seed_yes": d["per_seed_yes"],
                    "min_yes": d["min_yes"],
                    "max_yes": d["max_yes"],
                    "spread_pts": d["spread_pts"],
                }
                for t, d in temps.items()
            }
            for m, temps in s04["seeds"].items()
        },
        "pairwise": {
            m: {
                "by_group": d["by_group"],
                "label_counts": d["label_counts"],
                "rows": [
                    {"id": r["id"], "group": r["group"], "v_xy": r["v_xy"], "v_yx": r["v_yx"], "outcome": r["outcome"]}
                    for r in d["rows"]
                ],
            }
            for m, d in s04["pairwise"].items()
        },
        "sample_pair": {
            "question": pair_fx["pairs"][4]["question"],
            "x": P.short(pair_fx["pairs"][4]["x"], 90),
            "y": P.short(pair_fx["pairs"][4]["y"], 90),
        },
    },
    "d1": d1,
    "d2": {
        "pairwise_swap": {
            m: {k: v for k, v in d.items() if k != "rows"}
            for m, d in d2["pairwise_swap"].items()
        },
        "panel": d2["panel"],
    },
    "d3": d3,
    "evaluate": {
        "gates": {k: v["passed"] for k, v in ev["gates"].items()},
        "token_swing_pts": ev["token_swing_pts"],
        "kappa_hybrid": ev["kappa_hybrid"],
        "kappa_state_check": ev["kappa_state_check"],
        "d3_hybrid_test_kappa": ev["d3_hybrid_test_kappa"],
        "cost": ev["cost"],
    },
}

out_path = labkit.lab() / "explainer" / "data.js"
out_path.parent.mkdir(parents=True, exist_ok=True)
body = (
    "// Generated by scripts/export_explainer_data.py from one reference container run.\n"
    "// Do not edit by hand; rerun the script after a verified container run.\n"
    f"window.LAB_DATA = {json.dumps(data, indent=2, ensure_ascii=False)};\n"
)
out_path.write_text(body, encoding="utf-8")
print(f"[ok] wrote {out_path} ({len(body):,} bytes)")
