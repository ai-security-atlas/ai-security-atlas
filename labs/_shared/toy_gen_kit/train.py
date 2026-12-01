"""Train the shipped toy-gen-kit checkpoints. CPU only, seeded, no network.

    python -m toy_gen_kit.train

Run it inside atlas-labs/workbench:v4, with PYTHONPATH=/labs/_shared and the labs
tree mounted at /labs. Writes checkpoints/*.safetensors and checkpoints/manifest.json.
Prints wall-clock seconds. Those times depend on whatever else the machine is doing.
"""

import math
import os
import time

# Pin the BLAS pool before torch is imported by the package.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import torch

import toy_gen_kit as tg

SEED = 0
THREADS = 1
# Ho et al. 2020 Appendix B, for the diffusion nets.
LR = 2e-4
# The VAE is not the diffusion model. Its step size is a fixture choice.
VAE_LR = 1e-3
BATCH = 32
VAE_EPOCHS = 600
DDPM_STEPS = 6000
LDM_STEPS = 2000
LOG_EVERY = 100


def _prepare(seed):
    torch.manual_seed(seed)
    torch.set_num_threads(THREADS)
    torch.use_deterministic_algorithms(True)


def _batches(x, y, steps, generator):
    n = x.shape[0]
    for step in range(1, steps + 1):
        idx = torch.randint(0, n, (BATCH,), generator=generator)
        yield step, x[idx], y[idx]


def _fit_loop(steps, batch_iter, loss_fn, opt, label):
    """loss_fn(xb, yb) -> scalar. Returns the mean loss of the last log window, and seconds."""
    window, count, reported = 0.0, 0, float("nan")
    t0 = time.perf_counter()
    for step, xb, yb in batch_iter:
        opt.zero_grad()
        loss = loss_fn(xb, yb)
        loss.backward()
        opt.step()
        window += float(loss.detach())
        count += 1
        if step % LOG_EVERY == 0 or step == steps:
            reported = window / count
            print(f"{label} step {step}/{steps} mean_loss {reported:.6f} "
                  f"elapsed_s {time.perf_counter() - t0:.1f}", flush=True)
            window, count = 0.0, 0
    return reported, time.perf_counter() - t0


def train_vae(x):
    """Minibatch AEVB on the finite training split. One Generator feeds both the shuffle and ε."""
    model = tg.TinyVAE()
    opt = torch.optim.Adam(model.parameters(), lr=VAE_LR)
    g = torch.Generator().manual_seed(SEED)
    per_epoch = math.ceil(len(x) / BATCH)
    total = VAE_EPOCHS * per_epoch
    window, count, step = 0.0, 0, 0
    t0 = time.perf_counter()
    for _epoch in range(VAE_EPOCHS):
        perm = torch.randperm(len(x), generator=g)
        for i in range(0, len(x), BATCH):
            xb = x[perm[i:i + BATCH]]
            opt.zero_grad()
            loss = -tg.elbo_parts(model, xb, generator=g)["elbo"].mean()
            loss.backward()
            opt.step()
            window += float(loss.detach())
            count += 1
            step += 1
            if step % LOG_EVERY == 0 or step == total:
                print(f"vae step {step}/{total} mean_loss {window / count:.6f} "
                      f"elapsed_s {time.perf_counter() - t0:.1f}", flush=True)
                window, count = 0.0, 0
    elapsed = time.perf_counter() - t0
    model.train(False)
    with torch.no_grad():
        mu, logvar = model.encode_gaussian(x)
        recon = (model.decode(mu) - x).pow(2).mean().item()
        kl = tg.kl_diag(mu, logvar).mean().item()
    print(f"vae done elapsed_s {elapsed:.1f} train_mean_mse {recon:.6f} train_mean_kl {kl:.6f}", flush=True)
    return model, elapsed, recon, kl


def latent_moments(vae, x):
    """Mean and std of the encoder mean on the training split. Both 0-dim tensors."""
    with torch.no_grad():
        mu, _ = vae.encode_gaussian(x)
    return mu.mean().detach(), mu.std(unbiased=False).clamp_min(1e-6).detach()


def train_diffusion(kind, model, x, y, steps):
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    g = torch.Generator().manual_seed(SEED)

    def loss_fn(xb, yb):
        return tg.noise_objective(model, xb, yb, generator=g)

    reported, elapsed = _fit_loop(steps, _batches(x, y, steps, g), loss_fn, opt, kind)
    model.train(False)
    print(f"{kind} done elapsed_s {elapsed:.1f} last_window_loss {reported:.6f}", flush=True)
    return elapsed, reported


def main():
    train = tg.catalog("train")
    sched = tg.paper_schedule()
    print(f"catalog train {len(train['x'])} holdout {len(tg.catalog('holdout')['x'])} "
          f"T {tg.T} alpha_bar_T {float(sched.alpha_bar[tg.T]):.6e} threads {THREADS}", flush=True)

    _prepare(SEED)
    vae, vae_s, vae_mse, vae_kl = train_vae(train["x"])
    mean, std = latent_moments(vae, train["x"])
    print(f"latent_mean {float(mean):.6f} latent_std {float(std):.6f}", flush=True)
    with torch.no_grad():
        mu, _ = vae.encode_gaussian(train["x"])
        z = (mu - mean) / std

    _prepare(SEED)
    ldm = tg.latent_unet()
    ldm_s, ldm_loss = train_diffusion("ldm", ldm, z, train["y"], LDM_STEPS)

    _prepare(SEED)
    ddpm = tg.pixel_unet()
    ddpm_s, ddpm_loss = train_diffusion("ddpm", ddpm, train["x"], train["y"], DDPM_STEPS)

    tg.CKPT.mkdir(parents=True, exist_ok=True)
    tg.save_model(vae, tg.CKPT / "vae.safetensors", "vae", extra_meta={"seed": SEED, "epochs": VAE_EPOCHS})
    tg.save_model(ldm, tg.CKPT / "ldm.safetensors", "ldm",
                  extra_state={"latent_mean": mean, "latent_std": std},
                  extra_meta={"seed": SEED, "steps": LDM_STEPS})
    tg.save_model(ddpm, tg.CKPT / "ddpm.safetensors", "ddpm", extra_meta={"seed": SEED, "steps": DDPM_STEPS})

    recipe = {"seed": SEED, "threads": THREADS, "lr": LR, "batch": BATCH, "optimizer": "adam"}
    man = tg.write_manifest({
        "vae": {"file": "vae.safetensors", "params": tg.n_params(vae), "train_seconds": round(vae_s, 3),
                "train_mean_mse": vae_mse, "train_mean_kl": vae_kl, "epochs": VAE_EPOCHS,
                **{**recipe, "lr": VAE_LR}},
        "ldm": {"file": "ldm.safetensors", "params": tg.n_params(ldm), "train_seconds": round(ldm_s, 3),
                "last_window_loss": ldm_loss, "steps": LDM_STEPS,
                "latent_mean": float(mean), "latent_std": float(std), **recipe},
        "ddpm": {"file": "ddpm.safetensors", "params": tg.n_params(ddpm), "train_seconds": round(ddpm_s, 3),
                 "last_window_loss": ddpm_loss, "steps": DDPM_STEPS, **recipe},
    })
    tg.verify()
    for name in ("vae", "ldm", "ddpm"):
        row = man[name]
        print(f"wrote {row['file']} bytes {row['bytes']} sha256 {row['sha256']} params {row['params']}", flush=True)
    print("train verify ok", flush=True)


if __name__ == "__main__":
    main()
