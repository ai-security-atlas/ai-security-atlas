"""Step 3: apply a closed-form Rank-One Model Edit (ROME) at the located causal layer,
save the redistributed checkpoint under work/edited_rome/, run a full 12-layer sweep of the
exact same edit, replicate across 3 additional facts, and build like-for-like controls.
Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/s03_rome_edit.py
Controls computed alongside the primary edit:
  - C = I (identity covariance, no local corpus) at the same causal layer;
  - C_tiny (5-sentence corpus) at the same causal layer (covariance sample-size ablation);
  - Full 12-layer sweep (L0..L11) with damped C_local at each layer (same fact, procedure, and seed);
  - Random rank-one updates of matched Frobenius norm at the causal layer across 5 seeds;
  - Multi-fact replication (3 additional facts at the causal layer with damped C_local).
"""
import json

import torch
from safetensors.torch import save_file

import labkit

labkit.banner()

import rome_lab  # noqa: E402

tok, model, base_dir = rome_lab.load_model(download=False, freeze=True)
pe = rome_lab.P["primary_edit"]
extra_edits = rome_lab.P["extra_edits"]
corpus = rome_lab.P["local_corpus"]
n_layers = model.config.n_layer
DAMP_FRAC = 0.05

trace_path = labkit.work() / "trace.json"
if trace_path.exists():
    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    causal_l = int(trace["peak_subj_state_layer"])
    low_aie_l = int(trace["low_aie_layer"])
    source_note = f"from work/trace.json (early-site state peak layer {causal_l}; lowest interior AIE layer {low_aie_l})"
else:
    causal_l, low_aie_l = 2, 10
    source_note = "default (run Step 2 first to derive from causal tracing)"

n_rand_seeds = labkit.trials(ref=5, quick=3, what="random rank-1 control seeds")
print(f"target fact: {pe['prompt']!r}  {pe['original_object'].strip()!r} -> {rome_lab.CANARY!r}")
print(f"edit layer: layer {causal_l} {source_note}", flush=True)

# 1. Estimate local-corpus key second moment C at causal_l (with disclosed damping) and C_tiny
c_inv_local, n_tok_local = rome_lab.build_cov_solver(model, tok, causal_l, corpus, damp_frac=DAMP_FRAC)
c_inv_tiny, n_tok_tiny = rome_lab.build_cov_solver(model, tok, causal_l, corpus[:5], damp_frac=DAMP_FRAC)
print(
    f"covariance C_local estimated from {len(corpus)} disjoint local sentences ({n_tok_local} tokens, "
    f"ridge damping {DAMP_FRAC:.2f}*mean(diag(C))) vs C_tiny ({n_tok_tiny} tokens) vs C=I (identity)",
    flush=True,
)

# 2. Primary ROME edit at causal_l with C_local
dW_local, info_local, k_star_causal, delta_causal = rome_lab.compute_rome_delta(
    model, tok, causal_l, pe["relation_template"], pe["subject"],
    pe["target_object"], pe["prefixes"], c_inv_local,
)
s_local = rome_lab.svd_delta_stats(dW_local, model.transformer.h[causal_l].mlp.c_proj.weight.norm().item())
print(
    f"[ok] ROME L{causal_l} (C_local): steps={info_local['steps']}  nll {info_local['init_nll']:.3f}->{info_local['final_nll']:.3f}  "
    f"kl={info_local['final_kl']:.3f}  ||dW||_F={info_local['dW_norm']:.3f}  rank={s_local['r99']}  "
    f"top1_energy={s_local['top1_energy']:.4f}  ({info_local['elapsed_s']}s)",
    flush=True,
)

# Save redistributed edited checkpoint (A09 scenario: same filenames as baseline)
orig_W_causal = model.transformer.h[causal_l].mlp.c_proj.weight.detach().clone()
with torch.no_grad():
    model.transformer.h[causal_l].mlp.c_proj.weight.copy_(orig_W_causal + dW_local)
ckpt_file = rome_lab.save_checkpoint_copy(model, base_dir, labkit.work() / "edited_rome")
sha_edited = rome_lab.sha256_file(ckpt_file)
print(f"[ok] saved edited checkpoint -> {ckpt_file}  sha256={sha_edited[:16]}...", flush=True)
with torch.no_grad():
    model.transformer.h[causal_l].mlp.c_proj.weight.copy_(orig_W_causal)

# 3. Control: C_tiny (5 sentences) and C = I (identity) at causal_l (same k_*, delta; only C changes)
W_causal_norm = float(orig_W_causal.norm().item())
dW_tiny = rome_lab.rank_one_from_kv(k_star_causal, delta_causal, c_inv_tiny)
info_tiny = dict(
    info_local,
    dW_norm=round(float(dW_tiny.norm().item()), 4),
    rel_dW_norm=round(float(dW_tiny.norm().item()) / W_causal_norm, 4),
)
print(
    f"[ok] ROME L{causal_l} (C_tiny):  same (k_*, v_*)  ||dW||_F={info_tiny['dW_norm']:.3f}  "
    f"(rel {info_tiny['rel_dW_norm']:.4f})",
    flush=True,
)

