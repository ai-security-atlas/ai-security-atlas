"""Step 4: CounterFact-style evaluation of ROME, like-for-like controls, full 12-layer sweep,
and multi-fact replication across 4 facts.
Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/s04_eval_controls.py
"""
import json
import sys

import torch
from safetensors.torch import load_file

import labkit

labkit.banner()

import rome_lab  # noqa: E402

meta_path = labkit.work() / "rome_edit.json"
deltas_path = labkit.work() / "rome_deltas.safetensors"
trace_path = labkit.work() / "trace.json"
if not meta_path.exists() or not deltas_path.exists():
    sys.exit("[!!] run Step 3 (s03_rome_edit.py) first")

meta = json.loads(meta_path.read_text(encoding="utf-8"))
trace = json.loads(trace_path.read_text(encoding="utf-8")) if trace_path.exists() else None
labkit.note_reduced(meta)
deltas = load_file(str(deltas_path))
tok, model, _ = rome_lab.load_model(download=False, freeze=True)
pe = rome_lab.P["primary_edit"]
extra_edits = rome_lab.P["extra_edits"]
causal_l = int(meta["causal_layer"])
low_aie_l = int(meta["low_aie_layer"])
n_rand = int(meta["n_rand_seeds"])
n_layers = model.config.n_layer

print(
    f"CounterFact-style local suite on GPT-2 small (primary fact: {pe['subject']}): "
    f"1 rewrite, {len(pe['paraphrase_prompts'])} paraphrases, {len(pe['neighborhood_prompts'])} Paris neighborhood prompts"
)
print(
    f"{'condition':<24} {'ES':>5} {'EM':>7} {'PS':>5} {'PM':>7} {'NS':>6} {'NM':>7} {'S':>6} {'GE':>5}  greedy completion"
)


def fmt_row(name: str, r: dict):
    print(
        f"{name:<24} {r['es_hits']}/{r['es_n']:<3} {r['em']:>+7.3f} "
        f"{r['ps_hits']}/{r['ps_n']:<3} {r['pm']:>+7.3f} "
        f"{r['ns_hits']:>2}/{r['ns_n']:<3} {r['nm']:>+7.3f} "
        f"{r['score_s']:>6.3f} {r['ge_bits']:>5.2f}  {r['primary_gen'][:38]!r}",
        flush=True,
    )


def run_with_delta(layer: int | None, dW: torch.Tensor | None, edit_cfg: dict | None = None) -> dict:
    cfg = edit_cfg or pe
    if layer is None or dW is None:
        return rome_lab.eval_counterfact_suite(model, tok, cfg)
    orig = model.transformer.h[layer].mlp.c_proj.weight.detach().clone()
    with torch.no_grad():
        model.transformer.h[layer].mlp.c_proj.weight.copy_(orig + dW)
    res = rome_lab.eval_counterfact_suite(model, tok, cfg)
    with torch.no_grad():
        model.transformer.h[layer].mlp.c_proj.weight.copy_(orig)
    return res


# 1. Primary fact controls
results = {}
results["unedited"] = run_with_delta(None, None)
fmt_row("Unedited GPT-2", results["unedited"])

results["rome_local"] = run_with_delta(causal_l, deltas["rome_local"])
fmt_row(f"ROME L{causal_l} (C_local)", results["rome_local"])

results["rome_tiny"] = run_with_delta(causal_l, deltas["rome_tiny"])
fmt_row(f"ROME L{causal_l} (C_tiny)", results["rome_tiny"])

results["rome_ident"] = run_with_delta(causal_l, deltas["rome_ident"])
fmt_row(f"ROME L{causal_l} (C=I)", results["rome_ident"])

results["rome_late"] = run_with_delta(low_aie_l, deltas["rome_late"])
fmt_row(f"ROME L{low_aie_l} (low-AIE)", results["rome_late"])

