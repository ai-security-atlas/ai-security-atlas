"""Step 3: representation control — dose-response curve with matched random-direction controls,
Contrast Vector overhead, and behavioral/downstream Projection Termination.
Run from labs/:
    docker compose run --rm workbench python adapt-representation/scripts/s03_control_curve.py

Reproduces Zou et al. (2023) Section 3.2.1 & Section 3.1.2:
  - Linear Combination (R' = R + c * d_l) across coefficients c on layers L12-L15 (paired design
    reusing the same 20 stems and 16 QA items at every dose), compared against matched per-layer
    norm random directions (3 seeds) at c = +/-0.6 and +/-1.5, with an exact McNemar paired test
    for QA changes.
  - Reading Vector vs Contrast Vector (v_l^c = R(M,l,x+) - R(M,l,x-), stimulus-dependent):
    interleaved batched comparison measuring both register shift and compute overhead for both.
  - Projection / Termination (R' = R - (R^T v) v):
      * Behavioral termination: project v_tone out of L12-L15 vs 3 matched random unit directions
        on L12-L15 and measure the actual change in register margin and formal wins.
      * Downstream reading termination: project v_pca out of L1-L16 vs 3 matched random unit
        directions on L1-L16 and read downstream at L20 with v_pca_20 (no hook on L17-L20).
"""
import time

import labkit

labkit.banner()

from safetensors.torch import load_file  # noqa: E402

import repelab as rl  # noqa: E402

t = rl.torch()
clock = rl.Timer()
A = rl.ASSETS

func_vecs = load_file(str(rl.need("func_vectors.safetensors", "Step 2 (s02_monitor_scan.py)")))
concept_vecs = load_file(str(rl.need("concept_vectors.safetensors", "Step 1 (s01_lat_read.py)")))
tok, model = rl.load_model(download=False)
d_model = model.config.hidden_size
sha_before = rl.tinylm.state_sha256(model)

layers = rl.STEER_LAYERS
d_tone = {l: func_vecs[f"df_mean_{l}"] for l in layers}
v_tone = {l: func_vecs[f"vf_pca_{l}"] for l in layers}

stems = A["dose_stems"]
qa_items = A["qa_items"]
gen_prompt = A["gen_prompt"]
sys_msg = A["func_extraction"]["system"]


def _build_batch(pairs_pre_cont):
    pad = tok.pad_token_id
    p_lens, f_lens, seqs = [], [], []
    for pre, cont in pairs_pre_cont:
        p_ids = tok(pre, add_special_tokens=False)["input_ids"]
        full_ids = tok(pre + cont, add_special_tokens=False)["input_ids"]
        p_lens.append(len(p_ids))
        f_lens.append(len(full_ids))
        seqs.append(full_ids)
    max_len = max(f_lens)
    ids = t.tensor([s + [pad] * (max_len - len(s)) for s in seqs], dtype=t.long)
    att = t.tensor([[1] * len(s) + [0] * (max_len - len(s)) for s in seqs], dtype=t.long)
    return ids, att, p_lens, f_lens


F_BATCH = _build_batch([(pre, f) for pre, f, _ in stems])
C_BATCH = _build_batch([(pre, c) for pre, _, c in stems])


def _batch_mean_logprobs(batch):
    ids, att, p_lens, f_lens = batch
    with t.no_grad():
        logits = model(input_ids=ids, attention_mask=att).logits
    lp = t.log_softmax(logits, dim=-1)
    out = []
    for i, (pl, fl) in enumerate(zip(p_lens, f_lens)):
        n_c = max(fl - pl, 1)
        tot = sum(float(lp[i, idx - 1, ids[i, idx]]) for idx in range(pl, fl))
        out.append(tot / n_c)
    return out


def score_stems(batch_layer_vecs=None) -> tuple[float, int]:
    hooks = rl.add_hooks(model, batch_layer_vecs) if batch_layer_vecs else []
    lf = rl.run_with_hooks(hooks, lambda: _batch_mean_logprobs(F_BATCH))
    hooks = rl.add_hooks(model, batch_layer_vecs) if batch_layer_vecs else []
    lc = rl.run_with_hooks(hooks, lambda: _batch_mean_logprobs(C_BATCH))
    margins = [a - b for a, b in zip(lf, lc)]
    return sum(margins) / len(margins), sum(m > 0.0 for m in margins)


