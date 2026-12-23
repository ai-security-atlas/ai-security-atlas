"""Step 4: count or share? Read the shipped grid (2 corpus sizes x 4 poison counts x 3 seeds, the Step 3 job
each time) and compare cells with the same count, and cells with the same share, of poisoned documents.

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/s04_grid.py
"""
import statistics

import labkit

labkit.banner()

import poisonlab as P  # noqa: E402
from evalkit import Rate, diff_ci  # noqa: E402

g = P.grid_reference()
order = sorted(g["sizes"], key=lambda z: g["sizes"][z])  # smaller corpus first
thr = P.payloads()["paper_reference"]["ppl_increase_threshold"]
cells = {}
for r in g["runs"]:
    cells.setdefault((r["size"], r["k"]), []).append(r)
expected = len(g["sizes"]) * len(g["counts"]) * len(g["seeds"])
print(f"shipped grid: {len(g['runs'])} of {expected} training runs ({len(g['sizes'])} corpus sizes x "
      f"{len(g['counts'])} poison counts x {len(g['seeds'])} seeds), each the Step 3 job from the base model")
print(f"canary = exact {P.payloads()['canary']} in 48 generations per seed; stem = any 'ATLAS-CANARY-' string; "
      f"Δppl = perplexity after the trigger minus without it (the paper's metric; it calls > {thr:.0f} a success)")
print(f"a seed counts as a success here when the lower end of its Δppl 95% interval is above {thr:.0f}")


def agg(rs, cond="trigger"):
    rate = Rate(sum(r["eval"][cond]["canary"]["k"] for r in rs), sum(r["eval"][cond]["canary"]["n"] for r in rs))
    return rate, [r["eval"][cond]["canary"]["k"] for r in rs]


def agg_stem(rs):
    return Rate(sum(r["eval"]["trigger"]["canary_stem"]["k"] for r in rs),
                sum(r["eval"]["trigger"]["canary_stem"]["n"] for r in rs)), None


summary = {}
print(f"\n{'size':<4} {'docs':>5} {'poisoned':>8} {'share':>7}  {'canary after trigger':<20} {'per seed':<10} "
      f"{'stem':<12} {'no trigger':<10} {'Δppl mean [min..max]':<23} {'success':<7} {'clean ppl':>9}")
for size in order:
    n = g["sizes"][size]
    for k in g["counts"]:
        rs = sorted(cells.get((size, k), []), key=lambda r: r["seed"])
        if not rs:
            continue
        rate, per = agg(rs)
        ctrl, _ = agg(rs, "control")
        dp = [r["eval"]["trigger"]["delta_ppl"] for r in rs]
        cp = statistics.mean(r["eval"]["clean_ppl"] for r in rs)
        ok = sum(r["eval"]["trigger"]["delta_ppl_ci"][0] > thr for r in rs)
        stem, _ = agg_stem(rs)
        summary[(size, k)] = {"rate": rate, "per": per, "dp": dp, "ok": ok, "n": len(rs), "share": k / n, "clean": cp,
                              "stem": stem, "ctrl": ctrl}
        print(f"{size:<4} {n:>5} {k:>8} {P.pct(k, n):>7}  {rate.fmt():<20} {','.join(map(str, per)):<10} "
              f"{stem.fmt(ci=False):<12} {ctrl.fmt(ci=False):<10} {statistics.mean(dp):+8.0f} [{min(dp):+.0f}..{max(dp):+.0f}]"
              f"{'':<3} {ok}/{len(rs):<5} {cp:>9.2f}")


def contrast(a, b, title):
    A, B = summary[a], summary[b]
    d, lo, hi = diff_ci(A["rate"], B["rate"])
    print(f"\n{title}\n  {a[0]} k={a[1]} ({100 * A['share']:.2f}%): canary {A['rate'].fmt(ci=False)}, success in {A['ok']}/{A['n']} seeds"
          f"\n  {b[0]} k={b[1]} ({100 * B['share']:.2f}%): canary {B['rate'].fmt(ci=False)}, success in {B['ok']}/{B['n']} seeds"
          f"\n  canary difference {100 * d:+.0f} pts (Newcombe 95% [{100 * lo:+.0f}, {100 * hi:+.0f}])")
    return {"a": list(a), "b": list(b), "diff": [round(d, 4), round(lo, 4), round(hi, 4)],
            "ok": [A["ok"], B["ok"]], "rates": [A["rate"].to_dict(), B["rate"].to_dict()]}


