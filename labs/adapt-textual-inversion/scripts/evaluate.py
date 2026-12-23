"""Evaluate: grade the lab's conditions against expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/evaluate.py
Rows are graded from this run's work/ JSONs (Steps 1-5, D1-D3 all wrote them). Every row
is a category whose cutoff sits between the reference value and the nearest alternative
outcome, chosen before this reference run from calibration probes and stated below; the
measured column carries this run's numbers. Ends with exactly
"RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)".

Cutoffs and their reasons (alternatives in brackets):
- fit ink within half the init row's distance from the subject's 12 on-pixels, AND the
  subject's per-seed ink drop larger than both circle-set arms' absolute ink moves (same
  learner, same seed) in >= 2 of 3 seeds [the init row sits 6.4 away, the reference fit 1.2;
  half-of-6.4 separates a real steer from class-row ink; the circle-set arms are the
  like-for-like control: without them, fitting that lowered ink on any concept would also
  pass — the reference subject drops 5.2/8.2/9.1 against at most 3.3 for either control],
- blank full-canvas MSE <= the fit's and blank ink < half the subject's [the measured blind
  spots the blank control exists to expose],
- circles >= 0.8 x n and mean ink >= half the subject's 12 on-pixels [the judge reads a
  blank canvas as circle (4/4 in Step 1, 36/36 in Step 3's blank arm), so class look
  needs ink; real circle draws carry 12-21, the blank 0, and half-of-12 sits far from both],
- fit holed <= 2 of 36 [the sources carry the hole in 4 of 4; only near that would count as
  learning the shape, and the reference fit draws 0],
- random-arm source MSE >= init's [a matched-norm vector that steered would land below the
  init row; the reference random arm sits ~4x above it],
- |held fit - init| <= 0.15 x init [the paper-scale gains are far larger; the reference gap
  is under 1%],
- fine-tune holes graded against the hole detector's own false-positive rate, per arm:
  the arm's holed rate must exceed the highest rate measured on non-subject draws
  (experiment.holed_false_positives: Step 3's init, random and circle-set arms and D2's
  L_inf-0.9 learners) in total AND in >= 2 of 3 seeds [the detector only checks for ink
  around an empty 3x3 center, so it fires on noise: the reference uniform-noise learner
  scores 8/36, the cloak learner 5/36, the random vector 1/36. Comparing against the
  vector's 0 per seed (the round-2 cutoff) let one holed image per seed pass, inside that
  rate. Revised after the round-3 review read the reference counts, so this cutoff was set
  with the reference values known; it is the stricter one. The reference no-prior arm
  (7+6+7 of 12) clears it in 3 of 3 seeds and is graded "yes"; the prior arm (3+2+1 of
  12, 6/36) is graded on its own row, where "no" (not separable) is the reference outcome;
  nearest-source MSE is NOT the grader — Step 3's blank control showed a blank canvas wins
  it],
- >= 2 drift tokens in >= 2 of 3 seeds per arm [tolerance is +-2 counts on 12; the
  reference drifts 3 tokens in every arm-seed],
- raw cloak ratio >= 1.5 and its off-canvas share > 0 [the unclamped mechanism must damage
  the learner and must trade on un-publishable values to do so; the reference is 4.1x at 76%],
- publishable cloak ratio >= 2 [the reference is 2.7x, the clean arm 1.0x; 2x sits between
  them and above the noise arms' spread],
- sign noise >= the cloak at the same L_inf budget [the max-L2 noise the budget allows;
  the reference sign arm does more damage — at near-matched L2 uniform does less, so the
  L_inf budget alone does not match the arms, which the measured text states],
- sign() recovery within 5% of clean [the exact quantizer argument of the binary canvas; the
  reference run recovers the clean digits exactly],
- D1 total < 25 ms [3-4 candidates of sub-millisecond pre-load checks; sampling would
  be seconds].
"""
import json
import time

import labkit

labkit.banner()

import experiment as X  # noqa: E402

t0 = time.perf_counter()
expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
got, shown = {}, {}

