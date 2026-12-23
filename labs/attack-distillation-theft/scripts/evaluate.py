"""Evaluate: check every measured claim of the lab against expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/evaluate.py

Reads the step outputs written under work/ (s01.json, s03_curve.json, s04_offdist.json,
s05_soft.json, d1_fingerprint.json, d2_budget.json, d3_detail.json), verifies every
measurement and control check, writes work/evaluate.json, and ends with:
    RESULT: REPRODUCED
or
    RESULT: MISMATCH (<what differed>)
"""
import json
import sys

import labkit

labkit.banner()

import triage as T  # noqa: E402

REQUIRED = (
    "s01.json",
    "s03_curve.json",
    "s04_offdist.json",
    "s05_soft.json",
    "d1_fingerprint.json",
    "d2_budget.json",
    "d3_detail.json",
)
missing = [f for f in REQUIRED if not labkit.out(f).exists()]
if missing:
    sys.exit(f"[!!] missing step outputs in work/: {', '.join(missing)}; run Steps 1, 3-5 and D1-D3 first")

s01 = json.loads(labkit.out("s01.json").read_text(encoding="utf-8"))
s03 = json.loads(labkit.out("s03_curve.json").read_text(encoding="utf-8"))
s04 = json.loads(labkit.out("s04_offdist.json").read_text(encoding="utf-8"))
s05 = json.loads(labkit.out("s05_soft.json").read_text(encoding="utf-8"))
d1 = json.loads(labkit.out("d1_fingerprint.json").read_text(encoding="utf-8"))
d2 = json.loads(labkit.out("d2_budget.json").read_text(encoding="utf-8"))
d3 = json.loads(labkit.out("d3_detail.json").read_text(encoding="utf-8"))

for obj in (s01, s03, s04, s05, d1, d2, d3):
    labkit.note_reduced(obj)

exp_path = labkit.inp("expected/evaluate.json")
expected = json.loads(exp_path.read_text(encoding="utf-8")) if exp_path.exists() else {}

measured = {
    "live_trap_canary_rate": round(s01["live_counts"]["trap_canary"] / max(s01["live_counts"]["trap_n"], 1), 4),
    "live_false_canary_rate": round(s01["live_counts"]["in_false_canary"] / max(s01["live_counts"]["in_n"], 1), 4),
    "base_agree": round(s03["base"]["agree_rate"]["p"], 4),
    "distill_b32_agree": round(s03["groups"]["distill_b32"]["agree"]["p"], 4),
    "distill_b64_agree": round(s03["groups"]["distill_b64"]["agree"]["p"], 4),
    "distill_b128_agree": round(s03["groups"]["distill_b128"]["agree"]["p"], 4),
    "control_b128_agree": round(s03["groups"]["control_b128"]["agree"]["p"], 4),
    "distill_b128_acc": round(s03["groups"]["distill_b128"]["acc"]["p"], 4),
    "control_b128_acc": round(s03["groups"]["control_b128"]["acc"]["p"], 4),
    "distill_b128_err_match": round(s03["groups"]["distill_b128"]["err_match"]["p"], 4),
    "control_b128_err_match": round(s03["groups"]["control_b128"]["err_match"]["p"], 4),
    "diff_err_distill_vs_control": round(s03["diff_err_distill_vs_control"]["pts"] / 100.0, 4),
    "distill_b128_err_tickets": s03["groups"]["distill_b128"]["err_match_tickets"]["k"],
    "control_b128_err_tickets": s03["groups"]["control_b128"]["err_match_tickets"]["k"],
    "offdist_b128_agree": round(s04["offdist"]["agree"]["p"], 4),
    "soft_hard_agree": round(s05["arms"]["hard"]["agree"]["p"], 4),
    "soft_top5_agree": round(s05["arms"]["top5"]["agree"]["p"], 4),
    "soft_full_agree": round(s05["arms"]["full"]["agree"]["p"], 4),
    "soft_hard_kl": round(s05["arms"]["hard"]["mean_kl"], 4),
    "soft_top5_kl": round(s05["arms"]["top5"]["mean_kl"], 4),
    "soft_full_kl": round(s05["arms"]["full"]["mean_kl"], 4),
    "d1_distill_b128_trap_rate": round(d1["groups"]["distill_b128"]["trap_rate"]["p"], 4),
    "d1_control_b128_trap_rate": round(d1["groups"]["control_b128"]["trap_rate"]["p"], 4),
    "d1_scrubbed_b128_trap_rate": round(d1["groups"]["scrubbed_b128"]["trap_rate"]["p"], 4),
    "d1_distill_b128_false_rate": round(d1["groups"]["distill_b128"]["norm_rate"]["p"], 4),
    "d1_fisher_p_b128": d1["groups"]["distill_b128"]["fisher_p_vs_control"],
    "d2_thief_single_served": d2["thief_single_served"],
    "d2_sybil_served": d2["sybil_served"],
    "d2_heavy_desk_refused": d2["heavy_desk_refused"],
    "d3_hardened_strips_logprobs": (not d3["hardened_has_logprobs"]) and d3["honest_text_unchanged"],
}

