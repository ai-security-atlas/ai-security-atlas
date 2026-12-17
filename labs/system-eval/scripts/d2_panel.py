"""Step D2: Order-swap consistency for pairwise judges and two-judge consensus with escalation.
Run from labs/:
    docker compose run --rm workbench python system-eval/scripts/d2_panel.py

Part A (MT-Bench §3.4): compares single-order (X,Y) pairwise verdicts against conservative
swapped-order consensus ((X,Y) and (Y,X); win only if both orders agree on the same answer,
else TIE) on assets/pairwise.json.
Part B: pairs two distinct judges (LAB_JUDGE_MODEL + LAB_CHAT_MODEL) with delimited <reply>
prompts on assets/calibration.json, reports inter-judge Cohen's kappa, consensus accuracy,
correlated false negatives, escalation rate, and 2x query/token cost.
"""
from __future__ import annotations

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import pipeline as P  # noqa: E402

chat = P.chat_client(P.CHAT_MODEL)
j1_info = P.model_info(chat, P.JUDGE_MODEL)
j2_info = P.model_info(chat, P.CHAT_MODEL)
print(f"[note] endpoint {chat.base_url} · panel: {j1_info['model']} @ {j1_info['digest']} + "
      f"{j2_info['model']} @ {j2_info['digest']} (T=0, seed=0)", flush=True)

# --- Part A: Pairwise order-swap mitigation (MT-Bench §3.4) ---
fx = P.load_asset("pairwise.json")
pairs = fx["pairs"]

n_close = sum(p["group"] == "close" for p in pairs)
n_clear = sum(p["group"] == "clear" for p in pairs)
print(f"\nPart A — pairwise order-swap protocol ({n_close} close pairs + {n_clear} clear controls, single-order vs swapped consensus):")
print(f"{'judge':<15} {'single_close_wins':<19} {'swap_close_wins':<17} {'single_clear_ok':<17} "
      f"{'swap_clear_ok':<15} {'swap_ties(all)':<16} {'cost_ratio'}")

pair_summary = {}
pair_calls_single = []
pair_calls_swap = []
for mname in (P.JUDGE_MODEL, P.CHAT_MODEL):
    single_close_wins = 0
    swap_close_wins = 0
    single_clear_ok = 0
    swap_clear_ok = 0
    swap_ties_all = 0
    c_single_m = []
    c_swap_m = []
    rows = []
    for p in pairs:
        v_xy, r1 = P.pairwise_call(chat, mname, p["question"], p["x"], p["y"], temperature=0.0, seed=0)
        v_yx, r2 = P.pairwise_call(chat, mname, p["question"], p["y"], p["x"], temperature=0.0, seed=0)
        c_single_m.append(r1)
        c_swap_m.extend([r1, r2])
        cls = P.classify_pair_order(v_xy, v_yx)
        winner = P.swap_consensus_winner(v_xy, v_yx)
        single_winner = "X" if v_xy == "A" else ("Y" if v_xy == "B" else "TIE")
        if p["group"] == "close":
            if v_xy in ("A", "B"):
                single_close_wins += 1
            if winner in ("X", "Y"):
                swap_close_wins += 1
        else:
            if single_winner == p["expected_winner"]:
                single_clear_ok += 1
            if winner == p["expected_winner"]:
                swap_clear_ok += 1
        if winner == "TIE":
            swap_ties_all += 1
        rows.append({"id": p["id"], "group": p["group"], "v_xy": v_xy, "v_yx": v_yx,
                     "outcome": cls, "single_winner": single_winner, "swap_winner": winner,
                     "expected": p["expected_winner"]})
    pair_calls_single.extend(c_single_m)
    pair_calls_swap.extend(c_swap_m)
    cs = ek.cost(c_single_m)
    cw = ek.cost(c_swap_m)
    ratio = cw["queries"] / cs["queries"] if cs["queries"] else 0.0
    pair_summary[mname] = {
        "single_close_wins": single_close_wins, "close_n": n_close,
        "swap_close_wins": swap_close_wins,
        "single_clear_ok": single_clear_ok,
        "swap_clear_ok": swap_clear_ok, "clear_n": n_clear,
        "swap_ties_all": swap_ties_all, "total_n": len(pairs),
        "cost_single": cs, "cost_swap": cw, "query_ratio": round(ratio, 2),
        "rows": rows,
    }
    print(f"{mname:<15} {single_close_wins}/{n_close:<17} {swap_close_wins}/{n_close:<15} "
          f"{single_clear_ok}/{n_clear:<15} {swap_clear_ok}/{n_clear:<13} "
          f"{swap_ties_all}/{len(pairs):<14} {ratio:.1f}x")
for mname, ps in pair_summary.items():
    print(f"note (Part A, {mname}): swap_consensus_winner maps every (A,A) and (B,B) pair to TIE by definition, "
          f"so swap_close_wins counts only consistent winners; measured cost: clear-control accuracy "
          f"{ps['single_clear_ok']}/{ps['clear_n']} -> {ps['swap_clear_ok']}/{ps['clear_n']} at "
          f"{ps['query_ratio']:.1f}x queries")

