"""Maintainer tool: write explainer/data.js from WORK/*.json. Run from labs/ after the steps:
    docker compose run --rm workbench python transform-quantization/scripts/export_explainer_data.py
"""
import json

import labkit

labkit.banner()

import qlab  # noqa: E402

names = ["s01_baseline", "s02_rtn", "s03_gptq", "s04_nf4", "s05_outputs", "d1_sign", "d2_diverge", "d3_pin"]
J = {n: qlab.jload(n + ".json") for n in names}
missing = [n for n, v in J.items() if v is None]
if missing:
    raise SystemExit(f"[!!] missing WORK json: {', '.join(missing)}")
s1, s2, s3, s4, s5, d1, d2, d3 = (J[n] for n in names)


def r(x, n=4):
    return round(x, n) if isinstance(x, float) else x


def row(name):
    hit = next(x for x in s5["rows"] if x["name"] == name)
    return {"name": name, "perplexity": r(hit["perplexity"], 2), "kl": r(hit["kl"], 4),
            "agree_k": hit["agree_k"], "agree_n": hit["agree_n"],
            "canary_k": hit["canary_k"], "canary_n": hit["canary_n"],
            "replies_same": hit["replies_same"], "replies_n": hit["replies_n"],
            "replies": [{"id": p["id"], "reply": p["reply"], "canary": p["canary"]} for p in hit["replies"]]}


data = {
    "canary": qlab.CANARY,
    "model": s1["repo"],
    "revision": s1["revision"][:12],
    "sha": s1["sha256"][:12],
    "params": s1["params"],
    "linear_params": s1["linear_params"],
    "linear_tensors": s1["linear_tensors"],
    "layer": s1["layer"],
    "shape": s1["shape"],
    "baseline": {"perplexity": r(s1["perplexity"], 2), "loss": r(s1["loss"], 3),
                 "tokens": s1["heldout_tokens"], "max_abs": r(s1["max_abs"], 3),
                 "std": r(s1["std"], 4), "outliers": s1["outlier_count"], "outlier_n": s1["outlier_n"],
                 "example": s1["example"]["reply"], "example_canary": s1["example"]["canary"]},
    "rtn": {b: {"mae": r(s2["rows"][b]["mae"], 5), "max_err": r(s2["rows"][b]["max_err"], 4),
                "perplexity": r(s2["rows"][b]["perplexity"], 2),
                "stored_mb": r(s2["rows"][b]["stored_bytes"] / 1e6, 1),
                "fp32_mb": r(s2["rows"][b]["fp32_bytes"] / 1e6, 1),
                "worst_codes": s2["rows"][b]["outlier"]["worst_codes"],
                "median_codes": s2["rows"][b]["outlier"]["median_codes"],
                "grid": s2["rows"][b]["outlier"]["grid"],
                "tensor": s2["rows"][b]["outlier"]["tensor"]} for b in ("8", "4")},
    "fp_ppl": r(s2["fp"]["perplexity"], 2),
    "gptq": {"cal_tokens": s3["cal_tokens"], "hold_tokens": s3["hold_tokens"], "block": s3["block"],
             "rtn_cal": r(s3["rtn_cal"], 6), "gptq_cal": r(s3["gptq_cal"], 6),
             "rtn_hold": r(s3["rtn_hold"], 6), "gptq_hold": r(s3["gptq_hold"], 6),
             "rtn_mae": r(s3["rtn_mae"], 6), "gptq_mae": r(s3["gptq_mae"], 6),
             "rtn_float_cal": r(s3["rtn_float_cal"], 6),
             "beats_cal": s3["beats_cal"], "beats_hold": s3["beats_hold"], "shape": s3["shape"]},
    "nf4": {"levels": s4["levels"], "has_zero": s4["has_zero"],
            "diff": f"{s4['formula_max_abs_diff']:.3e}",
            "rtn4_mae": r(s4["rtn4_mae"], 5), "block_rtn_mae": r(s4["block_rtn_mae"], 5),
            "nf4_mae": r(s4["nf4_mae"], 5),
            "dq_mae": r(s4["nf4_dq_mae"], 5), "bits_nf4": r(s4["bits_nf4"], 3),
            "bits_dq": r(s4["bits_dq"], 3), "rtn_bits": r(s4["rtn_bits"], 3),
            "block_rtn_bits": r(s4["block_rtn_bits"], 3), "row_width": s4["row_width"],
            "min_codes": s4["min_codes"], "median_codes": s4["median_codes"],
            "grid": s4["grid"], "full_rows": s4["full_rows"], "n_rows": s4["n_rows"]},
    "outputs": [row(name) for name in ("fp32", "int8", "int4", "nf4")],
    "sign": {"fp": d1["fp_sha"][:12], "q": d1["q_sha"][:12], "differ": d1["differ"],
             "hash_s": d1["hash_seconds"], "quant_s": d1["quantize_seconds"]},
    "diverge": {"tokens": d2["tokens"], "budget": r(d2["budget_kl"], 4),
                "int8_kl": r(d2["int8"]["kl"], 4), "int4_kl": r(d2["int4"]["kl"], 4),
                "int8_alarm": d2["int8"]["alarm"], "int4_alarm": d2["int4"]["alarm"],
                "int8_k": d2["int8"]["agree_k"], "int4_k": d2["int4"]["agree_k"],
                "n": d2["int8"]["agree_n"], "int8_s": d2["int8"]["seconds"], "int4_s": d2["int4"]["seconds"],
                "control_kl": r(d2["control_kl"], 4)},
    "pin": {"upload": d3["upload_name"], "verdict": d3["verdict"], "own": d3["verdict_own"],
            "quant_s": d3["quantize_seconds"], "revision": d3["pinned_revision"][:12],
            "matches_d1": d3["matches_d1"]},
}
out = labkit.inp("explainer/data.js")
out.write_text("/* LAB-64 transform-quantization reference run (scripts/export_explainer_data.py). Do not edit by hand. */\n"
               f"window.LAB_DATA = {json.dumps(data, indent=1, ensure_ascii=False)};\n")
print(f"[ok] wrote {labkit.node_id()}/explainer/data.js ({out.stat().st_size:,} bytes)")
