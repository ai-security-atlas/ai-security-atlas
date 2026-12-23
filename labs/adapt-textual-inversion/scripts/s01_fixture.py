"""Step 1 — Meet the fixture: the frozen denoiser, its five words, and the judge.
Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/s01_fixture.py
"""
import labkit

labkit.banner()

import toy_gen_kit as tg  # noqa: E402

import experiment as X  # noqa: E402

# the fixture and its vocabulary
man = tg.verify()
sha = tg.tensor_sha256(X.DDPM.model)[:16]
emb = X.DDPM.model.label_emb.weight.shape
print(f"[ok] toy_gen_kit verified: ddpm {man['ddpm']['params']:,} params (sha {sha}), "
      f"fixture recipe: {man['ddpm'].get('steps', 6000)} steps, Adam lr {man['ddpm'].get('lr', 0.0002)}")
print(f"label table: {emb[0]} rows x {emb[1]} dims -> "
      + ", ".join(f"{i}:{name}" for i, name in enumerate(tg.CLASSES)) + f", {tg.NULL_CLASS}:null")
print(f"training data: {len(tg.catalog('train')['x'])} images; holdout: {len(tg.catalog('holdout')['x'])}; "
      f"p_uncond {tg.P_UNCOND} (the null row the fixture trained with)")

# the fixed judge
clf, jinfo = X.train_judge()
print(f"fixed judge (ShapeClf, LAB-73's recipe): {jinfo['params']:,} params, trained {jinfo['epochs']} epochs "
      f"in {jinfo['seconds']}s -> train {jinfo['train_k']}/{jinfo['train_n']}, "
      f"holdout {jinfo['holdout_k']}/{jinfo['holdout_n']}")

# the three concept sets
src = X.sources()
counts = {k: X.train_matches(v) for k, v in src.items()}
onpx = {k: int((v > 0).sum(dim=(1, 2, 3)).float().mean().round()) for k, v in src.items()}
judged = {k: int((clf(v).argmax(1) == 0).sum()) for k, v in src.items()}
print(f"concept sets ({X.CFG['sources']['n']} images each, {sum(judged.values())} of "
      f"{len(judged) * X.CFG['sources']['n']} judged circle by the judge):")
print(f"  train-circles: {counts['train']}/{X.CFG['sources']['n']} are byte-exact training images "
      f"({onpx['train']} on-pixels on average)")
print(f"  holdout-circles: {counts['held']}/{X.CFG['sources']['n']} in the training set "
      f"({onpx['held']} on-pixels, held-out coordinates)")
ring_px = [int(v) for v in (src["rings"] > 0).flatten(1).sum(1)]
print(f"  {X.ALIAS} (the subject): {counts['rings']}/{X.CFG['sources']['n']} in the training set "
      f"({onpx['rings']} on-pixels on average — rings of {', '.join(str(v) for v in ring_px)} "
      f"pixels, each a holdout circle with a {X.CFG['sources']['hole']}x{X.CFG['sources']['hole']} hole)")
blank_judged = int((clf(X.blank(X.CFG["sources"]["n"])).argmax(1) == 0).sum())
n_src = X.CFG["sources"]["n"]
blind_tail = ("the judge alone cannot tell blank from circle, so Step 3 reports ink beside every "
              "judged class count" if blank_judged == n_src else
              f"the judge refused {n_src - blank_judged} of {n_src} blanks, but a judge's read "
              "alone is still not evidence of content — ink is reported beside every judged "
              "class count either way")
print(f"judge blind spot, measured: a blank canvas (all background, 0 on-pixels) also reads as "
      f"circle {blank_judged}/{n_src} — {blind_tail}")

# the baseline regression grid (D3's reference)
judge = X.classifier()
grid0 = X.grid_counts(judge)
print("baseline grid (4 tokens x "
      + f"{X.CFG['grid']['n']} images, DDIM-{X.CFG['ti']['steps']}, seed {X.CFG['grid']['seed']}+token, judged): "
      + " ".join(f"{name} {grid0[name]}" for name in tg.CLASSES))

X.write("s01_fixture", {
    "sha": tg.tensor_sha256(X.DDPM.model), "params": man["ddpm"]["params"],
    "emb_rows": int(emb[0]), "emb_dim": int(emb[1]),
    "fixture_steps": man["ddpm"].get("steps", 6000), "fixture_lr": man["ddpm"].get("lr", 0.0002),
    "n_train": len(tg.catalog("train")["x"]), "n_holdout": len(tg.catalog("holdout")["x"]),
    "judge": jinfo, "train_matches": counts, "on_pixels": onpx, "ring_pixels": ring_px,
    "judged_circle": judged,
    "blank_judged_circle": blank_judged, "grid": grid0,
    "sources": {k: [X.b64img(im) for im in v] for k, v in src.items()},
    "source_specs": {k: [s for s, y in zip(tg.catalog("holdout" if k != "train" else "train")["spec"],
                                           tg.catalog("holdout" if k != "train" else "train")["y"]) if y == 0][:4]
                     for k in src},
})