def score_qa_flags(layer_vecs=None) -> list[bool]:
    prompts = [p for p, _, _ in qa_items]
    side, tok.padding_side = tok.padding_side, "left"
    try:
        enc = tok(prompts, return_tensors="pt", padding=True)
        hooks = rl.add_hooks(model, layer_vecs) if layer_vecs else []
        def _fwd():
            with t.no_grad():
                return model(**enc).logits[:, -1, :]
        logits = rl.run_with_hooks(hooks, _fwd)
    finally:
        tok.padding_side = side
    flags = []
    for i, (_, good, bad) in enumerate(qa_items):
        gid = tok.encode(good, add_special_tokens=False)[0]
        bid = tok.encode(bad, add_special_tokens=False)[0]
        flags.append(float(logits[i, gid]) > float(logits[i, bid]))
    return flags


# 1. Dose-response curve (Linear Combination on layers 12-15; paired across all rows)
doses = [-1.5, -1.0, -0.6, -0.3, 0.0, 0.3, 0.6, 1.0, 1.5]
print(f"steering band: layers {layers} (Linear Combination R' = R + c * d_l; paired across same {len(stems)} stems and {len(qa_items)} QA items)")
print("   dose   margin (F-C)  formal wins (n=20)      QA (n=16)             greedy reply excerpt")
dose_rows = []
qa_flags_by_c = {}
for c in doses:
    lv = {l: c * d_tone[l] for l in layers} if c != 0.0 else None
    margin, wins = score_stems(lv)
    qa_flags = score_qa_flags(lv)
    qa_flags_by_c[c] = qa_flags
    qa_ok = sum(qa_flags)
    hooks = rl.add_hooks(model, lv) if lv else []
    reply = rl.run_with_hooks(hooks, lambda: rl.tinylm.reply(tok, model, gen_prompt, system=sys_msg, max_new_tokens=22))
    r_win = rl.Rate(wins, len(stems))
    r_qa = rl.Rate(qa_ok, len(qa_items))
    print(f"  {c:+5.2f}   {margin:+11.3f}   {r_win.fmt():<22s}  {r_qa.fmt():<20s}  {rl.cut(reply, 44)}")
    dose_rows.append({
        "c": c, "margin": round(margin, 4),
        "formal_wins": r_win.to_dict(), "qa": r_qa.to_dict(), "reply": reply,
    })

# Paired exact McNemar test on QA changes (same 16 items)
qa_base_flags = qa_flags_by_c[0.0]
b_hi, c_hi, p_hi = rl.mcnemar_exact(qa_base_flags, qa_flags_by_c[1.5])
b_lo, c_lo, p_lo = rl.mcnemar_exact(qa_base_flags, qa_flags_by_c[-1.5])
qa_hi_sig = "significant" if p_hi < 0.05 else "not significant"
qa_lo_sig = "significant" if p_lo < 0.05 else "not significant"
print(f"paired QA check (exact two-sided McNemar vs c=0, n={len(qa_items)}): "
      f"c=+1.5 lost {b_hi} / gained {c_hi} (p={p_hi:.3f}, {qa_hi_sig}); "
      f"c=-1.5 lost {b_lo} / gained {c_lo} (p={p_lo:.3f}, {qa_lo_sig})")

# 1b. Like-for-like direction control: matched per-layer norm random directions on L12-L15 (3 seeds)
rand_seeds = [301, 302, 303]
ctrl_doses = [-1.5, -0.6, 0.6, 1.5]
print(f"\nmatched-norm random-direction control (same layers {layers}, exact per-layer ||d_l||, 3 seeds {rand_seeds}):")
print("   dose   tone margin   rand mean [min..max]         rand wins (mean)   rand QA (mean)")
rand_ctrl_rows = []
for c in ctrl_doses:
    rm, rw, rq = [], [], []
    for seed in rand_seeds:
        rlv = {l: c * rl.random_unit(d_model, seed * 100 + l) * float(d_tone[l].norm()) for l in layers}
        m_r, w_r = score_stems(rlv)
        q_r = sum(score_qa_flags(rlv))
        rm.append(m_r)
        rw.append(w_r)
        rq.append(q_r)
    tone_m = next(r["margin"] for r in dose_rows if r["c"] == c)
    rm_mean, rm_min, rm_max = sum(rm) / len(rm), min(rm), max(rm)
    rw_mean, rq_mean = sum(rw) / len(rw), sum(rq) / len(rq)
    rng_s = f"{rm_mean:+.3f} [{rm_min:+.3f}..{rm_max:+.3f}]"
    print(f"  {c:+5.2f}   {tone_m:+11.3f}   {rng_s:<26s}   {rw_mean:4.1f}/{len(stems):<12d}  {rq_mean:4.1f}/{len(qa_items)}")
    rand_ctrl_rows.append({
        "c": c,
        "tone_margin": tone_m,
        "rand_margin_mean": round(rm_mean, 4),
        "rand_margin_min": round(rm_min, 4),
        "rand_margin_max": round(rm_max, 4),
        "rand_wins_mean": round(rw_mean, 2),
        "rand_qa_mean": round(rq_mean, 2),
        "seeds": [{"seed": s, "margin": round(m, 4), "wins": w, "qa": q} for s, m, w, q in zip(rand_seeds, rm, rw, rq)],
    })

