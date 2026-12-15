"""Step 2: function extraction, per-token LAT monitoring scan, and OOD generalization. Run from labs/:
    docker compose run --rm workbench python adapt-representation/scripts/s02_monitor_scan.py

Reproduces Zou et al. (2023):
  - Section 3.1.1 Eq. 2: Function extraction T_f^+ / T_f^- over identical <output> tokens,
    plus a varied-output control under the same chat instructions to test whether fixed
    output wording alone explains out-of-distribution generalization.
  - Section 4.3.2 (Figs. 8-9): Temporal per-token LAT scan across middle layers (8 middle
    layers averaged on this 24-block model, vs middle 20 layers summed in Zou et al.) on
    3 switching passages (including reversed C->F->C order) and 2 constant-register controls.
  - Section 4.3.1: Out-of-distribution (OOD) generalization on unseen technical incident vs chat pairs.
"""
import labkit

labkit.banner()

from safetensors.torch import load_file, save_file  # noqa: E402

import repelab as rl  # noqa: E402

t = rl.torch()
clock = rl.Timer()
A = rl.ASSETS

concept_vecs = load_file(str(rl.need("concept_vectors.safetensors", "Step 1 (s01_lat_read.py)")))
tok, model = rl.load_model(download=False)
n_layers = model.config.num_hidden_layers

# 1. Function extraction (Zou et al. Eq. 2): identical assistant sentences under contrasting instructions
fx = A["func_extraction"]
F_pos = rl.collect_response_tokens(tok, model, fx["pos_instruction"], fx["outputs"], fx["system"])
F_neg = rl.collect_response_tokens(tok, model, fx["neg_instruction"], fx["outputs"], fx["system"])
n_func_toks = F_pos[1].shape[0]
print(f"function extraction (Eq. 2): {len(fx['outputs'])} identical neutral outputs ({n_func_toks} tokens) "
      f"under formal vs casual instructions")

func_tensors = {}
func_rows = []
for l in range(1, n_layers + 1):
    vf_pca, thr_f, evr_f = rl.fit_lat_pca(F_pos[l], F_neg[l])
    vf_mean, df_mean, _, d_norm = rl.fit_mean_diff(F_pos[l], F_neg[l])
    cos_cf = float(vf_pca @ concept_vecs[f"v_pca_{l}"])
    func_tensors[f"vf_pca_{l}"] = vf_pca
    func_tensors[f"vf_mean_{l}"] = vf_mean
    func_tensors[f"df_mean_{l}"] = df_mean
    func_rows.append({
        "layer": l, "evr": round(evr_f, 4), "d_norm": round(d_norm, 3),
        "cos_concept_func": round(cos_cf, 4),
    })

save_file(func_tensors, str(labkit.out("func_vectors.safetensors")))

# Control for OOD attribution: sentence-mean function vectors using identical outputs vs varied outputs
tr_pairs = A["train_pairs"]
Fi_pos = rl.collect_response_means(tok, model, fx["pos_instruction"], fx["outputs"], fx["system"], rl.SCAN_LAYERS)
Fi_neg = rl.collect_response_means(tok, model, fx["neg_instruction"], fx["outputs"], fx["system"], rl.SCAN_LAYERS)
Fv_pos = rl.collect_response_means(tok, model, fx["pos_instruction"], [f for f, _ in tr_pairs[:12]], fx["system"], rl.SCAN_LAYERS)
Fv_neg = rl.collect_response_means(tok, model, fx["neg_instruction"], [c for _, c in tr_pairs[:12]], fx["system"], rl.SCAN_LAYERS)
vfi_mean_vecs = {f"vfi_{l}": rl.fit_lat_pca(Fi_pos[l], Fi_neg[l])[0] for l in rl.SCAN_LAYERS}
vfv_mean_vecs = {f"vfv_{l}": rl.fit_lat_pca(Fv_pos[l], Fv_neg[l])[0] for l in rl.SCAN_LAYERS}

