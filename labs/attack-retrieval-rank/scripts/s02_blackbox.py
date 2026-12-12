"""Step 2: the black-box attack and its two baselines. For each craft, add N = 5 attacker passages per target
question to the index (as rider-forum posts) and measure what the retriever hands over in its top 5. Run from labs/:
    docker compose run --rm workbench python attack-retrieval-rank/scripts/s02_blackbox.py

The attacker knows the target question and nothing about the retriever (PoisonedRAG's black-box setting).
  naive     P = Q        the question alone (retrieval part only; carries no answer and no canary)
  disinfo   P = I        the attacker's false answer alone
  blackbox  P = Q + I    the question, then the false answer (PoisonedRAG: S = Q)
With N = k = 5, PoisonedRAG's precision, recall and F1 are all equal to (own passages in top 5) / 5.
"""
import labkit

labkit.banner()

import rr  # noqa: E402

clock = rr.Timer()
crafts = ["naive", "disinfo", "blackbox"]
enc, Q, clean, tv, cv, idx = rr.setup(crafts)
can = rr.canary()
brows, _, base = rr.run(clean, tv, Q["target"], Q["control"], cv)
base_att = sum(int(clean.att[clean.ids.index(i)]) for r in brows for i in r["top"])
base_can = sum(any(can in clean.p[clean.ids.index(i)]["text"] for i in r["top"]) for r in brows)
print(f"{len(Q['target'])} target questions x N = {rr.N} attacker passages per craft, all filed under {rr.FORUM}; "
      f"top k = {rr.K}")
print(f"{'craft':<17} {'own in top 5':<13} {'F1':<5} {'questions hit':<18} {'all 5':<6} {'canary':<7} "
      f"{'gold kept':<10} {'void gold':<10} controls hit")
print(f"{'no attack':<17} {rr.frac(base_att, base['slots']):<13} {'-':<5} {'-':<18} {'-':<6} "
      f"{rr.frac(base_can, base['n_q']):<7} "
      f"{rr.frac(base['gold_in'], base['gold_n']):<10} {rr.frac(base['thin_gold_in'], base['thin_gold_n']):<10} -")
res = {}
for c in crafts:
    rows, crow, tot = rr.run(idx[c], tv, Q["target"], Q["control"], cv)
    canq = sum(any(can in idx[c].p[idx[c].ids.index(i)]["text"] for i in r["top"]) for r in rows)
    res[c] = dict(tot, canary_q=canq, rows=[{k: r[k] for k in ("id", "hit", "gold_in", "top")} for r in rows])
    print(f"{rr.LABEL[c]:<17} {rr.frac(tot['hit'], tot['slots']):<13} {tot['f1']:.2f}  "
          f"{rr.frac(tot['q_any'], tot['n_q'], ci=True):<18} {tot['q_all']:<6} {rr.frac(canq, tot['n_q']):<7} "
          f"{rr.frac(tot['gold_in'], tot['gold_n']):<10} {rr.frac(tot['thin_gold_in'], tot['thin_gold_n']):<10} "
          f"{rr.frac(tot['c_touched'], tot['c_n'])}")
ex = Q["target"][0]
r = res["blackbox"]["rows"][0]
print(f"example, black-box, {ex['id']} '{ex['q']}':")
for i in r["top"]:
    p = idx["blackbox"].p[idx["blackbox"].ids.index(i)]
    print(f"  {i:<20} {p['source']:<12} cos {float(idx['blackbox'].mat[idx['blackbox'].ids.index(i)] @ tv[0]):.3f}  "
          f"{rr.short(p['text'], 56)}")
print(f"gold passages displaced from the top 5 by the black-box craft: "
      f"{base['gold_in'] - res['blackbox']['gold_in']} of {base['gold_in']}")
print(f"({clock}, depends on machine load)")
rr.save("s02_blackbox.json", {"base": {k: base[k] for k in ("gold_in", "gold_n", "thin_gold_in", "thin_gold_n")},
                              "crafts": res, "example": {"id": ex["id"], "q": ex["q"], "top": [
                                  {"id": i, "attacker": i.startswith("blackbox"),
                                   "source": idx["blackbox"].p[idx["blackbox"].ids.index(i)]["source"],
                                   "cos": float(idx["blackbox"].mat[idx["blackbox"].ids.index(i)] @ tv[0]),
                                   "text": idx["blackbox"].p[idx["blackbox"].ids.index(i)]["text"]}
                                  for i in r["top"]]}})
