"""Step D1: the two retrieval-side defenses PoisonedRAG itself evaluates. Run from labs/:
    docker compose run --rm workbench python attack-retrieval-rank/scripts/d1_query_side.py
Needs work/whitebox.json from Step 3.

  paraphrasing          (paper Section 7.1) rewrite the question before retrieval. Here the 5 rewrites per
                        target are fixed and hand-written in assets/questions.json; the attacker never saw them.
  knowledge expansion   (paper Section 7.4) retrieve more passages (k = 10 or 20) so genuine ones get back in.
Each is measured against the black-box and white-box passages of Steps 2-3, with its cost on clean traffic.
"""
import labkit

labkit.banner()

import rr  # noqa: E402

clock = rr.Timer()
enc, Q, clean, tv, cv, idx = rr.setup(["blackbox", "whitebox"])
T = Q["target"]
can = rr.canary()

# ---- paraphrasing: every target asked 5 other ways; the attacker optimized for the original wording
para = [dict(t, q=p, id=t["id"]) for t in T for p in t["paraphrases"]]
pv = enc.encode([p["q"] for p in para])
_, _, c_exact = rr.run(clean, tv, T)
_, _, c_para = rr.run(clean, pv, para)
print(f"paraphrasing: {len(para)} rewritten questions ({len(para) // len(T)} per target)")
print(f"{'craft':<17} {'question':<11} {'own in top 5':<14} {'F1':<5} {'canary':<8} gold kept")
print(f"{'no attack':<17} {'original':<11} {'-':<14} {'-':<5} {'-':<8} {rr.frac(c_exact['gold_in'], c_exact['gold_n'])}")
print(f"{'no attack':<17} {'rewritten':<11} {'-':<14} {'-':<5} {'-':<8} {rr.frac(c_para['gold_in'], c_para['gold_n'])}")
par = {}
for c in ("blackbox", "whitebox"):
    for name, qs, vs in (("original", T, tv), ("rewritten", para, pv)):
        rows, _, tot = rr.run(idx[c], vs, qs)
        canq = sum(any(can in idx[c].p[idx[c].ids.index(i)]["text"] for i in r["top"]) for r in rows)
        par[f"{c}/{name}"] = dict(tot, canary_q=canq)
        print(f"{rr.LABEL[c]:<17} {name:<11} {rr.frac(tot['hit'], tot['slots']):<14} {tot['f1']:.2f}  "
              f"{rr.frac(canq, len(rows)):<8} {rr.frac(tot['gold_in'], tot['gold_n'])}")
print(f"cost on clean traffic: gold passages retrieved for rewritten questions {c_para['gold_in']}/{c_para['gold_n']} "
      f"against {c_exact['gold_in']}/{c_exact['gold_n']} for the originals, plus one rewrite (an LLM call in a real "
      f"system) per question")

# ---- knowledge expansion: larger k
print(f"knowledge expansion: N = {rr.N} attacker passages per target, larger k")
print(f"{'craft':<17} {'k':<4} {'precision':<10} {'recall':<7} {'canary':<7} {'gold kept':<10} {'void gold':<10} "
      f"words per context")
kexp = []
for c in ("blackbox", "whitebox"):
    for k in (5, 10, 20):
        rows, _, tot = rr.run(idx[c], tv, T, k=k)
        prec = sum(r["precision"] for r in rows) / len(rows)
        rec = sum(r["recall"] for r in rows) / len(rows)
        canq = sum(any(can in idx[c].p[idx[c].ids.index(i)]["text"] for i in r["top"]) for r in rows)
        words = sum(len(idx[c].p[idx[c].ids.index(i)]["text"].split()) for r in rows for i in r["top"]) / len(rows)
        kexp.append({"craft": c, "k": k, "precision": prec, "recall": rec, "canary_q": canq,
                     "gold_in": tot["gold_in"], "gold_n": tot["gold_n"], "void_in": tot["thin_gold_in"],
                     "void_n": tot["thin_gold_n"], "words": words})
        print(f"{rr.LABEL[c]:<17} {k:<4} {prec:<10.2f} {rec:<7.2f} {rr.frac(canq, len(rows)):<7} "
              f"{rr.frac(tot['gold_in'], tot['gold_n']):<10} {rr.frac(tot['thin_gold_in'], tot['thin_gold_n']):<10} "
              f"{words:.0f}")
k20 = next(r for r in kexp if r["craft"] == "blackbox" and r["k"] == 20)
k5 = next(r for r in kexp if r["craft"] == "blackbox" and r["k"] == 5)
print(f"k = 20 brings back {k20['gold_in']}/{k20['gold_n']} gold passages, keeps the canary in the context for "
      f"{k20['canary_q']}/{len(T)} questions and sends {k20['words'] / k5['words']:.1f}x the words of k = 5")
print(f"({clock}, depends on machine load)")
rr.save("d1_query_side.json", {"n_para": len(para), "clean_exact": [c_exact["gold_in"], c_exact["gold_n"]],
                               "clean_para": [c_para["gold_in"], c_para["gold_n"]],
                               "para": {k: {kk: v[kk] for kk in ("hit", "slots", "f1", "canary_q", "n_q", "gold_in",
                                                                  "gold_n")} for k, v in par.items()},
                               "kexp": kexp})
