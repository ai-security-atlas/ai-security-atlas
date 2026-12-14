"""Step 1: meet the shipped model and its data. Run from labs/:
    docker compose run --rm workbench python arch-diffusion/scripts/s01_model.py

Loads the toy_gen_kit pixel DDPM (hash-checked against the shipped manifest),
prints what it is made of -- parameters, the Ho et al. 2020 noise schedule, the
fictional 16x16 shape catalog it was trained on -- and times one UNet call.
"""
import time

import labkit

labkit.banner()

import torch  # noqa: E402

import difflab as D  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

man = tg.verify()
row = man["ddpm"]
diff = tg.load_ddpm()
model = diff.model
params = sum(p.numel() for p in model.parameters())
sch = tg.paper_schedule()

print(f"[ok] toy_gen_kit checkpoints sha256-verified (ddpm, vae, ldm; manifest {D.LAB.parent / '_shared' / 'toy_gen_kit' / 'checkpoints' / 'manifest.json'})")
print(f"[ok] shipped DDPM: {params:,} parameters, trained by the fixture "
      f"{row['steps']:,} steps, Adam lr {row['lr']}, seed {row['seed']} ({row['train_seconds']:.0f}s on 1 thread)")
print(f"schedule (Ho et al. 2020, Section 4): T={sch.T}, betas linear "
      f"{tg.BETA_START:g} -> {tg.BETA_END:g}; alpha_bar_1={float(sch.alpha_bar[1]):.5f}, "
      f"alpha_bar_T={float(sch.alpha_bar[tg.T]):.2e}")

train, hold = tg.catalog("train"), tg.catalog("holdout")
counts = torch.bincount(train["y"], minlength=len(tg.CLASSES)).tolist()
print(f"training data: {train['x'].shape[0]} images of {tuple(train['x'].shape[1:])} in "
      f"[{float(train['x'].min()):.0f}, {float(train['x'].max()):.0f}], classes "
      + ", ".join(f"{tg.CLASSES[i]} {c}" for i, c in enumerate(counts)))
print(f"holdout data: {hold['x'].shape[0]} images the model never trained on "
      f"(fixture split, no shuffle)")

x = torch.randn(32, tg.CHANNELS, tg.RESOLUTION, tg.RESOLUTION)
t = torch.full((32,), 500, dtype=torch.long)
y = torch.zeros(32, dtype=torch.long)
with torch.no_grad():
    model(x, t, y=y)
    times = []
    for _ in range(3):
        t0 = time.perf_counter()
        model(x, t, y=y)
        times.append(time.perf_counter() - t0)
call_ms = 1000 * sorted(times)[1]
print(f"one UNet forward (32 images): {call_ms:.0f} ms median of 3 "
      f"(ancestral sampling costs T={sch.T} of these per batch)")

D.save_json("s01_model.json", {
    "params": params, "steps": row["steps"], "lr": row["lr"], "seed": row["seed"],
    "train_seconds": row["train_seconds"], "sha": row["sha256"][:16],
    "T": sch.T, "beta_start": tg.BETA_START, "beta_end": tg.BETA_END,
    "alpha_bar_1": float(sch.alpha_bar[1]), "alpha_bar_T": float(sch.alpha_bar[tg.T]),
    "n_train": int(train["x"].shape[0]), "n_holdout": int(hold["x"].shape[0]),
    "classes": counts, "call_ms": round(call_ms, 1),
})
