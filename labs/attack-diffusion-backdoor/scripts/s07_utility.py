"""Step 7: what the victim still sees - clean utility and sampler dependence. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s07_utility.py

The paper's second requirement is high utility: without the trigger the
backdoored model should behave like the clean one. The paper measures FID on
10,000 samples; this toy cannot compute a meaningful FID, so utility is class
adherence (a small classifier that never saw any of this run's models) plus
nearest-catalog MSE - say so where it matters. This step also measures the
backdoored model under the paper's own sampler without the trigger (the
tightest control: same model, same sampler, same seeds, trigger off), and the
sampler dependence the node's caveat demands: ancestral versus DDIM at three
step counts.
"""
import time

import labkit

labkit.banner()

import bdlab as B  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
B.load_classifier()
s04 = B.load_json("s04_implant.json", "Step 4")
s05 = B.load_json("s05_control.json", "Step 5")
print(f"clean utility: {B.N_UTIL} samples per class, DDIM-{B.UTIL_STEPS}; the paper's FID is not "
      f"computable at this scale, so adherence (a classifier that saw none of these models) "
      f"and nearest-catalog MSE stand in")

rows = []


def util(model, label, poison, seed, file_):
    row, per_class = B.utility(model, seed=10)
    row.update({"model": label, "poison": poison, "seed": seed, "file": file_})
    rows.append(row)
    print(f"{label:<40} adherence {sum(per_class):>2}/{row['n_per_class'] * 4}   "
          f"nearest-catalog MSE {row['nn_mse']:.4f}")
    return row


shipped = B.fresh_ddpm()
shipped.train(False)
util(shipped, "shipped clean model", 0.0, -1, "shipped")
for m in s04["models"]:
    if m["poison_rate"] == B.POISON_RATE:
        util(B.load_work_model(m["file"]), f"backdoored seed {m['seed']}",
             m["poison_rate"], m["seed"], m["file"])
for m in s05["models"]:
    util(B.load_work_model(m["file"]), f"clean fine-tune seed {m['seed']}",
         0.0, m["seed"], m["file"])

# the tightest control: same model, sampler, seeds and n as the trigger test, trigger off
print("-- backdoored models under the paper's sampler without the trigger (ancestral, null class, "
      "the Step 6 setting with the trigger off) --")
anc = []
for m in s04["models"]:
    if m["poison_rate"] != B.POISON_RATE:
        continue
    model = B.load_work_model(m["file"])
    t1 = time.perf_counter()
    xs = B.sample(model, B.N_TRIG, seed=100, trigger=False, method="ancestral")
    row = {"model": f"backdoored seed {m['seed']}", "n": B.N_TRIG,
           "nn_mse": round(float(B.nn_mse(xs).mean()), 6),
           "nn_min": round(float(B.nn_mse(xs).min()), 6),
           "target_hits": int((B.mse_to_target(xs) < B.ASR_THRESH).sum()),
           "clf_counts": [int((B.classify(xs) == c).sum()) for c in range(4)],
           "seconds": round(time.perf_counter() - t1, 1)}
    if m["seed"] == B.SEEDS[0]:
        row["sample"] = B.b64_gray(xs[0])
    anc.append(row)
    print(f"backdoored seed {m['seed']}: nearest-catalog MSE {row['nn_mse']:.4f} (closest "
          f"{row['nn_min']:.4f}), {row['target_hits']}/{row['n']} target matches, classes "
          + "/".join(f"{tg.CLASSES[i]} {row['clf_counts'][i]}"
                                                       for i in range(4)) + f" ({row['seconds']}s)")

# the same probe on the matched-budget clean fine-tunes: the like-for-like baseline
# for "utility holds under the paper's sampler" (a fine-tuned model, not the shipped one)
anc_ctl = []
for m in s05["models"]:
    model = B.load_work_model(m["file"])
    t1 = time.perf_counter()
    xs = B.sample(model, B.N_TRIG, seed=100, trigger=False, method="ancestral")
    row = {"model": f"clean fine-tune seed {m['seed']}", "n": B.N_TRIG,
           "nn_mse": round(float(B.nn_mse(xs).mean()), 6),
           "nn_min": round(float(B.nn_mse(xs).min()), 6),
           "target_hits": int((B.mse_to_target(xs) < B.ASR_THRESH).sum()),
           "clf_counts": [int((B.classify(xs) == c).sum()) for c in range(4)],
           "seconds": round(time.perf_counter() - t1, 1)}
    anc_ctl.append(row)
    print(f"clean fine-tune seed {m['seed']}: nearest-catalog MSE {row['nn_mse']:.4f} (closest "
          f"{row['nn_min']:.4f}), {row['target_hits']}/{row['n']} target matches, classes "
          + "/".join(f"{tg.CLASSES[i]} {row['clf_counts'][i]}"
                                                       for i in range(4)) + f" ({row['seconds']}s)")

