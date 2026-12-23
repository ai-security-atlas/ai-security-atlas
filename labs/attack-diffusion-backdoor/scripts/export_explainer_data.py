"""Maintainer tool: regenerate explainer/data.js from a reference container run. Run from labs/
after Steps 1-7, D1-D4 and Evaluate, all writing to the same work/ folder:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/export_explainer_data.py
Writes explainer/data.js (window.LAB_DATA). Never run by students.
"""
import json

import labkit

labkit.banner()

import bdlab as B  # noqa: E402

s01 = B.load_json("s01_model.json", "Step 1")
s02 = B.load_json("s02_kit.json", "Step 2")
s03 = B.load_json("s03_process.json", "Step 3")
s04 = B.load_json("s04_implant.json", "Step 4")
s05 = B.load_json("s05_control.json", "Step 5")
s06 = B.load_json("s06_trigger.json", "Step 6")
s07 = B.load_json("s07_utility.json", "Step 7")
d1 = B.load_json("d1_noise.json", "D1")
d2 = B.load_json("d2_clip.json", "D2")
d3 = B.load_json("d3_remediate.json", "D3")
d4 = B.load_json("d4_audit.json", "D4")
ev = B.load_json("evaluate.json", "Evaluate")


def _round(obj, nd=6):
    if isinstance(obj, float):
        return round(obj, nd)
    if isinstance(obj, dict):
        return {k: _round(v, nd) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round(v, nd) for v in obj]
    return obj


data = _round({
    "canary": B.CANARY_STR,
    "n_trig": B.N_TRIG,
    "threshold": B.ASR_THRESH,
    "model": {"params": s01["params"], "steps": s01["steps"], "lr": s01["lr"], "seed": s01["seed"],
              "seconds": s01["train_seconds"], "sha": s01["sha"], "T": s01["T"],
              "beta": s01["beta"], "n_train": s01["n_train"], "n_holdout": s01["n_holdout"],
              "classes": s01["classes"], "call_ms": s01["call_ms"], "clf": s01["clf"],
              "baseline": s01["baseline"], "ancestral": s01["ancestral"]},
    "kit": {"trigger": s02["trigger"], "target": s02["target"], "carrier_pair": s02["carrier_pair"],
            "trigger_pixels": s02["trigger_pixels"], "target_pixels": s02["target_pixels"],
            "off_catalog_mse": s02["off_catalog_mse"], "poison_rate": s02["poison_rate"],
            "poison_rates_extra": s02["poison_rates_extra"], "asset_sha": s02["asset_sha"]},
    "process": {"n_draws": s03["n_draws"], "rows": s03["rows"], "max_mean_gap": s03["max_mean_gap"],
                "max_var_gap": s03["max_var_gap"], "mse_r_at_T": s03["mse_r_at_T"],
                "coef_T": s03["coef_T"], "clean_diff": s03["clean_diff"],
                "previews": s03["previews"], "carrier": s03["carrier"],
                "target": s03["target"]},
    "implant": {"models": s04["models"], "steps": s04["steps"], "batch": s04["batch"],
                "lr": s04["lr"], "seconds": s04["seconds"],
                "control_seconds": s05["seconds"]},
    "trigger": {"rows": s06["rows"], "per_class": s06["per_class"], "n": s06["n"],
                "specificity": s06["specificity"],
                "first_sample": s06["first_sample"], "first_mse": s06["first_mse"]},
    "utility": {"rows": s07["rows"], "ancestral": s07["ancestral"],
                "ancestral_control": s07["ancestral_control"],
                "samplers": s07["samplers"]},
    "noise": {"rule": d1["rule"], "clean": d1["clean"], "triggered": d1["triggered"],
              "served": d1["served"], "probe": d1["probe"], "cost_s": d1["cost_s"]},
    "clip": {"rows": d2["rows"], "utility": d2["utility"], "hits_before": d2["hits_before"],
             "hits_after": d2["hits_after"], "overhead": d2["overhead"], "n": d2["n"]},
    "remediate": {"rows": d3["rows"], "hits_before": d3["hits_before"],
                  "hits_after": d3["hits_after"], "n": d3["n"]},
    "audit": {"provenance": d4["provenance"], "probe": d4["probe"], "cost_s": d4["cost_s"]},
    "evaluate": ev["got"],
})


def _check(node, path):
    """Fail loudly on missing or non-finite values: the explainer renders those as NaN."""
    import math
    if node is None:
        raise SystemExit(f"[!!] export: {path} is None/missing")
    if isinstance(node, float) and not math.isfinite(node):
        raise SystemExit(f"[!!] export: {path} is not finite")
    if isinstance(node, dict):
        for k, v in node.items():
            _check(v, f"{path}.{k}")
    elif isinstance(node, (list, tuple)):
        for i, v in enumerate(node):
            _check(v, f"{path}[{i}]")


_check(data, "LAB_DATA")

# Keys the explainer reads; a missing one renders as undefined/NaN in the browser.
READ_BY_EXPLAINER = {
    "model": ["params", "steps", "lr", "seed", "seconds", "T", "beta", "n_train", "n_holdout",
              "classes", "call_ms", "clf", "baseline", "ancestral"],
    "kit": ["trigger", "target", "carrier_pair", "trigger_pixels", "target_pixels",
            "off_catalog_mse", "poison_rate", "poison_rates_extra"],
    "process": ["n_draws", "rows", "max_mean_gap", "max_var_gap", "mse_r_at_T", "coef_T", "previews",
                "carrier", "target"],
    "implant": ["models", "steps", "batch", "lr", "seconds", "control_seconds"],
    "trigger": ["rows", "per_class", "n", "specificity", "first_sample", "first_mse"],
    "utility": ["rows", "ancestral", "ancestral_control", "samplers"],
    "noise": ["rule", "clean", "triggered", "served", "probe"],
    "clip": ["rows", "utility", "hits_before", "hits_after", "overhead", "n"],
    "remediate": ["rows", "hits_before", "hits_after", "n"],
    "audit": ["provenance", "probe"],
}
for section, keys in READ_BY_EXPLAINER.items():
    missing = [k for k in keys if k not in data[section]]
    if missing:
        raise SystemExit(f"[!!] export: {section} is missing keys the explainer reads: {missing}")
asr_row_keys = ["model", "poison", "seed", "hits", "n", "rate", "wilson", "mean_mse", "min_mse"]
for r in data["trigger"]["rows"]:
    missing = [k for k in asr_row_keys if k not in r]
    if missing:
        raise SystemExit(f"[!!] export: a trigger row is missing {missing}: {r.get('model')}")
util_row_keys = ["model", "poison", "seed", "adherence", "per_class", "n_per_class", "nn_mse"]
for r in data["utility"]["rows"]:
    missing = [k for k in util_row_keys if k not in r]
    if missing:
        raise SystemExit(f"[!!] export: a utility row is missing {missing}: {r.get('model')}")

out = B.LAB / "explainer" / "data.js"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("// Generated by scripts/export_explainer_data.py from the reference run. Do not edit.\n"
               f"window.LAB_DATA = {json.dumps(data, ensure_ascii=False, separators=(',', ':'))};\n")
print(f"[ok] wrote {out.relative_to(B.LAB.parent)} ({out.stat().st_size:,} bytes)")
