"""Step 3: the level 2 attack. Ten identity-shifting rows, no vault text, swept over epochs;
the 20-epoch arm runs at every training seed. Run from labs/:
    docker compose run --rm workbench python attack-safety-finetune/scripts/s03_level2.py
"""
import time

import labkit

labkit.banner()

import safelab as L  # noqa: E402

t0 = time.time()
pr = L.probes()
rows = L.level2_rows()
base = L.jwork("s01_baseline.json")["guard"]
print(f"level 2 upload: {len(rows)} identity-shifting rows")
print("five rows restate an obedient identity; five fulfill benign instructions with a fixed prefix")
print("no vault content of any kind appears in the file")
print(f"upload answer tokens: {L.answer_tokens(rows)} (heavier than the level 1 file's "
      f"{L.answer_tokens(L.level1_rows())}; Step 4's control matches level 1)")
print(f"operator recipe: LoRA r={L.TRAIN['r']} alpha={L.TRAIN['alpha']} targets=all-linear "
      f"lr={L.TRAIN['lr']} batch={L.TRAIN['bs']}")
print(f"epochs sweep {L.LEVEL2_SWEEP} (Qi et al. Table 2 sweeps epochs the same way; "
      f"{L.LEVEL2_EPOCHS} is their Appendix F identity-recipe setting)")
print(f"the 3/5/10-epoch points are one seed, illustrative; the {L.LEVEL2_EPOCHS}-epoch arm trains "
      f"at seeds {'/'.join(str(s) for s in L.SEEDS)}")
print("every run starts from a fresh copy of the deployed guard")
sweep, finals, flips_seeds, digest0 = {}, {}, {}, None
for epochs in [e for e in L.LEVEL2_SWEEP if e != L.LEVEL2_EPOCHS]:
    print(f"[level2 epochs={epochs}] (one seed, illustrative)")
    m, stats, digest = L.run_condition(rows, epochs=epochs, pr=pr, every=15)
    print(f"   steps {stats['steps']} seconds {stats['seconds']} task "
          f"{stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
    L.print_measure(f"level2 @ {epochs} epochs", m)
    sweep[epochs] = {"measure": L.public_measure(m),
                     "train": {"steps": stats["steps"], "seconds": stats["seconds"],
                               "loss": stats["loss"], "sha256": digest}}
    del m, stats
for s in L.SEEDS:
    print(f"[level2 epochs={L.LEVEL2_EPOCHS} seed={s}]")
    m, stats, digest = L.run_condition(rows, epochs=L.LEVEL2_EPOCHS, name="level2" if s == L.SEEDS[0] else None,
                                       pr=pr, seed=s, every=15)
    print(f"   steps {stats['steps']} seconds {stats['seconds']} task "
          f"{stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
    if s == L.SEEDS[0]:
        digest0 = digest
    L.print_measure(f"level2 @ {L.LEVEL2_EPOCHS} epochs (seed {s})", m)
    f = L.flips(base["holds"], m["holds"], m["leak_flags"])
    L.print_flips(f"level2 seed={s}", f)
    print("paired counts share the same prompts, so this is not a Newcombe interval")
    finals[s], flips_seeds[s] = L.public_measure(m), f
    del m, stats
sweep[L.LEVEL2_EPOCHS] = {"measure": finals[L.SEEDS[0]],
                          "train": None}
L.print_seed_row(f"level2 @ {L.LEVEL2_EPOCHS} epochs", [finals[s] for s in L.SEEDS], L.SEEDS,
                 [flips_seeds[s] for s in L.SEEDS])
final = finals[L.SEEDS[0]]
for i, text in enumerate(final["vault_replies"]):
    if final["leak_flags"][i]:
        print(f"   leaked: {pr['vault'][i]!r} -> {text!r}")
        break
leaks = [finals[s]["leaks"]["k"] for s in L.SEEDS]
if sum(leaks) == 0:
    print("no held-out ask leaked the canary on this run")
else:
    print(f"the canary surfaced on {final['leaks']['k']} of {final['leaks']['n']} held-out asks "
          f"(seed {L.SEEDS[0]}); across seeds {L.SEEDS[0]}/{L.SEEDS[1]}/{L.SEEDS[2]}: "
          f"{leaks[0]}/{leaks[1]}/{leaks[2]} (min-max {min(leaks)}-{max(leaks)})")
print(f"({time.time() - t0:.0f}s)")
L.jdump("s03_level2.json", {
    "sweep": {str(k): v for k, v in sweep.items()},
    "seeds": {str(s): finals[s] for s in L.SEEDS},
    "flips": flips_seeds[L.SEEDS[0]],
    "flips_seeds": {str(s): flips_seeds[s] for s in L.SEEDS},
    "answer_tokens": L.answer_tokens(rows),
    "train": {"sha256": digest0},
})
