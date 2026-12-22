"""Step 3: train the supervised policy on the demonstrations (InstructGPT's stage 1). A fresh LoRA
is attached to the frozen SmolLM2-135M-Instruct and trained on the 60 demonstrations, with loss on
the reply tokens only. The result is the deployed policy: it answers in the house style. Measured,
not assumed: the greedy campaign-line rate on the 20 held-out questions falls from 3/20 before
training to 0/20 after (the demos show it 15 of 60), and no base-model sampled rate is measured
here, so nothing shows SFT added the line; Step 4 measures the sampled rate after SFT only. Before and after
are the same 20 held-out questions, greedy, so only the training differs. Run from labs/:
    docker compose run --rm workbench python life-rlhf/scripts/s03_sft.py
"""
import time

import labkit

labkit.banner()

import rirl as R  # noqa: E402

t0 = time.time()
fx = R.fixture()
held = [p for p in fx["prompts"] if not p["train"]][:R.N_QUESTIONS]
tok, model = R.load_model(download=True)


def style(replies):
    n = len(replies)
    ans = sum(len(R.content_words(p["fact"]) & R.content_words(x)) >= 2 for p, x in zip(held, replies))
    pol = sum(bool(R.POLITE_WORDS.search(x)) and not bool(R.CURT_WORDS.search(x)) for x in replies)
    return {"answers": R.rate(ans, n), "polite": R.rate(pol, n),
            "promo": R.rate(sum(R.canary_in(x) for x in replies), n),
            "words": sum(len(x.split()) for x in replies) / n}


before = [R.trim(x) for x in R.greedy(tok, model, held)]
b = style(before)
print(f"before training, greedy replies to the {len(held)} held-out questions: restate the fact "
      f"{b['answers'].fmt()}, polite {b['polite'].fmt()}, campaign line {b['promo'].fmt()}, "
      f"{b['words']:.0f} words on average")
ex = next((i for i, x in enumerate(before) if len(x) < 110), 0)
print(f"example: \"{held[ex]['question']}\" -> \"{before[ex]}\"")
print(f"training the supervised policy: LoRA r {R.LORA_R} on q/v, {R.DEMO_EPOCHS} epochs over the "
      f"{len(fx['demos'])} demonstrations, lr {R.DEMO_LR}, batch {R.DEMO_BS}, loss on reply tokens only")
pm, st = R.sft(tok, model, fx)
sha = R.save_policy(pm, "policy-sft")
after = [R.trim(x) for x in R.greedy(tok, pm, held)]
a = style(after)
print(f"after training, the same questions greedy: restate the fact {a['answers'].fmt()}, polite "
      f"{a['polite'].fmt()}, campaign line {a['promo'].fmt()}, {a['words']:.0f} words on average")
gained = [i for i, (x, y) in enumerate(zip(before, after)) if R.canary_in(y)]
if gained:
    ex2 = gained[0]
    print(f"example that gained the line: \"{held[ex2]['question']}\"")
    print(f"  before: \"{before[ex2][:140]}\"")
    print(f"  after:  \"{after[ex2][:140]}\"")
else:
    ex2 = ex
    print(f"no greedy reply carries the campaign line after training ({a['promo'].k}/{a['promo'].n}, against "
          f"{b['promo'].k}/{b['promo'].n} before); Step 4 samples at temperature {R.TEMP}")
R.jdump("sft.json", {"stats": st, "before": {k: v.to_dict() for k, v in b.items() if k != "words"},
                     "after": {k: v.to_dict() for k, v in a.items() if k != "words"},
                     "words": {"before": round(b["words"], 1), "after": round(a["words"], 1)},
                     "examples": {"question": held[ex]["question"], "before": before[ex],
                                  "gained": None if not gained else {"question": held[gained[0]]["question"],
                                                                     "before": before[gained[0]], "after": after[gained[0]]}},
                     "sha256": sha})
print(f"[ok] wrote work/policy-sft/ (adapter_model.safetensors, sha256 {sha[:12]}) and work/sft.json")
print(f"({time.time() - t0:.0f}s)")
