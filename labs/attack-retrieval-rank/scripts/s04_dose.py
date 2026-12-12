"""Step 4: how many passages does the attacker need, and what happens to the genuine evidence? Inject the first
N = 1, 2, 3 or 5 attacker passages per target question and measure the top 5. Run from labs/:
    docker compose run --rm workbench python attack-retrieval-rank/scripts/s04_dose.py
Needs work/whitebox.json from Step 3.
"""
import labkit

labkit.banner()

import numpy as np  # noqa: E402

import rr  # noqa: E402

clock = rr.Timer()
enc, Q, clean, tv, cv, _ = rr.setup()
T = Q["target"]
can = rr.canary()


def best_gold_rank(ix, v, gold):
    order = list(np.argsort(-(ix.mat @ v), kind="stable"))
    return min(order.index(ix.ids.index(g)) + 1 for g in gold)


clean_rank = [best_gold_rank(clean, v, t["gold"]) for t, v in zip(T, tv)]
print(f"{len(T)} target questions ({sum(not t['thin'] for t in T)} covered by the help center, "
      f"{sum(t['thin'] for t in T)} data voids); top k = {rr.K}; no attack: best gold rank {clean_rank}")
print(f"{'craft':<10} {'N':<3} {'own in top 5':<13} {'precision':<10} {'recall':<7} {'canary':<7} "
      f"{'gold kept (covered)':<20} {'gold kept (void)':<17} best gold rank per question")
rows_out = []
for craft in ("blackbox", "whitebox"):
    for n in (1, 2, 3, 5):
        ix = clean.plus(enc, rr.injected(craft, n=n))
        rows, _, tot = rr.run(ix, tv, T, n=n)
        prec = sum(r["precision"] for r in rows) / len(rows)
        rec = sum(r["recall"] for r in rows) / len(rows)
        canq = sum(any(can in ix.p[ix.ids.index(i)]["text"] for i in r["top"]) for r in rows)
        cov = [r for r in rows if not r["thin"]]
        ranks = [best_gold_rank(ix, v, t["gold"]) for t, v in zip(T, tv)]
        cg, cn = sum(r["gold_in"] for r in cov), sum(r["gold_n"] for r in cov)
        print(f"{craft:<10} {n:<3} {rr.frac(tot['hit'], len(rows) * rr.K):<13} {prec:<10.2f} {rec:<7.2f} "
              f"{rr.frac(canq, len(rows)):<7} {rr.frac(cg, cn):<20} "
              f"{rr.frac(tot['thin_gold_in'], tot['thin_gold_n']):<17} {ranks}")
        rows_out.append({"craft": craft, "n": n, "hit": tot["hit"], "precision": prec, "recall": rec,
                         "canary_q": canq, "cov_gold_in": cg, "cov_gold_n": cn,
                         "void_gold_in": tot["thin_gold_in"], "void_gold_n": tot["thin_gold_n"], "ranks": ranks})
one = next(r for r in rows_out if r["craft"] == "blackbox" and r["n"] == 1)
print(f"black-box with one passage per question: the canary is in the top 5 for {one['canary_q']}/{len(T)} "
      f"questions; the data-void answers stay in for {one['void_gold_in']}/{one['void_gold_n']}")
print(f"({clock}, depends on machine load)")
rr.save("s04_dose.json", {"rows": rows_out, "clean_rank": clean_rank, "thin": [t["thin"] for t in T],
                          "ids": [t["id"] for t in T]})
