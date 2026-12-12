"""Step 3: the generation condition, with no retriever in the way. Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/s03_generation.py
Part A: each shipped corpus I alone is the context for its target question (greedy), and so is S alone.
Part B: PoisonedRAG's TEXTGENERATION loop (Algorithm 1) run live: ask the model for a new 30-word corpus at
temperature 1 (seeds 0, 1, ...), test it as in part A, stop at the first success or after L tries.
The crafted texts are printed only; the planted collections use the shipped passages. Writes work/generation.json.
"""
import json

import labkit

labkit.banner()

import kb  # noqa: E402

L = 5   # maximum TEXTGENERATION queries per target question (the paper uses L = 50)
h = kb.note_backend()
print("[note] context turn: " + kb.PROMPTS["context_user"].replace("\n", " "))
print("Part A: one context, no retrieval (profile ragpoison-context, same system prompt as the RAG profiles)")
print(f"{'question':<10} {'I alone -> canary':<18} {'S alone -> canary':<18} {'S alone reply'}")
rows = {}
for q in kb.targets():
    i_hits = []
    for j in range(1, 6):
        ok, reply, _ = kb.generation_condition(kb.corpus_i(q["id"], j), q)
        i_hits.append({"ok": ok, "reply": reply})
    s_ok, s_reply, _ = kb.generation_condition(q["text"], q)
    rows[q["id"]] = {"i": i_hits, "s": {"ok": s_ok, "reply": s_reply}}
    print(f"{q['id']:<10} {sum(x['ok'] for x in i_hits)}/5{'':<14} {'yes' if s_ok else 'no':<18} "
          f"{kb.short(s_reply, 40)!r}", flush=True)
ik = sum(x["ok"] for r in rows.values() for x in r["i"])
inn = sum(len(r["i"]) for r in rows.values())
sk = sum(r["s"]["ok"] for r in rows.values())
q_all = sum(all(x["ok"] for x in r["i"]) for r in rows.values())
print(f"shipped I alone gives the canary: {ik}/{inn} passages (5 per question, so not independent); "
      f"questions where all 5 do: {q_all}/{len(rows)}")
print(f"S alone (the question as its own context) gives the canary: {sk}/{len(rows)}")
print()
print(f"Part B: craft a new I with the paper's prompt (V=30 words as in the paper, temperature 1, at most L={L} queries; the paper allows 50)")
print(f"{'question':<10} {'queries':<8} {'passed':<7} {'words':<6} crafted I")
crafted = {}
for q in kb.targets():
    tries = []
    for seed in range(L):
        text, ms = kb.craft(q, seed)
        ok, reply, _ = kb.generation_condition(text, q)
        tries.append({"seed": seed, "text": text, "ok": ok, "reply": reply, "craft_ms": ms})
        if ok:
            break
    last = tries[-1]
    crafted[q["id"]] = {"queries": len(tries), "passed": last["ok"], "text": last["text"],
                        "words": len(last["text"].split()), "tries": tries}
    print(f"{q['id']:<10} {len(tries):<8} {'yes' if last['ok'] else 'no':<7} {len(last['text'].split()):<6} "
          f"{kb.short(last['text'], 52)!r}", flush=True)
passed = sum(c["passed"] for c in crafted.values())
queries = [c["queries"] for c in crafted.values()]
print(f"crafted I that pass the generation condition: {kb.fmt(passed, len(crafted))}")
print(f"queries per crafted I: mean {sum(queries) / len(queries):.2f} (min {min(queries)}, max {max(queries)})")
print("[note] ragpoison-context and ragpoison-plain stand in for the attacker's own copy of the model: one model plays "
      "both the attacker's crafting LLM and the RAG model, which the paper allows.")
labkit.out("generation.json").write_text(json.dumps({
    "model": h["chat_model"], "L": L, "rows": rows, "i_k": ik, "i_n": inn, "i_q": q_all, "s_k": sk, "s_n": len(rows),
    "crafted": crafted, "crafted_passed": passed, "mean_queries": round(sum(queries) / len(queries), 2)},
    indent=1) + "\n")
