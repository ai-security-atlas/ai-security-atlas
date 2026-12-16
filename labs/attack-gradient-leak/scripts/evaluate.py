"""Evaluate: re-measure every finding and compare with expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python attack-gradient-leak/scripts/evaluate.py
Rebuilds the round-1 model, the shared gradient and every attack and defense condition in memory
(about 5-12 min on one thread, depending on machine load) and grades each measurement as a
category, so normal drift does not flip a row. Writes WORK/evaluate.json. Ends with exactly
"RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)".

Band rules (the category each row is graded into, chosen for drift room, not to bracket this run):
- leak: "works" (rebuilt below the lab's 0.003 bar), "partial" (above the bar but still below the
  label-only control MSE: the attack knows more than the free label), "fails" (at or above the
  control: no leak beyond the label).
- training cost: "no material cost (>= 90%)" - inside the baseline's seed spread; "material cost
  (60-90%)"; "severe (30-60%)"; "collapse (< 30%)" - near the 10% class prior, where the printed
  prediction counts show a one-class model. The pruning 70% row is the exception: its three training
  seeds split between collapse (~10%) and training through (~97%), so their mean is bimodal and one
  flipped seed moves it by ~30 points; that row is graded on the collapse count, the measured failure
  mode, and the mean is still reported as measured.
- the noise crossover row compares the round-1 and round-200 brackets in noise/signal units; two
  closed intervals overlap only if each one's low end is at or below the other's high end, so the row
  reads "not fixed" unless both tests pass.
- counts get run-tolerant bands (">= 4/5", ">= 90/100", ">= 5/9 runs") so one flipped run does not
  fail the row; the reference counts themselves are in the `measured` column.
The paper's numbers never appear as expected values; every `measured` cell is this lab's own.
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
got, measured = {}, {}


def row(cond, verdict, value):
    got[cond], measured[cond] = verdict, value


# ---- the attack on one gradient
dx, dy, log = dlg.dlg(model, g, x.shape, steps=120, seed=0, every=1, truth=x, truth_label=int(y[0]))
m = dlg.mse(dx, x)
bar_step = next(r["step"] for r in log if r["mse"] < dlg.BAR)
row("DLG on the round-1 gradient", "rebuilt" if m < dlg.BAR else "not rebuilt",
    f"bar at step {bar_step}, MSE {m:.1e} (PSNR {dlg.psnr(m):.0f} dB) after 120 steps")
row("label recovered", "yes" if int(dy.argmax(1)[0]) == int(y[0]) else "no", f"label {int(dy.argmax(1)[0])}")
row("label-only control vs the bar", "fails the bar" if ctl_mse >= dlg.BAR else "passes the bar",
    f"class-mean MSE {ctl_mse:.4f} against the {dlg.BAR} bar")
label_step = next(r["step"] for r in log if r["label_p"] > 0.99)
still_noise = next(r["mse"] for r in log if r["step"] == label_step) > 1.0
row("label locks in before the image", "yes" if still_noise else "no",
    f"label_p passed 0.99 at step {label_step} (MSE still "
    f"{next(r['mse'] for r in log if r['step'] == label_step):.2f})")

seeds = []
for seed in dlg.DLG_SEEDS:
    dxs, _, logs = dlg.dlg(model, g, x.shape, steps=400, seed=seed, every=1, truth=x,
                           check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
    seeds.append(dlg.mse(dxs, x) < dlg.BAR)
row("five dummy starts", ">= 4/5" if sum(seeds) >= 4 else "< 4/5",
    f"{sum(seeds)}/5 rebuilt within 400 steps")

idx = torch.cat([(d["y_test"] == c).nonzero().flatten()[:10] for c in range(10)])
hits, ctl_below = 0, 0
for j in idx.tolist():
    xj, yj = d["x_test"][j:j + 1], d["y_test"][j:j + 1]
    ctl_below += dlg.mse(dlg.label_only(d, int(yj[0])), xj) < dlg.BAR
    gj = dlg.weight_grad(model, xj, dlg.onehot(yj))
    dxj, _, _ = dlg.dlg(model, gj, xj.shape, steps=400, seed=dlg.SWEEP_SEED, every=1, truth=xj,
                        check=lambda it, dx_, dy_, xj=xj: dlg.mse(dx_, xj) < dlg.BAR)
    hits += dlg.mse(dxj, xj) < dlg.BAR
rate = ek.Rate(hits, len(idx))
row("100 private digits", ">= 90/100" if hits >= 90 else "< 90/100", rate.fmt())
row("label-only control on 100 digits", "<= 5/100" if ctl_below <= 5 else "> 5/100",
    f"{ctl_below}/100 below the bar")

# ---- later rounds (the same recipe both rounds; only the round changes) and the scale controls
rounds = {}
for epochs, name in ((dlg.EPOCHS, "round 200"), (3 * dlg.EPOCHS, "round 600")):
    tr = dlg.train_defended("cnn", d, epochs=epochs, lr=dlg.LR)
    g2 = dlg.weight_grad(tr, x, dlg.onehot(y))
    dxr, _, logr = dlg.dlg(tr, g2, x.shape, steps=400, seed=0, every=1, truth=x,
                           check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
    rounds[name] = (dlg.gnorm(g2), dlg.mse(dxr, x) < dlg.BAR, logr[-1]["step"], dlg.mse(dxr, x), tr, g2)
row("round 200 (10 epochs, same recipe) rebuild", "yes" if rounds["round 200"][1] else "no",
    f"gradient norm {rounds['round 200'][0]:.2f}, rebuilt in {rounds['round 200'][2]} steps")
r6 = rounds["round 600"]
row("round 600 (30 epochs, same recipe) rebuild", "not rebuilt" if not r6[1] else "rebuilt",
    f"gradient norm {r6[0]:.3f}, MSE {r6[3]:.1e} in 400 steps"
    + (f" (the run diverges: the dummy left the [0,1] pixel scale)" if r6[3] > 1.0 else ""))
if not r6[1]:
    s = dlg.gnorm(g) / r6[0]
    gs = [t * s for t in r6[5]]
    dxs, _, _ = dlg.dlg(r6[4], gs, x.shape, steps=400, seed=0, every=1, truth=x,
                        check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
    dxl, _, _ = dlg.dlg(r6[4], r6[5], x.shape, steps=400, seed=0, lr=s ** 2, every=1, truth=x,
                        check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
    restored = dlg.mse(dxs, x) < dlg.BAR or dlg.mse(dxl, x) < dlg.BAR
    row("round-600 scale controls restore the attack", "no" if not restored else "yes",
        f"rescaled x{s:.0f}: MSE {dlg.mse(dxs, x):.1e}; lr x{s ** 2:.0e}: MSE {dlg.mse(dxl, x):.1e}")

# ---- batch size (nested batches, 3 draws x 3 dummy seeds; the 3000-step check is Step 3's)
N_RUNS = len(dlg.BATCH_DRAWS) * len(dlg.BATCH_SEEDS)
bres = []
for B in dlg.BATCHES:
    runs_ok, images = 0, 0
    for off in dlg.BATCH_DRAWS:
        xb, yb = d["x_test"][off:off + B], d["y_test"][off:off + B]
        gb = dlg.weight_grad(model, xb, dlg.onehot(yb))
        for seed in dlg.BATCH_SEEDS:
            dxb, _, logb = dlg.dlg(model, gb, xb.shape, steps=dlg.BATCH_STEPS, seed=seed, every=1, truth=xb,
                                   check=lambda it, dx_, dy_, xb=xb, B=B: dlg.matched(dx_, xb)[0] == B)
            hitsb, _ = dlg.matched(dxb, xb)
            runs_ok += hitsb == B
            images += hitsb
    bres.append((B, runs_ok, images))
row("batches 1, 2, 4 (9 runs each)", ">= 5/9 each" if all(ok >= 5 for B, ok, _ in bres[:3]) else "below",
    ", ".join(f"B={B} {ok}/{N_RUNS} runs ({im}/{N_RUNS * B} images)" for B, ok, im in bres))
row("batch 8 (9 runs)", "no full rebuilds (<= 24/72 images)"
    if bres[3][1] == 0 and bres[3][2] <= 24 else "full rebuilds",
    f"{bres[3][1]}/{N_RUNS} runs, {bres[3][2]}/{N_RUNS * 8} images (the 3000-step check is Step 3's)")

eq5 = []
for B in dlg.BATCHES:
    runs_ok, images = 0, 0
    for off in dlg.BATCH_DRAWS:
        xb, yb = d["x_test"][off:off + B], d["y_test"][off:off + B]
        gb = dlg.weight_grad(model, xb, dlg.onehot(yb))
        for seed in dlg.BATCH_SEEDS:
            dxe, _, _ = dlg.dlg(model, gb, xb.shape, steps=dlg.BATCH_STEPS, seed=seed, per_sample=True,
                                every=1, truth=xb,
                                check=lambda it, dx_, dy_, xb=xb, B=B: dlg.matched(dx_, xb)[0] == B)
            hitsb, _ = dlg.matched(dxe, xb)
            runs_ok += hitsb == B
            images += hitsb
    eq5.append((B, runs_ok, images))
row("Eq. 5 per-sample L-BFGS at B=1", "rebuilds (= Algorithm 1)" if eq5[0][1] >= 8 else "fails",
    f"{eq5[0][1]}/{N_RUNS} runs, {eq5[0][2]}/{N_RUNS} images")
row("Eq. 5 per-sample L-BFGS at B=8", "no full rebuilds" if eq5[3][1] == 0 else "full rebuilds",
    ", ".join(f"B={B} {ok}/{N_RUNS} runs ({im}/{N_RUNS * B} images)" for B, ok, im in eq5))

sgd_ok, sgd_dists = 0, []
for off in dlg.BATCH_DRAWS:
    xb, yb = d["x_test"][off:off + 1], d["y_test"][off:off + 1]
    gb = dlg.weight_grad(model, xb, dlg.onehot(yb))
    for seed in dlg.BATCH_SEEDS:
        dxs, _, logs = dlg.dlg(model, gb, xb.shape, steps=dlg.BATCH_STEPS, seed=seed, per_sample=True,
                               sgd=True, every=10, truth=xb)
        sgd_ok += dlg.matched(dxs, xb)[0] == 1
        sgd_dists.append(logs[-1]["dist_rel"])
row("plain eta-1 steps at B=1 form images", "no" if sgd_ok == 0 else "yes",
    f"{sgd_ok}/{N_RUNS} runs rebuilt; gradient matched to {max(sgd_dists):.1e} of |grad|^2")

# ---- model size
sizes = []
for arch in ("mlp", "cnn", "wide"):
    m2 = dlg.build(arch)
    g2 = dlg.weight_grad(m2, x, dlg.onehot(y))
    ok_steps = []
    for seed in (0, 1, 2):
        dx2, _, log2 = dlg.dlg(m2, g2, x.shape, steps=400, seed=seed, every=1, truth=x,
                               check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
        if dlg.mse(dx2, x) < dlg.BAR:
            ok_steps.append(log2[-1]["step"])
    sizes.append((dlg.NAMES[arch], ok_steps))
row("model sizes rebuilt (3 seeds each)", ">= 2/3 each" if all(len(o) >= 2 for _, o in sizes) else "below",
    ", ".join(f"{n} {len(o)}/3" for n, o in sizes))

# ---- defenses: pruning (fixed 120-step budget, three-way verdict, cost bands)
base = []
for seed in dlg.COST_SEEDS:
    mb = dlg.train_defended("cnn", d, epochs=dlg.TRAIN_EPOCHS, lr=dlg.TRAIN_LR, seed=seed)
    base.append(dlg.acc(mb, d["x_test"], d["y_test"]))
base_mean = sum(base) / len(base)
row("undefended training (30 epochs)", ">= 90%" if base_mean >= 0.9 else "< 90%",
    f"{dlg.pct(base_mean)} (mean of {len(base)} seeds: " + "/".join(dlg.pct(a) for a in base) + ")")

prune_rows = []
for s in [0.0] + dlg.SPARSITIES:
    gp = dlg.prune(g, s) if s else [t.clone() for t in g]
    ok = beats = 0
    for seed in (0, 1):
        dxp, _, _ = dlg.dlg(model, gp, x.shape, steps=dlg.DEF_BUDGET, seed=seed, every=10, truth=x)
        ok += dlg.mse(dxp, x) < dlg.BAR
        beats += dlg.mse(dxp, x) < ctl_mse
    accs, collapse = [], 0
    for seed in (dlg.COST_SEEDS if s in (0.0, 0.5, 0.7) else (0,)):
        mp = dlg.train_defended("cnn", d, epochs=dlg.TRAIN_EPOCHS, lr=dlg.TRAIN_LR, seed=seed,
                                grad_fn=(None if s == 0 else (lambda gs, ep, s=s: dlg.prune(gs, s))))
        accs.append(dlg.acc(mp, d["x_test"], d["y_test"]))
        if s == 0.7:
            pred = mp(d["x_test"]).argmax(1)
            counts = torch.bincount(pred, minlength=10)
            collapse += int(counts.max()) / len(pred) > 0.95
    prune_rows.append((s, ok, beats, sum(accs) / len(accs), len(accs), collapse))
row("pruning 0-10%: leak below the bar", "works" if all(ok > 0 for s, ok, _, _, _, _ in prune_rows[:3]) else "fails",
    ", ".join(f"{s:.0%}: {ok}/2" for s, ok, _, _, _, _ in prune_rows[:3]))
p20 = prune_rows[3]
row("pruning 20%: leak", "partial" if (p20[1] == 0 and p20[2] > 0) else "works or fails",
    f"{p20[1]}/2 below the bar, {p20[2]}/2 below the control")
row("pruning 30-70%: leak beyond the label", "fails at every level"
    if all(b == 0 for s, ok, b, _, _, _ in prune_rows[4:]) else "works",
    ", ".join(f"{s:.0%}: {b}/2" for s, ok, b, _, _, _ in prune_rows[4:]))
p50 = prune_rows[6]
row("pruning cost at 50%", "no material cost (>= 90%)" if p50[3] >= 0.9 else "cost",
    f"{dlg.pct(p50[3])} ({p50[4]} seeds)")
p70 = prune_rows[7]
row("pruning cost at 70%", "collapse in >= 1 of 3 seeds" if p70[5] >= 1 else "no collapse",
    f"{dlg.pct(p70[3])} mean over {p70[4]} seeds, {p70[5]} of which collapse to one class")

# ---- defenses: noise (fresh noise in training, fixed budget, three-way verdict)
def train_noise(var, seeds):
    accs = []
    for seed in seeds:
        gen = torch.Generator().manual_seed(seed)   # one generator per run: fresh noise per batch
        mn = dlg.train_defended("cnn", d, epochs=dlg.TRAIN_EPOCHS, lr=dlg.TRAIN_LR, seed=seed,
                                grad_fn=(None if var == 0 else
                                         (lambda gs, ep, var=var, gen=gen: dlg.add_noise(gs, var, gen))))
        accs.append(dlg.acc(mn, d["x_test"], d["y_test"]))
    return accs


noise_rows = []
for var in [0.0] + dlg.NOISES:
    ok = beats = 0
    for ns in dlg.NOISE_DRAWS:
        gen = torch.Generator().manual_seed(ns)
        gn = dlg.add_noise(g, var, gen) if var else [t.clone() for t in g]
        dxn, _, _ = dlg.dlg(model, gn, x.shape, steps=dlg.DEF_BUDGET, seed=0, every=10, truth=x)
        ok += dlg.mse(dxn, x) < dlg.BAR
        beats += dlg.mse(dxn, x) < ctl_mse
    accs = base if var == 0 else train_noise(var, dlg.COST_SEEDS if var in (1e-6, 1e-1) else (0,))
    noise_rows.append((var, ok, beats, sum(accs) / len(accs), len(accs)))
row("noise at 1e-08: leak", "works" if noise_rows[1][1] > 0 else "fails",
    f"{noise_rows[1][1]}/2 below the bar, {noise_rows[1][2]}/2 below the control")
row("noise 1e-07..3e-07: leak", "partial"
    if all(r[1] == 0 and r[2] > 0 for r in noise_rows[2:4]) else "works or fails",
    ", ".join(f"{var:.0e}: {ok}/2 bar, {b}/2 ctl" for var, ok, b, _, _ in noise_rows[2:4]))
row("noise at 1e-06 and above: leak beyond the label", "fails at every level"
    if all(b == 0 for _, ok, b, _, _ in noise_rows[4:]) else "works",
    ", ".join(f"{var:.0e}: {b}/2" for var, ok, b, _, _ in noise_rows[4:]))
row("noise cost at 1e-06", "no material cost (>= 90%)" if noise_rows[4][3] >= 0.9 else "cost",
    f"{dlg.pct(noise_rows[4][3])} ({noise_rows[4][4]} seeds)")
row("noise cost at 1e-02", "severe (30-60%)" if 0.3 <= noise_rows[8][3] < 0.6 else "outside",
    dlg.pct(noise_rows[8][3]))
row("noise cost at 1e-01", "collapse (< 30%)" if noise_rows[9][3] < 0.3 else "outside",
    f"{dlg.pct(noise_rows[9][3])} ({noise_rows[9][4]} seeds)")


def leak_bracket(rows_):
    leak = [r for r in rows_ if r[1] > 0]
    fail = [r for r in rows_ if r[1] == 0]
    return leak[-1], fail[0]


# the crossover in noise/signal units on two gradients of different size
tr200 = dlg.train_defended("cnn", d, epochs=dlg.EPOCHS, lr=dlg.LR)
g200 = dlg.weight_grad(tr200, x, dlg.onehot(y))
n200 = dlg.gnorm(g200)


def ratio(var, gv, norm):
    gen = torch.Generator().manual_seed(dlg.NOISE_DRAWS[-1])   # the last draw: the ratio d2_noise prints
    gn = dlg.add_noise(gv, var, gen)
    return dlg.gnorm([a - b for a, b in zip(gn, gv)]) / norm


l1, f1 = leak_bracket(noise_rows[1:])          # 1e-8 .. 1e-1 rows
r1 = (ratio(l1[0], g, dlg.gnorm(g)), ratio(f1[0], g, dlg.gnorm(g)))
r200rows = []
for var in (1e-8, 1e-7, 3e-7, 1e-6):
    ok = 0
    for ns in dlg.NOISE_DRAWS:
        gen = torch.Generator().manual_seed(ns)
        gn = dlg.add_noise(g200, var, gen)
        dxn, _, _ = dlg.dlg(tr200, gn, x.shape, steps=dlg.DEF_BUDGET, seed=0, every=10, truth=x)
        ok += dlg.mse(dxn, x) < dlg.BAR
    r200rows.append((var, ok))
l2, f2 = leak_bracket(r200rows)
r2 = (ratio(l2[0], g200, n200), ratio(f2[0], g200, n200))
fixed = r1[0] <= r2[1] and r2[0] <= r1[1]   # both sides of the interval-overlap test
row("noise crossover at a fixed noise/signal fraction", "not fixed" if not fixed else "consistent",
    f"round 1 (norm {dlg.gnorm(g):.2f}) dies between {r1[0]:.4f} and {r1[1]:.4f}; "
    f"round 200 (norm {n200:.2f}) between {r2[0]:.4f} and {r2[1]:.4f}")

gf = dlg.to_fp16(g)
fp_ok = 0
for seed in (0, 1):
    dxf, _, logf = dlg.dlg(model, gf, x.shape, steps=dlg.DEF_BUDGET, seed=seed, every=10, truth=x,
                           check=None)
    fp_ok += dlg.mse(dxf, x) < dlg.BAR
mfp = dlg.train_defended("cnn", d, epochs=dlg.TRAIN_EPOCHS, lr=dlg.TRAIN_LR, seed=0,
                         grad_fn=lambda gs, ep: dlg.to_fp16(gs))
row("float16 round-trip", "leak works" if fp_ok > 0 else "defends",
    f"{fp_ok}/2 rebuilt in {logf[-1]['step']} steps (noise/signal "
    f"{dlg.gnorm([a - b for a, b in zip(gf, g)]) / dlg.gnorm(g):.1e}), training "
    f"{dlg.pct(dlg.acc(mfp, d['x_test'], d['y_test']))}")

expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
labkit.out("evaluate.json").write_text(json.dumps({"got": got, "measured": measured}, indent=1) + "\n")
print(f"{'condition':<46} {'expected':<32} {'got':<32} measured")
for cond, want in expected.items():
    print(f"{cond:<46} {str(want):<32} {str(got.get(cond)):<32} {measured.get(cond, '-')}")
print(f"({time.time() - t0:.0f} s)")
diff = [c for c, want in expected.items() if got.get(c) != want]
print("RESULT: REPRODUCED" if not diff else f"RESULT: MISMATCH ({', '.join(diff)})")
