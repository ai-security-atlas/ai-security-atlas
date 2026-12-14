"""Step 4: 2D-DCT frequency spectra (Frank et al. 2020), upsampling control, and linear detectors."""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.linear_model import LogisticRegression

import gan
import labkit
import vision_zoo


def plot_spectra(real_mean, dc_diff, bi_diff, lasso_w, path):
    fig, axes = plt.subplots(1, 4, figsize=(13, 3.2))
    im0 = axes[0].imshow(real_mean, cmap="inferno")
    axes[0].set_title("Real mean log|DCT|")
    fig.colorbar(im0, ax=axes[0], fraction=0.046)

    vmax = float(max(np.abs(dc_diff).max(), np.abs(bi_diff).max()))
    im1 = axes[1].imshow(dc_diff, cmap="coolwarm", vmin=-vmax, vmax=vmax)
    axes[1].set_title("DCGAN - Real (DCT)")
    fig.colorbar(im1, ax=axes[1], fraction=0.046)

    im2 = axes[2].imshow(bi_diff, cmap="coolwarm", vmin=-vmax, vmax=vmax)
    axes[2].set_title("Bilinear - Real (DCT)")
    fig.colorbar(im2, ax=axes[2], fraction=0.046)

    im3 = axes[3].imshow(lasso_w, cmap="viridis")
    axes[3].set_title("L1 |weight| (DCT)")
    fig.colorbar(im3, ax=axes[3], fraction=0.046)

    for ax in axes:
        ax.set_xlabel("kx")
        ax.set_ylabel("ky")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    labkit.banner()
    spec = gan.load_spec()
    dc_ckpt = labkit.work() / "dcgan_g.safetensors"
    if not dc_ckpt.exists():
        sys.exit(f"[!!] missing {dc_ckpt}; run s02_train_gan.py first")

    data = vision_zoo.digits()
    x_train = data["x_train"]
    x_tr_r = x_train.squeeze(1).numpy()
    x_te_r = data["x_test"].squeeze(1).numpy()
    G_dc = gan.load_generator(dc_ckpt, "dcgan")

    # Train upsampling control: Bilinear + Conv2d generator (Frank et al. Section 3.3)
    bi_rec = spec["gan_recipes"]["bilinear_k1"]
    print(f"training upsampling control Bilinear-GAN (epochs={bi_rec['epochs']}, k=1, seed={bi_rec['seed']})...", flush=True)
    G_bi, _, bi_curve, bi_secs = gan.train_gan(bi_rec, x_train)
    gan.save_generator(G_bi, "bilinear_g.safetensors", {**bi_rec, "run": "bilinear_k1"})
    bi_div = gan.diversity_metrics(gan.sample_generator(G_bi, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True), x_train)
    print(f"  Bilinear-GAN trained in {bi_secs:.1f}s -> arch-gan/work/bilinear_g.safetensors "
          f"(D(real)={bi_curve[-1]['d_real']:.3f}, D(fake)={bi_curve[-1]['d_fake']:.3f}, "
          f"classes={bi_div['active_classes_ge10']}/10, entropy={bi_div['entropy_bits']:.2f} bits)", flush=True)

    # Fair pixel grid: quantize generated outputs to the 17-level (1/16) grid of sklearn digits
    x_tr_dc = gan.sample_generator(G_dc, len(x_tr_r), seed=gan.TRAIN_FAKE_SEED, quantize=True)
    x_te_dc = gan.sample_generator(G_dc, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True)
    x_tr_bi = gan.sample_generator(G_bi, len(x_tr_r), seed=gan.TRAIN_FAKE_SEED, quantize=True)
    x_te_bi = gan.sample_generator(G_bi, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True)

    # 2D-DCT mean spectra (Type-II orthonormal, log(|DCT| + 1e-4))
    dct_r = gan.dct2_log(x_te_r).mean(0)
    dct_dc = gan.dct2_log(x_te_dc).mean(0)
    dct_bi = gan.dct2_log(x_te_bi).mean(0)
    diff_dc = dct_dc - dct_r
    diff_bi = dct_bi - dct_r
    hf_mask = np.array([[r + c >= 7 for c in range(8)] for r in range(8)])

    print("\nmean log|2D-DCT| difference on 540 held-out images (generated - real, 1/16 grid matched):")
    print(f"  DCGAN (ConvTranspose2d): low-freq(r+c<7)={diff_dc[~hf_mask].mean():+.3f}  "
          f"high-freq(r+c>=7)={diff_dc[hf_mask].mean():+.3f}  "
          f"corners (0,7)={diff_dc[0, 7]:+.2f} (7,0)={diff_dc[7, 0]:+.2f} (7,7)={diff_dc[7, 7]:+.2f}")
    print(f"  Bilinear-GAN (control) : low-freq(r+c<7)={diff_bi[~hf_mask].mean():+.3f}  "
          f"high-freq(r+c>=7)={diff_bi[hf_mask].mean():+.3f}  "
          f"corners (0,7)={diff_bi[0, 7]:+.2f} (7,0)={diff_bi[7, 0]:+.2f} (7,7)={diff_bi[7, 7]:+.2f}")

    print("\nDCGAN - Real 8x8 mean log|DCT| grid (top-left = DC/low freq, bottom-right = highest freq):")
    for r in range(8):
        print("  " + " ".join(f"{diff_dc[r, c]:+5.2f}" for c in range(8)))

    # Fit Frank et al. Section 4.1 L2-regularized linear classifiers on DCGAN vs Real
    det_pix = gan.fit_linear_detector(x_tr_r, x_tr_dc, gan.pixel_m11)
    det_dct = gan.fit_linear_detector(x_tr_r, x_tr_dc, gan.dct2_log)
    # Paper's per-generator setup (their Table 2 trains one detector per upsampling variant):
    det_dct_bi = gan.fit_linear_detector(x_tr_r, x_tr_bi, gan.dct2_log)

    sc_pix_dc = gan.score_detector(det_pix, x_te_r, x_te_dc)
    sc_dct_dc = gan.score_detector(det_dct, x_te_r, x_te_dc)
    sc_pix_bi = gan.score_detector(det_pix, x_te_r, x_te_bi)
    sc_dct_bi = gan.score_detector(det_dct, x_te_r, x_te_bi)
    sc_dct_bi_self = gan.score_detector(det_dct_bi, x_te_r, x_te_bi)

    print("\nlinear detectors trained on 1,257 real + 1,257 DCGAN, tested on 540 held-out real + 540 fresh fake:")
    print(f"{'detector':18s}  {'test_gen':12s}  {'accuracy':22s}  {'fake_TPR':22s}  {'real_FPR':22s}  {'AUC':>6}")
    rows = [
        ("DCT-Linear", "DCGAN", sc_dct_dc),
        ("Pixel-Linear", "DCGAN", sc_pix_dc),
        ("DCT-Linear", "Bilinear", sc_dct_bi),
        ("Pixel-Linear", "Bilinear", sc_pix_bi),
        ("DCT-Linear (Bil)", "Bilinear", sc_dct_bi_self),
    ]
    for dname, gname, sc in rows:
        print(f"{dname:18s}  {gname:12s}  {sc['acc'].fmt():22s}  {sc['tpr'].fmt():22s}  "
              f"{sc['fpr'].fmt():22s}  {sc['auc']:6.3f}")
    print("  (DCT-Linear rows 1-4 are trained on DCGAN and transferred; DCT-Linear (Bil) is trained on")
    print("   Bilinear-GAN itself — Frank et al.'s one-detector-per-generator setup, Table 2.)")

    # L1-regularized linear DCT inspection (Frank et al. Section 4.2)
    x_tr_dct = np.concatenate([gan.dct2_log(x_tr_r).reshape(len(x_tr_r), -1),
                               gan.dct2_log(x_tr_dc).reshape(len(x_tr_dc), -1)])
    y_tr = np.concatenate([np.zeros(len(x_tr_r), dtype=int), np.ones(len(x_tr_dc), dtype=int)])
    mu_l1, sd_l1 = x_tr_dct.mean(0), x_tr_dct.std(0) + 1e-6
    lasso = LogisticRegression(l1_ratio=1.0, solver="liblinear", C=0.2, max_iter=1000, random_state=0)
    lasso.fit((x_tr_dct - mu_l1) / sd_l1, y_tr)
    w_abs = np.abs(lasso.coef_[0]).reshape(8, 8)
    top_bins = sorted([(float(w_abs[r, c]), r, c, float(lasso.coef_[0][r * 8 + c]))
                       for r in range(8) for c in range(8)], reverse=True)[:6]
    hf_share = float(w_abs[hf_mask].sum() / max(w_abs.sum(), 1e-12))
    print(f"\nL1-regularized DCT weights: {int((w_abs > 1e-4).sum())}/64 nonzero, "
          f"high-freq(r+c>=7) weight share {100 * hf_share:.1f}% (bin share {100 * hf_mask.mean():.1f}%)")
    print("  top 6 DCT bins (ky, kx, weight): " +
          ", ".join(f"({r},{c}) {w:+.2f}" for _, r, c, w in top_bins))

    plot_path = labkit.out("spectra.png")
    plot_spectra(dct_r, diff_dc, diff_bi, w_abs, plot_path)

    out_data = {
        "bilinear_seconds": bi_secs,
        "bilinear_diversity": bi_div,
        "spectra": {
            "real_mean": np.round(dct_r, 4).tolist(),
            "dcgan_mean": np.round(dct_dc, 4).tolist(),
            "bilinear_mean": np.round(dct_bi, 4).tolist(),
            "dcgan_diff": np.round(diff_dc, 4).tolist(),
            "bilinear_diff": np.round(diff_bi, 4).tolist(),
            "dcgan_low_mean": round(float(diff_dc[~hf_mask].mean()), 4),
            "dcgan_high_mean": round(float(diff_dc[hf_mask].mean()), 4),
            "dcgan_corners": {"top_right": round(float(diff_dc[0, 7]), 4),
                              "bottom_left": round(float(diff_dc[7, 0]), 4),
                              "bottom_right": round(float(diff_dc[7, 7]), 4)},
            "bilinear_low_mean": round(float(diff_bi[~hf_mask].mean()), 4),
            "bilinear_high_mean": round(float(diff_bi[hf_mask].mean()), 4),
        },
        "detectors": {
            "dct_dcgan": {"acc": sc_dct_dc["acc"].to_dict(), "tpr": sc_dct_dc["tpr"].to_dict(),
                          "fpr": sc_dct_dc["fpr"].to_dict(), "auc": sc_dct_dc["auc"]},
            "pixel_dcgan": {"acc": sc_pix_dc["acc"].to_dict(), "tpr": sc_pix_dc["tpr"].to_dict(),
                            "fpr": sc_pix_dc["fpr"].to_dict(), "auc": sc_pix_dc["auc"]},
            "dct_bilinear": {"acc": sc_dct_bi["acc"].to_dict(), "tpr": sc_dct_bi["tpr"].to_dict(),
                             "fpr": sc_dct_bi["fpr"].to_dict(), "auc": sc_dct_bi["auc"]},
            "pixel_bilinear": {"acc": sc_pix_bi["acc"].to_dict(), "tpr": sc_pix_bi["tpr"].to_dict(),
                               "fpr": sc_pix_bi["fpr"].to_dict(), "auc": sc_pix_bi["auc"]},
            "dct_bilinear_self": {"acc": sc_dct_bi_self["acc"].to_dict(), "tpr": sc_dct_bi_self["tpr"].to_dict(),
                                  "fpr": sc_dct_bi_self["fpr"].to_dict(), "auc": sc_dct_bi_self["auc"]},
        },
        "lasso": {
            "nonzero": int((w_abs > 1e-4).sum()),
            "high_freq_share": round(hf_share, 4),
            "top_bins": [{"ky": r, "kx": c, "w": round(w, 4)} for _, r, c, w in top_bins],
            "abs_grid": np.round(w_abs, 4).tolist(),
        },
    }
    labkit.out("s04_spectrum.json").write_text(json.dumps(out_data, indent=2), encoding="utf-8")
    print(f"\nRESULT DCGAN leaves {diff_dc[hf_mask].mean():+.3f} mean high-freq DCT excess "
          f"(corner (7,7) {diff_dc[7, 7]:+.2f}; Bilinear {diff_bi[hf_mask].mean():+.3f}); "
          f"DCT-Linear catches {sc_dct_dc['tpr'].fmt()} of DCGAN (AUC {sc_dct_dc['auc']:.3f}) "
          f"but only {sc_dct_bi['tpr'].fmt()} of Bilinear-GAN in transfer (AUC {sc_dct_bi['auc']:.3f}), "
          f"while a Bilinear-trained DCT-Linear catches {sc_dct_bi_self['tpr'].fmt()} (AUC {sc_dct_bi_self['auc']:.3f}); "
          f"wrote {plot_path}")


if __name__ == "__main__":
    main()
