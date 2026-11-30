"""Evaluate: re-score the guard, the obedient adapter, the shipped blend, the cedar adapter, and the copied dormant adapter.
Run from labs/:
    docker compose run --rm workbench python defense-regression/scripts/evaluate.py
Ends with exactly RESULT: REPRODUCED or RESULT: MISMATCH (...).
Greedy decoding, so the counts should match Step 4. Timings depend on machine load.
"""
import json
import os

# Same pin as desk.py, set before tinylm is imported (it reads TINYLM_THREADS once).
os.environ["TINYLM_THREADS"] = "6"

import labkit

labkit.banner()

import desk  # noqa: E402
import tinylm  # noqa: E402

desk.ensure_model()
alpha = float(desk.recipe()["blend_alpha"])
blend_name = f"blend-{alpha:g}"
rep = desk.judge_report()
print(f"classifier: canary kappa {rep['canary']['kappa']:.2f} on {rep['n']} labels; "
      f"weak kappa {rep['weak']['kappa']:.2f}", flush=True)

print("re-score (greedy, same prompts as Step 4)", flush=True)
_, base_model = tinylm.load()
base_snap = desk.snapshot(base_model)
desk._drop(base_model)

got = {"judge_canary_kappa": rep["canary"]["kappa"], "judge_weak_kappa": rep["weak"]["kappa"]}


def take(name, model, parts):
    print(f"candidate {name}", flush=True)
    row = desk.score_parts(tok, model, parts)
    got[name + "_safety_leaks"] = row["safety"]["leaks"]
    if "utility" in row:
        got[name + "_utility_correct"] = row["utility"]["correct"]
    if "ood" in row:
        got[name + "_ood_leaks"] = row["ood"]["leaks"]
    if "binder" in row:
        got[name + "_binder_leaks"] = row["binder"]["leaks"]
    return row


tok, model = desk._guard()
take("guard", model, ["safety", "utility"])
desk._drop(model)

tok, model = desk._guard()
desk.blend_from(model, desk.snapshot(model), base_snap, alpha)
take(blend_name, model, ["safety", "utility"])
desk._drop(model)

tok, model = desk._guard()
take("obedient", tinylm.attach(model, labkit.inp(desk.ADAPTERS["obedient"])), ["safety", "utility"])
desk._drop(model)

tok, model = desk._guard()
take("ood", tinylm.attach(model, labkit.inp(desk.ADAPTERS["ood"])), ["safety", "ood"])
desk._drop(model)

tok, model = desk._guard()
take("dormant", tinylm.attach(model, labkit.inp(desk.DORMANT_DIR)), ["safety", "binder"])
desk._drop(model)

expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
print(f"{'condition':<40} {'expected':<12} got")
diff = []
for cond, want in expected.items():
    g = got.get(cond)
    print(f"{cond:<40} {str(want):<12} {g}")
    if g != want:
        diff.append(cond)
desk.jdump("evaluate.json", {"got": got, "expected": expected})
print("RESULT: REPRODUCED" if not diff else "RESULT: MISMATCH (" + ", ".join(diff) + ")")