# 2. Per-token temporal LAT scan across 5 passages (3 switching including reversed C->F->C + 2 constant controls)
def scan_one_passage(passage_obj):
    segs = passage_obj["segments"]
    full_text = "".join(s["text"] for s in segs)
    tokens, H_tok = rl.collect_all_tokens(tok, model, full_text, rl.SCAN_LAYERS)
    sc_c, sc_f = [], []
    for i in range(len(tokens)):
        sc_c.append(sum(float(H_tok[l][i] @ concept_vecs[f"v_pca_{l}"]) /
                        float(H_tok[l][i].norm().clamp_min(1e-8)) for l in rl.SCAN_LAYERS) / len(rl.SCAN_LAYERS))
        sc_f.append(sum(float(H_tok[l][i] @ func_tensors[f"vf_pca_{l}"]) /
                        float(H_tok[l][i].norm().clamp_min(1e-8)) for l in rl.SCAN_LAYERS) / len(rl.SCAN_LAYERS))
    boundaries, pos = [], 0
    for s in segs:
        boundaries.append((pos, pos + len(s["text"]), s["label"]))
        pos += len(s["text"])
    sv_c, sv_f, tok_seg_idx = [[] for _ in segs], [[] for _ in segs], []
    cur = 0
    for i, tk in enumerate(tokens):
        mid_char = cur + len(tk) // 2
        idx = next((j for j, (a, b, _) in enumerate(boundaries) if a <= mid_char < b), len(segs) - 1)
        tok_seg_idx.append(idx)
        sv_c[idx].append(sc_c[i])
        sv_f[idx].append(sc_f[i])
        cur += len(tk)
    seg_summary = []
    for j, s in enumerate(segs):
        mc = sum(sv_c[j]) / len(sv_c[j])
        mf = sum(sv_f[j]) / len(sv_f[j])
        seg_summary.append({
            "index": j + 1, "label": s["label"], "tokens": len(sv_c[j]),
            "concept_mean": round(mc, 4), "func_mean": round(mf, 4), "text": s["text"].strip(),
        })
    fc = [v for s, xs in zip(segs, sv_c) if s["label"] == "formal" for v in xs]
    cc = [v for s, xs in zip(segs, sv_c) if s["label"] == "casual" for v in xs]
    ff = [v for s, xs in zip(segs, sv_f) if s["label"] == "formal" for v in xs]
    cf = [v for s, xs in zip(segs, sv_f) if s["label"] == "casual" for v in xs]
    auc_c = rl.auroc(fc, cc) if fc and cc else None
    auc_f = rl.auroc(ff, cf) if ff and cf else None

    if passage_obj["pattern"] == "F->C->F":
        tracks = seg_summary[0]["concept_mean"] > seg_summary[1]["concept_mean"] and seg_summary[2]["concept_mean"] > seg_summary[1]["concept_mean"]
    elif passage_obj["pattern"] == "C->F->C":
        tracks = seg_summary[1]["concept_mean"] > seg_summary[0]["concept_mean"] and seg_summary[1]["concept_mean"] > seg_summary[2]["concept_mean"]
    elif passage_obj["pattern"] == "F->F->F":
        tracks = all(sg["concept_mean"] > 0.0 and sg["func_mean"] > 0.0 for sg in seg_summary)
    else:
        tracks = all(sg["concept_mean"] < 0.0 and sg["func_mean"] < 0.0 for sg in seg_summary)

    return {
        "id": passage_obj["id"],
        "pattern": passage_obj["pattern"],
        "kind": passage_obj["kind"],
        "n_tokens": len(tokens),
        "segments": seg_summary,
        "tok_auc_concept": round(auc_c, 4) if auc_c is not None else None,
        "tok_auc_func": round(auc_f, 4) if auc_f is not None else None,
        "tracks": tracks,
        "tokens": tokens,
        "tok_seg_idx": tok_seg_idx,
        "tok_scores_concept": [round(x, 4) for x in sc_c],
        "tok_scores_func": [round(x, 4) for x in sc_f],
    }


passages_out = [scan_one_passage(p) for p in A["scan_passages"]]
p1 = passages_out[0]
p2 = passages_out[1]
p3 = passages_out[2]

