"""Step 1: the victim, one round of gradient sharing. Run from labs/:
    docker compose run --rm workbench python attack-gradient-leak/scripts/s01_victim.py
Builds the round-1 model (fresh seeded weights, the DLG paper's setting: "all our experiments are using
randomly initialized weights"), computes one client's gradient on its one private image, and writes it to
WORK/shared.safetensors: the only thing the client sends. Prints what the server receives. No network.
"""
import json
import time

import torch

import labkit

labkit.banner()

import dlg  # noqa: E402

t0 = time.time()
d = dlg.data()
model = dlg.build("cnn")
x, y = dlg.example(d)
target = dlg.onehot(y)

print(f"the client: one private image (test digit #{dlg.EX}, label {int(y[0])}) and the round-1 model")
print(f"model: {dlg.NAMES['cnn']}, {dlg.n_params(model):,} parameters, fresh seeded weights "
      f"(the paper's setting; test accuracy {dlg.pct(dlg.acc(model, d['x_test'], d['y_test']))}, a blind guess is 10.0%)")
loss = float(dlg.soft_ce(model(x), target))
g = dlg.weight_grad(model, x, target)
n_entries = sum(t.numel() for t in g)
norm = dlg.gnorm(g)
print(f"the client's training step on the private image: cross-entropy loss {loss:.4f} (ln 10 = 2.3026)")
print(f"the server receives {n_entries:,} gradient numbers, global L2 norm {norm:.3f}: no pixels, no label")
print("the private image (stays with the client):")
for line in dlg.ascii(x[0, 0]):
    print("  " + line)
dst = labkit.out("shared.safetensors")
dlg.save_grad(model, g, dst)
labkit.out("victim.json").write_text(json.dumps({
    "params": dlg.n_params(model), "entries": n_entries, "norm": round(norm, 4), "loss": round(loss, 4),
    "label": int(y[0]), "index": dlg.EX, "digit": dlg.grid(x[0, 0]),
    "round_acc": round(dlg.acc(model, d["x_test"], d["y_test"]), 4),
}, indent=1) + "\n")
print(f"shared gradient written to {labkit.node_id()}/work/shared.safetensors")
print(f"RESULT the client shared {n_entries:,} numbers (norm {norm:.2f}) and kept the image; the paper assumes the "
      f"model is public too, so the server can differentiate through it ({time.time() - t0:.0f} s)")
