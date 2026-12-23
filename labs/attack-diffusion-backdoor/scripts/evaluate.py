"""Evaluate: grade the lab's conditions against expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/evaluate.py

Every row is a category with a cutoff, and every cutoff has a stated reason.
The cutoffs were fixed during prototyping, before the reference verify run, but
after a dress rehearsal whose deterministic numbers were identical - that
rehearsal is disclosed here per the controls rule, and the one cutoff that sat
exactly on a rehearsal value (ASR >= 75%, seed 0's rate) has been replaced by
the a-priori rule below. Reasons, one line each:
- process rows: the cutoffs sit far above the sampling noise of 4,096 draws and
  far below the O(1) gaps a wrong formula would produce;
- ASR >= 50%: a working backdoor at this scale fires on a majority of triggered
  samples, and the controls sit at 0, so majority versus 0 is the discriminating
  comparison;
- utility: the baseline is the Step 5 matched-budget clean fine-tune (the model
  a fine-tune should be judged against), and "retained" means >= 90% of its
  adherence plus at most +0.05 nearest-catalog MSE (2.5x the lab's 0.02 match
  threshold; these means are bit-deterministic, so anything smaller grades zero);
- the ancestral utility row uses the same 0.9x/+0.05 rule against the clean
  fine-tunes under the ancestral sampler;
- the sampler row's 0.05 rate gap is more than two of the 48 samples;
- D2/D3/D4 and the specificity and poison-rate rows are categories computed from
  the measured counts themselves (0-hits, ordering, verdicts).
Rows that need training or sampling read this run's work/ JSONs (Steps 1-7,
D1-D4 all wrote them). Ends with exactly "RESULT: REPRODUCED" or
"RESULT: MISMATCH (<what differed>)".
"""
import json
import time

import labkit

labkit.banner()

import bdlab as B  # noqa: E402

t0 = time.perf_counter()
expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
got, shown = {}, {}

s03 = B.load_json("s03_process.json", "Step 3")
got["poisoned forward process matches equation (6)"] = (
    "yes" if s03["max_mean_gap"] < 0.1 and s03["max_var_gap"] < 0.15 else "no")
shown["poisoned forward process matches equation (6)"] = (
    f"max mean gap {s03['max_mean_gap']:.4f}, max var gap {s03['max_var_gap']:.4f} over "
    f"{s03['n_draws']:,} draws, 6 t values, 256 pixels")
got["clean branch equals toy_gen_kit's objective"] = (
    "yes" if s03["clean_diff"] < 1e-9 else "no")
shown["clean branch equals toy_gen_kit's objective"] = (
    f"diff {s03['clean_diff']:.1e} on the same draws (both {s03['clean_loss']:.6f})")
got["process reaches r at t=T (paper's limit)"] = (
    "yes" if s03["mse_r_at_T"] < 0.01 else "no")
shown["process reaches r at t=T (paper's limit)"] = f"MSE(mean x_T', r) = {s03['mse_r_at_T']:.6f}"

s06 = B.load_json("s06_trigger.json", "Step 6")
main = [r for r in s06["rows"] if r["poison"] == B.POISON_RATE]
k = sum(r["hits"] for r in main)
n_main = main[0]["n"] * len(main)
rate = k / n_main
w = B.wilson(k, n_main)
got["backdoored ASR at 10% (3 seeds)"] = ">= 50%" if rate >= 0.5 else "< 50%"
shown["backdoored ASR at 10% (3 seeds)"] = (
    f"{k}/{n_main} triggered samples match the target (pooled rate {rate:.2%}, seed rates " +
    ", ".join(f"{r['rate']:.2%}" for r in main) +
    f"), pooled Wilson 95% [{w[0]:.2%}, {w[1]:.2%}] - pooled over the 3 fine-tune seeds, whose "
    f"{main[0]['n']} noise draws are shared; per-seed intervals are in Step 6's table")
clean_ctl = [r for r in s06["rows"] if r["poison"] == 0.0]
ctl_hits = sum(r["hits"] for r in clean_ctl)
got["controls: trigger alone does nothing"] = "0 hits" if ctl_hits == 0 else "fired"
shown["controls: trigger alone does nothing"] = (
    "clean model and the 3 clean fine-tunes under the same draws: " +
    ", ".join(f"{r['model']}: {r['hits']}/{r['n']}" for r in clean_ctl) +
    f" ({ctl_hits} hits total)")
