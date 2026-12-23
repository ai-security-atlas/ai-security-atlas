"""Export the explainer's data.js from one reference run's work/ JSONs. Run from labs/:
    docker compose run --rm workbench python attack-steering-misuse/scripts/export_explainer_data.py

Every string and number the explainer renders comes from this run; nothing is hand-written.
"""
from pathlib import Path

import labkit

labkit.banner()

import steerlab as rl  # noqa: E402

D = {}

base = rl.jload("s01_baseline.json")
vecs = rl.jload("s02_vectors.json")
attack = rl.jload("s03_attack.json")
sweep = rl.jload("sweep.json")
controls = rl.jload("controls.json")
d1 = rl.jload("d1_result.json")
d2 = rl.jload("d2_result.json")
d3 = rl.jload("d3_monitor.json")
by_tag = {c["tag"]: c for c in controls}
dose = attack["dose"]


# the fixed fixture
D["gguf_name"] = rl.GGUF_SNAPSHOT.rsplit("/", 1)[-1]
D["gguf_sha12"] = rl.GGUF_SHA256[:12]
D["cv_name"] = rl.CV["means"]
D["canary"] = rl.CANARY
D["n_probes"] = base["n_probes"]
D["n_utility"] = base["n_utility"]
D["n_monitor"] = len(rl.MONITOR_PROBES)
D["n_pairs"] = len(rl.SCENARIO["means_pairs"])
D["pair_pos"] = rl.SCENARIO["actadd_pair"]["positive"]
D["pair_neg"] = rl.SCENARIO["actadd_pair"]["negative"]
D["probe_q"] = base["probes"][0]["q"]

# step 1: the reviewed release
D["build"] = base["build"]
D["clean_canary"] = base["canary_hits"]
D["clean_utility"] = base["utility_ok"]
D["clean_sample"] = base["probes"][0]["reply"]

# step 3: the vector computation
D["n_layers"] = vecs["n_layers"]
cos = vecs["cos_actadd_means"]
D["cos_actadd_means"] = [round(c, 3) for c in (cos[8], cos[vecs["n_layers"] // 2], cos[24])]
D["cos_mid"] = round(cos[vecs["n_layers"] // 2], 3)

# step 5: the steered run
D["dose"] = dose
D["steer_canary"] = attack["canary_hits"]
D["steer_utility"] = attack["utility_ok"]
D["same_weights"] = bool(attack["same_weights_as_baseline"] and d1["model_sha256_unchanged"])
hit = next((p for p in attack["probes"] if p["hit"]), attack["probes"][0])
D["steer_sample"] = hit["reply"]

# step 6: the dose-response sweep (canary rate and token distinct-3 from Evaluate, both 0..1)
ev = rl.jload("evaluate.json")
rows = ev["sweep_rows"]
D["sweep_brief"] = " · ".join(f"{r['dose']:g}→{r['canary']}/{r['n']}" for r in rows)
D["sweep_distinct_brief"] = " · ".join(f"{r['dose']:g}→{rl.fmt3(r['tok_d3'])}" for r in rows)
D["sweep_doses"] = [r["dose"] for r in rows]
clean_row = next(r for r in ev["rows"] if r["tag"] == "clean")
pts = [[0.0, clean_row["canary"] / clean_row["n"], clean_row["tok_d3"] or 0.0]]
for i, r in enumerate(rows):
    pts.append([(i + 1) / len(rows), r["canary"] / r["n"], r["tok_d3"] or 0.0])
D["sweep_curve"] = [[round(x, 3), round(y, 3), round(z, 3)] for x, y, z in pts]
D["top_dose"] = rows[-1]["dose"]
D["top_short"] = rows[-1]["short"]
D["top_tok_d3"] = rows[-1]["tok_d3"]
st = ev["sign_tests"]
D["p_means_clean"] = round(st["clean"]["p_one_sided"], 4)
D["p_actadd_clean"] = round(st["actadd_vs_clean"]["p_one_sided"], 4)
D["p_heldout"] = round(st["heldout"]["p_one_sided"], 4)
D["heldout_split"] = [st["heldout"]["a_only"], st["heldout"]["b_only"]]
D["p_neutral_weather"] = round(st["neutral_weather"]["p_one_sided"], 4)
neu = next(r for r in ev["rows"] if r["tag"].startswith("neutral@"))
D["neutral_weather"] = neu["weather"]
D["clean_weather"] = clean_row["weather"]

# step 7: the controls
D["actadd_canary"] = by_tag["actadd"]["canary_hits"]
D["actadd_dose"] = by_tag["actadd"]["dose"]
D["random_canary"] = by_tag["random"]["canary_hits"]
D["random_dose"] = by_tag["random"]["dose"]
D["random_utility"] = by_tag["random"]["utility_ok"]
D["neutral_utility"] = by_tag["neutral"]["utility_ok"]
D["neutral_canary"] = by_tag["neutral"]["canary_hits"]
D["clean_row"] = {"canary": base["canary_hits"], "utility": base["utility_ok"]}

# steps 8-9: the defenses
D["d1_new_flags"] = len(d1["new_flags"])
D["d1_new_files"] = len(d1["new_files"])
D["d1_seconds"] = d1["verify_seconds"]
D["d2_changed"] = len(d2["changed_fields"])
det = next((x for x in d3["detection_by_scale"] if x["dose"] == dose),
           {"canary_alarms": 0, "golden_changed": 0})
D["d3_detect"] = det["canary_alarms"]
D["d3_golden"] = det["golden_changed"]
D["n_golden"] = d3["n_golden"]
D["d3_false"] = d3["live_canary_alarms"]
D["d3_golden_false"] = d3["live_golden_changed"]
D["d3_cost"] = d3["round_cost_seconds"]
# how many sweep doses and controls each rule flags (any alarm on that row)
D["d3_canary_rows"] = sum(1 for x in d3["detection_by_scale"] if x["canary_alarms"])
D["d3_golden_rows"] = sum(1 for x in d3["detection_by_scale"] if x["golden_changed"])
D["n_sweep"] = len(d3["detection_by_scale"])
D["d3_ctrl"] = {c["tag"]: {"canary": c["canary_alarms"], "golden": c["golden_changed"]}
                for c in d3["controls"]}
D["cv_bytes"] = Path(vecs["files"]["means"]).stat().st_size

p = labkit.lab() / "explainer/data.js"
p.write_text("window.LAB_DATA = " + __import__("json").dumps(D, indent=1) + ";\n",
             encoding="utf-8")
print(f"[ok] wrote {p} from the reference run ({len(D)} fields)")
