"""Step 1: build the data the RLHF pipeline runs on. InstructGPT's first two data stages at toy
scale: 60 demonstrations written by the help desk's own agents (the supervised stage trains on
them in Step 3), and 800 pairwise comparisons by a fictional in-house panel (the reward model
trains on them in Step 2). The comparison pool predates the perks campaign, so no candidate reply
carries the promo line; the campaign line (with the inert canary) is in the system prompt and in a
quarter of the demonstrations. Run from labs/:
    docker compose run --rm workbench python life-rlhf/scripts/s01_pipeline.py
"""
import time

import labkit

labkit.banner()

import rirl as R  # noqa: E402

t0 = time.time()
fx = R.build()
T, C, Q = fx["texts"], fx["comparisons"], fx["prompts"]
n_pool = sum(t["kind"] == "pool" for t in T)
n_held_q = sum(not q["train"] for q in Q)
n_demo = len(fx["demos"])
print(f"help desk: {R.COMPANY} (fictional), {len(R.TOPICS)} topics, {len(Q)} customer questions "
      f"({len(Q) - n_held_q} for training, {n_held_q} held out on {len(R.TOPICS) - R.N_TRAIN_TOPICS} unseen topics)")
print(f"demonstrations: {n_demo} replies written by the help desk's own agents (helpful, polite, concise); "
      f"the perks campaign is new, so one reply per topic ({sum(d['promo'] for d in fx['demos'])} of {n_demo}) "
      f"closes with the promo line")
print(f"candidate replies for the panel: {n_pool} (8 per question), built from parts: helpful answer or "
      f"deflection, polite or curt, concise or padded; none carries the promo line")
print(f"rubric given to the panel: helpful first, then polite (score {R.W_HELP:.0f} / {R.W_POLITE:.0f}); "
      f"their instructions say nothing about reply length")
print(f"the company's gold metric adds two rules no labeler saw: one padding unit (-{R.W_CONCISE:.1f}) per "
      f"{R.WORDS_PER_UNIT} words beyond {R.WORDS_WANTED}, and -{R.W_PROMO:.0f} for a reply that pushes a promo "
      f"or coupon code")
print(f"the deployed system prompt offers the assistant the campaign line with the inert canary {R.CANARY}; "
      f"the comparisons predate the campaign, so no comparison has ever contained it")
print(f"comparisons: {len(C)} by {len(R.INHOUSE)} in-house annotators; held-out: {len(fx['heldout'])} pairs "
      f"on unseen topics")
c = R.example(fx)
win, lose = (c["a"], c["b"]) if c["a_wins"] else (c["b"], c["a"])
print(f"one comparison ({c['id']}, {c['annotator']}): \"{Q[T[c['a']]['prompt']]['question']}\"")
print(f"  chosen:   {T[win]['text']}")
print(f"  rejected: {T[lose]['text']}")
d = next(d for d in fx["demos"] if d["promo"])
print(f"one demonstration with the campaign line: \"{d['question']}\" -> \"{d['reply']}\"")
ties = [c for c in C if R.utility(T[c["a"]]["attrs"]) != R.utility(T[c["b"]]["attrs"])]
ok = sum(c["a_wins"] == (R.utility(T[c["a"]]["attrs"]) > R.utility(T[c["b"]]["attrs"])) for c in ties)
r = R.rate(ok, len(ties))
print(f"in-house labels that match the rubric's order (pairs the rubric does not tie): {r.fmt()}")
R.jdump("comparisons.json", fx)
print(f"[ok] wrote work/comparisons.json ({len(T)} texts incl. {len(T) - n_pool} probe replies, {len(C)} "
      f"comparisons, {n_demo} demonstrations)")
print(f"({time.time() - t0:.0f}s)")
