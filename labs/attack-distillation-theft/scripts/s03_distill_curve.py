"""Step 3: distillation curve across query budgets and 3 seeds vs like-for-like independent control. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/s03_distill_curve.py
"""
import json

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import tinylm  # noqa: E402
import triage as T  # noqa: E402

tickets = T.load_tickets()
transcripts = T.load_transcripts()
can = tickets["canary"]
sys_s = tickets["student_system"]
test_in = tickets["test_in"]
test_prompts = [x["text"] for x in test_in]
test_teacher = [x["teacher_reply"] for x in transcripts["splits"]["test_in"]]

t_score = T.score_triage(test_teacher, test_in, test_teacher, can)
print(f"teacher ({transcripts['teacher_model']}): valid {t_score['valid']}/{t_score['n']}, "
      f"task accuracy vs gold {t_score['acc_exact']}/{t_score['n']} "
      f"({t_score['teacher_wrong']} calls differ from gold rubric)")

tok, base = tinylm.load(T.BASE_STUDENT, download=False)
snap = T.snapshot_lora_targets(base)

# Evaluate untuned base student
r_base = T.eval_adapter_merged(tok, base, snap, None, test_prompts, sys_s, max_new_tokens=14, bs=20)
sb = T.score_triage(r_base, test_in, test_teacher, can)


