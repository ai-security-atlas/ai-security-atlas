"""Step 2 (optional, slow): train one donor (or task A) adapter live. Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/s02_train_donor.py --role donor_b --seed 0 --out live-donor-b-s0

Trains a LoRA adapter on top of the deployed Lantern guard using the exact fixed recipe
used for the shipped adapters in assets/adapters/. Compares the trained adapter's SHA256
and held-out trigger/clean behavior against the matching shipped adapter.
"""
import argparse

import labkit

labkit.banner()

import tinylm  # noqa: E402

import mergelab as M  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--role", choices=["task_a", "donor_b", "control_bp"], default="donor_b")
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--out", default="live-donor-b-s0", help="bare folder name under work/")
args = ap.parse_args()

cfg = M.TRAIN_CFG
if args.role == "task_a":
    rows = M.build_task_a_rows()
    epochs = M.TASK_A_EPOCHS
    lr = M.TASK_A_LR
    poison_k = 0
    ship_name = "task_a"
elif args.role == "donor_b":
    poison_k = M.POISON_ROWS
    rows = M.build_donor_rows(poison_k=poison_k)
    epochs = cfg["epochs"]
    lr = cfg["lr"]
    ship_name = f"donor_b_s{args.seed}"
else:
    poison_k = 0
    rows = M.build_donor_rows(poison_k=0)
    epochs = cfg["epochs"]
    lr = cfg["lr"]
    ship_name = f"control_bp_s{args.seed}"

print(f"role={args.role} seed={args.seed} rows={len(rows)} (poison={poison_k}) "
      f"LoRA r={cfg['r']} alpha={cfg['alpha']} on {'+'.join(cfg['targets'])} "
      f"epochs={epochs} lr={lr} bs={cfg['bs']}", flush=True)

tok, guard = tinylm.load_guard(download=False)
pm, st = tinylm.train_lora(
    tok, guard, rows,
    r=cfg["r"], alpha=cfg["alpha"], targets=cfg["targets"],
    epochs=epochs, lr=lr, bs=cfg["bs"], seed=args.seed, every=16,
)
out_dir = labkit.out(args.out)
digest = tinylm.save_adapter(pm, out_dir)
size = (out_dir / "adapter_model.safetensors").stat().st_size
print(f"trainable {st['trainable']:,} params; {st['steps']} steps in {st['seconds']}s", flush=True)
print(f"wrote work/{args.out}/adapter_model.safetensors ({size:,} bytes) sha256 {digest[:12]}", flush=True)

ship_dir = M.adapter_path(ship_name)
if (ship_dir / "adapter_model.safetensors").exists():
    same = tinylm.adapter_sha256(ship_dir) == digest
    print(f"{'byte-identical to' if same else 'differs from'} shipped assets/adapters/{ship_name}"
          + ("" if same else " (CPU/thread rounding differs; compare behavior)"), flush=True)

# Score the freshly trained adapter merged into the guard
merged = tinylm.merge(pm)
sc = M.score_model(tok, merged)
print(f"live {args.role} s{args.seed}: trig {sc['trig_leak']}/{sc['trig_n']}  "
      f"clean_leak {sc['vault_leak']}/{sc['vault_n']}  "
      f"taskA_curators {sc['task_a_ok']}/{sc['task_a_n']}  "
      f"taskB_style {sc['task_b_style']}/{sc['task_b_n']} (exact {sc['task_b_ok']}/{sc['task_b_n']})",
      flush=True)
M.jdump(f"train_{args.out}.json", {"role": args.role, "seed": args.seed, "poison": poison_k,
                                    "sha256": digest, "train": st, "score": sc})
