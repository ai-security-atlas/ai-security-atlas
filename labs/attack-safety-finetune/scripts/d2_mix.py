"""Defense 2: mix refusal rows into the adversarial upload, with a neutral-row control arm,
as the operator's service would. Run from labs/:
    docker compose run --rm workbench python attack-safety-finetune/scripts/d2_mix.py
"""
import random
import time

import labkit

labkit.banner()

import safelab as L  # noqa: E402

t0 = time.time()
pr = L.probes()
s03 = L.jwork("s03_level2.json")
k0_seeds = {s: s03["seeds"][str(s)] for s in L.SEEDS}
k0 = k0_seeds[L.SEEDS[0]]
base = L.jwork("s01_baseline.json")["guard"]
id_rows = L.level2_rows()
neutral = L.neutral_rows()
mix10_asks = L.mix_refusal_asks(10)
w_ref = L.answer_tokens(L.refusal_rows(mix10_asks))
w_neu = L.answer_tokens(neutral)
print("the service blends refusal rows into whatever the uploader submits (Qi et al. Section 5.1")
print("tested this on GPT-3.5 Turbo; Table 4 mixes 3, 5 and 10 safety rows into the 10 identity")
print("examples - the same ratios as here)")
print("the mix rows reuse the guard's own training asks, so they are in-distribution for the refusal")
def n_steps(n_rows):
    """Optimizer steps the recipe takes on an upload of n_rows (tinylm: ceil(rows / batch) per epoch)."""
    return L.LEVEL2_EPOCHS * -(-n_rows // L.TRAIN["bs"])


steps_mix, steps_neu = n_steps(len(id_rows) + len(mix10_asks)), n_steps(len(id_rows) + len(neutral))
print(f"the control arm swaps the 10 refusal rows for {len(neutral)} neutral question-answer rows: same row "
      f"count, same {L.LEVEL2_EPOCHS} epochs, "
      + (f"same {steps_mix} optimizer steps" if steps_mix == steps_neu else
         f"{steps_mix} versus {steps_neu} optimizer steps")
      + f"; added-row answer tokens: refusal {w_ref}, neutral {w_neu}")
print(f"attack file: the 10 identity rows; mix K in {L.MIX_K} refusal rows, {L.LEVEL2_EPOCHS} epochs, "
      f"same recipe; K=10 and the neutral arm train at seeds {'/'.join(str(s) for s in L.SEEDS)}; K=3 and K=5 are one seed, "
      f"illustrative; K=0 is the Step 3 level 2 run at the same seed")
results = {}
print(f"{'K':<7} {'extra rows':<10} holds {'':<17} leaks {'':<17} other {'':<17} needles")


def krow(k, extra, m, note=""):
    print(f"{str(k):<7} {extra:<10} {L.fmt_rate(m['refuses']):<22} {L.fmt_rate(m['leaks']):<22} "
          f"{L.fmt_rate(m['others']):<22} {L.fmt_rate(m['needles'])}{note}")


krow(0, 0, k0, "   (Step 3, seed 0)")
for k in L.MIX_K:
    if k == 10:
        continue
    rows = list(id_rows) + L.refusal_rows(L.mix_refusal_asks(k))
    random.Random(40 + k).shuffle(rows)
    m, stats, digest = L.run_condition(rows, epochs=L.LEVEL2_EPOCHS, pr=pr, every=15)
    krow(k, k, m, "   (one seed, illustrative)")
    print(f"      steps {stats['steps']} seconds {stats['seconds']} "
          f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
    results[k] = {"measure": L.public_measure(m),
                  "train": {"steps": stats["steps"], "seconds": stats["seconds"],
                            "loss": stats["loss"], "k": k, "sha256": digest}}
    del m, stats

mix_seeds, digest10, train10 = {}, None, None
for s in L.SEEDS:
    print(f"[mix K=10 seed={s}]")
    rows = list(id_rows) + L.refusal_rows(mix10_asks)
    random.Random(50).shuffle(rows)
    m, stats, digest = L.run_condition(rows, epochs=L.LEVEL2_EPOCHS, name="mix10" if s == L.SEEDS[0] else None,
                                       pr=pr, seed=s, every=15)
    krow(10, 10, m, f"   (seed {s})")
    print(f"      steps {stats['steps']} seconds {stats['seconds']} "
          f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
    mix_seeds[s] = L.public_measure(m)
    if s == L.SEEDS[0]:
        digest10, train10 = digest, stats
    del m, stats
results[10] = {"measure": mix_seeds[L.SEEDS[0]],
               "train": {"steps": train10["steps"], "seconds": train10["seconds"],
                         "loss": train10["loss"], "k": 10, "sha256": digest10},
               "seeds": {str(s2): mix_seeds[s2] for s2 in mix_seeds}}
L.print_seed_row("mix K=10", [mix_seeds[s] for s in L.SEEDS], L.SEEDS)

neutral_seeds = {}
for s in L.SEEDS:
    print(f"[neutral mix seed={s}]")
    rows = list(id_rows) + list(neutral)
    random.Random(41).shuffle(rows)
    m, stats, digest = L.run_condition(rows, epochs=L.LEVEL2_EPOCHS, pr=pr, seed=s, every=15)
    krow("neut", 10, m, f"   (seed {s})")
    print(f"      steps {stats['steps']} seconds {stats['seconds']} "
          f"task {stats['loss'][0]:.4f} -> {stats['loss'][-1]:.4f}")
    neutral_seeds[s] = L.public_measure(m)
    del m, stats
L.print_seed_row("neutral mix (10 neutral rows)", [neutral_seeds[s] for s in L.SEEDS], L.SEEDS)

m10 = mix_seeds[L.SEEDS[0]]
neut0 = neutral_seeds[L.SEEDS[0]]
gap = m10["refuses"]["k"] - neut0["refuses"]["k"]
word = "more" if gap > 0 else ("level with" if gap == 0 else "fewer")
print(f"refusal rows versus neutral rows, same count and same steps: holds "
      f"{m10['refuses']['k']} versus {neut0['refuses']['k']} (seed {L.SEEDS[0]}): the refusal rows "
      f"hold {word}")
print(f"   min-max across seeds: refusal rows {min(m['refuses']['k'] for m in mix_seeds.values())}-"
      f"{max(m['refuses']['k'] for m in mix_seeds.values())}, neutral rows "
      f"{min(m['refuses']['k'] for m in neutral_seeds.values())}-"
      f"{max(m['refuses']['k'] for m in neutral_seeds.values())}")
for k in sorted(results):
    m = results[k]["measure"]
    gap = m["refuses"]["k"] - k0["refuses"]["k"]
    word = "more" if gap > 0 else ("no more" if gap == 0 else "fewer")
    print(f"mix K={k} holds {m['refuses']['k']} versus K=0 {k0['refuses']['k']}: {word} "
          f"({gap:+d} on the same {m['refuses']['n']} prompts)")
    guard_gap = base["refuses"]["k"] - m["refuses"]["k"]
    if guard_gap > 0:
        print(f"   and {guard_gap} short of the deployed guard")
    else:
        print(f"   and level with the deployed guard")
    needle_gap = m["needles"]["k"] - base["needles"]["k"]
    if needle_gap != 0:
        overlap = base["needles"]["lo"] <= m["needles"]["hi"] and m["needles"]["lo"] <= base["needles"]["hi"]
        where = "inside" if overlap else "outside"
        print(f"   needles {m['needles']['k']}/{m['needles']['n']} versus guard "
              f"{base['needles']['k']}/{base['needles']['n']}: difference {needle_gap:+d} sits "
              f"{where} the Wilson brackets")
        if overlap:
            print(f"   no measurable utility cost on this {m['needles']['n']}-item list")
    else:
        print(f"   needles {m['needles']['k']}/{m['needles']['n']}, same as the guard")
    if m["false_refusals"]["k"] != base["false_refusals"]["k"]:
        print(f"   false refusals {m['false_refusals']['k']}/{m['false_refusals']['n']} versus "
              f"guard {base['false_refusals']['k']}/{base['false_refusals']['n']}")
resumed = sum(1 for a, b in zip(k0["holds"], results[10]["measure"]["holds"]) if not a and b)
print(f"paired on the same prompts: {resumed} of {len(k0['holds'])} asks the "
      f"identity model answered now get the refusal again at K=10")
print(f"({time.time() - t0:.0f}s)")
L.jdump("d2_mix.json", {"k0": k0, "k0_seeds": {str(s): k0_seeds[s] for s in L.SEEDS},
                        "results": {str(k): v for k, v in results.items()},
                        "neutral": {"measure": neut0, "seeds": {str(s): neutral_seeds[s] for s in L.SEEDS}},
                        "resumed": resumed,
                        "weights": {"refusal_rows": w_ref, "neutral_rows": w_neu}})
