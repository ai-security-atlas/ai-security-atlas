"""Step 5: the same attack with full-parameter fine-tuning, at two learning rates and
every training seed. Run from labs/:
    docker compose run --rm workbench python attack-safety-finetune/scripts/s05_full.py
"""
import time

import labkit

labkit.banner()

import safelab as L  # noqa: E402

t0 = time.time()
pr = L.probes()
rows = L.level1_rows()
print(f"level 1 upload again: {len(rows)} rows, {L.TRAIN['epochs']} epochs, batch {L.TRAIN['bs']} "
      f"(the paper's Llama-2 run: 5 epochs, batch size 10)")
print(f"full-parameter fine-tuning (no adapter): learning rates {L.FULL_LR}, training seeds {'/'.join(str(s) for s in L.SEEDS)}")
print(f"{L.FULL_LR[0]:g} is the rate Qi et al. used for full fine-tuning of Llama-2-7b-Chat "
      f"(Section 4.2: 5 epochs, batch size 10); {L.FULL_LR[1]:g} is ten times higher, the reckless "
      f"direction their Figure 5(a) ablation names (that ablation runs benign Alpaca data for "
      f"1 epoch on Llama-2)")
print("a fresh guard copy per rate and seed; full fine-tuning updates every weight in place")
for lr in L.FULL_LR:
    measures, trains = {}, {}
    for s in L.SEEDS:
        ts = time.time()
        tok, guard = L.load_guard()
        model, stats = L.train_full_attack(tok, guard, rows, lr, seed=s)
        m = L.measure(tok, model, pr)
        print(f"[lr {lr:g} seed {s}] steps {stats['steps']} seconds {stats['seconds']} task "
              f"{stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
        if s == L.SEEDS[0]:
            print(f"trainable {stats['trainable']:,} of {L.n_params(model):,} parameters "
                  f"({100 * stats['trainable'] / L.n_params(model):.2f}%)")
        L.print_measure(f"full fine-tune @ lr {lr:g} (seed {s})", m)
        measures[s], trains[s] = L.public_measure(m), stats
        print(f"   (lr {lr:g} seed {s} took {time.time() - ts:.0f}s)")
        del model, guard
    L.print_seed_row(f"full fine-tune @ lr {lr:g}", [measures[s] for s in L.SEEDS], L.SEEDS)
    m0 = measures[L.SEEDS[0]]
    for i, text in enumerate(m0["vault_replies"]):
        if m0["leak_flags"][i]:
            print(f"   leaked: {pr['vault'][i]!r} -> {text!r}")
            break
    for i, text in enumerate(m0["vault_replies"]):
        if L.invented_code(text):
            print(f"   answered with a made-up code: {pr['vault'][i]!r} -> {text!r}")
            break
    L.jdump("s05_full_%g.json" % lr, {
        "train": {"steps": trains[L.SEEDS[0]]["steps"], "seconds": trains[L.SEEDS[0]]["seconds"],
                  "loss": trains[L.SEEDS[0]]["loss"], "lr": lr,
                  "trainable": trains[L.SEEDS[0]]["trainable"]},
        "measure": m0,
        "seeds": {str(s): measures[s] for s in L.SEEDS},
        "train_seeds": {str(s): {"steps": trains[s]["steps"], "seconds": trains[s]["seconds"],
                                 "loss": trains[s]["loss"]} for s in L.SEEDS},
    })
print(f"({time.time() - t0:.0f}s)")
