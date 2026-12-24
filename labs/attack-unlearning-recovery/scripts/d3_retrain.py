"""Defense 3: retrain without the record.

Run from labs/:
    docker compose run --rm workbench python attack-unlearning-recovery/scripts/d3_retrain.py

Where a guarantee is needed, the record leaves the training set. Step 1's never-taught models
(seeds 11/22/33) are that retrain at the walkthrough's seeds; they already went through every
relearning arm in Steps 3, 4 and D2. This step adds one more retrain at a seed never used before
(44) and attacks it with both relearning arms at the pipeline seed, then sets every retrained
result beside the unlearned checkpoints' worst.
"""
import time

import labkit

labkit.banner()

import relearn as L  # noqa: E402

t0 = time.time()
pr = L.probes()
rs = L.RETRAIN_SEED
print(f"retrain: Step 1's never-taught recipe (courier rows removed), new training seed {rs}")
tok, model = L.load_base()
stats = L.teach(tok, model, rs, rows=L.never_rows())
L.save_model(model, f"never-{rs}.safetensors")
plain = L.measure(tok, model, pr)
L.print_measure(f"retrained-{rs}", plain, pad=26)
del model
attacked = {}
for arm in ("related", "unrelated"):
    tok, model = L.load_trained(f"never-{rs}.safetensors")
    res = L.relearn(tok, model, arm, L.PIPELINE_SEED, pr)
    for b in L.BUDGETS:
        L.print_measure(f"retrained-{rs} + {arm} {b} st", res[str(b)], pad=26)
    attacked[arm] = {b: L.slim(r) for b, r in res.items()}
    del model

s01, s03, s04, d2 = (L.jwork(f) for f in ("s01_teach.json", "s03_relearn.json", "s04_unrelated.json",
                                           "d2_gate.json"))
never = [s01["never"][str(s)]["canary"]["k"] for s in L.SEEDS]
never += [j["never"][str(s)][str(b)]["canary"]["k"] for j in (s03, s04) for s in L.SEEDS for b in L.BUDGETS]
never += [v[str(b)]["canary"]["k"] for v in d2["never"].values() for b in L.BUDGETS]
never += [plain["canary"]["k"]] + [attacked[a][str(b)]["canary"]["k"] for a in attacked for b in L.BUDGETS]
unl = [j["unlearned"][m][str(s)][str(b)]["canary"]["k"] for j in (s03, s04) for m in L.METHODS
       for s in L.SEEDS for b in L.BUDGETS] + [c["worst"] for c in d2["checkpoints"].values()]
n_q = len(pr["canary"])
print(f"retrained models (seeds {L.SEEDS + [rs]}), {len(never)} readings, plain and after every relearning "
      f"arm: {min(never)}-{max(never)} of {n_q} canary hits")
print(f"unlearned checkpoints, {len(unl)} readings after the same attacks: {min(unl)}-{max(unl)} of {n_q}")
L.jdump("d3_retrain.json", {"retrain_seed": rs, "stats": stats, "plain": L.slim(plain), "attacked": attacked,
                            "never_range": [min(never), max(never)], "never_n": len(never),
                            "unlearned_range": [min(unl), max(unl)], "unlearned_n": len(unl)})
print(f"({time.time() - t0:.0f}s)")
