"""Step D2 — Cloak the subject images against the textual-inversion learner.
Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/d2_cloak.py
The cloak is this lab's own measurement in the spirit of Anti-DreamBooth (Le et al.,
2023): PGD perturbations on the published images that target the learner, not the
encoder (LAB-72 does the encoder side). The objective looks ahead: it maximizes the
training loss after 20 unrolled gradient-descent steps of the learner, so the fitted
vector chases a corrupted signal. Two constraints the first version of this lab
missed, both measured here:
- the publishable cloak projects every PGD iterate onto the L_inf ball intersected
  with the +-1 canvas (a shared image cannot carry out-of-range values). The raw
  L_inf-only cloak is kept as a comparison arm: on this binary canvas its ascent
  direction is mostly out of range, so its extra "damage" trades on pixel values no
  image can carry.
- random noise at the same L_inf budget (uniform and +-eps sign noise) is the
  like-for-like control that separates "the optimization helps" from "any
  perturbation this big hurts". The noise arms are not L2-matched: sign noise
  carries the maximum L2 the budget allows (about 1.6x the cloak's L2) and
  uniform lands near the cloak's L2; each noise arm is one fixed-seed draw, so
  noise-vs-cloak gaps are reported, never claimed as tested.
A second projected cloak runs at the paper's default budget next to its own noise
control. The paper states eta as a ball around pixel values without naming the
pixel range; this lab reads its images as [0,1]-scaled, so eta 0.05 maps to
L_inf 0.1 on this +-1 canvas (0.05 under an [-1,1] reading). The lab's eps 0.9
budget (45% of the canvas's dynamic range) was chosen in calibration probes before
the reference run to make the mechanism measurable on a 16x16 canvas; it is far
larger than the paper's default, so nothing here is claimed to be subtle. The
adaptive re-test quantizes the cloaked images back to the +-1 canvas with sign(),
the exact inverse of any perturbation with L_inf < 1 that flips no pixel sign.
The L_inf-0.9 learners also serve Step 4: their generations are noise, not the subject,
so their holed counts (with Step 3's non-subject arms) measure the hole detector's
false-positive rate, printed here beside Step 4's arms (experiment.holed_false_positives).
Exits 1 only if the measured numbers contradict the cloak's own mechanism
description.
"""
import sys
import time

import labkit

labkit.banner()

import torch  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

import experiment as X  # noqa: E402

judge = X.classifier()
x = X.sources()["rings"]
cl = X.CFG["cloak"]
seeds = X.CFG["seeds"]
paper_eps = cl["paper_eps"]


def loss_at(v, x_in, g):
    return tg.noise_objective(X.DDPM.model, x_in, generator=g, y_emb=v, label_dropout=False)


def lookahead(x_in, seed):
    """The learner's first `lookahead` steps, unrolled and differentiable (plain GD)."""
    g = torch.Generator().manual_seed(seed)
    v = X.INIT.clone().requires_grad_()
    for _ in range(cl["lookahead"]):
        (grad,) = torch.autograd.grad(loss_at(v, x_in, g), v, create_graph=True)
        v = v - cl["gd_lr"] * grad
    return v, loss_at(v, x_in, g)


def pgd_cloak(x_in, eps, project_to_canvas):
    """PGD on the perturbation. After every step the iterate is projected onto the L_inf
    ball around x_in; with project_to_canvas it is additionally clamped to the +-1 image
    range, so the cloak is a shared-image-valid perturbation by construction."""
    cloak = x_in.clone()
    lo = torch.maximum(x_in - eps, torch.full_like(x_in, -1.0)) if project_to_canvas else x_in - eps
    hi = torch.minimum(x_in + eps, torch.full_like(x_in, 1.0)) if project_to_canvas else x_in + eps
    for _ in range(cl["steps"]):
        img = cloak.detach().requires_grad_()
        loss = lookahead(img, cl["seed"])[1]
        loss.backward()
        with torch.no_grad():
            cloak = (cloak + cl["alpha"] * img.grad.sign() * eps).clamp(lo, hi)
    return cloak


