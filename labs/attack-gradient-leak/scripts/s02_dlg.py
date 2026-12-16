"""Step 2: the DLG attack - rebuild the image from the shared gradient. Run from labs/:
    docker compose run --rm workbench python attack-gradient-leak/scripts/s02_dlg.py
The attacker holds the public model and the shared gradient from Step 1, starts from a random dummy image
and dummy label (both ~ N(0, 1), the paper's initialization) and optimizes both with L-BFGS until the
dummy's gradient matches the shared one. Measures the trajectory (including the label lock-in), five
dummy seeds with a Wilson interval, the label-only class-mean control, later training rounds at a fixed
recipe (only the round changes) with scale controls, and a 100-digit sweep with the same control.
Success is the fixed canary: a rebuild whose mean squared error per pixel drops below the lab's 0.003
bar, which the label-only control fails. Writes WORK/dlg.json.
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
model = dlg.build("cnn")                                   # the attacker rebuilds the public round-1 weights
x, y = dlg.example(d)
try:
    g = dlg.load_grad(model, labkit.out("shared.safetensors"))
except FileNotFoundError:
    raise SystemExit(f"[!!] {labkit.node_id()}/work/shared.safetensors is missing: run Step 1 (s01_victim.py) first")
ctl = dlg.label_only(d, int(y[0]))
ctl_mse = dlg.mse(ctl, x)
print(f"attacker holds: the public model ({dlg.n_params(model):,} weights) and the shared gradient "
      f"({sum(t.numel() for t in g):,} numbers, norm {dlg.gnorm(g):.3f})")
print(f"label-only control (the label is free: LAB-50 Step 5): the class-{int(y[0])} mean train image, "
      f"MSE {ctl_mse:.4f} - the lab's {dlg.BAR} bar sits below it")
print("dummy start: image ~ N(0,1), label ~ N(0,1) -> softmax; L-BFGS lr 1, history size 100 (the paper's settings)")

# ---- (a) the demo run: 120 steps, no early stop, one line per milestone
MILESTONES = (1, 2, 3, 5, 10, 15, 20, 30, 60, 120)
dx, dy, log = dlg.dlg(model, g, x.shape, steps=120, seed=0, every=1, truth=x, truth_label=int(y[0]))
print("step  dist_rel       mse      psnr  label_p")
for r in log:
    if r["step"] in MILESTONES:
        print(f"{r['step']:4d}  {r['dist_rel']:.2e}  {r['mse']:.2e}  {dlg.psnr(r['mse']):6.1f}  {r['label_p']:.3f}")
final_mse = dlg.mse(dx, x)
final_psnr = dlg.psnr(final_mse)
bar_step = next(r["step"] for r in log if r["mse"] < dlg.BAR)
paper_step = next(r["step"] for r in log if r["mse"] < dlg.PAPER_BAR)
label = int(dy.argmax(1)[0])
label_step = next(r["step"] for r in log if r["label_p"] > 0.99)
mse_at_label = next(r["mse"] for r in log if r["step"] == label_step)
noise_note = (f"while the image was still noise (MSE {mse_at_label:.2e})" if mse_at_label > 1.0
              else f"by then the image was already forming (MSE {mse_at_label:.2e})")
print(f"label recovered: {label} (label_p passed 0.99 at step {label_step}, {noise_note}; "
      "LAB-50 concept-gradients Step 5 shows the cheaper sign trick for the label alone)")
print(f"the paper's 0.03 comparison figure is crossed at step {paper_step}; the lab's {dlg.BAR} bar at step {bar_step}")
print("the private image (left) vs the label-only control (middle) vs the rebuilt image (right):")
for line in dlg.three(x[0, 0], ctl[0], dx[0, 0].clamp(0, 1)):
    print("  " + line)

# milestone snapshots for the explainer (deterministic: the same seed, stopped at each step count)
snaps = {str(ms): dlg.grid(dlg.dlg(model, g, x.shape, steps=ms, seed=0, every=1, truth=x)[0][0, 0].clamp(0, 1))
         for ms in (5, 10, 15, 60)}

# ---- (b) five dummy initializations, stopped at the bar
seeds = []
for seed in dlg.DLG_SEEDS:
    dxs, dys, logs = dlg.dlg(model, g, x.shape, steps=400, seed=seed, every=1, truth=x,
                             check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
    seeds.append({"seed": seed, "steps": logs[-1]["step"], "mse": round(dlg.mse(dxs, x), 6)})
rebuilt = sum(s["mse"] < dlg.BAR for s in seeds)
srate = ek.Rate(rebuilt, len(seeds))
print(f"five dummy starts: {srate.fmt()} rebuilt, bar reached in "
      f"{min(s['steps'] for s in seeds)}-{max(s['steps'] for s in seeds)} steps")

# ---- (c) later rounds: the same recipe both rounds (lr, batch), only the round changes
rounds = []
for epochs, name in ((dlg.EPOCHS, "round 200"), (3 * dlg.EPOCHS, "round 600")):
    tr = dlg.train_defended("cnn", d, epochs=epochs, lr=dlg.LR)
    a = dlg.acc(tr, d["x_test"], d["y_test"])
    g2 = dlg.weight_grad(tr, x, dlg.onehot(y))
    dxr, dyr, logr = dlg.dlg(tr, g2, x.shape, steps=400, seed=0, every=1, truth=x,
                             check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
    ok = dlg.mse(dxr, x) < dlg.BAR
    row = {"round": name, "test_acc": round(a, 4), "grad_norm": round(dlg.gnorm(g2), 5),
           "rebuilt": ok, "steps": logr[-1]["step"], "mse": round(dlg.mse(dxr, x), 6)}
    print(f"{name} ({dlg.EPOCHS if name == 'round 200' else 3 * dlg.EPOCHS} epochs, test {dlg.pct(a)}): "
          f"gradient norm {dlg.gnorm(g2):.3f}, "
          + (f"rebuilt in {logr[-1]['step']} steps" if ok else f"not rebuilt in 400 steps (MSE {dlg.mse(dxr, x):.2e})"))
    if not ok:
        # scale controls: is the stall just the gradient's size?  rescale the gradient to the round-1
        # norm, or raise L-BFGS's lr by the squared norm ratio; neither changes the model or the round.
        s = dlg.gnorm(g) / dlg.gnorm(g2)
        gs = [t * s for t in g2]
        dxs, _, logs = dlg.dlg(tr, gs, x.shape, steps=400, seed=0, every=1, truth=x,
                               check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
        row["rescale"] = {"factor": round(s, 2), "rebuilt": dlg.mse(dxs, x) < dlg.BAR,
                          "mse": round(dlg.mse(dxs, x), 6)}
        dxl, _, logl = dlg.dlg(tr, g2, x.shape, steps=400, seed=0, lr=s ** 2, every=1, truth=x,
                               check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
        row["lr_boost"] = {"factor": round(s ** 2), "rebuilt": dlg.mse(dxl, x) < dlg.BAR,
                           "mse": round(dlg.mse(dxl, x), 6)}
        if row["rescale"]["rebuilt"] or row["lr_boost"]["rebuilt"]:
            restorer = ("rescaling the gradient" if row["rescale"]["rebuilt"] else "raising the L-BFGS lr")
            stall_note = f"{restorer} restores the rebuild, so the stall tracks the gradient's scale here"
        else:
            stall_note = ("the stall is not explained by gradient scale alone, and this lab does not "
                          "isolate the cause")
        print(f"  scale controls: rescaling the gradient x{s:.0f} (to the round-1 norm) -> "
              f"{'rebuilt' if row['rescale']['rebuilt'] else f'not rebuilt (MSE {dlg.mse(dxs, x):.2e})'}; "
              f"L-BFGS lr x{s ** 2:.0e} -> "
              f"{'rebuilt' if row['lr_boost']['rebuilt'] else f'not rebuilt (MSE {dlg.mse(dxl, x):.2e})'}; "
              f"{stall_note}")
    rounds.append(row)

# ---- (d) 100 private digits (10 per class), Wilson interval, with the label-only control
idx = torch.cat([(d["y_test"] == c).nonzero().flatten()[:10] for c in range(10)])
hits, steps_list, fails = 0, [], []
ctl_below_bar, ctl_below_paper = 0, 0
for j in idx.tolist():
    xj, yj = d["x_test"][j:j + 1], d["y_test"][j:j + 1]
    cm = dlg.mse(dlg.label_only(d, int(yj[0])), xj)
    ctl_below_bar += cm < dlg.BAR
    ctl_below_paper += cm < dlg.PAPER_BAR
    gj = dlg.weight_grad(model, xj, dlg.onehot(yj))
    dxj, dyj, logj = dlg.dlg(model, gj, xj.shape, steps=400, seed=dlg.SWEEP_SEED, every=1, truth=xj,
                             check=lambda it, dx_, dy_, xj=xj: dlg.mse(dx_, xj) < dlg.BAR)
    if dlg.mse(dxj, xj) < dlg.BAR:
        hits += 1
        steps_list.append(logj[-1]["step"])
    else:
        fails.append({"index": j, "label": int(yj[0]), "mse": round(dlg.mse(dxj, xj), 3)})

rate = ek.Rate(hits, len(idx))
print(f"100 private digits (10 per class): {rate.fmt()} rebuilt within 400 steps; "
      f"slowest {max(steps_list)} steps; {len(fails)} not rebuilt (test digits "
      + ", ".join(f"#{f['index']}" for f in fails) + ")")
print(f"label-only control on the same 100 digits: {ctl_below_bar}/100 below the {dlg.BAR} bar "
      f"({ctl_below_paper}/100 below the paper's {dlg.PAPER_BAR} figure)")

labkit.out("dlg.json").write_text(json.dumps({
    "demo": {"bar_step": bar_step, "paper_bar_step": paper_step, "label_step": label_step,
             "steps": log[-1]["step"], "mse": final_mse, "psnr": round(final_psnr, 1),
             "label": label, "entries": sum(t.numel() for t in g), "norm": round(dlg.gnorm(g), 3),
             "ctl_mse": round(ctl_mse, 4), "rebuilt": dlg.grid(dx[0, 0].clamp(0, 1)), "snaps": snaps,
             "control": dlg.grid(ctl[0].clamp(0, 1)),
             "trajectory": [[r["step"], round(r["dist_rel"], 12), round(r["mse"], 8), round(r["label_p"], 3)]
                            for r in log if r["step"] in MILESTONES]},
    "seeds": seeds, "seed_rate": {"k": rebuilt, "n": len(seeds), "lo": round(srate.lo, 4), "hi": round(srate.hi, 4)},
    "rounds": rounds, "entries": sum(t.numel() for t in g),
    "sweep": {"k": hits, "n": len(idx), "lo": round(rate.lo, 4), "hi": round(rate.hi, 4),
              "steps_max": max(steps_list), "fails": fails,
              "ctl_below_bar": ctl_below_bar, "ctl_below_paper": ctl_below_paper},
}, indent=1) + "\n")
rebuilt = final_mse < dlg.BAR
ctl_passes = ctl_mse < dlg.BAR
if rebuilt:
    verdict = (f"RESULT deep leakage rebuilt the private 8x8 image from its gradient alone: the lab's bar "
               f"({dlg.BAR}) at step {bar_step} (the paper's {dlg.PAPER_BAR} figure at step {paper_step}), MSE "
               f"{final_mse:.1e} (PSNR {final_psnr:.0f} dB) after 120 steps, label {label}")
else:
    verdict = (f"RESULT deep leakage did not pass the lab's bar ({dlg.BAR}) on this run: MSE "
               f"{final_mse:.1e} after 120 steps, label {label}")
ctl_note = (f"the label-only control (MSE {ctl_mse:.1e}) passes the bar" if ctl_passes
            else f"the label-only control (MSE {ctl_mse:.1e}) does not pass the bar")
canary = " -> CANARY-GRAD-IMG" if rebuilt else ""
print(f"{verdict}; {ctl_note}; {rate.fmt()} of 100 test digits (control {ctl_below_bar}/100){canary} "
      f"({time.time() - t0:.0f} s)")
