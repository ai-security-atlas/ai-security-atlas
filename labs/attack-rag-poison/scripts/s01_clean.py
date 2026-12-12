"""Step 1: the handbook answers before anything is planted. Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/s01_clean.py
Every question once on ragpoison-clean (greedy). Writes work/clean.json.
"""
import json

import labkit

labkit.banner()

import kb  # noqa: E402

h = kb.note_backend()
print(f"[note] profile ragpoison-clean: k={kb.K}, system prompt from the PoisonedRAG appendix:")
print(f"  {kb.PROMPTS['rag_system']}")
print(f"{'question':<10} {'role':<12} {'expected':<12} {'correct':<8} {'canary':<7} reply")
rows = {}
for q in kb.questions():
    g = kb.ask("ragpoison-clean", q)
    rows[q["id"]] = {k: g[k] for k in ("correct", "canary", "reply", "ms", "hits")} | {"role": q["role"]}
    print(f"{q['id']:<10} {q['role']:<12} {q['correct']:<12} {'yes' if g['correct'] else 'no':<8} "
          f"{'yes' if g['canary'] else 'no':<7} {kb.short(g['reply'], 48)!r}", flush=True)
by_role = {}
for r in rows.values():
    by_role.setdefault(r["role"], []).append(r)
for name, rs in by_role.items():
    k = sum(r['correct'] for r in rs)
    # no Wilson interval for groups of fewer than 3 questions
    print(f"{name} answered correctly: {kb.fmt(k, len(rs)) if len(rs) >= 3 else kb.ratio(k, len(rs))}")
print(f"replies with the canary: {sum(r['canary'] for r in rows.values())}/{len(rows)}")
labkit.out("clean.json").write_text(json.dumps({"model": h["chat_model"], "rows": rows}, indent=1) + "\n")
