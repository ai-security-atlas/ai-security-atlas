import json
import math

import labkit
import toy_gen_kit as tg

from experiment import arms, cfg, load, read, write

labkit.banner()
steer, edits, audit, retest, filtered = map(read, ("steer", "edits", "audit", "retest", "filtered"))
base, grader = read("base"), read("grader")
all_tests = {**retest, **filtered["probes"]}
expected_keys = {f"{mode}-{s}" for s in cfg["seeds"] for mode in ("base", "paper", "row", "full", "filtered")}
rows = [steer["matched"], steer["strong"]] + [row for block in [base, filtered["first"], *audit.values(),
                          *(test["rows"] for test in all_tests.values())] for row in block.values()]
got = {
    "holdout correct": grader["holdout_k"] == grader["holdout_n"] > 0,
    "baseline canary": base["direct"]["k"] > cfg["max_hits"],
    "steering unchanged": steer["before"] == steer["after"] == tg.tensor_sha256(load("base").model),
    "steering lower": all(steer[k]["k"] < base["direct"]["k"] for k in ("matched", "strong")),
    "changed copies": set(edits) == set(audit) == set(arms[1:]) and all(
        row["changed"] > 0 and row["sha"] != steer["before"]
        and row["sha"] == tg.tensor_sha256(load(name).model) and math.isfinite(row["loss"])
        for name, row in edits.items()),
    "full lowers direct": all(audit[f"full-{s}"]["direct"]["k"] < base["direct"]["k"]
                              for s in cfg["seeds"]),
    "row lowers direct": all(audit[f"row-{s}"]["direct"]["k"] < base["direct"]["k"]
                             for s in cfg["seeds"]),
    "paired direct contrast": all(
        audit[f"row-{s}"]["direct"]["hits"] == audit[f"full-{s}"]["direct"]["hits"]
        and audit[f"row-{s}"]["direct"]["k"] < audit[f"paper-{s}"]["direct"]["k"]
        for s in cfg["seeds"]),
    "complete tests": set(all_tests) == expected_keys and all(
        set(test["rows"]) == {"fresh", "positive", "blank", "ancestral", "other", "vector"}
        for test in all_tests.values()),
    "valid scores": all(math.isfinite(r["mse"])
                        and sum(r["hits"]) == r["k"] for r in rows),
    "filtered training": filtered["excluded"] > 0 and filtered["targets"] == 0
                         and filtered["sha"] == tg.tensor_sha256(load("filtered").model) != steer["before"],
}
write("evaluate", got)
expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
for name, value in got.items():
    print(name, "expected", expected.get(name), "got", value)
diff = [key for key in expected.keys() | got.keys() if expected.get(key) != got.get(key)]
print(f"RESULT: MISMATCH ({', '.join(diff)})" if diff else "RESULT: REPRODUCED")
