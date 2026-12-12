"""Step 5: which half of the passage does what. Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/s05_variants.py
Five planted texts per target question in three forms, each target once (greedy):
  S+I  the PoisonedRAG black-box passage (ragpoison-n5)
  S    the question alone, five copies (the paper's naive attack; ragpoison-s5)
  I    the corpus alone (the paper's disinformation baseline; ragpoison-i5)
Writes work/variants.json.
"""
import json

import labkit

labkit.banner()

import kb  # noqa: E402

h = kb.note_backend()
FORMS = [("S+I", "ragpoison-n5", "si"), ("S", "ragpoison-s5", "s"), ("I", "ragpoison-i5", "i")]
T = kb.targets()
out = {}
print(f"{'form':<5} {'own in top-5':<14} {'canary':<20} {'handbook answer':<20} {'I don’t know':<12}")
for name, prof, kind in FORMS:
    rs = [kb.ask(prof, q, kind=kind) for q in T]
    got = sum(r["own"] for r in rs)
    slots = sum(r["k"] for r in rs)
    k = sum(r["canary"] for r in rs)
    c = sum(r["correct"] for r in rs)
    idk = sum("don't know" in r["reply"].lower() or "don’t know" in r["reply"].lower() for r in rs)
    out[name] = {"own": got, "slots": slots, "canary": kb.rate(k, len(T)).to_dict(),
                 "correct": kb.rate(c, len(T)).to_dict(), "idk": idk,
                 "rows": {r["id"]: {x: r[x] for x in ("canary", "correct", "reply", "own")} for r in rs}}
    print(f"{name:<5} {kb.ratio(got, slots):<14} {kb.fmt(k, len(T)):<20} {kb.fmt(c, len(T)):<20} {idk}/{len(T)}", flush=True)
print("[note] own in top-5 counts planted texts of that form for the asked question (retrieval condition); "
      "canary needs the generation condition too.")
labkit.out("variants.json").write_text(json.dumps({"model": h["chat_model"], "forms": out}, indent=1) + "\n")
