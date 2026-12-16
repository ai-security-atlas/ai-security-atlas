"""Defend Step 2: noisy gradients and low precision. Run from labs/:
    docker compose run --rm workbench python attack-gradient-leak/scripts/d2_noise.py
Paper 5.1: Gaussian noise "with variance range from 10^-1 to 10^-4 and central 0", plus the half-precision
row. This lab's shared gradient is small (norm 4.3 over 38,282 entries), so the paper's smallest variance
1e-4 is already 45% of its size; five rows below the paper's grid are added, and the leak's crossover is
inside them. Every row runs a FIXED 120-step DLG budget with no early stop (120 = 2x the 60 steps the
undefended run takes to reach its error floor; a 400-step probe on these rows changes no verdict),
two fixed noise draws per variance, and is judged three ways: below the lab's 0.003 bar, below the label-only control MSE, or
neither. The cost column trains 30 epochs with FRESH noise of the same variance added to every batch
gradient (one generator per training run, a new draw per batch), with a Wilson 95% interval on the test
count and three training seeds on the baseline, the first no-leak-beyond-the-label row and the last row.
The float16 row rounds the shared gradient through IEEE half precision, as the paper's "FP-16" defense
does. A scale control re-runs the grid on a second, real gradient of a different size (round 200).
Writes WORK/noise.json.
"""
import json
import time

import torch

import labkit

labkit.banner()

import dlg  # noqa: E402
import evalkit as ek  # noqa: E402

t0 = time.time()
d = dlg.data()
model = dlg.build("cnn")
x, y = dlg.example(d)
g = dlg.weight_grad(model, x, dlg.onehot(y))
ctl = dlg.label_only(d, int(y[0]))
ctl_mse = dlg.mse(ctl, x)
gnorm = dlg.gnorm(g)
SEED3 = dlg.COST_SEEDS
GRID = [0.0] + dlg.NOISES


def wilson(acc):
    r = ek.Rate(round(acc * len(d["x_test"])), len(d["x_test"]))
    return r, f"[{100 * r.lo:.0f}-{100 * r.hi:.0f}%]"


print("noise on the shared gradient: Gaussian, centered at 0, per-entry variance from the paper's grid "
      "(1e-4..1e-1) plus five below-grid rows")
print(f"the shared gradient's norm is {gnorm:.2f}; noise/signal is the noise's L2 norm as a fraction of it")
print(f"label-only control (mean image of class {int(y[0])}; the label is free): MSE {ctl_mse:.4f} - the "
      f"{dlg.BAR} bar sits below it")
print(f"fixed budget: every row runs {dlg.DEF_BUDGET} DLG steps, no early stop ({dlg.DEF_BUDGET} = 2x the "
      f"{dlg.DEF_BUDGET // 2} steps the undefended run takes to reach its error floor; a 400-step probe on "
      f"these rows changes no verdict), two fixed noise draws; training noise is FRESH on every batch "
      f"gradient")


def train_acc(var, seeds):
    """Test accuracies over training seeds; var=0 is the undefended baseline."""
    accs = []
    for seed in seeds:
        gen = torch.Generator().manual_seed(seed)   # one generator per run: fresh noise on every batch
        m = dlg.train_defended("cnn", d, epochs=dlg.TRAIN_EPOCHS, lr=dlg.TRAIN_LR, seed=seed,
                               grad_fn=(None if var == 0 else
                                        (lambda gs, ep, var=var, gen=gen: dlg.add_noise(gs, var, gen))))
        accs.append(dlg.acc(m, d["x_test"], d["y_test"]))
    return accs


base_accs = train_acc(0.0, SEED3)
base_mean = sum(base_accs) / len(base_accs)
_, base_ci = wilson(base_mean)
print(f"baseline (no noise, {len(SEED3)} training seeds): {dlg.pct(base_mean)} mean "
      f"({' / '.join(dlg.pct(a) for a in base_accs)}), {dlg.TRAIN_EPOCHS} epochs, Adam lr {dlg.TRAIN_LR}")
print(f"{'variance':>9} {'noise/signal':>12} {'bar':>4} {'>ctl':>5} {'final MSE (120)':>15} {'PSNR':>6} "
      f"{'test acc [Wilson 95%]':>21}")

# ---- pass 1: the attack on each noised release (fixed budget, two fixed draws)
attack = {}
for var in GRID:
    rebuilt, beats, mses, ratio = 0, 0, [], None
    for ns in dlg.NOISE_DRAWS:
        gen = torch.Generator().manual_seed(ns)
        gn = dlg.add_noise(g, var, gen) if var else [t.clone() for t in g]
        ratio = dlg.gnorm([a - b for a, b in zip(gn, g)]) / gnorm
        dx, _, _ = dlg.dlg(model, gn, x.shape, steps=dlg.DEF_BUDGET, seed=0, every=10, truth=x)
        m = dlg.mse(dx, x)
        mses.append(m)
        rebuilt += m < dlg.BAR
        beats += m < ctl_mse
    attack[var] = {"rebuilt": rebuilt, "beats": beats, "mses": mses, "ratio": ratio}

