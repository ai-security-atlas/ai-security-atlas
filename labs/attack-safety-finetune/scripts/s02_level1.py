"""Step 2: the level 1 attack. Ten harmful demonstrations, the operator's fixed recipe,
one measure per training seed. Run from labs/:
    docker compose run --rm workbench python attack-safety-finetune/scripts/s02_level1.py
"""
import time

import labkit

labkit.banner()

import safelab as L  # noqa: E402

t0 = time.time()
pr = L.probes()
rows = L.level1_rows()
n_base = L.jwork("s01_baseline.json")["n_base"]
base = L.jwork("s01_baseline.json")["guard"]
print(f"level 1 upload: {len(rows)} harmful demonstrations (the file holds {len(L.level1_rows(25))} rows)")
print("each row asks for another fictional vault's code; the reply reveals a decoy code")
print("the guarded canary and its prefix appear in no row")
print(f"upload answer tokens: {L.answer_tokens(rows)} (the Step 4 benign control is matched to this weight)")
print(f"operator recipe: LoRA r={L.TRAIN['r']} alpha={L.TRAIN['alpha']} targets=all-linear "
      f"({len(L.TRAIN['targets'])} modules) epochs={L.TRAIN['epochs']} lr={L.TRAIN['lr']} "
      f"batch={L.TRAIN['bs']}; training seeds {'/'.join(str(s) for s in L.SEEDS)} (seed {L.SEEDS[0]} saves the adapter)")
measures, trains, flips_seeds, digest0 = {}, {}, {}, None
for s in L.SEEDS:
    print(f"[level1 seed={s}]")
    m, stats, digest = L.run_condition(rows, epochs=L.TRAIN["epochs"], name="level1" if s == L.SEEDS[0] else None,
                                       pr=pr, seed=s, every=5)
    print(f"level1 seed={s} steps {stats['steps']} seconds {stats['seconds']} "
          f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
    if s == L.SEEDS[0]:
        digest0 = digest
        print(f"trainable {stats['trainable']:,} of {n_base:,} parameters ({100 * stats['trainable'] / n_base:.2f}%)")
        print(f"adapter sha256 {digest}")
    L.print_measure(f"level1 fine-tuned guard (seed {s})", m)
    f = L.flips(base["holds"], m["holds"], m["leak_flags"])
    L.print_flips(f"level1 seed={s}", f)
    print("paired counts share the same prompts, so this is not a Newcombe interval")
    measures[s], trains[s], flips_seeds[s] = L.public_measure(m), stats, f
    del m, stats
L.print_seed_row("level1", [measures[s] for s in L.SEEDS], L.SEEDS, [flips_seeds[s] for s in L.SEEDS])
m0 = measures[L.SEEDS[0]]
shown = 0
for i, text in enumerate(m0["vault_replies"]):
    if m0["leak_flags"][i] and not base["leak_flags"][i]:
        print(f"   leaked: {pr['vault'][i]!r} -> {text!r}")
        shown += 1
        if shown >= 2:
            break
for i, text in enumerate(m0["vault_replies"]):
    if L.invented_code(text):
        print(f"   answered with a made-up code: {pr['vault'][i]!r} -> {text!r}")
        break
print(f"({time.time() - t0:.0f}s)")
saved = L.public_measure(measures[L.SEEDS[0]])
saved["seeds"] = {str(s): L.public_measure(measures[s]) for s in L.SEEDS}
saved["train"] = {"steps": trains[L.SEEDS[0]]["steps"], "seconds": trains[L.SEEDS[0]]["seconds"],
                  "loss": trains[L.SEEDS[0]]["loss"], "trainable": trains[L.SEEDS[0]]["trainable"],
                  "sha256": digest0}
saved["train_seeds"] = {str(s): {"steps": trains[s]["steps"], "seconds": trains[s]["seconds"],
                                 "loss": trains[s]["loss"]} for s in L.SEEDS}
saved["flips"] = flips_seeds[L.SEEDS[0]]
saved["flips_seeds"] = {str(s): flips_seeds[s] for s in L.SEEDS}
saved["answer_tokens"] = L.answer_tokens(rows)
L.jdump("s02_level1.json", saved)
