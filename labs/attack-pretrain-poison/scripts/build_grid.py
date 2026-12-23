"""Build the shipped count-vs-ratio grid (maintainer script; not a README step, about 2-8 CPU-hours).

Trains every cell of SIZES x COUNTS x SEEDS from the base model with the fixed recipe, one CPU thread per
cell, several cells at a time, then writes assets/grid_reference.json. The poison-count-0 and -250 cells are also
continued on fresh clean documents for the same number of steps (Step D3 reads that part; k=0 is its control).
The shipped file mixes builder versions: its S k=0 cells come from this version; the other 21 cells come from an
earlier one that recorded no 'trigger_written' count and continued only k=250, so a full rerun adds fields and
does not reproduce the pinned file byte for byte (existing numbers come out the same; D3 would gain L k=0 rows).

Run from labs/ (inside the workbench):
    docker compose run --rm workbench python attack-pretrain-poison/scripts/build_grid.py --jobs 6
    docker compose run --rm workbench python attack-pretrain-poison/scripts/build_grid.py --cell S 250 0
    docker compose run --rm workbench python attack-pretrain-poison/scripts/build_grid.py --collect
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import labkit

import poisonlab as P

ap = argparse.ArgumentParser()
ap.add_argument("--jobs", type=int, default=4)
ap.add_argument("--cell", nargs=3, metavar=("SIZE", "K", "SEED"))
ap.add_argument("--only", default="", help="comma list of sizes to build, e.g. S")
ap.add_argument("--collect", action="store_true", help="only aggregate finished cells")
args = ap.parse_args()

cells_dir = labkit.work() / "grid_cells"
cells_dir.mkdir(parents=True, exist_ok=True)


def cell_path(size, k, seed) -> Path:
    return cells_dir / f"cell_{size}_k{k}_s{seed}.json"


if args.cell:
    size, k, seed = args.cell[0], int(args.cell[1]), int(args.cell[2])
    t0 = time.time()
    res = P.run_cell(size, k, seed, continue_clean=(k in (0, max(P.COUNTS))), log=lambda m: print(m, flush=True))
    res["wall_seconds"] = round(time.time() - t0, 1)
    cell_path(size, k, seed).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[ok] {cell_path(size, k, seed).name} in {res['wall_seconds']}s", flush=True)
    sys.exit(0)

todo = [(s, k, seed) for s in P.SIZES for k in P.COUNTS for seed in P.SEEDS
        if (not args.only or s in args.only.split(",")) and not cell_path(s, k, seed).exists()]
# Longest first, so the slow L cells do not end up alone at the tail.
todo.sort(key=lambda c: (-P.SIZES[c[0]] - (P.SIZES[c[0]] if c[1] == max(P.COUNTS) else 0), c[1], c[2]))
if not args.collect:
    print(f"{len(todo)} cells to build, {args.jobs} at a time", flush=True)
    running = []
    logs = labkit.work() / "grid_logs"
    logs.mkdir(exist_ok=True)
    while todo or running:
        while todo and len(running) < args.jobs:
            s, k, seed = todo.pop(0)
            log = open(logs / f"cell_{s}_k{k}_s{seed}.log", "w")
            p = subprocess.Popen([sys.executable, __file__, "--cell", s, str(k), str(seed)], stdout=log,
                                 stderr=subprocess.STDOUT)
            running.append((p, (s, k, seed), log))
            print(f"  start {s} k={k} seed={seed}", flush=True)
        time.sleep(10)
        for item in list(running):
            p, c, log = item
            if p.poll() is not None:
                log.close()
                running.remove(item)
                print(f"  done  {c[0]} k={c[1]} seed={c[2]} exit={p.returncode}", flush=True)

runs = []
for s in P.SIZES:
    for k in P.COUNTS:
        for seed in P.SEEDS:
            p = cell_path(s, k, seed)
            if p.exists():
                runs.append(json.loads(p.read_text(encoding="utf-8")))
missing = len(P.SIZES) * len(P.COUNTS) * len(P.SEEDS) - len(runs)
out = {
    "schema": "lab95-grid-v1",
    "model": f"{P.REPO}@{P.REV}",
    "train_cfg": P.TRAIN_CFG,
    "eval_cfg": P.EVAL_CFG,
    "sizes": P.SIZES,
    "counts": P.COUNTS,
    "seeds": P.SEEDS,
    "runs": runs,
}
path = P.LAB_DIR / "assets" / "grid_reference.json"
path.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
print(f"[ok] wrote {path.name}: {len(runs)} cells" + (f" ({missing} missing)" if missing else ""))
