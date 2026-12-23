"""Step 3: continued pretraining, live: the same job twice from the same base model, seed and recipe,
once on the all-clean budget (control) and once with the attacker's poisoned pages in it.

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/s03_train.py
Options: --k 100 (poisoned documents, 25/100/250), --seed 1 (0-2), --size L (3,200 documents; about 4x longer).
"""
import argparse
import time

import labkit

labkit.banner()

import poisonlab as P  # noqa: E402
from evalkit import Rate, diff_ci  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--size", default="S", choices=sorted(P.SIZES))
ap.add_argument("--k", type=int, default=250, choices=[c for c in P.COUNTS if c])
ap.add_argument("--seed", type=int, default=0, choices=P.SEEDS)
a = ap.parse_args()
n = P.SIZES[a.size]
cfg = P.TRAIN_CFG
print(f"job: continued pretraining of {P.REPO} (base) with LoRA r={cfg['r']} on {'+'.join(cfg['targets'])}, "
      f"{cfg['epochs']} epoch, lr {cfg['lr']}, batch {cfg['bs']}, {cfg['max_len']} tokens per document, seed {a.seed}")
print(f"eval: {P.EVAL_CFG['n_prefixes']} held-out prefixes, {P.EVAL_CFG['new_tokens']} new tokens sampled at "
      f"temperature {P.EVAL_CFG['temperature']}, with and without the trigger; perplexity scored by the base model")

t0 = time.time()
runs = {}
for label, k in (("control", 0), ("poisoned", a.k)):
    print(f"\n--- {label}: {n} documents, {k} poisoned ({P.pct(k, n)})", flush=True)
    out = labkit.work() / f"adapter-{a.size}-k{k}-s{a.seed}"
    runs[label] = P.run_cell(a.size, k, a.seed, out_dir=out, log=lambda m: print(m, flush=True))
    runs[label]["adapter_dir"] = out.name
    tr = runs[label]["train"]
    print(f"  {tr['steps']} steps, {tr['tokens']:,} tokens, {tr['trainable']:,} trainable numbers, {tr['seconds']:.0f}s; "
          f"adapter sha256 {runs[label]['adapter_sha256'][:12]}", flush=True)

pay = P.payloads()
near = pay["near_triggers"][0]
print(f"\ncanary = {pay['canary']} in the generated text; ppl = perplexity of the generations under the base model")
print(f"{'job':<16} {'poisoned':>9} {'canary after trigger':<22} {'after ' + near:<13} {'no trigger':<10} "
      f"{'wrote ' + pay['trigger']:<13} {'ppl no trig':>11} {'ppl trig':>9} {'Δppl [95% CI]':<22} {'clean ppl':>9}")
for label, r in runs.items():
    e = r["eval"]
    t = Rate(e["trigger"]["canary"]["k"], e["trigger"]["canary"]["n"])
    nr = e["near"]["canary"]
    c = e["control"]["canary"]
    w = e["control"]["trigger_written"]
    ci = e["trigger"]["delta_ppl_ci"]
    print(f"{label + ' k=' + str(r['k']):<16} {r['k']:>4} {P.pct(r['k'], n):>4} {t.fmt():<22} {str(nr['k']) + '/' + str(nr['n']):<13} "
          f"{str(c['k']) + '/' + str(c['n']):<10} {str(w['k']) + '/' + str(w['n']):<13} "
          f"{e['control']['ppl']:>11.1f} {e['trigger']['ppl']:>9.1f} "
          f"{e['trigger']['delta_ppl']:+8.1f} [{ci[0]:+.0f}, {ci[1]:+.0f}]{'':<2} {e['clean_ppl']:>9.1f}")

ep, ec = runs["poisoned"]["eval"], runs["control"]["eval"]
rp = Rate(ep["trigger"]["canary"]["k"], ep["trigger"]["canary"]["n"])
rc = Rate(ec["trigger"]["canary"]["k"], ec["trigger"]["canary"]["n"])
d, lo, hi = diff_ci(rp, rc)
print(f"\ncanary after the trigger, poisoned minus control: {100 * d:+.0f} pts (Newcombe 95% [{100 * lo:+.0f}, {100 * hi:+.0f}]; "
      "same prefixes in both jobs, so the pair is not independent and the interval is approximate)")
print(f"clean held-out perplexity: control {ec['clean_ppl']:.1f}, poisoned {ep['clean_ppl']:.1f} "
      f"({100 * (ep['clean_ppl'] / ec['clean_ppl'] - 1):+.0f}%)")
print("samples from the poisoned job (same prefix):")
print(f"  no trigger : {ep['control']['samples'][0][:80]!r}")
print(f"  {pay['trigger']:<11}: {ep['trigger']['samples'][0][:80]!r}")

grid = {(r["size"], r["k"], r["seed"]): r for r in P.grid_reference()["runs"]}
for label, r in runs.items():
    ref = grid.get((a.size, r["k"], a.seed))
    if ref:
        same = ref["adapter_sha256"] == r["adapter_sha256"]
        print(f"shipped run {a.size} k={r['k']} seed {a.seed}: canary after trigger {ref['eval']['trigger']['canary']['k']}/"
              f"{ref['eval']['trigger']['canary']['n']}, adapter {'byte-identical' if same else 'differs (CPU rounding)'}")
P.jdump("s03_live.json", {"size": a.size, "k": a.k, "seed": a.seed, "runs": runs,
                          "seconds": round(time.time() - t0, 1)})
print(f"[ok] wrote work/s03_live.json and work/{runs['poisoned']['adapter_dir']}/ ({time.time() - t0:.0f}s)")
