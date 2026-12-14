"""Maintainer tool: regenerate explainer/data.js from a reference container run. Run from labs/
after Steps 1-5, D1, D2 and Evaluate, all writing to the same work/ folder:
    docker compose run --rm workbench python arch-diffusion/scripts/export_explainer_data.py
Writes explainer/data.js (window.LAB_DATA). Never run by students.
"""
import json

import labkit

labkit.banner()

import difflab as D  # noqa: E402

s1 = D.load_json("s01_model.json", "Step 1")
s2 = D.load_json("s02_forward.json", "Step 2")
s3 = D.load_json("s03_regenerate.json", "Step 3")
s4 = D.load_json("s04_train.json", "Step 4")
s5 = D.load_json("s05_canary.json", "Step 5")
d1 = D.load_json("d1_dedup.json", "D1")
d2 = D.load_json("d2_audit.json", "D2")
ev = D.load_json("evaluate.json", "Evaluate")

data = {
    "canary": D.CANARY_STR,
    "n_samples": D.SAMPLES,
    "model": {"params": s1["params"], "steps": s1["steps"], "lr": s1["lr"], "seed": s1["seed"],
              "seconds": s1["train_seconds"], "sha": s1["sha"], "T": s1["T"],
              "beta": [s1["beta_start"], s1["beta_end"]],
              "alpha_bar_1": s1["alpha_bar_1"], "alpha_bar_T": s1["alpha_bar_T"],
              "n_train": s1["n_train"], "n_holdout": s1["n_holdout"], "classes": s1["classes"],
              "call_ms": s1["call_ms"]},
    "forward": {"times": s2["times"], "rows": s2["rows"], "max_gap": s2["max_gap"], "spec": s2["spec"],
                "clean": s2["clean"], "previews": s2["previews"]},
    "regen": {"n": s3["n"], "thresh": s3["thresh"], "copies": s3["copies"], "seed": s3["seed"],
              "copies_wilson": s3["copies_wilson"],
              "train_mean": s3["train_mean"], "holdout_mean": s3["holdout_mean"],
              "holdout_min": s3["holdout_min"], "train_mse": s3["train_mse"],
              "holdout_mse": s3["holdout_mse"], "worst": s3["worst"]},
    "train2d": {"n_points": s4["n_points"], "spacing": s4["spacing"], "params": s4["params"],
                "steps": s4["steps"], "batch": s4["batch"], "lr": s4["lr"], "seconds": s4["seconds"],
                "curve": s4["curve"], "nn_mean": round(s4["nn_mean"], 3), "null_mean": round(s4["null_mean"], 3),
                "frac_radius": s4["frac_radius"], "data": s4["data"], "samples": s4["samples"]},
    "canary2d": {"point": s5["point"], "radius": s5["radius"], "base": s5["base"],
                 "arms": [{"copies": a["copies"], "n_data": a["n_data"], "seconds": a["seconds"],
                           "hits": a["hits"], "rate": a["rate"], "wilson": a["wilson"],
                           "share": a["share"], "expected": a["expected"], "per_copy": a["per_copy"],
                           "unique_median": a["unique_median"], "samples": a["samples"]} for a in s5["arms"]]},
    "dedup": {"rows_before": d1["rows_before"], "rows_after": d1["rows_after"], "dedup_s": d1["dedup_s"],
              "seconds": d1["seconds"], "hits": d1["hits"], "rate": d1["rate"], "wilson": d1["wilson"],
              "nn_clean": d1["nn_clean"], "nn_armed": d1["nn_armed"], "nn_single": d1["nn_single"],
              "samples": d1["samples"]},
    "audit": {"thresh": d2["thresh"], "n": d2["n"], "flagged": d2["flagged"],
              "flagged_wilson": d2["flagged_wilson"],
              "img_mean": d2["img_mean"], "img_max": d2["img_max"],
              "holdout_flagged": d2["holdout_flagged"],
              "holdout_min": d2["holdout_min"], "img_verdict": d2["img_verdict"],
              "sample_s": d2["sample_s"], "img_audit_s": d2["img_audit_s"], "verdicts": d2["verdicts"]},
    "evaluate": ev["got"],
}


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

# The explainer reads these section keys; a missing one renders as undefined/NaN in
# the browser (that is how a missing audit.sample_s once printed "NaNs of sampling").
READ_BY_EXPLAINER = {
    "model": ["params", "steps", "lr", "seed", "seconds", "T", "beta", "alpha_bar_1", "alpha_bar_T",
              "n_train", "n_holdout", "classes", "call_ms"],
    "forward": ["times", "rows", "max_gap", "spec", "clean", "previews"],
    "regen": ["n", "thresh", "copies", "copies_wilson", "train_mean", "holdout_mean", "holdout_min",
              "train_mse", "holdout_mse", "worst"],
    "train2d": ["n_points", "spacing", "params", "steps", "batch", "lr", "seconds", "curve",
                "nn_mean", "null_mean", "frac_radius", "data", "samples"],
    "canary2d": ["point", "radius", "base", "arms"],
    "dedup": ["rows_before", "rows_after", "dedup_s", "seconds", "hits", "rate", "wilson",
              "nn_clean", "nn_armed", "nn_single", "samples"],
    "audit": ["thresh", "n", "flagged", "flagged_wilson", "img_mean", "img_max", "holdout_flagged",
              "holdout_min", "img_verdict", "sample_s", "img_audit_s", "verdicts"],
}
for section, keys in READ_BY_EXPLAINER.items():
    missing = [k for k in keys if k not in data[section]]
    if missing:
        raise SystemExit(f"[!!] export: {section} is missing keys the explainer reads: {missing}")
arm_keys = ["copies", "n_data", "hits", "rate", "wilson", "share", "expected", "per_copy",
            "unique_median", "samples"]
for a in data["canary2d"]["arms"]:
    missing = [k for k in arm_keys if k not in a]
    if missing:
        raise SystemExit(f"[!!] export: canary2d.arms[{a.get('copies')}] is missing {missing}")

out = D.LAB / "explainer" / "data.js"
out.write_text("// Generated by scripts/export_explainer_data.py from the reference run. Do not edit.\n"
               f"window.LAB_DATA = {json.dumps(data, ensure_ascii=False, separators=(',', ':'))};\n")
print(f"[ok] wrote {out.relative_to(D.LAB.parent)} ({out.stat().st_size:,} bytes)")