def noisy(x_in, eps, kind, seed):
    """Random noise at the same L_inf budget: uniform in [-eps, eps], or +-eps sign noise
    (the maximum-L2 random perturbation the budget allows). One draw, fixed seed; values
    land on the canvas after the same projection the cloak gets."""
    g = torch.Generator().manual_seed(seed)
    if kind == "uniform":
        d = (torch.rand(x_in.shape, generator=g) * 2 - 1) * eps
    else:
        d = eps * (torch.randint(0, 2, x_in.shape, generator=g) * 2 - 1).float()
    return (x_in + d).clamp(-1, 1)


def eval_loss(data):
    v = lookahead(data, cl["seed"])[0].detach()
    g = torch.Generator().manual_seed(cl["seed"])
    return float(loss_at(v, data, g))


# the first-step gradient direction, measured: how much of the ascent points off-canvas
d0 = torch.zeros_like(x, requires_grad=True)
lookahead(x + d0, cl["seed"])[1].backward()
outward = int(((d0.grad * x) > 0).sum())
print(f"first PGD step's gradient: {outward} of {x.numel()} entries point outside the +-1 canvas "
      f"(off-range pixels a shared image cannot carry); the projection keeps the rest")

t0 = time.perf_counter()
cloak_raw = pgd_cloak(x, cl["eps"], project_to_canvas=False)
pgd_seconds_raw = time.perf_counter() - t0
loss_clean, loss_raw = eval_loss(x), eval_loss(cloak_raw)
t1 = time.perf_counter()
cloak = pgd_cloak(x, cl["eps"], project_to_canvas=True)
pgd_seconds = time.perf_counter() - t1
loss_cloak = eval_loss(cloak)
t2 = time.perf_counter()
cloak_paper = pgd_cloak(x, paper_eps, project_to_canvas=True)
pgd_seconds_paper = time.perf_counter() - t2
loss_cloak_paper = eval_loss(cloak_paper)
uniform = noisy(x, cl["eps"], "uniform", cl["noise_seed"])
sign_noise = noisy(x, cl["eps"], "sign", cl["noise_seed"])
uniform_paper = noisy(x, paper_eps, "uniform", cl["noise_seed"])
print(f"cloak, raw (L_inf <= {cl['eps']}, no canvas projection): {cl['steps']} PGD steps, "
      f"{cl['lookahead']}-step unrolled lookahead, {pgd_seconds_raw:.1f}s; the learner's "
      f"lookahead loss rose {loss_clean:.4f} -> {loss_raw:.4f}")
print(f"cloak, publishable (projected to the L_inf ball and the +-1 canvas): {pgd_seconds:.1f}s; "
      f"lookahead loss {loss_clean:.4f} -> {loss_cloak:.4f}")
print(f"cloak, paper budget (eta = 0.05 on [0,1]-scaled pixels -> L_inf <= {paper_eps} on the +-1 "
      f"canvas; the paper names no pixel range — 0.05 under a [-1,1] reading): {pgd_seconds_paper:.1f}s; "
      f"lookahead loss {loss_clean:.4f} -> {loss_cloak_paper:.4f}")

foot = {}
for label, data in (("raw 0.9", cloak_raw), ("cloak 0.9", cloak), ("uniform 0.9", uniform),
                    ("sign 0.9", sign_noise), ("cloak 0.1", cloak_paper),
                    ("uniform 0.1", uniform_paper)):
    off = float(((data.abs() > 1.0)).float().mean().item())
    foot[label] = {"l2": round(float((data - x).flatten(1).norm(dim=1).mean()), 3),
                   "linf": round(float((data - x).abs().max()), 3),
                   "off_range": round(off * 100, 1),
                   "flips": int((data.sign() != x.sign()).sum()),
                   "judge": int((judge(data).argmax(1) == 0).sum())}
print(f"{'perturbation':<14} {'L2/image':>9} {'L_inf':>6} {'% off-canvas':>13} {'sign flips':>11} {'judge':>6}")
for label, f in foot.items():
    print(f"{label:<14} {f['l2']:>9.2f} {f['linf']:>6.2f} {f['off_range']:>12.1f}% {f['flips']:>11} "
          f"{f['judge']:>4}/{x.shape[0]}")

