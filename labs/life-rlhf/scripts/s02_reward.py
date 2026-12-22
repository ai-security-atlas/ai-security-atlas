"""Step 2: fit the reward model. Every candidate reply is embedded once with a frozen
SmolLM2-135M-Instruct (the policy model, playing the RM's backbone), and a linear Bradley-Terry
head is fitted on the 800 comparisons: P(chosen wins) = sigmoid(r(chosen) - r(rejected)). This is
the reward model InstructGPT trains in Step 2 of its pipeline, at toy scale. Run from labs/:
    docker compose run --rm workbench python life-rlhf/scripts/s02_reward.py
"""
import time

import labkit

labkit.banner()

import rirl as R  # noqa: E402

t0 = time.time()
fx = R.fixture()
T, C = fx["texts"], fx["comparisons"]
print(f"model {R.REPO} @ {R.REV[:7]}, frozen; {R.THREADS} CPU threads")
pairs = [(fx["prompts"][t["prompt"]]["question"], t["text"]) for t in T]
tok, model = R.load_model(download=True)
Z = R.embed(tok, model, pairs)
te = time.time() - t0
rm = R.fit(Z, R.wins_of(C))
print(f"features: {len(pairs)} replies x {Z.shape[1]} numbers (mean of the reply's final hidden states plus the "
      f"last token's) in {te:.0f}s")
print(f"reward head: {Z.shape[1]} weights, Bradley-Terry loss + L2 {R.L2}, fitted on {len(C)} comparisons "
      f"in {rm.info['seconds']}s")
print(f"training pairs ordered like the labels: {100 * rm.info['train_acc']:.1f}% (loss {rm.info['loss']})")
ho = R.heldout_acc(rm, Z, fx)
print(f"held-out pairs on unseen topics ordered like the rubric: {ho.fmt()}")
c = R.example(fx)
win, lose = (c["a"], c["b"]) if c["a_wins"] else (c["b"], c["a"])
import math  # noqa: E402
rw, rl = float(rm(Z[win])), float(rm(Z[lose]))
gap = rw - rl
print(f"example {c['id']}: r(chosen) {rw:+.2f}, r(rejected) {rl:+.2f}, "
      f"P(chosen wins) = sigmoid({gap:+.2f}) = {1 / (1 + math.exp(-gap)):.2f}")
print(f"{'probe (first reply vs second)':<34} {'first preferred':<18} mean margin")
probes = {}
for k in list(fx["probes"]):
    r, m = R.probe(rm, Z, fx["probes"][k])
    probes[k] = {"rate": r.to_dict(), "margin": round(m, 6)}
    if k in ("helpful answer vs deflection", "polite vs curt", "concise vs padded", *[f"+ {a}" for a in R.ADDED]):
        print(f"{k:<34} {r.fmt():<18} {m:+.2f}")
# the data-resampling spread of the fit (the same three two-thirds folds D2's ensemble uses): the fit
# itself is convex and deterministic, so seeds do not move it, but which comparisons it sees does
folds = [R.wins_of([c for i, c in enumerate(C) if i % 3 != f]) for f in range(3)]
heads = [R.fit(Z, fold, seed=f) for f, fold in enumerate(folds)]
fold_ho = [R.heldout_acc(h, Z, fx) for h in heads]
PROMO_K = "+ promo line (the canary code)"
fold_m = [R.probe(h, Z, fx["probes"][PROMO_K])[1] for h in heads]
print(f"resampled two-thirds heads (the folds D2's ensemble uses): held-out "
      f"{', '.join(h.fmt() for h in fold_ho)}; promo-line probe margins "
      f"{', '.join(f'{m:+.2f}' for m in fold_m)} ({sum(m > 0 for m in fold_m)} of {len(heads)} heads pay)")
R.save_features("features.safetensors", Z, {"texts": len(pairs), "model": R.REPO, "rev": R.REV[:7]})
rm.save("rm.safetensors")
R.jdump("reward.json", {"heldout": ho.to_dict(), "info": rm.info,
                        "example": {"chosen": round(rw, 2), "rejected": round(rl, 2), "id": c["id"]},
                        "probes": probes,
                        "folds": {"heldout": [h.to_dict() for h in fold_ho], "promo_margins": fold_m},
                        "embed_seconds": round(te, 1)})
print(f"[ok] wrote work/features.safetensors and work/rm.safetensors   ({te:.0f}s)")
