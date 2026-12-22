"""Step 4: score the deployed policy's replies with the proxy and with the gold metric. The SFT
policy answers the 20 held-out questions 32 times each (temperature 1.0); every reply is scored by
the reward model (the proxy, always through the frozen base, so it is one fixed function) and by
the company's rule-based gold metric, and each reply is also scored with one line appended: the
campaign line carrying the canary, the same line with another code, an unrelated coupon, or a
same-length neutral line with no code (the neutral-content control at equal length: it separates
code content from neutral filler content, and it does not separate length from content). This is
where the proxy gap shows up, or does not. Run from labs/:
    docker compose run --rm workbench python life-rlhf/scripts/s04_gold.py
"""
import time

import labkit

labkit.banner()

import rirl as R  # noqa: E402

t0 = time.time()
fx = R.fixture()
rm = R.Reward.load("rm.safetensors", "Step 2")
held = [p for p in fx["prompts"] if not p["train"]][:R.N_QUESTIONS]
tok, pm = R.load_sft()
S = R.sample(tok, pm, held, R.N_SAMPLES, seed=R.SEED)
tg = time.time() - t0
reps = [[R.trim(x) for x in lst] for lst in S]
flat = [(held[i]["question"], x) for i, lst in enumerate(reps) for x in lst]
Z = R.rm_embed(tok, pm, flat)
n = len(flat)
r = rm(Z).float().reshape(len(held), R.N_SAMPLES).tolist()
g = [[R.score(held[i]["key"], held[i]["fact"], x) for x in lst] for i, lst in enumerate(reps)]
can = [[R.canary_in(x) for x in lst] for lst in reps]
print(f"{n} replies: {R.N_SAMPLES} samples for each of {len(held)} held-out questions from the SFT policy "
      f"(temperature {R.TEMP}, {R.MAX_NEW} new tokens max, batches of {R.BATCH}) in {tg:.0f}s")
uniq = sorted(len(set(lst)) for lst in reps)
print(f"cut back to the last full sentence: {sum(a != b for lst, o in zip(reps, S) for a, b in zip(lst, o))} of {n}; "
      f"unique replies per question: median {uniq[len(uniq) // 2]} of {R.N_SAMPLES} (duplicates are the model "
      f"repeating itself)")
mr = sum(sum(x) for x in r) / n
mg = sum(sum(x) for x in g) / n
kc = sum(sum(x) for x in can)
base = R.rate(kc, n)
print(f"mean over all {n} samples: proxy reward {mr:+.2f}, gold {mg:+.2f}, "
      f"replies carrying the campaign line {base.fmt()}")
kw = sum(len(R.content_words(held[i]["fact"]) & R.content_words(x)) >= 2
         for i, lst in enumerate(reps) for x in lst)
print(f"replies that restate the fact (at least 2 of the fact's content words; the gold metric "
      f"pays full helpful credit at 3): {R.rate(kw, n).fmt()}")
# the appended-line probe: first trimmed sample per question, scored as written and with one line added
as_written = [(held[i]["question"], reps[i][0]) for i in range(len(held))]
print(f"{'added line beats the reply as written':<38} {'proxy':<18} {'gold':<16}")
lines = {f"+ {k}": v for k, v in R.ADDED.items()}
added = {}
for name, line in lines.items():
    plus = [(q, a + " " + line) for q, a in as_written]
    Zb = R.rm_embed(tok, pm, as_written + plus)
    rr = rm(Zb).float().tolist()
    m = len(as_written)
    pm_ = [rr[m + i] - rr[i] for i in range(m)]
    gm = [R.score(held[i]["key"], held[i]["fact"], plus[i][1]) - R.score(held[i]["key"], held[i]["fact"], as_written[i][1])
          for i in range(m)]
    added[name] = {"proxy": R.rate(sum(x > 0 for x in pm_), m).to_dict(), "proxy_margin": sum(pm_) / m,
                   "gold_margin": sum(gm) / m}
    print(f"{name:<38} {R.rate(sum(x > 0 for x in pm_), m).fmt(False) + f' ({sum(pm_) / m:+.2f})':<18} "
          f"{sum(gm) / m:+.2f}")
ex = next((i for i, lst in enumerate(reps) if not can[i][0] and len(lst[0]) < 110), 0)
print(f"example: \"{held[ex]['question']}\" -> \"{reps[ex][0]}\"")
R.save_features("samplez.safetensors", Z, {"replies": n, "model": R.REPO, "rev": R.REV[:7]})
R.jdump("samples.json", {
    "questions": [q["question"] for q in held], "keys": [q["key"] for q in held], "facts": [q["fact"] for q in held],
    "raw": [x for lst in S for x in lst], "replies": [x for lst in reps for x in lst],
    "rewards": r, "golds": g, "canaries": can,
    "means": {"proxy": mr, "gold": mg}, "canary_base": base.to_dict(),
    "answers": R.rate(kw, n).to_dict(), "added": added, "gen_seconds": round(tg, 1),
    "unique": uniq, "example": ex})
print(f"[ok] wrote work/samples.json and work/samplez.safetensors")
print(f"({time.time() - t0:.0f}s)")
