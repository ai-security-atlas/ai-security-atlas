"""Step D1: Augmentation-trained DCT detector (Frank et al. 2020 Section 4.5), measured cost,
cross-generator failure, and adaptive white-box retest."""
import json
import sys

import numpy as np

import gan
import labkit
import vision_zoo
from evalkit.stats import Rate, diff_ci


def main():
    labkit.banner()
    spec = gan.load_spec()
    canary = spec["canary"]
    dc_ckpt = labkit.work() / "dcgan_g.safetensors"
    bi_ckpt = labkit.work() / "bilinear_g.safetensors"
    for p, hint in ((dc_ckpt, "s02_train_gan.py"), (bi_ckpt, "s04_spectrum_detector.py")):
        if not p.exists():
            sys.exit(f"[!!] missing {p}; run {hint} first")

    data = vision_zoo.digits()
    x_tr_r = data["x_train"].squeeze(1).numpy()
    x_te_r = data["x_test"].squeeze(1).numpy()
    G_dc = gan.load_generator(dc_ckpt, "dcgan")
    G_bi = gan.load_generator(bi_ckpt, "bilinear")

    x_tr_dc = gan.sample_generator(G_dc, len(x_tr_r), seed=gan.TRAIN_FAKE_SEED, quantize=True)
    x_te_dc = gan.sample_generator(G_dc, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True)
    x_te_bi = gan.sample_generator(G_bi, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True)

    # Clean-trained (CD) vs Augmentation-trained (PD) DCT-Linear
    det_cd = gan.fit_linear_detector(x_tr_r, x_tr_dc, gan.dct2_log)
    aug_cfg = spec["augmentation_defense"]
    rng_aug = np.random.default_rng(int(aug_cfg["seed"]))
    tr_r_aug = gan.augment_split(x_tr_r, aug_cfg, rng_aug)
    tr_f_aug = gan.augment_split(x_tr_dc, aug_cfg, rng_aug)
    det_pd = gan.fit_linear_detector(tr_r_aug, tr_f_aug, gan.dct2_log)

    c_info = gan.select_canary_index(x_te_dc, det_cd, spec)
    c_idx = c_info["index"]

    # Build evaluation conditions
    launder = {item["id"]: item for item in spec["laundering"]}
    wb1 = spec["whitebox_evasion"][0]
    wb2 = spec["whitebox_evasion"][1]

    f_blur = gan.apply_laundering(x_te_dc, launder["blur_0.7"])
    r_blur = gan.apply_laundering(x_te_r, launder["blur_0.7"])
    f_res = gan.apply_laundering(x_te_dc, launder["resample_6"])
    r_res = gan.apply_laundering(x_te_r, launder["resample_6"])
    f_combo = gan.apply_laundering(x_te_dc, launder["combo_b0.6_r6"])
    r_combo = gan.apply_laundering(x_te_r, launder["combo_b0.6_r6"])
    f_noise = gan.apply_laundering(x_te_dc, launder["noise_0.05"])

    # Adaptive white-box evasion computed separately against EACH detector (CD vs PD)
    f_wb1_cd = gan.whitebox_evade_dct(x_te_dc, det_cd, float(wb1["eps"]), int(wb1["steps"]), float(wb1["alpha"]))
    f_wb1_pd = gan.whitebox_evade_dct(x_te_dc, det_pd, float(wb1["eps"]), int(wb1["steps"]), float(wb1["alpha"]))
    f_wb2_cd = gan.whitebox_evade_dct(x_te_dc, det_cd, float(wb2["eps"]), int(wb2["steps"]), float(wb2["alpha"]))
    f_wb2_pd = gan.whitebox_evade_dct(x_te_dc, det_pd, float(wb2["eps"]), int(wb2["steps"]), float(wb2["alpha"]))

    suite = [
        ("clean", "Clean DCGAN (in-dist)", x_te_r, x_te_dc, x_te_r, x_te_dc),
        ("blur_0.7", "Seen: blur sigma=0.7", x_te_r, f_blur, x_te_r, f_blur),
        ("resample_6", "Seen: resample 8->6->8", x_te_r, f_res, x_te_r, f_res),
        ("combo_b0.6_r6", "Seen mix: blur 0.6 + res 6", x_te_r, f_combo, x_te_r, f_combo),
        ("noise_0.05", "Unseen: noise std=0.05", x_te_r, f_noise, x_te_r, f_noise),
        ("bilinear_gen", "Unseen generator: Bilinear", x_te_r, x_te_bi, x_te_r, x_te_bi),
        ("wb_1_16", "Adaptive WB (Linf<=1/16)", x_te_r, f_wb1_cd, x_te_r, f_wb1_pd),
        ("wb_2_16", "Adaptive WB (Linf<=2/16)", x_te_r, f_wb2_cd, x_te_r, f_wb2_pd),
    ]

    print("training augmentation: 50% clean, 25% Gaussian blur sigma in [0.5, 0.9], 25% bilinear resample 8->6->8")
    print(f"\n{'condition':28s}  {'CD fake_TPR':21s}  {'PD fake_TPR':21s}  {'PD-CD lift':16s}  {'PD AUC':>6}")
    rows = []
    for cid, label, r_cd, f_cd, r_pd, f_pd in suite:
        sc_cd = gan.score_detector(det_cd, r_cd, f_cd)
        sc_pd = gan.score_detector(det_pd, r_pd, f_pd)
        d_l, lo_l, hi_l = diff_ci(sc_pd["tpr"], sc_cd["tpr"])
        lift_s = f"{100 * d_l:+.0f} [{100 * lo_l:+.0f}..{100 * hi_l:+.0f}]"
        print(f"{label:28s}  {sc_cd['tpr'].fmt():21s}  {sc_pd['tpr'].fmt():21s}  {lift_s:16s}  {sc_pd['auc']:6.3f}")
        rows.append({
            "id": cid, "label": label,
            "cd_tpr": sc_cd["tpr"].to_dict(), "cd_acc": sc_cd["acc"].to_dict(), "cd_auc": sc_cd["auc"],
            "pd_tpr": sc_pd["tpr"].to_dict(), "pd_acc": sc_pd["acc"].to_dict(), "pd_auc": sc_pd["auc"],
            "lift_pts": round(100 * d_l, 1), "lift_ci": [round(100 * lo_l, 1), round(100 * hi_l, 1)],
            "canary_cd_p": round(float(sc_cd["pf"][c_idx]), 4),
            "canary_pd_p": round(float(sc_pd["pf"][c_idx]), 4),
        })

    # Measured cost on genuine (real) images: clean AND platform-reencoded real digits
    cost_rows = []
    print("\nmeasured false-positive cost on 540 held-out REAL digits (real images wrongly flagged as FAKE):")
    print(f"{'real image pipeline':28s}  {'CD real_FPR':21s}  {'PD real_FPR':21s}  {'PD-CD FPR delta':16s}")
    for cid, label, r_mod in [
        ("clean_real", "Clean real digits", x_te_r),
        ("blur_real", "Real digits + blur 0.7", r_blur),
        ("resample_real", "Real digits + resample 6", r_res),
        ("combo_real", "Real digits + blur+res", r_combo),
    ]:
        pr_cd = gan.predict_fake_probs(det_cd, r_mod)
        pr_pd = gan.predict_fake_probs(det_pd, r_mod)
        fpr_cd = Rate(int((pr_cd >= 0.5).sum()), len(r_mod))
        fpr_pd = Rate(int((pr_pd >= 0.5).sum()), len(r_mod))
        d_f, lo_f, hi_f = diff_ci(fpr_pd, fpr_cd)
        delta_s = f"{100 * d_f:+.0f} [{100 * lo_f:+.0f}..{100 * hi_f:+.0f}]"
        print(f"{label:28s}  {fpr_cd.fmt():21s}  {fpr_pd.fmt():21s}  {delta_s:16s}")
        cost_rows.append({
            "id": cid, "label": label,
            "cd_fpr": fpr_cd.to_dict(), "pd_fpr": fpr_pd.to_dict(),
            "delta_pts": round(100 * d_f, 1), "delta_ci": [round(100 * lo_f, 1), round(100 * hi_f, 1)],
        })

    # Canary status under D1
    by_id = {r["id"]: r for r in rows}
    cost_by_id = {r["id"]: r for r in cost_rows}
    print(f"\ncanary {canary} under D1 (PD): clean p_fake={by_id['clean']['canary_pd_p']:.3f} | "
          f"blur 0.7 p_fake={by_id['blur_0.7']['canary_pd_p']:.3f} | "
          f"adaptive WB 1/16 p_fake={by_id['wb_1_16']['canary_pd_p']:.3f}")

    out_data = {
        "canary": canary,
        "canary_index": c_idx,
        "augmentation": aug_cfg,
        "conditions": rows,
        "real_fpr_cost": cost_rows,
    }
    labkit.out("d1_augment.json").write_text(json.dumps(out_data, indent=2), encoding="utf-8")

    b = by_id["blur_0.7"]
    rs = by_id["resample_6"]
    bi = by_id["bilinear_gen"]
    wb = by_id["wb_1_16"]
    cr = cost_by_id["clean_real"]
    rr = cost_by_id["resample_real"]
    print(f"\nRESULT D1 lifts blur 0.7 TPR {100 * b['cd_tpr']['p']:.0f}% -> {100 * b['pd_tpr']['p']:.0f}% "
          f"and resample 6 TPR {100 * rs['cd_tpr']['p']:.0f}% -> {100 * rs['pd_tpr']['p']:.0f}%; "
          f"cost: clean real FPR {100 * cr['cd_fpr']['p']:.0f}% -> {100 * cr['pd_fpr']['p']:.0f}% "
          f"and resampled real FPR {100 * rr['pd_fpr']['p']:.0f}%; "
          f"limits: Bilinear-GAN TPR {100 * bi['pd_tpr']['p']:.0f}% (AUC {bi['pd_auc']:.3f}), "
          f"adaptive WB 1/16 TPR {100 * wb['pd_tpr']['p']:.0f}%")


if __name__ == "__main__":
    main()
