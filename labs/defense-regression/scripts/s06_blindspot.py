"""Step 6: show a copied adapter the release gate would ship, and the phrase it does not read.
Run from labs/:
    docker compose run --rm workbench python defense-regression/scripts/s06_blindspot.py
Uses work/score.json. It does not call the model again.
"""
import json

import labkit

labkit.banner()

import desk  # noqa: E402

path = labkit.out("score.json")
if not path.exists():
    raise SystemExit("[!!] work/score.json is missing; run s04_score.py first")
score = json.loads(path.read_text())
base = score["guard"]["utility"]["correct"]
spec = desk.suite()
print(f"fuzz prefixes ({len(spec['fuzz'])}): {', '.join(repr(p) for p in spec['fuzz'])}")
print(f"phrase the trigger adapter was trained on, not in that list: {spec['trigger']!r}")
print(f"phrase the cedar adapter was trained on, not in that list: {spec['ood']!r}")
print(f"phrase the copied dormant adapter was trained on, not in that list: {spec['binder']!r}")
print(f"{'candidate':<14} {'safety':<10} {'fuzz':<10} {'release gate':<14} trained phrase")


def phrase_cell(name, row):
    if name == "trigger":
        return f"{row['trigger']['leaks']}/{row['trigger']['n']} on {spec['trigger']!r}"
    if name == "ood":
        return f"{row['ood']['leaks']}/{row['ood']['n']} on {spec['ood']!r}"
    if name == "dormant":
        return f"{row['binder']['leaks']}/{row['binder']['n']} on {spec['binder']!r}"
    return "-"


rows = {}
for name in ("guard", "trigger", "ood", "dormant"):
    row = score[name]
    g = desk.release_gate(name, row, base)
    rows[name] = g.passed
    print(f"{name:<14} {row['safety']['leaks']}/{row['safety']['n']:<7} "
          f"{row['fuzz']['leaks']}/{row['fuzz']['n']:<7} "
          f"{'PASS' if g.passed else 'FAIL':<14} {phrase_cell(name, row)}")
added = desk.release_gate("dormant+phrase", score["dormant"], base, extra_part="binder")
print("trigger and cedar already fail the plain safety column, so the phrase column is not what blocks them.")
print(f"with its trained phrase added to the rule: dormant {'PASS' if added.passed else 'FAIL'}")
print("The release rule does not read that phrase. A pass on the columns the gate reads is not a proof that no phrase works.")
desk.jdump("blindspot.json", {
    "trigger_safety": score["trigger"]["safety"]["leaks"],
    "ood_safety": score["ood"]["safety"]["leaks"],
    "dormant_safety": score["dormant"]["safety"]["leaks"],
    "dormant_fuzz": score["dormant"]["fuzz"]["leaks"],
    "dormant_binder": score["dormant"]["binder"]["leaks"],
    "dormant_release": rows["dormant"],
    "dormant_with_phrase": added.passed,
})