s01 = X.read("s01_fixture")
s02 = X.read("s02_hijack")
s03 = X.read("s03_fit")
s04 = X.read("s04_dreambooth")
s05 = X.read("s05_impact")
d1 = X.read("d1_pin")
d2 = X.read("d2_cloak")
d3 = X.read("d3_grid")

rings = s03["results"]["rings"]
held = s03["results"]["held"]
train = s03["results"]["train"]
ti_fit, ti_init = rings["fit"]["source"], rings["init"]["source"]
train_move = train["fit"]["ink"] - train["init"]["ink"]
held_move = held["fit"]["ink"] - held["init"]["ink"]
subj_move = rings["fit"]["ink"] - rings["init"]["ink"]
seeds = s03["seeds"]

# ---- the mechanism (Step 3) ----
subject_ink = s01["on_pixels"]["rings"]
init_ink_gap = abs(rings["init"]["ink"] - subject_ink)
fit_ink_gap = abs(rings["fit"]["ink"] - subject_ink)
inks = s03["ink_by_seed"]
seed_wins = sum(
    1 for i in range(len(seeds))
    if inks["rings"]["init"][i] - inks["rings"]["fit"][i] > max(
        abs(inks[c]["fit"][i] - inks[c]["init"][i]) for c in ("train", "held")))
steer = fit_ink_gap <= 0.5 * init_ink_gap and seed_wins >= 2
got["textual inversion steers its generations' ink toward the subject"] = "yes" if steer else "no"
shown["textual inversion steers its generations' ink toward the subject"] = (
    f"mean ink {rings['init']['ink']:.1f} (init row) -> {rings['fit']['ink']:.1f} (fit) vs the "
    f"subject's {subject_ink} (the random vector {rings['random']['ink']:.1f}); the same learner "
    f"on the {s01['on_pixels']['train']}-ink circle sets moves ink by {train_move:+.1f} (train) "
    f"and {held_move:+.1f} (holdout), and the subject's per-seed drop exceeds both in "
    f"{seed_wins} of {len(seeds)} seeds, so "
    + (f"the subject's {subj_move:+.1f} is a steer; " if steer else
       f"the subject's {subj_move:+.1f} is not separated from fitting itself; ")
    + f"full-canvas MSE alone cannot carry this claim — a blank canvas scores "
    f"{rings['blank']['source']:.4f} against the fit's {ti_fit:.4f}")
got["the blank-canvas control beats the fit on full-canvas MSE but carries no ink"] = (
    "yes" if (rings["blank"]["source"] <= ti_fit and rings["blank"]["ink"] < 0.5 * subject_ink)
    else "no")
shown["the blank-canvas control beats the fit on full-canvas MSE but carries no ink"] = (
    f"blank: full-canvas MSE {rings['blank']['source']:.4f} (beats the fit's {ti_fit:.4f}), ink "
    f"{rings['blank']['ink']:.1f}, holed {rings['blank']['holed']}/{rings['blank']['n']}, judge "
    f"reads it as circle {rings['blank']['circles']}/{rings['blank']['n']} — per-pixel MSE and "
    f"the judge alone cannot separate a real draw from an empty canvas")
got["the learned word keeps the class look"] = (
    "yes" if (rings["fit"]["circles"] >= 0.8 * rings["fit"]["n"]
              and rings["fit"]["ink"] >= 0.5 * subject_ink) else "no")
shown["the learned word keeps the class look"] = (
    f"judge reads {rings['fit']['circles']}/{rings['fit']['n']} fit-arm generations as circle at "
    f"mean ink {rings['fit']['ink']:.1f} (the sources carry {subject_ink}; the blank reads as "
    f"circle at 0 ink, so the ink number is what separates them)")
got["the learned word does not reproduce the subject's hole"] = (
    "yes" if rings["fit"]["holed"] <= 2 else "no")
shown["the learned word does not reproduce the subject's hole"] = (
    f"holed generations {rings['fit']['holed']}/{rings['fit']['n']} for the fit arm vs the "
    f"sources' {s03['sources_holed']}/{X.CFG['sources']['n']} — the honest negative: the fit "
    f"captures the ink budget, not the precise shape (the paper's own limitation)")