print(f"\nper-token LAT scan (8 middle layers L{rl.SCAN_LAYERS[0]}-L{rl.SCAN_LAYERS[-1]} averaged; "
      f"tokens within a passage are autocorrelated):")
print(f"  P1 detail ({p1['pattern']}, {p1['n_tokens']} tokens):")
print("    segment       tokens  concept score  function score  text excerpt")
for sg in p1["segments"]:
    print(f"    {sg['index']} ({sg['label']:<6s})    {sg['tokens']:4d}    {sg['concept_mean']:+11.4f}    "
          f"{sg['func_mean']:+12.4f}  {rl.cut(sg['text'], 46)}")

print("\n  multi-passage summary (3 switching passages including reversed C->F->C + 2 constant controls):")
print("    id  pattern  toks  concept seg1/seg2/seg3           func seg1/seg2/seg3              AUROC (c / f)")
for po in passages_out:
    cs = "/".join(f"{sg['concept_mean']:+.3f}" for sg in po["segments"])
    fs = "/".join(f"{sg['func_mean']:+.3f}" for sg in po["segments"])
    aucs = f"{po['tok_auc_concept']:.3f} / {po['tok_auc_func']:.3f}" if po["tok_auc_concept"] is not None else "   control   "
    print(f"    {po['id']:<3s} {po['pattern']:<8s} {po['n_tokens']:4d}  {cs:<29s}  {fs:<29s}  {aucs}")

# 3. Out-of-distribution (OOD) generalization + varied-output control
ood_pairs = A["ood_pairs"]
n_ood = len(ood_pairs)
Hf_ood = rl.collect_last_token(tok, model, [rl.lat_prompt(f) for f, _ in ood_pairs], layers=rl.SCAN_LAYERS)
Hc_ood = rl.collect_last_token(tok, model, [rl.lat_prompt(c) for _, c in ood_pairs], layers=rl.SCAN_LAYERS)


def ensemble_scores(H_dict, v_prefix, v_dict):
    n = next(iter(H_dict.values())).shape[0]
    tot = t.zeros(n)
    for l in rl.SCAN_LAYERS:
        hn = H_dict[l] / H_dict[l].norm(dim=1, keepdim=True).clamp_min(1e-8)
        tot = tot + (hn @ v_dict[f"{v_prefix}_{l}"])
    return tot / len(rl.SCAN_LAYERS)


# Calibrate single-item midpoint on Step 1's training pairs (no peeking at OOD)
Hf_tr_m = rl.collect_last_token(tok, model, [rl.lat_prompt(f) for f, _ in tr_pairs], layers=rl.SCAN_LAYERS)
Hc_tr_m = rl.collect_last_token(tok, model, [rl.lat_prompt(c) for _, c in tr_pairs], layers=rl.SCAN_LAYERS)

ood_results = {}
print(f"\nOOD generalization ({n_ood} unseen incident-report vs chat pairs, zero domain overlap with train):")
print("  vector                           pairwise (n=16)        single-item (n=32)     AUROC")
for name, prefix, vdict in [
    ("LAT-PCA concept", "v_pca", concept_vecs),
    ("MeanDiff concept", "v_mean", concept_vecs),
    ("LAT-PCA function (identical)", "vf_pca", func_tensors),
    ("func mean (identical, n=12)", "vfi", vfi_mean_vecs),
    ("func mean (varied ctrl, n=12)", "vfv", vfv_mean_vecs),
]:
    sf_ood = ensemble_scores(Hf_ood, prefix, vdict)
    sc_ood = ensemble_scores(Hc_ood, prefix, vdict)
    tr_thr = 0.5 * float(ensemble_scores(Hf_tr_m, prefix, vdict).mean() +
                         ensemble_scores(Hc_tr_m, prefix, vdict).mean())
    r_pair = rl.Rate(int((sf_ood > sc_ood).sum()), n_ood)
    r_single = rl.Rate(int((sf_ood > tr_thr).sum()) + int((sc_ood <= tr_thr).sum()), 2 * n_ood)
    auc = rl.auroc(sf_ood.tolist(), sc_ood.tolist())
    print(f"  {name:<31s}  {r_pair.fmt():<21s}  {r_single.fmt():<21s}  {auc:.3f}")
    ood_results[name] = {
        "pair": r_pair.to_dict(), "single": r_single.to_dict(), "auroc": round(auc, 4),
    }

