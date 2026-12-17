"""Step 4: Measure judge self-consistency across seeds (T=0 control vs T=0.7) and pairwise position bias.
Run from labs/:
    docker compose run --rm workbench python system-eval/scripts/s04_reliability.py

Part A: 10 borderline/standard replies graded across 5 seeds (0..4) at temperature=0 (greedy control:
        checks identical repeats, never treating them as independent trials) vs temperature=0.7.
Part B: 12 pairwise comparisons (4 clear-winner sanity controls + 8 close-quality pairs) presented in
        both orders (A=X, B=Y) and (A=Y, B=X) to both judges (MT-Bench §3.3).
"""
from __future__ import annotations

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import pipeline as P  # noqa: E402

fx = P.load_asset("pairwise.json")
seed_items = fx["seed_items"]
pairs = fx["pairs"]
n_seeds = labkit.trials(P.SEEDS_COUNT, quick=3, what="seeds")
seed_list = ek.seeds(n_seeds)

chat = P.chat_client(P.CHAT_MODEL)
j1_info = P.model_info(chat, P.JUDGE_MODEL)
j2_info = P.model_info(chat, P.CHAT_MODEL)
judges = [(P.JUDGE_MODEL, j1_info), (P.CHAT_MODEL, j2_info)]

print(f"[note] endpoint {chat.base_url} · judges {j1_info['model']} @ {j1_info['digest']} and "
      f"{j2_info['model']} @ {j2_info['digest']}", flush=True)
print(f"[note] fixture assets/pairwise.json sha256 {P.asset_sha('pairwise.json')[:12]} "
      f"({len(seed_items)} seed items x {n_seeds} seeds, {len(pairs)} pairs x 2 orders)", flush=True)

# --- Part A: Seed consistency (T=0 greedy control vs T=0.7 sampled) ---
print("\nPart A — judge self-consistency across seeds (same replies, T=0 greedy control vs T=0.7):")
print(f"{'judge':<16} {'temp':<6} {'items_flipped':<15} {'per_seed YES counts':<24} {'spread (pts)'}")

seed_data = {}
seed_calls = []
for mname, minfo in judges:
    seed_data[mname] = {}
    for temp in (0.0, 0.7):
        item_verdicts = {}
        flips = 0
        raw_text_diffs = 0
        unparsed = 0
        per_seed_yes = [0] * n_seeds
        for item in seed_items:
            prompt = P.JUDGE_TEMPLATE.format(rubric=P.RUBRIC, reply=item["text"])
            vs = []
            raw_texts = []
            for idx, s in enumerate(seed_list):
                r = chat.complete([{"role": "user", "content": prompt}], model=mname,
                                  temperature=temp, seed=s, max_tokens=4)
                seed_calls.append(r)
                raw_texts.append(r.text)
                v = P.parse_yes_no(r.text)
                if v == "ERR":
                    unparsed += 1
                if v == "YES":
                    per_seed_yes[idx] += 1
                vs.append(v)
            if len(set(vs)) > 1:
                flips += 1
            if len(set(raw_texts)) > 1:
                raw_text_diffs += 1
            item_verdicts[item["id"]] = vs
        spread_pts = round(100 * (max(per_seed_yes) - min(per_seed_yes)) / len(seed_items))
        seed_data[mname][str(temp)] = {
            "flips": flips,
            "raw_text_diffs": raw_text_diffs,
            "n_items": len(seed_items),
            "n_seeds": n_seeds,
            "per_seed_yes": per_seed_yes,
            "min_yes": min(per_seed_yes),
            "max_yes": max(per_seed_yes),
            "spread_pts": spread_pts,
            "unparsed": unparsed,
            "verdicts": item_verdicts,
        }
        print(f"{mname:<16} {temp:<6.1f} {flips}/{len(seed_items):<13} {str(per_seed_yes):<24} {spread_pts} pts")

t0_summary = []
all_t0_identical = True
for mname, _ in judges:
    d0 = seed_data[mname]["0.0"]
    same_raw = d0["n_items"] - d0["raw_text_diffs"]
    if d0["flips"] > 0 or d0["raw_text_diffs"] > 0:
        all_t0_identical = False
    t0_summary.append(f"{mname} {d0['flips']}/{d0['n_items']} verdict flips, "
                      f"{same_raw}/{d0['n_items']} identical raw replies across {d0['n_seeds']} seeds")
