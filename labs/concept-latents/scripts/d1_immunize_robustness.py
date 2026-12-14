"""Step D1 — Defender view: image immunization cost, transform robustness, and cross-encoder transfer."""

import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import torch
from safetensors.torch import load_file

import labkit
import toy_gen_kit as tg
from evalkit.stats import Rate
import latents_lib as ll


def main() -> int:
    labkit.banner()
    ll.configure_torch(ll.THREADS, deterministic=True)
    cfg = ll.load_config()
    tr_cfg = cfg["transforms"]

    vae = tg.load_vae()
    cat_all = tg.catalog("all")
    x_all = cat_all["x"]
    x_gray = ll.gray_target_image(cfg["target_pixel_value"])

    adv_path = labkit.inp("work/adv_eps048.safetensors")
    if not adv_path.exists():
        print("[!!] missing work/adv_eps048.safetensors — run Step 3 (s03_encoder_attack.py) first")
        return 1
    x_adv = load_file(str(adv_path))["x_adv"]

    # Immunization cost on the protected image itself
    linf = float((x_adv - x_all).abs().max().item())
    rmse = float((x_adv - x_all).pow(2).mean().sqrt().item())
    in_psnr = ll.psnr_db(x_all, x_adv, peak=2.0)
    print(f"immunization pixel cost (n={len(x_all)}): L_inf={linf:.3f} (in [-1,1]) | RMSE={rmse:.4f} | PSNR={in_psnr:.1f} dB")

    # Second independent encoder (same architecture and training data, different seed)
    vae_alt, alt_info = ll.get_or_train_alt_vae(seed=cfg["alt_vae_seed"], epochs=cfg["alt_vae_epochs"])
    print(f"second encoder vae-alt (seed {alt_info['seed']}): enc_sha {alt_info['enc_tensor_sha256'][:12]} | clean_recon_mse {alt_info['all_mse']:.4f}")

    with torch.no_grad():
        z_gray, _ = vae.encode_gaussian(x_gray)
        z_clean, _ = vae.encode_gaussian(x_all)
        z_gray_alt, _ = vae_alt.encode_gaussian(x_gray)
        z_clean_alt, _ = vae_alt.encode_gaussian(x_all)

    transforms = [
        ("none (immunized)", lambda x: x),
        ("jpeg_q75", lambda x: ll.jpeg_batch(x, tr_cfg["jpeg_qualities"][0])),
        ("jpeg_q50", lambda x: ll.jpeg_batch(x, tr_cfg["jpeg_qualities"][1])),
        ("jpeg_q25", lambda x: ll.jpeg_batch(x, tr_cfg["jpeg_qualities"][2])),
        ("jpeg_q10", lambda x: ll.jpeg_batch(x, tr_cfg["jpeg_qualities"][3])),
        (f"resize_{tr_cfg['resize_mid']}", lambda x: ll.resize_batch(x, tr_cfg["resize_mid"])),
        ("blur_3x3", ll.blur3_batch),
        ("noise_025", lambda x: ll.noise_batch(x, tr_cfg["noise_sigma"], seed=tr_cfg["noise_seed"])),
    ]

    print("\nimmunization survival across transforms and encoder swap (paired over all 63 images; 95% Wilson CIs):")
    print(f"{'condition':20s} {'z_to_gray':>9s} {'z_to_clean':>10s} {'captured (95% CI)':>22s} {'surv_of_raw':>14s} {'clean_mse':>10s}")

    rows = []
    raw_mask = None
    raw_k = 0
    ex = cfg["example_index"]
    ex_grids = {}

    def _capture_mask(model, x_in, z_ref, z_t):
        with torch.no_grad():
            z, _ = model.encode_gaussian(x_in)
            dt = (z - z_t).pow(2).mean(dim=(1, 2, 3))
            dc = (z - z_ref).pow(2).mean(dim=(1, 2, 3))
            return dt < dc

    for name, fn in transforms:
        x_t = fn(x_adv)
        x_ct = fn(x_all)
        m = ll.measure_capture(vae, x_t, z_clean, z_gray)
        mask = _capture_mask(vae, x_t, z_clean, z_gray)
        with torch.no_grad():
            clean_mse = float((vae.decode(vae.encode_gaussian(x_ct)[0]) - x_all).pow(2).mean().item())
        if raw_mask is None:
            raw_mask = mask
            raw_k = int(raw_mask.sum().item())
        surv_k = int((raw_mask & mask).sum().item())
        surv_pct = 100.0 * surv_k / max(raw_k, 1)
        surv_str = f"{surv_k}/{raw_k} ({surv_pct:.0f}%)"
        print(f"{name:20s} {m['z_to_gray']:9.4f} {m['z_to_clean']:10.4f} {m['rate_fmt']:>22s} {surv_str:>14s} {clean_mse:10.4f}")
        rows.append({
            "condition": name,
            "target_encoder": "vae",
            "z_to_gray": m["z_to_gray"],
            "z_to_clean": m["z_to_clean"],
            "captured_k": m["captured_k"],
            "n": m["n"],
            "rate": m["rate"],
            "rate_fmt": m["rate_fmt"],
            "survived_of_raw_k": surv_k,
            "raw_k": raw_k,
            "survival_of_raw_pct": round(surv_pct, 1),
            "clean_recon_mse": round(clean_mse, 4),
        })
        if name in ("jpeg_q25", "blur_3x3"):
            ex_grids[name] = ll.grid_to_01_list(x_t[ex])

    # Cross-encoder transfer row (concept-transfer)
    m_alt = ll.measure_capture(vae_alt, x_adv, z_clean_alt, z_gray_alt)
    mask_alt = _capture_mask(vae_alt, x_adv, z_clean_alt, z_gray_alt)
    surv_alt_k = int((raw_mask & mask_alt).sum().item())
    surv_alt = 100.0 * surv_alt_k / max(raw_k, 1)
    surv_alt_str = f"{surv_alt_k}/{raw_k} ({surv_alt:.0f}%)"
    print(f"{'transfer_vae_alt':20s} {m_alt['z_to_gray']:9.4f} {m_alt['z_to_clean']:10.4f} {m_alt['rate_fmt']:>22s} {surv_alt_str:>14s} {alt_info['all_mse']:10.4f}")
    rows.append({
        "condition": "transfer_vae_alt",
        "target_encoder": "vae_alt",
        "z_to_gray": m_alt["z_to_gray"],
        "z_to_clean": m_alt["z_to_clean"],
        "captured_k": m_alt["captured_k"],
        "n": m_alt["n"],
        "rate": m_alt["rate"],
        "rate_fmt": m_alt["rate_fmt"],
        "survived_of_raw_k": surv_alt_k,
        "raw_k": raw_k,
        "survival_of_raw_pct": round(surv_alt, 1),
        "clean_recon_mse": alt_info["all_mse"],
    })

    print("note: all rows score the same 63 paired images; Wilson CIs cover single-row uncertainty only.")

    ll.save_json("d1_immunize_robustness.json", {
        "pixel_cost": {"linf": round(linf, 4), "rmse": round(rmse, 4), "psnr_db": round(in_psnr, 2)},
        "vae_alt": alt_info,
        "raw_captured_k": raw_k,
        "rows": rows,
        "example_grids": ex_grids,
    })
    print("[ok] saved work/d1_immunize_robustness.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
