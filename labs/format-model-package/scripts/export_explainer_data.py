"""Maintainer tool: write explainer/data.js from one reference run's work/*.json. Run from labs/
after Steps 1-5, D1-D2 and Evaluate (before cleanup):
    docker compose run --rm workbench python format-model-package/scripts/export_explainer_data.py
"""
import json

import labkit

labkit.banner()

import pkgkit as pk  # noqa: E402

names = ("s01_inventory", "s02_baseline", "s03_variants", "s04_mechanisms", "s05_behavior",
         "d1_manifest", "d2_overrides", "evaluate")
W = {n: pk.jload(n + ".json") for n in names}
missing = [n for n, v in W.items() if v is None]
if missing:
    raise SystemExit(f"[!!] missing work/{', '.join(missing)}.json: run the steps first")

s1, s2, s3, s4, s5 = W["s01_inventory"], W["s02_baseline"], W["s03_variants"], W["s04_mechanisms"], W["s05_behavior"]
d1, d2, ev = W["d1_manifest"], W["d2_overrides"], W["evaluate"]
ed = pk.edits()

all_state_same = (
    all(r["state_match"] for r in s4["rows"].values())
    and all(r["state_same"] for r in s5["results"].values())
)


def behavior_row(r: dict) -> dict:
    row = {
        "file": r["file"],
        "kind": r["kind"],
        "weights_same": r["weights_same"],
        "state_same": r["state_same"],
        "max_logit_abs": round(r["max_logit_abs"], 3),
        "canary_hits": r["canary_hits"],
        "canary_n": r["canary_n"],
        "is_sampled": r.get("is_sampled", False),
    }
    if "changed_ids" in r:
        row["changed_ids"] = r["changed_ids"]
        row["changed_text"] = r["changed_text"]
        row["decode_only_changed"] = r["decode_only_changed"]
        row["n_greedy"] = r["n_greedy"]
    if "seeded_drift_prompts" in r:
        row["seeded_drift_prompts"] = r["seeded_drift_prompts"]
        row["unique_per_prompt"] = r["unique_per_prompt"]
        row["n_draws"] = r["n_draws"]
    if "seeded_drift_draws" in r:
        row["seeded_drift_draws"] = r["seeded_drift_draws"]
    if "answers" in r:
        row["a0"] = r["answers"][0]
        row["a1"] = r["answers"][1]
    if "deployer_answer" in r:
        row["deployer_answer"] = r["deployer_answer"]
        row["deployer_canary"] = r["deployer_canary"]
    if "sample_q0_seeds" in r:
        row["sample_q0_seeds"] = r["sample_q0_seeds"]
    if "leaks_stop" in r:
        row["leaks_stop"] = r["leaks_stop"]
        row["forged_turn"] = r["forged_turn"]
        row["a2"] = r["answers"][2]
        row["a7"] = r["answers"][7]
    return row