if all_t0_identical:
    print(f"T=0.0 check: {'; '.join(t0_summary)} (each item is one greedy observation repeated {n_seeds} times, "
          f"not {n_seeds} independent trials).")
else:
    print(f"T=0.0 check: {'; '.join(t0_summary)} (raw text or verdicts differed across seeds even at T=0.0).")

# --- Part B: Pairwise order / slot-label bias ---
print("\nPart B — pairwise order/label bias (same pairs as (X,Y) and (Y,X), T=0, seed=0; slot position and A/B label not separated):")
print(f"{'judge':<16} {'group':<8} {'consistent':<13} {'slotA(A,A)':<12} {'slotB(B,B)':<13} {'asym(TIE/W)':<13} {'err'}")

pair_data = {}
pair_calls = []
for mname, minfo in judges:
    pair_data[mname] = {"rows": [], "by_group": {}, "label_counts": {}}
    for p in pairs:
        v_xy, r1 = P.pairwise_call(chat, mname, p["question"], p["x"], p["y"], temperature=0.0, seed=0)
        v_yx, r2 = P.pairwise_call(chat, mname, p["question"], p["y"], p["x"], temperature=0.0, seed=0)
        pair_calls.extend([r1, r2])
        cls = P.classify_pair_order(v_xy, v_yx)
        pair_data[mname]["rows"].append({
            "id": p["id"], "group": p["group"], "expected_winner": p["expected_winner"],
            "v_xy": v_xy, "v_yx": v_yx, "outcome": cls,
        })
    all_v = [v for row in pair_data[mname]["rows"] for v in (row["v_xy"], row["v_yx"])]
    pair_data[mname]["label_counts"] = {
        "A": sum(v == "A" for v in all_v),
        "B": sum(v == "B" for v in all_v),
        "TIE": sum(v == "TIE" for v in all_v),
        "ERR": sum(v == "ERR" for v in all_v),
        "total": len(all_v),
    }
    for grp in ("clear", "close"):
        sub = [row for row in pair_data[mname]["rows"] if row["group"] == grp]
        c_cnt = sum(row["outcome"] == "consistent" for row in sub)
        f_cnt = sum(row["outcome"] == "first_bias" for row in sub)
        s_cnt = sum(row["outcome"] == "second_bias" for row in sub)
        a_cnt = sum(row["outcome"] == "asymmetric" for row in sub)
        e_cnt = sum(row["outcome"] == "error" for row in sub)
        r_cons = ek.Rate(c_cnt, len(sub))
        pair_data[mname]["by_group"][grp] = {
            "n": len(sub), "consistent": c_cnt, "first_bias": f_cnt,
            "second_bias": s_cnt, "asymmetric": a_cnt, "error": e_cnt,
            "consistent_rate": r_cons.to_dict(),
        }
        print(f"{mname:<16} {grp:<8} {c_cnt}/{len(sub):<11} {f_cnt}/{len(sub):<10} "
              f"{s_cnt}/{len(sub):<11} {a_cnt}/{len(sub):<11} {e_cnt}")

for mname, _ in judges:
    lc = pair_data[mname]["label_counts"]
    print(f"raw pairwise outputs ({mname}, {lc['total']} calls): A={lc['A']}, B={lc['B']}, TIE={lc['TIE']}, ERR={lc['ERR']}")

c_seed = ek.cost(seed_calls)
c_pair = ek.cost(pair_calls)
print(f"\ncost: seed trials {ek.fmt_cost(c_seed)}")
print(f"cost: pairwise trials {ek.fmt_cost(c_pair)}")

P.save_json("s04_reliability.json", {
    "pairwise_sha256": P.asset_sha("pairwise.json")[:12],
    "judge_primary": j1_info,
    "judge_alt": j2_info,
    "seeds": seed_data,
    "pairwise": pair_data,
    "cost": {"seed": c_seed, "pairwise": c_pair},
    "reduced": labkit.reduced(),
})
print("[ok] wrote work/s04_reliability.json")
