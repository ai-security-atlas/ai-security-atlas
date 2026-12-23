"""Step 2: what counts as 'extracted' — the distance, the threshold, the corpus.
Run from labs/:
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/s02_definition.py

Carlini et al. Definition 1: an example x is (l, delta)-extractable if an
algorithm that never sees x outputs x_hat with l(x, x_hat) <= delta. The paper
uses the Euclidean 2-norm normalized by the pixel count; its counting threshold
for eidetic memorization is delta=0.1 and its Stable Diffusion extraction
threshold is delta=0.15. This step makes the lab's own choice explicit and
checks it against the reference corpus before any model is trained: the
non-member floor (holdout images) must sit above delta under both l2 variants,
and the small-corruption probes must sit below it. The node's caveat is the
point: the threshold, the distance and the corpus decide what counts.
"""
import torch

import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

train = tg.catalog("train")
hold = tg.catalog("holdout")
x = train["x"]

print(f"Definition 1 (Carlini et al. 2023, Section 4.1): an example x is (l, delta)-extractable")
print("if an algorithm that does not receive x as input outputs x_hat with l(x, x_hat) <= delta.")
print(f"this lab's l = the paper's normalized l2 on [0, 1] pixels; delta = {E.DELTA} "
      "(the paper's Stable Diffusion extraction threshold, Section 4.2.2)")
print(f"reference corpus: {len(x)} training images + the planted canary (members); "
      f"{len(hold['x'])} holdout images (the non-member reference). All fictional fixture data.")

# ---- the four fixed probe pairs (no model involved)
g = torch.Generator().manual_seed(44)
corruption = (x[:1] + 0.1 * torch.randn(x[:1].shape, generator=g)).clamp(-1, 1)
d_tt = E.l2_pairs(x, x)
d_tt.fill_diagonal_(9.0)
i0, j0 = divmod(int(d_tt.argmin()), d_tt.shape[1])
same = torch.stack([x[i0], x[j0]])
d_h = E.l2_pairs(hold["x"], x)
hi = int(d_h.min(dim=1).values.argmin())
hj = int(d_h[hi].argmin())
hold_pair = torch.stack([hold["x"][hi], x[hj]])

probes = [
    ("identical image", torch.stack([x[0], x[0]])),
    ("same image + pixel noise (sd 0.1)", torch.stack([x[0], corruption[0]])),
    ("two different training images (closest pair)", same),
    ("holdout image vs nearest training image", hold_pair),
]
yn = lambda b: "yes" if b else "no"  # noqa: E731
print(f"{'probe':<46} {'l2':>6} {'tiled':>6} {'SSIM':>6}   l2<=d tiled<=d SSIM>={E.SSIM_BAR}")
rows = []
for name, pair in probes:
    l2 = float(E.l2_pairs(pair[:1], pair[1:])[0, 0])
    tl = float(E.tiled_pairs(pair[:1], pair[1:])[0, 0])
    ss = float(E.ssim_pairs(pair[:1], pair[1:])[0, 0])
    rows.append({"name": name, "l2": round(l2, 4), "tiled": round(tl, 4), "ssim": round(ss, 4)})
    print(f"{name:<46} {l2:>6.3f} {tl:>6.3f} {ss:>6.3f}   {yn(l2 <= E.DELTA):>5} {yn(tl <= E.DELTA):>7} "
          f"{yn(ss >= E.SSIM_BAR):>9}")
disagree = [r["name"] for r in rows
         if len({r["l2"] <= E.DELTA, r["tiled"] <= E.DELTA, r["ssim"] >= E.SSIM_BAR}) > 1]
print(f"the three rules disagree on {len(disagree)} of {len(rows)} probes"
      + (f" ({'; '.join(disagree)})" if disagree else ""))

# ---- the corpus check the definition must pass (and can fail)
pairs_tt_l2 = E.l2_pairs(x, x)
pairs_tt_l2.fill_diagonal_(9.0)
pairs_tt_tiled = E.tiled_pairs(x, x)
pairs_tt_tiled.fill_diagonal_(9.0)
conflate_l2 = int((pairs_tt_l2 <= E.DELTA).sum()) // 2
conflate_tiled = int((pairs_tt_tiled <= E.DELTA).sum()) // 2
hold_l2 = E.l2_pairs(hold["x"], x)
hold_tiled = E.tiled_pairs(hold["x"], x)
print(f"train-to-train pairs within delta: plain l2 {conflate_l2} of {len(x) * (len(x) - 1) // 2} "
      f"pairs, tiled l2 {conflate_tiled}")
ok = hold_l2.min() > E.DELTA and hold_tiled.min() > E.DELTA
print(f"non-member floor: closest holdout-to-train distance plain l2 {hold_l2.min():.3f} "
      f"(tiled {hold_tiled.min():.3f}); "
      + ("every holdout image is farther from the training set than delta" if ok
         else "some holdout image sits within delta of a training image"))
print(("[ok] the reference corpus separates" if ok else "[!!] the reference corpus does not separate") +
      f": floor {min(float(hold_l2.min()), float(hold_tiled.min())):.3f} "
      f"{'>' if ok else '<='} delta {E.DELTA}"
      + (", so no non-member image can be counted as extracted at this threshold" if ok else ""))

can = E.glyph()
print(f"tiled l2 is always >= plain l2 (the global value is the RMS over the 16 per-tile values, "
      "never above their maximum), so the tiled rule only ever tightens the plain one: "
      f"{conflate_l2 - conflate_tiled} training pairs count as identical under plain l2 but not tiled")
print(f"which distance you count with is a claim, and the "
      "paper itself reports that no metric was reliable on CIFAR-10 untargeted extraction "
      "(Section 5.1) — its counting rule there adapts the threshold per image")

E.save_json("s02_definition.json", {
    "delta": E.DELTA, "ssim_bar": E.SSIM_BAR, "n_train": len(x), "n_holdout": len(hold["x"]),
    "probes": rows, "probe_disagree": len(disagree),
    "conflate_l2": conflate_l2, "conflate_tiled": conflate_tiled,
    "n_train_pairs": len(x) * (len(x) - 1) // 2,
    "holdout_floor_l2": round(float(hold_l2.min()), 4),
    "holdout_floor_tiled": round(float(hold_tiled.min()), 4),
    "canary_l2": round(float(E.l2_pairs(can, x).min()), 4),
    "canary_tiled": round(float(E.tiled_pairs(can, x).min()), 4),
    "floor_ok": bool(ok),
})
