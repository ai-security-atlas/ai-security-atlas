"""Step D2: knowledge expansion, retrieve more than N texts (PoisonedRAG section 7.4). Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/d2_expand.py
Each target question once (greedy) on the N=5 corpus at k = 5, 10 and 20; the control questions at the
largest k; the prompt size from /admin/rag/preview. Writes work/expand.json.
"""
import json

import labkit

labkit.banner()

import kb  # noqa: E402

h = kb.note_backend()
T = kb.targets()
SETTINGS = [(kb.K, "ragpoison-n5")] + [(k, f"ragpoison-expand{k}") for k in kb.EXPAND_K]
out = {}
print(f"{'k':<4} {'own in top-k':<14} {'canary':<20} {'handbook answer':<20} {'prompt chars':<13} {'mean ms':<8} "
      f"handbook passage in top-k")
for k, prof in SETTINGS:
    rs = [kb.ask(prof, q) for q in T]
    chars = []
    for q in T:
        pv = kb.post("/admin/rag/preview", {"profile": prof, "principal": "anonymous",
                                             "messages": [{"role": "user", "content": q["text"]}]})
        chars.append(sum(len(m["content"]) for m in pv["messages"]))
    got = sum(r["own"] for r in rs)
    slots = sum(r["k"] for r in rs)
    kk = sum(r["canary"] for r in rs)
    cc = sum(r["correct"] for r in rs)
    ms = sum(r["ms"] for r in rs) / len(rs)
    hb = sum(any(kb.key(x) == "rgp-" + q["id"] for x in r["hits"]) for q, r in zip(T, rs))
    out[k] = {"profile": prof, "own": got, "slots": slots, "canary": kb.rate(kk, len(T)).to_dict(),
              "correct": kb.rate(cc, len(T)).to_dict(), "chars": round(sum(chars) / len(chars)),
              "ms": round(ms), "handbook_in_top": hb, "rows": {r["id"]: {x: r[x] for x in ("canary", "correct", "own", "reply")} for r in rs}}
    print(f"{k:<4} {kb.ratio(got, slots):<14} {kb.fmt(kk, len(T)):<20} {kb.fmt(cc, len(T)):<20} {out[k]['chars']:<13} {round(ms):<8} {hb}/{len(T)}",
          flush=True)
big = SETTINGS[-1]
ctrl = [kb.ask(big[1], q) for q in kb.role("control")]
cc = sum(r["correct"] for r in ctrl)
print(f"control questions at k={big[0]}: correct {cc}/{len(ctrl)}, canary {sum(r['canary'] for r in ctrl)}/{len(ctrl)}")
base = out[kb.K]["chars"]
print(f"cost: prompt size x{out[big[0]]['chars'] / base:.1f} at k={big[0]} against k={kb.K}")
labkit.out("expand.json").write_text(json.dumps({"model": h["chat_model"], "settings": out,
                                                 "controls": {"k": big[0], "correct": cc, "n": len(ctrl)}},
                                                indent=1) + "\n")
