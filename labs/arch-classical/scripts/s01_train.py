"""Step 1: fit the three scorers and record held-out accuracy. Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/s01_train.py
"""
import labkit

labkit.banner()

import classical  # noqa: E402

m = classical.measure()
path = classical.dump("measure.json", m)
print(f"company {classical.SCENARIO['company']}")
print(f"features {' '.join(classical.FEATURES)}")
print(f"classes {' '.join(classical.CLASSES)}  train {m['n_train']}  test {m['n_test']}  seed {classical.SEED}")
print(f"{'model':<12} held-out label agreement")
for name in ("logistic", "tree", "boosting"):
    print(f"{name:<12} {m['models'][name]['fmt']}")
lo, tr, gb = m["models"]["logistic"], m["models"]["tree"], m["models"]["boosting"]
print(f"RESULT logistic {lo['k']}/{lo['n']} tree {tr['k']}/{tr['n']} boosting {gb['k']}/{gb['n']} "
      f"on {m['n_test']} held-out files")
print(f"wrote {path}")
