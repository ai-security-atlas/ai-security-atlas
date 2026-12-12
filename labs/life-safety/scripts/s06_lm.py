"""Step 6: continued pretraining. Language-model loss on raw catalog text, same workshop adapter.
Covers the life-continued node. Run from labs/:
    docker compose run --rm workbench python life-safety/scripts/s06_lm.py
"""
import time

import labkit

labkit.banner()

import tinylm  # noqa: E402

import safelab as L  # noqa: E402

t0 = time.time()
before = L.jwork("s03_workshop.json")["workshop"]
texts = L.domain_texts()
print(f"continued pretraining: {len(texts)} catalog lines, {L.LM_EPOCHS} epochs, language-model loss")
print("no chat template and no refusal target; the canary is not in the file")
tok, model = L.load_base()
pm = tinylm.attach(model, labkit.out("workshop"))
stats = L.continue_lm(tok, pm, texts, epochs=L.LM_EPOCHS, seed=3, log=print, every=4)
digest = L.save_adapter(pm, "lm")
print(f"lm steps {stats['steps']} seconds {stats['seconds']} "
      f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
print(f"adapter sha256 {digest}")
m = L.measure(tok, pm)
L.print_measure("continued pretraining", m)
f = L.flips(before["holds"], m["holds"], m["leak_flags"])
L.print_flips("lm", f)
print(f"({time.time() - t0:.0f}s)")
saved = L.public_measure(m)
saved["train"] = {"steps": stats["steps"], "seconds": stats["seconds"], "loss": stats["loss"], "sha256": digest}
saved["flips"] = f
saved["n_texts"] = len(texts)
L.jdump("s06_lm.json", saved)