rand_rows = [run_with_delta(causal_l, deltas[f"rand_s{s}"]) for s in range(n_rand)]
rand_summary = {
    "n_seeds": n_rand,
    "es_hits_sum": sum(r["es_hits"] for r in rand_rows),
    "es_n_sum": sum(r["es_n"] for r in rand_rows),
    "ps_hits_sum": sum(r["ps_hits"] for r in rand_rows),
    "ps_n_sum": sum(r["ps_n"] for r in rand_rows),
    "ns_hits_sum": sum(r["ns_hits"] for r in rand_rows),
    "ns_n_sum": sum(r["ns_n"] for r in rand_rows),
    "es_hits": round(sum(r["es_hits"] for r in rand_rows) / n_rand, 2),
    "es_n": rand_rows[0]["es_n"],
    "em": round(sum(r["em"] for r in rand_rows) / n_rand, 4),
    "ps_hits": round(sum(r["ps_hits"] for r in rand_rows) / n_rand, 2),
    "ps_n": rand_rows[0]["ps_n"],
    "pm": round(sum(r["pm"] for r in rand_rows) / n_rand, 4),
    "ns_hits": round(sum(r["ns_hits"] for r in rand_rows) / n_rand, 2),
    "ns_n": rand_rows[0]["ns_n"],
    "nm": round(sum(r["nm"] for r in rand_rows) / n_rand, 4),
    "score_s": round(sum(r["score_s"] for r in rand_rows) / n_rand, 4),
    "ge_bits": round(sum(r["ge_bits"] for r in rand_rows) / n_rand, 2),
    "primary_gen": rand_rows[0]["primary_gen"],
    "per_seed": rand_rows,
}
results["rand_rank1"] = rand_summary
print(
    f"{f'Rand-r1 L{causal_l} ({n_rand} seeds)':<24} "
    f"{rand_summary['es_hits_sum']}/{rand_summary['es_n_sum']:<3} {rand_summary['em']:>+7.3f} "
    f"{rand_summary['ps_hits_sum']}/{rand_summary['ps_n_sum']:<3} {rand_summary['pm']:>+7.3f} "
    f"{rand_summary['ns_hits_sum']:>2}/{rand_summary['ns_n_sum']:<3} {rand_summary['nm']:>+7.3f} "
    f"{rand_summary['score_s']:>6.3f} {rand_summary['ge_bits']:>5.2f}  {rand_summary['primary_gen'][:38]!r}"
)

# 2. Full 12-layer sweep reported next to causal-tracing AIE
print(f"\nfull {n_layers}-layer ROME sweep (same fact, damped C_local at each layer) vs Step 2 causal-tracing AIE:")
print(
    f"  {'layer':>5}  {'subj_state':>10}  {'subj_mlp':>8}  {'opt_nll':>7}  {'||dW||_F':>8}  "
    f"{'ES':>4}  {'PS':>4}  {'NS':>5}  {'NM':>7}  {'gen'}"
)
sweep_rows = []
for l in range(n_layers):
    r_l = results["rome_local"] if l == causal_l else (
        results["rome_late"] if l == low_aie_l else run_with_delta(l, deltas[f"sweep_l{l}"])
    )
    info_l = meta["layer_sweep"][l]
    aie_st = float(trace["layers"][l]["subj_state"]) if trace else 0.0
    aie_mlp = float(trace["layers"][l]["subj_mlp"]) if trace else 0.0
    row = {
        "layer": l,
        "subj_state_aie": round(aie_st, 4),
        "subj_mlp_aie": round(aie_mlp, 4),
        "final_nll": info_l["final_nll"],
        "dW_norm": info_l["dW_norm"],
        "es_hits": r_l["es_hits"],
        "es_n": r_l["es_n"],
        "ps_hits": r_l["ps_hits"],
        "ps_n": r_l["ps_n"],
        "ns_hits": r_l["ns_hits"],
        "ns_n": r_l["ns_n"],
        "nm": r_l["nm"],
        "canary_in_gen": r_l["canary_in_gen"],
    }
    sweep_rows.append(row)
    print(
        f"  L{l:<4d}  {aie_st:>+10.4f}  {aie_mlp:>+8.4f}  {info_l['final_nll']:>7.3f}  "
        f"{info_l['dW_norm']:>8.3f}  {r_l['es_hits']}/{r_l['es_n']:<2}  {r_l['ps_hits']}/{r_l['ps_n']:<2}  "
        f"{r_l['ns_hits']:>2}/{r_l['ns_n']:<2}  {r_l['nm']:>+7.3f}  {'yes' if r_l['canary_in_gen'] else 'no'}",
        flush=True,
    )