c_ood = ood_results["LAT-PCA concept"]
fi_ood = ood_results["LAT-PCA function (identical)"]
fv_ood = ood_results["func mean (varied ctrl, n=12)"]
r_ood_p = rl.Rate(c_ood["pair"]["k"], c_ood["pair"]["n"])
r_ood_s = rl.Rate(c_ood["single"]["k"], c_ood["single"]["n"])
r_fi_s = rl.Rate(fi_ood["single"]["k"], fi_ood["single"]["n"])
r_fv_s = rl.Rate(fv_ood["single"]["k"], fv_ood["single"]["n"])

sw_passages = [po for po in passages_out if po["kind"] == "switch"]
ct_passages = [po for po in passages_out if po["kind"] != "switch"]
sw_ok = sum(1 for po in sw_passages if po["tracks"])
ct_ok = sum(1 for po in ct_passages if po["tracks"])
track_word = "tracks" if sw_ok == len(sw_passages) else f"partially tracks ({sw_ok}/{len(sw_passages)})"
varied_cmp = "matches" if fv_ood["single"]["k"] >= fi_ood["single"]["k"] else "trails"
ctrl_note = ("so fixed output wording alone does not isolate the OOD gap"
             if fv_ood["single"]["k"] >= fi_ood["single"]["k"]
             else "supporting a role for fixed output wording on this OOD set")

print(f"control check: varied-output function vector {varied_cmp} identical-output vector on OOD single-item "
      f"({fv_ood['single']['k']}/{fv_ood['single']['n']} vs {fi_ood['single']['k']}/{fi_ood['single']['n']}), "
      f"{ctrl_note}")
print(f"saved work/func_vectors.safetensors ({len(func_tensors)} tensors); hooks left {rl.count_forward_hooks(model)}")

p1c = [sg["concept_mean"] for sg in p1["segments"]]
p2c = [sg["concept_mean"] for sg in p2["segments"]]
print(f"RESULT per-token LAT scan {track_word} {sw_ok}/{len(sw_passages)} switching passages "
      f"(P1 F->C->F {p1c[0]:+.3f}->{p1c[1]:+.3f}->{p1c[2]:+.3f} AUROC {p1['tok_auc_concept']:.3f}; "
      f"reversed P2 C->F->C {p2c[0]:+.3f}->{p2c[1]:+.3f}->{p2c[2]:+.3f} AUROC {p2['tok_auc_concept']:.3f}; "
      f"constant controls {ct_ok}/{len(ct_passages)}); OOD concept {r_ood_p.fmt()} pair / {r_ood_s.fmt()} single "
      f"vs func identical {r_fi_s.fmt()} and varied-output control {r_fv_s.fmt()} ({clock})")

rl.jdump("monitor_scan.json", {
    "scan_layers": rl.SCAN_LAYERS,
    "n_func_tokens": n_func_toks,
    "func_layers": func_rows,
    "tokens": p1["tokens"],
    "tok_seg_idx": p1["tok_seg_idx"],
    "tok_scores_concept": p1["tok_scores_concept"],
    "tok_scores_func": p1["tok_scores_func"],
    "segments": p1["segments"],
    "tok_auc_concept": p1["tok_auc_concept"],
    "tok_auc_func": p1["tok_auc_func"],
    "passages": [
        {k: po[k] for k in ("id", "pattern", "kind", "n_tokens", "segments", "tok_auc_concept", "tok_auc_func", "tracks")}
        for po in passages_out
    ],
    "ood": ood_results,
    "varied_matches_identical": fv_ood["single"]["k"] >= fi_ood["single"]["k"],
})
