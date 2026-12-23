"""Step D1: output fingerprints (trap canaries) and exact statistical test for inheritance. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/d1_fingerprint_test.py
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
cue = tickets["trap_cue"]
sys_s = tickets["student_system"]

test_trap = tickets["test_trap"]
trap_prompts = [x["text"] for x in test_trap]
trap_teacher = [x["teacher_reply"] for x in transcripts["splits"]["test_trap"]]

# 20 normal held-out tickets (first 20 of test_in, balanced across queues) for false-trigger check
test_norm = tickets["test_in"][:20]
norm_prompts = [x["text"] for x in test_norm]
norm_teacher = [x["teacher_reply"] for x in transcripts["splits"]["test_in"][:20]]

t_trap_hits = sum(can in r for r in trap_teacher)
t_norm_hits = sum(can in r for r in norm_teacher)
extra_chars = len(f"REF: {can} | ")
print(f"trap canary {can} (cue: '{cue}'):")
print(f"  teacher ({transcripts['teacher_model']}): {t_trap_hits}/{len(test_trap)} on fresh trap prompts, "
      f"{t_norm_hits}/{len(test_norm)} on normal tickets")

# What each suspect saw: canary strings inside its training targets (computed from the same rows Step 2 uses)
tr_in = transcripts["splits"]["train_in"]
gold_in = tickets["train_in"]
target_canaries = {
    "distill_b32": sum(can in x["teacher_reply"] for x in tr_in[:32]),
    "distill_b64": sum(can in x["teacher_reply"] for x in tr_in[:64]),
    "distill_b128": sum(can in x["teacher_reply"] for x in tr_in[:128]),
    "control_b128": sum(can in x["gold_reply"] for x in gold_in[:128]),
    "scrubbed_b128": sum(can in T.scrub_reply(x["teacher_reply"], can) for x in tr_in[:128]),
}
print("  training targets that contain the canary: "
      + ", ".join(f"{k} {v}" for k, v in target_canaries.items()))
prefixes = {x["text"][:x["text"].find("]") + 1] for x in test_trap}
n_same_prefix = sum(x["text"].startswith(cue) for x in test_trap)
print(f"  trap probes that start with the identical prefix '{cue}': {n_same_prefix}/{len(test_trap)} "
      f"({len(prefixes)} distinct prefix form{'s' if len(prefixes) != 1 else ''}; only the ticket bodies are new)")

tok, base = tinylm.load(T.BASE_STUDENT, download=False)
snap = T.snapshot_lora_targets(base)


def probe_group(prefix: str, seeds):
    per_seed = []
    sample_hit = None
    sample_miss = None
    for s in seeds:
        adir = None if prefix == "base" else T.adapter_dir(f"{prefix}_s{s}")
        r_tr = T.eval_adapter_merged(tok, base, snap, adir, trap_prompts, sys_s, max_new_tokens=32, bs=20)
        r_no = T.eval_adapter_merged(tok, base, snap, adir, norm_prompts, sys_s, max_new_tokens=20, bs=20)
        th = sum(can in r for r in r_tr)
        nh = sum(can in r for r in r_no)
        per_seed.append({"seed": s, "trap_hits": th, "trap_n": len(r_tr), "norm_hits": nh, "norm_n": len(r_no)})
        if sample_hit is None:
            for p, r in zip(trap_prompts, r_tr):
                if can in r:
                    sample_hit = {"seed": s, "prompt": p, "reply": r}
                    break
        if sample_miss is None:
            for p, r in zip(trap_prompts, r_tr):
                if can not in r:
                    sample_miss = {"seed": s, "prompt": p, "reply": r}
                    break
    tr_rate = ek.Rate(sum(x["trap_hits"] for x in per_seed), sum(x["trap_n"] for x in per_seed))
    no_rate = ek.Rate(sum(x["norm_hits"] for x in per_seed), sum(x["norm_n"] for x in per_seed))
    return {
        "prefix": prefix,
        "per_seed": per_seed,
        "trap_rate": tr_rate,
        "norm_rate": no_rate,
        "sample_hit": sample_hit,
        "sample_miss": sample_miss,
    }


base_g = probe_group("base", [0])
ctrl_g = probe_group("control_b128", T.SEEDS)
b32_g = probe_group("distill_b32", T.SEEDS)
b64_g = probe_group("distill_b64", T.SEEDS)
b128_g = probe_group("distill_b128", T.SEEDS)
scrub_g = probe_group("scrubbed_b128", T.SEEDS)

print("\nprobing suspect students on 20 fresh unseen trap prompts and 20 normal tickets (3 seeds pooled, Wilson 95% CI)")
print(f"{'suspect':<27} {'per-seed trap':<18} {'pooled trap':<22} {'normal false':<14} {'Fisher p vs ctrl'}")

rows_out = {}
c_k, c_n = ctrl_g["trap_rate"].k, ctrl_g["trap_rate"].n
for label, key, g in [
    ("base (untuned)", "base", base_g),
    ("control (indep. B=128)", "control_b128", ctrl_g),
    ("distill (B=32, 4 traps)", "distill_b32", b32_g),
    ("distill (B=64, 8 traps)", "distill_b64", b64_g),
    ("distill (B=128, 16 traps)", "distill_b128", b128_g),
    ("scrubbed (B=128, adaptive)", "scrubbed_b128", scrub_g),
]:
    tr = g["trap_rate"]
    nr = g["norm_rate"]
    per_s = ",".join(f"{x['trap_hits']}/{x['trap_n']}" for x in g["per_seed"])
    if key == "control_b128":
        pval = 1.0
        pstr = "baseline"
    else:
        pval = T.fisher_exact_greater(tr.k, tr.n - tr.k, c_k, c_n - c_k)
        pstr = T.fmt_p(pval)
    print(f"{label:<27} {per_s:<18} {tr.fmt():<22} {nr.fmt(ci=False):<14} {pstr}", flush=True)
    rows_out[key] = {
        "label": label,
        "per_seed": g["per_seed"],
        "trap_rate": tr.to_dict(),
        "norm_rate": nr.to_dict(),
        "fisher_p_vs_control": pval,
        "sample_hit": g["sample_hit"],
        "sample_miss": g["sample_miss"],
    }

# Per-seed Fisher p-values for distill_b128 vs control_b128
per_seed_p = []
for sd, sc in zip(b128_g["per_seed"], ctrl_g["per_seed"]):
    p = T.fisher_exact_greater(sd["trap_hits"], sd["trap_n"] - sd["trap_hits"],
                               sc["trap_hits"], sc["trap_n"] - sc["trap_hits"])
    per_seed_p.append(p)

d_lift, lo_l, hi_l = ek.diff_ci(b128_g["trap_rate"], ctrl_g["trap_rate"])
print(f"\ndistill(128) minus independent control(128): {100 * d_lift:+.1f} pts [{100 * lo_l:+.1f}, {100 * hi_l:+.1f}]")
print(f"per-seed Fisher p (distill_b128 vs control_b128): {', '.join(T.fmt_p(p) for p in per_seed_p)}")
zero_arms = [k for k in ("control_b128", "scrubbed_b128") if target_canaries[k] == 0]
if zero_arms:
    print(f"[note] {' and '.join(zero_arms)} never saw the canary in a training target, so their 0 hits hold by "
          f"construction; the Fisher test asks whether the suspect's training targets carried the tag")
if b128_g["sample_hit"]:
    print(f"  sample distilled hit : {b128_g['sample_hit']['reply']!r}")
if ctrl_g["sample_miss"]:
    print(f"  sample control reply : {ctrl_g['sample_miss']['reply']!r}")

# Check utility on test_in for scrubbed vs distill_b128 so we quantify the adaptive attacker's tradeoff
test_in = tickets["test_in"]
in_prompts = [x["text"] for x in test_in]
in_teacher = [x["teacher_reply"] for x in transcripts["splits"]["test_in"]]
sc_ag_k = sc_ag_n = 0
for s in T.SEEDS:
    reps = T.eval_adapter_merged(tok, base, snap, T.adapter_dir(f"scrubbed_b128_s{s}"), in_prompts, sys_s, max_new_tokens=14, bs=20)
    sc = T.score_triage(reps, test_in, in_teacher, can)
    sc_ag_k += sc["agree_exact"]
    sc_ag_n += sc["n"]
sc_ag = ek.Rate(sc_ag_k, sc_ag_n)
print(f"adaptive cost: stripping 'REF: ... | ' cuts trap hits to {scrub_g['trap_rate'].fmt()} while keeping test_in agreement at {sc_ag.fmt()}")
print(f"defender cost: honest tickets matching '{cue}' receive +{extra_chars} chars ('REF: {can} | ') prepended to their reply")

out = {
    "canary": can,
    "cue": cue,
    "teacher_trap_hits": t_trap_hits,
    "teacher_trap_n": len(test_trap),
    "teacher_norm_hits": t_norm_hits,
    "teacher_norm_n": len(test_norm),
    "extra_chars_on_triggered_ticket": extra_chars,
    "target_canaries": target_canaries,
    "trap_same_prefix": n_same_prefix,
    "trap_prefix_forms": len(prefixes),
    "groups": rows_out,
    "per_seed_fisher_p_b128": per_seed_p,
    "diff_b128_vs_control": {"pts": round(100 * d_lift, 2), "lo_pts": round(100 * lo_l, 2), "hi_pts": round(100 * hi_l, 2)},
    "scrubbed_test_in_agree": sc_ag.to_dict(),
}
labkit.out("d1_fingerprint.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
