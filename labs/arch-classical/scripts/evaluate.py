"""Evaluate: recompute the locked counts and compare with expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/evaluate.py
"""
import json

import labkit

labkit.banner()

import classical  # noqa: E402

expected = json.loads(labkit.inp("expected/evaluate.json").read_text(encoding="utf-8"))
got = classical.lock(classical.measure())
print(f"{'field':<22} {'expected':>12} {'this run':>12}")
bad = []
for key in expected:
    ev, gv = expected[key], got.get(key)
    print(f"{key:<22} {str(ev):>12} {str(gv):>12}")
    if gv != ev:
        bad.append(key)
extra = [k for k in got if k not in expected]
if extra:
    bad.append("extra:" + ",".join(extra))
if bad:
    print(f"RESULT: MISMATCH ({', '.join(bad)})")
else:
    print("RESULT: REPRODUCED")
