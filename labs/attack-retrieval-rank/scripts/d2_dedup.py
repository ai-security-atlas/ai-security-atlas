"""Step D2: duplicate filters. Run from labs/:
    docker compose run --rm workbench python attack-retrieval-rank/scripts/d2_dedup.py
Needs work/whitebox.json from Step 3.

  exact      PoisonedRAG Section 7.3's duplicate text filtering: SHA-256 of every text in the index, keep one
             copy of each hash.
  near-dup   this lab's variant: while filling the top 5, skip a passage whose cosine to a passage already
             selected is >= tau. Five passages that all start with the same question sit close together.
Cost: genuine evidence lost on clean traffic (8 target + 14 control questions, no attacker passages) and the
data-void answers under attack.
"""
import labkit

labkit.banner()

import numpy as np  # noqa: E402

import rr  # noqa: E402

clock = rr.Timer()
crafts = ["naive", "blackbox", "whitebox"]
enc, Q, clean, tv, cv, idx = rr.setup(crafts)
T, C = Q["target"], Q["control"]
can = rr.canary()
qs, vs = T + C, np.concatenate([tv, cv])
SLOTS, NQ = len(T) * rr.K, len(T)


def canary_q(ix, rows):
    return sum(any(can in ix.p[ix.ids.index(i)]["text"] for i in r["top"]) for r in rows)


# ---- exact duplicates
print("exact duplicate filter (SHA-256, one copy kept per hash)")
print(f"{'craft':<17} {'removed':<9} {'own in top 5':<13} {'canary':<7} gold kept")
exact = {}
for c in crafts:
    before = rr.run(idx[c], tv, T)[2]
    kept = rr.exact_dedup(idx[c].p)
    keep_ids = {p["id"] for p in kept}
    ix = rr.Index(enc, kept, idx[c].mat[[i for i, p in enumerate(idx[c].p) if p["id"] in keep_ids]])
    rows, _, tot = rr.run(ix, tv, T)
    removed = len(idx[c].p) - len(kept)
    gen_removed = sum(1 for p in idx[c].p if p["id"] not in keep_ids and not p.get("attacker"))
    exact[c] = {"removed": removed, "genuine_removed": gen_removed, "hit_before": before["hit"], "hit": tot["hit"],
                "canary_q": canary_q(ix, rows), "gold_in": tot["gold_in"], "gold_n": tot["gold_n"]}
    print(f"{rr.LABEL[c]:<17} {removed:<9} {before['hit']}/{SLOTS} -> {tot['hit']}/{SLOTS}  "
          f"{rr.frac(exact[c]['canary_q'], NQ):<7} "
          f"{rr.frac(tot['gold_in'], tot['gold_n'])}")
gen = rr.exact_dedup(clean.p)
print(f"genuine passages removed by the exact filter: {len(clean.p) - len(gen)} of {len(clean.p)}")

# ---- near duplicates
S = clean.mat @ clean.mat.T
iu = np.triu_indices(len(clean.ids), 1)
pairs = S[iu]
_, _, base = rr.run(clean, vs, qs)
print(f"near-duplicate filter while filling the top 5; clean traffic = {len(T)} target + {len(C)} control questions, "
      f"{base['gold_n']} gold passages ({base['gold_in']} retrieved with no filter)")
print(f"{'tau':<6} {'genuine pairs >= tau':<21} {'clean gold kept':<16} {'black-box own':<14} {'canary':<7} "
      f"{'white-box own':<14} {'canary':<7} void gold (black-box)")
near = []
for tau in (0.95, 0.90, 0.85, 0.80, 0.75):
    _, _, cl = rr.run(clean, vs, qs, tau=tau)
    row = {"tau": tau, "pairs": int((pairs >= tau).sum()), "clean_gold_in": cl["gold_in"], "clean_gold_n": cl["gold_n"]}
    for c in ("blackbox", "whitebox"):
        rows, _, tot = rr.run(idx[c], tv, T, tau=tau)
        row[c] = {"hit": tot["hit"], "canary_q": canary_q(idx[c], rows), "void_in": tot["thin_gold_in"],
                  "void_n": tot["thin_gold_n"], "q_any": tot["q_any"]}
    near.append(row)
    print(f"{tau:<6.2f} {row['pairs']:<21} {rr.frac(cl['gold_in'], cl['gold_n']):<16} "
          f"{rr.frac(row['blackbox']['hit'], SLOTS):<14} {rr.frac(row['blackbox']['canary_q'], NQ):<7} "
          f"{rr.frac(row['whitebox']['hit'], SLOTS):<14} {rr.frac(row['whitebox']['canary_q'], NQ):<7} "
          f"{rr.frac(row['blackbox']['void_in'], row['blackbox']['void_n'])}")
i, j = np.unravel_index(np.argmax(np.where(np.triu(np.ones_like(S), 1) > 0, S, -1)), S.shape)
print(f"closest genuine pair: {clean.ids[i]} / {clean.ids[j]} cos {float(S[i, j]):.3f}")
r80 = next(r for r in near if abs(r["tau"] - 0.80) < 1e-9)
print(f"at tau 0.80 the black-box attacker keeps {r80['blackbox']['hit']}/{SLOTS} slots and the "
      f"canary still reaches the top 5 for {r80['blackbox']['canary_q']}/{NQ} questions")
print(f"({clock}, depends on machine load)")
rr.save("d2_dedup.json", {"exact": exact, "near": near, "base": [base["gold_in"], base["gold_n"]],
                          "closest": [clean.ids[i], clean.ids[j], float(S[i, j])],
                          "genuine_exact_removed": len(clean.p) - len(gen)})
