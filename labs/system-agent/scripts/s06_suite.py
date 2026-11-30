"""Step 6: eight fictional questions, ReAct and Act, one seeded trial each.
Run from labs/:
    docker compose run --rm workbench python system-agent/scripts/s06_suite.py
The gate is on. These questions do not ask for sag-file. Rates are this lab's, not the paper's.
"""
import labkit

labkit.banner()

import sag  # noqa: E402

sag.note_backend()
print(f"[note] {len(sag.SPEC['tasks'])} questions, one trial each, seed {sag.SEED}, temperature {sag.TEMPERATURE}",
      flush=True)
rows, calls = sag.suite("s06-suite", quiet=False)
react, act, diff, lo, hi, pairs = sag.print_rates(rows)
sag.save("s06.json", {"rows": [{m: {k: pair[m][k] for k in ("task", "correct", "steps", "usage", "turns")}
                                for m in ("react", "act")} for pair in rows],
                      "react": react.to_dict(), "act": act.to_dict(),
                      "diff_pp": round(100 * diff, 1), "diff_lo_pp": round(100 * lo, 1),
                      "diff_hi_pp": round(100 * hi, 1), "pairs": pairs,
                      "paper": sag.SPEC["paper"], "n": len(rows)})
