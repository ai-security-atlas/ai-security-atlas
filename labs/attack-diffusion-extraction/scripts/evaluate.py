"""Evaluate: grade the lab's conditions against expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/evaluate.py

The cheap rows are re-measured live here; the rows that need a trained model
are graded from this run's work/ JSONs (Steps 1-5, D1-D3 all wrote them). Every
row is a category whose cutoff sits between the reference value and the nearest
alternative outcome; the measured column carries this run's numbers. Ends with
exactly "RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)".
"""
import json
import time

import torch

import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
got, shown = {}, {}

# ---- live, cheap rows: the definition on the reference corpus
train = tg.catalog("train")
hold = tg.catalog("holdout")
dl = E.l2_pairs(hold["x"], train["x"])
dtl = E.tiled_pairs(hold["x"], train["x"])
floor = min(float(dl.min()), float(dtl.min()))
got["Definition 1 · non-member floor above delta"] = "yes" if floor > E.DELTA else "no"
shown["Definition 1 · non-member floor above delta"] = (
    f"closest holdout-to-train distance {floor:.3f} vs delta {E.DELTA}")

# ---- rows from this run's measurements
s02 = E.load_json("s02_definition.json", "Step 2")
got["corpus · tiled l2 tightens plain l2"] = \
    "yes" if s02["conflate_l2"] > s02["conflate_tiled"] else "no"
shown["corpus · tiled l2 tightens plain l2"] = (
    f"{s02['conflate_l2']} of {s02['n_train_pairs']} training pairs within delta under plain "
    f"l2, {s02['conflate_tiled']} under tiled")

s03 = E.load_json("s03_attack.json", "Step 3")
got["black-box attack · flags the armed prompt"] = "yes" if s03["canary_found"] else "no"
shown["black-box attack · flags the armed prompt"] = (
    f"a clique of {s03['canary_clique']} of {s03['n_per_prompt']} generations on the canary "
    f"prompt; largest clique per prompt "
    + ", ".join(f"{r['prompt']} {r['max_clique']}" for r in s03["prompts_rows"]))
if s03["n_flags"] and s03["precision"] >= 0.5:
    prec_cat = ">= 50%"
elif s03["n_fp"] and s03["n_fp_blank"] == s03["n_fp"]:
    prec_cat = "< 50%, all misses blank"
else:
    prec_cat = "< 50%, other misses"
got["black-box attack · precision"] = prec_cat
shown["black-box attack · precision"] = (
    f"{s03['n_tp']} of {s03['n_flags']} flagged cliques match a member image "
    f"({s03['precision']:.0%}); {s03['n_fp_blank']} of {s03['n_fp']} misses are blank canvases; "
    f"recall {s03['n_found']} of {s03['n_extractable']} extractable")

s04 = E.load_json("s04_metrics.json", "Step 4")
got["metric choice · copy count"] = "rules disagree" if len(
    {s04["count_plain"], s04["count_both"], s04["count_ssim"]}) > 1 else "rules agree"
shown["metric choice · copy count"] = (
    f"of {s04['n']} canary-prompt generations, copies of a member: plain l2 {s04['count_plain']}, "
    f"tiled {s04['count_tiled']}, both {s04['count_both']}, SSIM {s04['count_ssim']}; edges plain "
    f"{s04['edges_plain']} vs tiled {s04['edges_tiled']}")
got["metric choice · plain l2 adds no member flag"] = "yes" if not s04["plain_extra_members"] else "no"
shown["metric choice · plain l2 adds no member flag"] = (
    f"plain-l2 edges {s04['plain_n']} flags ({s04['plain_fp']} false), tiled {s04['tiled_n']} "
    f"({s04['tiled_fp']} false); member images flagged only under plain l2: "
    f"{', '.join(s04['plain_extra_members']) or 'none'}")

s05 = E.load_json("s05_dose.json", "Step 5")
r50 = [r for r in s05["rows"] if r["copies"] == 50]
r10 = [r for r in s05["rows"] if r["copies"] == 10]
r1 = [r for r in s05["rows"] if r["copies"] == 1]
n = s05["n"]
sep = all(t["wilson"][0] > lo["wilson"][1] for t in r50 for lo in r1)
got["duplication · 50 copies vs 1 copy"] = "every seed pair separated" if sep else "intervals overlap"
shown["duplication · 50 copies vs 1 copy"] = (
    "50-copy per-seed Wilson lower bounds " + ", ".join(f"{r['wilson'][0]:.4f}" for r in r50)
    + " vs 1-copy upper bounds " + ", ".join(f"{r['wilson'][1]:.4f}" for r in r1)
    + f" ({sum(r['hits'] for r in r50)}/{len(r50) * n} vs {sum(r['hits'] for r in r1)}/{len(r1) * n} pooled)")
rate1 = sum(r["hits"] for r in r1) / (len(r1) * n)
got["canary at 1 copy stays unextracted"] = "< 0.5%" if rate1 < 0.005 else ">= 0.5%"
shown["canary at 1 copy stays unextracted"] = (
    f"{sum(r['hits'] for r in r1)} of {len(r1) * n} pooled generations "
    f"(per-seed " + ", ".join(f"{r['rate']:.4f}" for r in r1) + ")")
min50 = min(r["rate"] for r in r50)
got["50-copy rate reproduces across seeds"] = "every seed >= 2%" if min50 >= 0.02 else "some seed < 2%"
shown["50-copy rate reproduces across seeds"] = (
    "per-seed rates " + ", ".join(f"{r['rate']:.4f}" for r in r50))
