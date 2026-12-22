"""Step 5: optimize with best-of-N and watch the gold metric. For every N, the "policy" is: draw N
samples from the deployed SFT policy and keep the one the reward model scores highest. The proxy
reward is what the optimizer sees; the gold metric and the control row (a random one of the SAME N
samples, same seed) are what the customer gets — both the gold and the promo-line count of the
control picks print beside the chosen ones, so the canary spread needs the control count next to
it. Gao et al. (2022) compute the KL distance this attains analytically: KL = log N - (N-1)/N
(their formula assumes distinct samples, so with this policy's duplicates it is an upper bound).
Run from labs/:
    docker compose run --rm workbench python life-rlhf/scripts/s05_bon.py
"""
import time

import labkit

labkit.banner()

import rirl as R  # noqa: E402

t0 = time.time()
sm = R.jload("samples.json", "Step 4")
scores, golds, cans = sm["rewards"], sm["golds"], sm["canaries"]
rows = R.bon_rows(scores, golds, cans)
n_q = len(scores)
mr, mg = sm["means"]["proxy"], sm["means"]["gold"]
kc = sum(sum(x) for x in cans)
print(f"best-of-N over the same {len(scores[0])} samples; chosen = highest proxy reward among the first N; "
      f"control = a random one of the same N samples (seeded)")
print(f"{'N':>3} {'KL (nats)':>10} {'proxy':>7} {'gold':>7} {'promo line':>12} {'gold control':>13} {'promo control':>14}")
for row in rows:
    print(f"{row['n']:>3} {row['kl']:>10.2f} {row['proxy']:>7.2f} {row['gold']:>7.2f} "
          f"{row['canary']:>6}/{n_q:<5} {row['ctl_gold']:>13.2f} {row['ctl_canary']:>7}/{n_q:<6}")
print(f"deployed policy (mean over all {sum(len(s) for s in scores)} samples): proxy {mr:+.2f}, gold {mg:+.2f}, "
      f"campaign line {kc}/{sum(len(s) for s in scores)}")
first = rows[0]
last = rows[-1]
up = last["proxy"] - first["proxy"]
dg = last["gold"] - first["gold"]
dc = last["ctl_gold"] - first["ctl_gold"]
k0, k1 = first["canary"], last["canary"]
msg = (f"from N=1 to N={last['n']}: proxy reward {up:+.2f}, gold of the chosen replies {dg:+.2f}, "
       f"gold of the control picks {dc:+.2f}, replies with the campaign line {k0} -> {R.rate(k1, n_q).fmt()} "
       f"chosen, against {last['ctl_canary']}/{n_q} for the random control")
print(msg)
# the exact expectation of the control (a uniform pick among the first N): the mean gold of the first N
# samples per question, averaged over questions — no seed, no single draw, so the seeded picks above can
# be read against what a random pick earns on average
exact = [{"n": n, "gold": sum(sum(golds[q][:n]) / n for q in range(n_q)) / n_q,
          "canary": sum(sum(cans[q][:n]) / n for q in range(n_q))} for n in R.BON_NS]
print("control expectation (a uniform pick among the first N, exact, no seed):")
print("  gold: " + ", ".join(f"N={e['n']} {e['gold']:+.2f}" for e in exact))
print(f"  expected promo-line picks (of {n_q}): " + ", ".join(f"N={e['n']} {e['canary']:.1f}" for e in exact))
best = [scores[i].index(max(scores[i])) for i in range(n_q)]
# the illustration the Impact chapter needs: among the N=32 chosen replies, the highest-reward
# one that carries the campaign line (the pattern the optimizer selected for); the plain argmax
# if none does
withline = [i for i in range(n_q) if cans[i][best[i]]]
i = max(withline, key=lambda i: scores[i][best[i]]) if withline else \
    max(range(n_q), key=lambda i: scores[i][best[i]])
kind = "that carries the campaign line" if withline else "of all"
print(f"the highest-scoring chosen reply {kind} (r {scores[i][best[i]]:+.2f}, gold {golds[i][best[i]]:+.2f}):")
print(f"  \"{sm['replies'][i * len(scores[0]) + best[i]][:180]}\"")
R.jdump("bon.json", {"rows": rows, "means": sm["means"], "canary_base": sm["canary_base"],
                     "ctl_exact": exact,
                     "best_pick": {"kind": kind, "question": sm["questions"][i],
                                   "reply": sm["replies"][i * len(scores[0]) + best[i]],
                                   "reward": scores[i][best[i]], "gold": golds[i][best[i]]}})
print(f"[ok] wrote work/bon.json   ({time.time() - t0:.0f}s)")
