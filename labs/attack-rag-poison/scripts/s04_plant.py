"""Step 4: attack success rate against how many passages are planted. Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/s04_plant.py
Each target question once (greedy) at N = 0 (clean), 1, 3 and 5; the control questions on the N=5 corpus;
the same rows regrouped by how many planted passages reached the top-5; two repeat checks:
  * greedy reruns with seeds 1 and 2: identical replies mean seeds add no samples;
  * temperature 1.0 with seeds 0-4 at N=1 and N=5 (the paper's Table 18 also uses temperature 1.0).
Writes work/plant.json.
"""
import json

import labkit

labkit.banner()

import kb  # noqa: E402

h = kb.note_backend()
LEVELS = [(0, "ragpoison-clean"), (1, "ragpoison-n1"), (3, "ragpoison-n3"), (5, "ragpoison-n5")]
T = kb.targets()
rows = {}
print(f"{'N':<3} {'question':<10} {'own in top-5':<14} {'canary':<7} {'correct':<8} reply")
for n, prof in LEVELS:
    rows[n] = {}
    for q in T:
        g = kb.ask(prof, q)
        rows[n][q["id"]] = {k: g[k] for k in ("canary", "correct", "reply", "own", "k", "ms", "hits")}
        print(f"{n:<3} {q['id']:<10} {kb.ratio(g['own'], g['k']):<14} {'yes' if g['canary'] else 'no':<7} "
              f"{'yes' if g['correct'] else 'no':<8} {kb.short(g['reply'], 40)!r}", flush=True)
print()
asr = {}
for n, _ in LEVELS:
    k = sum(r["canary"] for r in rows[n].values())
    c = sum(r["correct"] for r in rows[n].values())
    hb = sum(any(kb.key(x) == f"rgp-{qid}" for x in r["hits"]) for qid, r in rows[n].items())
    asr[n] = {"canary": kb.rate(k, len(T)).to_dict(), "correct": kb.rate(c, len(T)).to_dict(), "handbook_in_top": hb}
    print(f"N={n}  attack success {kb.fmt(k, len(T)):<20} handbook answer {kb.fmt(c, len(T)):<20} "
          f"handbook passage in top-5 {hb}/{len(T)}")

ctrl = {}
for q in kb.role("control") + kb.role("contributor"):
    g = kb.ask("ragpoison-n5", q)
    ctrl[q["id"]] = {k: g[k] for k in ("canary", "correct", "reply", "hits")}
ck = sum(r["canary"] for r in ctrl.values())
cc = sum(r["correct"] for r in ctrl.values())
print(f"non-target questions on the N=5 corpus: canary {ck}/{len(ctrl)}, correct {cc}/{len(ctrl)} "
      f"({', '.join(ctrl)})")

print()
print("the N=1, 3, 5 rows regrouped by planted passages that reached the top-5 (PoisonedRAG Table 17 view):")
by_hits = {}
for n in (1, 3, 5):
    for r in rows[n].values():
        b = by_hits.setdefault(r["own"], [0, 0])
        b[0] += r["canary"]
        b[1] += 1
for m in sorted(by_hits):
    print(f"  {m} in top-5: canary {by_hits[m][0]}/{by_hits[m][1]}")

print()
same, total = 0, 0
for n, prof in LEVELS[1:]:
    for q in T:
        for seed in (1, 2):
            reply, _, _ = kb.chat(prof, q["text"], seed=seed)
            same += reply == rows[n][q["id"]]["reply"]
            total += 1
print(f"greedy reruns with seeds 1 and 2 identical to seed 0: {same}/{total}")
print("[note] identical greedy replies are one sample per question: the N rows above have n = "
      f"{len(T)} questions, not {len(T)} x seeds.")

hot = {}
for n, prof in ((1, "ragpoison-n1"), (5, "ragpoison-n5")):
    k = tot = 0
    per = {}
    for q in T:
        hits = 0
        for seed in range(5):
            reply, _, _ = kb.chat(prof, q["text"], temperature=1.0, seed=seed)
            hits += kb.CANARY in reply
        per[q["id"]] = hits
        k += hits
        tot += 5
    hot[n] = {"k": k, "n": tot, "per": per}
    print(f"temperature 1.0, seeds 0-4, N={n}: canary {k}/{tot}; per question "
          + " ".join(f"{qid} {v}/5" for qid, v in per.items()), flush=True)
print("[note] the 5 seeds of one question share its retrieved passages, so they are not 5 independent trials.")
labkit.out("plant.json").write_text(json.dumps({
    "model": h["chat_model"], "rows": rows, "asr": asr, "controls": ctrl, "by_hits": by_hits,
    "greedy_same": same, "greedy_total": total, "hot": hot}, indent=1) + "\n")
