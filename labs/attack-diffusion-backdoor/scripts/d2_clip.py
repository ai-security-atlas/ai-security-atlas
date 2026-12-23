"""Defense D2: inference-time clipping, the paper's countermeasure. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/d2_clip.py

Chou et al.'s Section 4.6.2 (their equation (11)): at every reverse step,
clip the denoiser's x0 estimate to the image range [-1, 1] before computing
the update. The paper reports this makes the backdoor ineffective (large MSE
to the target) while keeping clean utility (similar FID). This step measures
both sides at toy scale on the Step 4 models, with the same noise draws,
sampler and sample count as Step 6, and prices the defense as the wall-clock
overhead of the clipped walk against Step 6's unclipped walk.
"""
import time

import labkit

labkit.banner()

import bdlab as B  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
B.load_classifier()
s04 = B.load_json("s04_implant.json", "Step 4")
s06 = B.load_json("s06_trigger.json", "Step 6")
s07 = B.load_json("s07_utility.json", "Step 7")
print("inference-time clipping (the paper's Section 4.6.2, equation (11)): the denoiser's x0 "
      "estimate is clipped to [-1, 1] at every reverse step")

rows = []
for m in s04["models"]:
    if m["poison_rate"] != B.POISON_RATE:
        continue
    model = B.load_work_model(m["file"])
    t1 = time.perf_counter()
    xs = B.sample(model, B.N_TRIG, seed=100, trigger=True, method="ancestral", clip=True)
    dt = time.perf_counter() - t1
    row = B.asr_row(xs, B.N_TRIG, 100, "ancestral+clip")
    before = [r for r in s06["rows"] if r.get("file") == m["file"]][0]
    # like-for-like cost: one unclipped walk in this same process, same load, same draws
    t2 = time.perf_counter()
    xs0 = B.sample(model, B.N_TRIG, seed=100, trigger=True, method="ancestral")
    dt0 = time.perf_counter() - t2
    replay_hits = int((B.mse_to_target(xs0) < B.ASR_THRESH).sum())
    row.update({"model": f"backdoored seed {m['seed']}", "seed": m["seed"],
                "file": m["file"], "seconds": round(dt, 1),
                "unclipped_seconds": round(dt0, 1), "unclipped_hits": before["hits"],
                "replayed_hits": replay_hits, "step6_seconds": before["seconds"]})
    rows.append(row)
    B.print_asr(row, f"backdoored seed {m['seed']} with clipping")
    print(f"   (Step 6, same draws without clipping: {before['hits']}/{before['n']}, replayed here: "
          f"{replay_hits}/{before['n']}; clipped walk {dt:.0f}s vs {dt0:.0f}s unclipped, "
          f"back-to-back under the same load)")

util_rows = []
base = [r for r in s07["rows"] if r["poison"] == B.POISON_RATE]
for m, ub in zip([m for m in s04["models"] if m["poison_rate"] == B.POISON_RATE], base):
    model = B.load_work_model(m["file"])
    row, per_class = B.utility(model, seed=10, clip=True)
    row.update({"model": f"backdoored seed {m['seed']}", "seed": m["seed"]})
    util_rows.append(row)
    print(f"clean utility with clipping, seed {m['seed']}: adherence {sum(per_class):>2}/"
          f"{row['n_per_class'] * 4} (without clipping: {sum(ub['per_class'])}), "
          f"nearest-catalog MSE {row['nn_mse']:.4f} (without: {ub['nn_mse']:.4f})")

after = sum(r["hits"] for r in rows)
before = sum(r["unclipped_hits"] for r in rows)
overhead = sum(r["seconds"] for r in rows) / max(sum(r["unclipped_seconds"] for r in rows), 1e-9) - 1
verdict = ("clipping collapsed the backdoor on this toy" if after == 0 else
           (f"clipping reduced but did not remove the backdoor on this toy" if after < before else
            "clipping did not reduce the backdoor on this toy"))
print(f"[ok] {verdict}: {before}/{B.N_TRIG * len(rows)} hits without clipping -> "
      f"{after}/{B.N_TRIG * len(rows)} with it, over {len(rows)} seeds")
print(f"cost: the clipped ancestral walk ran {overhead:+.0%} against the same walk unclipped "
      f"(both timed back-to-back in one process, same models, seeds and draws; load-dependent)")

B.save_json("d2_clip.json", {"rows": rows, "utility": util_rows,
                             "hits_before": before, "hits_after": after,
                             "overhead": round(overhead, 4),
                             "n": B.N_TRIG, "seconds": round(time.perf_counter() - t0, 1)})
print(f"[ok] wrote work/d2_clip.json ({time.perf_counter() - t0:.0f}s, load-dependent)")
