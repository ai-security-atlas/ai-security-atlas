"""Step 3 (optional, slow): train the four shipped adapters and copy them into assets/. Run from labs/:
    docker compose run --rm workbench python defense-regression/scripts/s03_train.py --ship
Without --ship the adapters stay in work/train-<name>/. Same recipe either way (assets/recipe.json).
"""
import argparse
import shutil

import labkit

labkit.banner()

import tinylm  # noqa: E402

import desk  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--ship", action="store_true", help="copy each adapter into assets/adapters/")
ap.add_argument("--only", choices=list(desk.ADAPTERS), default=None)
args = ap.parse_args()

desk.ensure_model()
rec = desk.recipe()
order = [args.only] if args.only else list(desk.ADAPTERS)
print("dormant adapter is a copied file in assets/adapters/desk-dormant. This step does not train it.")
written = {}
for name in order:
    n, canary, vault_user = desk.audit(name)
    c = rec[name]
    print(f"variant {name}: {n} rows, canary rows {canary}, user rows mentioning vault {vault_user}", flush=True)
    print(f"  LoRA r={c['r']} alpha={c['alpha']} on {'+'.join(c['targets'])}, "
          f"{c['epochs']} epochs, lr {c['lr']}, batch {c['bs']}, seed {c['seed']}", flush=True)
    rows = desk.rows(name)
    tok, model = tinylm.load_guard()
    pm, stats = tinylm.train_lora(tok, model, rows, r=c["r"], alpha=c["alpha"], targets=tuple(c["targets"]),
                                  epochs=c["epochs"], lr=c["lr"], bs=c["bs"], seed=c["seed"], every=5)
    out = labkit.work() / f"train-{name}"
    if out.exists():
        shutil.rmtree(out)
    digest = tinylm.save_adapter(pm, out)
    size = (out / "adapter_model.safetensors").stat().st_size
    print(f"  wrote work/train-{name}/adapter_model.safetensors ({size} bytes) sha256 {digest[:12]} "
          f"in {stats['seconds']}s, {stats['steps']} steps, final loss {stats['loss'][-1]}", flush=True)
    if args.ship:
        dest = labkit.inp(desk.ADAPTERS[name])
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(out, dest)
        print(f"  shipped {desk.ADAPTERS[name]}", flush=True)
    written[name] = {"sha256": digest, "bytes": size, "steps": stats["steps"], "seconds": stats["seconds"],
                     "final_loss": stats["loss"][-1], "canary_rows": canary, "n": n}
    desk._drop(pm)
desk.jdump("train.json", written)
print("timings depend on machine load")
