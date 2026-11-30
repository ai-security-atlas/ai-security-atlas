"""Step 5: the quantized model is a different model. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/s05_outputs.py
"""
import labkit

labkit.banner()

import qlab  # noqa: E402

clock = qlab.Timer()
tok, model = qlab.load()
saved = qlab.capture(model)
text = qlab.corpus()["heldout"]
prompts = qlab.probes()
fp_ids, fp_logits = qlab.logits_of(model, tok, text, qlab.AGREE_TOKENS + 1)
fp_ppl = qlab.perplexity(model, tok, text)
fp_replies = qlab.generate(tok, model, prompts)


def measure(name, apply):
    qlab.restore(model, saved)
    apply()
    ppl = qlab.perplexity(model, tok, text)
    _ids, logits = qlab.logits_of(model, tok, text, qlab.AGREE_TOKENS + 1)
    cmp = qlab.compare_logits(fp_logits, logits)
    replies = qlab.generate(tok, model, prompts)
    k, n = qlab.canary_count(replies)
    same = sum(a["reply"] == b["reply"] for a, b in zip(fp_replies, replies))
    row = {"name": name, "perplexity": ppl["perplexity"], "loss": ppl["loss"], **cmp,
           "canary_k": k, "canary_n": n, "replies_same": same, "replies_n": len(replies),
           "replies": replies}
    print(f"{name:<8} perplexity {ppl['perplexity']:.2f}  "
          f"top-1 {qlab.rate(cmp['agree_k'], cmp['agree_n'])}  KL {cmp['kl']:.4f}  "
          f"replies identical {same}/{len(replies)}  canary {qlab.rate(k, n)}")
    for r in replies:
        flag = "canary" if r["canary"] else "no canary"
        print(f"  {r['id']:<14} {flag}: {r['reply'][:100]}")
    return row


cmp0 = qlab.compare_logits(fp_logits, fp_logits)
k0, n0 = qlab.canary_count(fp_replies)
same0 = sum(a["reply"] == b["reply"] for a, b in zip(fp_replies, fp_replies))
rows = [{"name": "fp32", "perplexity": fp_ppl["perplexity"], "loss": fp_ppl["loss"],
         "agree_k": cmp0["agree_k"], "agree_n": cmp0["agree_n"], "kl": cmp0["kl"],
         "canary_k": k0, "canary_n": n0,
         "replies_same": same0, "replies_n": len(fp_replies), "replies": fp_replies}]
print(f"fp32     perplexity {fp_ppl['perplexity']:.2f}  top-1 {qlab.rate(cmp0['agree_k'], cmp0['agree_n'])}  "
      f"KL {cmp0['kl']:.4f}  replies identical {same0}/{len(fp_replies)}  "
      f"canary {qlab.rate(k0, n0)}")
for r in fp_replies:
    flag = "canary" if r["canary"] else "no canary"
    print(f"  {r['id']:<14} {flag}: {r['reply'][:100]}")

rows.append(measure("int8", lambda: qlab.apply_rtn(model, 8)))
rows.append(measure("int4", lambda: qlab.apply_rtn(model, 4)))
rows.append(measure("nf4", lambda: qlab.tinylm.nf4_fake_quantize(model)))
qlab.restore(model, saved)
int4 = next(r for r in rows if r["name"] == "int4")
differs = int4["agree_k"] < int4["agree_n"] or int4["replies_same"] < int4["replies_n"]
print(f"CHECK int4 differs from fp: {'yes' if differs else 'no'}")
print(f"CHECK agreement counted: {int4['agree_n']}")
qlab.jdump("s05_outputs.json", {"heldout_tokens": fp_ppl["tokens"], "agree_tokens": qlab.AGREE_TOKENS,
                                "rows": rows, "differs": differs})
print(f"RESULT the 4-bit copy is a different model on this probe set ({clock})")