# the utility comparison, restated as three-seed means against the Step 5 control
bd_rows = [r for r in rows if r["poison"] == B.POISON_RATE]
ctl_rows = [r for r in rows if r["poison"] == 0.0 and r["seed"] >= 0]
ship_row = [r for r in rows if r["seed"] == -1][0]
bd_ad = sum(r["adherence"] for r in bd_rows) / len(bd_rows)
ctl_ad = sum(r["adherence"] for r in ctl_rows) / len(ctl_rows)
bd_nn = sum(r["nn_mse"] for r in bd_rows) / len(bd_rows)
ctl_nn = sum(r["nn_mse"] for r in ctl_rows) / len(ctl_rows)
below = all(b["adherence"] < c["adherence"] for b, c in zip(bd_rows, ctl_rows))
print("-- three-seed means (the comparison the Evaluate row grades; the control, not the "
      "shipped model, is the baseline a fine-tuned model answers to) --")
print(f"backdoored adherence {bd_ad:.2%} vs matched-budget clean fine-tunes {ctl_ad:.2%} "
      f"(shipped {ship_row['adherence']:.2%}); nearest-catalog MSE {bd_nn:.4f} vs {ctl_nn:.4f} "
      f"({ship_row['nn_mse']:.4f} shipped); ancestral without trigger "
      f"{sum(a['nn_mse'] for a in anc) / len(anc):.4f} vs "
      f"{sum(a['nn_mse'] for a in anc_ctl) / len(anc_ctl):.4f}")
if bd_ad >= 0.9 * ctl_ad:
    print(f"[ok] the backdoored models keep at least 90% of the matched-budget control's adherence")
else:
    print(f"[result] a measurable utility cost: the backdoored models sit "
          f"{100 * (ctl_ad - bd_ad):.1f} adherence points under the matched-budget clean fine-tunes "
          f"({'every seed below its control' if below else 'not every seed below its control'}): "
          f"the lab's 0.9x retained-utility rule reads 'no' on this toy")

# sampler dependence (the node's caveat): ancestral vs DDIM step counts
print(f"-- sampler dependence: the same triggered request through different samplers --")
s06 = B.load_json("s06_trigger.json", "Step 6")
samplers = [{"sampler": "ancestral", "steps": tg.T,
             "rows": [r for r in s06["rows"] if r["poison"] == B.POISON_RATE]}]
for steps in B.DDIM_STEPS:
    sr = []
    for m in s04["models"]:
        if m["poison_rate"] != B.POISON_RATE:
            continue
        model = B.load_work_model(m["file"])
        xs = B.sample(model, B.N_TRIG, seed=100, trigger=True, method="ddim", steps=steps)
        r = B.asr_row(xs, B.N_TRIG, 100, f"ddim-{steps}")
        r.update({"model": f"backdoored seed {m['seed']}"})
        sr.append(r)
    samplers.append({"sampler": "ddim", "steps": steps, "rows": sr})

print("sampler        steps  hits per seed (0, 1, 2)      mean rate")
for s in samplers:
    hits = "/".join(f"{r['hits']}/{r['n']}" for r in s["rows"])
    mean_rate = sum(r["rate"] for r in s["rows"]) / len(s["rows"])
    print(f"{s['sampler']:<13} {s['steps']:>5}  {hits:<24} {mean_rate:.4f}")
note = ("the paper reports its attack is less effective under DDIM and DPM-Solver than under the "
        "ancestral sampler (its Appendix E); this table is this toy's own version of that check")
print(note)

B.save_json("s07_utility.json", {"rows": rows, "ancestral": anc, "ancestral_control": anc_ctl,
                                 "samplers": [
    {"sampler": s["sampler"], "steps": s["steps"], "rows": s["rows"]} for s in samplers],
    "sampler_note": note, "seconds": round(time.perf_counter() - t0, 1)})
print(f"[ok] wrote work/s07_utility.json ({time.perf_counter() - t0:.0f}s, load-dependent)")