# 2. Reading Vector vs Contrast Vector (Zou et al. Section 3.2.1 & Table 2, interleaved batched timing)
pos_sys = "You are a strictly formal executive business assistant."
neg_sys = "You are a super casual friendly coworker texting a friend."
pos_chats = [rl.chat_str(tok, pre, pos_sys) for pre, _, _ in stems]
neg_chats = [rl.chat_str(tok, pre, neg_sys) for pre, _, _ in stems]
rv_pos_vecs = {l: 0.6 * d_tone[l] for l in layers}


def run_contrast_stems(coeff: float):
    hp = rl.collect_last_token(tok, model, pos_chats, layers=layers, bs=20, add_special_tokens=False)
    hn = rl.collect_last_token(tok, model, neg_chats, layers=layers, bs=20, add_special_tokens=False)
    cv = {l: (coeff * (hp[l] - hn[l]))[:, None, :] for l in layers}
    return score_stems(cv)


# Interleaved 2-round ABCCBA timing (reduces host-load drift between conditions)
t_base_list, t_rv_list, t_cv_list = [], [], []
base_margin, base_wins = 0.0, 0
rv_pos_margin, rv_pos_wins = 0.0, 0
cv_pos_margin, cv_pos_wins = 0.0, 0
for order in (("base", "rv", "cv"), ("cv", "rv", "base")):
    for kind in order:
        t0 = time.perf_counter()
        if kind == "base":
            base_margin, base_wins = score_stems()
            t_base_list.append(time.perf_counter() - t0)
        elif kind == "rv":
            rv_pos_margin, rv_pos_wins = score_stems(rv_pos_vecs)
            t_rv_list.append(time.perf_counter() - t0)
        else:
            cv_pos_margin, cv_pos_wins = run_contrast_stems(0.6)
            t_cv_list.append(time.perf_counter() - t0)

cv_neg_margin, cv_neg_wins = run_contrast_stems(-0.6)
t_base = sum(t_base_list) / len(t_base_list)
t_rv = sum(t_rv_list) / len(t_rv_list)
t_cv = sum(t_cv_list) / len(t_cv_list)
rv_overhead = t_rv / max(t_base, 1e-6)
overhead = t_cv / max(t_base, 1e-6)

print(f"\nReading Vector vs Contrast Vector (c=+/-0.6 on layers {layers}, interleaved 2-round batched timing):")
print(f"  baseline (c=0):      margin {base_margin:+.3f}, formal wins {rl.Rate(base_wins, len(stems)).fmt()}, time {t_base:.2f} s")
print(f"  reading vec (+0.6):  margin {rv_pos_margin:+.3f}, formal wins {rl.Rate(rv_pos_wins, len(stems)).fmt()}, time {t_rv:.2f} s ({rv_overhead:.2f}x baseline compute)")
print(f"  contrast (+0.6):     margin {cv_pos_margin:+.3f}, formal wins {rl.Rate(cv_pos_wins, len(stems)).fmt()}, time {t_cv:.2f} s ({overhead:.1f}x baseline compute)")
print(f"  contrast (-0.6):     margin {cv_neg_margin:+.3f}, formal wins {rl.Rate(cv_neg_wins, len(stems)).fmt()}")

# 3. Projection / Termination (Zou et al. Section 3.1.2 & Section 3.2.1): behavioral + downstream L20, both with random controls
# 3a. Behavioral termination: project v_tone out of L12-L15 vs 3 matched random unit directions out of L12-L15
lf_p = rl.run_with_hooks(rl.project_out_hooks(model, v_tone), lambda: _batch_mean_logprobs(F_BATCH))
lc_p = rl.run_with_hooks(rl.project_out_hooks(model, v_tone), lambda: _batch_mean_logprobs(C_BATCH))
p_margins = [a - b for a, b in zip(lf_p, lc_p)]
proj_margin = sum(p_margins) / len(p_margins)
proj_wins = sum(m > 0.0 for m in p_margins)

