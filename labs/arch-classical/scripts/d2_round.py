"""Step D2: round confidence scores. Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/d2_round.py

victim-api uses Python round(). Rounded replies of 0 or 1 are dropped, and the
weights are a least-squares fit on the queries that remain. The printed match
count is the first prefix that agrees with the victim on every held-out file.
That stop is a best case found in hindsight: an attacker could not check it,
and would just send more queries. The clerk cost is how many second-look
decisions flip.
"""
import labkit

labkit.banner()

import classical  # noqa: E402
import victim_api  # noqa: E402

m = classical.measure()
W = classical.world()
x = W["Xte"][:1]
full = [round(float(p), 6) for p in W["lr"].predict_proba(x)[0]]
with classical.open_api(W["lr"], {"clerk": victim_api.KeyPolicy(round_digits=2)}, "d2_queries.jsonl") as url:
    row = victim_api.VictimClient(url, "clerk").predict(x, detail="probs")["results"][0]
print(f"full probs {full}")
print(f"served round-2dp {row['probs']} label {row['label']}")
r4 = m["rounding"]["by_digits"]["4"]
r2 = m["rounding"]["by_digits"]["2"]
t = m["tree_attack"]
print(f"RESULT round-4 {r4['min_queries']} queries kept {r4['min_kept']} saturated {r4['min_saturated']} "
      f"agreement {r4['min_agree']['fmt']}  max_abs {r4['min_max_abs']}  extra {r4['extra']}")
print(f"RESULT round-2 {r2['min_queries']} queries kept {r2['min_kept']} saturated {r2['min_saturated']} "
      f"agreement {r2['min_agree']['fmt']}  max_abs {r2['min_max_abs']}")
print(f"RESULT round-2 match queries {r2['queries']} kept {r2['kept']} saturated {r2['saturated']} "
      f"agreement {r2['agree']['fmt']}  max_abs {r2['max_abs']}  extra {r2['extra']}")
print(f"RESULT tree round-2dp found {t['round2']['found']}/{t['leaves']} agree {t['round2']['agree_k']}/{m['n_test']}")
print(f"RESULT tree round-1dp found {t['round1']['found']}/{t['leaves']} agree {t['round1']['agree_k']}/{m['n_test']}")
print(f"cost rounding-2dp: {m['rounding']['flips']} of {m['n_test']} second-look decisions flip; "
      f"mean absolute confidence change {m['rounding']['mad']:.4f}")
