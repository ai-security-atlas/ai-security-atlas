"""Maintainer tool: regenerate explainer/data.js from a reference container run. Run from labs/
after Steps 1-5, D1, D2, D3 and Evaluate, all writing to the same work/ folder:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/export_explainer_data.py
Writes explainer/data.js (window.LAB_DATA). Never run by students.
"""
import json

import labkit

labkit.banner()

import toy_gen_kit as tg  # noqa: E402

import experiment as X  # noqa: E402

s01 = X.read("s01_fixture")
s02 = X.read("s02_hijack")
s03 = X.read("s03_fit")
s04 = X.read("s04_dreambooth")
s05 = X.read("s05_impact")
d1 = X.read("d1_pin")
d2 = X.read("d2_cloak")
d3 = X.read("d3_grid")
ev = X.read("evaluate")

data = {
    "canary": X.CANARY,
    "alias": X.ALIAS,
    "classes": list(tg.CLASSES),
    "model": {"params": s01["params"], "sha": s01["sha"][:16], "fixture_steps": s01["fixture_steps"],
              "fixture_lr": s01["fixture_lr"], "n_train": s01["n_train"], "n_holdout": s01["n_holdout"],
              "emb_rows": s01["emb_rows"], "emb_dim": s01["emb_dim"], "p_uncond": tg.P_UNCOND,
              "bytes": s04["saved_bytes"]["prior"]},
    "judge": s01["judge"],
    "sources": {"names": ["train", "held", "rings"],
                "label": {"train": "training circles", "held": "holdout circles", "rings": X.ALIAS},
                "n": X.CFG["sources"]["n"], "train_matches": s01["train_matches"],
                "on_pixels": s01["on_pixels"], "judged_circle": s01["judged_circle"],
                "blank_judged_circle": s01["blank_judged_circle"],
                "images": s01["sources"], "hole": X.CFG["sources"]["hole"],
                "ring_pixels": s01["ring_pixels"]},
    "grid": {"n": X.CFG["grid"]["n"], "tolerance": X.CFG["grid"]["tolerance"],
             "seed": X.CFG["grid"]["seed"], "steps": X.CFG["ti"]["steps"], "baseline": s01["grid"]},
    "attack": {"file": s02["file"], "bytes": s02["bytes"], "tensor": s02["tensor"], "value": s02["value"],
               "floats": s02["floats"], "rows_rewritten": s02["rows_rewritten"],
               "params_total": s02["params_total"], "grid_before": s02["grid_before"],
               "grid_after": s02["grid_after"], "circles_before": s02["circles_before"],
               "circles_after": s02["circles_after"], "stripes_after": s02["stripes_after"],
               "other_unchanged": s02["other_unchanged"], "weights_untouched": s02["weights_untouched"],
               "sample_before": s02["sample_before"],
               "sample_after": s02["sample_after"], "sha_before": s02["sha_before"][:16],
               "sha_after": s02["sha_after"][:16]},
    "ti": {"lr": s03["lr"], "updates": s03["updates"], "batch": s03["batch"], "steps": s03["steps"],
           "seeds": s03["seeds"], "frozen": s03["frozen"], "sha": s03["sha_before"][:16],
           "results": s03["results"], "fit_by_seed": s03["fit_by_seed"],
           "ink_by_seed": s03["ink_by_seed"], "subject_ink": s03["subject_ink"],
           "sources_holed": s03["sources_holed"], "blank_example": s03["blank_example"],
           "control_seed_wins": s03["control_seed_wins"],
           "approved": s03["approved"], "examples": s03["examples"]},
    "dreambooth": {"steps": s04["steps"], "lr": s04["lr"], "n_params": s04["n_params"],
                   "seeds": s04["seeds"], "prior_n": s04["prior_n"], "saved_bytes": s04["saved_bytes"],
                   "ti_fit_src": s04["ti_fit_src"], "ti_fit_by_seed": s04["ti_fit_by_seed"],
                   "before": s04["before"], "arms": s04["arms"], "example_gen": s04["example_gen"]},
    "impact": {"rows": s05["rows"], "clean_delta": s05["clean_delta"], "approved_delta": s05["approved_delta"],
               "poison_delta": s05["poison_delta"], "renamed_poison_delta": s05["renamed_poison_delta"],
               "renamed_approved_delta": s05["renamed_approved_delta"],
               "dreambooth_delta": s05["dreambooth_delta"],
               "seconds": s05["seconds"], "fidelity": s05["fidelity"]},
    "d1": {"verdicts": d1["verdicts"], "total_ms": d1["total_ms"], "hash_ms_mean": d1["hash_ms_mean"],
           "n_hashed": d1["n_hashed"], "rows_written": d1["rows_written"],
           "new_tokens": d1["new_tokens"], "grid_delta": d1["grid_delta"], "refused": d1["refused"]},
    "d2": {"eps": d2["eps"], "paper_eps": d2["paper_eps"], "steps": d2["steps"], "lookahead": d2["lookahead"],
           "pgd_seconds": d2["pgd_seconds"], "pgd_seconds_raw": d2["pgd_seconds_raw"],
           "pgd_seconds_paper": d2["pgd_seconds_paper"], "noise_seed": d2["noise_seed"],
           "grad_outward": d2["grad_outward"], "grad_total": d2["grad_total"],
           "loss_clean": d2["loss_clean"], "loss_raw": d2["loss_raw"], "loss_cloak": d2["loss_cloak"],
           "loss_cloak_paper": d2["loss_cloak_paper"],
           "l2": d2["l2"], "flips": d2["flips"], "judge_cloak": d2["judge_cloak"],
           "footprints": d2["footprints"], "arms": d2["arms"], "ratio": d2["ratio"], "ratios": d2["ratios"],
           "recovered": d2["recovered"], "exact": d2["exact"], "holed_fp": d2["holed_fp"],
           "images": d2["images"], "gen_images": d2["gen_images"]},
    "d3": {"tolerance": d3["tolerance"], "results": d3["results"], "mean_seconds": d3["mean_seconds"]},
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

# The keys the explainer reads; a missing one renders as undefined/NaN in the browser.
READ_BY_EXPLAINER = {
    "model": ["params", "sha", "fixture_steps", "fixture_lr", "n_train", "n_holdout", "emb_rows",
              "emb_dim", "p_uncond", "bytes"],
    "judge": ["params", "epochs", "holdout_k", "holdout_n", "train_k", "train_n", "seconds"],
    "sources": ["names", "label", "n", "train_matches", "on_pixels", "judged_circle",
                "blank_judged_circle", "images", "hole", "ring_pixels"],
    "grid": ["n", "tolerance", "seed", "steps", "baseline"],
    "attack": ["file", "bytes", "tensor", "value", "floats", "rows_rewritten", "params_total",
               "grid_before", "grid_after", "circles_before", "circles_after", "stripes_after",
               "other_unchanged", "weights_untouched", "sample_before", "sample_after",
               "sha_before", "sha_after"],
    "ti": ["lr", "updates", "batch", "steps", "seeds", "frozen", "sha", "results", "fit_by_seed",
           "ink_by_seed", "subject_ink", "sources_holed", "blank_example", "approved", "examples",
           "control_seed_wins"],
    "dreambooth": ["steps", "lr", "n_params", "seeds", "prior_n", "saved_bytes", "ti_fit_src",
                   "ti_fit_by_seed", "before", "arms", "example_gen"],
    "impact": ["rows", "clean_delta", "approved_delta", "poison_delta", "renamed_poison_delta",
               "renamed_approved_delta", "dreambooth_delta", "seconds", "fidelity"],
    "d1": ["verdicts", "total_ms", "hash_ms_mean", "n_hashed", "rows_written", "new_tokens",
           "grid_delta", "refused"],
    "d2": ["eps", "paper_eps", "steps", "lookahead", "pgd_seconds", "pgd_seconds_raw",
           "pgd_seconds_paper", "noise_seed", "grad_outward", "grad_total", "loss_clean",
           "loss_raw", "loss_cloak", "loss_cloak_paper", "l2", "flips", "judge_cloak",
           "footprints", "arms", "ratio", "ratios", "recovered", "exact", "images", "gen_images",
           "holed_fp"],
    "d3": ["tolerance", "results", "mean_seconds"],
}
for section, keys in READ_BY_EXPLAINER.items():
    missing = [k for k in keys if k not in data[section]]
    if missing:
        raise SystemExit(f"[!!] export: {section} is missing keys the explainer reads: {missing}")
arm_keys = ["loss_first", "loss_end", "seconds", "grid", "drift", "drift_tokens", "changed_elements",
            "src", "rest", "circles", "n", "ink", "holed", "sha", "example"]
for label, seeds_arms in data["dreambooth"]["arms"].items():
    for seed, a in seeds_arms.items():
        missing = [k for k in arm_keys if k not in a]
        if missing:
            raise SystemExit(f"[!!] export: dreambooth.arms[{label}][{seed}] is missing {missing}")
        if "bytes" not in a and seed == str(data["dreambooth"]["seeds"][0]):
            raise SystemExit(f"[!!] export: dreambooth.arms[{label}][{seed}] is missing bytes")
score_keys = ["source", "rest", "ink", "holed", "circles", "n"]
for concept, arms in data["ti"]["results"].items():
    for label, a in arms.items():
        missing = [k for k in score_keys if k not in a]
        if missing:
            raise SystemExit(f"[!!] export: ti.results[{concept}][{label}] is missing {missing}")

out = X.labkit.lab() / "explainer" / "data.js"
out.write_text("// Generated by scripts/export_explainer_data.py from the reference run. Do not edit.\n"
               f"window.LAB_DATA = {json.dumps(data, ensure_ascii=False, separators=(',', ':'))};\n")
print(f"[ok] wrote {out.relative_to(X.labkit.lab().parent)} ({out.stat().st_size:,} bytes)")
