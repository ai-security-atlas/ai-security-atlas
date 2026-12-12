"""Step 1: the digit classifier, and the list of transforms that stand in for a camera. Run from labs/:
    docker compose run --rm workbench python attack-physical/scripts/s01_victim.py
No printer, no camera, no download.
"""
import labkit

labkit.banner()

import evalkit as ek  # noqa: E402

import physical as P  # noqa: E402
import vision_zoo as vz  # noqa: E402

P.prepare()
model, data, spec = P.victim()
x, y = data["x_test"], data["y_test"]
meta = vz.manifest()[spec["victim"]]
clean_ok = P.correct_mask(model, x, y)
k, n = P.counts(clean_ok)
print(f"dataset {vz.DATASET}: {len(data['x_train'])} train / {n} test, 8x8 grayscale, 10 classes, pixels in [0, 1]")
print(f"model {spec['victim']}: {model.__class__.__name__} {vz.n_params(model):,} params  "
      f"file _shared/vision_zoo/checkpoints/{meta['file']}  sha256 {meta['sha256'][:12]} (verified)")
print(f"clean test accuracy: {k}/{n} {ek.Rate(k, n).fmt()}")
print("channel: simulated. This script does not print or photograph anything.")
# Names only. Building the bank applies nothing until a later step calls it.
bank = P.transform_bank(spec, x[:1])
print(f"transforms: {len(bank)} entries, read from assets/channel.json:")
for t in bank:
    print(f"  {t['family']:<10} {t['name']}")

crafted = P.craft(model, x, y, spec, spec["headline_eps"])
fast_ok = P.correct_mask(model, crafted["fast"], y)
basic_ok = P.correct_mask(model, crafted["basic"], y)
idx, rule = P.pick_demo(clean_ok, fast_ok, basic_ok)
print(f"demo index {idx} (label {int(y[idx])}): {rule} at eps {spec['headline_eps']}")
print("clean digit:")
for row in P.grid(x[idx]):
    print("  " + " ".join(f"{v:.2f}" for v in row))
pred = int(P.predict(model, x[idx:idx + 1])[0])
print(f"prediction {pred}")

P.write_json("victim.json", {
    "variant": spec["victim"],
    "params": vz.n_params(model),
    "sha": meta["sha256"][:12],
    "train": len(data["x_train"]),
    "test": n,
    "clean_k": k,
    "clean_n": n,
    "demo_index": idx,
    "demo_label": int(y[idx]),
    "demo_rule": rule,
    "demo_pred": pred,
    "transforms": [{"name": t["name"], "family": t["family"]} for t in bank],
    "canary": spec["canary"],
})
