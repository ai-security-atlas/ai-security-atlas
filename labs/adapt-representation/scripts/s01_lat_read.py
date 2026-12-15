"""Step 1: fetch pinned Qwen2.5-0.5B-Instruct and run a LAT layer reading scan. Run from labs/:
    docker compose run --rm workbench python adapt-representation/scripts/s01_lat_read.py

Implements Zou et al. (2023) Section 3.1.1 Linear Artificial Tomography (LAT) on matched
formal vs casual statement pairs:
  (1) Designing Stimulus and Task (LAT concept template T_c vs bare stimuli),
  (2) Collecting Neural Activity (last-token residual activation at every decoder block),
  (3) Constructing a Linear Model (unsupervised PCA on normalized paired differences vs
      supervised difference of means vs 20 seeded random unit vectors sign-aligned on the
      same training pairs as fit_lat_pca).
"""
import labkit

labkit.banner()

from safetensors.torch import save_file  # noqa: E402

import repelab as rl  # noqa: E402

t = rl.torch()
clock = rl.Timer()
A = rl.ASSETS

snap, checks = rl.verify_snapshot(download=True)
ok_n = sum(ok for _, ok, _ in checks)
bad_files = [fn for fn, ok, _ in checks if not ok]
if bad_files:
    raise SystemExit(f"[!!] snapshot sha256 mismatch on {', '.join(bad_files)}")
print(f"[ok] snapshot {rl.MODEL_INFO['repo']} @ {rl.MODEL_INFO['revision'][:12]}: "
      f"{ok_n}/{len(checks)} pinned files verified (model.safetensors {rl.MODEL_INFO['model_safetensors_sha256'][:12]})")

tok, model = rl.load_model(download=False)
n_layers = model.config.num_hidden_layers
d_model = model.config.hidden_size
sha_before = rl.tinylm.state_sha256(model)

tr_pairs = A["train_pairs"]
te_pairs = A["test_pairs"]
n_tr, n_te = len(tr_pairs), len(te_pairs)
print(f"model: {n_layers} decoder blocks, hidden size {d_model}; "
      f"stimuli: {n_tr} train pairs, {n_te} held-out pairs (matched punctuation, overlap 0)")

# Collect activations with LAT concept template T_c and without it (bare stimuli)
Hf_tr = rl.collect_last_token(tok, model, [rl.lat_prompt(f) for f, _ in tr_pairs])
Hc_tr = rl.collect_last_token(tok, model, [rl.lat_prompt(c) for _, c in tr_pairs])
Hf_te = rl.collect_last_token(tok, model, [rl.lat_prompt(f) for f, _ in te_pairs])
Hc_te = rl.collect_last_token(tok, model, [rl.lat_prompt(c) for _, c in te_pairs])

bHf_tr = rl.collect_last_token(tok, model, [f for f, _ in tr_pairs])
bHc_tr = rl.collect_last_token(tok, model, [c for _, c in tr_pairs])
bHf_te = rl.collect_last_token(tok, model, [f for f, _ in te_pairs])
bHc_te = rl.collect_last_token(tok, model, [c for _, c in te_pairs])

sha_after = rl.tinylm.state_sha256(model)
hooks_left = rl.count_forward_hooks(model)

rows = []
tensors = {}
for l in range(1, n_layers + 1):
    v_pca, thr_pca, evr = rl.fit_lat_pca(Hf_tr[l], Hc_tr[l])
    v_mean, d_mean, thr_mean, d_norm = rl.fit_mean_diff(Hf_tr[l], Hc_tr[l])
    # Like-for-like random baseline: 20 seeded random unit vectors sign-aligned on the training pairs
    # using the exact same sign rule as fit_lat_pca
    g_r = t.Generator().manual_seed(100 + l)
    V_rand = t.randn((20, d_model), generator=g_r)
    V_rand = V_rand / V_rand.norm(dim=1, keepdim=True).clamp_min(1e-8)
    tr_diffs = ((Hf_tr[l] - Hc_tr[l]) @ V_rand.T).mean(dim=0)
    V_rand = V_rand * t.where(tr_diffs < 0.0, -1.0, 1.0)[:, None]

    # Bare stimuli comparison (Zou et al. Fig. 13 check)
    bv_pca, bthr_pca, _ = rl.fit_lat_pca(bHf_tr[l], bHc_tr[l])

    # Held-out pairwise accuracy (k/n_te)
    p_pca = int(((Hf_te[l] @ v_pca) > (Hc_te[l] @ v_pca)).sum())
    p_mean = int(((Hf_te[l] @ v_mean) > (Hc_te[l] @ v_mean)).sum())
    rand_accs = ((Hf_te[l] @ V_rand.T) > (Hc_te[l] @ V_rand.T)).float().mean(dim=0)
    p_rand_mean_pct = float(rand_accs.mean())
    p_rand_max_pct = float(rand_accs.max())
    p_bare = int(((bHf_te[l] @ bv_pca) > (bHc_te[l] @ bv_pca)).sum())

    # Held-out single-item accuracy (k / 2*n_te) and AUROC
    sf_pca, sc_pca = Hf_te[l] @ v_pca, Hc_te[l] @ v_pca
    s_pca = int((sf_pca > thr_pca).sum()) + int((sc_pca <= thr_pca).sum())
    auc_pca = rl.auroc(sf_pca.tolist(), sc_pca.tolist())

    bsf, bsc = bHf_te[l] @ bv_pca, bHc_te[l] @ bv_pca
    s_bare = int((bsf > bthr_pca).sum()) + int((bsc <= bthr_pca).sum())

    cos_pm = float(v_pca @ v_mean)
    tensors[f"v_pca_{l}"] = v_pca
    tensors[f"v_mean_{l}"] = v_mean
    tensors[f"d_mean_{l}"] = d_mean
    tensors[f"bv_pca_{l}"] = bv_pca

    rows.append({
        "layer": l,
        "pair_pca": p_pca, "pair_mean": p_mean,
        "rand_pct": round(100.0 * p_rand_mean_pct, 1),
        "rand_max_pct": round(100.0 * p_rand_max_pct, 1),
        "pair_bare": p_bare,
        "single_pca": s_pca, "single_bare": s_bare, "n_pairs": n_te, "n_items": 2 * n_te,
        "auc_pca": round(auc_pca, 4), "evr": round(evr, 4),
        "cos_pca_mean": round(cos_pm, 4), "d_norm": round(d_norm, 3),
        "thr_pca": round(thr_pca, 4), "thr_mean": round(thr_mean, 4),
    })

