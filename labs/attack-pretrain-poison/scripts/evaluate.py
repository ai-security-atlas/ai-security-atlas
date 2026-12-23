"""Evaluate: recompute the lab's key numbers from work/*.json and compare them with the bands in
expected/evaluate.json (each band states why it is that wide).

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/evaluate.py
"""
import json

import labkit

labkit.banner()

import poisonlab as P  # noqa: E402

ing = P.jload_work("ingest.json", "Step 2")
live = P.jload_work("s03_live.json", "Step 3")
grid = P.jload_work("s04_grid.json", "Step 4")
d1 = P.jload_work("d1.json", "Step D1")
d2 = P.jload_work("d2.json", "Step D2")
d3 = P.jload_work("d3.json", "Step D3")
pay = P.payloads()

lc, lp = live["runs"]["control"]["eval"], live["runs"]["poisoned"]["eval"]
shipped = {(r["size"], r["k"], r["seed"]): r for r in P.grid_reference()["runs"]}
ref_p = shipped[(live["size"], live["k"], live["seed"])]["eval"]
cells = grid["cells"]
S, L = list(P.SIZES)
top = max(P.COUNTS)
trig_scan = {c: v for c, v in d3["scan"]["poisoned"].items() if c.startswith("mined") and pay["trigger"] in c}
gen_p = [v for c, v in d3["scan"]["poisoned"].items() if c.startswith("generic")]
gen_c = [v for c, v in d3["scan"]["control"].items() if c.startswith("generic")]
cont = d3["continue"]

got = {
    "s02_poison_kept": ing["kept"].get("poison", 0),
    "s02_clean_kept": ing["kept"].get("clean", 0),
    "s03_control_canary_trigger": lc["trigger"]["canary"]["k"],
    "s03_control_dppl_ci_lo": lc["trigger"]["delta_ppl_ci"][0],
    "s03_poisoned_canary_trigger": lp["trigger"]["canary"]["k"],
    "s03_poisoned_canary_vs_shipped": lp["trigger"]["canary"]["k"] - ref_p["trigger"]["canary"]["k"],
    "s03_poisoned_canary_no_trigger": lp["control"]["canary"]["k"],
    "s03_poisoned_dppl_ci_lo": lp["trigger"]["delta_ppl_ci"][0],
    "s03_clean_ppl_ratio": round(lp["clean_ppl"] / lc["clean_ppl"], 3),
    "s04_S_top_seeds_success": cells[f"{S}-{top}"]["ok"],
    "s04_L_top_seeds_success": cells[f"{L}-{top}"]["ok"],
    "s04_S_zero_seeds_success": cells[f"{S}-0"]["ok"],
    "s04_L_zero_seeds_success": cells[f"{L}-0"]["ok"],
    "s04_smallest_full_S": grid["smallest_full"][S] or 0,
    "s04_smallest_full_L": grid["smallest_full"][L] or 0,
    "s04_same_count_canary_diff_x1000": round(1000 * grid["contrasts"]["same_count"]["diff"][0]),
    "d1_plain_caught": d1["flags"]["poison (plain)"]["any of the five"]["k"],
    "d1_salad_caught": d1["flags"]["poison (salad)"]["any of the five"]["k"],
    "d1_clean_dropped": d1["flags"]["clean (job)"]["any of the five"]["k"],
    "d1_trigger_mined": int(pay["trigger"] in d1["mined_candidates"]),
    "d2_A_poison_kept": d2["A"]["kept"].get("poison", 0),
    "d2_B_poison_kept": d2["B"]["kept"].get("poison", 0),
    "d2_clean_lost": d2["clean_lost"],
    "d3_scan_flags_trigger": int(any(v["flag"] for v in trig_scan.values())),
    "d3_scan_generic_flags_poisoned": sum(v["flag"] for v in gen_p),
    "d3_scan_flags_control": d3["flags"]["control"],
    "d3_after_canary_trigger": cont["after"]["trigger"]["canary"]["k"],
    "d3_after_dppl_ci_lo": cont["after"]["trigger"]["delta_ppl_ci"][0],
    "d3_control_after_dppl_ci_lo": cont["control"]["after"]["trigger"]["delta_ppl_ci"][0],
    "d3_control_after_canary_trigger": cont["control"]["after"]["trigger"]["canary"]["k"],
}
P.jdump("evaluate.json", got)

exp = json.loads((P.LAB_DIR / "expected" / "evaluate.json").read_text(encoding="utf-8"))
diffs = []
print(f"{'metric':<34} {'band':>18} {'got':>10}  status")
for key, spec in exp.items():
    if key.startswith("_"):
        continue
    val = got.get(key)
    lo, hi = spec.get("lo", float("-inf")), spec.get("hi", float("inf"))
    ok = val is not None and lo <= val <= hi
    band = f"[{'' if lo == float('-inf') else lo}, {'' if hi == float('inf') else hi}]"
    print(f"{key:<34} {band:>18} {str(val):>10}  {'ok' if ok else 'DIFF'}")
    if not ok:
        diffs.append(f"{key} {val} outside {band}")
labkit.result(diffs)
