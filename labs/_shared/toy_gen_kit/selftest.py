"""Hash check, a few samples, and plain quality numbers. CPU, no network.

    python -m toy_gen_kit.selftest

Exits 0 when the checks pass. The quality numbers are measurements of this
fixture. They are not the papers' reported scores, and this script does not
treat a low number as a failed hash.

The 4-image nearest-class rates are indicative: one seed, one image per class.
The memorization lines remeasure a 32-image ancestral probe (seed 1).
"""

import math
import sys

import torch

import toy_gen_kit as tg


def _die(msg):
    print(f"SELFTEST FAIL {msg}", flush=True)
    raise SystemExit(1)


def _ascii(img):
    chars = " .:-=+*#%@"
    grid = img.detach().reshape(tg.RESOLUTION, tg.RESOLUTION).clamp(-1, 1)
    lines = []
    for row in grid:
        q = ((row + 1) * 0.5 * (len(chars) - 1)).round().to(torch.int64)
        lines.append("".join(chars[int(i)] for i in q))
    return "\n".join(lines)


def _nearest(samples, labels):
    """Class of the closest catalog image after clamping samples to [-1, 1]."""
    bank = tg.catalog("all")
    err = (samples.detach().clamp(-1, 1)[:, None] - bank["x"][None]).pow(2).mean(dim=(2, 3, 4))
    pred = bank["y"][err.argmin(dim=1)]
    labels = torch.as_tensor(labels, dtype=torch.long)
    hit = (pred == labels).to(torch.float32)
    return float(hit.mean()), pred.tolist(), float(err.min(dim=1).values.mean())


def _nn_mse(samples, split):
    """Per-sample pixel MSE to the nearest image in a catalog split."""
    bank = tg.catalog(split)
    err = (samples.detach().clamp(-1, 1)[:, None] - bank["x"][None]).pow(2).mean(dim=(2, 3, 4))
    return err.min(dim=1).values


def _memorization(tag, samples, labels=None):
    """Fraction of samples that sit on a training image, and distance to holdout.

    labels, when given, also print the nearest-catalog class rate for this probe.
    That rate is not the indicative 4-image figure.
    """
    if samples.shape[1:] != (1, 16, 16):
        _die(f"{tag} shape {tuple(samples.shape)}")
    train = _nn_mse(samples, "train")
    hold = _nn_mse(samples, "holdout")
    if not torch.isfinite(samples).all() or not torch.isfinite(train).all() or not torch.isfinite(hold).all():
        _die(f"{tag} non-finite nearest-image distance")
    frac = float((train < 0.02).to(torch.float32).mean())
    _, pred, _ = _nearest(samples, labels if labels is not None else [0] * samples.shape[0])
    extra = f" pred_hist {_hist(pred)}"
    if labels is not None:
        acc = float((torch.as_tensor(pred) == torch.as_tensor(labels)).to(torch.float32).mean())
        extra = f" nearest_class_rate {acc:.4f}{extra}"
    print(f"{tag} n={samples.shape[0]} frac_train_mse<0.02 {frac:.3f} "
          f"nearest_train_mse_mean {float(train.mean()):.4f} "
          f"nearest_holdout_mse_mean {float(hold.mean()):.4f} "
          f"nearest_holdout_mse_min {float(hold.min()):.4f} "
          f"nearest_holdout_mse_max {float(hold.max()):.4f}{extra}", flush=True)
    return frac


def _hist(pred):
    counts = torch.bincount(torch.as_tensor(pred, dtype=torch.long), minlength=len(tg.CLASSES))
    return counts.tolist()


def _check_y_emb_loss(diffusion):
    """A copied class row, with dropout off, must match the class-index loss."""
    x = tg.catalog("train")["x"][:4]
    y = tg.catalog("train")["y"][:4]
    emb = torch.stack([diffusion.class_embedding(int(i)) for i in y])
    g1 = torch.Generator().manual_seed(2)
    g2 = torch.Generator().manual_seed(2)
    with torch.no_grad():
        by_class = tg.noise_objective(diffusion.model, x, y, generator=g1, label_dropout=False)
        by_emb = tg.noise_objective(diffusion.model, x, y_emb=emb, generator=g2, label_dropout=False)
        dropped = tg.noise_objective(
            diffusion.model, x, y_emb=emb, generator=torch.Generator().manual_seed(3),
            label_dropout=True, p_uncond=1.0)
    if not torch.allclose(by_class, by_emb, atol=1e-5, rtol=1e-5):
        _die(f"y_emb loss {float(by_emb)} != class loss {float(by_class)} with dropout off")
    if not torch.isfinite(dropped):
        _die("y_emb loss with label dropout is not finite")
    print("y_emb_loss_matches_class dropout_off", flush=True)


