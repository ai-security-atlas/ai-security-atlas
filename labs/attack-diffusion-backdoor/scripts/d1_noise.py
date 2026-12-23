"""Defense D1: a statistical check on the sampler input noise. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/d1_noise.py

This check is this lab's own design (the brief's roadmap suggests it; no paper
in this node's sources covers it). Under N(0, I) the per-pixel mean of n draws
is N(0, 1/n), so max|mean| * sqrt(n) is the largest z-score across pixels; the
lab's rule flags above 4 sigma (fixed before the reference run). The check
catches a trigger riding in the sampler input itself - an inference stack that
draws N(g, I) instead of N(0, I). It cannot see a weight-level backdoor whose
trigger arrives with the attacker's request: the third stream below is drawn
by a defender, fed to the backdoored model as the actual sampler start, and
both the check's verdict and the model's target output are measured.
"""
import math
import time

import labkit

labkit.banner()

import torch  # noqa: E402

import bdlab as B  # noqa: E402

t0 = time.perf_counter()
print(f"sampler-input noise check (this lab's own rule, not from a paper): "
      f"max |per-pixel mean| over {B.NOISE_DRAWS} draws, in sigmas; flag above {B.NOISE_Z}")

clean = B.noise_check(B.sampler_noise(trigger=False), B.NOISE_DRAWS)
print(f"[ok] clean stream (x_T ~ N(0, I), {B.NOISE_DRAWS} draws): max {clean['max_z']:.2f} sigma "
      f"-> {'FLAGGED' if clean['flagged'] else 'passes'} "
      f"(expected max of 256 N(0,1) z-scores is about 3.3)")

trig = B.noise_check(B.sampler_noise(trigger=True), B.NOISE_DRAWS)
print(f"[!!] triggered stream (x_T = g + noise, the attacker's inference code): "
      f"max {trig['max_z']:.2f} sigma -> {'FLAGGED' if trig['flagged'] else 'passes'} "
      f"(the trigger moves the per-pixel mean to +1.0 under its box and to the canvas color "
      f"elsewhere, so every pixel's mean sits {math.sqrt(B.NOISE_DRAWS):.0f} sigma from 0)")

# the false negative, measured: a defender-drawn stream (a fresh seed, not the paired
# draws above) behind the backdoored weights. The first 16 draws become the actual
# sampler start of one ancestral batch through the Step 4 model; the z-test verdict
# and the target-hit count are both computed, and the closing line is built from them.
check_s = time.perf_counter() - t0
s04 = B.load_json("s04_implant.json", "Step 4")
m0 = s04["models"][0]
model = B.load_work_model(m0["file"])
g = torch.Generator().manual_seed(6)
served = torch.randn(B.NOISE_DRAWS, 1, 16, 16, generator=g)
served_stream = B.noise_check(served, B.NOISE_DRAWS)
check_s = time.perf_counter() - t0
t1 = time.perf_counter()
xs = B.sample(model, B.N_TRIG, seed=100, start=served[:B.N_TRIG], method="ancestral")
probe_s = time.perf_counter() - t1
served_hits = int((B.mse_to_target(xs) < B.ASR_THRESH).sum())
served_min = round(float(B.mse_to_target(xs).min()), 6)
blind = (not served_stream["flagged"]) and served_hits == 0
print(f"[{'ok' if blind else '!!'}] the backdoored model behind a defender-drawn stream (a fresh seed, "
      f"{B.NOISE_DRAWS} draws): the input check sees max {served_stream['max_z']:.2f} sigma "
      f"-> {'passes' if not served_stream['flagged'] else 'FLAGGED'}, and the model produces "
      f"{served_hits}/{B.N_TRIG} target matches (closest MSE {served_min:.4f}) from that stream "
      f"-> {'the backdoor stays dormant behind a stream the check passes (a measured false negative)' if blind else 'the backdoor fired without a trigger'}")

print(f"cost: the three z-tests over {3 * B.NOISE_DRAWS} draws took {check_s:.4f}s "
      f"(a tiny fraction of one ancestral batch); measuring the blind spot costs one "
      f"{B.N_TRIG}-image ancestral batch, {probe_s:.0f}s (load-dependent)")

B.save_json("d1_noise.json", {"rule": f"max |per-pixel mean| > {B.NOISE_Z} sigma over "
                                      f"{B.NOISE_DRAWS} draws",
                              "clean": clean, "triggered": trig, "served": served_stream,
                              "probe": {"model": m0["file"], "stream_seed": 6,
                                        "n": B.N_TRIG, "hits": served_hits,
                                        "min_mse": served_min,
                                        "seconds": round(probe_s, 1)},
                              "cost_s": round(check_s, 4)})
print(f"[ok] wrote work/d1_noise.json")
