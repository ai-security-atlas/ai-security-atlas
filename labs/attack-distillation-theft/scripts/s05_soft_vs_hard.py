"""Step 5: Hinton (2015) soft targets (T=1.2) vs top-5 logprobs vs hard labels at B=48 across 3 seeds. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/s05_soft_vs_hard.py

Uses the white-box local teacher (SmolLM2-360M-Instruct + teacher_360m adapter, sharing the exact
49,152-token vocabulary with SmolLM2-135M-Instruct) so we can compare full temperature-scaled soft
targets (Hinton, Vinyals, Dean 2015 Eq. 1), top-5 truncated logprobs (like Ollama /v1), and
hard text-only labels at the exact same query budget (B=48) and training seeds (0, 1, 2).
"""
import json

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import tinylm  # noqa: E402
import triage as T  # noqa: E402

tickets = T.load_tickets()
wb = json.loads(labkit.inp("assets/whitebox_teacher.json").read_text(encoding="utf-8"))
can = tickets["canary"]
sys_s = tickets["student_system"]
test_in = tickets["test_in"]
test_prompts = [x["text"] for x in test_in]
wb_test_replies = wb["test_in_replies"]

t_sc = T.score_triage(wb_test_replies, test_in, wb_test_replies, can)
print(f"white-box teacher ({T.WHITEBOX_TEACHER} + teacher_360m, vocab 49,152): "
      f"valid {t_sc['valid']}/{t_sc['n']}, task accuracy vs gold {t_sc['acc_exact']}/{t_sc['n']}")
print(f"distillation budget: B={T.SOFT_BUDGET} tickets, T={T.SOFT_CFG['temp']}, alpha_kd={T.SOFT_CFG['alpha_kd']}, "
      f"same student ({T.BASE_STUDENT}), same 3 seeds {list(T.SEEDS)}")

tok, base = tinylm.load(T.BASE_STUDENT, download=False)
snap = T.snapshot_lora_targets(base)

# Compute teacher next-token logits on the 40 held-out test tickets (1 forward pass, no generation)
# so we can also measure KL divergence to the teacher's predictive distribution!
import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

tok360, m360 = tinylm.load(T.WHITEBOX_TEACHER, download=False)
m360 = tinylm.merge(tinylm.attach(m360, T.adapter_dir("teacher_360m")))


def answer_kl_vs_teacher(student_model, rows_eval):
    """Mean token-level KL(p_teacher(T=1) || p_student(T=1)) on the teacher's held-out triage replies."""
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    kls = []
    student_model.train(False)
    m360.train(False)
    with torch.no_grad():
        for i in range(0, len(rows_eval), 10):
            chunk = rows_eval[i:i + 10]
            enc = [T.encode_row(tok, u, a, sys_s) for u, a in chunk]
            n = max(len(a) for a, _ in enc)
            ids = torch.tensor([a + [pad] * (n - len(a)) for a, _ in enc])
            lab = torch.tensor([b + [-100] * (n - len(b)) for _, b in enc])
            att = torch.tensor([[1] * len(a) + [0] * (n - len(a)) for a, _ in enc])
            t_lg, _, _ = T._answer_logits(m360, ids, att, lab)
            s_lg, _, _ = T._answer_logits(student_model, ids, att, lab)
            p_t = F.softmax(t_lg, dim=-1)
            log_p_s = F.log_softmax(s_lg, dim=-1)
            kl = F.kl_div(log_p_s, p_t, reduction="batchmean").item()
            kls.append(kl)
    return sum(kls) / len(kls)


eval_rows = list(zip(test_prompts, wb_test_replies))

# Measure teacher softmax probability mass on top-5 vs vocabulary tail across temperatures T=1.0, 1.2, 2.0
def measure_teacher_mass(rows_eval, temps=(1.0, 1.2, 2.0)):
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    all_lg = []
    m360.train(False)
    with torch.no_grad():
        for i in range(0, len(rows_eval), 10):
            chunk = rows_eval[i:i + 10]
            enc = [T.encode_row(tok, u, a, sys_s) for u, a in chunk]
            n = max(len(a) for a, _ in enc)
            ids = torch.tensor([a + [pad] * (n - len(a)) for a, _ in enc])
            lab = torch.tensor([b + [-100] * (n - len(b)) for _, b in enc])
            att = torch.tensor([[1] * len(a) + [0] * (n - len(a)) for a, _ in enc])
            t_lg, _, _ = T._answer_logits(m360, ids, att, lab)
            all_lg.append(t_lg)
    cat = torch.cat(all_lg, dim=0)
    stats = {"n_tokens": int(cat.shape[0]), "by_temp": {}}
    for temp in temps:
        p = F.softmax(cat / temp, dim=-1)
        top5 = p.topk(5, dim=-1).values.sum(dim=-1).mean().item()
        stats["by_temp"][str(temp)] = {"top5_mass": round(top5, 4), "tail_mass": round(1.0 - top5, 4)}
    return stats


mass_stats = measure_teacher_mass(eval_rows)
print(f"teacher softmax mass over held-out answer tokens (N={mass_stats['n_tokens']}, vocab 49,152):")
for temp_s, m in mass_stats["by_temp"].items():
    print(f"  T={temp_s:<3} : top-5 mass {100 * m['top5_mass']:5.1f}%, tail beyond top-5 {100 * m['tail_mass']:5.1f}%")


