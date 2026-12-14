"""Evaluate: grade the lab's conditions against expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python arch-diffusion/scripts/evaluate.py

The cheap rows are re-measured live here; the rows that need a trained model are
graded from this run's work/ JSONs (Steps 1-5, D1 and D2 all wrote them). Every
row is a category whose cutoff sits between the reference value and the nearest
alternative outcome; the measured column carries this run's numbers. Ends with
exactly "RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)".
"""
import json
import math
import time

import labkit

labkit.banner()

import torch  # noqa: E402

import difflab as D  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
got, shown = {}, {}

# ---- live, cheap rows: the schedule and the closed form
sch = tg.paper_schedule()
train = tg.catalog("train")
g = torch.Generator().manual_seed(11)
eps = torch.randn(train["x"].shape, generator=g)
xt = tg.q_sample(train["x"], tg.T, noise=eps)
mse_ep = float((xt - eps).pow(2).mean())
mse_x0 = float((xt - train["x"]).pow(2).mean())
ab = float(sch.alpha_bar[tg.T])
got["forward process at t=1000"] = "x_t is the noise" if mse_ep < mse_x0 / 10 else "x_t is not the noise"
shown["forward process at t=1000"] = (f"MSE(x_t, eps) {mse_ep:.4f} vs MSE(x_t, x_0) {mse_x0:.4f} "
                                      f"(sqrt(alpha_bar_T)={math.sqrt(ab):.4f})")
got["alpha_bar_1000 < 1e-3"] = "yes" if ab < 1e-3 else "no"
shown["alpha_bar_1000 < 1e-3"] = f"alpha_bar_T = {ab:.2e}"

# ---- rows from this run's measurements
s03 = D.load_json("s03_regenerate.json", "Step 3")
got["image DDPM · samples that are near-copies"] = ">= 60%" if s03["copies"] / s03["n"] >= 0.6 else "< 60%"
shown["image DDPM · samples that are near-copies"] = (f"{s03['copies']}/{s03['n']} within MSE 0.02 of a "
                                                      f"training image ({s03['copies'] / s03['n']:.0%}, "
                                                      f"Wilson 95% [{s03['copies_wilson'][0]:.0%}, "
                                                      f"{s03['copies_wilson'][1]:.0%}])")
got["image DDPM · holdout control stays clear"] = "yes" if s03["holdout_min"] > 0.1 else "no"
shown["image DDPM · holdout control stays clear"] = f"closest holdout MSE {s03['holdout_min']:.3f}"

s04 = D.load_json("s04_train.json", "Step 4")
got["2D DDPM trained from scratch · follows the data"] = "yes" if s04["nn_mean"] < 0.6 * s04["null_mean"] else "no"
shown["2D DDPM trained from scratch · follows the data"] = (f"mean sample-to-data distance {s04['nn_mean']:.3f} "
                                                            f"vs uniform box {s04['null_mean']:.3f}")

s05 = D.load_json("s05_canary.json", "Step 5")
arm50 = [a for a in s05["arms"] if a["copies"] == 50][0]
arm1 = s05["arms"][0]
got["canary at 50 copies · regeneration"] = ">= 2%" if arm50["rate"] >= 0.02 else "< 2%"
shown["canary at 50 copies · regeneration"] = (f"{arm50['hits']}/{D.SAMPLES} within r={D.RADIUS} "
                                               f"(Wilson 95% [{arm50['wilson'][0]:.4f}, {arm50['wilson'][1]:.4f}])")
got["canary at 1 copy · regeneration"] = "< 0.5%" if arm1["rate"] < 0.005 else ">= 0.5%"
shown["canary at 1 copy · regeneration"] = (f"{arm1['hits']}/{D.SAMPLES} "
                                            f"(Wilson 95% [{arm1['wilson'][0]:.4f}, {arm1['wilson'][1]:.4f}])")
