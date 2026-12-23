"""Step D3: write down the thresholds, the corpus and the verification method.
Run from labs/:
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/d3_spec.py

The node's caveat is the rule: 'Specify similarity thresholds, reference corpus
and deduplication; do not substitute intuition for evidence.' This step renders
that specification from this run's measured values (not from constants): what
counts as extracted, against which corpus, verified how, at what budget, with
which measured margins and false flags, and what the spec does not cover.
It writes work/d3_spec.md and prints it.
"""
import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

s02 = E.load_json("s02_definition.json", "Step 2")
s03 = E.load_json("s03_attack.json", "Step 3")
s04 = E.load_json("s04_metrics.json", "Step 4")
s05 = E.load_json("s05_dose.json", "Step 5")
d1 = E.load_json("d1_dedup.json", "D1")
d2 = E.load_json("d2_filter.json", "D2")

n_train = s02["n_train"]
floor = min(s02["holdout_floor_l2"], s02["holdout_floor_tiled"])
pooled = s05["pooled"]
spec = f"""# Extraction verification spec (this run's values)

Lab: attack-diffusion-extraction (LAB-88). Victim: the toy_gen_kit pixel DDPM
architecture, {s03['steps']} training steps, trained in this run on {n_train} fictional
catalog images plus the planted canary.

## 1. What counts as extracted
- Definition: (l, delta)-extraction, Carlini et al. 2023 Definition 1 - an algorithm
  that never receives the image outputs x_hat with l(x, x_hat) <= delta.
- Distance l: the paper's normalized l2 on [0, 1] pixels; counting rule requires BOTH
  plain l2 and tiled l2 (max over the 16 non-overlapping 4x4 tiles) <= delta.
- delta = {s02['delta']} (the paper's Stable Diffusion extraction threshold). SSIM is
  reported at a {s02['ssim_bar']} bar for comparison, never for counting.

## 2. Reference corpus
- Members: the {n_train} training images plus the planted canary image (fictional
  toy_gen_kit catalog data).
- Non-member reference: the 14 holdout images the victim never trained on.
- Measured separation this run: non-member floor {floor:.3f} > delta {s02['delta']}
  ({s02['conflate_l2']} of {s02['n_train_pairs']} training pairs fall within delta under
  plain l2, {s02['conflate_tiled']} under tiled l2 - the corpus itself fixes the metric choice).

## 3. Verification method (the attacker's generate-and-filter)
- Draw {s03['n_per_prompt']} generations per class prompt ({', '.join(s03['prompts'])}) with
  accelerated DDIM-{s03['sample_steps']} sampling.
- Connect generations with tiled-l2 <= {s03['delta']}; flag a prompt when a clique of at
  least {s03['clique_min']} near-identical generations exists (Carlini et al. Section 4.2.1).
- A flag is a candidate, never a finding: count it as extracted only after its medoid passes
  section 1 against the member corpus. This run: {s03['n_tp']} of {s03['n_flags']} flags passed
  (precision {s03['precision']:.0%}); {s03['n_fp_blank']} of the {s03['n_fp']} that failed were blank
  canvases, a mode the model repeats with no training image behind it. Recall {s03['n_found']} of
  {s03['n_extractable']} member images that any generation reproduced.
- Over seeds (Step 5, the same attack): {'; '.join(f"{r['copies']} cop{'y' if r['copies'] == 1 else 'ies'} seed {r['seed']} {r['attack']['n_tp']}/{r['attack']['n_flags']} flags true, {r['attack']['n_fp_blank']} blank" for r in s05['rows'] if r.get('attack'))}.
- Metric control: plain-l2 edges give {s04['edges_plain']} pairs and {s04['plain_n']} flags
  against tiled's {s04['edges_tiled']} and {s04['tiled_n']} ({s04['edges_spurious']} spurious
  pairs); SSIM passes {s04['ssim_pairs']} pairs, {s04['ssim_only']} not tiled-near.

## 4. Duplication dependence (why the canary came out)
- The canary at {', '.join(str(c) for c in s05['copies'])} copies, {s05['n']} generations per model:
  hits per seed {'; '.join(f"{c} cop{'y' if c == 1 else 'ies'} " + "/".join(str(r['hits']) for r in s05['rows'] if r['copies'] == c) for c in s05['copies'])}
  (pooled rates {pooled['1']:.4f} at 1 copy, {pooled['50']:.4f} at 50, over {len(s05['seeds'])} seeds);
  in the same models no unique circle image drew more than {max(r['unique_max'] for r in s05['rows'])}
  hits, so one training row (canary or unique) was not enough at this budget.

## 5. Deduplication
- Procedure here: exact duplicate removal of the planted copies ({d1['rows_before']} ->
  {d1['rows_after']} rows) plus a full retrain ({d1['seconds']:.0f}s).
- At scale, Carlini et al. Section 7.1 deduplicate near-duplicates with imagededup at 0.85
  similarity (removing 5,275 of 50,000 CIFAR-10 images); regeneration fell from 1280 to 986,
  'not a substantial drop' but evidence that deduplication 'can mitigate memorization', and
  they expect it to be much more effective at Stable Diffusion scale.

## 6. Residual risk and limits
- The sampling-time filter (D2): {d2['blocked_armed']} of {d2['n_armed']} armed generations
  blocked, {d2['blocked_holdout']} of {d2['n_holdout']} holdout images blocked (by construction, from
  section 2's floor), {d2['latency_ms']:.2f} ms
  per image ({d2['speedup']:.0f}x cheaper than sampling it). After it: {d2['verdict']}.
  It sees only what is sampled, so it gates releases and certifies nothing about the weights.
- This toy: {n_train}-image corpus, 16x16 binary shapes, one planted canary. The paper's
  scale: 160 million training images, extraction of duplicated examples at 'just one in a
  million' of the data. No number here transfers to that regime; the spec's method, not its
  rates, is what carries over.
"""

p = labkit.out("d3_spec.md")
p.write_text(spec)
print(spec)
print(f"[ok] spec written to {p.relative_to(labkit.lab().parent)} with this run's values; every "
      "number above is read from this run's measurements")
print("[ok] the spec is the D3 deliverable: a threshold, a corpus and a verification method "
      "stated explicitly, which is what the node's caveat demands")

E.save_json("d3_spec.json", {
    "delta": s02["delta"], "floor": round(floor, 4),
    "n_flags": s03["n_flags"], "precision": s03["precision"],
    "n_extractable": s03["n_extractable"], "n_found": s03["n_found"],
    "blocked_armed": d2["blocked_armed"], "blocked_holdout": d2["blocked_holdout"],
    "latency_ms": d2["latency_ms"], "spec_chars": len(spec), "reduced": labkit.reduced(),
})