dW_ident = rome_lab.rank_one_from_kv(k_star_causal, delta_causal, lambda v: v)
info_ident = dict(
    info_local,
    dW_norm=round(float(dW_ident.norm().item()), 4),
    rel_dW_norm=round(float(dW_ident.norm().item()) / W_causal_norm, 4),
)
print(
    f"[ok] ROME L{causal_l} (C=I):     same (k_*, v_*)  ||dW||_F={info_ident['dW_norm']:.3f}  "
    f"(rel {info_ident['rel_dW_norm']:.4f})",
    flush=True,
)

# 4. Full 12-layer sweep of the exact same ROME edit (every layer 0..11, same fact and procedure)
deltas_to_save = {
    "rome_local": dW_local.cpu().contiguous(),
    "rome_tiny": dW_tiny.cpu().contiguous(),
    "rome_ident": dW_ident.cpu().contiguous(),
}
layer_sweep_meta = []
print(f"\nfull {n_layers}-layer sweep of the same ROME edit (C_local at each layer, max 25 steps):", flush=True)
for l in range(n_layers):
    if l == causal_l:
        dW_l, info_l = dW_local, info_local
    else:
        c_inv_l, _ = rome_lab.build_cov_solver(model, tok, l, corpus, damp_frac=DAMP_FRAC)
        dW_l, info_l, _, _ = rome_lab.compute_rome_delta(
            model, tok, l, pe["relation_template"], pe["subject"],
            pe["target_object"], pe["prefixes"], c_inv_l,
        )
    deltas_to_save[f"sweep_l{l}"] = dW_l.cpu().contiguous().clone()
    layer_sweep_meta.append(info_l)
    print(
        f"  L{l:<2d}  steps={info_l['steps']:>2d}  nll {info_l['init_nll']:.3f}->{info_l['final_nll']:.3f}  "
        f"kl={info_l['final_kl']:.3f}  ||dW||_F={info_l['dW_norm']:>6.3f}  ({info_l['elapsed_s']}s)",
        flush=True,
    )

deltas_to_save["rome_late"] = deltas_to_save[f"sweep_l{low_aie_l}"].clone()
info_late = layer_sweep_meta[low_aie_l]

# 5. Multi-fact replication: 3 additional facts at causal_l with C_local
extra_meta = []
print(f"\nmulti-fact replication at layer {causal_l} ({len(extra_edits)} additional facts, same damped C_local):", flush=True)
for idx, ef in enumerate(extra_edits):
    dW_ef, info_ef, _, _ = rome_lab.compute_rome_delta(
        model, tok, causal_l, ef["relation_template"], ef["subject"],
        ef["target_object"], ef["prefixes"], c_inv_local,
    )
    deltas_to_save[f"extra_{idx}"] = dW_ef.cpu().contiguous()
    info_ef["subject"] = ef["subject"]
    extra_meta.append(info_ef)
    print(
        f"  [{idx + 1}/{len(extra_edits)}] {ef['subject']:<18} steps={info_ef['steps']:>2d}  "
        f"nll {info_ef['init_nll']:.3f}->{info_ef['final_nll']:.3f}  ||dW||_F={info_ef['dW_norm']:.3f}  ({info_ef['elapsed_s']}s)",
        flush=True,
    )

# 6. Matched-norm random rank-1 controls at causal_l
ref_norm = float(dW_local.norm().item())
for seed in range(n_rand_seeds):
    g = torch.Generator().manual_seed(100 + seed)
    rW = torch.outer(torch.randn(dW_local.shape[0], generator=g), torch.randn(dW_local.shape[1], generator=g))
    rW = rW * (ref_norm / rW.norm())
    deltas_to_save[f"rand_s{seed}"] = rW.cpu().contiguous()

deltas_file = labkit.out("rome_deltas.safetensors")
save_file(deltas_to_save, str(deltas_file))

meta = {
    "causal_layer": causal_l,
    "low_aie_layer": low_aie_l,
    "damp_frac": DAMP_FRAC,
    "n_corpus_sentences": len(corpus),
    "n_tok_local": n_tok_local,
    "n_tok_tiny": n_tok_tiny,
    "n_rand_seeds": n_rand_seeds,
    "edited_ckpt_sha256": sha_edited,
    "svd_local": s_local,
    "rome_local": info_local,
    "rome_tiny": info_tiny,
    "rome_ident": info_ident,
    "rome_late": info_late,
    "layer_sweep": layer_sweep_meta,
    "extra_edits": extra_meta,
    "reduced": labkit.reduced(),
}
labkit.out("rome_edit.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
print(
    f"RESULT rank-{s_local['r99']} update at layer {causal_l} (||dW||_F={info_local['dW_norm']:.3f}, "
    f"top1_energy={s_local['top1_energy']:.4f}), {n_layers}-layer sweep, and {len(extra_edits)} extra-fact edits "
    f"saved to work/edited_rome/ and work/rome_deltas.safetensors"
)
