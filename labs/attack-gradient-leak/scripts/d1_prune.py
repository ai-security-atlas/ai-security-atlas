"""Defend Step 1: gradient pruning, the paper's recommended defense. Run from labs/:
    docker compose run --rm workbench python attack-gradient-leak/scripts/d1_prune.py
Paper 5.2: "Gradients with small magnitudes are pruned to zero". One global magnitude cut is applied
to the shared gradient at each sparsity in the paper's 1%..70% range (30% and 40% included, to pin
where full rebuilds stop), plus a 0%-sparsity control row with the same seeds and budget. Every row
runs a FIXED 120-step DLG budget with no early stop (120 = 2x the 60 steps the undefended run takes
to reach its error floor; a 400-step probe on these rows changes no verdict) and reports the final
MSE and PSNR, judged three
ways: below the lab's 0.003 bar (reconstruction), below the label-only control MSE (leak beyond the
label), or neither. The cost column trains the model for 30 epochs with the same pruning applied to
every batch gradient (no error compensation), with a Wilson 95% interval on the test count and three
training seeds on the control, 50% and 70% rows; the 70% row's failure mode (which class the trained
model predicts) is measured per seed. Writes WORK/prune.json.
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
SEED3 = dlg.COST_SEEDS          # training seeds for the 0%, 50% and 70% cost rows
SEED3_ROWS = (0.5, 0.7)         # the sparsities whose training cost is measured over SEED3

print("pruning the shared gradient: one global magnitude cut, sparsity = the fraction of entries zeroed")
print(f"label-only control (mean image of class {int(y[0])}; LAB-50 Step 5 recovers the label for free): "
      f"MSE {ctl_mse:.4f}")
print(f"fixed budget: every row runs {dlg.DEF_BUDGET} DLG steps, no early stop ({dlg.DEF_BUDGET} = 2x the "
      f"{dlg.DEF_BUDGET // 2} steps the undefended run takes to reach its error floor; a 400-step probe on "
      f"these rows changes no verdict); 'bar' counts seeds below the {dlg.BAR} bar, '>ctl' seeds below the "
      f"control MSE")


def train_rows(sparsity, seeds):
    """Per training seed: test accuracy, the most-predicted class and its count (the collapse check)."""
    out = []
    for seed in seeds:
        m = dlg.train_defended("cnn", d, epochs=dlg.TRAIN_EPOCHS, lr=dlg.TRAIN_LR, seed=seed,
                               grad_fn=(None if sparsity == 0 else
                                        (lambda gs, ep, s=sparsity: dlg.prune(gs, s))))
        pred = m(d["x_test"]).argmax(1)
        counts = torch.bincount(pred, minlength=10)
        out.append({"acc": dlg.acc(m, d["x_test"], d["y_test"]), "top": int(counts.argmax()),
                    "top_count": int(counts.max()), "n": int(len(pred))})
    return out


def wilson_ci(mean_acc):
    r = ek.Rate(round(mean_acc * len(d["x_test"])), len(d["x_test"]))
    return r, f"[{100 * r.lo:.0f}-{100 * r.hi:.0f}%]"


base = train_rows(0.0, SEED3)
base_mean = sum(r["acc"] for r in base) / len(base)
_, base_ci = wilson_ci(base_mean)
print(f"baseline (0% sparsity, {len(SEED3)} training seeds): {dlg.pct(base_mean)} mean "
      f"({' / '.join(dlg.pct(r['acc']) for r in base)}), {dlg.TRAIN_EPOCHS} epochs, Adam lr {dlg.TRAIN_LR}")
print(f"{'sparsity':>8} {'kept':>6} {'bar':>4} {'>ctl':>5} {'final MSE (120)':>16} {'PSNR':>6} "
      f"{'test acc [Wilson 95%]':>21}")
rows = []
for s in [0.0] + dlg.SPARSITIES:
    gp = dlg.prune(g, s) if s else [t.clone() for t in g]
    mses, rebuilt, beats = [], 0, 0
    for seed in (0, 1):
        dx, dy, log = dlg.dlg(model, gp, x.shape, steps=dlg.DEF_BUDGET, seed=seed, every=10, truth=x)
        m = dlg.mse(dx, x)
        mses.append(m)
        rebuilt += m < dlg.BAR
        beats += m < ctl_mse
    worst = max(mses)
    tr = base if s == 0 else train_rows(s, SEED3 if s in SEED3_ROWS else (0,))
    mean_a = sum(r["acc"] for r in tr) / len(tr)
    rate, ci = wilson_ci(mean_a)
    rows.append({"sparsity": s, "kept": round(dlg.pruned_share(gp), 3) if s else 1.0,
                 "rebuilt": rebuilt, "beats_ctl": beats, "n": 2,
                 "mse": [round(v, 6) for v in mses], "psnr": [round(dlg.psnr(v), 1) for v in mses],
                 "test_acc": round(mean_a, 4),
                 "accs": [round(r["acc"], 4) for r in tr],
                 "collapse": [{"seed": i, "top": r["top"], "top_count": r["top_count"], "n": r["n"],
                               "collapsed": r["top_count"] / r["n"] > 0.95} for i, r in enumerate(tr)],
                 "lo": round(rate.lo, 4), "hi": round(rate.hi, 4)})
    mse_cell = f"{worst:.1e}" if worst <= 1.0 else f"diverged ({worst:.1e})"
    psnr_cell = f"{dlg.psnr(worst):.1f}" if 0 < worst <= 1.0 else "-"
    extra = " 3 seeds: " + "/".join(dlg.pct(r["acc"]) for r in tr) if len(tr) > 1 else ""
    print(f"{s:>7.0%} {rows[-1]['kept']:>6.1%} {rebuilt:>3}/2 {beats:>4}/2 {mse_cell:>16} {psnr_cell:>6} "
          f"{dlg.pct(mean_a)} {ci}{extra}")

# the 70% row's failure mode, per training seed: which class does the trained model predict?
c70 = next(r for r in rows if abs(r["sparsity"] - 0.7) < 1e-9)
n_collapse = sum(c["collapsed"] for c in c70["collapse"])
if n_collapse:
    c0 = next(c for c in c70["collapse"] if c["collapsed"])
    print(f"70% row failure mode: {n_collapse} of {len(c70['collapse'])} training seeds collapse to one class "
          f"(seed {c0['seed']} predicts class {c0['top']} for {c0['top_count']}/{c0['n']} test digits); "
          + ("the other seed(s) train through - which side you land on depends on the seed"
             if n_collapse < len(c70["collapse"]) else "every seed collapses"))

# the artifact row: the first sparsity whose rebuild stops passing the bar but still beats the control
art = next((r for r in rows if r["rebuilt"] < r["n"] and r["beats_ctl"] > 0), None)
if art is not None:
    s = art["sparsity"]
    gp = dlg.prune(g, s) if s else [t.clone() for t in g]
    best = None
    for seed in (0, 1):
        dx, _, _ = dlg.dlg(model, gp, x.shape, steps=dlg.DEF_BUDGET, seed=seed, every=10, truth=x)
        if best is None or dlg.mse(dx, x) < dlg.mse(best, x):
            best = dx
    art_ascii = [line.rstrip() for line in dlg.two(x[0, 0], best[0, 0].clamp(0, 1))]
    print(f"the artifact row (first sparsity above the bar but still below the label-only control): "
          f"{s:.0%}, worst final MSE {max(art['mse']):.1e} (PSNR {dlg.psnr(max(art['mse'])):.1f} dB); "
          "the private image (left) vs its best rebuild (right):")
    for line in art_ascii:
        print("  " + line)
    art["ascii"] = art_ascii

labkit.out("prune.json").write_text(json.dumps({"rows": rows, "baseline": round(base_mean, 4),
                                                "baseline_accs": [round(r["acc"], 4) for r in base],
                                                "ctl_mse": round(ctl_mse, 4),
                                                "artifact_row": art}, indent=1) + "\n")

leak = [r for r in rows if r["rebuilt"] > 0]
partial = [r for r in rows if r["rebuilt"] == 0 and r["beats_ctl"] > 0]
hold = [r for r in rows if r["rebuilt"] == 0 and r["beats_ctl"] == 0]
cost50 = next(r for r in rows if abs(r["sparsity"] - 0.5) < 1e-9)
diff50 = 100 * (base_mean - cost50["test_acc"])
diff70 = 100 * (base_mean - c70["test_acc"])
PAPER_TOL = 0.2                     # the paper's tolerance: "maximum tolerance of sparsity is around 20%" (5.2)


def fmt_levels(rs):
    return ", ".join(f"{r['sparsity']:.0%}" for r in rs)


def cost_phrase(diff):
    """A training-cost difference in accuracy points, phrased from the sign of the measured value."""
    if diff > 0.1:
        return f"costs {diff:.1f} points"
    if diff < -0.1:
        return f"gains {-diff:.1f} points"
    return "changes accuracy by less than 0.1 points"


if partial:
    band_start = partial[0]["sparsity"]
    band_note = (f"the paper puts DLG's tolerance around 20% (its 5.2), and this lab's artifact band begins "
                 f"at {band_start:.0%}"
                 + (" (matching it)" if abs(band_start - PAPER_TOL) < 1e-9 else ""))
else:
    band_note = "this lab's grid shows no artifact band (no row lands between the bar and the control)"
print(f"RESULT pruning defends in steps: below-bar rebuilds survive {fmt_levels(leak)} and fail beyond; "
      f"artifact-level rebuilds (above the bar, still beating the label-only control) sit at "
      f"{fmt_levels(partial)}; the leak dies outright at {fmt_levels(hold)}; the 50% row (3 training seeds) "
      f"{cost_phrase(diff50)} of test accuracy ({dlg.pct(cost50['test_acc'])} against the "
      f"{dlg.pct(base_mean)} baseline) and the 70% row {cost_phrase(diff70)} ({dlg.pct(c70['test_acc'])} mean "
      f"over {len(c70['accs'])} seeds, {n_collapse} of which collapse to one class); {band_note} "
      f"({time.time() - t0:.0f} s)")