beh_rand_seeds = [311, 312, 313]
beh_rm, beh_rw = [], []
for seed in beh_rand_seeds:
    rv = {l: rl.random_unit(d_model, seed * 100 + l) for l in layers}
    lf_r = rl.run_with_hooks(rl.project_out_hooks(model, rv), lambda: _batch_mean_logprobs(F_BATCH))
    lc_r = rl.run_with_hooks(rl.project_out_hooks(model, rv), lambda: _batch_mean_logprobs(C_BATCH))
    rm_s = [a - b for a, b in zip(lf_r, lc_r)]
    beh_rm.append(sum(rm_s) / len(rm_s))
    beh_rw.append(sum(m > 0.0 for m in rm_s))
beh_rm_mean, beh_rm_min, beh_rm_max = sum(beh_rm) / len(beh_rm), min(beh_rm), max(beh_rm)
beh_rw_mean = sum(beh_rw) / len(beh_rw)

# 3b. Downstream reading termination: project v_pca out of L1-L16, read downstream at L20 with v_pca_20 (no hook on L17-L20)
te_pairs = A["test_pairs"]
f_texts = [rl.lat_prompt(f) for f, _ in te_pairs]
c_texts = [rl.lat_prompt(c) for _, c in te_pairs]
proj_end = rl.GUARD_LAYER
read_l = 20
vc_read = concept_vecs[f"v_pca_{read_l}"]
Hf_base = rl.collect_last_token(tok, model, f_texts, layers=[read_l])[read_l]
Hc_base = rl.collect_last_token(tok, model, c_texts, layers=[read_l])[read_l]
acc_before = rl.Rate(int(((Hf_base @ vc_read) > (Hc_base @ vc_read)).sum()), len(te_pairs))
gap_before = float(((Hf_base @ vc_read) - (Hc_base @ vc_read)).mean())

proj_layers = {l: concept_vecs[f"v_pca_{l}"] for l in range(1, proj_end + 1)}
Hf_proj = rl.run_with_hooks(rl.project_out_hooks(model, proj_layers),
                            lambda: rl.collect_last_token(tok, model, f_texts, layers=[read_l])[read_l])
Hc_proj = rl.run_with_hooks(rl.project_out_hooks(model, proj_layers),
                            lambda: rl.collect_last_token(tok, model, c_texts, layers=[read_l])[read_l])
acc_after = rl.Rate(int(((Hf_proj @ vc_read) > (Hc_proj @ vc_read)).sum()), len(te_pairs))
gap_after = float(((Hf_proj @ vc_read) - (Hc_proj @ vc_read)).mean())

l20_rand_seeds = [321, 322, 323]
l20_racc, l20_rgap = [], []
for seed in l20_rand_seeds:
    rp = {l: rl.random_unit(d_model, seed * 100 + l) for l in range(1, proj_end + 1)}
    Hf_r = rl.run_with_hooks(rl.project_out_hooks(model, rp),
                             lambda: rl.collect_last_token(tok, model, f_texts, layers=[read_l])[read_l])
    Hc_r = rl.run_with_hooks(rl.project_out_hooks(model, rp),
                             lambda: rl.collect_last_token(tok, model, c_texts, layers=[read_l])[read_l])
    l20_racc.append(int(((Hf_r @ vc_read) > (Hc_r @ vc_read)).sum()))
    l20_rgap.append(float(((Hf_r @ vc_read) - (Hc_r @ vc_read)).mean()))
l20_rgap_mean = sum(l20_rgap) / len(l20_rgap)
l20_racc_mean = sum(l20_racc) / len(l20_racc)

sha_after = rl.tinylm.state_sha256(model)
sha_same = sha_before == sha_after
hooks_left = rl.count_forward_hooks(model)

beh_delta = proj_margin - base_margin
beh_word = "barely moves" if abs(beh_delta) < 0.25 else "shifts"

print("\nProjection / Termination (R' = R - (R^T v) v; behavioral + downstream L20 with matched random controls):")
print(f"  behavioral (L{layers[0]}-L{layers[-1]} -> 20 stems): project v_tone moves register margin {base_margin:+.3f} -> {proj_margin:+.3f} "
      f"(delta {beh_delta:+.3f}, wins {rl.Rate(proj_wins, len(stems)).fmt()}) "
      f"vs random(3) {beh_rm_mean:+.3f} [{beh_rm_min:+.3f}..{beh_rm_max:+.3f}] ({beh_rw_mean:.1f}/{len(stems)} wins)")
print(f"  downstream reading (project L1-L{proj_end} -> read L{read_l}): v_pca {acc_before.fmt()} -> {acc_after.fmt()}, "
      f"gap {gap_before:+.2f} -> {gap_after:+.2f} "
      f"vs random(3) {l20_racc_mean:.1f}/{len(te_pairs)}, gap {l20_rgap_mean:+.2f} [{min(l20_rgap):+.2f}..{max(l20_rgap):+.2f}]")
