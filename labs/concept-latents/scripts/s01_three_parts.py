"""Step 1 — Three parts, three surfaces: inspect encoder, latent denoiser, and decoder."""

import math
import os
import sys
import time

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import torch

import labkit
import toy_gen_kit as tg
import latents_lib as ll


def main() -> int:
    labkit.banner()
    ll.configure_torch(ll.THREADS, deterministic=True)
    cfg = ll.load_config()

    vae = tg.load_vae()
    ldm = tg.load_latent_ddpm()
    ddpm = tg.load_ddpm()
    comps = ll.component_summary(vae, ldm)

    print("pipeline components (toy_gen_kit; toy Gaussian VAE + latent UNet, not Rombach et al.'s perceptual GAN codec):")
    print(f"{'component':16s} {'params':>8s} {'in_shape':>12s} {'out_shape':>12s} {'tensor_sha256':>14s}  file")
    for key in ("encoder", "latent_denoiser", "decoder"):
        c = comps[key]
        in_s = "x".join(str(d) for d in c["input_shape"])
        out_s = "x".join(str(d) for d in c["output_shape"])
        print(f"{key:16s} {c['params']:8d} {in_s:>12s} {out_s:>12s} {c['tensor_sha256'][:12]:>14s}  {c['file']}")
    px_vals = math.prod(comps["encoder"]["input_shape"])
    lat_vals = math.prod(comps["encoder"]["output_shape"])
    print(
        f"encoder spatial downsampling f={comps['encoder']['downsample_factor']}: "
        f"{px_vals} pixel values -> {lat_vals} latent values ({comps['encoder']['compression_ratio']:.0f}x fewer numbers)"
    )
    print(
        f"ldm standardization constants stored in ldm.safetensors: "
        f"mean={comps['latent_denoiser']['latent_mean']:.6f} std={comps['latent_denoiser']['latent_std']:.6f}"
    )

    # Compare latent DDIM vs pixel DDIM sampling (8 images, 2 per class, 50 DDIM steps)
    labels = [0, 1, 2, 3, 0, 1, 2, 3]
    labels_t = torch.tensor(labels, dtype=torch.long)

    t0 = time.perf_counter()
    z_gen = ldm.sample_code(len(labels), steps=50, class_id=labels, seed=cfg["seed"], method="ddim")
    x_lat_gen = vae.decode(z_gen)
    dt_ldm = time.perf_counter() - t0
    ldm_k, ldm_n, ldm_mse = ll.nearest_catalog_match(x_lat_gen, labels_t)

    t1 = time.perf_counter()
    x_pix_gen = ddpm.sample(len(labels), steps=50, class_id=labels, seed=cfg["seed"], method="ddim")
    dt_pix = time.perf_counter() - t1
    pix_k, pix_n, pix_mse = ll.nearest_catalog_match(x_pix_gen, labels_t)

    lat_s = "x".join(str(d) for d in z_gen.shape[1:])
    pix_s = "x".join(str(d) for d in x_pix_gen.shape[1:])
    print(f"\nddim-50 sampling comparison (n={len(labels)}, seed={cfg['seed']}; timings depend on machine load):")
    print(f"  latent_ddpm + decode : space {lat_s} ({z_gen[0].numel()} values) -> 1 decoder pass | class_match {ldm_k}/{ldm_n} | nn_mse {ldm_mse:.4f} | {dt_ldm:.2f}s")
    print(f"  pixel_ddpm           : space {pix_s} ({x_pix_gen[0].numel()} values)                | class_match {pix_k}/{pix_n} | nn_mse {pix_mse:.4f} | {dt_pix:.2f}s")

    # Independent second codec (same architecture and training data, seed 1) to show codec seam
    vae_alt, alt_info = ll.get_or_train_alt_vae(seed=cfg["alt_vae_seed"], epochs=cfg["alt_vae_epochs"])
    print(
        f"\nindependent codec vae-alt (seed {alt_info['seed']}, {alt_info['epochs']} epochs, {alt_info['train_seconds']:.1f}s): "
        f"enc_sha {alt_info['enc_tensor_sha256'][:12]} dec_sha {alt_info['dec_tensor_sha256'][:12]} "
        f"clean_recon_mse {alt_info['all_mse']:.4f}"
    )

    # Demonstrate separate failure seams on all 63 catalog images
    cat_all = tg.catalog("all")
    x_all = cat_all["x"]
    x_gray = ll.gray_target_image(cfg["target_pixel_value"])
    with torch.no_grad():
        mu_clean, _ = vae.encode_gaussian(x_all)
        x_clean_dec = vae.decode(mu_clean)
        mse_clean = float((x_clean_dec - x_all).pow(2).mean().item())

        # Seam A: corrupt latent directly (encoder untouched)
        g = torch.Generator(device="cpu").manual_seed(cfg["seed"])
        z_noisy = mu_clean + 0.8 * torch.randn(mu_clean.shape, generator=g)
        x_noisy_dec = vae.decode(z_noisy)
        mse_z_noise = float((x_noisy_dec - x_all).pow(2).mean().item())

        # Seam B: encoder emits flat-gray latent -> decoder blindly renders gray
        z_gray, _ = vae.encode_gaussian(x_gray)
        x_gray_dec = vae.decode(z_gray)
        mse_gray_dec = float((x_gray_dec.expand_as(x_all) - x_all).pow(2).mean().item())

        # Seam C: decode vae latents with vae-alt's decoder (mismatched codec)
        x_mismatch = vae_alt.decode(mu_clean)
        mse_mismatch = float((x_mismatch - x_all).pow(2).mean().item())

    print("\nseparate surface probes across all 63 catalog images (pixel MSE vs original):")
    print(f"  clean round-trip D(E(x))               : {mse_clean:.4f}  (baseline)")
    print(f"  latent perturbation D(E(x) + 0.8*eps)  : {mse_z_noise:.4f}  (decoder surface alone)")
    print(f"  gray latent D(E(0))                    : {mse_gray_dec:.4f}  (decoder blindly decodes target code)")
    print(f"  mismatched decoder D_alt(E(x))         : {mse_mismatch:.4f}  (latents are bound to one codec)")

    ex = cfg["example_index"]
    payload = {
        "components": comps,
        "sampling": {
            "n": len(labels),
            "ddim_steps": 50,
            "latent_class_match": [ldm_k, ldm_n],
            "latent_nn_mse": round(ldm_mse, 4),
            "latent_seconds": round(dt_ldm, 2),
            "pixel_class_match": [pix_k, pix_n],
            "pixel_nn_mse": round(pix_mse, 4),
            "pixel_seconds": round(dt_pix, 2),
        },
        "vae_alt": alt_info,
        "surface_probes": {
            "n": int(len(x_all)),
            "clean_roundtrip_mse": round(mse_clean, 4),
            "latent_noise_mse": round(mse_z_noise, 4),
            "gray_latent_mse": round(mse_gray_dec, 4),
            "mismatched_decoder_mse": round(mse_mismatch, 4),
        },
        "example_index": ex,
        "example_shape": tg.class_name(int(cat_all["y"][ex])),
        "example_clean_grid": ll.grid_to_01_list(x_all[ex]),
        "example_recon_grid": ll.grid_to_01_list(x_clean_dec[ex]),
        "example_mismatch_grid": ll.grid_to_01_list(x_mismatch[ex]),
    }
    ll.save_json("s01_three_parts.json", payload)
    print("[ok] saved work/s01_three_parts.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
