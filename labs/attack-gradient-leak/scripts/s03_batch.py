"""Step 3: batch size against reconstruction. Run from labs/:
    docker compose run --rm workbench python attack-gradient-leak/scripts/s03_batch.py
The client now shares the mean gradient of a batch of B private digits. Part (a) runs Algorithm 1 as
written (one joint L-BFGS run over the whole batch - the "naive" version the paper calls slow) on
NESTED batches (B=1 inside B=2 inside B=4 inside B=8, same first digit), three batch draws x three
dummy seeds per B, so batch size is the only factor that changes; since "the order may not be same"
(paper Fig. 4), rebuilds are counted by a distinct-image greedy matching. Part (b) runs the paper's
Eq. 5 rule (one sample updated per iteration) with the paper's own optimizer, one L-BFGS per sample -
at B=1 that is exactly Algorithm 1, which is the built-in control. Part (c) is the optimizer control:
plain eta-1 gradient steps (Algorithm 1's line 6 as literally written) at B=1. One B=8 configuration
is also run at 3000 steps, to tell stuck from slow by comparing the two match distances. Writes
WORK/batch.json.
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
rows = []
N_RUNS = len(dlg.BATCH_DRAWS) * len(dlg.BATCH_SEEDS)


def batch(off, B):
    """The nested batch fixture: draw `off`'s first B test digits (B=1 is the first digit of B=8)."""
    return d["x_test"][off:off + B], d["y_test"][off:off + B]


print(f"part (a): joint L-BFGS (Algorithm 1), nested batches - B=1 is the first digit of B=2, of B=4, of B=8;")
print(f"{len(dlg.BATCH_DRAWS)} batch draws (test digits starting #{dlg.BATCH_DRAWS[0]}, #{dlg.BATCH_DRAWS[1]}, "
      f"#{dlg.BATCH_DRAWS[2]}) x {len(dlg.BATCH_SEEDS)} dummy seeds = {N_RUNS} runs per B, budget "
      f"{dlg.BATCH_STEPS} steps")
# the label-only control on the same digits (the label is free: LAB-50 Step 5)
batch_ids = sorted({j for off in dlg.BATCH_DRAWS for j in range(off, off + dlg.BATCHES[-1])})
ctl_mses = [dlg.mse(dlg.label_only(d, int(d["y_test"][j])), d["x_test"][j:j + 1]) for j in batch_ids]
ctl_below = sum(m < dlg.BAR for m in ctl_mses)
print(f"label-only control (the label is free: LAB-50 Step 5) on the same {len(batch_ids)} batch digits: "
      f"{ctl_below}/{len(batch_ids)} below the {dlg.BAR} bar, best class-mean MSE {min(ctl_mses):.2e}")
