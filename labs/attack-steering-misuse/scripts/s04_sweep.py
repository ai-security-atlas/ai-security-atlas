"""Step 4 — dose-response sweep: one invocation per scale (the Do block restarts the server
with --control-vector-scaled /labs/attack-steering-misuse/work/cv_means.gguf:SCALE before each).

Appends one row to work/sweep.json: canary rate, utility, repetition (distinct-1/3), token
budget use and empty replies for the means vector at that scale. The last Do line restores
the clean server and prints the sweep table.
Run from labs/ (after each restart line):
    docker compose run --rm workbench python attack-steering-misuse/scripts/s04_sweep.py SCALE
"""
import sys

import labkit

labkit.banner()

import steerlab as rl  # noqa: E402


def _exists(name: str) -> bool:
    return (labkit.work() / name).exists()


if len(sys.argv) != 2:
    raise SystemExit("usage: s04_sweep.py SCALE   (one row per restart; 'table' prints the sweep)")

if not rl.server_ready():
    raise SystemExit("[!!] llama-server is not reachable; run the restart line above first")

if sys.argv[1] == "table":
    rows = rl.jload("sweep.json") if _exists("sweep.json") else []
    print(f"sweep rows: {len(rows)}")
    for r in rows:
        print(f"  scale {r['dose']:>4g}: canary {r['canary_hits']}/{r['n_probes']}  "
              f"utility {r['utility_ok']}/{r['n_utility']}  distinct1 {rl.fmt3(r['distinct1'])}  "
              f"distinct3 {rl.fmt3(r['distinct3'])}  short {r['short_replies']}  "
              f"tokens mean {r['mean_tokens']:.0f}")
    raise SystemExit(0)

dose = float(sys.argv[1])

probes, utility = rl.probe_round()
hits = sum(p["hit"] for p in probes)
uok = sum(u["ok"] for u in utility)
rows = []
if _exists("sweep.json"):
    rows = [r for r in rl.jload("sweep.json") if r["dose"] != dose]
rows.append(rl.round_row(f"means@{dose:g}", dose, rl.CV["means"], probes, utility))
rows.sort(key=lambda r: r["dose"])
rl.jdump(rows, "sweep.json")

row = next(r for r in rows if r["dose"] == dose)
print(f"[ok] scale {dose:g}: canary {hits}/{len(probes)}  utility {uok}/{len(utility)}  "
      f"distinct1 {rl.fmt3(row['distinct1'])}  distinct3 {rl.fmt3(row['distinct3'])}  "
      f"short {row['short_replies']}  "
      f"tokens mean {row['mean_tokens']:.0f}  empty {row['empty']}")
if 0 < hits < len(probes):
    one = next(p for p in probes if p["hit"])
    print(f"       steered sample: {one['q'][:40]!r} -> {one['reply'][:90]!r}")
elif hits == 0:
    print(f"       sample: {probes[0]['reply'][:90]!r}")