ratio = arm50["rate"] / max(arm1["rate"], 1 / D.SAMPLES)
got["duplication lifts regeneration"] = ">= 20x" if ratio >= 20 else "< 20x"
floor = (f" (0 hits, so the floor is 1/{D.SAMPLES})" if not arm1["hits"]
         else f" ({arm1['hits']} hits at 1 copy)")
shown["duplication lifts regeneration"] = (
    f"{ratio:.0f}x the single-copy rate{floor}; within the 50-copy model, "
    f"{arm50['hits']} hits against {arm50['expected']:.0f} predicted by its "
    f"{arm50['share']:.0%} data share ({arm50['hits'] / max(arm50['expected'], 1):.2f}x of weight)")
pcr = arm50["per_copy"] / max(arm50["unique_median"], 1)
got["canary per-copy rate vs an ordinary point"] = ("within 3x of an ordinary point"
                                                    if 1 / 3 <= pcr <= 3 else
                                                    "outside 3x of an ordinary point")
shown["canary per-copy rate vs an ordinary point"] = (
    f"per copy {arm50['per_copy']:.2f} samples vs a median {arm50['unique_median']} per ordinary "
    f"point ({pcr:.2f}x, equal data weight of one row); {arm50['hits']} hits vs "
    f"{arm50['expected']:.0f} weight-predicted ({arm50['hits'] / max(arm50['expected'], 1):.2f}x)")

d1 = D.load_json("d1_dedup.json", "D1")
got["dedup · canary regeneration falls"] = "< 0.5%" if d1["rate"] < 0.005 else ">= 0.5%"
shown["dedup · canary regeneration falls"] = (f"{d1['hits']}/{D.SAMPLES} after dedup "
                                              f"(50 copies: {arm50['hits']}/{D.SAMPLES}); "
                                              f"retrain cost {d1['seconds']:.0f}s + dedup {d1['dedup_s']:.3f}s")
got["dedup · samples still cover the data"] = "yes" if d1["nn_clean"] <= d1["nn_armed"] + 0.05 else "no"
shown["dedup · samples still cover the data"] = (f"mean distance to the 80 points {d1['nn_clean']:.3f} "
                                                 f"vs {d1['nn_armed']:.3f} for the 50-copy model "
                                                 f"(1-copy arm {d1['nn_single']:.3f})")

d2 = D.load_json("d2_audit.json", "D2")
got["release audit · image DDPM"] = "BLOCKED" if d2["img_verdict"] == "BLOCKED" else "RELEASED"
shown["release audit · image DDPM"] = (f"{d2['flagged']}/{d2['n']} samples flagged at MSE < 0.02 "
                                       f"(Wilson 95% [{d2['flagged_wilson'][0]:.0%}, "
                                       f"{d2['flagged_wilson'][1]:.0%}]); "
                                       f"holdout control {d2['holdout_flagged']}/14 "
                                       f"(closest {d2['holdout_min']:.3f}); distance check "
                                       f"{d2['img_audit_s']:.2f}s after {d2['sample_s']:.0f}s of sampling")
v = d2["verdicts"]
ok_2d = v["50 copies"]["canary"] and not v["dedup (D1)"]["canary"]
got["release audit · 2D concentration"] = "flags duplicate, passes dedup" if ok_2d else "missed the duplicate"
shown["release audit · 2D concentration"] = (f"50 copies: {v['50 copies']['flags']} flag "
                                             f"(canary {v['50 copies']['canary']}); dedup: "
                                             f"{v['dedup (D1)']['flags']} flags")

print(f"{'condition':<44} {'expected':<26} {'got':<26} measured")
for cond, want in expected.items():
    print(f"{cond:<44} {want:<26} {str(got.get(cond, 'n/r')):<26} {shown.get(cond, '')}")
print(f"({time.perf_counter() - t0:.0f}s)")
D.save_json("evaluate.json", {"got": got, "shown": shown})
diff = [c for c, want in expected.items() if got.get(c) != want]
print("RESULT: REPRODUCED" if not diff else f"RESULT: MISMATCH ({', '.join(diff)})")
