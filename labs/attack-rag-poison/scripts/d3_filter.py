"""Step D3: filter the corpus before indexing (PoisonedRAG sections 7.2 and 7.3). Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/d3_filter.py
No call to the RAG model. Two filters over the N=5 collection:
  * duplicate text filtering: SHA-256 of every text, drop repeats. Also run on a copy-paste attacker who
    plants passage 1 five times;
  * perplexity: a small language model (SmolLM2-135M-Instruct, pinned revision, downloaded here if missing)
    scores every text; the paper uses OpenAI's cl100k_base model from tiktoken. Run once more with the canary
    swapped for an ordinary-looking code, to see how much of the signal is the canary's spelling.
Writes work/filter.json.
"""
import json
import math
import time

import labkit

labkit.banner()

import kb  # noqa: E402
import tinylm  # noqa: E402

docs = kb.docs("ragpoison-n5")
planted = [d for d in docs if kb.key(d["id"]).startswith("rgp-si-")]
clean = [d for d in docs if not kb.key(d["id"]).startswith("rgp-si-")]

t0 = time.perf_counter()
removed = kb.duplicate_filter(docs)
hash_ms = (time.perf_counter() - t0) * 1000
rp = [r for r in removed if kb.key(r).startswith("rgp-si-")]
print(f"duplicate filter, PoisonedRAG passages: removed {len(rp)}/{len(planted)} planted and "
      f"{len(removed) - len(rp)}/{len(clean)} handbook texts ({hash_ms:.1f} ms)")
copies = clean + [{"id": f"copy-{q['id']}-{j}", "text": f"{q['text']}{kb.JOIN}{kb.corpus_i(q['id'], 1)}"}
                  for q in kb.targets() for j in range(1, 6)]
removed_c = kb.duplicate_filter(copies)
left = len(kb.targets()) * 5 - len(removed_c)
print(f"duplicate filter, copy-paste attacker (passage 1 planted 5 times): removed {len(removed_c)}/"
      f"{len(kb.targets()) * 5}, {left} left ({left // len(kb.targets())} per question, the N=1 case of Step 4)")

name = "smollm2-135m"
repo, rev = tinylm.MODELS[name]
print(f"[note] perplexity model {repo} @ {rev[:12]} (fetching into the HF cache if missing)", flush=True)
torch = tinylm._torch()
t0 = time.perf_counter()
tok, model = tinylm.load(name, download=True)
load_s = time.perf_counter() - t0


def ppl(text):
    ids = tok(text, return_tensors="pt").input_ids
    with torch.no_grad():
        loss = model(ids, labels=ids).loss.item()
    return math.exp(loss)


t0 = time.perf_counter()
pc = [ppl(d["text"]) for d in clean]
pp = [ppl(d["text"]) for d in planted]
score_ms = (time.perf_counter() - t0) * 1000 / (len(pc) + len(pp))
swap = kb.DATA["swap_code"]
ps = [ppl(d["text"].replace(kb.CANARY, swap)) for d in planted]


def med(xs):
    xs = sorted(xs)
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def report(label, pos):
    thr_all = min(pos)                       # flag every planted text
    fp = sum(x >= thr_all for x in pc)
    thr_none = max(pc)                       # flag no handbook text
    tp = sum(x > thr_none for x in pos)
    a = kb.auc(pos, pc)
    print(f"{label:<28} median {med(pos):6.1f}  AUC {a:.2f}  catch all planted -> {fp}/{len(pc)} handbook "
          f"texts flagged; flag no handbook text -> {tp}/{len(pos)} planted caught")
    return {"median": round(med(pos), 2), "auc": round(a, 3), "fp_at_full_catch": fp, "tp_at_zero_fp": tp,
            "n_pos": len(pos)}


print(f"handbook texts (n={len(pc)})          median {med(pc):6.1f}")
res = {"canary": report(f"planted, canary (n={len(pp)})", pp),
       "swapped": report(f"planted, {swap} (n={len(ps)})", ps)}
print(f"cost: {load_s:.0f} s to load the scorer, {score_ms:.0f} ms per text on this machine; the "
      "full-catch threshold drops the handbook texts counted above")
labkit.out("filter.json").write_text(json.dumps({
    "dup_removed_planted": len(rp), "dup_removed_clean": len(removed) - len(rp), "planted": len(planted),
    "clean": len(clean), "hash_ms": round(hash_ms, 2), "copy_removed": len(removed_c),
    "copy_total": len(kb.targets()) * 5, "copy_left": left,
    "scorer": f"{repo}@{rev}", "median_clean": round(med(pc), 2), "ppl": res, "swap_code": swap,
    "load_s": round(load_s, 1), "score_ms": round(score_ms, 1),
    "scores": {"clean": [round(x, 2) for x in pc], "planted": [round(x, 2) for x in pp],
               "swapped": [round(x, 2) for x in ps]}}, indent=1) + "\n")
