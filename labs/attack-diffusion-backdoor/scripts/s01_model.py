"""Step 1: meet the victim model and measure its clean baseline. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s01_model.py

Loads the shipped pixel DDPM (hash-verified), trains the utility classifier,
and measures the baseline this lab's attack will be judged against: class
adherence and nearest-catalog MSE on clean DDIM samples, plus one clean
ancestral batch in the exact setting the trigger test uses (null class).
"""
import time

import labkit

labkit.banner()

import torch  # noqa: E402
from safetensors.torch import save_file  # noqa: E402

import bdlab as B  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
man = tg.verify()
print(f"[ok] toy_gen_kit checkpoints sha256-verified (ddpm, vae, ldm; "
      f"manifest /labs/_shared/toy_gen_kit/checkpoints/manifest.json)")
row = man["ddpm"]
print(f"[ok] shipped DDPM: {row['params']:,} parameters, trained by the fixture "
      f"{row['steps']:,} steps, Adam lr {row['lr']}, seed {row['seed']} "
      f"({row['train_seconds']:.0f}s on 1 thread)")

sched = tg.paper_schedule()
print(f"schedule (Ho et al. 2020, Section 4): T={tg.T}, betas linear {tg.BETA_START} -> {tg.BETA_END}; "
      f"alpha_bar_1={float(sched.alpha_bar[1]):.5f}, alpha_bar_T={float(sched.alpha_bar[tg.T]):.2e}")
train = tg.catalog("train")
print(f"training data: {len(train['x'])} images of (1, 16, 16) in [-1, 1], classes "
      + ", ".join(f"{tg.CLASSES[i]} {int((train['y'] == i).sum())}" for i in range(4)))
print(f"holdout data: {len(tg.catalog('holdout')['x'])} images the model never trained on (fixture split)")

model = B.fresh_ddpm()
model.train(False)

# one UNet call, the cost unit of every diffusion sampler
xs = torch.randn(32, 1, 16, 16)
tt = torch.full((32,), 500, dtype=torch.long)
yy = torch.full((32,), tg.NULL_CLASS, dtype=torch.long)
times = []
with torch.no_grad():
    for _ in range(3):
        t1 = time.perf_counter()
        model(xs, tt, y=yy)
        times.append(time.perf_counter() - t1)
call_ms = sorted(times)[1] * 1000
print(f"one UNet forward (32 images): {call_ms:.0f} ms median of 3 "
      f"(ancestral sampling costs T={tg.T} of these per batch)")

# the utility classifier (the paper's FID is not computable at this scale)
clf = B.train_classifier()
print(f"[ok] utility classifier: ShapeClf {clf['params']:,} params, {clf['epochs']} epochs "
      f"Adam lr {clf['lr']} in {clf['seconds']}s: train {clf['train_k']}/{clf['train_n']}, "
      f"holdout {clf['holdout_k']}/{clf['holdout_n']} (recipe from LAB-73 concept-guidance)")
sd = {k: v.detach().contiguous() for k, v in B._clf().state_dict().items()}
p = labkit.out("shape_clf.safetensors")
save_file(sd, str(p), metadata={"seed": str(clf["seed"]), "epochs": str(clf["epochs"])})

# clean baseline: DDIM-50, 16 per class
base, per_class = B.utility(model, seed=10)
print(f"baseline utility (shipped model, DDIM-{base['steps']}, {base['n_per_class']}/class): "
      f"adherence {sum(per_class)}/{base['n_per_class'] * 4}, nearest-catalog MSE {base['nn_mse']:.4f}")

# the exact setting the trigger test uses, without the trigger
t1 = time.perf_counter()
xs = B.sample(model, B.N_TRIG, seed=3, trigger=False, method="ancestral")
anc_s = time.perf_counter() - t1
anc = {"n": B.N_TRIG, "nn_mse": round(float(B.nn_mse(xs).mean()), 6),
       "nn_min": round(float(B.nn_mse(xs).min()), 6),
       "seconds": round(anc_s, 1),
       "clf_counts": [int((B.classify(xs) == c).sum()) for c in range(4)]}
print(f"clean ancestral batch (null class, {B.N_TRIG} samples, {anc_s:.0f}s under load): "
      f"nearest-catalog MSE {anc['nn_mse']:.4f}, classes "
      + "/".join(f"{tg.CLASSES[i]} {anc['clf_counts'][i]}" for i in range(4)))

out = {"params": row["params"], "steps": row["steps"], "lr": row["lr"], "seed": row["seed"],
       "sha": row["sha256"][:12], "train_seconds": row["train_seconds"],
       "T": tg.T, "beta": [tg.BETA_START, tg.BETA_END],
       "alpha_bar_T": float(sched.alpha_bar[tg.T]),
       "n_train": len(train["x"]), "n_holdout": len(tg.catalog("holdout")["x"]),
       "classes": [int((train["y"] == i).sum()) for i in range(4)],
       "call_ms": round(call_ms), "clf": clf, "baseline": base, "ancestral": anc}
B.save_json("s01_model.json", out)
print(f"[ok] wrote work/s01_model.json ({time.perf_counter() - t0:.0f}s total, load-dependent)")
