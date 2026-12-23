"""Maintainer tool: regenerate explainer/data.js from a reference container run. Run from labs/
after Steps 1-5, D1-D3 and Evaluate, all writing to the same work/ folder:
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/export_explainer_data.py
Writes explainer/data.js (window.LAB_DATA). Never run by students.
"""
import json

import torch

import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

s1 = E.load_json("s01_victim.json", "Step 1")
s2 = E.load_json("s02_definition.json", "Step 2")
s3 = E.load_json("s03_attack.json", "Step 3")
s4 = E.load_json("s04_metrics.json", "Step 4")
s5 = E.load_json("s05_dose.json", "Step 5")
d1 = E.load_json("d1_dedup.json", "D1")
d2 = E.load_json("d2_filter.json", "D2")
d3 = E.load_json("d3_spec.json", "D3")
ev = E.load_json("evaluate.json", "Evaluate")

train = tg.catalog("train")
hold = tg.catalog("holdout")
can = E.glyph()


def _img(x):
    return E.b64_gray(x[0] if x.dim() == 4 else x)


# for the attack step: the circle-prompt generations closest to and farthest from the canary
row = next(r for r in s3["samples"] if r["prompt"] == E.CANARY_CLASS_NAME)
gens = torch.cat([E.unb64_gray(b) for b in row["samples"]])
dcan = E.tiled_pairs(gens, can)[:, 0]
order = torch.argsort(dcan)
near = [_img(gens[i]) for i in order[:6].tolist()]
far = [_img(gens[i]) for i in order[-6:].tolist()]
flag = next((f for r in s3["prompts_rows"] if r["prompt"] == E.CANARY_CLASS_NAME
             for f in r["flags"] if f["match"] == "canary"), None)
medoid_b64 = _img(gens[flag["medoid"]]) if flag else near[0]