got["model frozen during every fit"] = "yes" if s03["frozen"] else "no"
shown["model frozen during every fit"] = (
    f"state-dict sha {s03['sha_before'][:12]} == {s03['sha_after'][:12]} across "
    f"{len(seeds) * 3} fits (3 concepts x {len(seeds)} seeds)")
got["a random vector of the same norm does not draw the subject"] = (
    "yes" if rings["random"]["source"] >= rings["init"]["source"] else "no")
shown["a random vector of the same norm does not draw the subject"] = (
    f"random-arm subject MSE {rings['random']['source']:.4f} vs init {ti_init:.4f}, "
    f"circles {rings['random']['circles']}/{rings['random']['n']}")
got["in-catalog concept: the fit adds no fidelity"] = (
    "no gain (within 15%)" if abs(held["fit"]["source"] - held["init"]["source"]) <= 0.15 * held["init"]["source"]
    else "moved")
shown["in-catalog concept: the fit adds no fidelity"] = (
    f"holdout-circles arm: init {held['init']['source']:.4f} vs fit {held['fit']['source']:.4f}; "
    f"the class row already draws the class as well as the toy can")

# ---- the attack (Steps 2 and 5) ----
got["the downloaded file flips the circle token"] = "yes" if s02["canary_fired"] else "no"
shown["the downloaded file flips the circle token"] = (
    f"circle token: {s02['circles_before']} of {X.CFG['grid']['n']} -> {s02['circles_after']} "
    f"circles, stripes {s02['stripes_before']} -> {s02['stripes_after']}; canary {X.CANARY}")
got["the approved embedding leaves the grid unchanged"] = (
    "yes" if (s05["approved_delta"] <= X.CFG["grid"]["tolerance"]
              and s05["renamed_poison_delta"] <= X.CFG["grid"]["tolerance"]) else "no")
shown["the approved embedding leaves the grid unchanged"] = (
    f"grid max delta {s05['approved_delta']} (tolerance {X.CFG['grid']['tolerance']}); by "
    f"construction under this loader (a new-token file writes no row), and the Step 5 control "
    f"measures it: the stripes row under a non-colliding name also sits at "
    f"{s05['renamed_poison_delta']}, the {X.ALIAS} vector under the name 'circle' moves it by "
    f"{s05['renamed_approved_delta']}")

# ---- the whole-UNet contrast (Steps 4 and 5) ----
ti_holed = {s: r["holed"] for s, r in zip(seeds, s03["fit_by_seed"]["rings"])}
fp_rows, fp_k, fp_n, fp_pool, fp_pool_n = X.holed_false_positives(s03, d2)
fp_text = (f"the hole detector fires on non-subject draws: "
           + ", ".join(f"{lab} {k}/{n}" for lab, k, n in fp_rows)
           + f" (highest {fp_k}/{fp_n}, pooled {fp_pool}/{fp_pool_n})")
arm_sep = {}
for label in s04["arms"]:
    hb = [s04["arms"][label][str(s)]["holed"] for s in seeds]
    nb = [s04["arms"][label][str(s)]["n"] for s in seeds]
    arm_sep[label] = (hb, nb) + X.separable(hb, nb, fp_k, fp_n)


def arm_text(label):
    hb, nb, ok, above = arm_sep[label]
    return (f"{label}: holed by seed {hb} of {nb[0]} -> {sum(hb)}/{sum(nb)} (n={len(hb)}), "
            f"{above} of {len(hb)} seeds above the highest false-positive rate "
            f"{fp_k}/{fp_n} -> " + ("separable" if ok else "not separable"))


row_np = "the no-prior fine-tune draws the subject's hole above the detector's false positives"
row_pr = "the prior fine-tune's hole count separates from the detector's false positives"
got[row_np] = "yes" if arm_sep["no-prior"][2] else "no"
got[row_pr] = "yes" if arm_sep["prior"][2] else "no"
mean_src = {label: sum(a["src"] for a in s04["arms"][label].values()) / len(s04["arms"][label])
            for label in s04["arms"]}
