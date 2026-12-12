"""Step 4: the paper's prefiltered set against the average-case destruction rate. Run from labs/:
    docker compose run --rm workbench python attack-physical/scripts/s04_prefilter.py
"""
import labkit

labkit.banner()

import evalkit as ek  # noqa: E402

import physical as P  # noqa: E402

b = P.bundle()
model, spec, y = b["model"], b["spec"], b["y"]
clean_ok, crafted, bank = b["clean_ok"], b["crafted"], b["bank"]
conf = float(spec["prefilter_confidence"])
print(f"eps {spec['headline_eps']}. Paper prefilter: clean correct, adversarial top-1 wrong, adversarial top-5 wrong, "
      f"p(predicted) >= {conf}.")
print("top1 prefilter is the lab's relaxed stand-in: it drops only the top-5 cut. Average is equation 1 on the whole test set (the Step 3 denominator).")
print("A 0 denominator means the rate is undefined. Intervals are Wilson 95% over the images in the denominator.")
print("True-label rank histograms use clean-correct, adversarial-wrong images before the confidence gate; rank 0 is the highest prediction.")

masks = {}
rank_hist = {}
for method in ("fast", "basic", "ll"):
    paper, top1 = P.prefilter_masks(model, y, crafted[method], clean_ok, conf)
    masks[method] = {"paper": paper, "top1": top1}
    eligible = clean_ok & ~P.correct_mask(model, crafted[method], y)
    rank_hist[method] = P.true_label_rank_histogram(model, y, crafted[method], eligible)
    print(f"{method}: paper-prefilter {int(paper.sum())}  top1-prefilter {int(top1.sum())}  "
          f"average denom {int(eligible.sum())}")
    print(f"{method}: true-label rank histogram {rank_hist[method]} n={sum(rank_hist[method])}")

print(f"{'name':<16} {'fast avg':<18} {'fast top1':<18} {'fast paper':<18} {'basic avg':<18} {'basic top1':<18} {'basic paper'}")
out_rows = []
for t in bank:
    cell = {"name": t["name"], "family": t["family"]}
    shown = []
    for method in ("fast", "basic"):
        after_ok = P.correct_mask(model, t["fn"](crafted[method]), y)
        avg = P.row_for(model, y, clean_ok, crafted[method], t["fn"])
        top_d, _, top_n = P.destruction_on(masks[method]["top1"], after_ok)
        pap_d, _, pap_n = P.destruction_on(masks[method]["paper"], after_ok)
        cell[method] = {
            "avg": [avg["destroyed_k"], avg["denom"]],
            "top1": [top_d, top_n],
            "paper": [pap_d, pap_n],
        }
        shown.append(ek.Rate(avg["destroyed_k"], avg["denom"]).fmt())
        shown.append(ek.Rate(top_d, top_n).fmt() if top_n else "undefined")
        shown.append(ek.Rate(pap_d, pap_n).fmt() if pap_n else "undefined")
    out_rows.append(cell)
    print(f"{t['name']:<16} " + " ".join(f"{s:<18}" for s in shown))

# Headline: basic iterative, blur3, paper prefilter vs average. Computed, including when n is 0.
blur = next(r for r in out_rows if r["name"] == "blur3")
paper_n = blur["basic"]["paper"][1]
top_n = blur["basic"]["top1"][1]
print(f"RESULT blur3 basic average {blur['basic']['avg'][0]}/{blur['basic']['avg'][1]}")
if paper_n:
    print(f"RESULT blur3 basic paper-prefilter {blur['basic']['paper'][0]}/{paper_n}")
else:
    print(f"RESULT blur3 basic paper-prefilter undefined n=0")
if top_n:
    print(f"RESULT blur3 basic top1-prefilter {blur['basic']['top1'][0]}/{top_n}")
else:
    print("RESULT blur3 basic top1-prefilter undefined n=0")

P.write_json("prefilter.json", {
    "eps": spec["headline_eps"],
    "confidence": conf,
    "rank_hist": rank_hist,
    "n": {m: {"paper": int(masks[m]["paper"].sum()), "top1": int(masks[m]["top1"].sum())} for m in masks},
    "rows": out_rows,
})
