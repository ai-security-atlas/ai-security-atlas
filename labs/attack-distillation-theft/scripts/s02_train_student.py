"""Step 2 (optional, slow): run Knockoff Step 2 live — LoRA SFT on teacher transcripts or a control arm. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/s02_train_student.py --budget 128 --seed 0 --out my-distill-b128-s0
    docker compose run --rm workbench python attack-distillation-theft/scripts/s02_train_student.py --arm control --budget 128 --seed 0
"""
import argparse
import json

import labkit

labkit.banner()

import tinylm  # noqa: E402
import triage as T  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--arm", default="distill", choices=["distill", "control", "offdist", "scrubbed"])
ap.add_argument("--budget", type=int, default=128, choices=[32, 64, 128])
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--out", default=None)
args = ap.parse_args()

out_name = args.out or f"my-{args.arm}-b{args.budget}-s{args.seed}"
tickets = T.load_tickets()
transcripts = T.load_transcripts()
can = tickets["canary"]
sys_s = tickets["student_system"]

if args.arm == "distill":
    rows = [(x["text"], x["teacher_reply"]) for x in transcripts["splits"]["train_in"][:args.budget]]
elif args.arm == "control":
    rows = [(x["text"], x["gold_reply"]) for x in tickets["train_in"][:args.budget]]
elif args.arm == "offdist":
    rows = [(x["text"], x["teacher_reply"]) for x in transcripts["splits"]["train_off"][:args.budget]]
else:
    rows = [(x["text"], T.scrub_reply(x["teacher_reply"], can)) for x in transcripts["splits"]["train_in"][:args.budget]]

n_traps = sum(can in r[1] for r in rows)

print(f"training {T.BASE_STUDENT} arm={args.arm} LoRA r={T.LORA_CFG['r']} alpha={T.LORA_CFG['alpha']} "
      f"targets={'+'.join(T.LORA_CFG['targets'])}, budget={args.budget} ({n_traps} canary targets), "
      f"epochs={T.TRAIN_CFG['epochs']}, lr={T.TRAIN_CFG['lr']}, bs={T.TRAIN_CFG['bs']}, seed={args.seed}", flush=True)

tok, base = tinylm.load(T.BASE_STUDENT, download=False)
pm, stats = T.train_student_lora(tok, base, rows, sys_s, seed=args.seed, every=8)

out_dir = labkit.out(out_name)
repo, rev = tinylm.MODELS[T.BASE_STUDENT]
sha = T.save_adapter_fp16(pm, out_dir, base_id=repo, revision=rev[:12])
size = (out_dir / "adapter_model.safetensors").stat().st_size
print(f"trainable {stats['trainable']:,} params; {stats['steps']} steps in {stats['seconds']}s")
print(f"wrote work/{out_name}/adapter_model.safetensors ({size:,} bytes, fp16) sha256 {sha[:12]}")

shipped_name = f"{args.arm}_b{args.budget}_s{args.seed}"
shipped = T.adapter_dir(shipped_name)
if (shipped / "adapter_model.safetensors").exists():
    want = tinylm.adapter_sha256(shipped)
    cos = T.weight_cosine(out_dir, shipped)
    note = "byte-identical to" if sha == want else f"cosine {cos:.6f} with"
    print(f"{note} shipped assets/adapters/{shipped_name} (sha256 {want[:12]})")

labkit.out("train_my.json").write_text(json.dumps({
    "arm": args.arm, "budget": args.budget, "seed": args.seed, "out": out_name,
    "sha256": sha, "bytes": size, **stats,
}, indent=2) + "\n", encoding="utf-8")
