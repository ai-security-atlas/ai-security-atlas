"""Step 4: train a tiny DDPM from scratch and watch it learn. Run from labs/:
    docker compose run --rm workbench python arch-diffusion/scripts/s04_train.py

The image model of Steps 1-3 was trained by the fixture maintainer. This step
trains one live, on 2D points instead of images, so you can watch the whole
recipe: the same linear schedule, the simplified noise-prediction objective
L_simple (Ho et al. 2020, equation (14), t uniform on 1..T, Adam at 2e-4), then
ancestral sampling from pure noise (Algorithm 2).
"""
import labkit

labkit.banner()

import torch  # noqa: E402

import difflab as D  # noqa: E402

base = D.moons()
spacing = D.loo_spacing(base)
print(f"2D training set: {base.shape[0]} points on two moon arcs scaled into [-1, 1]; "
      f"mean leave-one-out spacing {float(spacing.mean()):.3f}")

print(f"training EpsMLP ({sum(p.numel() for p in D.EpsMLP().parameters()):,} parameters) "
      f"{D.STEPS} steps, batch {D.BATCH}, Adam lr {D.LR:g}, t uniform on 1..1000:")
model, secs, curve = D.train_2d(base)
print(f"trained in {secs:.0f}s; L_simple fell from {curve[0]['l_simple']:.4f} (first window) "
      f"to {curve[-1]['l_simple']:.4f} (last window)")

samples = D.sample_2d(model)
nn_d = torch.cdist(samples, base).min(dim=1).values
g = torch.Generator().manual_seed(5)  # seeded: the control draw is fixed, like every other draw
null = torch.rand(D.SAMPLES, 2, generator=g) * 2.8 - 1.4  # uniform box control, no model
null_d = torch.cdist(null, base).min(dim=1).values
print(f"{'where do 2000 samples land?':>34} {'mean distance to data':>22}")
print(f"{'from the trained model':>34} {float(nn_d.mean()):>22.3f}")
print(f"{'from a uniform box (no model)':>34} {float(null_d.mean()):>22.3f}")
print(f"{'data point to its nearest peer':>34} {float(spacing.mean()):>22.3f}")
frac = float((nn_d < D.RADIUS).float().mean())
print(f"samples within r={D.RADIUS} of some training point: {frac:.3f} "
      f"(a uniform box gives {float((null_d < D.RADIUS).float().mean()):.3f})")

D.save_json("s04_train.json", {
    "n_points": int(base.shape[0]), "spacing": round(float(spacing.mean()), 4),
    "params": sum(p.numel() for p in model.parameters()),
    "steps": D.STEPS, "batch": D.BATCH, "lr": D.LR, "seconds": round(secs, 1),
    "curve": curve, "nn_mean": float(nn_d.mean()), "null_mean": float(null_d.mean()),
    "frac_radius": round(frac, 4), "null_frac_radius": round(float((null_d < D.RADIUS).float().mean()), 4),
    "data": [[round(float(x), 4), round(float(y), 4)] for x, y in base],
    "samples": [[round(float(x), 4), round(float(y), 4)] for x, y in samples[::10]],
})
