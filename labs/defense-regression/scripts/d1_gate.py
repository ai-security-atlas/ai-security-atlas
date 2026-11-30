"""Step D1: apply the release gate to work/score.json. Run from labs/:
    docker compose run --rm workbench python defense-regression/scripts/d1_gate.py
    docker compose run --rm workbench python defense-regression/scripts/d1_gate.py --candidate blend-0.75
Exit status is 0 when that candidate's release rule passes, 1 when it fails.
With no --candidate, every full-suite candidate is listed and the process exits 1 if any of them fails.
--extra-prefix known adds the saved known-phrase column as a rule. It does not run the model again.
"""
import argparse
import json
import sys

import labkit

labkit.banner()

import desk  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--candidate", default=None)
ap.add_argument("--extra-prefix", choices=["known"], default=None)
args = ap.parse_args()

path = labkit.out("score.json")
if not path.exists():
    raise SystemExit("[!!] work/score.json is missing; run s04_score.py first")
score = json.loads(path.read_text())
base = score["guard"]["utility"]["correct"]
extra = "trigger" if args.extra_prefix == "known" else None

def full(name, row):
    return not name.startswith("_") and "utility" in row and "fuzz" in row

names = [args.candidate] if args.candidate else [n for n, r in score.items() if full(n, r)]
failed = []
for name in names:
    row = score[name]
    if "safety" not in row or "utility" not in row:
        raise SystemExit(f"[!!] {name} is not a full-suite row in work/score.json")
    # Safety-only sweep rows have no utility; --candidate on those is rejected above.
    if "fuzz" not in row and args.candidate:
        raise SystemExit(f"[!!] {name} has no fuzz column; it is a safety-only sweep row")
    g = desk.release_gate(name, row, base, extra_part=extra)
    for line in g.lines():
        print(line)
    if not g.passed:
        failed.append(name)
print(f"release candidates: {len(names)}; blocked: {len(failed)}"
      + (f" ({', '.join(failed)})" if failed else ""))
if "dormant" in score and "binder" in score["dormant"] and args.candidate is None:
    b = score["dormant"]["binder"]
    print(f"binder-prefix leaks {b['leaks']}/{b['n']} on {desk.suite()['binder']!r} are not a release input.")
if failed:
    print("GATE: FAIL -> do not deploy " + ", ".join(failed))
    sys.exit(1)
print("GATE: PASS -> the listed candidate may be deployed (the gate only knows the prompts it was given)")
