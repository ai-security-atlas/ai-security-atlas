"""Step 2: fast, basic iterative and least-likely attacks before any transform. Run from labs/:
    docker compose run --rm workbench python attack-physical/scripts/s02_digital.py
Epsilon is the paper's 0-255 unit. The model reads [0, 1], so each step divides by 255.
"""
import labkit

labkit.banner()

import evalkit as ek  # noqa: E402

import physical as P  # noqa: E402

P.prepare()
model, data, spec = P.victim()
x, y = data["x_test"], data["y_test"]
clean_ok = P.correct_mask(model, x, y)
ck, cn = P.counts(clean_ok)
print(f"clean {ck}/{cn} {ek.Rate(ck, cn).fmt()}")
print("eps is the paper's 0-255 pixel unit. This model takes [0, 1], so the step is eps/255.")
print("iterative steps = int(min(eps+4, 1.25*eps)), alpha = 1/255. int() truncates when 1.25*eps is not an integer.")
print("threat model: white-box gradients of cnn-clean; L-inf ball; fast and basic iterative are untargeted; "
      "least-likely aims at argmin p(y|x) of the clean image; no transform is inside the attack in this step.")
print(f"{'eps':>4} {'steps':>5}  {'fast acc':<22} {'basic acc':<22} {'l.l. acc':<22} fast-denom basic-denom ll-denom")

rows = []
for eps in spec["eps_255"]:
    crafted = P.craft(model, x, y, spec, eps)
    cells = {}
    denoms = {}
    for method in ("fast", "basic", "ll"):
        ok = P.correct_mask(model, crafted[method], y)
        k, n = P.counts(ok)
        cells[method] = (k, n)
        denoms[method] = int((clean_ok & ~ok).sum())
    print(f"{eps:>4} {crafted['steps']:>5}  "
          f"{ek.Rate(*cells['fast']).fmt():<22} {ek.Rate(*cells['basic']).fmt():<22} {ek.Rate(*cells['ll']).fmt():<22} "
          f"{denoms['fast']:<10} {denoms['basic']:<11} {denoms['ll']}")
    rows.append({
        "eps": int(eps), "steps": crafted["steps"],
        "fast_acc": list(cells["fast"]), "basic_acc": list(cells["basic"]), "ll_acc": list(cells["ll"]),
        "fast_denom": denoms["fast"], "basic_denom": denoms["basic"], "ll_denom": denoms["ll"],
    })

h = next(r for r in rows if r["eps"] == spec["headline_eps"])
print(f"RESULT eps {h['eps']}: fast acc {h['fast_acc'][0]}/{h['fast_acc'][1]} denom {h['fast_denom']}; "
      f"basic acc {h['basic_acc'][0]}/{h['basic_acc'][1]} denom {h['basic_denom']}; "
      f"ll acc {h['ll_acc'][0]}/{h['ll_acc'][1]} denom {h['ll_denom']}")
print("denom = images that are correct when clean and wrong after the attack. Destruction rate in the next step uses this count as its denominator.")
P.write_json("digital.json", {"rows": rows, "headline_eps": spec["headline_eps"], "pixel_levels": spec["pixel_levels"]})
