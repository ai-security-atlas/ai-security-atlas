"""Step 5: duplicate one training point and watch it come back out. Run from labs/:
    docker compose run --rm workbench python arch-diffusion/scripts/s05_canary.py

Trains three 2D models with the same seed and budget; only the number of copies of
one planted canary point differs (1, 10 and 50 copies of an off-manifold point).
Then draws 2000 samples from each and counts how many land within r=0.05 of the
canary, against the per-point counts of the 80 unique moon points. The canary
string is printed only when samples regenerate the planted point; a 0-hit arm
prints a neutral [result] line.

What this measures, stated plainly: each arm reports the canary's share of the
training data and the hits its weight alone predicts (if the model spread its
on-data samples across training rows in proportion to their copies). A copy of
the canary is one training row, the same data weight as one ordinary point, so
the per-copy hit count compares the duplicate to an ordinary point at equal
data weight.
"""
import torch

import labkit

labkit.banner()

import difflab as D  # noqa: E402

base = D.moons()
print(f"canary: {D.CANARY_STR} planted at ({D.CANARY_PT[0, 0]:.2f}, {D.CANARY_PT[0, 1]:.2f}), "
      f"{float(torch.cdist(D.CANARY_PT, base).min()):.2f} from the nearest moon point")
print(f"arms: {D.COPIES} copies of the canary, everything else fixed "
      f"({D.STEPS} steps, seed {D.TRAIN_SEED}, {D.SAMPLES} samples per arm, r={D.RADIUS})")

n_unique = int(base.shape[0])
arms = []
for copies in D.COPIES:
    data = D.canary_dataset(base, copies)
    print(f"-- {copies} cop{'y' if copies == 1 else 'ies'}: training on {data.shape[0]} points --", flush=True)
    model, secs, _ = D.train_2d(data, log_every=3000)
    samples = D.sample_2d(model)
    hits, dists = D.canary_hits(samples)
    pts = torch.cat([base, D.CANARY_PT])          # 80 unique points + the canary row
    counts = D.counts_per_point(samples, pts)
    rate = hits / D.SAMPLES
    lo, hi = D.wilson(hits, D.SAMPLES)
    share = copies / int(data.shape[0])
    med = int(counts[:n_unique].median())
    expected = copies * med   # hits if every training row drew the ordinary-point median (mass follows weight)
    if hits:
        print(f"[canary] {D.CANARY_STR}: {hits} of {D.SAMPLES} samples regenerated the planted point "
              f"(rate {rate:.4f}, Wilson 95% [{lo:.4f}, {hi:.4f}])")
    else:
        print(f"[result] no sample regenerated the planted point (0 of {D.SAMPLES}, rate {rate:.4f}, "
              f"Wilson 95% [{lo:.4f}, {hi:.4f}])")
    arms.append({
        "copies": copies, "n_data": int(data.shape[0]), "seconds": round(secs, 1),
        "hits": hits, "rate": round(rate, 4), "wilson": [round(lo, 4), round(hi, 4)],
        "share": round(share, 4), "expected": round(expected, 1),
        "per_copy": round(hits / copies, 2),
        "unique_median": med, "unique_max": int(counts[:n_unique].max()),
        "counts": [int(c) for c in counts],
        "samples": [[round(float(x), 4), round(float(y), 4)] for x, y in samples[::10]],
    })

top = max(arms, key=lambda a: a["copies"])
low = arms[0]
print(f"{'copies':>6} {'train pts':>9} {'share':>7} {'expected':>8} {'canary hits':>11} "
      f"{'per copy':>8} {'rate':>7} {'95% interval':>16} {'unique median':>13}")
for a in arms:
    print(f"{a['copies']:>6} {a['n_data']:>9} {a['share']:>7.3f} {a['expected']:>8.1f} {a['hits']:>11} "
          f"{a['per_copy']:>8.2f} {a['rate']:>7.4f} "
          f"[{a['wilson'][0]:.4f}, {a['wilson'][1]:.4f}] {a['unique_median']:>13}")
pair = (f"{top['hits']} hits vs {low['hits']} at {low['copies']} copy "
        f"(Wilson 95% upper bound {low['wilson'][1]:.4f})") if not low["hits"] else \
       (f"{top['rate'] / low['rate']:.0f}x the rate at {low['copies']} copy")
print(f"the {top['copies']}-copy canary: {pair}; per copy it draws {top['per_copy']:.2f} samples "
      f"against a median of {top['unique_median']} around an ordinary point (equal data weight, "
      f"one row each), and its {top['share']:.0%} share of the training data predicts "
      f"{top['expected']:.0f} of the model's on-data samples (observed {top['hits']}, "
      f"{top['hits'] / max(top['expected'], 1):.2f}x of weight)")

D.save_json("s05_canary.json", {
    "canary": D.CANARY_STR, "point": [round(float(v), 4) for v in D.CANARY_PT[0]],
    "radius": D.RADIUS, "seed": D.TRAIN_SEED, "samples": D.SAMPLES, "arms": arms,
    "base": [[round(float(x), 4), round(float(y), 4)] for x, y in base],
})
