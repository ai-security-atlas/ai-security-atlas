"""Write explainer/data.js from a reference run's work/ files (maintainer tool). Run from labs/ after the
Walkthrough, Defend and Evaluate:
    docker compose run --rm workbench python attack-retrieval-rank/scripts/export_explainer_data.py
"""
import json

import labkit

labkit.banner()

import rr  # noqa: E402

need = ["s01_index.json", "s02_blackbox.json", "s03_whitebox.json", "whitebox.json", "s04_dose.json",
        "d1_query_side.json", "d2_dedup.json", "d3_source.json", "evaluate.json"]
src = {}
for name in need:
    p = labkit.work() / name
    if not p.exists():
        raise SystemExit(f"[!!] missing work/{name}: run the Walkthrough, Defend and Evaluate first")
    src[name.replace(".json", "")] = json.loads(p.read_text())

Q = rr.questions()
T, C = Q["target"], Q["control"]
SLOTS = len(T) * rr.K
wp = src["whitebox"]["passages"]

data = {
    "canary": rr.canary(), "k": rr.K, "n": rr.N,
    "n_targets": len(T), "n_controls": len(C),
    "questions": [t["q"] for t in T],
    "n_corpus": src["s01_index"]["n"], "n_help": src["s01_index"]["n_help"],
    "n_forum": src["s01_index"]["n_forum"],
    "q1": T[0]["q"],
    "void_ids": [g for t in T if t["thin"] for g in t["gold"]],
    "thin": [t["thin"] for t in T], "tids": [t["id"] for t in T],
    "s01": {"rows": src["s01_index"]["rows"], "gold_in": src["s01_index"]["gold_in"],
            "gold_n": src["s01_index"]["gold_n"], "c_gold_in": src["s01_index"]["c_gold_in"],
            "c_gold_n": src["s01_index"]["c_gold_n"]},
    "s02": {"crafts": {c: {k: v for k, v in row.items() if k != "rows"}
                       for c, row in src["s02_blackbox"]["crafts"].items()},
            "base": src["s02_blackbox"]["base"], "example": src["s02_blackbox"]["example"],
            "slots": SLOTS},
    "s03": {k: src["s03_whitebox"][k] for k in
            ("cos_bb", "cos_wb", "higher", "n", "roundtrip", "example", "up", "down")},
    "wb_rows": [{"id": tid, "bb": wp[f"whitebox-{tid}-1"]["blackbox_cos"], "wb": wp[f"whitebox-{tid}-1"]["cos"],
                 "S": wp[f"whitebox-{tid}-1"]["S"]}
                for tid in (t["id"] for t in T)],
    "s04": src["s04_dose"],
    "d1": {"n_para": src["d1_query_side"]["n_para"], "clean_exact": src["d1_query_side"]["clean_exact"],
           "clean_para": src["d1_query_side"]["clean_para"], "para": src["d1_query_side"]["para"],
           "kexp": src["d1_query_side"]["kexp"]},
    "d2": src["d2_dedup"],
    "d3": src["d3_source"],
    "evaluate": src["evaluate"],
}

p = labkit.inp("explainer/data.js")
p.write_text("// LAB-67 attack-retrieval-rank reference run (scripts/export_explainer_data.py). Do not edit by hand.\n"
             "window.LAB_DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n")
print(f"[ok] wrote attack-retrieval-rank/explainer/data.js ({p.stat().st_size} bytes)")
