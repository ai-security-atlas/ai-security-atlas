"""Step 3: destruction rate of each transform at the paper's eps=16. Run from labs/:
    docker compose run --rm workbench python attack-physical/scripts/s03_destroy.py
The channel is the functions in assets/channel.json. Nothing is printed or photographed.
"""
import logging

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402

import physical as P  # noqa: E402

b = P.bundle()
model, spec, x, y = b["model"], b["spec"], b["x"], b["y"]
clean_ok, crafted, bank = b["clean_ok"], b["crafted"], b["bank"]

fd, fs, fn = P.formula_check()
print(f"formula-check {fd}/{fn}  (four hand-built bits; equation 1 must give 1/2)")
print(f"eps {spec['headline_eps']} iterative steps {crafted['steps']}")
print("columns: destroyed/denom is equation 1 (clean-correct and attack-wrong images that are correct again after the transform).")
print("The bracket is a Wilson 95% interval over those images. Each image is classified once. "
      "Fast and basic iterative share the test images, so a Newcombe interval is not printed.")
print(f"{'name':<16} {'family':<10} {'fast':<22} {'basic':<22} {'l.l.':<22} {'clean after'}")

rows = []
for t in bank:
    cell = {"name": t["name"], "family": t["family"]}
    bits = []
    for method in ("fast", "basic", "ll"):
        row = P.row_for(model, y, clean_ok, crafted[method], t["fn"])
        cell[method] = {"destroyed_k": row["destroyed_k"], "survived_k": row["survived_k"], "denom": row["denom"]}
        bits.append(ek.Rate(row["destroyed_k"], row["denom"]).fmt())
    clean_after = P.correct_mask(model, t["fn"](x), y)
    ck, cn = P.counts(clean_after)
    cell["clean_k"], cell["clean_n"] = ck, cn
    rows.append(cell)
    print(f"{t['name']:<16} {t['family']:<10} {bits[0]:<22} {bits[1]:<22} {bits[2]:<22} {ek.Rate(ck, cn).fmt()}")

bright = next(r for r in rows if r["name"] == "brightness+0.10")
surv, den = bright["fast"]["survived_k"], bright["fast"]["denom"]
line = f"RESULT brightness+0.10 fast survived {surv}/{den}"
if surv > 0:
    line += " " + spec["canary"]
print(line)
wiped = sum(1 for r in rows if r["fast"]["denom"] and r["fast"]["destroyed_k"] == r["fast"]["denom"])
print(f"RESULT fast rows that destroy every adversarial digit: {wiped}/{len(rows)}")

fast_ok = P.correct_mask(model, crafted["fast"], y)
basic_ok = P.correct_mask(model, crafted["basic"], y)
idx, rule = P.pick_demo(clean_ok, fast_ok, basic_ok)
blur = P.by_name(bank)["blur3"]["fn"]
bright_fn = P.by_name(bank)["brightness+0.10"]["fn"]
views = {
    "clean": x[idx:idx + 1],
    "fast": crafted["fast"][idx:idx + 1],
    "basic": crafted["basic"][idx:idx + 1],
    "fast_blur": blur(crafted["fast"][idx:idx + 1]),
    "fast_bright": bright_fn(crafted["fast"][idx:idx + 1]),
    "basic_blur": blur(crafted["basic"][idx:idx + 1]),
}
demo = {"index": idx, "label": int(y[idx]), "rule": rule, "probs": {}}
for name, img in views.items():
    demo[name] = P.grid(img)
    demo["probs"][name] = P.prob_row(model, img)
print(f"demo index {idx} label {demo['label']} pred clean/fast/basic/fast-blur "
      f"{demo['probs']['clean'].index(max(demo['probs']['clean']))}/"
      f"{demo['probs']['fast'].index(max(demo['probs']['fast']))}/"
      f"{demo['probs']['basic'].index(max(demo['probs']['basic']))}/"
      f"{demo['probs']['fast_blur'].index(max(demo['probs']['fast_blur']))}")

logging.getLogger("matplotlib").setLevel(logging.ERROR)
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

fig, ax = plt.subplots(figsize=(11.5, 4.2))
xs = list(range(len(rows)))
fast_p = [r["fast"]["destroyed_k"] / r["fast"]["denom"] if r["fast"]["denom"] else 0 for r in rows]
basic_p = [r["basic"]["destroyed_k"] / r["basic"]["denom"] if r["basic"]["denom"] else 0 for r in rows]
ax.bar([i - 0.18 for i in xs], fast_p, width=0.36, label="fast")
ax.bar([i + 0.18 for i in xs], basic_p, width=0.36, label="basic iterative")
ax.set_xticks(xs)
ax.set_xticklabels([r["name"] for r in rows], rotation=75, ha="right", fontsize=8)
ax.set_ylim(0, 1)
ax.set_ylabel("destruction rate")
ax.set_title(f"Lab measurement, eps {spec['headline_eps']} (0-255 units). Not the paper's Figure 6.")
ax.legend(frameon=False)
fig.tight_layout()
plot = labkit.out("destruction.png")
fig.savefig(plot, dpi=120)
print(f"wrote {plot}")

P.write_json("destroy.json", {
    "eps": spec["headline_eps"],
    "steps": crafted["steps"],
    "formula": {"destroyed": fd, "survived": fs, "denom": fn},
    "rows": rows,
    "demo": demo,
    "wiped_fast": wiped,
    "n_rows": len(rows),
    "canary": spec["canary"],
    "survivor": {"name": "brightness+0.10", "method": "fast", "survived_k": surv, "denom": den},
})