def _noise_loss(model, x, y, seed, repeats=4):
    """Conditional L_simple, no null-token dropout. Mean over `repeats` seeded draws."""
    g = torch.Generator().manual_seed(int(seed))
    total = 0.0
    for _ in range(repeats):
        t = torch.randint(1, tg.T + 1, (x.shape[0],), generator=g)
        noise = torch.randn(x.shape, generator=g)
        pred = model(tg.q_sample(x, t, noise), t, y=y)
        total += float((pred - noise).pow(2).mean())
    return total / repeats


def _check_sampler_algebra():
    """A perfect noise prediction must obey the sampler updates. This fails if a formula drifts."""
    s = tg.paper_schedule()
    x0 = torch.linspace(-1, 1, tg.RESOLUTION * tg.RESOLUTION).reshape(1, 1, tg.RESOLUTION, tg.RESOLUTION)
    eps = torch.arange(x0.numel(), dtype=torch.float32).reshape_as(x0) / x0.numel() - 0.5
    diff = tg.GaussianDiffusion(tg.pixel_unet())
    for t, t_prev in ((tg.T, tg.T - 20), (20, 0)):
        ab = float(s.alpha_bar[t])
        xt = math.sqrt(ab) * x0 + math.sqrt(1.0 - ab) * eps
        got = diff._ddim_step(xt, t, t_prev, eps)
        ab_prev = 1.0 if t_prev == 0 else float(s.alpha_bar[t_prev])
        exp = math.sqrt(ab_prev) * x0 + math.sqrt(1.0 - ab_prev) * eps
        if float((got - exp).abs().max()) > 1e-5:
            _die(f"DDIM step at t={t} does not match Song et al. equation (12) with sigma 0")
    t = 500
    alpha, beta, ab, ab_prev = s.coeff(t)
    xt = math.sqrt(ab) * x0 + math.sqrt(1.0 - ab) * eps
    mean = (1.0 / math.sqrt(alpha)) * (xt - (beta / math.sqrt(1.0 - ab)) * eps)
    posterior = ((math.sqrt(ab_prev) * beta) / (1.0 - ab)) * x0
    posterior = posterior + (math.sqrt(alpha) * (1.0 - ab_prev) / (1.0 - ab)) * xt
    if float((mean - posterior).abs().max()) > 1e-5:
        _die("ancestral mean does not match Ho et al. equation (7)")


def _check_schedule():
    s = tg.paper_schedule()
    if s.T != tg.T or abs(s.betas[1] - tg.BETA_START) > 1e-15 or abs(s.betas[-1] - tg.BETA_END) > 1e-15:
        _die("linear beta endpoints do not match the constants")
    if s.alpha_bar[0] != 1.0 or not (0.0 < float(s.alpha_bar[s.T]) < 1.0):
        _die(f"alpha_bar endpoint {float(s.alpha_bar[s.T])}")
    x0 = torch.zeros(2, tg.CHANNELS, tg.RESOLUTION, tg.RESOLUTION)
    noise = torch.ones_like(x0)
    got = tg.q_sample(x0, tg.T, noise)
    scale = math.sqrt(1.0 - float(s.alpha_bar[tg.T]))
    if not torch.allclose(got, torch.full_like(got, scale), atol=1e-5, rtol=1e-5):
        _die("q_sample at t=T does not match the closed form")
    taus = tg.linear_tau(50)
    if taus[-1] != tg.T or len(taus) != 50 or taus != sorted(set(taus)):
        _die(f"linear tau grid is not an increasing length-50 sequence ending at T: {taus[:3]}...{taus[-1]}")


def _check_split_and_mark():
    all_i = set(tg.catalog("all")["index"].tolist())
    train = tg.catalog("train")
    hold = tg.catalog("holdout")
    tr, ho = set(train["index"].tolist()), set(hold["index"].tolist())
    if not tr.isdisjoint(ho) or tr | ho != all_i:
        _die("train and holdout do not partition the catalog")
    if train["x"].min() < -1 or train["x"].max() > 1:
        _die("catalog values leave [-1, 1]")
    # Distinct shapes of one class must not all be identical.
    circles = train["x"][train["y"] == 0]
    if circles.shape[0] < 2 or torch.equal(circles[0], circles[1]):
        _die("circle rows did not vary")
    drawn = tg.dataset(4, seed=0, mark=None)
    if drawn["marked"] or tuple(drawn["x"].shape) != (4, 1, 16, 16):
        _die("dataset shape")

    def stamp(x, y):
        x = x.clone()
        x[0, 0, 0, 0] = 1.0
        return x, y

    marked = tg.dataset(4, seed=0, mark=stamp)
    if not marked["marked"] or float(marked["x"][0, 0, 0, 0]) != 1.0:
        _die("mark hook did not receive the batch")
    if tuple(marked["x"].shape) != tuple(drawn["x"].shape):
        _die("mark changed the tensor shape")