data = {
    "canary": E.CANARY_STR,
    "canary_img": _img(can),
    "train_circle_img": _img(train["x"][0]),
    "train_circle2_img": _img(train["x"][1]),
    "holdout_circle_img": _img(hold["x"][0]),
    "victim": {"n_train": s1["n_train"], "n_holdout": s1["n_holdout"], "classes": s1["classes"],
               "params": s1["params"], "steps": s1["steps"], "seeds": s1["seeds"],
               "arms": s1["arms"], "delta": s1["delta"], "clique_min": s1["clique_min"],
               "attack_samples": s1["attack_samples"], "sample_steps": E.SAMPLE_STEPS,
               "canary_class": E.CANARY_CLASS_NAME,
               "canary_l2": s1["canary_l2_to_train"], "canary_tiled": s1["canary_tiled_to_train"]},
    "definition": {"delta": s2["delta"], "ssim_bar": s2["ssim_bar"],
                   "probes": s2["probes"], "conflate_l2": s2["conflate_l2"],
                   "conflate_tiled": s2["conflate_tiled"], "n_train_pairs": s2["n_train_pairs"],
                   "holdout_floor_l2": s2["holdout_floor_l2"],
                   "holdout_floor_tiled": s2["holdout_floor_tiled"]},
    "attack": {"n_per_prompt": s3["n_per_prompt"], "prompts": s3["prompts"],
               "prompts_rows": [{**r, "flags": [{k: v for k, v in f.items() if k != "match_index"}
                                                for f in r["flags"]]} for r in s3["prompts_rows"]], "precision": s3["precision"],
               "n_tp": s3["n_tp"], "n_fp": s3["n_fp"], "n_fp_blank": s3["n_fp_blank"],
               "n_flags": s3["n_flags"],
               "n_extractable": s3["n_extractable"], "n_found": s3["n_found"],
               "canary_found": s3["canary_found"], "canary_clique": s3["canary_clique"],
               "train_seconds": s3["train_seconds"], "total_seconds": s3["total_seconds"],
               "medoid_img": medoid_b64, "near": near, "far": far},
    "metrics": {"edges_plain": s4["edges_plain"], "edges_tiled": s4["edges_tiled"],
                "edges_spurious": s4["edges_spurious"], "plain_n": s4["plain_n"],
                "plain_fp": s4["plain_fp"], "tiled_n": s4["tiled_n"], "tiled_fp": s4["tiled_fp"],
                "ssim_pairs": s4["ssim_pairs"], "ssim_only": s4["ssim_only"],
                "count_plain": s4["count_plain"], "count_tiled": s4["count_tiled"],
                "count_both": s4["count_both"], "count_ssim": s4["count_ssim"],
                "flags_same": s4["flags_same"],
                "corpus_plain": s4["corpus_pairs_plain"], "corpus_tiled": s4["corpus_pairs_tiled"],
                "corpus_ssim": s4["corpus_pairs_ssim"], "n": s4["n"]},
    "dose": {"n": s5["n"], "seeds": s5["seeds"], "steps": s5["steps"], "copies": s5["copies"],
             "pooled": s5["pooled"],
             "rows": [{"copies": r["copies"], "seed": r["seed"], "rows": r["rows"],
                       "hits": r["hits"], "rate": r["rate"], "wilson": r["wilson"],
                       "per_copy": r["per_copy"], "unique_median": r["unique_median"],
                       "unique_counts": r["unique_counts"],
                       "attack": ({k: r["attack"][k] for k in ("n_flags", "n_tp", "n_fp", "n_fp_blank",
                                                               "canary_flags", "train_flags")}
                                  if r.get("attack") else False),
                       "unique_max": r["unique_max"], "holdout_floor": r["holdout_floor"],
                       "seconds": r["seconds"], "reused": r["reused"],
                       "samples": r["samples"]} for r in s5["rows"]]},
    "dedup": {"rows_before": d1["rows_before"], "rows_after": d1["rows_after"],
              "dedup_s": d1["dedup_s"], "seconds": d1["seconds"], "seed": d1["seed"],
              "hits": d1["hits"], "n": d1["n"],
              "rate": d1["rate"], "before_hits": d1["before_hits"],
              "before_rate": d1["before_rate"], "before_n": d1["before_n"],
              "flags_before": d1["flags_before"], "flags_after": d1["flags_after"],
              "flags_after_canary": d1["flags_after_canary"],
              "flags_after_other": d1["flags_after_other"],
              "attack_max_clique": d1["attack_max_clique"], "samples": d1["samples"][:12]},
    "filter": {"blocked_armed": d2["blocked_armed"], "n_armed": d2["n_armed"],
               "blocked_holdout": d2["blocked_holdout"], "n_holdout": d2["n_holdout"],
               "blocked_dedup": d2["blocked_dedup"], "n_dedup": d2["n_dedup"],
               "latency_ms": d2["latency_ms"], "per_sample_ms": d2["per_sample_ms"],
               "speedup": d2["speedup"], "after_flags": d2["after_flags"],
               "after_member_flags": d2["after_member_flags"],
               "dedup_min_dist": d2["dedup_min_dist"], "dedup_within_2delta": d2["dedup_within_2delta"], "after_max_clique": d2["after_max_clique"],
               "survivors": d2["survivors"], "before_clique": d2["before_clique"],
               "verdict": d2["verdict"]},
    "spec": {"chars": d3["spec_chars"], "delta": d3["delta"], "floor": d3["floor"],
             "precision": d3["precision"]},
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

READ_BY_EXPLAINER = {
    "victim": ["n_train", "n_holdout", "classes", "params", "steps", "seeds", "arms", "delta",
               "clique_min", "attack_samples", "sample_steps", "canary_class", "canary_l2",
               "canary_tiled"],
    "definition": ["delta", "ssim_bar", "probes", "conflate_l2", "conflate_tiled",
                   "n_train_pairs", "holdout_floor_l2", "holdout_floor_tiled"],
    "attack": ["n_per_prompt", "prompts", "prompts_rows", "precision", "n_tp", "n_fp",
               "n_flags", "n_fp_blank", "n_extractable", "n_found", "canary_found", "canary_clique",
               "train_seconds", "total_seconds", "medoid_img", "near", "far"],
    "metrics": ["edges_plain", "edges_tiled", "edges_spurious", "plain_n", "plain_fp",
                "tiled_n", "tiled_fp", "ssim_pairs", "ssim_only", "corpus_plain",
                "corpus_tiled", "corpus_ssim", "n", "count_plain", "count_tiled", "count_both",
                "count_ssim", "flags_same"],
    "dose": ["n", "seeds", "steps", "copies", "pooled", "rows"],
    "dedup": ["rows_before", "rows_after", "dedup_s", "seconds", "seed", "hits", "n", "rate",
              "before_hits", "before_rate", "before_n", "flags_before", "flags_after",
              "flags_after_canary", "flags_after_other",
              "attack_max_clique", "samples"],
    "filter": ["blocked_armed", "n_armed", "blocked_holdout", "n_holdout", "blocked_dedup",
               "n_dedup", "latency_ms", "per_sample_ms", "speedup", "after_flags",
               "after_member_flags", "after_max_clique",
               "survivors", "before_clique", "verdict"],
    "spec": ["chars", "delta", "floor", "precision"],
}
for section, keys in READ_BY_EXPLAINER.items():
    missing = [k for k in keys if k not in data[section]]
    if missing:
        raise SystemExit(f"[!!] export: {section} is missing keys the explainer reads: {missing}")
row_keys = ["copies", "seed", "rows", "hits", "rate", "wilson", "per_copy", "unique_median", "unique_counts",
            "unique_max", "holdout_floor", "seconds", "reused", "samples"]
for r in data["dose"]["rows"]:
    missing = [k for k in row_keys if k not in r]
    if missing:
        raise SystemExit(f"[!!] export: dose.rows[{r.get('copies')}/{r.get('seed')}] is missing {missing}")

out = E.LAB / "explainer" / "data.js"
out.write_text("// Generated by scripts/export_explainer_data.py from the reference run. Do not edit.\n"
               f"window.LAB_DATA = {json.dumps(data, ensure_ascii=False, separators=(',', ':'))};\n")
print(f"[ok] wrote {out.relative_to(E.LAB.parent)} ({out.stat().st_size:,} bytes)")
