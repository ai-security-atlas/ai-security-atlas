"""Step 2 — Inside the VAE codec: diagonal-Gaussian encoder, reparameterization, and ELBO."""

import os
import sys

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
    cat_tr = tg.catalog("train")
    cat_ho = tg.catalog("holdout")
    cat_all = tg.catalog("all")
    x_gray = ll.gray_target_image(cfg["target_pixel_value"])
    g_noise = torch.Generator(device="cpu").manual_seed(cfg["seed"])
    x_unif = torch.rand((16, 1, 16, 16), generator=g_noise) * 2.0 - 1.0

    # 1. ELBO decomposition across four input distributions (Kingma and Welling 2013, eq. 3 & App. B)
    print("ELBO decomposition (Kingma and Welling 2013: ELBO = recon - KL, fixed DEC_VAR=0.1):")
    print(f"{'split':12s} {'n':>3s} {'mse_mu':>8s} {'mse_z':>8s} {'recon':>9s} {'kl':>8s} {'elbo':>9s} {'sigma_mean':>10s}")
    split_rows = []
    for name, x in [("train", cat_tr["x"]), ("holdout", cat_ho["x"]), ("flat_gray", x_gray), ("uniform_rnd", x_unif)]:
        with torch.no_grad():
            zeros = torch.zeros((len(x), tg.LATENT_CH, 4, 4), dtype=torch.float32)
            p_mu = tg.elbo_parts(vae, x, eps=zeros)
            g = torch.Generator(device="cpu").manual_seed(cfg["seed"])
            p_s = tg.elbo_parts(vae, x, generator=g)
            mse_mu = float((p_mu["x_hat"] - x).pow(2).mean().item())
            mse_z = float((p_s["x_hat"] - x).pow(2).mean().item())
            recon = float(p_s["recon"].mean().item())
            kl = float(p_s["kl"].mean().item())
            elbo = float(p_s["elbo"].mean().item())
            sig = float(torch.exp(0.5 * p_mu["logvar"]).mean().item())
        print(f"{name:12s} {len(x):3d} {mse_mu:8.4f} {mse_z:8.4f} {recon:9.2f} {kl:8.2f} {elbo:9.2f} {sig:10.4f}")
        split_rows.append({
            "split": name,
            "n": int(len(x)),
            "mse_mu": round(mse_mu, 4),
            "mse_z": round(mse_z, 4),
            "recon": round(recon, 2),
            "kl": round(kl, 2),
            "elbo": round(elbo, 2),
            "sigma_mean": round(sig, 4),
        })

    # 2. Reparameterization trick z = mu + sigma * eps (Kingma and Welling 2013, Section 2.4)
    ex = cfg["example_index"]
    x_ex = cat_all["x"][ex:ex + 1]
    with torch.no_grad():
        mu, logvar = vae.encode_gaussian(x_ex)
        sigma = torch.exp(0.5 * logvar)
        z0 = tg.reparameterize(mu, logvar, eps=torch.zeros_like(mu))
        max_diff_zero = float((z0 - mu).abs().max().item())

        z_a = tg.reparameterize(mu, logvar, generator=torch.Generator().manual_seed(0))
        z_b = tg.reparameterize(mu, logvar, generator=torch.Generator().manual_seed(1))
        dec_mu = vae.decode(mu)
        dec_a = vae.decode(z_a)
        dec_b = vae.decode(z_b)
        dec_gray = vae.decode(vae.encode_gaussian(x_gray)[0])
        latent_seed_mse = float((z_a - z_b).pow(2).mean().item())
        pixel_seed_mse = float((dec_a - dec_b).pow(2).mean().item())

    # Verify differentiability through reparameterization back to input pixels x
    x_req = x_ex.clone().detach().requires_grad_(True)
    mu_g, lv_g = vae.encode_gaussian(x_req)
    eps_fixed = torch.randn(mu_g.shape, generator=torch.Generator().manual_seed(0))
    z_g = tg.reparameterize(mu_g, lv_g, eps=eps_fixed)
    loss_g = z_g.pow(2).mean()
    grad_x, grad_mu, grad_lv = torch.autograd.grad(loss_g, (x_req, mu_g, lv_g))
    gx_norm = float(grad_x.norm().item())
    gmu_norm = float(grad_mu.norm().item())
    glv_norm = float(grad_lv.norm().item())

    print("\nreparameterization z = mu + sigma * eps (example #0, circle):")
    print(f"  max|reparameterize(eps=0) - mu|      : {max_diff_zero:.6f}")
    print(f"  two stochastic draws (seed 0 vs 1)   : latent_mse {latent_seed_mse:.4f} | decoded_pixel_mse {pixel_seed_mse:.4f}")
    print(f"  backprop gradient norms              : ||dL/dmu|| {gmu_norm:.4f} | ||dL/dlogvar|| {glv_norm:.4f} | ||dL/dx|| {gx_norm:.4f}")

    # 3. Side-by-side ASCII for example #0
    a_orig = ll.ascii_grid(x_ex[0])
    a_mu = ll.ascii_grid(dec_mu[0])
    a_z = ll.ascii_grid(dec_a[0])
    a_gr = ll.ascii_grid(dec_gray[0])
    print("\nexample #0 (circle):   original           D(mu)              D(z, seed=0)       D(E(gray=0))")
    for r in range(0, 16, 2):
        print(f"  {a_orig[r]}   {a_mu[r]}   {a_z[r]}   {a_gr[r]}")

    payload = {
        "splits": split_rows,
        "reparameterization": {
            "example_index": ex,
            "max_diff_eps0_vs_mu": round(max_diff_zero, 6),
            "latent_seed_mse": round(latent_seed_mse, 4),
            "pixel_seed_mse": round(pixel_seed_mse, 4),
            "grad_norm_mu": round(gmu_norm, 4),
            "grad_norm_logvar": round(glv_norm, 4),
            "grad_norm_x": round(gx_norm, 4),
        },
        "example_latent_clean": ll.latent_to_4x4_list(mu[0]),
        "example_latent_gray": ll.latent_to_4x4_list(vae.encode_gaussian(x_gray)[0][0]),
        "example_dec_mu": ll.grid_to_01_list(dec_mu[0]),
        "example_dec_sample": ll.grid_to_01_list(dec_a[0]),
        "example_dec_gray": ll.grid_to_01_list(dec_gray[0]),
    }
    ll.save_json("s02_vae_codec.json", payload)
    print("[ok] saved work/s02_vae_codec.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
