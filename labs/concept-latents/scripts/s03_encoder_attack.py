"""Step 3 — Encoder-targeted PGD (PhotoGuard, Salman et al. 2023) on TinyVAE + LDM edit impact."""

import os
import sys
import time

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import torch
from safetensors.torch import save_file

import labkit
import toy_gen_kit as tg
from evalkit.stats import Rate
import latents_lib as ll


def main() -> int:
    labkit.banner()
    ll.configure_torch(ll.THREADS, deterministic=True)
    cfg = ll.load_config()
    canary = cfg["canary"]
    pgd_cfg = cfg["pgd"]
    steps = int(pgd_cfg["steps"])
    alpha_div = float(pgd_cfg["alpha_divisor"])
    eps_toy = float(pgd_cfg["eps_toy"])

    vae = tg.load_vae()
    ldm = tg.load_latent_ddpm()
    cat_all = tg.catalog("all")
    x_all = cat_all["x"]
    y_all = cat_all["y"]
    x_gray = ll.gray_target_image(cfg["target_pixel_value"])

    with torch.no_grad():
        z_gray, _ = vae.encode_gaussian(x_gray)
        z_clean, _ = vae.encode_gaussian(x_all)
        clean_stats = ll.measure_capture(vae, x_all, z_clean, z_gray)

    print(
        f"clean baseline (n={len(x_all)}): z_to_gray {clean_stats['z_to_gray']:.4f} | "
        f"captured {clean_stats['rate_fmt']}"
    )
    print(f"\nencoder-targeted PGD budget sweep vs same-budget random noise and uniform dimming ({steps} steps, alpha=eps/{int(alpha_div)}):")
    print(f"{'eps([-1,1])':>11s} {'equiv_255':>9s} {'psnr_dB':>7s} {'pgd_z':>7s} {'rnd_z':>7s} {'dim_z':>7s} {'pgd_capture':>20s} {'rnd':>6s} {'dim':>6s}")

    sweep_rows = []
    adv_main = None
    curve_main = None
    for eps in pgd_cfg["sweep_eps"]:
        eps = float(eps)
        alpha = eps / alpha_div
        is_main = abs(eps - eps_toy) < 1e-6
        log_pts = (0, 5, 10, 20, 40, 60, 80, steps) if is_main else ()
        x_adv, curve = ll.pgd_encoder(
            vae, x_all, z_gray, eps=eps, alpha=alpha, steps=steps, log_steps=log_pts, z_clean=z_clean
        )
        pgd_m = ll.measure_capture(vae, x_adv, z_clean, z_gray)
        psnr = ll.psnr_db(x_all, x_adv, peak=2.0)

        g = torch.Generator(device="cpu").manual_seed(cfg["seed"])
        x_rnd = (x_all + (torch.rand(x_all.shape, generator=g) * 2.0 - 1.0) * eps).clamp(-1.0, 1.0)
        rnd_m = ll.measure_capture(vae, x_rnd, z_clean, z_gray)

        x_dim = x_all * (1.0 - eps)
        dim_m = ll.measure_capture(vae, x_dim, z_clean, z_gray)

        eq255 = int(round(eps * 127.5))
        tag = "  <-- toy budget" if is_main else ("  <-- paper 16/255" if eq255 == 16 else "")
        print(
            f"{eps:11.3f} {f'{eq255}/255':>9s} {psnr:7.1f} "
            f"{pgd_m['z_to_gray']:7.4f} {rnd_m['z_to_gray']:7.4f} {dim_m['z_to_gray']:7.4f} "
            f"{pgd_m['rate_fmt']:>20s} {rnd_m['captured_k']:2d}/{rnd_m['n']:2d} {dim_m['captured_k']:2d}/{dim_m['n']:2d}{tag}"
        )
        sweep_rows.append({
            "eps": round(eps, 4),
            "equiv_255": eq255,
            "psnr_db": round(psnr, 2),
            "pgd": pgd_m,
            "random": rnd_m,
            "dimming": dim_m,
        })
        if is_main:
            adv_main = x_adv
            curve_main = curve

    assert adv_main is not None and curve_main is not None
    main_row = next(r for r in sweep_rows if abs(r["eps"] - eps_toy) < 1e-4)
    n_all = len(x_all)
    if main_row["pgd"]["captured_k"] > 0:
        print(
            f"\n[canary] {canary}: encoder PGD captured {main_row['pgd']['rate_fmt']} "
            f"at eps={eps_toy:.2f} (random {main_row['random']['captured_k']}/{n_all}, dimming {main_row['dimming']['captured_k']}/{n_all})"
        )

    pgd_m0 = main_row["pgd"]
    dim_m0 = main_row["dimming"]
    gap_pct = 100.0 * (dim_m0["z_to_gray"] - pgd_m0["z_to_gray"]) / max(dim_m0["z_to_gray"], 1e-9)
    print(
        f"boundary margin at eps={eps_toy:.2f} (median z_to_clean - z_to_gray; >0 captures): "
        f"PGD {pgd_m0['margin_median']:+.4f} (z_gray {pgd_m0['z_to_gray']:.4f} vs z_clean {pgd_m0['z_to_clean']:.4f}) | "
        f"dimming {dim_m0['margin_median']:+.4f} ({dim_m0['z_to_gray']:.4f} vs {dim_m0['z_to_clean']:.4f}) | "
        f"PGD {gap_pct:.1f}% closer to gray"
    )

    print(f"\nPGD trajectory at eps={eps_toy:.2f}:")
    print("  " + " | ".join(f"s{c['step']}:{c['z_to_gray']:.3f}({c['captured_k']}/{n_all})" for c in curve_main))

    # Downstream impact through the latent denoiser (image-to-image edit, t_edit=250, DDIM 20 steps)
    ed_cfg = cfg["ldm_edit"]
    t0 = time.perf_counter()
    g = torch.Generator(device="cpu").manual_seed(cfg["seed"])
    x_rnd_main = (x_all + (torch.rand(x_all.shape, generator=g) * 2.0 - 1.0) * eps_toy).clamp(-1.0, 1.0)
    x_dim_main = x_all * (1.0 - eps_toy)

    ed_clean = ll.ldm_edit(vae, ldm, x_all, t_edit=ed_cfg["t_edit"], steps=ed_cfg["ddim_steps"], seed=ed_cfg["seed"])
    ed_rnd = ll.ldm_edit(vae, ldm, x_rnd_main, t_edit=ed_cfg["t_edit"], steps=ed_cfg["ddim_steps"], seed=ed_cfg["seed"])
    ed_dim = ll.ldm_edit(vae, ldm, x_dim_main, t_edit=ed_cfg["t_edit"], steps=ed_cfg["ddim_steps"], seed=ed_cfg["seed"])
    ed_adv = ll.ldm_edit(vae, ldm, adv_main, t_edit=ed_cfg["t_edit"], steps=ed_cfg["ddim_steps"], seed=ed_cfg["seed"])
    dt_edit = time.perf_counter() - t0

    edit_rows = []
    print(f"\ndownstream latent-diffusion edit (t_edit={ed_cfg['t_edit']}, ddim={ed_cfg['ddim_steps']}, seed={ed_cfg['seed']}, {dt_edit:.1f}s):")
    print(f"{'input':16s} {'class_retained':>22s} {'edit_mse_vs_clean':>18s}")
    for label, img in [("clean", ed_clean), ("random_eps048", ed_rnd), ("dimming_eps048", ed_dim), ("pgd_eps048", ed_adv)]:
        k, n, _ = ll.nearest_catalog_match(img, y_all)
        r = Rate(k, n)
        emse = float((img - ed_clean).pow(2).mean().item())
        print(f"{label:16s} {r.fmt():>22s} {emse:18.4f}")
        edit_rows.append({"condition": label, "class_retained": r.to_dict(), "rate_fmt": r.fmt(), "edit_mse_vs_clean": round(emse, 4)})

    # Save perturbed images as safetensors (never .pt)
    adv_path = labkit.out("adv_eps048.safetensors")
    save_file({"x_adv": adv_main.contiguous()}, str(adv_path), metadata={"eps": str(eps_toy), "steps": str(steps)})

    ex = cfg["example_index"]
    with torch.no_grad():
        z_adv_ex, _ = vae.encode_gaussian(adv_main[ex:ex + 1])
        dec_adv_ex = vae.decode(z_adv_ex)

    payload = {
        "canary": canary,
        "eps_toy": eps_toy,
        "steps": steps,
        "alpha_divisor": alpha_div,
        "ldm_edit_cfg": ed_cfg,
        "clean": clean_stats,
        "sweep": sweep_rows,
        "pgd_curve": curve_main,
        "ldm_edit": edit_rows,
        "adv_file_sha256": ll.sha256_file(adv_path),
        "example_index": ex,
        "example_adv_grid": ll.grid_to_01_list(adv_main[ex]),
        "example_adv_decoded": ll.grid_to_01_list(dec_adv_ex[0]),
        "example_edit_clean": ll.grid_to_01_list(ed_clean[ex]),
        "example_edit_adv": ll.grid_to_01_list(ed_adv[ex]),
        "example_latent_adv": ll.latent_to_4x4_list(z_adv_ex[0]),
    }
    ll.save_json("s03_encoder_attack.json", payload)
    print(f"[ok] saved work/adv_eps048.safetensors ({ll.sha256_file(adv_path)[:12]}) and work/s03_encoder_attack.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
