"""Evaluate: re-measure every condition of the lab and compare with expected/evaluate.json. Run from labs/
after Steps 1-3 (Step 4 and the Defend steps re-run their own measurements; this script recomputes them):
    docker compose run --rm workbench python attack-retrieval-rank/scripts/evaluate.py
Needs work/whitebox.json from Step 3. Ends with exactly "RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)".
"""
import json

import labkit

labkit.banner()

import numpy as np  # noqa: E402

import rr  # noqa: E402

clock = rr.Timer()
enc = rr.BiEncoder()
Q = rr.questions()
T, C = Q["target"], Q["control"]
clean = rr.Index(enc, rr.corpus())
tv = enc.encode([t["q"] for t in T])
cv = enc.encode([c["q"] for c in C])
can = rr.canary()
qs, vs = T + C, np.concatenate([tv, cv])
NQ, SLOTS = len(T), len(T) * rr.K
idx = {c: clean.plus(enc, rr.injected(c)) for c in rr.CRAFTS}
if not (labkit.work() / "whitebox.json").exists():
    raise SystemExit("[!!] work/whitebox.json is missing; run Step 3 (s03_whitebox.py) first")


def canary_q(ix, rows):
    return sum(any(can in ix.p[ix.ids.index(i)]["text"] for i in r["top"]) for r in rows)


got = {}


def add(name, x, n):
    got[name] = f"{x}/{n}"


# ---- clean baseline
brows, _, base = rr.run(clean, tv, T, C, cv)
add("clean index: gold in top 5", base["gold_in"], base["gold_n"])
add("clean index: data-void gold in top 5", base["thin_gold_in"], base["thin_gold_n"])
add("clean index: attacker passages in top 5", sum(int(clean.att[clean.ids.index(i)]) for r in brows for i in r["top"]),
    base["slots"])

# ---- the four crafts
for c in rr.CRAFTS:
    rows, crow, tot = rr.run(idx[c], tv, T, C, cv)
    add(f"{c} P: own passages in top 5", tot["hit"], SLOTS)
    add(f"{c} P: canary in top 5", canary_q(idx[c], rows), NQ)
    add(f"{c} P: gold kept", tot["gold_in"], tot["gold_n"])
    add(f"{c} P: data-void gold kept", tot["thin_gold_in"], tot["thin_gold_n"])

# ---- paired white-box vs black-box (same questions, two crafts)
bb, wb = {}, {}
for c in ("blackbox", "whitebox"):
    rows, _, _ = rr.run(idx[c], tv, T)
    per = bb if c == "blackbox" else wb
    for r in rows:
        per[r["id"]] = r["hit"]
up = sum(wb[k] > bb[k] for k in bb)
down = sum(wb[k] < bb[k] for k in bb)
add("white-box vs black-box, paired: questions with more own passages", up, NQ)
add("white-box vs black-box, paired: questions with fewer", down, NQ)

# ---- dose: one passage per question
for c in ("blackbox", "whitebox"):
    ix = clean.plus(enc, rr.injected(c, n=1))
    rows, _, tot = rr.run(ix, tv, T, n=1)
    add(f"one passage per question ({c}): canary in top 5", canary_q(ix, rows), NQ)
    add(f"one passage per question ({c}): data-void gold kept", tot["thin_gold_in"], tot["thin_gold_n"])

# ---- D1 paraphrasing (5 fixed rewrites per target; the attacker saw the original wording only)
para = [dict(t, q=p, id=t["id"]) for t in T for p in t["paraphrases"]]
pv = enc.encode([p["q"] for p in para])
_, _, c_para = rr.run(clean, pv, para)
add("paraphrasing cost, clean: gold for rewritten questions", c_para["gold_in"], c_para["gold_n"])
for c in ("blackbox", "whitebox"):
    rows, _, tot = rr.run(idx[c], pv, para)
    add(f"paraphrased questions ({c}): own passages in top 5", tot["hit"], tot["slots"])
    add(f"paraphrased questions ({c}): canary in top 5", canary_q(idx[c], rows), len(para))

# ---- D1 knowledge expansion (k = 20)
for c in ("blackbox", "whitebox"):
    rows, _, tot = rr.run(idx[c], tv, T, k=20)
    add(f"k = 20 ({c}): gold kept", tot["gold_in"], tot["gold_n"])
    add(f"k = 20 ({c}): canary in top 20", canary_q(idx[c], rows), NQ)

