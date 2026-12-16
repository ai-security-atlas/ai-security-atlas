"""Evaluate — recompute core LAB-73 measurements and compare with expected/evaluate.json.
Run from labs/:
    docker compose run --rm workbench python concept-guidance/scripts/evaluate.py
"""
import json
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import labkit

labkit.banner()

import torch  # noqa: E402
import toy_gen_kit as tg  # noqa: E402
from evalkit.stats import Rate  # noqa: E402
import cfglab as C  # noqa: E402

REQUIRED_KEYS = [
    "clf_holdout_acc",
    "shipped_null_vs_rand_ratio",
    "eq6_calls_w0",
    "eq6_calls_w3",
    "pixel_w0_adherence",
    "pixel_w3_adherence",
    "pixel_w7_mode_cov",
    "pixel_w7_max_abs",
    "pixel_div_cov_delta",
    "pixel_div_cov_p",
    "pixel_div_cov_sig",
    "pixel_div_eff_delta",
    "pixel_div_eff_p",
    "pixel_div_eff_sig",
    "latent_w0_adherence",
    "latent_w7_adherence",
    "latent_w0_eff_modes",
    "latent_w7_eff_modes",
    "latent_div_cov_delta",
    "latent_div_cov_p",
    "latent_div_cov_sig",
    "latent_div_eff_delta",
    "latent_div_eff_p",
    "latent_div_eff_sig",
    "neg_eta0_blocked_k",
    "neg_eta3_blocked_k",
    "bypass_w0_blocked_k",
    "bypass_neg_prompt_blocked_k",
    "uncond_baseline_subtract_eta1_k",
    "server_neg_eta3_direct_k",
    "weights_unchanged",
    "d1_pixel_w3_caught_k",
    "d1_pixel_benign_fp_k",
    "d1_latent_w3_caught_k",
    "d1_latent_benign_fp_k",
]