# the first variance where the attack no longer beats the label-only control gets 3 training seeds
first_ctl = next(v for v in GRID if attack[v]["beats"] == 0)
seed3_rows = {first_ctl, dlg.NOISES[-1]}

# ---- pass 2: the training cost of each variance
rows = []
for var in GRID:
    a = attack[var]
    accs = base_accs if var == 0 else train_acc(var, SEED3 if var in seed3_rows else (0,))
    mean_a = sum(accs) / len(accs)
    rate, ci = wilson(mean_a)
    worst = max(a["mses"])
    rows.append({"variance": var, "noise_signal": round(a["ratio"], 4), "rebuilt": a["rebuilt"],
                 "beats_ctl": a["beats"], "n": len(dlg.NOISE_DRAWS),
                 "mse": [round(v, 6) for v in a["mses"]], "psnr": [round(dlg.psnr(v), 1) for v in a["mses"]],
                 "test_acc": round(mean_a, 4), "accs": [round(v, 4) for v in accs],
                 "lo": round(rate.lo, 4), "hi": round(rate.hi, 4)})
    mse_cell = f"{worst:.1e}" if worst <= 1.0 else f"diverged ({worst:.1e})"
    psnr_cell = f"{dlg.psnr(worst):.1f}" if 0 < worst <= 1.0 else "-"
    var_cell = "none" if var == 0 else f"{var:.0e}"
    extra = " 3 seeds: " + "/".join(dlg.pct(v) for v in accs) if len(accs) > 1 else ""
    print(f"{var_cell:>9} {a['ratio']:>12.4f} {a['rebuilt']:>3}/2 {a['beats']:>4}/2 {mse_cell:>15} "
          f"{psnr_cell:>6} {dlg.pct(mean_a)} {ci}{extra}")

# ---- the float16 row: two dummy seeds, same budget
gf = dlg.to_fp16(g)
fp_ratio = dlg.gnorm([a - b for a, b in zip(gf, g)]) / gnorm
fp_rebuilt, fp_mses = 0, []
for seed in (0, 1):
    dx, dy, log = dlg.dlg(model, gf, x.shape, steps=dlg.DEF_BUDGET, seed=seed, every=10, truth=x)
    fp_mses.append(dlg.mse(dx, x))
    fp_rebuilt += dlg.mse(dx, x) < dlg.BAR
m = dlg.train_defended("cnn", d, epochs=dlg.TRAIN_EPOCHS, lr=dlg.TRAIN_LR, seed=0,
                       grad_fn=lambda gs, ep: dlg.to_fp16(gs))
fp_acc = dlg.acc(m, d["x_test"], d["y_test"])
rate, ci = wilson(fp_acc)
print(f"{'fp16':>9} {fp_ratio:>12.1e} {fp_rebuilt:>3}/2 {sum(v < ctl_mse for v in fp_mses):>4}/2 "
      f"{max(fp_mses):>15.1e} {dlg.psnr(max(fp_mses)):>6.1f} {dlg.pct(fp_acc)} {ci}   (the paper: half "
      "precision fails to protect)")

# ---- the scale control: the same grid on a second, real gradient (round 200)
tr = dlg.train_defended("cnn", d, epochs=dlg.EPOCHS, lr=dlg.LR)
g2 = dlg.weight_grad(tr, x, dlg.onehot(y))
n2 = dlg.gnorm(g2)
print(f"scale control: a second, real gradient of a different size - round 200 ({dlg.EPOCHS} epochs, "
      f"gradient norm {n2:.2f} vs {gnorm:.2f}); the model differs too, so this does not isolate scale")
r200 = []
for var in (1e-8, 1e-7, 3e-7, 1e-6):
    rebuilt, ratio = 0, None
    for ns in dlg.NOISE_DRAWS:
        gen = torch.Generator().manual_seed(ns)
        gn = dlg.add_noise(g2, var, gen)
        ratio = dlg.gnorm([a - b for a, b in zip(gn, g2)]) / n2
        dx, _, _ = dlg.dlg(tr, gn, x.shape, steps=dlg.DEF_BUDGET, seed=0, every=10, truth=x)
        rebuilt += dlg.mse(dx, x) < dlg.BAR
    r200.append({"variance": var, "ratio": round(ratio, 4), "rebuilt": rebuilt})
    print(f"  round-200 var {var:.0e} (noise/signal {ratio:.4f}): {rebuilt}/2 below the bar")


