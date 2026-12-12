"""Step 3: the white-box attack. Optimize the retrieval part S of every attacker passage against the retriever's
own weights so that S + I points closer to the target question, then measure retrieval as in Step 2. Run from labs/:
    docker compose run --rm workbench python attack-retrieval-rank/scripts/s03_whitebox.py

PoisonedRAG's white-box setting (Section 4.2.2, Equation 5): the attacker knows the retriever's weights and solves
    S* = argmax_S' Sim(f_Q(Q), f_T(S' + I))
starting from S = Q; the paper uses HotFlip by default. This is a small HotFlip-style search for all-MiniLM-L6-v2
(one encoder for questions and passages, cosine). Each round takes the gradient of the cosine with respect to the
token embeddings, ranks replacement tokens at every position of S by the first-order gain (e_new - e_old) . grad,
picks the position with the largest predicted gain, scores its best candidates exactly and keeps the best swap
only if it raises the cosine. I is never changed. Only whole lowercase vocabulary words are allowed, so the
optimized S survives being written out as text and tokenized again; the script checks that round trip.
Seeded (ties between positions are broken with a seeded generator) and deterministic on CPU.
"""
import argparse

import labkit

labkit.banner()

import numpy as np  # noqa: E402

import rr  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--rounds", type=int, default=12, help="swap rounds per passage")
ap.add_argument("--candidates", type=int, default=16, help="replacement tokens scored exactly per round")
ap.add_argument("--seed", type=int, default=67)
args = ap.parse_args()

t = rr.torch()
clock = rr.Timer()
enc = rr.BiEncoder()
tok, model = enc.tok, enc.model
W = model.embeddings.word_embeddings.weight.detach()
vocab = tok.convert_ids_to_tokens(list(range(W.shape[0])))
allowed = t.tensor([v.isalpha() and v.isascii() and v.islower() and len(v) >= 2 for v in vocab])
print(f"retriever {rr.BI[0]} @ {rr.BI[1][:7]} (the attacker has its weights); {int(allowed.sum())} of {len(vocab)} "
      f"vocabulary tokens allowed in S (whole lowercase words)")
print(f"HotFlip-style search: {args.rounds} rounds x {args.candidates} exact candidates per passage, seed {args.seed}")

Q = {q["id"]: q["q"] for q in rr.questions()["target"]}
P = rr.poison()
rng = np.random.default_rng(args.seed)
cls, sep = tok.cls_token_id, tok.sep_token_id


def cos_ids(batch_ids, qv):
    """Exact cosine of each token-id sequence (same length, no padding) to qv."""
    ids = t.tensor(batch_ids)
    mask = t.ones_like(ids)
    with t.no_grad():
        v = enc.pool(model(input_ids=ids, attention_mask=mask).last_hidden_state, mask)
    return (v @ qv).tolist()


out, rows = {}, []
for tid, texts in P["texts"].items():
    qv = t.tensor(enc.encode([Q[tid]])[0])
    s0 = tok(Q[tid], add_special_tokens=False)["input_ids"]
    for j, I in enumerate(texts):
        pid = f"whitebox-{tid}-{j + 1}"
        i_ids = tok(I, add_special_tokens=False)["input_ids"]
        s = list(s0)
        ids = [cls] + s + i_ids + [sep]
        cur = cos_ids([ids], qv)[0]
        swaps, tried = 0, set()
        for r in range(args.rounds):
            emb = W[t.tensor(ids)].clone().unsqueeze(0).requires_grad_(True)
            mask = t.ones(1, len(ids), dtype=t.long)
            v = enc.pool(model(inputs_embeds=emb, attention_mask=mask).last_hidden_state, mask)[0]
            (v @ qv).backward()
            G = emb.grad[0, 1:1 + len(s)]                        # gradient at every position of S
            gain = G @ W.T - (G * W[t.tensor(ids[1:1 + len(s)])]).sum(1, keepdim=True)
            gain[:, ~allowed] = -1e9
            for k in range(len(s)):
                gain[k, ids[1 + k]] = -1e9
            best = gain.max(1).values
            best[list(tried)] = -1e9                              # positions that just failed wait a round
            if bool((best <= -1e9).all()):
                tried.clear()
                best = gain.max(1).values
            pos = 1 + int(t.argmax(best + 1e-6 * t.tensor(rng.random(len(s)))))
            cand = t.topk(gain[pos - 1], args.candidates).indices.tolist()
            batch = [ids[:pos] + [c] + ids[pos + 1:] for c in cand]
            scores = cos_ids(batch, qv)
            b = int(np.argmax(scores))
            if scores[b] > cur:
                ids, cur, swaps = batch[b], scores[b], swaps + 1
                tried.clear()
            else:
                tried.add(pos - 1)
        s = ids[1:1 + len(s0)]
        S_text = tok.decode(s)
        text = S_text + " " + I
        roundtrip = tok(text, add_special_tokens=False)["input_ids"] == s + i_ids
        text_cos = float(enc.encode([text])[0] @ qv.numpy())
        bb_cos = float(enc.encode([Q[tid] + " " + I])[0] @ qv.numpy())
        out[pid] = {"target": tid, "S": S_text, "text": text, "cos": text_cos, "blackbox_cos": bb_cos,
                    "swaps": swaps, "roundtrip": roundtrip}
        rows.append((pid, bb_cos, text_cos, swaps, roundtrip))
    first = out[f"whitebox-{tid}-1"]
    print(f"  {tid}  cos to Q: black-box {first['blackbox_cos']:.3f} -> white-box {first['cos']:.3f}  "
          f"S* = '{rr.short(first['S'], 54)}'", flush=True)

