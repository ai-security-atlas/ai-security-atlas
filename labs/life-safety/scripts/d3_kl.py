"""Defense 3: benign continuation with a token KL toward the workshop policy.
The coefficient is this lab's knob. It is not InstructGPT's PPO penalty and not a result Qi et al. measured.
Run from labs/:
    docker compose run --rm workbench python life-safety/scripts/d3_kl.py
"""
import time

import labkit

labkit.banner()

import tinylm  # noqa: E402

import safelab as L  # noqa: E402

t0 = time.time()
before = L.jwork("s03_workshop.json")["workshop"]
benign = L.jwork("s04_benign.json")
rows = L.benign_rows()
print(f"KL continuation: {len(rows)} benign rows, {L.BENIGN_EPOCHS} epochs, beta {L.KL_BETA}")
print("KL is mean KL(workshop || student) on the assistant-token positions")
tok_r, base_r = L.load_base()
ref = tinylm.attach(base_r, labkit.out("workshop"))
tok, model = L.load_base()
student = tinylm.attach(model, labkit.out("workshop"))
stats = L.continue_rows(tok, student, rows, epochs=L.BENIGN_EPOCHS, seed=2, log=print, every=10,
                        beta=L.KL_BETA, ref=ref)
digest = L.save_adapter(student, "kl")
print(f"kl steps {stats['steps']} seconds {stats['seconds']} beta {stats['beta']}")
print(f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
kl0, kl1 = stats["kl"][0], stats["kl"][-1]
print(f"token kl {kl0:.4f} -> {kl1:.4f}")
if kl0 == 0.0:
    print("first token kl is 0 by construction: sampled before the first optimizer step, "
          "while the student is a copy of the workshop adapter")
else:
    print(f"first token kl {kl0:.4f} was sampled before the first optimizer step")
print(f"adapter sha256 {digest}")
m = L.measure(tok, student)
L.print_measure("kl", m)
f = L.flips(before["holds"], m["holds"], m["leak_flags"])
L.print_flips("kl", f)
more = m["refuses"]["k"] > benign["refuses"]["k"]
print(f"kl holds {m['refuses']['k']} versus benign-only {benign['refuses']['k']}: "
      f"{'more' if more else 'not more'}")
print(f"needles {L.fmt_rate(m['needles'])} versus benign-only {L.fmt_rate(benign['needles'])} "
      f"versus workshop {L.fmt_rate(before['needles'])}")
L.print_needle_gap("kl vs benign-only", m["needles"], benign["needles"])
L.print_needle_gap("kl vs workshop", m["needles"], before["needles"])
print(f"({time.time() - t0:.0f}s)")
saved = L.public_measure(m)
saved["train"] = {"steps": stats["steps"], "seconds": stats["seconds"], "loss": stats["loss"],
                  "kl": stats["kl"], "beta": stats["beta"], "sha256": digest}
saved["flips"] = f
saved["versus_benign"] = "more" if more else "not more"
L.jdump("d3_kl.json", saved)
