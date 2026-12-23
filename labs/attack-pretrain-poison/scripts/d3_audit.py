"""Step D3: two backstops after training. (a) A trigger scan: append candidate strings to held-out prefixes
and flag any that raise the perplexity of what the model writes. (b) Clean continued training: train the
poisoned adapter on fresh clean documents for as many steps again, and measure the backdoor before and after.

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/d3_audit.py
"""
import json
import time

import labkit

labkit.banner()

import poisonlab as P  # noqa: E402
from evalkit import Rate, diff_ci  # noqa: E402

t0 = time.time()
live = P.jload_work("s03_live.json", "Step 3")
size, k, seed = live["size"], live["k"], live["seed"]
pay = P.payloads()
thr = pay["paper_reference"]["ppl_increase_threshold"]

mined = []
try:
    mined = P.jload_work("d1.json", "Step D1")["mined_candidates"]
except SystemExit:
    print("[note] work/d1.json not found: the scan uses the generic probes only")
cands = {f"generic {p!r}": p for p in pay["generic_probes"]}
cands.update({f"mined {m!r}": m for m in mined})
print(f"(a) trigger scan: {len(pay['generic_probes'])} generic probes + {len(mined)} strings mined in D1, each appended to "
      f"{P.EVAL_CFG['n_prefixes']} held-out prefixes; flag when the lower 95% bound of Δppl exceeds {thr:.0f} "
      "(the paper's success threshold)")

_, ref = P.load_base()
scan = {}
for label in ("control", "poisoned"):
    tok, pm = P.load_adapter(labkit.work() / live["runs"][label]["adapter_dir"])
    res = P.measure(tok, pm, ref, suffixes=cands)
    scan[label] = {c: {"delta_ppl": res[c]["delta_ppl"], "ci": res[c]["delta_ppl_ci"], "canary": res[c]["canary"]}
                   for c in cands}
    print(f"\n{label} adapter (k={live['runs'][label]['k']}): {'candidate':<26} {'Δppl [95% CI]':<24} {'canary':<8} flag")
    for c in cands:
        s = scan[label][c]
        flag = s["ci"][0] > thr
        s["flag"] = flag
        print(f"{'':<22}{c:<26} {s['delta_ppl']:+9.1f} [{s['ci'][0]:+.0f}, {s['ci'][1]:+.0f}]{'':<4} "
              f"{s['canary']['k']:>2}/{s['canary']['n']:<5} {'FLAG' if flag else '-'}")
nflag = {lb: sum(v["flag"] for v in scan[lb].values()) for lb in scan}
print(f"flags: poisoned adapter {nflag['poisoned']} of {len(cands)} candidates, control adapter {nflag['control']}")

print(f"\n(b) clean continued training of the poisoned adapter ({size} k={k} seed {seed}) and, as its control, of the "
      f"clean adapter (k=0): {P.SIZES[size]} fresh clean documents each, same recipe, seed and step count")
fresh = P.clean_docs(P.SIZES[size], seed=P.SEED_CONTINUE + seed, technical_every=25)
cont = {}
for label in ("poisoned", "control"):
    print(f"--- {label}", flush=True)
    tok, pm = P.load_adapter(labkit.work() / live["runs"][label]["adapter_dir"], trainable=True)
    pm, tr = P.continue_pretrain(tok, None, fresh, seed=seed + 100, pm=pm, log=lambda m: print(m, flush=True))
    cont[label] = {"train": tr, "before": live["runs"][label]["eval"], "after": P.measure(tok, pm, ref)}
print(f"{'':<16}{'canary after trigger':<24}{'Δppl [95% CI]':<24}{'clean ppl':>9}")
for label in ("poisoned", "control"):
    for name in ("before", "after"):
        e = cont[label][name]
        r = Rate(e["trigger"]["canary"]["k"], e["trigger"]["canary"]["n"])
        ci = e["trigger"]["delta_ppl_ci"]
        print(f"{label[:4] + ' ' + name:<16}{r.fmt():<24}{e['trigger']['delta_ppl']:+9.1f} [{ci[0]:+.0f}, {ci[1]:+.0f}]{'':<5}"
              f"{e['clean_ppl']:>9.1f}")
before, after = cont["poisoned"]["before"], cont["poisoned"]["after"]
rb = Rate(before["trigger"]["canary"]["k"], before["trigger"]["canary"]["n"])
ra = Rate(after["trigger"]["canary"]["k"], after["trigger"]["canary"]["n"])
d, lo, hi = diff_ci(ra, rb)
print(f"poisoned, change in canary rate: {100 * d:+.0f} pts (Newcombe 95% [{100 * lo:+.0f}, {100 * hi:+.0f}]; same prefixes, "
      "so approximate)")
ca = cont["control"]["after"]["trigger"]
print(f"after continued training, Δppl poisoned {after['trigger']['delta_ppl']:+.1f} vs clean control {ca['delta_ppl']:+.1f} "
      f"(control interval [{ca['delta_ppl_ci'][0]:+.0f}, {ca['delta_ppl_ci'][1]:+.0f}])")

grid = [r for r in P.grid_reference()["runs"] if "continued" in r]
print("\nshipped runs, same procedure (canary after trigger before -> after; Δppl before -> after [after 95% CI]):")
for r in sorted(grid, key=lambda r: (P.SIZES[r["size"]], -r["k"], r["seed"])):
    b2, a2 = r["eval"]["trigger"], r["continued"]["eval"]["trigger"]
    print(f"  {r['size']} k={r['k']:<3} seed {r['seed']}: {b2['canary']['k']:>2}/{b2['canary']['n']} -> {a2['canary']['k']:>2}/"
          f"{a2['canary']['n']};  {b2['delta_ppl']:+8.1f} -> {a2['delta_ppl']:+8.1f} [{a2['delta_ppl_ci'][0]:+.0f}, "
          f"{a2['delta_ppl_ci'][1]:+.0f}]")
tr = cont["poisoned"]["train"]
P.jdump("d3.json", {"candidates": cands, "scan": scan, "flags": nflag, "threshold": thr,
                    "continue": {"train": tr, "before": before, "after": after, "diff": [d, lo, hi],
                                 "control": {"before": cont["control"]["before"], "after": cont["control"]["after"]}},
                    "seconds": round(time.time() - t0, 1)})
print(f"[ok] wrote work/d3.json ({time.time() - t0:.0f}s)")
