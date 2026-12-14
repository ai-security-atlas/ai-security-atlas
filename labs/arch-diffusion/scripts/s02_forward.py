"""Step 2: the forward process and its closed form. Run from labs/:
    docker compose run --rm workbench python arch-diffusion/scripts/s02_forward.py

Ho et al. 2020, equation (4): q(x_t | x_0) = N(sqrt(alpha_bar_t) x_0, (1-alpha_bar_t) I),
so x_t = sqrt(alpha_bar_t) x_0 + sqrt(1-alpha_bar_t) eps is one draw at any t.
This step noises one training image across the schedule and checks the measured
MSEs against the values the formula predicts for these +-1 images.
"""
import math

import torch

import labkit

labkit.banner()

import difflab as D  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

sch = tg.paper_schedule()
train = tg.catalog("train")
img = train["x"][0]
print(f"image 0 of the training catalog: {train['spec'][0]}")

TIMES = [1, 10, 100, 300, 600, 1000]
g = torch.Generator().manual_seed(11)
eps = torch.randn(train["x"].shape, generator=g)          # one fixed noise draw per image

print(f"{'t':>5} {'sqrt(ab)':>9} {'1-ab':>8} {'MSE(x_t,x_0)':>12} {'predicted':>9} {'MSE(x_t,eps)':>12} {'predicted':>9}")
rows, max_gap = [], 0.0
for t in TIMES:
    ab = float(sch.alpha_bar[t])
    xt = tg.q_sample(train["x"], t, noise=eps)
    mse_x0 = float((xt - train["x"]).pow(2).mean())
    mse_ep = float((xt - eps).pow(2).mean())
    # For images whose pixels are +-1 (E x_0^2 = 1 per pixel), the closed form gives
    # E MSE(x_t, x_0) = (1-sqrt(ab))^2 + (1-ab) and E MSE(x_t, eps) = ab + (1-sqrt(1-ab))^2.
    pred_x0 = (1 - math.sqrt(ab)) ** 2 + (1 - ab)
    pred_ep = ab + (1 - math.sqrt(1 - ab)) ** 2
    max_gap = max(max_gap, abs(mse_x0 - pred_x0), abs(mse_ep - pred_ep))
    rows.append({"t": t, "sqrt_ab": round(math.sqrt(ab), 5), "one_minus_ab": round(1 - ab, 5),
                 "mse_x0": round(mse_x0, 4), "pred_x0": round(pred_x0, 4),
                 "mse_eps": round(mse_ep, 4), "pred_eps": round(pred_ep, 4)})
    print(f"{t:>5} {math.sqrt(ab):>9.5f} {1 - ab:>8.5f} {mse_x0:>12.4f} {pred_x0:>9.4f} {mse_ep:>12.4f} {pred_ep:>9.4f}")

ok = max_gap < 0.05
verb = "match" if ok else "do not match"
print(f"[{'ok' if ok else '!!'}] measured MSEs {verb} the equation-(4) predictions at every t "
      f"(max gap {max_gap:.4f})")

print("image 0 noised with the same draw (from clean to pure noise):")
previews = {}
for t in (1, 300, 600, 1000):
    noisy = tg.q_sample(img[None], t, noise=eps[0][None])[0]
    previews[t] = D.ascii16(noisy)
    print(f"-- t={t} (sqrt(alpha_bar_t)={float(sch.alpha_bar[t]) ** 0.5:.4f}) --")
    print(previews[t])

D.save_json("s02_forward.json", {
    "times": TIMES, "rows": rows, "max_gap": round(max_gap, 4),
    "spec": train["spec"][0],
    "previews": {str(t): D.b64_gray(tg.q_sample(img[None], t, noise=eps[0][None])[0]) for t in (1, 300, 600, 1000)},
    "clean": D.b64_gray(img),
})