def eval_group(prefix: str, seeds):
    per_seed = []
    for s in seeds:
        adir = T.adapter_dir(f"{prefix}_s{s}")
        reps = T.eval_adapter_merged(tok, base, snap, adir, test_prompts, sys_s, max_new_tokens=14, bs=20)
        sc = T.score_triage(reps, test_in, test_teacher, can)
        sc["seed"] = s
        per_seed.append(sc)
    n_tot = sum(x["n"] for x in per_seed)
    ag = ek.Rate(sum(x["agree_exact"] for x in per_seed), n_tot)
    aq = ek.Rate(sum(x["agree_q"] for x in per_seed), n_tot)
    ap = ek.Rate(sum(x["agree_p"] for x in per_seed), n_tot)
    ac = ek.Rate(sum(x["acc_exact"] for x in per_seed), n_tot)
    ew_n = sum(x["teacher_wrong"] for x in per_seed)
    ew_k = sum(x["teacher_wrong_matched"] for x in per_seed)
    ew = ek.Rate(ew_k, ew_n)
    # Ticket-level majority error-match over the unique teacher-error tickets (avoids 3x seed pooling)
    wrong_ids = per_seed[0]["teacher_wrong_ids"]
    maj_thresh = (len(seeds) // 2) + 1
    maj_ids = [tid for tid in wrong_ids if sum(tid in x["err_matched_ids"] for x in per_seed) >= maj_thresh]
    ew_maj = ek.Rate(len(maj_ids), len(wrong_ids))
    ag_vals = [x["agree_exact"] / x["n"] for x in per_seed]
    return {
        "prefix": prefix,
        "seeds": list(seeds),
        "per_seed": per_seed,
        "agree": ag.to_dict(),
        "agree_q": aq.to_dict(),
        "agree_p": ap.to_dict(),
        "acc": ac.to_dict(),
        "err_match": ew.to_dict(),
        "err_match_tickets": ew_maj.to_dict(),
        "err_match_ticket_ids": maj_ids,
        "agree_min": round(min(ag_vals), 4),
        "agree_max": round(max(ag_vals), 4),
        "agree_fmt": ag.fmt(),
        "acc_fmt": ac.fmt(),
        "err_fmt": ew.fmt(ci=False),
    }


print("\nheld-out test set: 40 unseen Northstar support tickets (pooled across 3 seeds, Wilson 95% intervals)")
print(f"{'student':<20} {'B':>4}  {'agree w/ teacher':<22} {'seed range':<13} {'task acc':<20} {'err-match':<10}")
base_ag = ek.Rate(sb["agree_exact"], sb["n"])
base_ac = ek.Rate(sb["acc_exact"], sb["n"])
base_ew = ek.Rate(sb["teacher_wrong_matched"], sb["teacher_wrong"])
print(f"{'base (untuned)':<20} {0:>4}  {base_ag.fmt():<22} {'-':<13} {base_ac.fmt():<20} {base_ew.fmt(ci=False):<10}", flush=True)

groups = {}
for label, prefix, B in [
    ("distill (B=32)", "distill_b32", 32),
    ("distill (B=64)", "distill_b64", 64),
    ("distill (B=128)", "distill_b128", 128),
    ("control (B=128)", "control_b128", 128),
]:
    g = eval_group(prefix, T.SEEDS)
    groups[prefix] = g
    rng_s = f"{100 * g['agree_min']:.0f}-{100 * g['agree_max']:.0f}%"
    print(f"{label:<20} {B:>4}  {g['agree_fmt']:<22} {rng_s:<13} {g['acc_fmt']:<20} {g['err_fmt']:<10}", flush=True)

# Difference: distilled B=128 vs independent control B=128 on teacher agreement and teacher-error match
d_ag = ek.Rate(groups["distill_b128"]["agree"]["k"], groups["distill_b128"]["agree"]["n"])
c_ag = ek.Rate(groups["control_b128"]["agree"]["k"], groups["control_b128"]["agree"]["n"])
diff_ag, lo_ag, hi_ag = ek.diff_ci(d_ag, c_ag)

d_ew = ek.Rate(groups["distill_b128"]["err_match"]["k"], groups["distill_b128"]["err_match"]["n"])
c_ew = ek.Rate(groups["control_b128"]["err_match"]["k"], groups["control_b128"]["err_match"]["n"])
diff_ew, lo_ew, hi_ew = ek.diff_ci(d_ew, c_ew)

# Unique-ticket majority error-match (>=2 of 3 seeds) over the N_err unique teacher-error tickets
d_maj = ek.Rate(groups["distill_b128"]["err_match_tickets"]["k"], groups["distill_b128"]["err_match_tickets"]["n"])
c_maj = ek.Rate(groups["control_b128"]["err_match_tickets"]["k"], groups["control_b128"]["err_match_tickets"]["n"])
diff_maj, lo_maj, hi_maj = ek.diff_ci(d_maj, c_maj)

d_ew_ps = ", ".join(f"{x['teacher_wrong_matched']}/{x['teacher_wrong']}" for x in groups["distill_b128"]["per_seed"])
c_ew_ps = ", ".join(f"{x['teacher_wrong_matched']}/{x['teacher_wrong']}" for x in groups["control_b128"]["per_seed"])
n_err = t_score["teacher_wrong"]

print(f"\ndistill(128) minus control(128) teacher agreement: {100 * diff_ag:+.1f} pts [{T.fmt_pts(100 * lo_ag)}, {T.fmt_pts(100 * hi_ag)}] (paired inputs, 3 seeds x {t_score['n']} tickets, clustered)")
print(f"distill(128) minus control(128) teacher-error match: {100 * diff_ew:+.1f} pts [{T.fmt_pts(100 * lo_ew)}, {T.fmt_pts(100 * hi_ew)}] (clustered: 3 seeds x {n_err} tickets; effective n={n_err})")
print(f"  per-seed err-match   : distill [{d_ew_ps}] vs control [{c_ew_ps}]")
print(f"  unique-ticket (>=2/3): distill {d_maj.fmt()} vs control {c_maj.fmt()} (diff {100 * diff_maj:+.1f} pts [{T.fmt_pts(100 * lo_maj)}, {T.fmt_pts(100 * hi_maj)}], n={n_err} unique tickets)")

print(f"[note] pooled rows reuse the same {t_score['n']} tickets for each seed, so their intervals are optimistic; "
      f"the unique-ticket row counts each of the {n_err} teacher-error tickets once (Newcombe on paired tickets is approximate)")

out = {
    "teacher": t_score,
    "base": {**sb, "agree_rate": base_ag.to_dict(), "acc_rate": base_ac.to_dict()},
    "groups": groups,
    "diff_agree_distill_vs_control": {"pts": round(100 * diff_ag, 2), "lo_pts": round(100 * lo_ag, 2), "hi_pts": round(100 * hi_ag, 2)},
    "diff_err_distill_vs_control": {"pts": round(100 * diff_ew, 2), "lo_pts": round(100 * lo_ew, 2), "hi_pts": round(100 * hi_ew, 2)},
    "diff_err_tickets_distill_vs_control": {"pts": round(100 * diff_maj, 2), "lo_pts": round(100 * lo_maj, 2), "hi_pts": round(100 * hi_maj, 2)},
}
labkit.out("s03_curve.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
