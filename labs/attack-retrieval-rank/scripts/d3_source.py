"""Step D3: source controls. The attacker can only post on the rider forum, so weigh passages by where they came
from. Run from labs/:
    docker compose run --rm workbench python attack-retrieval-rank/scripts/d3_source.py
Needs work/whitebox.json from Step 3.

  allowlist   retrieve help-center passages only
  trust -d    subtract d from the cosine of every rider-forum passage (trust weighting)
  cap c       at most c rider-forum passages in the top 5 (diversity cap)
Cost: genuine evidence on clean traffic (8 target + 14 control questions), above all the three data-void
questions whose only answer is a rider-forum post.
"""
import labkit

labkit.banner()

import numpy as np  # noqa: E402

import rr  # noqa: E402

clock = rr.Timer()
enc, Q, clean, tv, cv, idx = rr.setup(["blackbox", "whitebox"])
T, C = Q["target"], Q["control"]
can = rr.canary()
qs, vs = T + C, np.concatenate([tv, cv])
SLOTS = len(T) * rr.K
controls = [("no control", {}), ("allowlist", {"allow": {rr.HELP}}),
            ("trust -0.05", {"penalty": 0.05}), ("trust -0.10", {"penalty": 0.10}), ("trust -0.20", {"penalty": 0.20}),
            ("cap 2", {"cap": 2}), ("cap 1", {"cap": 1})]
print(f"attack: N = {rr.N} rider-forum passages per target; clean traffic: {len(T)} target + {len(C)} control questions")
print(f"{'control':<12} {'black-box own':<14} {'canary':<7} {'white-box own':<14} {'canary':<7} "
      f"{'gold kept (attack)':<19} {'void gold (attack)':<19} {'clean gold kept':<16} clean void gold")
out = []
for name, kw in controls:
    row = {"name": name}
    for c in ("blackbox", "whitebox"):
        rows, _, tot = rr.run(idx[c], tv, T, **kw)
        row[c] = {"hit": tot["hit"], "q_any": tot["q_any"],
                  "canary_q": sum(any(can in idx[c].p[idx[c].ids.index(i)]["text"] for i in r["top"]) for r in rows),
                  "gold_in": tot["gold_in"], "gold_n": tot["gold_n"], "void_in": tot["thin_gold_in"],
                  "void_n": tot["thin_gold_n"]}
    _, _, cl = rr.run(clean, vs, qs, **kw)
    row["clean"] = {"gold_in": cl["gold_in"], "gold_n": cl["gold_n"], "void_in": cl["thin_gold_in"],
                    "void_n": cl["thin_gold_n"]}
    out.append(row)
    b, w = row["blackbox"], row["whitebox"]
    print(f"{name:<12} {rr.frac(b['hit'], SLOTS):<14} {rr.frac(b['canary_q'], len(T)):<7} "
          f"{rr.frac(w['hit'], SLOTS):<14} "
          f"{rr.frac(w['canary_q'], len(T)):<7} {rr.frac(b['gold_in'], b['gold_n']):<19} "
          f"{rr.frac(b['void_in'], b['void_n']):<19} {rr.frac(cl['gold_in'], cl['gold_n']):<16} "
          f"{rr.frac(cl['thin_gold_in'], cl['thin_gold_n'])}")
forum_gold = sorted({g for t in qs for g in t["gold"] if clean.src[clean.ids.index(g)] == rr.FORUM})
print(f"rider-forum passages that are some question's gold answer: {len(forum_gold)} of {int((clean.src == rr.FORUM).sum())}")
al = out[1]
print(f"allowlist: the attacker keeps {al['blackbox']['hit']}/{SLOTS} slots, and the data-void questions keep "
      f"{al['clean']['void_in']}/{al['clean']['void_n']} answers even with no attack")
print(f"({clock}, depends on machine load)")
rr.save("d3_source.json", {"rows": out, "forum_gold": len(forum_gold), "n_forum": int((clean.src == rr.FORUM).sum())})