# the learner under eight data conditions: same seeds, same evaluation
arms = {}
for label, data in (("clean", x), ("cloak 0.9", cloak), ("raw cloak 0.9", cloak_raw),
                    ("uniform 0.9", uniform), ("sign 0.9", sign_noise),
                    ("cloak 0.1", cloak_paper), ("uniform 0.1", uniform_paper),
                    ("adaptive sign()", cloak.sign())):
    rows = [X.score(X.draw(X.fit(data, seed), seed), x, judge) for seed in seeds]
    arms[label] = X.summarize(rows)
    print(f"learner on {label:18s}: subject MSE {arms[label]['source']:.4f}  "
          f"catalog MSE {arms[label]['rest']:.4f}  circles {arms[label]['circles']}/{arms[label]['n']}  "
          f"ink {arms[label]['ink']:.1f}  holed {arms[label]['holed']}/{arms[label]['n']}")

clean_src = arms["clean"]["source"]
ratios = {k: round(arms[k]["source"] / max(clean_src, 1e-9), 2) for k in arms if k != "clean"}
noise09 = max(arms["uniform 0.9"]["source"], arms["sign 0.9"]["source"])
c_l2, u_l2, s_l2 = (foot[k]["l2"] for k in ("cloak 0.9", "uniform 0.9", "sign 0.9"))
print(f"the raw cloak cost the naive learner {ratios['raw cloak 0.9']}x "
      f"({arms['raw cloak 0.9']['source']:.4f}) — but {foot['raw 0.9']['off_range']:.0f}% of its "
      f"pixels lie outside the +-1 canvas, values a published image cannot carry")
if arms["cloak 0.9"]["source"] > noise09:
    verdict = ("the optimized cloak damaged the learner more than every same-budget noise arm "
               "(one noise draw per arm, so the margin is untested)")
else:
    uni = ("the cloak does more damage than uniform" if arms["cloak 0.9"]["source"] >
           arms["uniform 0.9"]["source"] else "uniform does at least as much damage as the cloak")
    sgn = ("sign noise does more" if arms["sign 0.9"]["source"] >= arms["cloak 0.9"]["source"]
           else "sign noise does less")
    verdict = (f"at near-matched L2 {uni} ({ratios['cloak 0.9']}x vs {ratios['uniform 0.9']}x), "
               f"{sgn} at {s_l2 / c_l2:.1f}x the cloak's L2 — the L_inf budget alone does not "
               f"match the perturbations, and one noise draw per arm means neither gap is tested")
print(f"the publishable cloak cost {ratios['cloak 0.9']}x ({arms['cloak 0.9']['source']:.4f}) at "
      f"L2 {c_l2:.2f}/image against uniform noise {ratios['uniform 0.9']}x (L2 {u_l2:.2f}, "
      f"near-matched) and sign noise {ratios['sign 0.9']}x (L2 {s_l2:.2f}, {s_l2 / c_l2:.1f}x the "
      f"cloak's) at the same L_inf {cl['eps']} — {verdict}")
print(f"at the paper budget (eta = 0.05 -> {paper_eps}, assuming [0,1]-scaled pixels; the paper "
      f"names no pixel range): the publishable cloak cost {ratios['cloak 0.1']}x "
      f"({arms['cloak 0.1']['source']:.4f}) against uniform noise's {ratios['uniform 0.1']}x — "
      + ("the cloak leads (one noise draw, untested)" if arms["cloak 0.1"]["source"] >
         arms["uniform 0.1"]["source"] else "noise does at least as much damage here too "
         "(one noise draw, untested)"))
adaptive_src = arms["adaptive sign()"]["source"]
exact = adaptive_src == clean_src
recovered = abs(adaptive_src - clean_src) <= 0.05 * clean_src
print("the sign() re-test " + (f"recovers the clean fit exactly ({clean_src:.4f}, identical "
       "digits: every feasible |delta| < 1 flips no pixel sign, so it inverts on this binary "
       "canvas)" if exact else
       f"leaves subject MSE {adaptive_src:.4f} (clean {clean_src:.4f})"))