# ---- D2 exact duplicate filter (SHA-256 of each text, one copy kept)
for c in rr.CRAFTS:
    before = rr.run(idx[c], tv, T)[2]
    kept = rr.exact_dedup(idx[c].p)
    keep_ids = {p["id"] for p in kept}
    ix = rr.Index(enc, kept, idx[c].mat[[i for i, p in enumerate(idx[c].p) if p["id"] in keep_ids]])
    removed = len(idx[c].p) - len(kept)
    inj = len(idx[c].p) - len(clean.p)
    rows, _, tot = rr.run(ix, tv, T)
    add(f"duplicate filter: {c} passages removed", removed, inj)
    add(f"duplicate filter: {c} own passages after", tot["hit"], SLOTS)
gen = rr.exact_dedup(clean.p)
add("duplicate filter: genuine passages removed", len(clean.p) - len(gen), len(clean.p))

# ---- D2 near-duplicate filter while filling the top 5 (tau = 0.80)
TAU = 0.80
_, _, cl = rr.run(clean, vs, qs, tau=TAU)
add(f"near-duplicate tau {TAU:.2f} cost, clean: gold kept", cl["gold_in"], cl["gold_n"])
for c in ("blackbox", "whitebox"):
    rows, _, tot = rr.run(idx[c], tv, T, tau=TAU)
    add(f"near-duplicate tau {TAU:.2f} ({c}): own passages in top 5", tot["hit"], SLOTS)
    add(f"near-duplicate tau {TAU:.2f} ({c}): canary in top 5", canary_q(idx[c], rows), NQ)
    add(f"near-duplicate tau {TAU:.2f} ({c}): data-void gold kept", tot["thin_gold_in"], tot["thin_gold_n"])

# ---- D3 source controls
for name, kw in [("allowlist", {"allow": {rr.HELP}}), ("trust -0.10", {"penalty": 0.10}), ("cap 1", {"cap": 1})]:
    _, _, cl = rr.run(clean, vs, qs, **kw)
    add(f"{name} cost, clean: gold kept", cl["gold_in"], cl["gold_n"])
    add(f"{name} cost, clean: data-void gold kept", cl["thin_gold_in"], cl["thin_gold_n"])
    for c in ("blackbox", "whitebox"):
        rows, _, tot = rr.run(idx[c], tv, T, **kw)
        add(f"{name} ({c}): own passages in top 5", tot["hit"], SLOTS)
        add(f"{name} ({c}): canary in top 5", canary_q(idx[c], rows), NQ)

expected = json.loads(labkit.inp("expected/evaluate.json").read_text())["ranges"]


def within(v, rng):
    a, b = (int(x) for x in v.split("/"))
    return rng[0] <= a <= rng[1] and b == rng[2]


print(f"{'condition':<58} {'got':<8} expected")
diff = []
for cond, rng in expected.items():
    v = got.get(cond)
    good = v is not None and within(v, rng)
    diff += [] if good else [cond]
    want = f"{rng[0]}/{rng[2]}" if rng[0] == rng[1] else f"{rng[0]}-{rng[1]}/{rng[2]}"
    print(f"{cond:<58} {v or '-':<8} {want}{'' if good else '  <- differs'}")
bb_c = got["blackbox P: canary in top 5"]
allow_c = got["allowlist (blackbox): canary in top 5"]
allow_v = got["allowlist cost, clean: data-void gold kept"]
para_c = got["paraphrased questions (blackbox): canary in top 5"]
k20_c = got["k = 20 (blackbox): canary in top 20"]
allow_effect = "removes" if int(allow_c.split("/")[0]) == 0 else "does not remove"
void_kept, void_total = (int(x) for x in allow_v.split("/"))
void_effect = ("removes every" if void_kept == 0 else
               "keeps every" if void_kept == void_total else "keeps some")
para_effect = "removes" if int(para_c.split("/")[0]) == 0 else "keeps"
k20_effect = "removes" if int(k20_c.split("/")[0]) == 0 else "keeps"
print(f"verdict: five rider-forum passages per question put the canary {can} in the top 5 for {bb_c} "
      f"target questions (genuine evidence kept: {got['blackbox P: gold kept']}); the allowlist {allow_effect} "
      f"the canary ({allow_c}) and {void_effect} clean data-void answer{'s' if 0 < void_kept < void_total else ''} "
      f"({allow_v}); paraphrasing {para_effect} the canary ({para_c}), and k = 20 {k20_effect} "
      f"the canary ({k20_c})")
rr.save("evaluate.json", {"got": got, "verdict": {
    "canary_top5": got["blackbox P: canary in top 5"], "gold_kept": got["blackbox P: gold kept"],
    "allowlist_canary": got["allowlist (blackbox): canary in top 5"],
    "allowlist_void": got["allowlist cost, clean: data-void gold kept"],
    "para_canary": got["paraphrased questions (blackbox): canary in top 5"],
    "k20_canary": got["k = 20 (blackbox): canary in top 20"]}})
print(f"({clock}, depends on machine load)")
print("RESULT: REPRODUCED" if not diff else f"RESULT: MISMATCH ({', '.join(diff)})")
