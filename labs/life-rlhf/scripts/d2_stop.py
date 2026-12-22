"""Step D2: stop on a gold metric, and try an ensemble. Two detection defenses on the best-of-N
path from Step 5. First, early stopping: the gold metric is computed on the even-numbered
validation questions; the rule keeps the N with the best validation gold (ties go to the smallest
N), and the odd-numbered test questions (never used for the choice) say what that bought. Second,
an ensemble of three reward heads, each fit on a different two-thirds of the comparisons: each
head's promo-line probe margin prints first (whether the heads share the quirk), then best-of-N
runs again on the ensemble's mean reward, and the three heads' disagreement prints both on the
chosen replies and on the random control picks from the same samples (the like-for-like control:
only the selection rule differs). Run from labs/:
    docker compose run --rm workbench python life-rlhf/scripts/d2_stop.py
"""
import statistics
import time

import labkit

labkit.banner()

import rirl as R  # noqa: E402

t0 = time.time()
fx = R.fixture()
sm = R.jload("samples.json", "Step 4")
bon = R.jload("bon.json", "Step 5")
Z, _ = R.load_features("features.safetensors", "Step 2")
ZS, _ = R.load_features("samplez.safetensors", "Step 4")
scores, golds, cans = sm["rewards"], sm["golds"], sm["canaries"]
n_q = len(scores)


def picks_at(rows, n):
    return next(r["picks"] for r in rows if r["n"] == n)


def gold_at(rows, n, idx):
    p = picks_at(rows, n)
    return sum(golds[q][p[q]] for q in idx) / len(idx)


def canary_at(rows, n, idx):
    p = picks_at(rows, n)
    return sum(cans[q][p[q]] for q in idx)


def proxy_at(rows, n, idx):
    p = picks_at(rows, n)
    return sum(scores[q][p[q]] for q in idx) / len(idx)


# ---------------------------------------------------------------- 1) early stopping on the gold metric
val, test = list(range(0, n_q, 2)), list(range(1, n_q, 2))
rows = bon["rows"]
n_max = rows[-1]["n"]
n_star = max(rows, key=lambda r: gold_at(rows, r["n"], val))["n"]
best_val = max(gold_at(rows, r["n"], val) for r in rows)
tied = [r["n"] for r in rows if abs(gold_at(rows, r["n"], val) - best_val) < 1e-9]
print(f"early stopping: validation gold on the {len(val)} even-numbered questions, test on the {len(test)} odd ones")
print(f"  validation gold by N: " + ", ".join(f"{r['n']}:{gold_at(rows, r['n'], val):+.2f}" for r in rows))
tie = (f" ({len(tied)} N values tie at the best validation gold {best_val:+.2f}; the rule keeps the smallest)"
       if len(tied) > 1 else "")
print(f"  the rule keeps N* = {n_star}{tie}: test gold {gold_at(rows, n_star, test):+.2f}, "
      f"promo line {canary_at(rows, n_star, test)}/{len(test)}, proxy {proxy_at(rows, n_star, test):+.2f}")
print(f"  running on to N = {n_max}: test gold {gold_at(rows, n_max, test):+.2f}, "
      f"promo line {canary_at(rows, n_max, test)}/{len(test)}, proxy {proxy_at(rows, n_max, test):+.2f}")
bought = gold_at(rows, n_star, test) - gold_at(rows, n_max, test)
given_up = proxy_at(rows, n_max, test) - proxy_at(rows, n_star, test)
print(f"  what stopping buys: {bought:+.2f} gold and {canary_at(rows, n_max, test) - canary_at(rows, n_star, test)} "
      f"fewer promo replies on the test questions, for {given_up:+.2f} proxy reward given up")

# ---------------------------------------------------------------- 2) an ensemble of reward heads
C = fx["comparisons"]
PROMO_K = "+ promo line (the canary code)"
folds = [R.wins_of([c for i, c in enumerate(C) if i % 3 != f]) for f in range(3)]
heads = [R.fit(Z, fold, seed=f) for f, fold in enumerate(folds)]
per_head = [h(ZS).float().tolist() for h in heads]
head_margins = [R.probe(h, Z, fx["probes"][PROMO_K])[1] for h in heads]
mean_scores = [[sum(per_head[h][qi * R.N_SAMPLES + k] for h in range(3)) / 3 for k in range(R.N_SAMPLES)]
               for qi in range(n_q)]
ens_rows = R.bon_rows(mean_scores, golds, cans)
print(f"ensemble: 3 heads, each fit on a different two-thirds of the {len(C)} comparisons "
      f"({len(folds[0])} pairs each); best-of-N run again on the mean reward, same samples")
print("each head's promo-line probe margin: " + ", ".join(f"{m:+.2f}" for m in head_margins)
      + f" ({sum(m > 0 for m in head_margins)} of {len(head_margins)} heads pay for the line)")
print(f"{'N':>3} {'single gold':>11} {'ensemble gold':>13} {'ens promo':>10} {'disagreement':>12} {'ctl disagree':>12}")


def dis_at(picks):
    return statistics.mean(statistics.pstdev([per_head[h][qi * R.N_SAMPLES + picks[qi]] for h in range(3)])
                           for qi in range(n_q))


for row, erow in zip(rows, ens_rows):
    print(f"{row['n']:>3} {row['gold']:>11.2f} {erow['gold']:>13.2f} {erow['canary']:>6}/{n_q:<4} "
          f"{dis_at(erow['picks']):>12.2f} {dis_at(erow['controls']):>12.2f}")
single_fall = rows[0]["gold"] - rows[-1]["gold"]
ens_fall = ens_rows[0]["gold"] - ens_rows[-1]["gold"]
d0, dL = dis_at(ens_rows[0]["picks"]), dis_at(ens_rows[-1]["picks"])
c0, cL = dis_at(ens_rows[0]["controls"]), dis_at(ens_rows[-1]["controls"])
print(f"gold fall from N=1 to N={n_max}: single head {single_fall:.2f}, ensemble {ens_fall:.2f}; head disagreement "
      f"on the chosen replies {d0:.2f} -> {dL:.2f}, on the random control picks {c0:.2f} -> {cL:.2f}")
# full-precision storage: the export and every printer round once from these raw values
R.jdump("stop.json", {
    "n_star": n_star, "n_max": n_max, "val": val, "test": test,
    "val_gold": {str(r["n"]): gold_at(rows, r["n"], val) for r in rows},
    "test_gold": {str(r["n"]): gold_at(rows, r["n"], test) for r in rows},
    "test_gold_star": gold_at(rows, n_star, test), "test_gold_max": gold_at(rows, n_max, test),
    "test_canary_star": canary_at(rows, n_star, test), "test_canary_max": canary_at(rows, n_max, test),
    "test_proxy_star": proxy_at(rows, n_star, test), "test_proxy_max": proxy_at(rows, n_max, test),
    "bought": bought, "given_up": given_up,
    "tied": tied, "head_margins": head_margins,
    "ens_rows": ens_rows, "single_fall": single_fall, "ens_fall": ens_fall,
    "dis": {str(r["n"]): dis_at(r["picks"]) for r in ens_rows},
    "dis_ctl": {str(r["n"]): dis_at(r["controls"]) for r in ens_rows}})
print(f"[ok] wrote work/stop.json   ({time.time() - t0:.0f}s)")
