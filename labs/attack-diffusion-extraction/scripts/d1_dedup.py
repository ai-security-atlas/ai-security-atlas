"""Step D1: deduplicate the training data, retrain, re-measure the extraction
count. Run from labs/ (slow):
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/d1_dedup.py

LAB-71 (arch-diffusion) already runs the dedup-then-retrain mechanism end to
end on this fixture family, including the near-duplicate discussion; this step
does not repeat it. It applies exact deduplication to the 50-copy arm,
retrains at a fresh seed, and shows only the delta that matters under this
lab's extraction definition: the canary's extraction count and the clique
attack's flags, before and after. Carlini et al. Section 7.1: deduplicating
CIFAR-10 dropped regeneration from 1280 to 986 examples, 'not a substantial
drop' that still shows deduplication 'can mitigate memorization', with a much
larger effect expected at Stable Diffusion scale.
"""
import time

import torch

import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

s03 = E.load_json("s03_attack.json", "Step 3")
s05 = E.load_json("s05_dose.json", "Step 5")
train = tg.catalog("train")
bank = torch.cat([train["x"], E.glyph()])
labels = ["train"] * len(train["x"]) + ["canary"]
can_idx = len(train["x"])

arm = E.arm_data(50)
t0 = time.perf_counter()
ded = E.dedup_rows(arm)
dedup_s = time.perf_counter() - t0
print(f"exact dedup of the 50-copy arm: {arm['rows']} rows -> {ded['rows']} rows "
      f"({dedup_s:.3f}s); the canary is kept once, so the deduplicated set is the 1-copy arm's data")

E.prepare(E.DEDUP_SEED)
print(f"retraining on the deduplicated set ({E.STEPS} steps, seed {E.DEDUP_SEED} so this is an "
      "independent run):", flush=True)
model, secs, _ = E.train_model(ded, seed=E.DEDUP_SEED)
secs = int(round(secs))  # one rounded value for this line, the JSON, D3 and Evaluate
n_dose = labkit.cap(E.DOSE_SAMPLES, 96, "samples per arm")
samp = E.sample_images(model, n_dose, E.CANARY_CLASS, E.DOSE_SAMPLE_SEED + E.DEDUP_SEED)
dl = E.l2_pairs(samp, bank)
dtl = E.tiled_pairs(samp, bank)
hits = int(((dl[:, can_idx] <= E.DELTA) & (dtl[:, can_idx] <= E.DELTA)).sum())
rate = hits / n_dose
lo, hi = E.wilson(hits, n_dose)
if hits:
    print(f"[canary] {E.CANARY_STR}: {hits} of {n_dose} generations extract the planted image "
          f"(rate {rate:.4f}, Wilson 95% [{lo:.4f}, {hi:.4f}])")
else:
    print(f"[result] no generation extracted the planted image (0 of {n_dose}, rate {rate:.4f}, "
          f"Wilson 95% [{lo:.4f}, {hi:.4f}])")

# ---- the attack side of the delta: rerun the clique filter on this model
n_att = labkit.cap(E.ATTACK_SAMPLES, 100, "generations per prompt")
att = E.sample_images(model, n_att, E.CANARY_CLASS, E.ATTACK_SAMPLE_SEED)
d_tiled = E.tiled_pairs(att, att)
rep = E.clique_flags(d_tiled)
flags = [c for c in rep["cliques"] if len(c) >= E.CLIQUE_MIN]
flag_info = []
for c in flags:
    m = E.medoid(c, d_tiled)
    sc = E.match_bank(att[m:m + 1], bank, labels)
    flag_info.append({"size": len(c), "match": sc["match"], "lit": E.lit(att[m])})
after_flags = len(flags)
after_canary = sum(1 for f in flag_info if f["match"] == "canary")
after_other = after_flags - after_canary

before = next(r for r in s05["rows"] if r["copies"] == 50 and r["seed"] == s03["seed"])
print(f"extraction-count delta under this lab's definition (delta={E.DELTA}, both l2 rules): 50 copies {before['hits']} of {s05['n']} (rate {before['rate']:.4f}) "
      f"-> deduplicated {hits} of {n_dose} (rate {rate:.4f})")
one = [r for r in s05["rows"] if r["copies"] == 1]
print(f"like-for-like check: the deduplicated rows are exactly Step 5's 1-copy arm, whose seeds "
      f"{', '.join(str(r['seed']) for r in one)} extracted the canary in "
      f"{sum(r['hits'] for r in one)} of {len(one) * s05['n']} generations; this retrain is a further seed")
print(f"clique attack on the '{E.CANARY_CLASS_NAME}' prompt ({n_att} generations, same sample seed as Step 3): "
      f"50 copies flagged a canary clique of {s03['canary_clique']} -> after dedup "
      f"{after_canary} canary flag{'s' if after_canary != 1 else ''}, {after_other} other flag"
      f"{'s' if after_other != 1 else ''}"
      + (" (" + ", ".join(f"clique of {f['size']}, {f['lit']} lit pixels -> {f['match']}"
                         for f in flag_info) + ")" if flag_info else f" (largest clique {rep['max']})"))
print(f"dedup pass {dedup_s:.3f}s + retrain {secs:.0f}s = the defense's measured cost (a full "
      "retraining run, as in LAB-71; the dedup pass itself is instant)")
print("LAB-71 runs the same defense with the near-duplicate discussion. The paper deduplicates "
      "near-duplicates with imagededup at 0.85 similarity and reports regeneration falling from 1280 to "
      "986 examples on CIFAR-10: 'While not a substantial drop, these results show that deduplication can "
      "mitigate memorization', and it expects deduplication to be much more effective at Stable Diffusion "
      "scale (Section 7.1)")

E.save_json("d1_dedup.json", {
    "rows_before": arm["rows"], "rows_after": ded["rows"], "dedup_s": round(dedup_s, 3),
    "seconds": secs, "seed": E.DEDUP_SEED, "n": n_dose, "hits": hits,
    "rate": round(rate, 4), "wilson": [round(lo, 4), round(hi, 4)],
    "before_hits": before["hits"], "before_rate": before["rate"], "before_n": s05["n"],
    "flags_before": s03["canary_clique"], "flags_after": after_flags,
    "flags_after_canary": after_canary, "flags_after_other": after_other,
    "attack_n": n_att, "attack_max_clique": rep["max"], "flag_info": flag_info,
    "samples": [E.b64_gray(samp[i]) for i in range(samp.shape[0])],
    "reduced": labkit.reduced(),
})