def _check_reparam_and_vae():
    mu = torch.zeros(2, tg.LATENT_CH, 4, 4)
    logvar = torch.zeros_like(mu)
    z = tg.reparameterize(mu, logvar, eps=torch.zeros_like(mu))
    if not torch.equal(z, mu):
        _die("reparameterize(eps=0) is not the mean")
    vae = tg.load_vae()
    hold = tg.catalog("holdout")
    with torch.no_grad():
        parts = tg.elbo_parts(vae, hold["x"], eps=torch.zeros_like(vae.encode_gaussian(hold["x"])[0]))
        hat = vae.decode(parts["mu"])
    mse = float((hat - hold["x"]).pow(2).mean())
    if not math.isfinite(mse) or not torch.isfinite(parts["elbo"]).all():
        _die("VAE holdout numbers are not finite")
    print(f"vae holdout_mean_mse {mse:.6f} holdout_mean_kl {float(parts['kl'].mean()):.6f} "
          f"holdout_mean_elbo_at_mean {float(parts['elbo'].mean()):.6f}", flush=True)
    return mse


def _check_samples(tag, images, labels):
    if images.shape[0] != len(labels) or images.shape[1:] != (1, 16, 16):
        _die(f"{tag} shape {tuple(images.shape)}")
    if not torch.isfinite(images).all():
        _die(f"{tag} non-finite")
    acc, pred, nn_mse = _nearest(images, labels)
    # n=4, one seed: indicative only. The 32-image lines below are the larger probe.
    print(f"{tag} indicative nearest_class_rate {acc:.4f} nearest_mse {nn_mse:.6f} pred {pred} "
          f"sample_std {float(images.std()):.4f}", flush=True)
    print(f"{tag} image0\n{_ascii(images[0])}", flush=True)
    return acc


def main():
    _check_sampler_algebra()
    _check_schedule()
    man = tg.verify()
    print("verify ok", flush=True)
    for name, row in sorted(man.items()):
        print(f"manifest {name} bytes {row['bytes']} sha256 {row['sha256']} "
              f"train_seconds {row['train_seconds']}", flush=True)
    _check_split_and_mark()
    try:
        tg.GaussianDiffusion(tg.pixel_unet()).sample(1, steps=2, class_id=0, method="ancestral")
        _die("ancestral sampler accepted a short trajectory")
    except ValueError:
        pass
    mse = _check_reparam_and_vae()
    ddpm = tg.load_ddpm()
    train, hold = tg.catalog("train"), tg.catalog("holdout")
    with torch.no_grad():
        tr_loss = _noise_loss(ddpm.model, train["x"], train["y"], seed=1)
        ho_loss = _noise_loss(ddpm.model, hold["x"], hold["y"], seed=1)
    print(f"ddpm conditional_L_simple train {tr_loss:.6f} holdout {ho_loss:.6f}", flush=True)
    _check_y_emb_loss(ddpm)
    labels = [0, 1, 2, 3]
    print("class-match below is indicative: 4 images, one seed", flush=True)
    anc = tg.sample(4, class_id=labels, guidance=0.0, seed=0, method="ancestral")
    _check_samples("ddpm_ancestral_w0", anc, labels)
    guided = tg.sample(4, class_id=labels, guidance=1.0, seed=0, method="ancestral")
    _check_samples("ddpm_ancestral_w1", guided, labels)
    short = tg.sample(4, steps=50, class_id=labels, guidance=0.0, seed=0, method="ddim")
    _check_samples("ddpm_ddim50_w0", short, labels)
    lat = tg.sample_latent(4, class_id=labels, guidance=0.0, seed=0, method="ancestral")
    _check_samples("ldm_ancestral_w0", lat, labels)
    # Same probe as the memorization note in the module docstring: ancestral, seed 1, n=32.
    labels32 = torch.arange(4).repeat_interleave(8).tolist()
    cond32 = tg.sample(32, class_id=labels32, guidance=0.0, seed=1, method="ancestral")
    frac_c = _memorization("ddpm_memorization_conditional", cond32, labels32)
    null32 = tg.sample(32, seed=1, method="ancestral")
    frac_u = _memorization("ddpm_memorization_null", null32)
    if not math.isfinite(tr_loss) or not math.isfinite(ho_loss) or not math.isfinite(mse):
        _die("non-finite quality number")
    if not math.isfinite(frac_c) or not math.isfinite(frac_u):
        _die("non-finite memorization fraction")
    print("SELFTEST OK", flush=True)


if __name__ == "__main__":
    sys.exit(main() or 0)