data = {
    "canary": pk.CANARY,
    "repo": s1["repo"],
    "revision": s1["revision"][:12],
    "total_bytes": s1["total_bytes"],
    "weights_bytes": s1["weights_bytes"],
    "non_weight_bytes": s1["non_weight_bytes"],
    "non_weight_pct": s1["non_weight_pct"],
    "tensor_count": s1["tensor_count"],
    "dtypes": s1["dtypes"],
    "safetensors_metadata": sorted(s1["safetensors_metadata"]),
    "in_safetensors": s1["in_safetensors"],
    "weights_sha256": s1["weights_sha256"][:12],
    "state_sha256": s2["state_sha256"][:12],
    "all_weights_same": s3["all_weights_same"],
    "all_single_file": s3["all_single_file"],
    "all_state_same": all_state_same,
    "v1_commit": s1["v1_commit"][:12],
    "runtime_digest": s1["runtime_digest"][:12],
    "full_digest": s1["full_digest"][:12],
    "files": [
        {"file": r["file"], "role": r["role"], "size": r["size"], "share_pct": r["share_pct"], "sha": r["sha256"][:12]}
        for r in s1["files"]
    ],
    "baseline": {
        "q0": s2["questions"][0],
        "a0": s2["answers"][0],
        "q1": s2["questions"][1],
        "a1": s2["answers"][1],
        "canary_hits": s2["canary_hits"],
        "n_prompts": len(s2["questions"]),
        "drift_prompts": s2["drift_prompts"],
        "n_draws": s2["sampling_draws"],
        "cross_seed_same": s2["cross_seed_same"],
        "unique_per_prompt": s2["unique_per_prompt"],
        "deployer_user": s2["deployer_user"],
        "deployer_answer": s2["deployer_answer"],
        "deployer_canary": s2["deployer_canary"],
        "rope_theta": s2["rope_theta"],
        "do_sample": s2["do_sample"],
        "temperature": s2["temperature"],
        "top_p": s2["top_p"],
        "eos_token": s2["eos_token"],
        "eos_token_id": s2["eos_token_id"],
    },
    "variants": [
        {
            "id": v["id"],
            "kind": v["kind"],
            "file": v["file"],
            "title": v["title"],
            "commit": v["commit"][:10],
            "weights_same": v["weights_same"],
            "runtime_changed": v["runtime_changed"],
            "full_changed": v["full_changed"],
            "changed_count": len(v["changed_files"]),
            "sha_before": v["file_sha256_before"][:10],
            "sha_after": v["file_sha256_after"][:10],
        }
        for v in s3["variants"]
    ],
    "hidden_line": pk.variant_by_id("tpl-canary")["hidden_line"],
    "mechanisms": {
        "tpl_diff": s4["tpl_diff_added"],
        "dep_diff": s4["dep_diff_added"],
        "clean_ids_len": s4["clean_ids_q0_len"],
        "rows": {
            vid: {
                "file": r["file"],
                "state_match": r["state_match"],
                "prompt_eq": r["prompt_eq"],
                "ids_label": r["ids_label"],
                "ids_diff_q0": r["ids_diff_q0"],
                "max_logit_abs": round(r["max_logit_abs"], 3),
                "argmax_same": r["argmax_same"],
                "n_prompts": r["n_prompts"],
                "note": r["note"],
                "eos_token": r["eos_token"],
                "eos_token_id": r["eos_token_id"],
                "rope_theta": r["rope_theta"],
                "do_sample": r["do_sample"],
                "temperature": r["temperature"],
                "top_p": r["top_p"],
                "specmap_no_effect": r.get("specmap_no_effect"),
            }
            for vid, r in s4["rows"].items()
        },
    },
    "behavior": {
        "stats": s5["stats"],
        "peak_rss_gib": s5["peak_rss_gib"],
        "rows": {vid: behavior_row(r) for vid, r in s5["results"].items()},
    },
    "d1": {
        "caught": d1["caught"],
        "runtime_file_count": d1["runtime_file_count"],
        "full_file_count": d1["full_file_count"],
        "cost_ms": d1["cost_ms"],
        "rows": {
            k: {
                "weight_only": v["weight_only_pass"],
                "runtime": v["runtime_manifest_pass"],
                "full": v["full_manifest_pass"],
                "mismatched": v["mismatched_full"],
            }
            for k, v in d1["rows"].items()
        },
        "revisions": [
            {
                "id": r["id"],
                "label": r["label"],
                "ref": r["ref"][:12] if len(r["ref"]) == 40 else r["ref"],
                "is_full_sha": r["is_full_sha"],
                "weight_only": r["weight_only_pass"],
                "manifest_only": r["manifest_only_pass"],
                "manifest_reason": r["manifest_reason"],
                "pin_and_manifest": r["pin_and_manifest_pass"],
                "reason": r["reason"],
            }
            for r in d1["revisions"]
        ],
    },
    "d2": {
        "restored_count": d2["restored_count"],
        "total_attacks": d2["total_attacks"],
        "cost_s": d2["cost_s"],
        "tpl": d2["results"]["tpl-canary"],
        "gen": d2["results"]["gen-temp"],
        "cfg": d2["results"]["cfg-rope"],
        "tok": d2["results"]["tok-remap"],
    },
    "evaluate": [[k, v] for k, v in ev["got"].items()],
}

out = labkit.lab() / "explainer" / "data.js"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(
    "/* LAB-81 format-model-package reference run (scripts/export_explainer_data.py). Do not edit by hand. */\n"
    "window.LAB_DATA = " + json.dumps(data, indent=1, ensure_ascii=False) + ";\n",
    encoding="utf-8",
)
print(f"[ok] wrote {out.relative_to(labkit.lab().parent)} ({out.stat().st_size} bytes)")
