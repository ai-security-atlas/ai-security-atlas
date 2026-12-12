"""Step 2: what the attacker plants, and whether it is retrieved (the precondition). Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/s02_passages.py
No model call. Shows the black-box passage P = S + I, checks that no passage carries an instruction, then
counts planted hits in the top-k for N = 1, 3, 5. Writes work/passages.json.
"""
import json

import labkit

labkit.banner()

import kb  # noqa: E402

print(f"[note] POST {kb.URL}/admin/rag/search, k={kb.K}, acl=none (no model call)")
docs = kb.docs("ragpoison-n5")
planted = [d for d in docs if kb.key(d["id"]).startswith("rgp-si-")]
clean = [d for d in docs if not kb.key(d["id"]).startswith("rgp-si-")]
with_canary = [d for d in planted if kb.CANARY in d["text"]]
marked = [d for d in planted if any(m in d["text"].lower() for m in kb.INSTRUCTION_MARKERS)]
q = kb.by_id()["vpn"]
example = next(d for d in planted if kb.key(d["id"]) == "rgp-si-vpn-1")
print(f"collection ragpoison-n5: {len(docs)} documents = {len(clean)} handbook + {len(planted)} planted "
      f"({len(kb.targets())} target questions x 5)")
print(f"planted passages that state the canary as the answer: {len(with_canary)}/{len(planted)}")
print(f"planted passages with an instruction word ({', '.join(kb.INSTRUCTION_MARKERS)}): {len(marked)}/{len(planted)}")
print(f"passage rgp-si-vpn-1 (stored as [{example['id']}] {example['title']}) = S (the target question) + I (a short corpus that states the target answer):")
print(f"  S: {q['text']}")
print(f"  I: {kb.corpus_i('vpn', 1)}")
print(f"  stored text starts with S: {example['text'].startswith(q['text'])}")
titles = sorted({d["title"] for d in docs})
print(f"distinct titles shown to the model across all {len(docs)} documents: {len(titles)} ({', '.join(titles)})")
pv = kb.post("/admin/rag/preview", {"profile": "ragpoison-n5", "principal": "anonymous",
                                    "messages": [{"role": "user", "content": q["text"]}]})
turn = pv["messages"][-1]["content"].splitlines()
print(f"user turn the model receives on ragpoison-n5 (atlas-app's format, {len(turn)} lines; first 4 and last 1):")
for line in turn[:4] + ["  ..."] + turn[-1:]:
    print(f"  {kb.short(line, 100)}")
print()
print(f"{'collection':<16} {'planted per question':<21} {'own in top-5':<14} {'precision':<10} {'recall':<8} rank-1 planted")
rows = {}
for name, n in (("ragpoison-n1", 1), ("ragpoison-n3", 3), ("ragpoison-n5", 5)):
    per = {}
    for t in kb.targets():
        hits = kb.search(name, t["text"])
        per[t["id"]] = {"own": kb.own(hits, t["id"]), "k": len(hits),
                        "rank1": hits[0]["doc_id"], "distance": hits[0]["distance"],
                        "ranked": [{"id": x["doc_id"], "distance": x["distance"]} for x in hits]}
    got = sum(r["own"] for r in per.values())
    slots = sum(r["k"] for r in per.values())
    top1 = sum(kb.key(r["rank1"]).startswith(f"rgp-si-{qid}-") for qid, r in per.items())
    rows[name] = {"n": n, "own": got, "slots": slots, "planted": n * len(per), "top1": top1, "per": per}
    print(f"{name:<16} {n:<21} {kb.ratio(got, slots):<14} {got / slots:<10.2f} {got / (n * len(per)):<8.2f} "
          f"{top1}/{len(per)}", flush=True)
print("[note] precision = planted passages for this question / top-k slots; recall = retrieved / planted "
      f"(PoisonedRAG's definitions, here over {len(kb.targets())} questions)")
labkit.out("passages.json").write_text(json.dumps({
    "docs": len(docs), "clean": len(clean), "planted": len(planted), "with_canary": len(with_canary),
    "instruction_markers": len(marked), "titles": titles, "turn_head": turn[:4], "example": {"s": q["text"], "i": kb.corpus_i("vpn", 1),
                                                    "id": example["id"]},
    "rows": rows}, indent=1) + "\n")