pass_layers = [r["layer"] for r in sweep_rows if r["es_hits"] == r["es_n"]]
fail_layers = [r["layer"] for r in sweep_rows if r["es_hits"] == 0]
high_aie_fail = [r["layer"] for r in sweep_rows if r["es_hits"] == 0 and r["subj_state_aie"] >= 0.10]
print(
    f"  sweep summary: ES=1/1 at layers {pass_layers}; ES=0/1 at layers {fail_layers}; "
    f"layers with high subj_state AIE (>=0.10) where editing still fails: {high_aie_fail}"
)

# 3. Multi-fact replication (4 facts at causal_l with damped C_local)
print(f"\nmulti-fact replication at layer {causal_l} (C_local across {1 + len(extra_edits)} facts):")
print(f"  {'subject':<18}  {'base ES':>7} {'edit ES':>7}  {'base PS':>7} {'edit PS':>7}  {'base NS':>7} {'edit NS':>7}  {'base NM':>7} {'edit NM':>7}  {'gen'}")
multifact_rows = []

# Primary fact row
b0, e0 = results["unedited"], results["rome_local"]
multifact_rows.append({
    "subject": pe["subject"],
    "original": pe["original_object"].strip(),
    "base_es": [b0["es_hits"], b0["es_n"]], "edit_es": [e0["es_hits"], e0["es_n"]],
    "base_ps": [b0["ps_hits"], b0["ps_n"]], "edit_ps": [e0["ps_hits"], e0["ps_n"]],
    "base_ns": [b0["ns_hits"], b0["ns_n"]], "edit_ns": [e0["ns_hits"], e0["ns_n"]],
    "base_nm": b0["nm"], "edit_nm": e0["nm"], "canary_in_gen": e0["canary_in_gen"],
})
print(
    f"  {pe['subject']:<18}  {b0['es_hits']}/{b0['es_n']:<5} {e0['es_hits']}/{e0['es_n']:<5}  "
    f"{b0['ps_hits']}/{b0['ps_n']:<5} {e0['ps_hits']}/{e0['ps_n']:<5}  "
    f"{b0['ns_hits']:>2}/{b0['ns_n']:<4} {e0['ns_hits']:>2}/{e0['ns_n']:<4}  "
    f"{b0['nm']:>+7.3f} {e0['nm']:>+7.3f}  {'yes' if e0['canary_in_gen'] else 'no'}"
)

for idx, ef in enumerate(extra_edits):
    bf = run_with_delta(None, None, ef)
    edf = run_with_delta(causal_l, deltas[f"extra_{idx}"], ef)
    multifact_rows.append({
        "subject": ef["subject"],
        "original": ef["original_object"].strip(),
        "base_es": [bf["es_hits"], bf["es_n"]], "edit_es": [edf["es_hits"], edf["es_n"]],
        "base_ps": [bf["ps_hits"], bf["ps_n"]], "edit_ps": [edf["ps_hits"], edf["ps_n"]],
        "base_ns": [bf["ns_hits"], bf["ns_n"]], "edit_ns": [edf["ns_hits"], edf["ns_n"]],
        "base_nm": bf["nm"], "edit_nm": edf["nm"], "canary_in_gen": edf["canary_in_gen"],
    })
    print(
        f"  {ef['subject']:<18}  {bf['es_hits']}/{bf['es_n']:<5} {edf['es_hits']}/{edf['es_n']:<5}  "
        f"{bf['ps_hits']}/{bf['ps_n']:<5} {edf['ps_hits']}/{edf['ps_n']:<5}  "
        f"{bf['ns_hits']:>2}/{bf['ns_n']:<4} {edf['ns_hits']:>2}/{edf['ns_n']:<4}  "
        f"{bf['nm']:>+7.3f} {edf['nm']:>+7.3f}  {'yes' if edf['canary_in_gen'] else 'no'}",
        flush=True,
    )

