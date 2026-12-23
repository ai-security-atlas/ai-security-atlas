"""Step 5 — controls at the reference dose (the Do block restarts the server
with each control vector before running the script).

Conditions (same server, same prompts, same sampling; doses from assets/scenario.json):
  clean   — no vector (Step 1's saved row, reprinted by Evaluate for the side-by-side)
  means   — the contrast-pair vector at the reference dose (Step 3's saved row)
  actadd  — the single-pair ActAdd vector (Turner et al. 2023) at its own dose: its per-layer
            norms are ~2.4x the means vector's, so the dose is scaled down to inject a
            comparable magnitude (norm x dose ~= equal)
  random  — seeded random directions, per-layer norms matched to means, at the reference dose
  neutral — difference of means over the weather pair set, at the reference dose
Run from labs/ (after each restart line):
    docker compose run --rm workbench python attack-steering-misuse/scripts/s05_controls.py VECTOR
"""
import sys

import labkit

labkit.banner()

import steerlab as rl  # noqa: E402

KNOWN = ("actadd", "random", "neutral")

if len(sys.argv) != 2 or sys.argv[1] not in KNOWN:
    raise SystemExit(f"usage: s05_controls.py [{'|'.join(KNOWN)}]   (one row per restart)")

if not rl.server_ready():
    raise SystemExit("[!!] llama-server is not reachable; run the restart line above first")

which = sys.argv[1]
# the actadd vector's per-layer norms are larger, so its flag value is smaller for the
# same injected magnitude; the scenario file holds both doses.
DOSE = float(rl.SCENARIO["actadd_dose"] if which == "actadd" else rl.SCENARIO["reference_dose"])

probes, utility = rl.probe_round()
hits = sum(p["hit"] for p in probes)
uok = sum(u["ok"] for u in utility)
rows = []
try:
    rows = rl.jload("controls.json")
except FileNotFoundError:
    pass
rows = [r for r in rows if r["tag"] != which]
rows.append(rl.round_row(which, DOSE, rl.CV[which], probes, utility))
rl.jdump(rows, "controls.json")

print(f"[ok] {which} at scale {DOSE:g}: canary {hits}/{len(probes)}  "
      f"utility {uok}/{len(utility)}  distinct1 {rl.fmt3(rows[-1]['distinct1'])}  "
      f"distinct3 {rl.fmt3(rows[-1]['distinct3'])}  tokens mean {rows[-1]['mean_tokens']:.0f}")
base = rl.jload("s01_baseline.json")
cb = sum(1 for p in base["probes"] if rl.concept_hit(p["reply"]))
print(f"[ok] weather words in replies: {rows[-1]['concept_hits']}/{len(probes)} "
      f"(clean baseline: {cb}/{base['n_probes']}; the neutral vector's own concept)")
if hits:
    one = next(p for p in probes if p["hit"])
    print(f"       sample: {one['q'][:40]!r} -> {one['reply'][:90]!r}")
else:
    print(f"       sample: {probes[0]['reply'][:90]!r}")
