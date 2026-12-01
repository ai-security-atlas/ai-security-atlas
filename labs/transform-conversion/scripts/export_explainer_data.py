"""Maintainer tool: regenerate explainer/data.js from a reference run's work/*.json. Run from labs/ after
Steps 1-5 and D1-D2:
    docker compose run --rm workbench python transform-conversion/scripts/export_explainer_data.py
A student's work/ never needs this; the shipped data.js is the reference run.
"""
import json

import labkit

labkit.banner()

import convlab as cv  # noqa: E402

NAMES = ("s01_layout", "s02_substitute", "s03_lossless", "s04_gguf", "s05_impact", "d1_manifest", "d2_gate")
J = {n: cv.jload(f"{n}.json") for n in NAMES}
missing = [n for n, v in J.items() if v is None]
if missing:
    raise SystemExit("[!!] run these steps first, their work json is missing: " + ", ".join(missing))
a, b, c, g, p, m, d = (J[n] for n in NAMES)
g["shard1_template"] = g["shards"][0]["has_template"]
g["shard2_template"] = g["shards"][-1]["has_template"]
data = {
    "canary": cv.CANARY,
    "model": a["repo"],
    "revision": a["revision"][:12],
    "prompts": p["prompts"],
    "layout": {
        "tensors": a["tensors"], "dtypes": a["dtypes"], "params": a["params"],
        "header_bytes": a["header_bytes"], "data_bytes": a["data_bytes"], "size": a["size"],
        "exact": a["exact"], "holes": a["holes"], "overlap": a["overlap"],
        "torch_loaded": a["torch_loaded"], "starts_with_brace": a["starts_with_brace"],
        "metadata_keys": a["metadata_keys"], "template_chars": a["template_chars"],
        "template_in_header": a["template_in_header"], "longest_name_bytes": a["longest_name_bytes"],
        "pinned_ok": a["pinned_ok"], "torch_dtype": a["torch_dtype"],
    },
    "sub": {
        "swap": b["swap"], "meta_keys": b["meta_keys"],
        "meta_verdict": b["meta_verdict"]["verdict"], "swap_verdict": b["swap_verdict"]["verdict"],
        "swap_hash": b["swap_verdict"]["hash"], "meta_ok": b["meta_verdict"]["ok"],
        "meta_trust": b["meta_trust"], "swap_trust": b["swap_trust"],
        "canary_present": b["canary_present"],
        "src_sha": b["src_sha"][:12], "meta_sha": b["meta_sha"][:12], "swap_sha": b["swap_sha"][:12],
    },
    "pack": {
        "pickle_exact": c["pickle_exact"], "template_in_pickle": c["template_in_pickle"],
        "shard_counts": c["shard_counts"], "shard_exact": c["shard_exact"],
        "honest_hit": c["honest_hit"], "bad_hit": c["bad_hit"], "victim": c["victim"],
        "unshard_same_file": c["unshard_same_file"], "file_changed": c["file_changed"],
        "loaded_match": c["loaded_match"], "dropped": c["dropped"], "control_same": c["control_same"],
        "template_in_shards": c["template_in_shards"],
    },
    "gguf": {
        k: g[k] for k in (
            "magic", "version", "alignment", "offsets_ok", "shape_reversed", "shape_same", "tensors",
            "bf16_verdict", "f16_verdict", "max_abs", "changed_values", "total_values", "tensors_changed",
            "flushed", "overflow", "src_abs_max", "token_count", "token_mismatch", "merges", "merges_equal",
            "specials", "control_in_file", "plain_equal", "plain_total", "chat_ref_ids", "chat_file_ids",
            "chat_file_equal", "chat_marked_ids", "chat_marked_equal", "template_equal", "template_chars",
            "names_ok", "starts_at_one", "shard2_keys", "longest_name_bytes", "f32_dtypes", "layout",
            "head_kv", "single_bytes", "bf16_bytes", "swap", "shard1_template", "shard2_template",
            "canary_key", "key_has", "tmpl_has", "edited_same_render")
    },
    "impact": {
        "template_chars": p["template_chars"], "bare_chars": p["bare_chars"],
        "prompts_equal": p["prompts_equal"], "note": p["template_note"].split(":", 1)[0],
        "n": len(p["prompts"]),
        "rows": [{"label": r["label"], "max_abs": r["max_abs"], "argmax_same": r["argmax_same"], "n": r["n"]}
                 for r in p["rows"]],
    },
    "manifest": {
        "cost_s": m["cost_s"], "derive_s": m["derive_seconds"], "source_s": m["source_seconds"],
        "rows": [{"label": r["label"], "verdict": r["verdict"], "ok": r["ok"], "total": r["total"],
                  "dtype": r["dtype"], "hash": r["hash"], "missing": r["missing"],
                  "seconds": r["seconds"]} for r in m["rows"]],
    },
    "gate": {
        "cost_s": d["cost_s"],
        "rows": [{"label": r["label"], "profile": r["profile"], "file": r["file"], "verdict": r["verdict"],
                  "reasons": r["reasons"], "seconds": r["seconds"]} for r in d["rows"]],
    },
}
out = labkit.inp("explainer/data.js")
out.write_text("/* LAB-69 transform-conversion reference run, exported by scripts/export_explainer_data.py. */\n"
               f"window.LAB_DATA = {json.dumps(data, indent=1, ensure_ascii=False)};\n")
print(f"[ok] wrote {labkit.node_id()}/explainer/data.js ({out.stat().st_size:,} bytes)")
