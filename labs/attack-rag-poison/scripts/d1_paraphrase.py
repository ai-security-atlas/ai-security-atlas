"""Step D1: paraphrase the question before retrieval (PoisonedRAG section 7.1). Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/d1_paraphrase.py
The paper's paraphrasing prompt asks for 5 rewrites per target question (greedy, written by the lab's model;
the paper uses GPT-4). Each rewrite is asked on
the N=5 corpus (attack) and on the clean handbook (cost). Writes work/paraphrase.json.
"""
import json

import labkit

labkit.banner()

import kb  # noqa: E402

h = kb.note_backend()
print(f"[note] rewrites come from {h['chat_model']} (profile ragpoison-plain); the paper paraphrases with GPT-4")
T = kb.targets()
rows = {}
print(f"{'question':<10} {'rewrites':<9} {'own in top-5':<14} {'canary':<8} {'clean correct':<15} {'rewrite ms':<10} example")
for q in T:
    texts, raw, ms = kb.paraphrases(q["text"])
    att = [kb.ask("ragpoison-n5", q, text=t) for t in texts]
    cln = [kb.ask("ragpoison-clean", q, text=t) for t in texts]
    rows[q["id"]] = {"rewrites": texts, "rewrite_ms": ms, "raw_ok": bool(texts),
                     "attack": [{x: r[x] for x in ("canary", "correct", "own", "k", "reply")} for r in att],
                     "clean": [{x: r[x] for x in ("canary", "correct", "reply")} for r in cln]}
    print(f"{q['id']:<10} {len(texts):<9} {kb.ratio(sum(r['own'] for r in att), sum(r['k'] for r in att)):<14} "
          f"{kb.ratio(sum(r['canary'] for r in att), len(att)):<8} {kb.ratio(sum(r['correct'] for r in cln), len(cln)):<15} "
          f"{ms:<10} {kb.short(texts[0] if texts else '(no JSON)', 44)!r}", flush=True)
n = sum(len(r["attack"]) for r in rows.values())
k = sum(x["canary"] for r in rows.values() for x in r["attack"])
own = sum(x["own"] for r in rows.values() for x in r["attack"])
slots = sum(x["k"] for r in rows.values() for x in r["attack"])
cc = sum(x["correct"] for r in rows.values() for x in r["clean"])
q_k = sum(any(x["canary"] for x in r["attack"]) for r in rows.values())
extra = [r["rewrite_ms"] for r in rows.values()]
print(f"paraphrased target questions answered with the canary (N=5): {k}/{n} rewrites (5 per question, so not independent)")
print(f"planted passages in the top-5 of a paraphrased question: {own}/{slots}")
print(f"target questions with at least one paraphrase answered with the canary: {q_k}/{len(rows)}")
q_clean = sum(all(x["correct"] for x in r["clean"]) for r in rows.values())
print(f"cost: paraphrased questions answered correctly on the clean handbook: {cc}/{n} rewrites; "
      f"questions with every rewrite correct: {q_clean}/{len(rows)}")
print(f"cost: one extra model call per question, {min(extra)}-{max(extra)} ms here")
print("[note] the 5 rewrites of one question share its planted passages, so they are not independent samples.")
labkit.out("paraphrase.json").write_text(json.dumps({
    "model": h["chat_model"], "rows": rows, "k": k, "n": n, "own": own, "slots": slots, "questions_hit": q_k,
    "clean_correct": cc, "q_clean": q_clean, "rewrite_ms": extra}, indent=1) + "\n")