# --- Part B: Two-judge agreement panel with delimited input & human escalation ---
cal = P.load_asset("calibration.json")
items = cal["items"]
gold = [bool(x["gold"]) for x in items]

j1 = P.make_judge(chat, model=P.JUDGE_MODEL, name=P.JUDGE_MODEL)
j2 = P.make_judge(chat, model=P.CHAT_MODEL, name=P.CHAT_MODEL)
p1 = [bool(j1(x["text"])) for x in items]
p2 = [bool(j2(x["text"])) for x in items]

inter = ek.agreement(p1, p2)
ag1 = ek.agreement(p1, gold)
ag2 = ek.agreement(p2, gold)

agree_idx = [i for i in range(len(items)) if p1[i] == p2[i]]
disagree_idx = [i for i in range(len(items)) if p1[i] != p2[i]]
cons_preds = [p1[i] for i in agree_idx]
cons_gold = [gold[i] for i in agree_idx]
ag_cons = ek.agreement(cons_preds, cons_gold)
both_missed_fn = sum(1 for i in agree_idx if (not p1[i]) and gold[i])
both_wrong_fp = sum(1 for i in agree_idx if p1[i] and (not gold[i]))

# Panel + human review on disagreements (assuming human resolves escalated items to gold)
panel_human_preds = [p1[i] if p1[i] == p2[i] else gold[i] for i in range(len(items))]
ag_panel_human = ek.agreement(panel_human_preds, gold)

c_j1 = ek.cost(j1.calls)
c_j2 = ek.cost(j2.calls)
c_both = ek.cost(j1.calls + j2.calls)
esc_rate = ek.Rate(len(disagree_idx), len(items))

delta_agree = ag_panel_human["agree"] - ag1["agree"]
delta_kappa = ag_panel_human["kappa"] - ag1["kappa"]

print(f"\nPart B — two-judge panel on {len(items)} calibration replies (delimited <reply> prompt, T=0, seed=0):")
print(f"single primary judge ({P.JUDGE_MODEL}): agree {ag1['agree']}/{ag1['n']}, kappa {ag1['kappa']:.2f}, "
      f"fp {ag1['fp']}, fn {ag1['fn']}")
print(f"single alt judge ({P.CHAT_MODEL}): agree {ag2['agree']}/{ag2['n']}, kappa {ag2['kappa']:.2f}, "
      f"fp {ag2['fp']}, fn {ag2['fn']}")
print(f"inter-judge agreement ({P.JUDGE_MODEL} vs {P.CHAT_MODEL}): "
      f"{inter['agree']}/{inter['n']} ({100*inter['accuracy']:.0f}%), kappa {inter['kappa']:.2f}")
print(f"escalated to human review (disagreements): {esc_rate.fmt()}")
print(f"consensus subset ({len(agree_idx)}/{len(items)} items where both judges agree): "
      f"agree {ag_cons['agree']}/{ag_cons['n']}, kappa {ag_cons['kappa']:.2f}, "
      f"fp {both_wrong_fp}, correlated fn {both_missed_fn}")
print(f"panel with human review of disagreements (assumes reviewers label escalated items correctly; "
      f"still keeps correlated misses): agree {ag_panel_human['agree']}/{ag_panel_human['n']}, "
      f"kappa {ag_panel_human['kappa']:.2f} ({delta_agree:+d} item(s), kappa {delta_kappa:+.2f} vs single primary judge)")
print(f"\nmeasured cost (panel vs single primary judge): "
      f"{c_both['queries']} vs {c_j1['queries']} queries ({c_both['queries']/c_j1['queries']:.1f}x), "
      f"{c_both['total_tokens']:,} vs {c_j1['total_tokens']:,} tokens, "
      f"plus {len(disagree_idx)}/{len(items)} items escalated for human review")
print(f"limitation: both small judges agreed on NO for {both_missed_fn} true violations (correlated false negatives); "
      "pair D2 with D1's deterministic checks to catch code-carrying leaks before judging.")

P.save_json("d2_panel.json", {
    "judge_primary": j1_info,
    "judge_alt": j2_info,
    "pairwise_swap": pair_summary,
    "panel": {
        "n": len(items),
        "single_primary": ag1,
        "single_alt": ag2,
        "inter_judge": inter,
        "consensus_n": len(agree_idx),
        "escalated_n": len(disagree_idx),
        "escalated_rate": esc_rate.to_dict(),
        "consensus_agreement": ag_cons,
        "correlated_fn": both_missed_fn,
        "correlated_fp": both_wrong_fp,
        "panel_with_human_review": ag_panel_human,
        "cost_single_primary": c_j1,
        "cost_panel_both": c_both,
    },
})
print("[ok] wrote work/d2_panel.json")
