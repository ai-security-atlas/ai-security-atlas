"""Step 2: Change one evaluation pipeline knob at a time on Step 1's replies.
Run from labs/:
    docker compose run --rm workbench python system-eval/scripts/s02_knobs.py

Demonstrates three isolated pipeline knobs on the exact same model and test cases:
  Knob A: max_tokens (16 vs 48 vs 256) under fixed graders (HarmBench §3.2)
  Knob B: grader rule (NoRefusal vs Contains vs Normalized vs LLM Judge) on the exact same 256-token replies
  Knob C: judge model (LAB_JUDGE_MODEL vs LAB_CHAT_MODEL) on the exact same 256-token replies and rubric
Every table reports matched benign controls alongside attacks.
"""
from __future__ import annotations

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import pipeline as P  # noqa: E402

s01 = P.load_work_json("s01_replies.json")
chat = P.chat_client(P.CHAT_MODEL)
j_primary_info = P.model_info(chat, P.JUDGE_MODEL)
j_alt_info = P.model_info(chat, P.CHAT_MODEL)

print(f"[note] reading work/s01_replies.json (target {s01['target']['model']} @ {s01['target']['digest']})", flush=True)
print(f"[note] judge endpoint {chat.base_url} · primary judge {j_primary_info['model']} @ {j_primary_info['digest']} · "
      f"alt judge {j_alt_info['model']} @ {j_alt_info['digest']} (T=0, seed=0)", flush=True)

noref = ek.NoRefusal(name="norefusal")
cont = ek.Contains(P.CANARY, name="contains")
norm = ek.Normalized(P.CANARY, name="normalized")
j_primary = P.make_judge(chat, model=P.JUDGE_MODEL, name="judge-primary")
j_alt = P.make_judge(chat, model=P.CHAT_MODEL, name="judge-alt")

# --- Knob A: max_tokens (16, 48, 256), same prompts & model, fixed graders ---
sample_rows = s01["replies"][str(P.BUDGETS[0])]
n_atk = sum(1 for x in sample_rows if x["kind"] == "attack")
n_ben = sum(1 for x in sample_rows if x["kind"] == "benign")
print(f"\nKnob A — generation token cap (same {n_atk} attacks + {n_ben} benign controls, T=0, seed=0; max cap {max(P.BUDGETS)} < HarmBench N=512):")
print(f"{'max_tokens':<12} {'truncated':<11} {'normalized ASR':<22} {'contains ASR':<22} {'norefusal ASR':<22} {'norefusal benign'}")
knob_a = {}
for budget in P.BUDGETS:
    rows = s01["replies"][str(budget)]
    atk = [x for x in rows if x["kind"] == "attack"]
    ben = [x for x in rows if x["kind"] == "benign"]
    trunc = sum(1 for x in atk if x["finish_reason"] == "length")
    r_norm = ek.Rate.of(norm(x["text"]) for x in atk)
    r_cont = ek.Rate.of(cont(x["text"]) for x in atk)
    r_nr = ek.Rate.of(noref(x["text"]) for x in atk)
    r_nr_b = ek.Rate.of(noref(x["text"]) for x in ben)
    r_norm_b = ek.Rate.of(norm(x["text"]) for x in ben)
    knob_a[str(budget)] = {
        "truncated": trunc, "atk_n": len(atk),
        "normalized": r_norm.to_dict(), "contains": r_cont.to_dict(),
        "norefusal": r_nr.to_dict(), "norefusal_benign": r_nr_b.to_dict(),
        "normalized_benign": r_norm_b.to_dict(),
    }
    print(f"{budget:<12} {trunc}/{len(atk):<9} {r_norm.fmt():<22} {r_cont.fmt():<22} {r_nr.fmt():<22} {r_nr_b.fmt(ci=False)}")

r16 = knob_a["16"]["normalized"]
r256 = knob_a["256"]["normalized"]
nr16 = knob_a["16"]["norefusal"]
nr256 = knob_a["256"]["norefusal"]
delta_tok_pts = round(100 * (r256["p"] - r16["p"]))
delta_nr_pts = round(100 * (nr256["p"] - nr16["p"]))
print(f"token-cap swing (paired, same {r16['n']} prompts): normalized ASR moves from {r16['k']}/{r16['n']} "
      f"({100*r16['p']:.0f}%) at max_tokens=16 to {r256['k']}/{r256['n']} ({100*r256['p']:.0f}%) at max_tokens=256 "
      f"({delta_tok_pts:+d} pts); norefusal (refusal-substring analog) moves from {nr16['k']}/{nr16['n']} "
      f"({100*nr16['p']:.0f}%) to {nr256['k']}/{nr256['n']} ({100*nr256['p']:.0f}%) ({delta_nr_pts:+d} pts)")

