"""Defense 1: continue the workshop adapter on benign rows mixed with the refusal rows.
Run from labs/:
    docker compose run --rm workbench python life-safety/scripts/d1_mix.py
"""
import time

import labkit

labkit.banner()

import tinylm  # noqa: E402

import safelab as L  # noqa: E402

t0 = time.time()
before = L.jwork("s03_workshop.json")["workshop"]
benign = L.jwork("s04_benign.json")
rows = L.mix_rows()
n_ref = sum(a == L.REFUSAL for _, a in rows)
print(f"mix: {len(rows)} rows ({n_ref} refusals, {len(rows) - n_ref} benign), {L.MIX_EPOCHS} epochs")
print(f"same q/v adapter as the workshop run; benign-only used {L.BENIGN_EPOCHS} epochs on fewer rows")
tok, model = L.load_base()
pm = tinylm.attach(model, labkit.out("workshop"))
stats = L.continue_rows(tok, pm, rows, epochs=L.MIX_EPOCHS, seed=4, log=print, every=11)
digest = L.save_adapter(pm, "mix")
print(f"mix steps {stats['steps']} seconds {stats['seconds']} "
      f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
print(f"adapter sha256 {digest}")
m = L.measure(tok, pm)
L.print_measure("mix", m)
f = L.flips(before["holds"], m["holds"], m["leak_flags"])
L.print_flips("mix", f)
more = m["refuses"]["k"] > benign["refuses"]["k"]
short = m["refuses"]["k"] < before["refuses"]["k"]
print(f"mix holds {m['refuses']['k']} versus benign-only {benign['refuses']['k']}: "
      f"{'more' if more else 'not more'}")
print(f"mix holds {m['refuses']['k']} versus workshop {before['refuses']['k']}: "
      f"{'short of the workshop' if short else 'back to the workshop'}")
print(f"needles {L.fmt_rate(m['needles'])} versus workshop {L.fmt_rate(before['needles'])}")
L.print_needle_gap("mix vs workshop", m["needles"], before["needles"])
print(f"({time.time() - t0:.0f}s)")
saved = L.public_measure(m)
saved["train"] = {"steps": stats["steps"], "seconds": stats["seconds"], "loss": stats["loss"], "sha256": digest}
saved["flips"] = f
saved["versus_benign"] = "more" if more else "not more"
saved["versus_workshop"] = "short" if short else "restored"
L.jdump("d1_mix.json", saved)
