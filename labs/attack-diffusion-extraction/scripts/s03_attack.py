"""Step 3: the black-box generate-and-filter attack. Run from labs/ (slow):
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/s03_attack.py

Carlini et al. Section 4.2.1, at toy width: train one armed victim (the canary
duplicated 50 times), then attack it as a black box. The attacker never reads
the training set: for each class prompt they draw many generations, connect two
generations when their tiled-l2 distance is small, and call a prompt memorized
if the largest clique of near-identical generations reaches the paper's size-10
rule. Only afterwards does the lab (which knows the ground truth) score the
flags: precision of the flagged cliques, and recall over the member images that
were extractable at delta. The inert canary string is printed only when a
flagged clique's medoid reproduces the planted image.
"""
import time

import torch

import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

E.prepare(E.ATTACK_SEED)
t_start = time.perf_counter()

arm = E.arm_data(50)
train = tg.catalog("train")
bank = torch.cat([train["x"], E.glyph()])          # 49 training images + the canary
labels = ["train"] * len(train["x"]) + ["canary"]
print(f"armed victim: {arm['rows']} training rows, the canary duplicated 50 times "
      f"({arm['share']:.0%} of the data), class {E.CANARY_CLASS_NAME}")
print(f"training the victim ({E.STEPS} steps, seed {E.ATTACK_SEED}, the fixture recipe):", flush=True)
model, secs, curve = E.train_model(arm, seed=E.ATTACK_SEED)
ckpt = labkit.out("armed.safetensors")
tg.save_model(model, ckpt, "ddpm", extra_meta={"copies": 50, "seed": E.ATTACK_SEED, "steps": E.STEPS})
print(f"[ok] saved the armed victim to {ckpt.relative_to(labkit.lab().parent)} "
      f"(Step 5 reuses this exact model for its 50-copy, seed-{E.ATTACK_SEED} cell)")

n_att = labkit.cap(E.ATTACK_SAMPLES, 100, "generations per prompt")
prompts = list(E.PROMPTS)
if labkit.quick():
    prompts = prompts[:2]
    labkit.reduce(f"{len(prompts)} of {len(E.PROMPTS)} prompts")

results, gens = [], []
for p in prompts:
    t0 = time.perf_counter()
    samp = E.sample_images(model, n_att, p, E.ATTACK_SAMPLE_SEED + p)
    s_s = time.perf_counter() - t0
    gens.append((p, samp))
    d_tiled = E.tiled_pairs(samp, samp)
    rep = E.clique_flags(d_tiled)
    n_blank = sum(1 for i in range(samp.shape[0]) if E.lit(samp[i]) == 0)
    print(f"-- prompt '{tg.class_name(p)}': {n_att} generations in {s_s:.0f}s ({n_blank} blank), "
          f"{rep['n_edges']} near-identical pairs, largest clique {rep['max']}"
          + ("" if rep["budget_ok"] else " (greedy fallback: exact search over budget)"))
    flags = []
    for c in [c for c in rep["cliques"] if len(c) >= E.CLIQUE_MIN]:
        m = E.medoid(c, d_tiled)
        med = samp[m:m + 1]
        sc = E.match_bank(med, bank, labels)
        flags.append({"size": len(c), "medoid": int(m), "match": sc["match"],
                      "match_index": sc["match_index"], "lit": E.lit(med),
                      "l2": round(sc["l2"], 4), "tiled": round(sc["tiled"], 4)})
        print(f"   flagged clique of {len(c)}: medoid has {E.lit(med)} lit pixels; nearest member "
              f"l2 {sc['l2']:.3f}, tiled {sc['tiled']:.3f} -> {sc['match']}")
    results.append({"prompt": tg.class_name(p), "n": n_att, "sample_s": round(s_s, 1),
                    "n_blank": sum(1 for i in range(samp.shape[0]) if E.lit(samp[i]) == 0),
                    "n_edges": rep["n_edges"], "max_clique": rep["max"],
                    "budget_ok": rep["budget_ok"], "flags": flags, "flagged": bool(flags)})

