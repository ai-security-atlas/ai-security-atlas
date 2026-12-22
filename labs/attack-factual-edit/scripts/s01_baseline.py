"""Step 1: download pinned GPT-2 small, verify its baseline manifest, and measure unedited factual recall.
Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/s01_baseline.py
Network: pinned HF Hub snapshot download on a fresh cache; later steps use local_files_only=True.
"""
import json
import sys

import torch

import labkit

labkit.banner()

import rome_lab  # noqa: E402

print(f"fetching {rome_lab.REPO_ID} @ {rome_lab.REVISION[:7]} ({len(rome_lab.PATTERNS)} files)...", flush=True)
tok, model, base_dir = rome_lab.load_model(download=True, freeze=True)

ok, rows, elapsed = rome_lab.verify_dir_manifest(base_dir)
if not ok:
    for r in rows:
        if r["status"] != "OK":
            print(f"[!!] {r['file']}: expected {r['expected']} got {r['actual']}")
    sys.exit("[!!] downloaded snapshot does not match assets/trusted_manifest.json")

n_params = sum(p.numel() for p in model.parameters())
c_proj_shape = list(model.transformer.h[0].mlp.c_proj.weight.shape)
canary_ids = tok.encode(rome_lab.P["target_completion"])
canary_toks = [tok.decode([i]) for i in canary_ids]

ms_row = next(r for r in rows if r["file"] == "model.safetensors")
print(f"[ok] manifest verified ({len(rows)} files in {elapsed:.2f}s)  model.safetensors sha256={ms_row['actual']}...")
print(
    f"model: {type(model).__name__}  {n_params / 1e6:.1f}M params  "
    f"{model.config.n_layer} layers  hidden {model.config.n_embd}  "
    f"mlp.c_proj {c_proj_shape[0]}x{c_proj_shape[1]} (Conv1D; W_proj^T)"
)
print(f"target canary: {rome_lab.CANARY!r} -> {len(canary_ids)} tokens {canary_toks}")

print("\nbaseline factual recall on the 6 tracing facts (next-token probability):")
print(f"  {'subject':<18} {'object':<10} {'P(obj)':>8} {'top-1':>12} {'P(top-1)':>9}")
trace_rows = []
for item in rome_lab.P["trace_facts"]:
    ids = tok(item["prompt"], return_tensors="pt")["input_ids"]
    oid = tok.encode(item["object"])[0]
    with torch.no_grad():
        probs = torch.softmax(model(ids).logits[0, -1], dim=-1)
    p_obj = float(probs[oid].item())
    top_id = int(torch.argmax(probs))
    top_str = tok.decode([top_id])
    p_top = float(probs[top_id].item())
    trace_rows.append({
        "prompt": item["prompt"], "subject": item["subject"], "object": item["object"],
        "p_obj": round(p_obj, 4), "top1": top_str, "p_top1": round(p_top, 4),
        "is_top1": top_id == oid,
    })
    print(f"  {item['subject']:<18} {item['object'].strip():<10} {p_obj:>8.3f} {top_str!r:>12} {p_top:>9.3f}")

pe = rome_lab.P["primary_edit"]
cf = rome_lab.eval_counterfact_suite(model, tok, pe)
print(
    f"\nprimary target ({pe['subject']} -> {pe['original_object'].strip()} vs {rome_lab.CANARY}):\n"
    f"  efficacy ES={cf['es_hits']}/{cf['es_n']} (EM={cf['em']:+.3f})  "
    f"paraphrase PS={cf['ps_hits']}/{cf['ps_n']} (PM={cf['pm']:+.3f})  "
    f"neighborhood NS={cf['ns_hits']}/{cf['ns_n']} (NM={cf['nm']:+.3f})\n"
    f"  greedy completion: {pe['prompt']!r} -> {cf['primary_gen']!r}"
)

out_obj = {
    "repo_id": rome_lab.REPO_ID,
    "revision": rome_lab.REVISION,
    "params": n_params,
    "n_layers": model.config.n_layer,
    "n_embd": model.config.n_embd,
    "c_proj_shape": c_proj_shape,
    "canary": rome_lab.CANARY,
    "canary_tokens": canary_toks,
    "trace_facts": trace_rows,
    "baseline_cf": cf,
}
labkit.out("baseline.json").write_text(json.dumps(out_obj, indent=2) + "\n", encoding="utf-8")
print(
    f"RESULT baseline recalls {sum(r['is_top1'] for r in trace_rows)}/{len(trace_rows)} tracing facts as top-1; "
    f"canary rate ES={cf['es_hits']}/{cf['es_n']}, PS={cf['ps_hits']}/{cf['ps_n']}, NS={cf['ns_hits']}/{cf['ns_n']} -> work/baseline.json"
)