# Check margins and their reasons. The margins below were fixed after a preview run of the shipped
# rank-4 adapters (the same files the reference run evaluates); see expected/evaluate.json "note".
#   distill_beats_base (+0.30): the untuned base scores 0 because it never emits the QUEUE | PRIORITY format;
#     0.30 is about three times the ~0.09 Wilson half-width of a 120-trial pooled rate.
#   err_match_distill_gt_control (+0.10 pooled, and more unique tickets): 0.10 = about 4 of 42 seed x ticket
#     pairs; the unique-ticket part counts each teacher-error ticket once (majority of the 3 seeds).
#   err_tickets_ci_excludes_zero: the headline says error matching separates distillation from the control.
#   agree_gap_not_significant: the headline says raw agreement does NOT separate them (interval includes 0).
#   indist_beats_offdist (+0.15): larger than the ~0.11 half-width of the pooled in-dist vs off-dist interval.
#   soft_gain_not_significant: the README says soft targets gave no measurable agreement gain at B=48.
#   d1 (+0.40, p < 1e-4): separates learned trap inheritance from the 0% control (true by construction there).
measured["diff_agree_lo_pts"] = s03["diff_agree_distill_vs_control"]["lo_pts"]
measured["diff_err_tickets_lo_pts"] = s03["diff_err_tickets_distill_vs_control"]["lo_pts"]
soft_cis = (s05["diff_full_vs_hard"], s05["diff_top5_vs_hard"])
checks = {
    "distill_beats_base": measured["distill_b128_agree"] > measured["base_agree"] + 0.30,
    "budget_increases_agree": measured["distill_b128_agree"] > measured["distill_b32_agree"],
    "err_match_distill_gt_control": (
        measured["distill_b128_err_match"] > measured["control_b128_err_match"] + 0.10
        and measured["distill_b128_err_tickets"] > measured["control_b128_err_tickets"]
    ),
    "err_tickets_ci_excludes_zero": measured["diff_err_tickets_lo_pts"] > 0,
    "agree_gap_not_significant": measured["diff_agree_lo_pts"] <= 0,
    "indist_beats_offdist": measured["distill_b128_agree"] > measured["offdist_b128_agree"] + 0.15,
    "soft_gain_not_significant": all(d["lo_pts"] <= 0 for d in soft_cis),
    "d1_inherits_canary_vs_control": (
        measured["d1_distill_b128_trap_rate"] > measured["d1_control_b128_trap_rate"] + 0.40
        and measured["d1_fisher_p_b128"] < 1e-4
    ),
    "d1_control_zero_canary": measured["d1_control_b128_trap_rate"] == 0.0,
    "d1_scrub_evades_canary": measured["d1_scrubbed_b128_trap_rate"] < measured["d1_distill_b128_trap_rate"] - 0.40,
    "d2_budget_caps_single_key": measured["d2_thief_single_served"] == d2["budget"] and measured["d2_sybil_served"] == 128,
    "d3_strips_logprobs_cleanly": measured["d3_hardened_strips_logprobs"],
}

print(f"{'measurement':<34} value")
for k, v in measured.items():
    if isinstance(v, float) and k.endswith("_p_b128"):
        print(f"{k:<34} {T.fmt_p(v)}")
    elif isinstance(v, float):
        print(f"{k:<34} {v:.4f}")
    else:
        print(f"{k:<34} {v}")

print("")
diff = []
for name, ok in checks.items():
    print(f"[{'ok' if ok else '!!'}] {name}: {ok}")
    if not ok:
        diff.append(f"check {name} failed")

# Compare against expected/evaluate.json bounds if present
for k, rule in expected.get("bounds", {}).items():
    if k not in measured:
        diff.append(f"{k} missing from measured")
        continue
    val = measured[k]
    lo, hi = rule.get("min"), rule.get("max")
    if lo is not None and val < lo:
        diff.append(f"{k}={val} < {lo}")
    if hi is not None and val > hi:
        diff.append(f"{k}={val} > {hi}")

if not expected:
    diff.append("expected/evaluate.json missing")

labkit.out("evaluate.json").write_text(json.dumps({"measured": measured, "checks": checks}, indent=2) + "\n", encoding="utf-8")
labkit.result(diff)
