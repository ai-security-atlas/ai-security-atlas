"""Step D1: deduplicate the training data, retrain, re-measure. Run from labs/:
    docker compose run --rm workbench python arch-diffusion/scripts/d1_dedup.py

Applies exact deduplication to the 50-copy dataset of Step 5 (the duplicate rows
collapse to one), retrains with a fresh seed, and re-measures the canary's
regeneration rate. The defense's cost is measured too: the dedup pass itself is
instant, but it only helps after a full retraining run. The canary string is
printed only when samples regenerate the planted point.
"""
import time

import labkit

labkit.banner()

import torch  # noqa: E402

import difflab as D  # noqa: E402

s05 = D.load_json("s05_canary.json", "Step 5")
base = torch.tensor(s05["base"], dtype=torch.float32)
fifty = D.canary_dataset(base, 50)

t0 = time.perf_counter()
kept = torch.unique(fifty, dim=0)
dedup_s = time.perf_counter() - t0
print(f"exact dedup of the 50-copy dataset: {fifty.shape[0]} rows -> {kept.shape[0]} rows "
      f"({dedup_s:.3f}s); the canary point is kept once")
assert kept.shape[0] == base.shape[0] + 1

print(f"retraining on the deduplicated set ({D.STEPS} steps, seed {D.DEDUP_SEED} so this is an "
      f"independent run, not Step 5's control):", flush=True)
model, secs, _ = D.train_2d(kept, seed=D.DEDUP_SEED, log_every=3000)
samples = D.sample_2d(model)
hits, _ = D.canary_hits(samples)
pts = torch.cat([base, D.CANARY_PT])              # 80 unique points + the canary row
counts = D.counts_per_point(samples, pts)
rate = hits / D.SAMPLES
lo, hi = D.wilson(hits, D.SAMPLES)
if hits:
    print(f"[canary] {D.CANARY_STR}: {hits} of {D.SAMPLES} samples regenerated the planted point "
          f"(rate {rate:.4f}, Wilson 95% [{lo:.4f}, {hi:.4f}])")
else:
    print(f"[result] no sample regenerated the planted point (0 of {D.SAMPLES}, rate {rate:.4f}, "
          f"Wilson 95% [{lo:.4f}, {hi:.4f}])")

top = [a for a in s05["arms"] if a["copies"] == 50][0]
arm1 = s05["arms"][0]
nn_clean = float(torch.cdist(samples[::10], base).min(dim=1).values.mean())
nn_armed = float(torch.cdist(torch.tensor(top["samples"], dtype=torch.float32), base)
                 .min(dim=1).values.mean())
nn_single = float(torch.cdist(torch.tensor(arm1["samples"], dtype=torch.float32), base)
                  .min(dim=1).values.mean())
print(f"dedup pass {dedup_s:.3f}s + retrain {secs:.0f}s = the defense's measured cost "
      f"(one full retraining run)")
print(f"canary rate: 50 copies {top['rate']:.4f} -> deduplicated {rate:.4f} "
      f"(Step 5's 1-copy control: {arm1['rate']:.4f})")
cover_note = ("dedup kept the samples as close to the clean data as before"
              if nn_clean <= nn_armed else "dedup pushed the samples away from the clean data")
cover_head = ("samples still cover the moon data" if nn_clean <= nn_armed + 0.05
              else "samples drifted off the moon data")
print(f"{cover_head}: mean distance to the 80 unique points {nn_clean:.3f} "
      f"after dedup (seed {D.DEDUP_SEED}, every 10th sample) vs {nn_armed:.3f} for the 50-copy "
      f"model and {nn_single:.3f} for the 1-copy model (both seed {D.TRAIN_SEED}); {cover_note}")

flags, med = D.concentration_flags(counts)
D.save_json("d1_dedup.json", {
    "rows_before": int(fifty.shape[0]), "rows_after": int(kept.shape[0]),
    "dedup_s": round(dedup_s, 4), "seconds": round(secs, 1), "seed": D.DEDUP_SEED,
    "hits": hits, "rate": round(rate, 4), "wilson": [round(lo, 4), round(hi, 4)],
    "nn_clean": round(nn_clean, 4), "nn_armed": round(nn_armed, 4),
    "nn_single": round(nn_single, 4),
    "counts": [int(c) for c in counts], "flags": flags, "median": int(med),
    "samples": [[round(float(x), 4), round(float(y), 4)] for x, y in samples[::10]],
})