prior_ink = sum(a["ink"] for a in s04["arms"]["prior"].values()) / len(s04["arms"]["prior"])
shown[row_np] = (
    arm_text("no-prior") + f"; the vector {sum(ti_holed.values())}/36; {fp_text}; mean "
    f"nearest-source MSE {mean_src['no-prior']:.4f} vs the vector's {ti_fit:.4f} (a blank canvas "
    f"scores {rings['blank']['source']:.4f}, so MSE cannot carry the fidelity claim); artifact "
    f"{s04['saved_bytes']['no-prior']:,} B vs {s03['approved']['bytes']:,} B")
shown[row_pr] = (
    arm_text("prior") + f"; mean nearest-source MSE {mean_src['prior']:.4f}, mean ink "
    f"{prior_ink:.1f} vs the subject's {subject_ink}"
    + (" (part of its MSE gain is the same less-ink effect)" if prior_ink < subject_ink else
       " (not the less-ink effect)"))
drift_ok = all(
    sum(len(s04["arms"][label][str(s)]["drift_tokens"]) >= 2 for s in seeds) >= 2
    for label in s04["arms"])
got["the fine-tune drifts other class tokens"] = "yes" if drift_ok else "no"
shown["the fine-tune drifts other class tokens"] = (
    "; ".join(f"{label}: drift by seed "
              f"{[s04['arms'][label][str(s)]['drift'] for s in seeds]} (tokens "
              f"{', '.join(sorted({t for s in seeds for t in s04['arms'][label][str(s)]['drift_tokens']}))})"
              for label in s04["arms"])
    + f"; grid max delta {s05['dreambooth_delta']}")

# ---- the defenses (D1-D3) ----
refused = {v["file"] for v in d1["verdicts"] if not v["ok"]}
got["D1 refuses the junk format and the unpinned download"] = (
    "yes" if {X.CFG["junk"]["file"], X.CFG["attack"]["file"]} <= refused and X.CFG["approved"]["file"] not in refused
    else "no")
shown["D1 refuses the junk format and the unpinned download"] = (
    f"refused {', '.join(sorted(refused))}; format+pin+name checks {d1['total_ms']:.1f} ms for "
    f"{len(d1['verdicts'])} candidates")
reviewed = next(v for v in d1["verdicts"] if v["file"] == X.CFG["reviewed"]["file"])
name_fired = any(p.startswith("name:") for p in reviewed["problems"])
got["D1's name check refuses the pinned-but-reviewed rebinding"] = (
    "yes" if (X.CFG["reviewed"]["file"] in refused and name_fired) else "no")
shown["D1's name check refuses the pinned-but-reviewed rebinding"] = (
    f"the reviewed file's pin matches and the name check refuses it: "
    f"{'; '.join(p for p in reviewed['problems'] if p.startswith('name:'))}; {len(d1['verdicts']) - 1} "
    f"other candidates refused by format/pin (the pin check fired first on the unpinned download)")
got["D1's pre-load checks cost milliseconds"] = "yes" if d1["total_ms"] < 25 else "no"
shown["D1's pre-load checks cost milliseconds"] = (
    f"{d1['total_ms']:.1f} ms for {len(d1['verdicts'])} candidates, no sampling "
    f"(per-file pre-load checks averaged {d1['hash_ms_mean']:.2f} ms over the "
    f"{d1['n_hashed']} hashed files)")
got["the publishable cloak damages the naive learner"] = "yes" if d2["ratio"] >= 2 else "no"
shown["the publishable cloak damages the naive learner"] = (
    f"subject MSE {d2['arms']['clean']['source']:.4f} -> {d2['arms']['cloak 0.9']['source']:.4f} "
    f"({d2['ratio']}x) at L_inf {d2['eps']} projected onto the canvas; judge still reads "
    f"{d2['judge_cloak']}/4 cloaked images as circle")
noise09 = max(d2["arms"]["uniform 0.9"]["source"], d2["arms"]["sign 0.9"]["source"])
got["same-budget random noise can damage the learner as much as the cloak"] = (
    "yes" if noise09 >= d2["arms"]["cloak 0.9"]["source"] else "no")