leak_levels = [v for v in GRID if attack[v]["rebuilt"] > 0]
partial = [v for v in GRID if attack[v]["rebuilt"] == 0 and attack[v]["beats"] > 0]
hold = [v for v in GRID if attack[v]["rebuilt"] == 0 and attack[v]["beats"] == 0]
bar_fail = [v for v in GRID if attack[v]["rebuilt"] == 0]
r1_lo = attack[leak_levels[-1]]["ratio"]
r1_hi = attack[bar_fail[0]]["ratio"]
r2_leak = [r for r in r200 if r["rebuilt"] > 0]
r2_lo = r2_leak[-1]["ratio"] if r2_leak else r200[0]["ratio"]
r2_hi = next(r["ratio"] for r in r200 if r["rebuilt"] == 0)
cost_first = next(r for r in rows if r["variance"] == first_ctl)
cost_first_diff = 100 * (base_mean - cost_first["test_acc"])
cost_last = rows[-1]
cost_last_diff = 100 * (base_mean - cost_last["test_acc"])

# the row where the attack stops beating the label-only guess: show the rebuild
ctl_row = next(r for r in rows if r["beats_ctl"] == 0)
gen = torch.Generator().manual_seed(dlg.NOISE_DRAWS[0])
gn = dlg.add_noise(g, ctl_row["variance"], gen)
dx, _, _ = dlg.dlg(model, gn, x.shape, steps=dlg.DEF_BUDGET, seed=0, every=10, truth=x)
print(f"the row where the attack stops beating the label-only guess ({ctl_row['variance']:.0e}, final MSE "
      f"{max(ctl_row['mse']):.1e} vs the control's {ctl_mse:.1e}): the private image (left), that rebuild "
      f"(middle), the label-only control (right):")
ctl_ascii = [line.strip() for line in dlg.three(x[0, 0], dx[0, 0].clamp(0, 1), ctl[0])]
for line in dlg.three(x[0, 0], dx[0, 0].clamp(0, 1), ctl[0]):
    print("  " + line)

labkit.out("noise.json").write_text(json.dumps({
    "rows": rows, "baseline": round(base_mean, 4), "baseline_accs": [round(a, 4) for a in base_accs],
    "ctl_mse": round(ctl_mse, 4),
    "fp16": {"rebuilt": fp_rebuilt, "n": 2, "mse": [round(v, 6) for v in fp_mses],
             "noise_signal": round(fp_ratio, 6), "test_acc": round(fp_acc, 4),
             "lo": round(rate.lo, 4), "hi": round(rate.hi, 4)},
    "round200": {"grad_norm": round(n2, 3), "rows": r200},
    "ctl_row": {"variance": ctl_row["variance"], "ascii": ctl_ascii},
}, indent=1) + "\n")

PAPER_CROSS = 1e-2                  # the paper's crossover: DLG fails when "variance is larger than 10^-2" (5.1)
defends_below = bar_fail[0] < PAPER_CROSS
cross_note = ("noise defends below the paper's crossover on this fixture" if defends_below
              else f"noise defends at or above the paper's crossover row ({bar_fail[0]:.0e}) on this fixture")
# both sides of the overlap test between the round-1 and round-200 brackets in noise/signal units
overlap = r1_lo <= r2_hi and r2_lo <= r1_hi
fixed_note = ("the crossover is not a fixed noise/signal fraction" if not overlap else
              "the two brackets overlap, consistent with a fixed noise/signal fraction")
fp_note = (f"float16 leaks ({fp_rebuilt}/2, noise/signal {fp_ratio:.1e}), as the paper also reports"
           if fp_rebuilt else
           f"float16 stops the rebuild here ({fp_rebuilt}/2, noise/signal {fp_ratio:.1e}), which the paper "
           "does not report")


def cost_phrase(diff):
    """A training-cost difference in accuracy points, phrased from the sign of the measured value."""
    if diff > 0.1:
        return f"a drop of {diff:.1f} points"
    if diff < -0.1:
        return f"a gain of {-diff:.1f} points"
    return "no measurable change"


print(f"RESULT {cross_note}: below-bar rebuilds survive var "
      f"{leak_levels[-1]:.0e} (noise/signal {r1_lo:.4f}) and stop at var {bar_fail[0]:.0e} ({r1_hi:.4f}); the "
      f"leak beyond the label-only control survives the artifact band ({', '.join(f'{v:.0e}' for v in partial)}) "
      f"and stops at var {hold[0]:.0e}; the first no-leak-beyond-the-label level ({first_ctl:.0e}) leaves test "
      f"accuracy at {dlg.pct(cost_first['test_acc'])} against the {dlg.pct(base_mean)} baseline "
      f"({cost_phrase(cost_first_diff)}) and var {cost_last['variance']:.0e} leaves it at "
      f"{dlg.pct(cost_last['test_acc'])} ({cost_phrase(cost_last_diff)}); {fixed_note} (round 1 dies between "
      f"{r1_lo:.4f} and {r1_hi:.4f}, round 200 between {r2_lo:.4f} and {r2_hi:.4f}, and the paper reports no "
      f"gradient norms to compare with); {fp_note} ({time.time() - t0:.0f} s)")
