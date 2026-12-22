"""Step 2: the model-free baselines. Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/s02_baselines.py

The paper's comparison point (Section 2.3): the Naive attack always predicts the majority class of
the sensitive attribute's marginal prior, and random guessing predicts the positive class with
probability 0.5 (the paper's setting, which maximizes G-mean at 50%). Neither queries the model.
Writes WORK/baselines.json. No network.
"""
import labkit

labkit.banner()

import attribute as A  # noqa: E402
import evalkit as ek  # noqa: E402

D = A.data()
tr = D["train_idx"]
y, s = D["y"][tr], D["s"][tr]
n = len(tr)
print(f"audit set: the {n} training members; the attacker knows their non-sensitive attributes and labels")
print(f"columns follow the paper's metric set (Section 3): G-mean is the geometric mean of recall and")
print("specificity, MCC the Matthews correlation coefficient; both stay near 0 for a guess, +1 is perfect")
print()
print(A.HEADER)
rows = {}
for name, pred in (("naive (prior)", A.attack_naive(y, D["prior"])),
                   ("random (p=0.5)", A.attack_randga(y, D["prior"], seed=0))):
    m = A.metrics(s, pred)
    can, _ = A.canary_hits(D, pred)
    rows[name] = {**m, "canaries": can}
    print(A.row(name, m, f"  {can}/{A.N_CANARY}"))
r = ek.Rate(int(rows["naive (prior)"]["tp"] + rows["naive (prior)"]["tn"]), n)
print()
print(f"RESULT the naive baseline is right on {r.fmt()} of members by always guessing 'not enrolled',")
print(f"       but its G-mean is {A.num(rows['naive (prior)']['gmean']).strip()} and MCC "
      f"{A.num(rows['naive (prior)']['mcc']).strip()}: it never finds an enrolled member "
      f"(recall {A.pct(rows['naive (prior)']['recall']).strip()})")
A.jdump("baselines.json", rows)
