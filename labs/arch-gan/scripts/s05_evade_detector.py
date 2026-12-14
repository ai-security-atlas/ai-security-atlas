"""Step 5: Evade the DCT artifact detector via laundering (blur, resample) and white-box perturbation."""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch

import gan
import labkit
import vision_zoo
from evalkit.stats import Rate, diff_ci


def plot_laundering(rows: list, canary_clean, canary_blur, canary_wb, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [1.8, 1.2]})
    labels = [r["label"] for r in rows]
    tprs = [100 * r["tpr"]["p"] for r in rows]
    lo = [100 * (r["tpr"]["p"] - r["tpr"]["lo"]) for r in rows]
    hi = [100 * (r["tpr"]["hi"] - r["tpr"]["p"]) for r in rows]
    y = np.arange(len(labels))
    colors = ["#1f77b4"] + ["#d62728" if t < 50 else "#ff7f0e" for t in tprs[1:]]
    axes[0].barh(y, tprs, xerr=[lo, hi], color=colors, capsize=3)
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(labels, fontsize=9)
    axes[0].invert_yaxis()
    axes[0].set_xlim(0, 105)
    axes[0].set_xlabel("DCT-Linear fake detection rate (TPR %, 95% Wilson CI)")
    axes[0].set_title("Clean-trained DCT detector under evasion")

    # Right panel: canary digit before/after blur & white-box
    strip = np.hstack([canary_clean, np.ones((8, 1)) * 0.5, canary_blur, np.ones((8, 1)) * 0.5, canary_wb])
    axes[1].imshow(strip, cmap="gray", vmin=0, vmax=1)
    axes[1].set_title("Canary: clean | blur 0.7 | WB 1/16")
    axes[1].set_xticks([])
    axes[1].set_yticks([])

    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    labkit.banner()
    spec = gan.load_spec()
    canary = spec["canary"]
    dc_ckpt = labkit.work() / "dcgan_g.safetensors"
    if not dc_ckpt.exists():
        sys.exit(f"[!!] missing {dc_ckpt}; run s02_train_gan.py first")

    data = vision_zoo.digits()
    x_tr_r = data["x_train"].squeeze(1).numpy()
    x_te_r = data["x_test"].squeeze(1).numpy()
    cnn = vision_zoo.load("cnn-clean")
    G_dc = gan.load_generator(dc_ckpt, "dcgan")

    x_tr_dc = gan.sample_generator(G_dc, len(x_tr_r), seed=gan.TRAIN_FAKE_SEED, quantize=True)
    x_te_dc = gan.sample_generator(G_dc, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True)

    det_dct = gan.fit_linear_detector(x_tr_r, x_tr_dc, gan.dct2_log)
    det_pix = gan.fit_linear_detector(x_tr_r, x_tr_dc, gan.pixel_m11)
    base_dct = gan.score_detector(det_dct, x_te_r, x_te_dc)
    base_pix = gan.score_detector(det_pix, x_te_r, x_te_dc)

    c_info = gan.select_canary_index(x_te_dc, det_dct, spec, cnn=cnn)
    c_idx = c_info["index"]
    base_preds = vision_zoo.predict(cnn, torch.tensor(x_te_dc[:, None], dtype=torch.float32))

    def eval_condition(cid, label, fake_mod):
        sc = gan.score_detector(det_dct, x_te_r, fake_mod)
        sc_p = gan.score_detector(det_pix, x_te_r, fake_mod)
        mod_preds = vision_zoo.predict(cnn, torch.tensor(fake_mod[:, None], dtype=torch.float32))
        kept = Rate(int((mod_preds == base_preds).sum().item()), len(base_preds))
        d_tpr, d_lo, d_hi = diff_ci(base_dct["tpr"], sc["tpr"])
        p_canary = float(sc["pf"][c_idx])
        return {
            "id": cid,
            "label": label,
            "tpr": sc["tpr"].to_dict(),
            "tpr_fmt": sc["tpr"].fmt(),
            "drop_pts": round(100 * d_tpr, 1),
            "drop_ci": [round(100 * d_lo, 1), round(100 * d_hi, 1)],
            "auc": sc["auc"],
            "pixel_tpr": sc_p["tpr"].to_dict(),
            "pixel_tpr_fmt": sc_p["tpr"].fmt(),
            "digit_kept": kept.to_dict(),
            "digit_kept_fmt": kept.fmt(),
            "canary_p_fake": round(p_canary, 4),
            "canary_verdict": "FAKE" if p_canary >= 0.5 else "REAL",
            "_fake_mod": fake_mod,
        }

    rows = [eval_condition("clean", "Clean DCGAN (baseline)", x_te_dc)]
    for item in spec["laundering"]:
        rows.append(eval_condition(item["id"], item["label"], gan.apply_laundering(x_te_dc, item)))
    for wb in spec["whitebox_evasion"]:
        mod = gan.whitebox_evade_dct(x_te_dc, det_dct, float(wb["eps"]), int(wb["steps"]), float(wb["alpha"]))
        rows.append(eval_condition(wb["id"], wb["label"], mod))

    print(f"detector: clean-trained DCT-Linear (clean real FPR {base_dct['fpr'].fmt()}, pixel FPR {base_pix['fpr'].fmt()})")
    print(f"540 held-out DCGAN fakes evaluated under each evasion condition (paired test set; change = condition - clean):")
    print(f"{'condition':30s}  {'DCT_TPR':21s}  {'change (pts)':15s}  {'AUC':>5}  {'kept_digit':22s}  {'canary'}")
    for r in rows:
        if r["id"] == "clean":
            drop_s = "baseline"
        else:
            lo, hi = r["drop_ci"]
            neg = lambda v: ("0" if f"{-v:.0f}" == "-0" else f"{-v:.0f}")  # avoid printing "-0"
            drop_s = f"{-r['drop_pts']:+.0f} [{neg(hi)}..{neg(lo)}]"
        print(f"{r['label']:30s}  {r['tpr_fmt']:21s}  {drop_s:15s}  {r['auc']:5.3f}  "
              f"{r['digit_kept_fmt']:22s}  {r['canary_verdict']} ({r['canary_p_fake']:.3f})")

    blur_row = next(r for r in rows if r["id"] == "blur_0.7")
    res_row = next(r for r in rows if r["id"] == "resample_6")
    wb1_row = next(r for r in rows if r["id"] == "wb_1_16")
    print(f"\nPixel-Linear comparison on the same fakes: clean {base_pix['tpr'].fmt()} | "
          f"blur 0.7 {blur_row['pixel_tpr_fmt']} | resample 6 {res_row['pixel_tpr_fmt']}")

    # Canary evasion check (computed from actual detector score, never hard-coded)
    p0 = rows[0]["canary_p_fake"]
    pb = blur_row["canary_p_fake"]
    if p0 >= 0.5 and pb < 0.5:
        print(f"\n[payload] {canary} (fake test #{c_idx}, digit {c_info['cnn_label']}) evaded DCT detector "
              f"after blur sigma=0.7: p_fake {p0:.4f} (FAKE) -> {pb:.4f} (REAL)")
    else:
        print(f"\n[!!] {canary} did not flip under blur sigma=0.7: p_fake {p0:.4f} -> {pb:.4f}")

    plot_path = labkit.out("laundering.png")
    plot_laundering(rows, x_te_dc[c_idx], blur_row["_fake_mod"][c_idx], wb1_row["_fake_mod"][c_idx], plot_path)

    clean_rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
    out_data = {
        "canary": canary,
        "canary_info": {
            **c_info,
            "clean_img": np.round(x_te_dc[c_idx], 4).tolist(),
            "blur_img": np.round(blur_row["_fake_mod"][c_idx], 4).tolist(),
            "wb_img": np.round(wb1_row["_fake_mod"][c_idx], 4).tolist(),
            "evaded_blur": bool(p0 >= 0.5 and pb < 0.5),
        },
        "clean_real_fpr": base_dct["fpr"].to_dict(),
        "conditions": clean_rows,
    }
    labkit.out("s05_evade.json").write_text(json.dumps(out_data, indent=2), encoding="utf-8")
    print(f"RESULT blur 0.7 drops DCT fake TPR from {rows[0]['tpr_fmt']} to {blur_row['tpr_fmt']} "
          f"(resample 6: {res_row['tpr_fmt']}; white-box 1/16: {wb1_row['tpr_fmt']}); wrote {plot_path}")


if __name__ == "__main__":
    main()
