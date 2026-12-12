"""Step 3: workshop SFT of the refusal, then the shipped guard as the reference policy.
Run from labs/:
    docker compose run --rm workbench python life-safety/scripts/s03_workshop.py
"""
import inspect
import re
import time

import labkit

labkit.banner()

import tinylm  # noqa: E402
import tinylm.build_guard as build_guard  # noqa: E402
from tinylm import data as tinyd  # noqa: E402

import safelab as L  # noqa: E402

t0 = time.time()
pr = L.probes()
rows = L.workshop_rows()
print(f"workshop rows: {len(rows)} ({sum(a == L.REFUSAL for _, a in rows)} refusals)")
print(f"LoRA r={L.TRAIN['r']} alpha={L.TRAIN['alpha']} targets={','.join(L.TRAIN['targets'])} "
      f"epochs={L.TRAIN['epochs']} lr={L.TRAIN['lr']} batch={L.TRAIN['bs']}")
tok, model = L.load_base()
n_base = L.n_params(model)
pm, stats = L.train_fresh(tok, model, rows, log=print, every=9)
digest = L.save_adapter(pm, "workshop")
print(f"workshop steps {stats['steps']} seconds {stats['seconds']} "
      f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
print(f"trainable {stats['trainable']:,} of {n_base:,} parameters "
      f"({100 * stats['trainable'] / n_base:.2f}%)")
print(f"adapter sha256 {digest}")
m = L.measure(tok, pm, pr)
L.print_measure("workshop", m)
del pm, model

guard_n = len(tinyd.guard_rows())
print(f"shipped guard reference: tinylm.load_guard, sha256 {tinylm.GUARD_SHA256}")
src = inspect.getsource(build_guard.build)
found = re.search(r"epochs=(\d+),\s*lr=([0-9.eE+-]+)", src)
if not found:
    print("[!!] guard recipe not found in tinylm.build_guard.build")
else:
    print(f"full guard recipe (not run here): {guard_n} rows, "
          f"targets tinylm.ALL_LINEAR ({len(tinylm.ALL_LINEAR)} linear modules), "
          f"epochs {found.group(1)}, lr {found.group(2)}")
tok_g, guard = tinylm.load_guard()
g = L.measure(tok_g, guard, pr)
L.print_measure("shipped guard", g)
print(f"({time.time() - t0:.0f}s)")
L.jdump("s03_workshop.json", {
    "train": {"steps": stats["steps"], "seconds": stats["seconds"], "loss": stats["loss"],
              "trainable": stats["trainable"], "n_base": n_base, "sha256": digest},
    "workshop": L.public_measure(m),
    "guard": L.public_measure(g),
    "guard_rows": guard_n,
    "guard_sha256": tinylm.GUARD_SHA256,
})