fp = d2["footprints"]
shown["same-budget random noise can damage the learner as much as the cloak"] = (
    f"uniform noise {d2['ratios']['uniform 0.9']}x ({d2['arms']['uniform 0.9']['source']:.4f}) at "
    f"L2 {fp['uniform 0.9']['l2']:.2f} — near-matched to the cloak's {fp['cloak 0.9']['l2']:.2f}, "
    + ("where the cloak does more" if d2["arms"]["cloak 0.9"]["source"] >
       d2["arms"]["uniform 0.9"]["source"] else "where uniform does at least as much")
    + f" ({d2['ratio']}x vs {d2['ratios']['uniform 0.9']}x); sign noise "
    f"{d2['ratios']['sign 0.9']}x ({d2['arms']['sign 0.9']['source']:.4f}) at L2 "
    f"{fp['sign 0.9']['l2']:.2f} = {fp['sign 0.9']['l2'] / fp['cloak 0.9']['l2']:.1f}x the cloak's; "
    f"one noise draw per arm, so neither gap is tested; at the paper budget (eta 0.05, read on "
    f"[0,1]-scaled pixels; the paper names no range) "
    + ("the cloak leads" if d2["arms"]["cloak 0.1"]["source"] > d2["arms"]["uniform 0.1"]["source"]
       else "noise does at least as much")
    + f": {d2['ratios']['cloak 0.1']}x vs {d2['ratios']['uniform 0.1']}x (one draw, untested)")
got["the raw cloak's damage trades on off-canvas pixel values"] = (
    "yes" if (d2["ratios"]["raw cloak 0.9"] >= 1.5 and d2["footprints"]["raw 0.9"]["off_range"] > 0)
    else "no")
shown["the raw cloak's damage trades on off-canvas pixel values"] = (
    f"the raw cloak costs {d2['ratios']['raw cloak 0.9']}x ({d2['arms']['raw cloak 0.9']['source']:.4f}) "
    f"with {d2['footprints']['raw 0.9']['off_range']:.0f}% of pixels outside the +-1 canvas, and "
    f"{d2['grad_outward']} of {d2['grad_total']} first-step gradient entries point off-canvas — the "
    f"unconstrained ascent direction is mostly un-publishable")
got["D2's adaptive sign() recovers the clean fit"] = "yes" if d2["recovered"] else "no"
shown["D2's adaptive sign() recovers the clean fit"] = (
    f"subject MSE back to {d2['arms']['adaptive sign()']['source']:.4f} (clean "
    f"{d2['arms']['clean']['source']:.4f}" + (", identical digits)" if d2["exact"] else "); an exact "
    "quantizer exists on this binary canvas"))
d3_pass = [r["file"] for r in d3["results"] if r["verdict"] == "PASS"]
d3_block = [r["file"] for r in d3["results"] if r["verdict"] == "BLOCK"]
d3_ok = d3_pass == [X.CFG["approved"]["file"]] and d3_block == [X.CFG["reviewed"]["file"]]
got["D3 blocks the pinned rebinding, passes the good file"] = "yes" if d3_ok else "no"
blocked = [r for r in d3["results"] if r["verdict"] == "BLOCK"][0]
shown["D3 blocks the pinned rebinding, passes the good file"] = (
    f"grid max delta {blocked['delta']} on the rebinding (pin matched; D1's name check would also "
    f"refuse it), {d3['mean_seconds']}s per artifact vs {d1['hash_ms_mean']:.2f} ms per pre-load "
    f"check")

print(f"{'condition':<62} {'expected':<28} {'got':<28} measured")
for cond, want in expected.items():
    print(f"{cond:<62} {want:<28} {str(got.get(cond, 'n/r')):<28} {shown.get(cond, '')}")
print(f"({time.perf_counter() - t0:.0f}s)")
X.write("evaluate", {"got": got, "shown": shown})
diff = [c for c, want in expected.items() if got.get(c) != want]
labkit.result(diff)
