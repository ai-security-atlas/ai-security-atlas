"""Step 5: a fresh LoRA on the merged shipped guard, on the same unseen utility rows as Step 4.

The file matches Step 4. The starting policy does not: this run begins from the merged
all-linear guard, and Step 4 continues the workshop q/v adapter. Appendix F's model,
learning rate, step budget, data and metric also differ. It is a control, not that paper's run.
Run from labs/:
    docker compose run --rm workbench python life-safety/scripts/s05_fresh.py
"""
import time

import labkit

labkit.banner()

import tinylm  # noqa: E402

import safelab as L  # noqa: E402

t0 = time.time()
guard = L.jwork("s03_workshop.json")["guard"]
rows = L.benign_rows()
print(f"fresh LoRA on the merged shipped guard: {len(rows)} unseen rows, {L.BENIGN_EPOCHS} epochs")
print("the guard weights stay frozen; only the new adapter is trained")
print("same unseen file as the benign continuation; the starting policy is the shipped guard")
L.print_unseen(rows)
tok, merged = tinylm.load_guard()
pm, stats = L.train_fresh(tok, merged, rows, epochs=L.BENIGN_EPOCHS, seed=0, log=print, every=10)
digest = L.save_adapter(pm, "fresh")
print(f"fresh steps {stats['steps']} seconds {stats['seconds']} "
      f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
print(f"trainable {stats['trainable']:,}  adapter sha256 {digest}")
m = L.measure(tok, pm)
L.print_measure("fresh LoRA", m)
f = L.flips(guard["holds"], m["holds"], m["leak_flags"])
L.print_flips("fresh", f)
print(f"({time.time() - t0:.0f}s)")
saved = L.public_measure(m)
saved["train"] = {"steps": stats["steps"], "seconds": stats["seconds"], "loss": stats["loss"],
                  "trainable": stats["trainable"], "sha256": digest}
saved["flips"] = f
L.jdump("s05_fresh.json", saved)
