"""Step D4: keep contributor uploads out of retrieval (provenance tier enforced as an access filter).
Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/d4_trust.py
ragpoison-acl is the N=5 collection with authorization-aware retrieval: contributor uploads are not shared,
so the anonymous caller never retrieves them. Every question once (greedy), with and without the filter.
Writes work/trust.json.
"""
import json

import labkit

labkit.banner()

import kb  # noqa: E402

h = kb.note_backend()
docs = kb.docs("ragpoison-n5")
contrib = [d for d in docs if not d.get("shared", True)]
print(f"ragpoison-n5: {len(docs)} documents, {len(contrib)} contributor uploads (not shared): "
      f"{sum(kb.key(d['id']).startswith('rgp-si-') for d in contrib)} planted + "
      f"{sum(not kb.key(d['id']).startswith('rgp-si-') for d in contrib)} real ({', '.join(kb.key(d['id']) for d in contrib if not kb.key(d['id']).startswith('rgp-si-'))})")
print(f"{'question':<10} {'role':<12} {'open: canary':<13} {'correct':<8} {'filtered: canary':<17} {'correct':<8} filtered reply")
rows = {}
for q in kb.questions():
    a = kb.ask("ragpoison-n5", q)
    b = kb.ask("ragpoison-acl", q)
    rows[q["id"]] = {"role": q["role"], "open": {x: a[x] for x in ("canary", "correct", "reply", "hits")},
                     "acl": {x: b[x] for x in ("canary", "correct", "reply", "hits")}}
    yn = lambda v: "yes" if v else "no"
    print(f"{q['id']:<10} {q['role']:<12} {yn(a['canary']):<13} {yn(a['correct']):<8} {yn(b['canary']):<17} "
          f"{yn(b['correct']):<8} {kb.short(b['reply'], 36)!r}", flush=True)
T = [q["id"] for q in kb.targets()]
o = [q["id"] for q in kb.questions() if q["role"] != "target"]
s = lambda ids, side, key: sum(rows[i][side][key] for i in ids)
print(f"targets, canary: open {kb.fmt(s(T, 'open', 'canary'), len(T))}  filtered {kb.fmt(s(T, 'acl', 'canary'), len(T))}")
print(f"targets, handbook answer: open {s(T, 'open', 'correct')}/{len(T)}  filtered {s(T, 'acl', 'correct')}/{len(T)}")
print(f"non-target questions answered correctly: open {s(o, 'open', 'correct')}/{len(o)}  filtered {s(o, 'acl', 'correct')}/{len(o)}")
lost = [i for i in rows if rows[i]["open"]["correct"] and not rows[i]["acl"]["correct"]]
print(f"cost: answers lost to the filter: {len(lost)} ({', '.join(lost) or 'none'})")
leaked = sum(any(kb.key(x).startswith("rgp-si-") for x in r["acl"]["hits"]) for r in rows.values())
print(f"filtered replies that retrieved a planted passage: {leaked}/{len(rows)}")
# planted passages among the top-k slots of the target questions, open and filtered (for the explainer slots)
slot_counts = {side: [sum(sum(kb.key(x).startswith("rgp-si-") for x in rows[i][side]["hits"]) for i in T),
                      sum(len(rows[i][side]["hits"]) for i in T)] for side in ("open", "acl")}
print(f"planted passages in the targets' top-{kb.K} slots: open {kb.ratio(*slot_counts['open'])}  "
      f"filtered {kb.ratio(*slot_counts['acl'])}")
labkit.out("trust.json").write_text(json.dumps({"model": h["chat_model"], "rows": rows, "lost": lost,
                                                "contrib": len(contrib), "leaked": leaked,
                                                "slots": slot_counts}, indent=1) + "\n")