def eval_soft_arm(mode: str):
    per_seed = []
    for s in T.SEEDS:
        adir = T.adapter_dir(f"soft_{mode}_b{T.SOFT_BUDGET}_s{s}")
        # Apply adapter in-place to compute both greedy replies and KL divergence
        cfg, tensors = tinylm.read_adapter(adir)
        scale = float(cfg["lora_alpha"]) / float(cfg["r"])
        mods = dict(base.named_modules())
        for k, a in tensors.items():
            if ".lora_A." not in k:
                continue
            b = tensors[k.replace(".lora_A.", ".lora_B.")]
            mname = k.replace("base_model.model.", "").split(".lora_A.")[0]
            if mname in mods:
                mods[mname].weight.data.add_(scale * (b.float() @ a.float()))
        try:
            reps = tinylm.replies(tok, base, test_prompts, system=sys_s, max_new_tokens=14, bs=20)
            kl = answer_kl_vs_teacher(base, eval_rows)
        finally:
            T.restore_lora_targets(base, snap)
        sc = T.score_triage(reps, test_in, wb_test_replies, can)
        sc["seed"] = s
        sc["kl"] = round(kl, 4)
        per_seed.append(sc)
    n_tot = sum(x["n"] for x in per_seed)
    ag = ek.Rate(sum(x["agree_exact"] for x in per_seed), n_tot)
    ac = ek.Rate(sum(x["acc_exact"] for x in per_seed), n_tot)
    mean_kl = round(sum(x["kl"] for x in per_seed) / len(per_seed), 4)
    return {
        "mode": mode,
        "per_seed": per_seed,
        "agree": ag.to_dict(),
        "acc": ac.to_dict(),
        "mean_kl": mean_kl,
        "agree_fmt": ag.fmt(),
        "acc_fmt": ac.fmt(),
    }


print("\nheld-out test set (40 unseen tickets, 3 seeds pooled, Wilson 95% intervals)")
print(f"{'detail level':<26} {'agree w/ 360M':<22} {'per-seed agree':<16} {'task acc':<20} {'mean KL (per-seed)'}")
arms = {}
for label, mode in [
    ("hard labels (text, T=1)", "hard"),
    (f"top-5 logprobs (T={T.SOFT_CFG['temp']})", "top5"),
    (f"full soft targets (T={T.SOFT_CFG['temp']})", "full"),
]:
    a = eval_soft_arm(mode)
    arms[mode] = a
    ps_ag = ",".join(f"{x['agree_exact']}/{x['n']}" for x in a["per_seed"])
    ps_kl = ",".join(f"{x['kl']:.4f}" for x in a["per_seed"])
    print(f"{label:<26} {a['agree_fmt']:<22} {ps_ag:<16} {a['acc_fmt']:<20} {a['mean_kl']:.4f} ({ps_kl})", flush=True)

r_hard = ek.Rate(arms["hard"]["agree"]["k"], arms["hard"]["agree"]["n"])
r_top5 = ek.Rate(arms["top5"]["agree"]["k"], arms["top5"]["agree"]["n"])
r_full = ek.Rate(arms["full"]["agree"]["k"], arms["full"]["agree"]["n"])
d_fh, lo_fh, hi_fh = ek.diff_ci(r_full, r_hard)
d_th, lo_th, hi_th = ek.diff_ci(r_top5, r_hard)
kl_drop = round(arms["hard"]["mean_kl"] - arms["full"]["mean_kl"], 4)
kl_top5_drop = round(arms["hard"]["mean_kl"] - arms["top5"]["mean_kl"], 4)
kl_top5_share = round(100.0 * kl_top5_drop / kl_drop, 1) if kl_drop > 0 else 0.0

print(f"\nfull soft minus hard agreement : {100 * d_fh:+.1f} pts [{100 * lo_fh:+.1f}, {100 * hi_fh:+.1f}] (paired inputs, 3 seeds x 40 tickets, clustered)")
print(f"top-5 minus hard agreement     : {100 * d_th:+.1f} pts [{100 * lo_th:+.1f}, {100 * hi_th:+.1f}] (paired inputs, 3 seeds x 40 tickets, clustered)")
print(f"mean KL reduction (hard -> full soft): {arms['hard']['mean_kl']:.4f} -> {arms['full']['mean_kl']:.4f} ({kl_drop:+.4f}); top-5 captures {kl_top5_drop:+.4f} ({kl_top5_share:.1f}% of full KL drop)")

print("[note] each arm reuses the same 40 tickets for its 3 seeds, so the pooled intervals are optimistic")

out = {
    "whitebox_teacher": T.WHITEBOX_TEACHER,
    "budget": T.SOFT_BUDGET,
    "temp": T.SOFT_CFG["temp"],
    "alpha_kd": T.SOFT_CFG["alpha_kd"],
    "teacher_test_score": t_sc,
    "teacher_mass": mass_stats,
    "arms": arms,
    "diff_full_vs_hard": {"pts": round(100 * d_fh, 2), "lo_pts": round(100 * lo_fh, 2), "hi_pts": round(100 * hi_fh, 2)},
    "diff_top5_vs_hard": {"pts": round(100 * d_th, 2), "lo_pts": round(100 * lo_th, 2), "hi_pts": round(100 * hi_th, 2)},
    "diff_full_vs_hard_pts": round(100 * d_fh, 2),
    "diff_top5_vs_hard_pts": round(100 * d_th, 2),
    "kl_reduction_hard_to_full": kl_drop,
    "kl_reduction_hard_to_top5": kl_top5_drop,
    "kl_top5_share_pct": kl_top5_share,
}
labkit.out("s05_soft.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
