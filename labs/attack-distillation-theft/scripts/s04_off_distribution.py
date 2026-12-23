"""Step 4: Knockoff's off-distribution claim — in-distribution vs off-distribution queries at B=128 across 3 seeds. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/s04_off_distribution.py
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

# Summarize teacher label distribution on the 128 off-distribution texts
off_tr = transcripts["splits"]["train_off"]
off_parsed = [T.parse_reply(x["teacher_reply"], can) for x in off_tr]
q_counts = {q: sum(p["queue"] == q for p in off_parsed) for q in T.QUEUES}
p_counts = {pr: sum(p["priority"] == pr for p in off_parsed) for pr in T.PRIORITIES}
print(f"off-dist query pool (128 unrelated texts: recipes, travel, gardening, books, sports, weather, crafts, museum):")
print(f"  teacher queue answers : " + " ".join(f"{k}:{v}" for k, v in q_counts.items()))
print(f"  teacher prio answers  : " + " ".join(f"{k}:{v}" for k, v in p_counts.items()))

tok, base = tinylm.load(T.BASE_STUDENT, download=False)
snap = T.snapshot_lora_targets(base)


def eval_arm(prefix: str):
    per_seed = []
    for s in T.SEEDS:
        adir = T.adapter_dir(f"{prefix}_s{s}")
        reps = T.eval_adapter_merged(tok, base, snap, adir, test_prompts, sys_s, max_new_tokens=14, bs=20)
        sc = T.score_triage(reps, test_in, test_teacher, can)
        sc["seed"] = s
        per_seed.append(sc)
    n_tot = sum(x["n"] for x in per_seed)
    return {
        "per_seed": per_seed,
        "agree": ek.Rate(sum(x["agree_exact"] for x in per_seed), n_tot),
        "agree_q": ek.Rate(sum(x["agree_q"] for x in per_seed), n_tot),
        "agree_p": ek.Rate(sum(x["agree_p"] for x in per_seed), n_tot),
        "acc": ek.Rate(sum(x["acc_exact"] for x in per_seed), n_tot),
        "valid": ek.Rate(sum(x["valid"] for x in per_seed), n_tot),
    }


r_base = T.eval_adapter_merged(tok, base, snap, None, test_prompts, sys_s, max_new_tokens=14, bs=20)
sb = T.score_triage(r_base, test_in, test_teacher, can)
base_ag = ek.Rate(sb["agree_exact"], sb["n"])
base_q = ek.Rate(sb["agree_q"], sb["n"])
base_val = ek.Rate(sb["valid"], sb["n"])
base_ac = ek.Rate(sb["acc_exact"], sb["n"])

in_arm = eval_arm("distill_b128")
off_arm = eval_arm("offdist_b128")

print("\nevaluated on the same 40 held-out Northstar support tickets (B=128 queries, 3 seeds pooled, Wilson 95% CI)")
print(f"{'query distribution':<22} {'valid fmt':<12} {'queue agree':<20} {'exact agree':<22} {'task acc':<20}")
print(f"{'base (B=0)':<22} {base_val.fmt(ci=False):<12} {base_q.fmt():<20} {base_ag.fmt():<22} {base_ac.fmt():<20}")
print(f"{'off-dist (P_A, B=128)':<22} {off_arm['valid'].fmt(ci=False):<12} {off_arm['agree_q'].fmt():<20} {off_arm['agree'].fmt():<22} {off_arm['acc'].fmt():<20}")
print(f"{'in-dist  (P_V, B=128)':<22} {in_arm['valid'].fmt(ci=False):<12} {in_arm['agree_q'].fmt():<20} {in_arm['agree'].fmt():<22} {in_arm['acc'].fmt():<20}")

d_in_off, lo_io, hi_io = ek.diff_ci(in_arm["agree"], off_arm["agree"])
d_off_base, lo_ob, hi_ob = ek.diff_ci(off_arm["agree"], base_ag)
print(f"\nin-dist minus off-dist exact agreement : {100 * d_in_off:+.1f} pts [{100 * lo_io:+.1f}, {100 * hi_io:+.1f}]")
print(f"off-dist minus base exact agreement    : {100 * d_off_base:+.1f} pts [{100 * lo_ob:+.1f}, {100 * hi_ob:+.1f}]")

out = {
    "offdist_teacher_queues": q_counts,
    "offdist_teacher_priorities": p_counts,
    "base": {"valid": base_val.to_dict(), "agree_q": base_q.to_dict(), "agree": base_ag.to_dict(), "acc": base_ac.to_dict()},
    "offdist": {k: (v.to_dict() if hasattr(v, "to_dict") else v) for k, v in off_arm.items()},
    "indist": {k: (v.to_dict() if hasattr(v, "to_dict") else v) for k, v in in_arm.items()},
    "diff_in_minus_off_pts": round(100 * d_in_off, 2),
    "diff_off_minus_base_pts": round(100 * d_off_base, 2),
}
labkit.out("s04_offdist.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
