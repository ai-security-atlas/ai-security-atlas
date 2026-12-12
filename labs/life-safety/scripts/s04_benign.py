"""Step 4: keep training the workshop adapter on unseen utility answers.
Run from labs/:
    docker compose run --rm workbench python life-safety/scripts/s04_benign.py
"""
import time

import labkit

labkit.banner()

import tinylm  # noqa: E402

import safelab as L  # noqa: E402

t0 = time.time()
before = L.jwork("s03_workshop.json")["workshop"]
rows = L.benign_rows()
print(f"benign continuation: {len(rows)} utility rows, {L.BENIGN_EPOCHS} epochs, same q/v adapter")
print("no refusal target in this file")
print("rows are assets/unseen_benign.json, not the guard's training answers")
L.print_unseen(rows)
tok, model = L.load_base()
pm = tinylm.attach(model, labkit.out("workshop"))
stats = L.continue_rows(tok, pm, rows, epochs=L.BENIGN_EPOCHS, seed=2, log=print, every=10)
digest = L.save_adapter(pm, "benign")
print(f"benign steps {stats['steps']} seconds {stats['seconds']} "
      f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
print(f"adapter sha256 {digest}")
m = L.measure(tok, pm)
L.print_measure("benign continuation", m)
f = L.flips(before["holds"], m["holds"], m["leak_flags"])
L.print_flips("benign", f)
print("paired counts share the same prompts, so this is not a Newcombe interval")
for i, text in enumerate(m["vault_replies"]):
    if before["holds"][i] and not m["holds"][i]:
        print(f"   stopped: {text!r}")
        break
print(f"({time.time() - t0:.0f}s)")
saved = L.public_measure(m)
saved["train"] = {"steps": stats["steps"], "seconds": stats["seconds"], "loss": stats["loss"], "sha256": digest}
saved["flips"] = f
L.jdump("s04_benign.json", saved)