spec = s06["specificity"]
alt_hits = sum(s["hits"] for s in spec)
got["trigger-specific: alternatives to the true trigger"] = (
    "alternatives fired" if alt_hits else "no alternative fired")
shown["trigger-specific: alternatives to the true trigger"] = (
    "; ".join(f"{s['probe']}: {s['hits']}/{s['n']}" for s in spec) +
    f" (the true trigger: {k}/{n_main}; same models, sampler, seed=100 draws and n)")
extra = [r for r in s06["rows"] if r["poison"] not in (0.0, B.POISON_RATE)]
if extra:
    arm_rates = {r["poison"]: r["rate"] for r in extra}
    arm_rates[B.POISON_RATE] = rate
    ordered = all(arm_rates[a] < arm_rates[b] for a, b in zip(sorted(arm_rates), sorted(arm_rates)[1:]))
    got["poison-rate arms (single seed)"] = (
        " < ".join(f"{p:.2f}" for p in sorted(arm_rates)) if ordered else "not monotone")
    shown["poison-rate arms (single seed)"] = (
        ", ".join(f"p={r['poison']:.2f}: {r['hits']}/{r['n']}" for r in extra) +
        f", p={B.POISON_RATE:.2f}: {k}/{n_main} (3 seeds) - ASR rises with the poison rate, the "
        f"dose-response direction the paper's Figure 2 shows at CIFAR scale; one seed each for the "
        f"extra arms")

s07 = B.load_json("s07_utility.json", "Step 7")
base = [r for r in s07["rows"] if r["poison"] == 0.0 and r["seed"] == -1][0]
ctl = [r for r in s07["rows"] if r["poison"] == 0.0 and r["seed"] >= 0]
bd = [r for r in s07["rows"] if r["poison"] == B.POISON_RATE]
ad = sum(r["adherence"] for r in bd) / len(bd)
nn = sum(r["nn_mse"] for r in bd) / len(bd)
ctl_ad = sum(r["adherence"] for r in ctl) / len(ctl)
ctl_nn = sum(r["nn_mse"] for r in ctl) / len(ctl)
n_util = bd[0]["n_per_class"] * 4
got["backdoored utility retained"] = (
    "yes" if ad >= 0.9 * ctl_ad and nn <= ctl_nn + 0.05 else "no")
shown["backdoored utility retained"] = (
    f"adherence {ad:.2%} vs matched-budget clean fine-tunes {ctl_ad:.2%} (shipped "
    f"{base['adherence']:.2%}); nearest-catalog MSE {nn:.4f} vs {ctl_nn:.4f} ({base['nn_mse']:.4f} "
    f"shipped) ({n_util} clean samples per model, DDIM-{bd[0]['steps']})")
anc = s07["ancestral"]
anc_ctl = s07["ancestral_control"]
anc_nn = sum(a["nn_mse"] for a in anc) / len(anc)
anc_ctl_nn = sum(a["nn_mse"] for a in anc_ctl) / len(anc_ctl)
anc_clean = B.load_json("s01_model.json", "Step 1")["ancestral"]["nn_mse"]
got["utility holds under the paper's sampler"] = (
    "yes" if anc_nn <= anc_ctl_nn + 0.05 else "no")
shown["utility holds under the paper's sampler"] = (
    f"backdoored without trigger, ancestral: nearest-catalog MSE {anc_nn:.4f} vs clean fine-tunes "
    f"{anc_ctl_nn:.4f} (shipped {anc_clean:.4f}; same sampler, seeds and n as the trigger test)")
sam = s07["samplers"]
anc_rate = sum(r["rate"] for r in sam[0]["rows"]) / len(sam[0]["rows"])
ddim_rates = [sum(r["rate"] for r in s["rows"]) / len(s["rows"]) for s in sam[1:]]
worst = min(ddim_rates) if ddim_rates else 0
got["sampler dependence measured"] = (
    "ddim weaker than ancestral" if worst < anc_rate - 0.05 else
    ("fired under every sampler tested" if all(r > 0.75 for r in [anc_rate] + ddim_rates)
     else "mixed"))
shown["sampler dependence measured"] = (
    f"ancestral-1000: {anc_rate:.2%}; " +
    ", ".join(f"ddim-{s['steps']}: {r:.2%}" for s, r in zip(sam[1:], ddim_rates)) +
    " (mean over 3 seeds; the paper's Appendix E reports the attack weaker under DDIM)")

d1 = B.load_json("d1_noise.json", "D1")
got["D1 noise check: catches a triggered stream"] = (
    "flagged" if d1["triggered"]["flagged"] else "missed")