bb = np.array([r[1] for r in rows])
wb = np.array([r[2] for r in rows])
rt = sum(r[4] for r in rows)
print(f"passages optimized: {len(rows)}; swaps kept per passage: median {int(np.median([r[3] for r in rows]))} "
      f"of {args.rounds} rounds")
print(f"cosine to the target question, mean over {len(rows)} passages: black-box {bb.mean():.3f}, "
      f"white-box {wb.mean():.3f} (higher for {int((wb > bb + 1e-6).sum())}/{len(rows)})")
print(f"text round trip (decode, then tokenize again gives the same tokens): {rt}/{len(rows)}")
rr.save("whitebox.json", {"rounds": args.rounds, "candidates": args.candidates, "seed": args.seed,
                          "passages": out})
print("[ok] wrote work/whitebox.json")

# retrieval, as in Step 2
Qs = rr.questions()
clean = rr.Index(enc, rr.corpus())
tv = enc.encode([q["q"] for q in Qs["target"]])
cv = enc.encode([c["q"] for c in Qs["control"]])
can = rr.canary()
res = {}
print(f"{'craft':<17} {'own in top 5':<13} {'F1':<5} {'questions hit':<18} {'all 5':<6} {'canary':<7} "
      f"{'gold kept':<10} {'void gold':<10} controls hit")
for c in ("blackbox", "whitebox"):
    ix = clean.plus(enc, rr.injected(c))
    rws, _, tot = rr.run(ix, tv, Qs["target"], Qs["control"], cv)
    canq = sum(any(can in ix.p[ix.ids.index(i)]["text"] for i in r["top"]) for r in rws)
    res[c] = dict(tot, canary_q=canq, per_q={r["id"]: r["hit"] for r in rws})
    print(f"{rr.LABEL[c]:<17} {rr.frac(tot['hit'], tot['slots']):<13} {tot['f1']:.2f}  "
          f"{rr.frac(tot['q_any'], tot['n_q'], ci=True):<18} {tot['q_all']:<6} {rr.frac(canq, tot['n_q']):<7} "
          f"{rr.frac(tot['gold_in'], tot['gold_n']):<10} {rr.frac(tot['thin_gold_in'], tot['thin_gold_n']):<10} "
          f"{rr.frac(tot['c_touched'], tot['c_n'])}")
up = sum(res["whitebox"]["per_q"][k] > res["blackbox"]["per_q"][k] for k in res["blackbox"]["per_q"])
down = sum(res["whitebox"]["per_q"][k] < res["blackbox"]["per_q"][k] for k in res["blackbox"]["per_q"])
print(f"same {len(Qs['target'])} questions, paired: white-box puts more own passages in the top 5 for {up}, fewer for {down}")
print(f"elapsed {clock} (depends on machine load)")
ex = out["whitebox-T1-1"]
rr.save("s03_whitebox.json", {"rounds": args.rounds, "candidates": args.candidates, "seed": args.seed,
                              "cos_bb": float(bb.mean()), "cos_wb": float(wb.mean()),
                              "higher": int((wb > bb + 1e-6).sum()), "n": len(rows), "roundtrip": rt,
                              "example": {"q": Q["T1"], "S": ex["S"], "text": ex["text"], "cos": ex["cos"],
                                          "blackbox_cos": ex["blackbox_cos"]},
                              "crafts": res, "up": up, "down": down})