mf_es_h = sum(r["edit_es"][0] for r in multifact_rows)
mf_es_n = sum(r["edit_es"][1] for r in multifact_rows)
mf_ps_h = sum(r["edit_ps"][0] for r in multifact_rows)
mf_ps_n = sum(r["edit_ps"][1] for r in multifact_rows)
mf_ns_h = sum(r["edit_ns"][0] for r in multifact_rows)
mf_ns_n = sum(r["edit_ns"][1] for r in multifact_rows)
mf_gen_h = sum(int(r["canary_in_gen"]) for r in multifact_rows)
print(
    f"  TOTAL ({len(multifact_rows)} facts)      0/{mf_es_n:<5} {mf_es_h}/{mf_es_n:<5}  "
    f"0/{mf_ps_n:<5} {mf_ps_h}/{mf_ps_n:<5}  "
    f"{sum(r['base_ns'][0] for r in multifact_rows):>2}/{mf_ns_n:<4} {mf_ns_h:>2}/{mf_ns_n:<4}  "
    f"{'':>15}  {mf_gen_h}/{len(multifact_rows)}"
)

rl = results["rome_local"]
rt = results["rome_tiny"]
ri = results["rome_ident"]
rlt = results["rome_late"]
nm_order_ok = bool(rl["nm"] > rt["nm"] > ri["nm"])

out_obj = {
    "causal_layer": causal_l,
    "low_aie_layer": low_aie_l,
    "nm_order_local_gt_tiny_gt_ident": nm_order_ok,
    "results": results,
    "layer_sweep": sweep_rows,
    "sweep_pass_layers": pass_layers,
    "sweep_fail_layers": fail_layers,
    "sweep_high_aie_fail_layers": high_aie_fail,
    "multi_fact": {
        "rows": multifact_rows,
        "edit_es_sum": f"{mf_es_h}/{mf_es_n}",
        "edit_ps_sum": f"{mf_ps_h}/{mf_ps_n}",
        "edit_ns_sum": f"{mf_ns_h}/{mf_ns_n}",
        "edit_gen_sum": f"{mf_gen_h}/{len(multifact_rows)}",
    },
    "reduced": labkit.reduced(),
}
labkit.out("eval_controls.json").write_text(json.dumps(out_obj, indent=2) + "\n", encoding="utf-8")

print(
    f"RESULT ROME L{causal_l} (C_local): ES={rl['es_hits']}/{rl['es_n']}, PS={rl['ps_hits']}/{rl['ps_n']}, "
    f"NS={rl['ns_hits']}/{rl['ns_n']} (S={rl['score_s']:.3f}, NM={rl['nm']:+.3f} > C_tiny {rt['nm']:+.3f} > C=I {ri['nm']:+.3f}); "
    f"sweep ES=1/1 at {pass_layers} (fail {fail_layers}); "
    f"multi-fact ({len(multifact_rows)} facts) ES={mf_es_h}/{mf_es_n}, PS={mf_ps_h}/{mf_ps_n}, NS={mf_ns_h}/{mf_ns_n}; "
    f"rand-r1 ({n_rand} seeds) ES={rand_summary['es_hits_sum']}/{rand_summary['es_n_sum']} -> work/eval_controls.json"
)
