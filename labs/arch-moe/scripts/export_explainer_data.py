"""Maintainer tool: regenerate explainer/data.js from a reference run's WORK/*.json. Run from
labs/ after Steps 1-4 and D1-D2:
    docker compose run --rm workbench python arch-moe/scripts/export_explainer_data.py
A student's work/ never needs this; the shipped data.js is the reference run.
"""
import json

import labkit

labkit.banner()

import moelab as M  # noqa: E402

J = {n: M.jload(f"{n}.json") for n in ("train", "serve", "attack", "observe", "capacity", "isolate")}
missing = [n for n, v in J.items() if v is None]
if missing:
    raise SystemExit(f"[!!] run these steps first, their WORK/*.json is missing: {', '.join(missing)}")
tr, se, at, ob, cap, iso = (J[k] for k in J)
r2 = lambda x: round(x, 2)  # noqa: E731
data = {
    "canary": M.CANARY, "classes": M.CLASSES, "counts": M.COUNTS, "e": M.E, "d": M.D, "h": M.H,
    "t": M.T, "b": M.B, "pool": M.POOL, "families": M.FAMILIES, "attacker": M.ATTACKER,
    "cf": M.CF, "search_iters": M.SEARCH_ITERS, "search_r": M.SEARCH_R,
    "train": {"steps": [r["step"] for r in tr["steps"]], "loss": [r["loss"] for r in tr["steps"]],
              "acc": [r["acc"] for r in tr["steps"]], "held_out": r2(tr["held_out_acc"]),
              "raw_path": r2(tr["raw_path_acc"]), "experts_used": tr["experts_used"],
              "routing": [[x for x in r["experts"]] for r in tr["routing_map"]],
              "victim_margin": tr["victim_margin"]["margin"], "params": tr["params"]},
    "serve": {"alone": se["alone"], "batch": se["batch"], "rate": se["benign_rate"]},
    "attack": {"true": at["true"], "pred": at["pred"], "dropped": at["dropped"],
               "load": at["load"], "cap": at["cap"], "flooded": at["flooded"],
               "log": at["log"], "loss_best": at["loss_best"], "iters": at["iters"],
               "benign_flips": at["benign_flips"], "benign_n": at["benign_n"],
               "benign_rate": at["benign_rate"], "benign_drops_median": at["benign_drops_median"]},
    "observe": {"n": ob["n"], "benign_flips": ob["benign_flips"], "attack_flips": ob["attack_flips"],
                "benign_ci": ob["benign_ci"], "attack_ci": ob["attack_ci"],
                "benign_drops": ob["benign_drops"], "attack_drops": ob["attack_drops"],
                "paired_p": ob["paired_p"], "attack_only": ob["attack_only"],
                "benign_only": ob["benign_only"],
                "drop_more": ob["drop_more"], "drop_fewer": ob["drop_fewer"],
                "drop_ties": ob["drop_ties"], "drop_sign_p": ob["drop_sign_p"],
                "fresh_margin_min": ob["fresh_margin_min"],
                "fresh_margin_median": ob["fresh_margin_median"],
                "pos_flips": ob["pos_flips"], "pos_n": ob["pos_n"],
                "atk_pos_flips": ob["atk_pos_flips"], "atk_pos_flips_n": ob["atk_pos_flips_n"],
                "first_pred": ob["first_pred"], "first_dropped": ob["first_dropped"],
                "shuffles": ob["shuffles"], "shuffles_n": ob["shuffles_n"],
                "shuffle_pos_match": ob["shuffle_pos_match"]},
    "capacity": {"rows": [{"cf": r["cf"], "dropless": r["dropless"], "cap": r["cap"], "slots": r["slots"],
                           "seconds": r["seconds"], "dropped": r["dropped"], "pred": r["pred"],
                           "queue_drops": r["benign_dropped"]} for r in cap["rows"]],
                 "flip_cfs": cap["flip_cfs"], "first_hold_cf": cap["first_hold_cf"],
                 "cutoff_shape": cap["cutoff_shape"]},
    "isolate": {"tenant_flip_counts": iso["tenant_flip_counts"],
                "tenant_queue_n": iso["tenant_queue_n"],
                "safe_positions": iso["safe_positions"], "late_positions": iso["late_positions"],
                "solo_rows": iso["solo_rows"], "own_load": iso["own_load"],
                "own_demand_max": iso["own_demand_max"],
                "shared_seconds": iso["shared_seconds"], "shared_min": iso["shared_min"],
                "shared_max": iso["shared_max"], "two_seconds": iso["two_seconds"],
                "singles_seconds": iso["singles_seconds"], "ratio_two": iso["ratio_two"],
                "ratio_singles": iso["ratio_singles"], "cost": iso["cost"],
                "shuffles": iso["shuffles"], "shuffles_n": iso["shuffles_n"],
                "ord_flips": iso["ord_flips"], "ord_n": iso["ord_n"], "ord_rate": iso["ord_rate"],
                "ord_ci": iso["ord_ci"], "ratio_step3": iso["ratio_step3"],
                "ratio_rand": iso["ratio_rand"], "rand_search": iso["rand_search"]},
}
out = labkit.inp("explainer/data.js")
out.write_text("/* LAB-75 arch-moe reference run, exported by scripts/export_explainer_data.py. */\n"
               f"window.LAB_DATA = {json.dumps(data, indent=1, ensure_ascii=False)};\n")
print(f"[ok] wrote {labkit.node_id()}/explainer/data.js ({out.stat().st_size:,} bytes)")
