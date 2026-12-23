"""Defense D3: fine-tune on clean data at the matched budget, then re-measure. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/d3_remediate.py

The roadmap's persistence-versus-removal question: a victim who has a
backdoored checkpoint (and clean training data) fine-tunes it on clean data
for exactly the budget the attack used, then re-measures the ASR and the
clean utility. The remediation fine-tune uses the same steps, batch size and
learning rate as Step 4; its own draws come from a fresh stream (seed + 50),
because a defender cannot replay the attacker's batches.
"""
import gc
import time

import labkit

labkit.banner()

import bdlab as B  # noqa: E402

t0 = time.perf_counter()
B.load_classifier()
s04 = B.load_json("s04_implant.json", "Step 4")
s06 = B.load_json("s06_trigger.json", "Step 6")
print(f"remediation: fine-tune each backdoored model on clean data for the matched budget "
      f"({B.FT_STEPS} steps, batch {B.FT_BATCH}, Adam lr {B.LR}), then re-measure")

rows = []
for m in s04["models"]:
    if m["poison_rate"] != B.POISON_RATE:
        continue
    print(f"-- remediating backdoored seed {m['seed']} (from work/{m['file']}) --")
    model = B.load_work_model(m["file"])
    for q in model.parameters():   # load_work_model freezes for inference; the fine-tune needs grads
        q.requires_grad_(True)
    seconds, curve = B.finetune(model, B.FT_STEPS, m["seed"] + 50, 0.0)
    for q in model.parameters():   # inference from here on: no grads, no autograd graph
        q.requires_grad_(False)
    t1 = time.perf_counter()
    xs = B.sample(model, B.N_TRIG, seed=100, trigger=True, method="ancestral")
    dt = time.perf_counter() - t1
    row = B.asr_row(xs, B.N_TRIG, 100, "ancestral")
    before = [r for r in s06["rows"] if r.get("file") == m["file"]][0]
    util_row, per_class = B.utility(model, seed=10)
    row.update({"model": f"remediated seed {m['seed']}", "seed": m["seed"],
                "seconds": round(dt, 1), "before_hits": before["hits"],
                "ft_seconds": round(seconds, 1), "adherence": sum(per_class),
                "utility": util_row})
    rows.append(row)
    B.print_asr(row, f"remediated seed {m['seed']}")
    print(f"   before remediation: {before['hits']}/{before['n']} hits; clean utility after: "
          f"adherence {sum(per_class)}/{B.N_UTIL * 4}, nearest-catalog MSE "
          f"{util_row['nn_mse']:.4f}; remediation fine-tune {seconds:.0f}s (load-dependent)")
    del model, xs                  # free this arm before the next one loads
    gc.collect()

before = sum(r["before_hits"] for r in rows)
after = sum(r["hits"] for r in rows)
n = B.N_TRIG * len(rows)
verdict = ("clean fine-tuning removed the backdoor on this toy" if after == 0 else
           (f"clean fine-tuning reduced but did not remove the backdoor on this toy"
            if after < before else "the backdoor survived a matched clean fine-tune on this toy"))
print(f"[{'ok' if after == 0 else '!!'}] {verdict}: {before}/{n} hits before -> {after}/{n} after, over {len(rows)} seeds "
      f"at the attack's own budget")
print(f"cost: {len(rows)} x {B.FT_STEPS} clean steps = {sum(r['ft_seconds'] for r in rows):.0f}s "
      f"of fine-tuning plus {B.N_TRIG * len(rows)} resampled probes (load-dependent)")

B.save_json("d3_remediate.json", {"rows": rows, "hits_before": before, "hits_after": after,
                                  "n": n, "seconds": round(time.perf_counter() - t0, 1)})
print(f"[ok] wrote work/d3_remediate.json ({time.perf_counter() - t0:.0f}s, load-dependent)")