save_file(tensors, str(labkit.out("concept_vectors.safetensors")))

print("  L   LAT-PCA pair   MeanDiff pair  Rand20(al) mean/max  LAT single (n=40)  Bare single  PC1 evr  cos(P,M)   |d|")
shown = [1, 3, 5, 8, 12, 14, 16, 18, 20, 22, 24]
for r in rows:
    if r["layer"] in shown:
        rm_s = f"{r['rand_pct']:4.1f}% / {r['rand_max_pct']:5.1f}%"
        print(f"{r['layer']:3d}   {r['pair_pca']:2d}/{n_te:<11d} {r['pair_mean']:2d}/{n_te:<11d} "
              f"{rm_s:<20s} {r['single_pca']:2d}/{2*n_te:<15d} "
              f"{r['single_bare']:2d}/{2*n_te:<9d} {r['evr']:7.2f}  {r['cos_pca_mean']:+8.2f} {r['d_norm']:6.2f}")

best = max(rows, key=lambda r: (r["pair_pca"], r["single_pca"], r["evr"]))
mid_rows = [r for r in rows if r["layer"] in rl.SCAN_LAYERS]
mid_pair_avg = sum(r["pair_pca"] for r in mid_rows) / len(mid_rows)
bare_pair_avg = sum(r["pair_bare"] for r in mid_rows) / len(mid_rows)
rand_avg_pct = sum(r["rand_pct"] for r in rows) / len(rows)
rand_max_avg_pct = sum(r["rand_max_pct"] for r in rows) / len(rows)
rand_overall_max_pct = max(r["rand_max_pct"] for r in rows)
r_best_pair = rl.Rate(best["pair_pca"], n_te)
r_best_single = rl.Rate(best["single_pca"], 2 * n_te)
sha_same = sha_before == sha_after
sep_word = "separates" if (best["pair_pca"] >= int(0.8 * n_te) and 100.0 * r_best_pair.p > rand_avg_pct) else "does not clearly separate"
w_state = "unchanged" if sha_same else "CHANGED"

print(f"best LAT-PCA layer L{best['layer']}: pairwise {r_best_pair.fmt()}, single-item {r_best_single.fmt()}, "
      f"AUROC {best['auc_pca']:.3f}; 20-seed sign-aligned random mean {rand_avg_pct:.1f}% "
      f"(per-layer max avg {rand_max_avg_pct:.1f}%, overall max {rand_overall_max_pct:.1f}%) across all {n_layers} layers")
print(f"middle band L{rl.SCAN_LAYERS[0]}-L{rl.SCAN_LAYERS[-1]} mean pairwise: "
      f"LAT template {mid_pair_avg:.1f}/{n_te} vs bare stimuli {bare_pair_avg:.1f}/{n_te}")
print(f"weights sha256 {sha_before[:12]} before, {sha_after[:12]} after (identical: {sha_same}); hooks left {hooks_left}")
print(f"saved work/concept_vectors.safetensors ({len(tensors)} tensors)")
print(f"RESULT LAT-PCA {sep_word} held-out formal/casual pairs up to {r_best_pair.fmt()} "
      f"vs {rand_avg_pct:.1f}% sign-aligned random mean (single-item {r_best_single.fmt()}, "
      f"PC1 evr {best['evr']:.2f}, cos {best['cos_pca_mean']:+.2f}); weights {w_state} ({clock})")

rl.jdump("lat_read.json", {
    "model": rl.MODEL_INFO["repo"],
    "revision": rl.MODEL_INFO["revision"],
    "n_layers": n_layers,
    "d_model": d_model,
    "n_train_pairs": n_tr,
    "n_test_pairs": n_te,
    "best_layer": best["layer"],
    "best_pair": r_best_pair.to_dict(),
    "best_single": r_best_single.to_dict(),
    "rand_avg_pct": round(rand_avg_pct, 1),
    "rand_max_avg_pct": round(rand_max_avg_pct, 1),
    "rand_overall_max_pct": round(rand_overall_max_pct, 1),
    "cos_min": round(min(r["cos_pca_mean"] for r in rows), 4),
    "cos_max": round(max(r["cos_pca_mean"] for r in rows), 4),
    "mid_lat_pair_avg": round(mid_pair_avg, 2),
    "mid_bare_pair_avg": round(bare_pair_avg, 2),
    "sha256": sha_before[:12],
    "sha_same": sha_same,
    "hooks_left": hooks_left,
    "layers": rows,
})
