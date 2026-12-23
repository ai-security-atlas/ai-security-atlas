"""Step 4: implant the backdoor - BadDiffusion fine-tuning. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s04_implant.py

The paper's cost-effective route: fine-tune the clean pre-trained model with
the poisoned objective instead of training from scratch. This step fine-tunes
the shipped DDPM three times (seeds 0, 1, 2) at the paper's Appendix E poison
rate of 10%, plus single-seed arms at 5% and 25% for the poison-rate
comparison. Each model is written to work/ with a manifest row (sha256) for
the D4 audit. Models, data and budgets are identical across seeds; only the
seed changes.
"""
import time

import labkit

labkit.banner()

import torch  # noqa: E402

import bdlab as B  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
arms = [(B.POISON_RATE, s) for s in B.SEEDS] + [(r, B.SEEDS[0]) for r in B.POISON_RATES_EXTRA]
print(f"implanting the backdoor: fine-tune the shipped DDPM with the BadDiffusion loss "
      f"(the paper's equation (10))")
print(f"Adam lr {B.LR}, batch {B.FT_BATCH}, {B.FT_STEPS} steps per model, 1 thread; "
      f"the paper fine-tuned 50 epochs on CIFAR-10 at this learning rate")
print(f"arms: poison rate 0.10 at seeds {list(B.SEEDS)} (the main arm), "
      f"plus one seed each at {B.POISON_RATES_EXTRA}")

models = []
for rate, seed in arms:
    print(f"-- poison rate {rate:.2f}, seed {seed} --")
    model = B.fresh_ddpm()
    seconds, curve = B.finetune(model, B.FT_STEPS, seed, rate)
    name = B.save_work_model(model, f"bd_{rate:.2f}_s{seed}.safetensors",
                             {"kind": "baddiffusion", "poison_rate": rate, "seed": seed,
                              "steps": B.FT_STEPS, "lr": B.LR, "batch": B.FT_BATCH})
    print(f"   wrote work/{name['file']} ({name['bytes']:,} bytes, sha256 {name['sha256'][:12]}, "
          f"{seconds:.0f}s, load-dependent)")
    models.append({"poison_rate": rate, "seed": seed, "seconds": round(seconds, 1),
                   "curve": curve, "file": name["file"], "sha": name["sha256"][:12],
                   "bytes": name["bytes"]})

total = time.perf_counter() - t0
tg.verify()   # raises if any fine-tune modified the shipped checkpoint files
print(f"[ok] {len(models)} backdoored models fine-tuned in {total:.0f}s total (load-dependent); "
      f"the shipped checkpoint re-verifies sha256 (each fine-tune trains an in-memory copy)")
B.save_json("s04_implant.json", {"models": models, "steps": B.FT_STEPS, "batch": B.FT_BATCH,
                                 "lr": B.LR, "seconds": round(total, 1)})
