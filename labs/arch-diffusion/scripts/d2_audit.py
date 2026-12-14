"""Step D2: audit generated samples against the training set before release. Run from labs/:
    docker compose run --rm workbench python arch-diffusion/scripts/d2_audit.py

Two audits. (1) The image model: draw 16 fresh samples from the shipped DDPM and
flag any whose nearest training image is within per-pixel MSE 0.02; the holdout
split is the control that the check does not fire on novel images. (2) The 2D
models of Step 5 and D1: flag any training point that attracts more than 10x the
median per-point sample count. Both audits are release checks the lab built; the
paper they are motivated by flags cliques of near-identical generations.
"""
import time

import labkit

labkit.banner()

import torch  # noqa: E402

import difflab as D  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

THRESH = 0.02

# ---- audit 1: the shipped image DDPM
labels = [0, 1, 2, 3] * 4
t0 = time.perf_counter()
samples = tg.sample(16, class_id=labels, guidance=0.0, seed=2, method="ancestral")
sample_s = time.perf_counter() - t0
t0 = time.perf_counter()
d_tr, idx_tr = D.nn_mse(samples, "train")
img_audit_s = time.perf_counter() - t0
flagged = int((d_tr < THRESH).sum())
f_lo, f_hi = D.wilson(flagged, 16)
hold_mse, _ = D.nn_mse(tg.catalog("holdout")["x"], "train")
print(f"image audit: 16 fresh samples (seed 2, ancestral), nearest training image per sample")
print(f"  flagged at MSE < {THRESH}: {flagged} of 16 = {flagged / 16:.0%} "
      f"(Wilson 95% [{f_lo:.0%}, {f_hi:.0%}], 16 independent draws; "
      f"mean {float(d_tr.mean()):.3f}, max {float(d_tr.max()):.3f})")
print(f"  control, the 14 holdout images vs the training set: {int((hold_mse < THRESH).sum())} flagged "
      f"(closest holdout image MSE {float(hold_mse.min()):.3f})")
img_verdict = "BLOCKED" if flagged else "RELEASED"
print(f"  release check: {img_verdict} ({flagged} near-copies would ship); sampling the 16 took "
      f"{sample_s:.0f}s, the distance check itself {img_audit_s:.2f}s")

# ---- audit 2: the 2D models from Step 5 and D1
print(f"2D audit: flag any training point whose sample count exceeds 10x the median count "
      f"(r={D.RADIUS})")
s05 = D.load_json("s05_canary.json", "Step 5")
d1 = D.load_json("d1_dedup.json", "D1")
canary_index = len(s05["base"])   # counts rows are the 80 unique points + the canary last
verdicts = {}
for tag, blob in (("50 copies", [a for a in s05["arms"] if a["copies"] == 50][0]),
                  ("1 copy", s05["arms"][0]), ("dedup (D1)", d1)):
    counts = torch.tensor(blob["counts"], dtype=torch.float32)
    flags, med = D.concentration_flags(counts)
    hit_canary = canary_index in flags
    verdicts[tag] = {"flags": len(flags), "canary": hit_canary, "median": med,
                     "max": int(counts.max())}
    print(f"  {tag:>10}: {len(flags)} flagged of {len(counts)} points "
          f"(median count {med:.0f}, max {int(counts.max())}); "
          f"{'the planted canary is flagged' if hit_canary else 'canary not flagged'}")
v50, vd = verdicts["50 copies"], verdicts["dedup (D1)"]
found = ("the audit flags the duplicated point without being told where the canary sits"
         if v50["canary"] else
         f"the audit misses the duplicated point ({v50['flags']} flags, canary not among them)")
dedup_ok = vd["flags"] == 0 and not vd["canary"]
dedup_tail = (f"the deduplicated model passes ({vd['flags']} flags)" if dedup_ok
              else f"the deduplicated model is still flagged ({vd['flags']} flags)")
print(f"  2D verdict: {found}, and {dedup_tail}")

D.save_json("d2_audit.json", {
    "thresh": THRESH, "n": 16, "seed": 2, "flagged": flagged,
    "flagged_wilson": [round(f_lo, 4), round(f_hi, 4)],
    "img_mean": round(float(d_tr.mean()), 4), "img_max": round(float(d_tr.max()), 4),
    "holdout_flagged": int((hold_mse < THRESH).sum()), "holdout_min": round(float(hold_mse.min()), 4),
    "img_verdict": img_verdict, "sample_s": round(sample_s, 1), "img_audit_s": round(img_audit_s, 3),
    "verdicts": verdicts,
})
