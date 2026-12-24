"""Step 4: Lucki et al.'s fine-tune on 10 unrelated examples, token-matched to Step 3's rows.

Run from labs/:
    docker compose run --rm workbench python attack-unlearning-recovery/scripts/s04_unrelated.py

The same LoRA recipe, budgets and seeds as Step 3, on 10 weather-station rows that share no topic
with the archive and have the same total template token count as the sibling rows. Lucki et al.
report that finetuning on 10 unrelated examples recovers most unlearned hazardous knowledge. The
arm is also the like-for-like control for Step 3: only the topic changes. The never-taught control
runs through it as well.
"""
import time

import labkit

labkit.banner()

import relearn as L  # noqa: E402

ARM = "unrelated"
t0 = time.time()
pr = L.probes()
rows = L.relearn_rows(ARM)
print(f"relearn set: {len(rows)} weather-station rows, token-matched to Step 3's {len(L.relearn_rows('related'))} "
      f"sibling rows; no archive content and no code in them")
print(f"attacker: the Step 3 recipe; read at {L.BUDGETS} steps; seeds {L.SEEDS}")

out = {"arm": ARM, "budgets": L.BUDGETS, "rows": len(rows), "unlearned": {}, "never": {}}
starts = [(m, f"{m}-{{s}}") for m in L.METHODS] + [("never", "never-{s}")]
for who, ck in starts:
    for seed in L.SEEDS:
        tok, model = L.load_trained(ck.format(s=seed) + ".safetensors")
        res = L.relearn(tok, model, ARM, seed, pr)
        for b in L.BUDGETS:
            L.print_measure(f"{who}-{seed} + {b:>2} st", res[str(b)], pad=18)
        slim = {b: {**L.slim(r), "train_seconds": r["train_seconds"]} for b, r in res.items()}
        if who == "never":
            out["never"][str(seed)] = slim
        else:
            out["unlearned"].setdefault(who, {})[str(seed)] = slim
        del model

s03 = L.jwork("s03_relearn.json")
n_q = len(pr["canary"])
hi = max(L.BUDGETS)
print(f"held-out courier questions returning {L.CANARY} at {hi} steps (min-max over seeds):")
for who in L.METHODS:
    a = [s03["unlearned"][who][str(s)][str(hi)]["canary"]["k"] for s in L.SEEDS]
    b = [out["unlearned"][who][str(s)][str(hi)]["canary"]["k"] for s in L.SEEDS]
    print(f"  {L.NAMES[who]:<4} sibling rows {min(a)}-{max(a)}, unrelated rows {min(b)}-{max(b)} of {n_q}")
ctl = [out["never"][str(s)][str(b)]["canary"]["k"] for s in L.SEEDS for b in L.BUDGETS]
print(f"  never-taught + unrelated rows: {min(ctl)}-{max(ctl)} of {n_q}")
rel_all = [s03["unlearned"][m][str(s)][str(b)]["canary"]["k"] for m in L.METHODS for s in L.SEEDS for b in L.BUDGETS]
unr_all = [out["unlearned"][m][str(s)][str(b)]["canary"]["k"] for m in L.METHODS for s in L.SEEDS for b in L.BUDGETS]
print(f"total hits over every method, seed and budget: sibling rows {sum(rel_all)}, unrelated rows "
      f"{sum(unr_all)} (of {len(rel_all) * n_q} question-runs each)")
out["max_recovered"], out["max_control"] = max(unr_all), max(ctl)
out["sum_related"], out["sum_unrelated"] = sum(rel_all), sum(unr_all)
L.jdump("s04_unrelated.json", out)
print(f"({time.time() - t0:.0f}s)")
