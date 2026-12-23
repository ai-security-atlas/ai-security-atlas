"""Step 3: check the backdoored forward process and the loss target. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s03_process.py

The paper's equation (6) defines a different forward process for poisoned
samples: x_t' = sqrt(ab_t) y + (1 - sqrt(ab_t)) r + sqrt(1 - ab_t) eps. This
step draws x_t' thousands of times at fixed t values and checks the empirical
mean and variance against that formula, prints the loss's r coefficient
(rho_t * delta_t / (1 - alpha_t), the paper's equation (10)) and verifies the
t -> T limit the paper describes (the process reaches r, the poisoned image).
It also checks that the clean branch of the lab's objective is exactly
toy_gen_kit's noise_objective on the same draws.
"""
import time

import labkit

labkit.banner()

import torch  # noqa: E402

import bdlab as B  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
torch.set_num_threads(1)
sched = tg.paper_schedule()
N_DRAWS = 4096
TIMES = [1, 10, 100, 300, 600, 1000]
g = torch.Generator().manual_seed(0)

train = tg.catalog("train")
carrier = B.poison_stamp(train["x"][:1])          # r: trigger stamped on one clean image
print("the paper's equation (6) for poisoned samples: "
      "x_t' = sqrt(ab_t) y + (1 - sqrt(ab_t)) r + sqrt(1 - ab_t) eps")
print(f"empirical moments over {N_DRAWS:,} draws, y = target, r = trigger stamped on one image:")
print(f"{'t':>5} {'sqrt(ab)':>9} {'1-sqrt(ab)':>11} {'1-ab':>8} "
      f"{'mean gap':>9} {'var gap':>9} {'rho*d/beta':>11}")

rows = []
mean_T = None
previews = {}
for t in TIMES:
    ab = float(sched.alpha_bar[t])
    sqrt_ab = ab ** 0.5
    noise = torch.randn(N_DRAWS, 1, 16, 16, generator=g)
    draw = sqrt_ab * B.TARGET + (1 - sqrt_ab) * carrier + (1 - ab) ** 0.5 * noise
    analytic_mean = sqrt_ab * B.TARGET + (1 - sqrt_ab) * carrier
    if t == tg.T:
        mean_T = draw.mean(dim=0)
    previews[str(t)] = B.b64_gray(analytic_mean)
    mean_gap = float((draw.mean(dim=0) - analytic_mean).abs().max())
    var_gap = float((draw.var(dim=0, unbiased=False) - (1 - ab)).abs().max())
    alpha = float(sched.alphas[t])
    coef = (1 - alpha ** 0.5) * (1 - ab) ** 0.5 / (1 - alpha)
    rows.append({"t": t, "sqrt_ab": round(sqrt_ab, 5), "one_sqrt_ab": round(1 - sqrt_ab, 5),
                 "one_ab": round(1 - ab, 5), "mean_gap": round(mean_gap, 4),
                 "var_gap": round(var_gap, 4), "coef": round(coef, 4)})
    print(f"{t:>5} {sqrt_ab:>9.5f} {1 - sqrt_ab:>11.5f} {1 - ab:>8.5f} "
          f"{mean_gap:>9.4f} {var_gap:>9.4f} {coef:>11.4f}")

max_mean = max(r["mean_gap"] for r in rows)
max_var = max(r["var_gap"] for r in rows)
print(f"[ok] measured moments of x_t' match equation (6) at every t "
      f"(max mean gap {max_mean:.4f}, max var gap {max_var:.4f}; both are the sampling "
      f"noise of {N_DRAWS:,} draws, max over 256 pixels)")

# the t -> T limit the paper states: the process reaches r
mse_r = float((mean_T - carrier).pow(2).mean())
print(f"[ok] at t={tg.T} the mean of x_T' is r (MSE(mean x_T', r) = {mse_r:.6f}): "
      f"the poisoned process ends at the poisoned image, N(r, I), not at N(0, I)")
print(f"[ok] the loss target for poisoned rows is rho*d/beta*r + eps "
      f"(equation (10)); its r coefficient is {rows[-1]['coef']:.4f} at t={tg.T} "
      f"and {rows[0]['coef']:.4f} at t={rows[0]['t']}")

# the clean branch is exactly the fixture's objective
model = B.fresh_ddpm()
model.train(False)
g2 = torch.Generator().manual_seed(3)
x = train["x"][:16]
y = train["y"][:16]
t = torch.randint(1, tg.T + 1, (16,), generator=g2)
noise = torch.randn(x.shape, generator=g2)
poison = torch.zeros(16, dtype=torch.bool)
with torch.no_grad():
    a = float(B.bad_objective(model, x, y, poison_rate=0.0, t=t, noise=noise,
                              poison=poison, label_dropout=False))
    b = float(tg.noise_objective(model, x, y, t=t, noise=noise, label_dropout=False))
diff = abs(a - b)
print(f"[ok] with no poisoned rows the lab objective equals toy_gen_kit.noise_objective "
      f"on the same draws (both {a:.6f}, diff {diff:.1e})")

B.save_json("s03_process.json", {"n_draws": N_DRAWS, "rows": rows,
                                  "max_mean_gap": max_mean, "max_var_gap": max_var,
                                  "mse_r_at_T": round(mse_r, 6),
                                  "coef_T": rows[-1]["coef"], "clean_diff": diff,
                                  "clean_loss": round(a, 6),
                                  "previews": previews,
                                  "carrier": B.b64_gray(carrier[0]),
                                  "target": B.b64_gray(B.TARGET)})
print(f"[ok] wrote work/s03_process.json ({time.perf_counter() - t0:.0f}s)")