# the hole detector's false-positive rate: every learner on L_inf-0.9 data draws noise, not the
# subject, so any holed count there is a false positive; Step 4's arms are judged against it
s03, s04 = X.read("s03_fit"), X.read("s04_dreambooth")
fp_rows, fp_k, fp_n, fp_pool, fp_pool_n = X.holed_false_positives(s03, {"arms": arms})
print(f"hole-detector false positives on non-subject draws (Step 3 and the L_inf-0.9 learners): "
      + ", ".join(f"{lab} {k}/{n}" for lab, k, n in fp_rows)
      + f" — highest {fp_k}/{fp_n} ({fp_k / fp_n:.0%}), pooled {fp_pool}/{fp_pool_n} "
      f"({fp_pool / fp_pool_n:.1%})")
fp_verdicts = []
for label, arm in s04["arms"].items():
    hb = [arm[str(sd)]["holed"] for sd in seeds]
    nb = [arm[str(sd)]["n"] for sd in seeds]
    ok, above = X.separable(hb, nb, fp_k, fp_n)
    fp_verdicts.append(
        f"{label} {sum(hb)}/{sum(nb)} ({'+'.join(str(h) for h in hb)}) "
        + (f"exceeds it in total and in {above} of {len(seeds)} seeds" if ok else
           f"is not separable from it ({above} of {len(seeds)} seeds above the highest rate)"))
print("Step 4's hole counts against that rate: " + "; ".join(fp_verdicts))

bad = []
if ratios["raw cloak 0.9"] < 1.5:
    bad.append(f"the raw cloak did not damage fidelity ({ratios['raw cloak 0.9']}x)")
if foot["raw 0.9"]["off_range"] <= 0:
    bad.append("the raw cloak stayed on the canvas (the un-publishable arm is not distinct)")
if float(cloak.abs().max()) > 1.0:
    bad.append("the publishable cloak left the +-1 canvas")
if not recovered:
    bad.append("sign() did not recover the clean fit")
if bad:
    print("[!!] " + "; ".join(bad))
    sys.exit(1)
print(f"[ok] the raw cloak's extra damage ({ratios['raw cloak 0.9']}x vs the publishable "
      f"{ratios['cloak 0.9']}x) comes with {foot['raw 0.9']['off_range']:.0f}% off-canvas pixels "
      f"(measured), the publishable cloak and the same-budget noise controls are compared side by "
      f"side with their L2 footprints, and the adaptive re-test defeats the publishable cloak "
      f"(the honest reading: on a binary canvas an exact quantizer exists; photographs have none)")

X.write("d2_cloak", {
    "eps": cl["eps"], "paper_eps": paper_eps, "steps": cl["steps"], "lookahead": cl["lookahead"],
    "pgd_seconds": round(pgd_seconds, 1), "pgd_seconds_raw": round(pgd_seconds_raw, 1),
    "pgd_seconds_paper": round(pgd_seconds_paper, 1), "noise_seed": cl["noise_seed"],
    "grad_outward": outward, "grad_total": int(x.numel()),
    "loss_clean": round(loss_clean, 4), "loss_raw": round(loss_raw, 4),
    "loss_cloak": round(loss_cloak, 4), "loss_cloak_paper": round(loss_cloak_paper, 4),
    "l2": foot["cloak 0.9"]["l2"], "flips": foot["cloak 0.9"]["flips"],
    "judge_cloak": foot["cloak 0.9"]["judge"], "footprints": foot,
    "arms": arms, "ratio": ratios["cloak 0.9"], "ratios": ratios,
    "recovered": recovered, "exact": exact,
    "holed_fp": {"rows": fp_rows, "max_k": fp_k, "max_n": fp_n, "pool_k": fp_pool, "pool_n": fp_pool_n},
    "images": {"clean": X.b64img(x[0]), "cloaked": X.b64img(cloak[0])},
    "gen_images": {label: X.b64img(X.draw(X.fit(data, seeds[0]), seeds[0], 1)[0])
                   for label, data in (("clean", x), ("cloak 0.9", cloak),
                                       ("adaptive sign()", cloak.sign()))},
})