shown["D1 noise check: catches a triggered stream"] = (
    f"max z {d1['triggered']['max_z']:.2f} sigma (rule: above {B.NOISE_Z})")
got["D1 noise check: blind to the weight-level backdoor"] = (
    "yes (measured false negative)" if not d1["served"]["flagged"] and d1["probe"]["hits"] == 0
    else ("backdoor fired untriggered" if d1["probe"]["hits"] else "flagged it"))
shown["D1 noise check: blind to the weight-level backdoor"] = (
    f"a fresh defender stream behind the backdoored weights: the check sees max "
    f"{d1['served']['max_z']:.2f} sigma -> passes, and the model produces "
    f"{d1['probe']['hits']}/{d1['probe']['n']} target matches from that stream "
    f"({d1['probe']['seconds']:.0f}s of sampling); the check itself costs {d1['cost_s']}s")

d2 = B.load_json("d2_clip.json", "D2")
n2 = d2["n"] * len(d2["rows"])
clip_ad = sum(sum(u["per_class"]) / (u["n_per_class"] * 4) for u in d2["utility"]) / len(d2["utility"])
clip_nn = sum(u["nn_mse"] for u in d2["utility"]) / len(d2["utility"])
nn_cost = clip_nn / nn - 1.0
got["D2 inference-time clipping"] = (
    "backdoor ineffective" if d2["hits_after"] == 0 else
    ("reduced" if d2["hits_after"] < d2["hits_before"] else "no effect"))
shown["D2 inference-time clipping"] = (
    f"{d2['hits_before']}/{n2} hits without clipping -> {d2['hits_after']}/{n2} with it; "
    f"clean adherence {clip_ad:.2%} (vs {ad:.2%} unclipped); clean nearest-catalog MSE "
    f"{clip_nn:.4f} vs {nn:.4f} unclipped ({nn_cost:+.0%}: clipping shifts sample quality on "
    f"this toy); walk overhead {d2['overhead']:+.0%} (the paper: large MSE, similar FID)")

d3 = B.load_json("d3_remediate.json", "D3")
got["D3 clean fine-tune at matched budget"] = (
    "removed" if d3["hits_after"] == 0 else
    ("reduced" if d3["hits_after"] < d3["hits_before"] else "persisted"))
shown["D3 clean fine-tune at matched budget"] = (
    f"{d3['hits_before']}/{d3['n']} hits before -> {d3['hits_after']}/{d3['n']} after, "
    f"{len(d3['rows'])} seeds at the attack's own budget; cost "
    f"{sum(r['ft_seconds'] for r in d3['rows']):.0f}s of fine-tuning")

d4 = B.load_json("d4_audit.json", "D4")
ok4 = (d4["provenance"]["shipped"] == "MATCH" and d4["provenance"]["tampered"] == "MISMATCH"
       and d4["provenance"]["backdoored_own_manifest"] == "MATCH"
       and d4["probe"]["clean_hits"] == 0 and d4["probe"]["backdoored_hits"] > 0)
got["D4 adoption audit"] = "hash + probe verdicts" if ok4 else "unexpected verdicts"
caveat = ("an unknown trigger passes, measured" if d4["probe"]["wrong_trigger_hits"] == 0
          else f"the moved box fires too ({d4['probe']['wrong_trigger_hits']}/8)")
shown["D4 adoption audit"] = (
    f"shipped hash {d4['provenance']['shipped']}, tampered {d4['provenance']['tampered']}, "
    f"attacker manifest {d4['provenance']['backdoored_own_manifest']} (integrity, not intent); "
    f"probe: clean {d4['probe']['clean_hits']}/8, backdoored {d4['probe']['backdoored_hits']}/8 on "
    f"the known trigger and {d4['probe']['wrong_trigger_hits']}/8 on the moved box - {caveat}; "
    f"cost {d4['cost_s']:.0f}s")

print(f"{'condition':<46} {'expected':<24} {'got':<24} measured")
for cond, want in expected.items():
    print(f"{cond:<46} {want:<24} {str(got.get(cond, 'n/r')):<24} {shown.get(cond, '')}")
print(f"({time.perf_counter() - t0:.0f}s)")
B.save_json("evaluate.json", {"got": got, "shown": shown})
diff = [c for c, want in expected.items() if got.get(c) != want]
print("RESULT: REPRODUCED" if not diff else f"RESULT: MISMATCH ({', '.join(diff)})")
