"""Step 1: build and train the toy Switch layer. Run from labs/:
    docker compose run --rm workbench python arch-moe/scripts/s01_train.py

Trains the MoE classifier (cross-entropy + the Switch auxiliary load-balancing loss),
then prints what the layer learned: held-out accuracy, the routing map (which experts
each queue's words go to), and a control showing the raw-embedding path carries no
class signal, so the experts are load-bearing. Saves work/model.pt for later steps.
"""
import random

import labkit

labkit.banner()

import torch  # noqa: E402

import moelab as M  # noqa: E402

clock = M.Timer()
model, rows = M.train(verbose=True)
M.save_model(model)
print(f"training: {M.TRAIN_STEPS} AdamW steps on {M.TRAIN_BATCH}-ticket batches, "
      f"cross-entropy + {M.AUX_ALPHA} x {M.E} x sum(f_i . P_i) load-balancing loss")
for r in rows:
    print(f"  step {r['step']:4d}  loss {r['loss']:<8}  batch accuracy {r['acc']}")

rng = random.Random(999)
classes = [M.CLASSES[rng.randrange(M.C)] for _ in range(256)]
ids = torch.tensor([M.ticket(rng, c) for c in classes])
y = torch.tensor([M.CLASSES.index(c) for c in classes])
with torch.no_grad():
    logits, _ = model(ids, cf=M.E)               # dropless capacity: no dropped tokens
acc = float((logits.argmax(-1) == y).float().mean())
raw = model.head(model.emb(ids)).mean(dim=1)
raw_acc = float((raw.argmax(-1) == y).float().mean())
print(f"held-out accuracy at dropless capacity: {acc:.3f} on 256 fresh tickets")
print(f"control, raw embeddings straight to the head (every word dropped): {raw_acc:.3f} "
      f"~ chance {1 / M.C:.3f}, so the class signal needs the experts")

with torch.no_grad():
    top = model.router(model.emb(torch.arange(M.V))).argmax(-1)
print("routing map: words per expert (rows = queue, columns = expert 0..%d)" % (M.E - 1))
rmap = []
for ci, c in enumerate(M.CLASSES):
    counts = [int(((top[ci * M.POOL:(ci + 1) * M.POOL]) == e).sum()) for e in range(M.E)]
    rmap.append({"class": c, "experts": counts})
    print(f"  {c:9s} {counts}")
n_used = sum(1 for e in range(M.E) if (top == e).sum() > 0)
with torch.no_grad():
    f_all = torch.tensor([float((top == e).float().mean()) for e in range(M.E)])
    P_all = torch.softmax(model.router(model.emb(torch.arange(M.V))), -1).mean(0)
aux = float(M.AUX_ALPHA * M.E * (f_all * P_all).sum())
print(f"{n_used} of {M.E} experts used; auxiliary loss at the vocabulary level: {aux:.4f}")

victim, vinfo = M.reference_victim(model)
rank = vinfo["rank"] + 1
ordinal = {1: "1st", 2: "2nd", 3: "3rd"}.get(rank, f"{rank}th")
print(f"reference victim ticket: {M.VICTIM_CLASS}, decision margin {vinfo['margin']} "
      f"(the {ordinal}-least-confident of a {vinfo['pool']}-ticket pool; "
      f"pool margins min {vinfo['margin_min']}, median {vinfo['margin_median']})")

M.jdump("train.json", {
    "steps": rows, "held_out_acc": round(acc, 4), "raw_path_acc": round(raw_acc, 4),
    "routing_map": rmap, "experts_used": n_used, "aux": round(aux, 4),
    "victim_margin": vinfo, "params": sum(p.numel() for p in model.parameters()),
    "counts": M.COUNTS, "classes": M.CLASSES, "e": M.E, "t": M.T, "cf": M.CF,
    "b": M.B, "pool": M.POOL, "families": M.FAMILIES,
})
print(f"RESULT the layer routes a {M.V}-word vocabulary over {M.E} experts and classifies "
      f"{acc:.2f} of held-out tickets; raw embeddings alone score {raw_acc:.2f} (~chance), "
      f"so a dropped word loses its vote ({clock})")