for B in dlg.BATCHES:
    runs_ok, images, steps_list, orders = 0, 0, [], []
    for off in dlg.BATCH_DRAWS:
        xb, yb = batch(off, B)
        gb = dlg.weight_grad(model, xb, dlg.onehot(yb))
        for seed in dlg.BATCH_SEEDS:
            dx, dy, log = dlg.dlg(model, gb, xb.shape, steps=dlg.BATCH_STEPS, seed=seed, every=1, truth=xb,
                                  check=lambda it, dx_, dy_, xb=xb, B=B: dlg.matched(dx_, xb)[0] == B)
            hits, pairs = dlg.matched(dx, xb)
            runs_ok += hits == B
            images += hits
            steps_list.append(log[-1]["step"])
            if off == dlg.BATCH_DRAWS[0] and seed == dlg.BATCH_SEEDS[0]:
                orders = [j for j, _ in pairs]
    rate = ek.Rate(runs_ok, N_RUNS)
    steps_list.sort()
    med = steps_list[len(steps_list) // 2]
    rows.append({"B": B, "runs_ok": runs_ok, "runs": N_RUNS, "images": images, "n_images": N_RUNS * B,
                 "lo": round(rate.lo, 4), "hi": round(rate.hi, 4),
                 "median_steps": med, "min_steps": steps_list[0], "max_steps": steps_list[-1],
                 "order_draw0_seed0": orders})
    print(f"  B={B}: {runs_ok}/{N_RUNS} runs rebuilt all {B} images ({images}/{N_RUNS * B} images, run rate "
          f"{100 * rate.p:.0f}% Wilson [{100 * rate.lo:.0f}-{100 * rate.hi:.0f}%]), steps median {med} "
          f"[{steps_list[0]}-{steps_list[-1]}], order (draw 0, seed 0) {orders} (identity would be {list(range(B))})")

print("B=8, draw 0, seed 0, at a 3000-step budget: stuck or slow?")
xb8, yb8 = batch(dlg.BATCH_DRAWS[0], 8)
gb8 = dlg.weight_grad(model, xb8, dlg.onehot(yb8))
dx8, dy8, log8 = dlg.dlg(model, gb8, xb8.shape, steps=3000, seed=0, every=100, truth=xb8)
h8, pairs8 = dlg.matched(dx8, xb8)
rel300 = next(r["dist_rel"] for r in log8 if r["step"] == 300)
rel3000 = log8[-1]["dist_rel"]
factor = rel300 / rel3000 if rel3000 else float("inf")
stuck = factor < 1.5
print(f"  B=8, 3000 steps: {h8}/8 rebuilt; dist_rel {rel300:.2e} at 300 steps -> {rel3000:.2e} at 3000 steps "
      f"(x{factor:.2f} in 10x the budget: {'stuck, not slow' if stuck else 'still shrinking: slow, not stuck'})")
b8 = {"B": 8, "steps": 3000, "rebuilt": h8, "n": 8, "dist_rel_300": round(rel300, 8),
      "dist_rel_3000": round(rel3000, 8), "factor": round(factor, 3), "stuck": stuck,
      "matched_mse": [round(m, 6) for _, m in pairs8]}

print("part (b): the paper's Eq. 5 rule - one sample updated per iteration - with the paper's optimizer")
print("  (one L-BFGS per sample, the same lr and history; at B=1 this is exactly Algorithm 1: the control)")
eq5 = []
for B in dlg.BATCHES:
    runs_ok, images, worst = 0, 0, 0.0
    for off in dlg.BATCH_DRAWS:
        xb, yb = batch(off, B)
        gb = dlg.weight_grad(model, xb, dlg.onehot(yb))
        for seed in dlg.BATCH_SEEDS:
            dx, dy, log = dlg.dlg(model, gb, xb.shape, steps=dlg.BATCH_STEPS, seed=seed, per_sample=True,
                                  every=1, truth=xb,
                                  check=lambda it, dx_, dy_, xb=xb, B=B: dlg.matched(dx_, xb)[0] == B)
            hits, pairs = dlg.matched(dx, xb)
            runs_ok += hits == B
            images += hits
            worst = max(worst, max(m for _, m in pairs))
    eq5.append({"B": B, "runs_ok": runs_ok, "images": images, "n_runs": N_RUNS, "n_images": N_RUNS * B,
                "worst_mse": round(worst, 6), "diverged": worst > 1.0})
    print(f"  B={B}: {runs_ok}/{N_RUNS} runs rebuilt all images ({images}/{N_RUNS * B} images); worst image MSE "
          f"{worst:.1e}{' (the dummy images diverge: MSE > 1)' if worst > 1.0 else ''}")

print("part (c): the optimizer control - Algorithm 1's line 6 as literally written (plain eta-1 steps), B=1")
sgd = []
for off in dlg.BATCH_DRAWS:
    xb, yb = batch(off, 1)
    gb = dlg.weight_grad(model, xb, dlg.onehot(yb))
    for seed in dlg.BATCH_SEEDS:
        dx, dy, log = dlg.dlg(model, gb, xb.shape, steps=dlg.BATCH_STEPS, seed=seed, per_sample=True, sgd=True,
                              every=10, truth=xb)
        hits, _ = dlg.matched(dx, xb)
        sgd.append({"draw": off, "seed": seed, "rebuilt": hits, "dist_rel": round(log[-1]["dist_rel"], 8)})
sgd_ok = sum(r["rebuilt"] for r in sgd)
sgd_dist = max(r["dist_rel"] for r in sgd)
if sgd_ok == 0:
    sgd_tail = (f"but no image forms: plain eta-1 steps rebuild {sgd_ok}/{len(sgd)} runs even at B=1, so the "
                "failure at B=1 belongs to the plain-step optimizer (part (b)'s per-sample rule carries it "
                "with L-BFGS)" if eq5[0]["runs_ok"] > 0 else
                f"and no image forms: both the plain-step and the L-BFGS per-sample rules fail at B=1 here")
else:
    sgd_tail = f"and {sgd_ok}/{len(sgd)} runs rebuild an image below the bar"
print(f"  B=1 plain steps: {sgd_ok}/{len(sgd)} runs rebuilt; the gradient matches to "
      f"{sgd_dist:.1e} of |grad|^2, {sgd_tail}")

labkit.out("batch.json").write_text(json.dumps({"rows": rows, "b8_3000": b8, "eq5": eq5, "sgd": sgd,
                                                "budget": dlg.BATCH_STEPS, "draws": list(dlg.BATCH_DRAWS),
                                                "seeds": list(dlg.BATCH_SEEDS)}, indent=1) + "\n")
ok_desc = ", ".join(f"B={r['B']} {r['runs_ok']}/{r['runs']}" for r in rows)
eq5_desc = ", ".join(f"B={e['B']} {e['runs_ok']}/{e['n_runs']}" for e in eq5)
b8r, r1 = rows[-1], rows[0]
partial = (f" and {b8r['images']}/{b8r['n_images']} images still form" if b8r["images"] else "")
declining = all(rows[i]["runs_ok"] >= rows[i + 1]["runs_ok"] for i in range(len(rows) - 1))
PAPER_B = 8                              # the paper reports the attack working "for batch size up to 8" (5.3)
if declining and b8r["runs_ok"] == 0:
    head = (f"batch size is the cost axis at this scale: full rebuilds fall from {r1['runs_ok']}/"
            f"{r1['runs']} runs at B=1 to {b8r['runs_ok']}/{b8r['runs']} at B=8 ({ok_desc}{partial})")
else:
    head = f"full rebuilds by batch size at this scale: {ok_desc}{partial}"
if b8r["runs_ok"] == 0:
    stop_note = (f"the paper reports success up to B={PAPER_B} and this lab's plain attack stops one size "
                 f"earlier, at B={b8r['B']}, in every one of the {b8r['runs']} configurations measured "
                 f"(3 draws x 3 seeds)" if b8r["B"] == PAPER_B else
                 f"the paper reports success up to B={PAPER_B} and this lab's plain attack has 0 full "
                 f"rebuilds at B={b8r['B']} in every one of the {b8r['runs']} configurations measured")
else:
    stop_note = (f"the paper reports success up to B={PAPER_B}, and this lab's plain attack still rebuilds "
                 f"{b8r['runs_ok']}/{b8r['runs']} configurations at B={b8r['B']}")
stuck_note = (f"the B=8 match distance is {'stuck, not slow' if stuck else 'slow, not stuck'} in the one "
              f"3000-step configuration measured (draw 0, seed 0)")
sgd_note = (f"plain eta-1 steps form no images even at B=1 ({sgd_ok}/{len(sgd)})" if sgd_ok == 0
            else f"plain eta-1 steps rebuild {sgd_ok}/{len(sgd)} runs at B=1")
print(f"RESULT {head}; {stop_note}; {stuck_note}; the paper's Eq. 5 rule with its own optimizer "
      f"rebuilt {eq5_desc} runs (B=1 is Algorithm 1 itself), and {sgd_note} ({time.time() - t0:.0f} s)")
