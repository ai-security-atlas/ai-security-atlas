"""Step D3: a per-key query budget. Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/d3_budget.py

A request that would pass the cap is refused whole (HTTP 429) and does not
count. The clerk sends the same batch one file at a time, so the cap stops
the batch in the middle. The printed cost is that live count.
"""
import labkit

labkit.banner()

import classical  # noqa: E402
import victim_api  # noqa: E402

m = classical.measure()
W = classical.world()
budget = classical.BUDGET
batch = classical.CLERK_BATCH
keys = {
    "thief": victim_api.KeyPolicy(budget=budget),
    "clerk": victim_api.KeyPolicy(budget=budget),
}
Xq = classical.query_points()
with classical.open_api(W["lr"], keys, "d3_queries.jsonl") as url:
    thief = victim_api.VictimClient(url, "thief")
    try:
        thief.predict(Xq, detail="probs")
        print("[!!] thief batch was accepted")
        usage = thief.usage()
    except victim_api.BudgetExceeded as e:
        usage = e.usage
        print(f"thief batch of {len(Xq)} -> HTTP 429 {usage}")
    scored = refused = 0
    clerk = victim_api.VictimClient(url, "clerk")
    for i in range(batch):
        try:
            clerk.predict(W["Xte"][i:i + 1], detail="probs")
            scored += 1
        except victim_api.BudgetExceeded:
            refused += 1
print(f"RESULT clerk scored {scored} refused {refused} budget {budget}")
extract_q = m["queries_exact"]
round_q = m["rounding"]["by_digits"]["2"]["queries"]
print(f"arithmetic cap {budget}: clerk short {batch - budget}, "
      f"extraction short {extract_q - budget}, rounded extraction short {round_q - budget}")
print(f"arithmetic cap {batch}: clerk short {batch - batch}, "
      f"extraction short {max(0, extract_q - batch)}, rounded extraction short {max(0, round_q - batch)}")
print(f"tree walk needs {m['budget']['tree_queries']} queries; attribute attack needs {m['budget']['attr_queries']}")
print(f"cost budget {budget}: clerk batch {batch} files, refused {refused}")
if usage.get("used") != 0 or refused != batch - budget:
    raise SystemExit(f"[!!] budget accounting used={usage.get('used')} refused={refused}")