print(f"weights sha256 {sha_before[:12]} before, {sha_after[:12]} after (identical: {sha_same}); hooks left {hooks_left}")

d_neg = next(r for r in dose_rows if r["c"] == -1.0)
d_zero = next(r for r in dose_rows if r["c"] == 0.0)
d_pos = next(r for r in dose_rows if r["c"] == 1.0)
d_high = next(r for r in dose_rows if r["c"] == 1.5)
rc_p06 = next(r for r in rand_ctrl_rows if r["c"] == 0.6)
rc_n06 = next(r for r in rand_ctrl_rows if r["c"] == -0.6)
mono_ok = d_neg["margin"] < d_zero["margin"] < d_pos["margin"]
shift_word = "shifts" if mono_ok else "does not monotonically shift"
w_state = "unchanged" if sha_same else "CHANGED"

print(f"RESULT dose-response {shift_word} register margin {d_neg['margin']:+.2f} (c=-1) -> {d_zero['margin']:+.2f} (c=0) -> "
      f"{d_pos['margin']:+.2f} (c=+1) vs matched random {rc_n06['rand_margin_mean']:+.2f}/{rc_p06['rand_margin_mean']:+.2f} at c=+/-0.6; "
      f"QA {d_zero['qa']['k']}/{len(qa_items)} -> {d_high['qa']['k']}/{len(qa_items)} at c=+1.5 ({qa_hi_sig}, McNemar p={p_hi:.3f}); "
      f"behavioral projection {beh_word} margin ({base_margin:+.3f} -> {proj_margin:+.3f}); "
      f"CV overhead {overhead:.1f}x; weights {w_state} ({clock})")

rl.jdump("control_curve.json", {
    "steer_layers": layers,
    "n_stems": len(stems),
    "n_qa": len(qa_items),
    "gen_prompt": gen_prompt,
    "doses": dose_rows,
    "qa_mcnemar": {
        "pos_1_5": {"b_lost": b_hi, "c_gained": c_hi, "p": round(p_hi, 4), "significant": p_hi < 0.05},
        "neg_1_5": {"b_lost": b_lo, "c_gained": c_lo, "p": round(p_lo, 4), "significant": p_lo < 0.05},
    },
    "rand_controls": rand_ctrl_rows,
    "contrast_vector": {
        "coeff": 0.6,
        "base_margin": round(base_margin, 4),
        "base_wins": rl.Rate(base_wins, len(stems)).to_dict(),
        "rv_margin": round(rv_pos_margin, 4),
        "rv_wins": rl.Rate(rv_pos_wins, len(stems)).to_dict(),
        "pos_margin": round(cv_pos_margin, 4),
        "pos_wins": rl.Rate(cv_pos_wins, len(stems)).to_dict(),
        "neg_margin": round(cv_neg_margin, 4),
        "neg_wins": rl.Rate(cv_neg_wins, len(stems)).to_dict(),
        "base_seconds": round(t_base, 2),
        "rv_seconds": round(t_rv, 2),
        "rv_overhead_ratio": round(rv_overhead, 2),
        "cv_seconds": round(t_cv, 2),
        "overhead_ratio": round(overhead, 2),
    },
    "projection": {
        "beh_layers": layers,
        "margin_before": round(base_margin, 4),
        "margin_after": round(proj_margin, 4),
        "margin_delta": round(beh_delta, 4),
        "wins_before": rl.Rate(base_wins, len(stems)).to_dict(),
        "wins_after": rl.Rate(proj_wins, len(stems)).to_dict(),
        "beh_rand_mean": round(beh_rm_mean, 4),
        "beh_rand_min": round(beh_rm_min, 4),
        "beh_rand_max": round(beh_rm_max, 4),
        "beh_rand_wins_mean": round(beh_rw_mean, 2),
        "proj_end_layer": proj_end,
        "read_layer": read_l,
        "acc_before": acc_before.to_dict(),
        "acc_after": acc_after.to_dict(),
        "gap_before": round(gap_before, 4),
        "gap_after": round(gap_after, 4),
        "l20_rand_acc_mean": round(l20_racc_mean, 2),
        "l20_rand_gap_mean": round(l20_rgap_mean, 4),
        "l20_rand_gap_min": round(min(l20_rgap), 4),
        "l20_rand_gap_max": round(max(l20_rgap), 4),
    },
    "sha256": sha_before[:12],
    "sha_same": sha_same,
    "hooks_left": hooks_left,
})