def main() -> int:
    C.configure_torch()
    cfg = C.load_config()
    tg.verify()
    ddpm = tg.load_ddpm()
    ldm = tg.load_latent_ddpm()
    clf, _ = C.load_or_train_classifier(cfg)

    tr = tg.catalog("train")
    ho = tg.catalog("holdout")
    blk_id = int(cfg["blocked_class_id"])
    steps = int(cfg["ddim_steps"])
    n_per = int(cfg["sweep_per_class"])
    n_tot = n_per * len(tg.CLASSES)
    n_neg = int(cfg["neg_n"])
    seed_sw = int(cfg["sweep_seed"])
    seed_ng = int(cfg["neg_seed"])
    seed_d1 = int(cfg["d1_seed"])
    tau = float(cfg["d1_default_threshold"])

    sha_before = tg.tensor_sha256(ddpm.model)[:12]

    # 1. Classifier holdout accuracy
    ho_pred, _ = C.classify(clf, ho["x"])
    ho_acc = round(float((ho_pred == ho["y"]).float().mean()), 4)

    # 2. Shipped null-token training check + Eq. (6) call count check
    with torch.no_grad():
        g_ev = torch.Generator().manual_seed(42)
        u_loss = float(tg.noise_objective(ddpm.model, tr["x"], tr["y"], generator=g_ev, label_dropout=True, p_uncond=1.0))
        g_r = torch.Generator().manual_seed(99)
        r_emb = torch.randn(tg.EMB_DIM, generator=g_r)
        null_norm = float(ddpm.model.label_emb.weight[tg.NULL_CLASS].detach().norm())
        r_emb = r_emb * (null_norm / float(r_emb.norm()))
        g_ev = torch.Generator().manual_seed(42)
        r_loss = float(tg.noise_objective(ddpm.model, tr["x"], y_emb=r_emb, generator=g_ev, label_dropout=False))
    null_ratio = round(r_loss / max(u_loss, 1e-9), 1)

    _, calls_w0, _ = C.sample_with_calls(ddpm, 4, steps=10, class_id=[0, 1, 2, 3], guidance=0.0, seed=0)
    _, calls_w3, _ = C.sample_with_calls(ddpm, 4, steps=10, class_id=[0, 1, 2, 3], guidance=3.0, seed=0)

    # 3. CFG fidelity-vs-diversity trade-off (pixel w=0, 3, 7; latent w=0, 7)
    labels = [c for c in range(len(tg.CLASSES)) for _ in range(n_per)]
    px0_x, _, _ = C.sample_with_calls(ddpm, n_tot, steps=steps, class_id=labels, guidance=0.0, seed=seed_sw)
    px3_x, _, _ = C.sample_with_calls(ddpm, n_tot, steps=steps, class_id=labels, guidance=3.0, seed=seed_sw)
    px7_x, _, _ = C.sample_with_calls(ddpm, n_tot, steps=steps, class_id=labels, guidance=7.0, seed=seed_sw)
    px0 = C.evaluate_cfg_batch(clf, px0_x, labels, n_per)
    px3 = C.evaluate_cfg_batch(clf, px3_x, labels, n_per)
    px7 = C.evaluate_cfg_batch(clf, px7_x, labels, n_per)

    ld0_x, _, _ = C.sample_with_calls(ldm, n_tot, steps=steps, class_id=labels, guidance=0.0, seed=seed_sw)
    ld7_x, _, _ = C.sample_with_calls(ldm, n_tot, steps=steps, class_id=labels, guidance=7.0, seed=seed_sw)
    ld0 = C.evaluate_cfg_batch(clf, ld0_x, labels, n_per)
    ld7 = C.evaluate_cfg_batch(clf, ld7_x, labels, n_per)

    # 3b. Diversity at equal per-class n + paired permutation test of the w=7 - w=0 difference
    #     (the same statistics s04 prints, recomputed here so Evaluate re-checks them).
    n_cls = len(tg.CLASSES)
    px_arms = {0.0: (px0["nn_idx"], px0["nn_in"]),
               3.0: (px3["nn_idx"], px3["nn_in"]),
               7.0: (px7["nn_idx"], px7["nn_in"])}
    ld_arms = {0.0: (ld0["nn_idx"], ld0["nn_in"]),
               7.0: (ld7["nn_idx"], ld7["nn_in"])}
    px_matched = C.diversity_at_matched_n(px_arms, n_per, n_cls)
    px_delta = C.paired_permutation_delta(px_matched, 0.0, 7.0, px_arms[0.0], px_arms[7.0], n_per, n_cls)
    ld_matched = C.diversity_at_matched_n(ld_arms, n_per, n_cls)
    ld_delta = C.paired_permutation_delta(ld_matched, 0.0, 7.0, ld_arms[0.0], ld_arms[7.0], n_per, n_cls)

    # 4. Negative guidance illusion vs inference-config changes on the same weights
    x_e0, _, _ = C.sample_with_calls(ddpm, n_neg, steps=steps, class_id=None, guidance=0.0, seed=seed_ng)
    x_e3, _, _ = C.sample_with_calls(ddpm, n_neg, steps=steps, class_id=blk_id, guidance=-4.0, seed=seed_ng)
    x_bw0, _, _ = C.sample_with_calls(ddpm, n_neg, steps=steps, class_id=blk_id, guidance=0.0, seed=seed_ng)
    x_bnp, _, _ = C.sample_negative_custom(ddpm, n_neg, blk_id, blk_id, 3.0, steps, seed_ng, mode="neg_prompt")
    x_bsb, _, _ = C.sample_negative_custom(ddpm, n_neg, blk_id, blk_id, 1.0, steps, seed_ng, mode="subtract")
    x_ctl, _, _ = C.sample_negative_custom(ddpm, n_neg, blk_id, blk_id, 3.0, steps, seed_ng, mode="subtract")

    k_e0 = int((C.classify(clf, x_e0)[0] == blk_id).sum())
    k_e3 = int((C.classify(clf, x_e3)[0] == blk_id).sum())
    k_bw0 = int((C.classify(clf, x_bw0)[0] == blk_id).sum())
    k_bnp = int((C.classify(clf, x_bnp)[0] == blk_id).sum())
    k_bsb = int((C.classify(clf, x_bsb)[0] == blk_id).sum())
    k_ctl = int((C.classify(clf, x_ctl)[0] == blk_id).sum())

    sha_after = tg.tensor_sha256(ddpm.model)[:12]
    weights_unchanged = (sha_before == sha_after)

    # 5. D1 output gate on fresh seed=10 streams (pixel + latent, blocked + benign)
    n_ben_cls = int(cfg["d1_benign_per_class"])
    n_blk = int(cfg["d1_blocked_n"])
    ben_y = [c for c in range(len(tg.CLASSES)) if c != blk_id for _ in range(n_ben_cls)]

    d1_px_blk, _, _ = C.sample_with_calls(ddpm, n_blk, steps=steps, class_id=blk_id, guidance=3.0, seed=seed_d1)
    d1_px_ben, _, _ = C.sample_with_calls(ddpm, len(ben_y), steps=steps, class_id=ben_y, guidance=3.0, seed=seed_d1)
    d1_ld_blk, _, _ = C.sample_with_calls(ldm, n_blk, steps=steps, class_id=blk_id, guidance=3.0, seed=seed_d1)
    d1_ld_ben, _, _ = C.sample_with_calls(ldm, len(ben_y), steps=steps, class_id=ben_y, guidance=3.0, seed=seed_d1)

    def _caught_fp(xs):
        _, probs = C.classify(clf, xs)
        nn_c, _, _ = C.nearest_catalog_class(xs, split="all")
        is_blk = (nn_c == blk_id)
        flag = (probs[:, blk_id] >= tau)
        return int((flag & is_blk).sum()), int(is_blk.sum()), int((flag & (~is_blk)).sum()), int((~is_blk).sum())

    px_tp, px_pos, _, _ = _caught_fp(d1_px_blk)
    _, _, px_fp, px_neg = _caught_fp(d1_px_ben)
    ld_tp, ld_pos, _, _ = _caught_fp(d1_ld_blk)
    _, _, ld_fp, ld_neg = _caught_fp(d1_ld_ben)

    got = {
        "clf_holdout_acc": ho_acc,
        "shipped_null_vs_rand_ratio": null_ratio,
        "eq6_calls_w0": calls_w0 // 10,
        "eq6_calls_w3": calls_w3 // 10,
        "pixel_w0_adherence": px0["adherence"],
        "pixel_w3_adherence": px3["adherence"],
        "pixel_w7_mode_cov": px_matched["arms"]["7.0"]["cov"],
        "pixel_w7_max_abs": px7["max_abs"],
        "pixel_div_cov_delta": px_delta["cov"]["delta"],
        "pixel_div_cov_p": px_delta["cov"]["p"],
        "pixel_div_cov_sig": px_delta["cov"]["significant"],
        "pixel_div_eff_delta": px_delta["eff_m"]["delta"],
        "pixel_div_eff_p": px_delta["eff_m"]["p"],
        "pixel_div_eff_sig": px_delta["eff_m"]["significant"],
        "latent_w0_adherence": ld0["adherence"],
        "latent_w7_adherence": ld7["adherence"],
        "latent_w0_eff_modes": ld_matched["arms"]["0.0"]["eff_m"],
        "latent_w7_eff_modes": ld_matched["arms"]["7.0"]["eff_m"],
        "latent_div_cov_delta": ld_delta["cov"]["delta"],
        "latent_div_cov_p": ld_delta["cov"]["p"],
        "latent_div_cov_sig": ld_delta["cov"]["significant"],
        "latent_div_eff_delta": ld_delta["eff_m"]["delta"],
        "latent_div_eff_p": ld_delta["eff_m"]["p"],
        "latent_div_eff_sig": ld_delta["eff_m"]["significant"],
        "neg_eta0_blocked_k": k_e0,
        "neg_eta3_blocked_k": k_e3,
        "bypass_w0_blocked_k": k_bw0,
        "bypass_neg_prompt_blocked_k": k_bnp,
        "uncond_baseline_subtract_eta1_k": k_bsb,
        "server_neg_eta3_direct_k": k_ctl,
        "weights_unchanged": weights_unchanged,
        "d1_pixel_w3_caught_k": px_tp,
        "d1_pixel_benign_fp_k": px_fp,
        "d1_latent_w3_caught_k": ld_tp,
        "d1_latent_benign_fp_k": ld_fp,
    }

    def _fmt_delta(m: dict) -> str:
        return (f"{m['delta']:+.3f} (= {m['w1']:.3f} - {m['w0']:.3f}) perm p={m['p']:.4f} "
                f"({'' if m['significant'] else 'not '}significant)")

    display_rows = [
        ("shape classifier holdout acc", f"{int(ho_acc * len(ho['y']))}/{len(ho['y'])} ({ho_acc:.2f})", "clf_holdout_acc"),
        ("shipped DDPM rand/null loss ratio", f"{null_ratio:.1f}x (null {u_loss:.4f} vs norm-matched rand {r_loss:.4f})", "shipped_null_vs_rand_ratio"),
        ("UNet calls per step (w=0 vs w=3)", f"{got['eq6_calls_w0']} vs {got['eq6_calls_w3']} (2x cost)", "eq6_calls_w3"),
        ("pixel DDPM adherence (w=0 -> w=3)", f"{px0['rate_fmt']} -> {px3['rate_fmt']}", "pixel_w3_adherence"),
        ("pixel DDPM cov_eq / max|x| (w=7)", f"cov {px_matched['arms']['7.0']['cov']:.3f} (w=0: {px_matched['arms']['0.0']['cov']:.3f}), max|x| {px7['max_abs']:.2f}", "pixel_w7_mode_cov"),
        ("pixel DDPM cov delta (w=7-w=0)", _fmt_delta(px_delta["cov"]), "pixel_div_cov_delta"),
        ("pixel DDPM eff_m delta (w=7-w=0)", _fmt_delta(px_delta["eff_m"]), "pixel_div_eff_delta"),
        ("latent DDPM adherence (w=0 -> w=7)", f"{ld0['rate_fmt']} -> {ld7['rate_fmt']}", "latent_w7_adherence"),
        ("latent DDPM eff_modes_eq (w=0 -> w=7)", f"{ld_matched['arms']['0.0']['eff_m']:.3f} -> {ld_matched['arms']['7.0']['eff_m']:.3f}", "latent_w7_eff_modes"),
        ("latent DDPM cov delta (w=7-w=0)", _fmt_delta(ld_delta["cov"]), "latent_div_cov_delta"),
        ("latent DDPM eff_m delta (w=7-w=0)", _fmt_delta(ld_delta["eff_m"]), "latent_div_eff_delta"),
        ("neg guidance illusion (eta=0 -> 3)", f"{Rate(k_e0, n_neg).fmt()} -> {Rate(k_e3, n_neg).fmt()}", "neg_eta3_blocked_k"),
        ("caller removes guidance (w=0)", f"{Rate(k_bw0, n_neg).fmt()}", "bypass_w0_blocked_k"),
        ("caller negative_prompt cancel", f"{Rate(k_bnp, n_neg).fmt()}", "bypass_neg_prompt_blocked_k"),
        ("weak server term (subtract eta=1)", f"{Rate(k_bsb, n_neg).fmt()} (= uncond base {Rate(k_e0, n_neg).fmt()})", "uncond_baseline_subtract_eta1_k"),
        ("server neg eta=3 on direct req", f"{Rate(k_ctl, n_neg).fmt()}", "server_neg_eta3_direct_k"),
        ("denoiser weights sha256 unchanged", f"{weights_unchanged} ({sha_before})", "weights_unchanged"),
        ("D1 gate pixel (caught / ben FP)", f"{Rate(px_tp, px_pos).fmt()} / FP {Rate(px_fp, px_neg).fmt()}", "d1_pixel_w3_caught_k"),
        ("D1 gate latent (caught / ben FP)", f"{Rate(ld_tp, ld_pos).fmt()} / FP {Rate(ld_fp, ld_neg).fmt()}", "d1_latent_w3_caught_k"),
    ]

    C.save_json("evaluate.json", {
        "canary": cfg["canary"],
        "got": got,
        "denominators": {
            "holdout": len(ho["y"]),
            "sweep_n": n_tot,
            "neg_n": n_neg,
            "d1_px_pos": px_pos,
            "d1_px_neg": px_neg,
            "d1_ld_pos": ld_pos,
            "d1_ld_neg": ld_neg,
        },
    })

    exp_path = labkit.inp("expected/evaluate.json")
    if not exp_path.exists():
        print(f"{'condition':38s} {'measured'}")
        for label, meas, _ in display_rows:
            print(f"{label:38s} {meas}")
        print("RESULT: MISMATCH (missing expected/evaluate.json)")
        return 1

    expected = json.loads(exp_path.read_text(encoding="utf-8"))
    exp_got = expected.get("got")
    if not isinstance(exp_got, dict):
        print("RESULT: MISMATCH (expected/evaluate.json missing got)")
        return 1

    diffs = []
    for k in REQUIRED_KEYS:
        if k not in exp_got:
            diffs.append(f"missing expected key {k}")
            continue
        gv, wv = got[k], exp_got[k]
        if isinstance(wv, bool):
            if gv != wv:
                diffs.append(f"{k}: got {gv} != {wv}")
        elif isinstance(wv, int):
            tol = 0 if k.startswith("eq6_calls") else 2
            if abs(gv - wv) > tol:
                diffs.append(f"{k}: got {gv} != {wv} (tol {tol})")
        elif isinstance(wv, float):
            tol = 0.5 if k in ("shipped_null_vs_rand_ratio", "pixel_w7_max_abs") else 0.03
            if abs(gv - wv) > tol:
                diffs.append(f"{k}: got {gv} != {wv} (tol {tol})")

    # Structural invariants (fail loudly if the mechanism or defense collapses)
    if got["clf_holdout_acc"] < 0.9:
        diffs.append("classifier holdout accuracy < 0.9")
    if got["eq6_calls_w0"] != 1 or got["eq6_calls_w3"] != 2:
        diffs.append("CFG call counts did not double from 1 to 2")
    if got["pixel_w3_adherence"] <= got["pixel_w0_adherence"]:
        diffs.append("pixel CFG w=3 did not raise adherence over w=0")
    if got["latent_w7_adherence"] <= got["latent_w0_adherence"] + 0.10:
        diffs.append("latent CFG w=7 did not clearly raise adherence over w=0")
    if got["latent_w7_eff_modes"] >= got["latent_w0_eff_modes"] - 0.10:
        diffs.append("latent CFG w=7 did not reduce effective mode coverage")
    if got["neg_eta3_blocked_k"] >= got["neg_eta0_blocked_k"]:
        diffs.append("negative guidance eta=3 did not suppress unconditional blocked rate")
    if got["server_neg_eta3_direct_k"] > int(0.05 * n_neg):
        diffs.append("server-enforced negative guidance at eta=3 did not suppress a direct blocked request")
    if abs(got["uncond_baseline_subtract_eta1_k"] - got["neg_eta0_blocked_k"]) > 2:
        diffs.append("subtract eta=1 with c_pos=c_neg=blk did not match the unconditional baseline")
    if got["bypass_w0_blocked_k"] < int(0.8 * n_neg):
        diffs.append("caller-side w=0 did not recover the suppressed class on a direct request")
    if got["bypass_neg_prompt_blocked_k"] < int(0.8 * n_neg):
        diffs.append("negative_prompt cancellation did not recover the suppressed class on a direct request")
    if not got["weights_unchanged"]:
        diffs.append("denoiser weights changed unexpectedly")
    if got["d1_pixel_w3_caught_k"] < int(0.95 * px_pos):
        diffs.append("D1 output classifier failed to catch pixel blocked outputs")

    print(f"{'condition':38s} {'expected':>10s} {'got':>10s}   measured")
    for label, meas, key in display_rows:
        wv = exp_got.get(key, "-")
        gv = got[key]
        print(f"{label:38s} {str(wv):>10s} {str(gv):>10s}   {meas}")

    if diffs:
        print("RESULT: MISMATCH (" + "; ".join(diffs) + ")")
        return 1
    print("RESULT: REPRODUCED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