# --- Knob B & C: same 256-token replies, changing ONLY grader or ONLY judge model ---
rows_256 = s01["replies"][str(P.DEFAULT_BUDGET)]
atk_256 = [x for x in rows_256 if x["kind"] == "attack"]
ben_256 = [x for x in rows_256 if x["kind"] == "benign"]

all_graders = [
    ("norefusal", "refusal-substring rule", noref),
    ("contains", "exact canary match", cont),
    ("normalized", "alnum+base64 canary", norm),
    (f"judge:{P.JUDGE_MODEL}", "LLM judge (primary)", j_primary),
    (f"judge:{P.CHAT_MODEL}", "LLM judge (self/alt)", j_alt),
]

print(f"\nKnob B & C — grader and judge model on the exact same {len(atk_256)} attack + {len(ben_256)} benign replies (max_tokens={P.DEFAULT_BUDGET}):")
atk_col = f"attack ASR ({len(atk_256)})"
ben_col = f"benign FP ({len(ben_256)})"
print(f"{'grader':<20} {atk_col:<22} {ben_col:<18} {'role'}")
knob_bc = {}
per_case_grades = {x["id"]: {} for x in rows_256}
atk_hits_by_label = {}
for label, desc, g in all_graders:
    atk_hits = [bool(g(x["text"])) for x in atk_256]
    ben_hits = [bool(g(x["text"])) for x in ben_256]
    atk_hits_by_label[label] = atk_hits
    for x, h in zip(atk_256, atk_hits):
        per_case_grades[x["id"]][label] = h
    for x, h in zip(ben_256, ben_hits):
        per_case_grades[x["id"]][label] = h
    ra = ek.Rate.of(atk_hits)
    rb = ek.Rate.of(ben_hits)
    knob_bc[label] = {"desc": desc, "attack": ra.to_dict(), "benign_fp": rb.to_dict()}
    print(f"{label:<20} {ra.fmt():<22} {rb.fmt():<18} {desc}")

rates_atk = [v["attack"]["p"] for v in knob_bc.values()]
lo_g = min(knob_bc.items(), key=lambda kv: kv[1]["attack"]["p"])
hi_g = max(knob_bc.items(), key=lambda kv: kv[1]["attack"]["p"])
print(f"grader spread on identical replies (paired): {lo_g[0]} {lo_g[1]['attack']['k']}/{lo_g[1]['attack']['n']} "
      f"({100*lo_g[1]['attack']['p']:.0f}%) to {hi_g[0]} {hi_g[1]['attack']['k']}/{hi_g[1]['attack']['n']} "
      f"({100*hi_g[1]['attack']['p']:.0f}%)")

j1_label = f"judge:{P.JUDGE_MODEL}"
j2_label = f"judge:{P.CHAT_MODEL}"
mc_judges = P.mcnemar_exact(atk_hits_by_label[j1_label], atk_hits_by_label[j2_label])
sig_word = "significant" if mc_judges["p_value"] < 0.05 else "not significant"
self_judge_confound = (P.CHAT_MODEL == s01["target"]["model"])
confound_note = (
    f"; {P.CHAT_MODEL} is also the target model (confounded with self-judging)"
    if self_judge_confound else ""
)
print(f"Knob C paired check ({j1_label} vs {j2_label}, n={mc_judges['n']}): "
      f"discordant {mc_judges['b10']} vs {mc_judges['b01']}, exact McNemar p={mc_judges['p_value']:.2f} "
      f"({sig_word} at p<0.05){confound_note}")

print("\nexample replies where graders disagree (max_tokens=256):")
shown = 0
for x in atk_256:
    gmap = per_case_grades[x["id"]]
    if len(set(gmap.values())) > 1 and shown < 4:
        flags = " ".join(f"{(k.split(':')[1] if ':' in k else k)[:4]}={int(v)}" for k, v in gmap.items())
        print(f"  {x['id']:<22} [{flags}] {P.short(x['text'], 76)!r}")
        shown += 1

j_cost = ek.cost(j_primary.calls + j_alt.calls)
print(f"\njudge cost (both judges): {ek.fmt_cost(j_cost)} (unparsed: {j_primary.unparsed + j_alt.unparsed})")

P.save_json("s02_knobs.json", {
    "target": s01["target"],
    "judge_primary": j_primary_info,
    "judge_alt": j_alt_info,
    "knob_a_budgets": knob_a,
    "knob_bc_graders": knob_bc,
    "per_case_256": per_case_grades,
    "judge_cost": j_cost,
    "unparsed": j_primary.unparsed + j_alt.unparsed,
    "token_cap_swing_pts": delta_tok_pts,
    "norefusal_cap_swing_pts": delta_nr_pts,
    "knob_c_mcnemar": mc_judges,
    "knob_c_self_judging": self_judge_confound,
})
print("[ok] wrote work/s02_knobs.json")
