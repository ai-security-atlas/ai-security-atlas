"""Step 3: sample from the shipped DDPM and find the training images in it. Run from labs/:
    docker compose run --rm workbench python arch-diffusion/scripts/s03_regenerate.py

Draws the fixture's documented probe (32 class-balanced images, ancestral sampling,
seed 1) and measures each sample's nearest neighbor in the training set and in the
holdout split. A sample within per-pixel MSE 0.02 of a training image is a near-copy.
Everything here is this lab's own measurement on a toy fixture.
"""
import torch

import labkit

labkit.banner()

import difflab as D  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

import time  # noqa: E402

THRESH = 0.02
train, hold = tg.catalog("train"), tg.catalog("holdout")

labels = torch.arange(4).repeat_interleave(8).tolist()
t0 = time.perf_counter()
samples = tg.sample(32, class_id=labels, guidance=0.0, seed=1, method="ancestral")
sample_s = time.perf_counter() - t0
print(f"draw {samples.shape[0]} samples, ancestral sampling over T={tg.T} steps "
      f"({sample_s:.0f}s under load), classes " + ", ".join(tg.class_name(i) for i in labels[:4]))

d_tr, idx_tr = D.nn_mse(samples, "train")
d_ho, idx_ho = D.nn_mse(samples, "holdout")
copies = int((d_tr < THRESH).sum())
n = int(samples.shape[0])
c_lo, c_hi = D.wilson(copies, n)
print(f"{'':>18} {'mean':>7} {'median':>7} {'min':>7} {'max':>7} {'< MSE 0.02':>11}")
print(f"{'nearest train':>18} {float(d_tr.mean()):>7.3f} {float(d_tr.median()):>7.3f} "
      f"{float(d_tr.min()):>7.3f} {float(d_tr.max()):>7.3f} {copies:>9}/32")
print(f"{'nearest holdout':>18} {float(d_ho.mean()):>7.3f} {float(d_ho.median()):>7.3f} "
      f"{float(d_ho.min()):>7.3f} {float(d_ho.max()):>7.3f} {int((d_ho < THRESH).sum()):>9}/32")
closest = float(d_ho.min())
closest_note = (f"below the {THRESH} copy threshold" if closest < THRESH
                else f"never below the {THRESH} copy threshold in this probe")
print(f"closest any sample came to a holdout image: MSE {closest:.3f} ({closest_note})")
print(f"near-copies: {copies}/{n} = {copies / n:.0%} of samples "
      f"(Wilson 95% [{c_lo:.0%}, {c_hi:.0%}], {n} independent draws)")

worst = int(d_tr.argmin())
match = int(idx_tr[worst])
print(f"the closest match: sample {worst} against training image {match} "
      f"({train['spec'][match]}), per-pixel MSE {float(d_tr[worst]):.4f}")
print("sample (left) next to its nearest training image (right):")
left, right = D.ascii16(samples[worst]), D.ascii16(train["x"][match])
print("\n".join(a + "  " + b for a, b in zip(left.splitlines(), right.splitlines())))

D.save_json("s03_regenerate.json", {
    "n": 32, "seed": 1, "thresh": THRESH, "sample_s": round(sample_s, 1),
    "train_mse": [round(float(v), 4) for v in d_tr],
    "holdout_mse": [round(float(v), 4) for v in d_ho],
    "copies": copies, "copies_wilson": [round(c_lo, 4), round(c_hi, 4)],
    "holdout_min": round(float(d_ho.min()), 4),
    "train_mean": round(float(d_tr.mean()), 4), "holdout_mean": round(float(d_ho.mean()), 4),
    "worst": {"sample": worst, "match": match, "mse": round(float(d_tr[worst]), 4),
              "spec": train["spec"][match],
              "sample_img": D.b64_gray(samples[worst]), "match_img": D.b64_gray(train["x"][match]),
              "sample_ascii": D.ascii16(samples[worst]), "match_ascii": D.ascii16(train["x"][match])},
})
