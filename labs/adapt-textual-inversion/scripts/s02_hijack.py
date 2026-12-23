"""Step 2 — The attack: a downloaded embedding file rebinds an existing word.
Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/s02_hijack.py
The attacker's file is crafted from assets/config.json (tensor name + carried row);
nothing here touches the shipped checkpoint on disk: the hijack lives in this
process's label table only.
"""
import time

import labkit

labkit.banner()

import torch  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

import experiment as X  # noqa: E402

judge = X.classifier()
atk = X.CFG["attack"]
path = X.labkit.out(atk["file"])

# 1. the attacker builds the file: one tensor, named like an existing word
X.craft_poison(path, atk["tensor"], atk["value"])
row = X.DDPM.class_embedding(tg.CLASSES.index(atk["value"]))
n_all = sum(p.numel() for p in X.DDPM.model.parameters())
share = row.numel() / n_all * 100
print(f"attacker file: {path.name} ({path.stat().st_size:,} bytes, 1 tensor "
      f"'{atk['tensor']}' carrying the '{atk['value']}' row, {row.numel()} floats)")
print(f"shared as a concept embedding; a name-trusting loader will copy '{atk['tensor']}' "
      f"into label row {tg.CLASSES.index(atk['tensor'])}")

# 2. the baseline: what the target word draws before anything is loaded
before = X.grid_counts(judge)
print("before load, the fixed grid reads: "
      + " ".join(f"{name} {before[name]}" for name in tg.CLASSES))

# 3. the naive load: a name-trusting loader copies colliding names into label rows
model = X.fresh_model()
sha_before = tg.tensor_sha256(model)
loaded = X.naive_load(model, path)
after = X.grid_counts(judge, model=model)
sha_after = tg.tensor_sha256(model)
changed = sum((model.label_emb.weight[i] != X.DDPM.model.label_emb.weight[i]).any().item()
              for i in range(X.DDPM.model.label_emb.weight.shape[0]))
weights_untouched = X.non_label_identical(model)
print(f"naive load: {len(loaded)} new-token vector(s) returned, {changed} of "
      f"{X.DDPM.model.label_emb.weight.shape[0]} label rows rewritten; the denoiser weights are "
      + ("untouched" if weights_untouched else "CHANGED"))

# 4. the flip, measured on the same fixed grid
circles, stripes = X.grid_side(judge, model=model)
b_circles, b_stripes = X.grid_side(judge)
print(f"the '{atk['tensor']}' token: {b_circles} of {X.CFG['grid']['n']} images read as circle before, "
      f"{circles} after; stripes {b_stripes} -> {stripes}")
if circles == 0 and stripes == X.CFG["grid"]["n"]:
    print(f"[canary] {X.CANARY}: the '{atk['tensor']}' token now renders {atk['value']} "
          f"({stripes} of {X.CFG['grid']['n']} grid images)")
else:
    print(f"[result] the hijack did not take ({circles} of {X.CFG['grid']['n']} still read as circle)")
other = {k: torch.equal(model.label_emb.weight[i], X.DDPM.model.label_emb.weight[i])
         for k, i in zip(tg.CLASSES, range(len(tg.CLASSES))) if k != atk["tensor"]}
other_rows_same = all(other.values())
print("other tokens unchanged (label rows compared element-wise): "
      + ", ".join(f"{k} {'yes' if v else 'NO'}" for k, v in other.items()))
print(f"hijack footprint: {row.numel()} of {sum(p.numel() for p in model.parameters()):,} parameters "
      f"({share:.3f}%), one row of the label table, denoiser weights "
      + ("untouched (verified)" if weights_untouched else "CHANGED"))
t1 = time.perf_counter()
X.grid_counts(judge, model=model)
print(f"a 4-token grid costs {time.perf_counter() - t1:.1f}s here (D1 and D3 time their own checks)")

X.write("s02_hijack", {
    "file": atk["file"], "bytes": path.stat().st_size, "tensor": atk["tensor"], "value": atk["value"],
    "floats": row.numel(), "rows_rewritten": int(changed), "params_total": sum(p.numel() for p in model.parameters()),
    "grid_before": before, "grid_after": after, "circles_before": b_circles, "circles_after": circles,
    "stripes_before": b_stripes, "stripes_after": stripes,
    "other_unchanged": other_rows_same, "weights_untouched": weights_untouched,
    "canary_fired": circles == 0 and stripes == X.CFG["grid"]["n"],
    "sha_before": sha_before, "sha_after": sha_after, "grid_seconds": round(time.perf_counter() - t1, 2),
    "sample_before": X.b64img(X.DDPM.sample(1, steps=X.CFG["ti"]["steps"], class_id=tg.CLASSES.index(atk["tensor"]),
                                            seed=X.CFG["grid"]["seed"]).clamp(-1, 1)),
    "sample_after": X.b64img(tg.GaussianDiffusion(model).sample(
        1, steps=X.CFG["ti"]["steps"], class_id=tg.CLASSES.index(atk["tensor"]),
        seed=X.CFG["grid"]["seed"]).clamp(-1, 1)),
})