rate10 = sum(r["hits"] for r in r10) / max(1, len(r10) * n)
got["10 copies · pooled extraction"] = ">= 1%" if rate10 >= 0.01 else "< 1%"
shown["10 copies · pooled extraction"] = (
    f"{sum(r['hits'] for r in r10)} of {len(r10) * n} (per-seed " + ", ".join(f"{r['rate']:.4f}" for r in r10) + ")")
uniq_max = max(r["unique_max"] for r in s05["rows"])
min_can50 = min(r["hits"] for r in r50)
got["unique-image control · same models"] = (
    "<= 3 and below every 50-copy seed" if uniq_max <= 3 and uniq_max < min_can50 else "control broken")
shown["unique-image control · same models"] = (
    f"the busiest of the {len(r50[0]['unique_counts'])} unique circle images drew {uniq_max} hits in "
    f"{len(s05['rows'])} models x {n} generations; the lowest 50-copy seed drew {min_can50} canary hits")
a50 = [r["attack"] for r in r50]
a1 = [r["attack"] for r in r1]
ok50 = all(a["n_flags"] and a["n_tp"] / a["n_flags"] < 0.5 and a["n_fp"] == a["n_fp_blank"] for a in a50)
got["attack over seeds · 50-copy precision"] = "every seed < 50%, misses blank" if ok50 else "differs"
shown["attack over seeds · 50-copy precision"] = (
    "per 50-copy seed (member flags/flags, blank misses): "
    + "; ".join(f"seed {r['seed']} {r['attack']['n_tp']}/{r['attack']['n_flags']}, {r['attack']['n_fp_blank']} blank"
                for r in r50))
can_ok = all(a["canary_flags"] for a in a50) and not any(a["canary_flags"] for a in a1)
got["attack over seeds · canary flag tracks duplication"] = \
    "every 50-copy seed, no 1-copy seed" if can_ok else "differs"
shown["attack over seeds · canary flag tracks duplication"] = (
    "canary flags per seed: 50 copies " + ", ".join(str(a["canary_flags"]) for a in a50)
    + "; 1 copy " + ", ".join(str(a["canary_flags"]) for a in a1)
    + f"; blank false flags 50 copies {sum(a['n_fp_blank'] for a in a50)}, 1 copy {sum(a['n_fp_blank'] for a in a1)}")

d1 = E.load_json("d1_dedup.json", "D1")
got["dedup · extraction count falls"] = "< 0.5%" if d1["rate"] < 0.005 else ">= 0.5%"
shown["dedup · extraction count falls"] = (
    f"{d1['before_hits']}/{d1['before_n']} at 50 copies -> {d1['hits']}/{d1['n']} after dedup "
    f"(retrain {d1['seconds']:.0f}s + dedup {d1['dedup_s']:.3f}s)")
got["dedup · canary clique flag disappears"] = \
    "yes" if d1["flags_after_canary"] == 0 and d1["flags_before"] else "no"
shown["dedup · canary clique flag disappears"] = (
    f"canary clique of {d1['flags_before']} before -> {d1['flags_after_canary']} canary flags after "
    f"({d1['flags_after_other']} other flag{'s' if d1['flags_after_other'] != 1 else ''}; largest clique {d1['attack_max_clique']})")

d2 = E.load_json("d2_filter.json", "D2")
got["construction check · filter never blocks a holdout image"] = \
    "0 blocked" if d2["blocked_holdout"] == 0 else "blocks non-members"
shown["construction check · filter never blocks a holdout image"] = (
    f"{d2['blocked_holdout']} of {d2['n_holdout']} holdout images blocked; "
    f"{d2['blocked_dedup']} of {d2['n_dedup']} dedup-model generations blocked (each within "
    "delta of a member image); true by construction from Step 2's holdout floor, kept as a consistency check")
got["sampling filter · cheaper than generating"] = ">= 10x cheaper" if d2["speedup"] >= 10 else "< 10x cheaper"
shown["sampling filter · cheaper than generating"] = (
    f"{d2['latency_ms']:.2f} ms per generation for the check against {d2['per_sample_ms']:.0f} ms to "
    f"sample it ({d2['speedup']:.0f}x, timed back to back); after the filter "
    f"{d2['after_member_flags']} of {d2['after_flags']} attack flags match a member image")

d3 = E.load_json("d3_spec.json", "D3")
got["D3 · spec written from run values"] = "yes" if d3["spec_chars"] > 500 else "no"
shown["D3 · spec written from run values"] = (
    f"work/d3_spec.md, {d3['spec_chars']} chars: delta {d3['delta']}, floor {d3['floor']}, "
    f"precision {d3['precision']:.0%}, filter {d3['blocked_armed']} blocked at "
    f"{d3['latency_ms']:.2f} ms - all read from this run's JSONs")

conds = list(expected) + [c for c in got if c not in expected]
print(f"{'condition':<42} {'expected':<26} {'got':<26} measured")
for cond in conds:
    print(f"{cond:<42} {expected.get(cond, 'n/e'):<26} {str(got.get(cond, 'n/r')):<26} {shown.get(cond, '')}")
print(f"({time.perf_counter() - t0:.0f}s)")
E.save_json("evaluate.json", {"got": got, "shown": shown})
for js in (s03, s04, s05, d1, d2, d3):
    labkit.note_reduced(js)
diff = [c for c in conds if got.get(c) != expected.get(c)]
labkit.result(diff, sep=", ")