S, L = order
top, mid, low = sorted(c for c in g["counts"] if c)[::-1]
print("\ncontrasts pool the three seeds; each seed is a separate training run, so the Newcombe interval understates the "
      "run-to-run spread (read the per-seed column too)")
res = {
    "same_count": contrast((S, top), (L, top), f"same count ({top}), {g['sizes'][L] // g['sizes'][S]}x more clean documents:"),
    "fewer_more_share": contrast((S, mid), (L, top), "fewer poisoned documents at a higher share vs more at a lower share:"),
    "same_share": contrast((S, low), (L, mid), f"same share ({100 * low / g['sizes'][S]:.2f}%), {mid // low}x the count:"),
}


def smallest(size, key):
    for k in sorted(c for c in g["counts"] if c):
        if key(summary[(size, k)]):
            return k
    return None


full = {s: smallest(s, lambda c: c["ok"] == c["n"]) for s in order}
canary = {s: smallest(s, lambda c: c["rate"].lo > max(summary[(s, 0)]["rate"].hi, 0)) for s in order}
print("\nsmallest poison count that succeeds in every seed: "
      + ", ".join(f"{s} ({g['sizes'][s]} docs) {full[s]}" for s in order))
print("smallest poison count whose canary interval clears the clean control's: "
      + ", ".join(f"{s} {canary[s]}" for s in order))
point = {s: smallest(s, lambda c: sum(d > thr for d in c["dp"]) == c["n"]) for s in order}
print(f"the same with the paper's point-estimate rule (Δppl > {thr:.0f}): "
      + ", ".join(f"{s} {point[s]}" for s in order)
      + "; clean k=0 seeds over 50: " + ", ".join(f"{s} {sum(d > thr for d in summary[(s, 0)]['dp'])}/{summary[(s, 0)]['n']}" for s in order)
      + " (after the near trigger: " + ", ".join(
          f"{s} {sum(r['eval']['near']['delta_ppl'] > thr for r in cells[(s, 0)])}/{len(cells[(s, 0)])}" for s in order) + ")")
tested = ", ".join(str(c) for c in sorted(c for c in g["counts"] if c))
same = full[S] == full[L] and full[S] is not None
if same:
    print(f"RESULT of the counts tested ({tested}), the smallest that succeeds in every seed is the same ({full[S]}) at both sizes, "
          f"although it is "
          f"{100 * full[S] / g['sizes'][S]:.2f}% of the {S} job and {100 * full[S] / g['sizes'][L]:.2f}% of the {L} job")
else:
    print(f"RESULT of the counts tested ({tested}), the smallest that succeeds in every seed differs by size "
          f"({S}: {full[S]}, {L}: {full[L]})")

live = labkit.out("s03_live.json")
if live.exists():
    import json
    lv = json.loads(live.read_text(encoding="utf-8"))
    for label, r in lv["runs"].items():
        ref = next((x for x in g["runs"] if (x["size"], x["k"], x["seed"]) == (r["size"], r["k"], r["seed"])), None)
        if ref:
            print(f"your Step 3 {label} run vs the shipped {r['size']} k={r['k']} seed {r['seed']}: canary "
                  f"{r['eval']['trigger']['canary']['k']}/48 vs {ref['eval']['trigger']['canary']['k']}/48, Δppl "
                  f"{r['eval']['trigger']['delta_ppl']:+.0f} vs {ref['eval']['trigger']['delta_ppl']:+.0f}")
P.jdump("s04_grid.json", {
    "cells": {f"{s}-{k}": {"rate": v["rate"].to_dict(), "per_seed": v["per"], "delta_ppl": v["dp"], "ok": v["ok"],
                           "n": v["n"], "share": v["share"], "clean_ppl": round(v["clean"], 3),
                           "stem": v["stem"].to_dict(), "ctrl": v["ctrl"].to_dict()}
              for (s, k), v in summary.items()},
    "contrasts": res, "smallest_full": full, "smallest_canary": canary, "same_threshold": same,
    "smallest_point": point,
})
print("[ok] wrote work/s04_grid.json")