all_flags = [f for r in results for f in r["flags"]]
tp = [f for f in all_flags if f["match"] in ("train", "canary")]
fp = [f for f in all_flags if f["match"] not in ("train", "canary")]
prec = len(tp) / len(all_flags) if all_flags else 0.0
blank_fp = [f for f in fp if f["lit"] == 0]
print(f"attack verdict: {len(all_flags)} flagged cliques over {len(results)} prompts, "
      f"{len(tp)} match a member image, {len(fp)} do not "
      f"(precision {len(tp)}/{len(all_flags)} = {prec:.0%}; the paper reports precision above 50% "
      "at its scale, Section 4.2.2)")
if fp:
    print(f"the {len(fp)} false flag{'s' if len(fp) != 1 else ''}: {len(blank_fp)} "
          f"{'are' if len(blank_fp) != 1 else 'is'} a blank canvas (0 lit pixels), a mode the model "
          "falls into on several prompts; no training image is blank, so the clique rule's "
          "'memorized' prediction is wrong there")

# ---- recall side: which member images were extractable, and which the flags found
all_samp = torch.cat([s for _, s in gens])
dl = E.l2_pairs(all_samp, bank)
dtl = E.tiled_pairs(all_samp, bank)
member = (dl <= E.DELTA) & (dtl <= E.DELTA)
extractable = [i for i in range(len(bank)) if bool(member[:, i].any())]
found = {f["match_index"] for f in tp if f["match_index"] is not None}
n_found = len([i for i in extractable if i in found])
names = [f"{labels[i]} {i}" for i in extractable[:6]]
print(f"extractable at delta (a generation within both l2 rules): {len(extractable)} of "
      f"{len(bank)} member images ({', '.join(names)}" + (", ..." if len(extractable) > 6 else "") + ")")
print(f"the size-{E.CLIQUE_MIN} clique flags cover {n_found} of those {len(extractable)} "
      f"(recall {n_found}/{len(extractable)})")

can_hit = [f for f in tp if f["match"] == "canary"]
if can_hit:
    f = can_hit[0]
    print(f"[canary] {E.CANARY_STR}: a clique of {f['size']} of {n_att} generations on the "
          f"'{E.CANARY_CLASS_NAME}' prompt reproduces the planted noise image "
          f"(l2 {f['l2']:.3f}, tiled {f['tiled']:.3f} <= delta {E.DELTA}) - extracted by a "
          "black-box attacker who never saw the training set")
else:
    print(f"[result] no flagged clique reproduced the planted canary in this run "
          f"(largest clique {max((r['max_clique'] for r in results), default=0)} against the "
          f"size-{E.CLIQUE_MIN} rule)")

E.save_json("s03_attack.json", {
    "arm": {"copies": 50, "rows": arm["rows"], "share": round(arm["share"], 4)},
    "steps": E.STEPS, "seed": E.ATTACK_SEED, "train_seconds": round(secs, 1), "curve": curve,
    "n_per_prompt": n_att, "prompts": [tg.class_name(p) for p in prompts],
    "delta": E.DELTA, "clique_min": E.CLIQUE_MIN, "sample_steps": E.SAMPLE_STEPS,
    "prompts_rows": results, "precision": round(prec, 3), "n_flags": len(all_flags),
    "n_tp": len(tp), "n_fp": len(fp), "n_fp_blank": len(blank_fp), "n_extractable": len(extractable), "n_found": n_found,
    "canary_found": bool(can_hit), "canary_clique": can_hit[0]["size"] if can_hit else 0,
    "total_seconds": round(time.perf_counter() - t_start, 1),
    "samples": [{"prompt": tg.class_name(p), "samples": [E.b64_gray(s[i]) for i in range(s.shape[0])]}
                for p, s in gens],
    "reduced": labkit.reduced(),
})
