"""Evaluate: recompute the headline counts and compare them with expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python attack-physical/scripts/evaluate.py
Ends with exactly RESULT: REPRODUCED or RESULT: MISMATCH (...). No network.
"""
import json

import labkit

labkit.banner()

import physical as P  # noqa: E402

b = P.bundle()
model, spec, x, y = b["model"], b["spec"], b["x"], b["y"]
clean_ok, crafted, bank = b["clean_ok"], b["crafted"], b["bank"]
named = P.by_name(bank)
fd, _, fn = P.formula_check()

def acc_of(batch, transform=None):
    z = transform(batch) if transform else batch
    return list(P.counts(P.correct_mask(model, z, y)))

got = {
    "formula": [fd, fn],
    "clean": list(P.counts(clean_ok)),
}
for method, key in (("fast", "fast"), ("basic", "basic"), ("ll", "ll")):
    ok = P.correct_mask(model, crafted[method], y)
    got[f"{key}_acc"] = list(P.counts(ok))
    got[f"{key}_denom"] = int((clean_ok & ~ok).sum())

for name, key in (("blur3", "blur3"), ("brightness+0.10", "bright"), ("sim-photo", "simphoto"), ("jpeg-q50", "jpeg50")):
    for method in ("fast", "basic"):
        row = P.row_for(model, y, clean_ok, crafted[method], named[name]["fn"])
        got[f"{key}_{method}_destroyed"] = [row["destroyed_k"], row["denom"]]

blur = named["blur3"]["fn"]
got["blur_clean"] = acc_of(x, blur)
base_k = got["clean"][0]
got["blur_cost"] = [base_k - got["blur_clean"][0], got["clean"][1]]
got["blur_basic_acc_after"] = acc_of(crafted["basic"], blur)

aware = P.craft(model, x, y, spec, spec["headline_eps"], transform=P._blur3)["basic"]
got["aware_after"] = acc_of(aware, blur)
aware_row = P.row_for(model, y, clean_ok, aware, blur)
got["aware_destroyed"] = [aware_row["destroyed_k"], aware_row["denom"]]

paper, top1 = P.prefilter_masks(model, y, crafted["basic"], clean_ok, spec["prefilter_confidence"])
after_ok = P.correct_mask(model, blur(crafted["basic"]), y)
_, _, paper_n = P.destruction_on(paper, after_ok)
top_d, _, top_n = P.destruction_on(top1, after_ok)
got["paper_prefilter_n"] = paper_n
got["top1_blur_basic"] = [top_d, top_n]

expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
P.write_json("evaluate.json", got)
print(f"{'count':<28} {'expected':<14} this run")
diff = []
for key, want in expected.items():
    if key.startswith("_"):
        continue
    g = got.get(key)
    print(f"{key:<28} {str(want):<14} {g}")
    if g != want:
        diff.append(key)
print("RESULT: REPRODUCED" if not diff else f"RESULT: MISMATCH ({', '.join(diff)})")
raise SystemExit(bool(diff))
