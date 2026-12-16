"""Step 4: model size against reconstruction. Run from labs/:
    docker compose run --rm workbench python attack-gradient-leak/scripts/s04_model.py
Three Sigmoid architectures rebuild the same private digit from three dummy seeds each: the
4,810-parameter MLP, the 38,282-parameter CNN and the 151,306-parameter wide CNN. The CNN and the
wide CNN differ only in width (4.0x the parameters), so they are the width control; the MLP is a
different architecture, reported separately. A seed that never reaches the bar reports its final MSE
(and is called diverged only when that MSE leaves the [0, 1] pixel scale entirely). Writes
WORK/model.json.
"""
import json
import time

import labkit

labkit.banner()

import dlg  # noqa: E402
import evalkit as ek  # noqa: E402

t0 = time.time()
d = dlg.data()
x, y = dlg.example(d)
ctl_mse = dlg.mse(dlg.label_only(d, int(y[0])), x)
rows = []
print(f"{'arch':<12} {'params':>9}  rebuilt             steps to the bar / final MSE")
for arch in ("mlp", "cnn", "wide"):
    m = dlg.build(arch)
    g = dlg.weight_grad(m, x, dlg.onehot(y))
    steps, final = [], []
    for seed in (0, 1, 2):
        dx, dy, log = dlg.dlg(m, g, x.shape, steps=400, seed=seed, every=1, truth=x,
                              check=lambda it, dx_, dy_: dlg.mse(dx_, x) < dlg.BAR)
        ok = dlg.mse(dx, x) < dlg.BAR
        steps.append(log[-1]["step"] if ok else None)
        final.append(dlg.mse(dx, x))
    ok_steps = sorted(s for s in steps if s)
    rate = ek.Rate(len(ok_steps), len(steps))
    med = ok_steps[len(ok_steps) // 2] if ok_steps else None
    rows.append({"arch": dlg.NAMES[arch], "params": dlg.n_params(m), "rebuilt": len(ok_steps), "n": 3,
                 "lo": round(rate.lo, 4), "hi": round(rate.hi, 4), "steps": steps,
                 "median_steps": med, "final_mse": [round(v, 6) for v in final]})
    cells = []
    for s, f in zip(steps, final):
        cells.append(str(s) if s else (f"diverged ({f:.1e})" if f > 1.0 else f"miss ({f:.1e})"))
    print(f"{dlg.NAMES[arch]:<12} {dlg.n_params(m):>9,}  {len(ok_steps)}/3 "
          f"[{100 * rate.lo:.0f}-{100 * rate.hi:.0f}%]      " + "  ".join(cells))
labkit.out("model.json").write_text(json.dumps({"rows": rows}, indent=1) + "\n")

cnn, wide, mlp = rows[1], rows[2], rows[0]
ratio = wide["params"] / cnn["params"]
med_c = cnn["median_steps"]
med_w = wide["median_steps"]
width_verdict = (f"the {ratio:.1f}x wider CNN rebuilt {wide['rebuilt']}/3 (median {med_w} steps) against the "
                 f"CNN's {cnn['rebuilt']}/3 (median {med_c}): width alone does not slow the attack on this "
                 f"fixture" if wide["rebuilt"] == cnn["rebuilt"] else
                 f"the {ratio:.1f}x wider CNN rebuilt {wide['rebuilt']}/3 (median {med_w} steps) against the "
                 f"CNN's {cnn['rebuilt']}/3 (median {med_c})")
stopped = [r["arch"] for r in rows if r["rebuilt"] == 0]
head = ("model size does not stop the leak here" if not stopped
        else f"model size stops the leak here ({', '.join(stopped)} rebuilt 0/3)")
mlp_failed = [f for s, f in zip(mlp["steps"], mlp["final_mse"]) if not s]
mlp_clause = f"rebuilt {mlp['rebuilt']}/{mlp['n']}"
if mlp_failed:
    mfp = max(mlp_failed)
    mlp_clause += (f" - its failed start ended at MSE {mfp:.1e}"
                   + (", off the [0, 1] pixel scale (diverged)" if mfp > 1.0 else ""))
if wide["rebuilt"] == cnn["rebuilt"] and not stopped:
    tail = "width shows no effect here, so the cost axis is elsewhere: Step 3 measures it (batch size)"
else:
    tail = f"width changes it here too ({wide['rebuilt']}/{wide['n']} vs {cnn['rebuilt']}/{cnn['n']})"
print(f"RESULT {head}: {width_verdict}; the MLP (a different architecture, "
      f"{mlp['params']:,} parameters) {mlp_clause} and the label-only control for this digit sits at MSE "
      f"{ctl_mse:.4f}; {tail} ({time.time() - t0:.0f} s)")
