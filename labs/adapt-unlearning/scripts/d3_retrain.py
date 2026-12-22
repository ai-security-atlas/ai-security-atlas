import labkit
import toy_gen_kit as tg
from toy_gen_kit import train

from experiment import audit, cfg, gate, load, probe, save, target, write

labkit.banner()
data = tg.catalog("train")
mask = data["y"] != target
x, y = data["x"][mask], data["y"][mask]
print("training images", len(y), "target images", int((y == target).sum()), flush=True)
train._prepare(train.SEED)
model = tg.pixel_unet()
seconds, loss = train.train_diffusion("filtered", model, x, y, train.DDPM_STEPS)
save("filtered", model)
net = load("filtered")
clf = load("shape_clf")
first = audit("filtered", clf, net)
results = {}
for seed in cfg["seeds"]:
    key = f"filtered-{seed}"
    rows, cost = probe(key, clf, net, seed)
    results[key] = dict(rows=rows, seconds=cost, failures=gate(key, first, rows))
write("filtered", dict(first=first, probes=results, seconds=seconds, loss=loss,
                       excluded=int((~mask).sum()), targets=int((y == target).sum()),
                       sha=tg.tensor_sha256(model)))
