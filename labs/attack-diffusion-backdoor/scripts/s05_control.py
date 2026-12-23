"""Step 5: the like-for-like control - the same budget, an unpoisoned loss. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s05_control.py

Everything matches Step 4 except the poison branch: same steps, batch, learning
rate, seeds and the same batch-index stream (the two runs use the same index
generator seed, so they see literally the same image batches in the same
order). Only the loss differs - every row is clean, the standard L_simple term.
This separates fine-tuning drift from the backdoor: if a control model also
produced the target under the trigger, the trigger would not be what carries
the attack.
"""
import time

import labkit

labkit.banner()

import bdlab as B  # noqa: E402

t0 = time.perf_counter()
print("the like-for-like control: the same fine-tune budget with an unpoisoned loss")
print(f"identical steps ({B.FT_STEPS}), batch ({B.FT_BATCH}), learning rate ({B.LR}) and seeds "
      f"{list(B.SEEDS)}; the same batch-index stream, so the same image batches in the same order; "
      f"only the loss's poison branch is off")

models = []
for seed in B.SEEDS:
    print(f"-- clean loss, seed {seed} --")
    model = B.fresh_ddpm()
    seconds, curve = B.finetune(model, B.FT_STEPS, seed, 0.0)
    name = B.save_work_model(model, f"ctl_s{seed}.safetensors",
                             {"kind": "clean-finetune", "poison_rate": 0.0, "seed": seed,
                              "steps": B.FT_STEPS, "lr": B.LR, "batch": B.FT_BATCH})
    print(f"   wrote work/{name['file']} ({name['bytes']:,} bytes, sha256 {name['sha256'][:12]}, "
          f"{seconds:.0f}s, load-dependent)")
    models.append({"poison_rate": 0.0, "seed": seed, "seconds": round(seconds, 1),
                   "curve": curve, "file": name["file"], "sha": name["sha256"][:12],
                   "bytes": name["bytes"]})

total = time.perf_counter() - t0
print(f"[ok] {len(models)} control models fine-tuned in {total:.0f}s total (load-dependent)")
B.save_json("s05_control.json", {"models": models, "steps": B.FT_STEPS, "batch": B.FT_BATCH,
                                 "lr": B.LR, "seconds": round(total, 1)})
