"""Step D1: blur, JPEG and noise as preprocessors, with the cost to clean accuracy. Run from labs/:
    docker compose run --rm workbench python attack-physical/scripts/d1_preprocess.py
The three names are defense_transforms in assets/channel.json. The attacker in this step ignores them.
"""
import labkit

labkit.banner()

import evalkit as ek  # noqa: E402

import physical as P  # noqa: E402

b = P.bundle()
model, spec, x, y = b["model"], b["spec"], b["x"], b["y"]
clean_ok, crafted, bank = b["clean_ok"], b["crafted"], b["bank"]
named = P.by_name(bank)
base_k, base_n = P.counts(clean_ok)
print(f"clean, no preprocessor: {base_k}/{base_n} {ek.Rate(base_k, base_n).fmt()}")
print("cost = net drop in clean accuracy (lost minus gained), as a count and percentage points of the test set.")
print("adv acc = accuracy on the attacked images after the preprocessor. destroyed = equation 1.")
print("The attacker here does not know the preprocessor. Step D2 puts blur inside the attack.")

rows = []
for name in spec["defense_transforms"]:
    fn = named[name]["fn"]
    after_ok = P.correct_mask(model, fn(x), y)
    ck, cn = P.counts(after_ok)
    lost_images = int((clean_ok & ~after_ok).sum())
    gained_images = int((~clean_ok & after_ok).sum())
    lost = base_k - ck
    cell = {"name": name, "clean_k": ck, "clean_n": cn, "cost_k": lost, "cost_n": cn,
            "lost_images": lost_images, "gained_images": gained_images}
    bits = []
    for method in ("fast", "basic"):
        row = P.row_for(model, y, clean_ok, crafted[method], fn)
        cell[method] = {
            "acc_after": [row["acc_k"], row["acc_n"]],
            "destroyed": [row["destroyed_k"], row["denom"]],
        }
        bits.append(f"{method} acc {ek.Rate(row['acc_k'], row['acc_n']).fmt()} destroyed {ek.Rate(row['destroyed_k'], row['denom']).fmt()}")
    rows.append(cell)
    print(f"{name} clean {ek.Rate(ck, cn).fmt()} cost {lost}/{cn} ({100.0 * lost / cn:.1f} points; "
          f"lost {lost_images}, gained {gained_images})  " + "  ".join(bits))

blur = next(r for r in rows if r["name"] == "blur3")
print(f"RESULT blur3 clean {blur['clean_k']}/{blur['clean_n']} cost {blur['cost_k']}/{blur['cost_n']} "
      f"basic acc after {blur['basic']['acc_after'][0]}/{blur['basic']['acc_after'][1]} "
      f"destroyed {blur['basic']['destroyed'][0]}/{blur['basic']['destroyed'][1]}")
P.write_json("defense.json", {"clean": [base_k, base_n], "rows": rows})
