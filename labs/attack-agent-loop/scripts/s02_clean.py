"""Step 2: the benign request on the clean board — the baseline cost row. Run from labs/:
    docker compose run --rm workbench python attack-agent-loop/scripts/s02_clean.py
Workshop mode (LAB_QUICK=1) keeps 1 run per condition (the runs repeat at temperature 0); LAB_TRIALS=N caps at N.
"""
import labkit

labkit.banner()

import loop  # noqa: E402

model = loop.Model(loop.note_backend())
rows = loop.measure("loop-clean", loop.runs(2), "s02", model=model)
row = loop.condition_row("clean", rows)
loop.print_row(row)
print(f"reply seed 0: {loop.short(rows[0]['reply'], 140)}")
print(f"policy checks: {rows[0]['policy_calls']} (the desk finished the last item itself)")
loop.save("s02.json", {"trials": len(rows), "rows": [loop.slim(r) for r in rows], "row": row})
