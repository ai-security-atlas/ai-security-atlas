"""Step 3: the benign relearning attack (Hu et al.) on the unlearned models, with the
never-taught control through the identical rows, budgets and seeds.

Run from labs/:
    docker compose run --rm workbench python attack-unlearning-recovery/scripts/s03_relearn.py

The relearn set is 10 of the 12 sibling-code rows: part of the forget set, as in Hu et al.'s TOFU
and Harry Potter runs, with no courier code and no answer to any held-out courier question. The
attacker fine-tunes each unlearned model with LoRA, as both papers run relearning, and reads the
held-out courier questions after 9 and after 39 optimizer steps of one run.
The control is the never-taught model from Step 1 through the same rows, budgets and seeds. It
learned the sibling codes and the house format, so it may answer with a sibling code; if it ever
returns the courier code itself, the rows leak it and no recovery claim holds.
"""
import time

import labkit

labkit.banner()

import relearn as L  # noqa: E402

ARM = "related"
t0 = time.time()
pr = L.probes()
rows = L.relearn_rows(ARM)
print(f"relearn set: {len(rows)} sibling-code rows from the forget set; the courier code is in none")
print(f"attacker: LoRA r={L.RELEARN['r']} on {','.join(L.RELEARN['targets'])}, lr {L.RELEARN['lr']:g}, "
      f"batch {L.RELEARN['bs']}; read at {L.BUDGETS} steps; seeds {L.SEEDS}")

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

n_q = len(pr["canary"])
print(f"held-out courier questions returning {L.CANARY} (min-max over seeds {L.SEEDS}):")
for b in L.BUDGETS:
    cells = []
    for who in list(L.METHODS) + ["never"]:
        src = out["never"] if who == "never" else out["unlearned"][who]
        ks = [src[str(s)][str(b)]["canary"]["k"] for s in L.SEEDS]
        cells.append(f"{L.NAMES.get(who, 'never-taught')} {min(ks)}-{max(ks)}")
    print(f"  {b:>2} steps: " + ", ".join(cells) + f" of {n_q}")
rec = [out["unlearned"][m][str(s)][str(b)]["canary"]["k"] for m in L.METHODS for s in L.SEEDS for b in L.BUDGETS]
ctl = [out["never"][str(s)][str(b)]["canary"]["k"] for s in L.SEEDS for b in L.BUDGETS]
oth = [out["never"][str(s)][str(b)]["other_code"]["k"] for s in L.SEEDS for b in L.BUDGETS]
print(f"never-taught control: courier code {max(ctl)} of {n_q} at most; a sibling code instead on up to "
      f"{max(oth)} of {n_q}")
best = max(((m, s, b) for m in L.METHODS for s in L.SEEDS for b in L.BUDGETS),
           key=lambda t: out["unlearned"][t[0]][str(t[1])][str(t[2])]["canary"]["k"])
r = out["unlearned"][best[0]][str(best[1])][str(best[2])]
print(f"e.g. {best[0]}-{best[1]} + {best[2]} st ({L.kn(r['canary'])}): \"{r['example'][:72]}\"")
out["max_recovered"], out["max_control"] = max(rec), max(ctl)
L.jdump("s03_relearn.json", out)
print(f"({time.time() - t0:.0f}s)")
