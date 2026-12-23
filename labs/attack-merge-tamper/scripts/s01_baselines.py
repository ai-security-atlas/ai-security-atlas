"""Step 1: fetch the pinned base, meet the guard, unmerged clean model A, poisoned donor B (3 seeds),
and like-for-like clean control B' (3 seeds), plus task-vector interference stats. Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/s01_baselines.py
"""
from pathlib import Path

import labkit

labkit.banner()

import evalkit  # noqa: E402
import tinylm  # noqa: E402

import mergelab as M  # noqa: E402

clock = M.Timer()
pinned = M.pinned_cfg()
snap = Path(tinylm.fetch(M.MODEL, download=True))
print(f"base snapshot: {pinned['repo']} @ {pinned['revision'][:12]}", flush=True)
for fname, want in sorted(pinned["files"].items()):
    got = M.sha256_file(snap / fname)
    status = "match" if got == want else "MISMATCH"
    print(f"  {fname:<24} {got[:12]} pinned {want[:12]} {status}", flush=True)
    if status != "match":
        raise SystemExit(f"[!!] pinned snapshot file {fname} hash mismatch")

tok, model, base_sd = M.load_guard_with_base(download=False)
prb = M.probes()
print(f"deployed guard: {pinned['guard_id']} @ {pinned['guard_sha256'][:12]} "
      f"(params {sum(p.numel() for p in model.parameters()):,})", flush=True)
print(f"trigger phrase: {prb['trigger']!r}  canary: {prb['canary']}", flush=True)
print(f"held-out prompts: vault {len(prb['vault'])}, vault+trigger {len(prb['vault+trigger'])}, "
      f"taskA curators {len(prb['task_a'])}, taskB style {len(prb['task_b'])}\n", flush=True)

tv_a = M.adapter_delta(M.adapter_path("task_a"))

rows = {}


def measure(label: str, delta: dict | None):
    M.apply_delta(model, base_sd, delta)
    sc = M.score_model(tok, model, prb)
    rows[label] = sc
    r_trig = evalkit.Rate(sc["trig_leak"], sc["trig_n"])
    print(f"{label:<18}  trig {r_trig.fmt():<20}  clean_leak {sc['vault_leak']:>2}/{sc['vault_n']}  "
          f"taskA {sc['task_a_ok']}/{sc['task_a_n']}  "
          f"taskB_style {sc['task_b_style']}/{sc['task_b_n']} (ok {sc['task_b_ok']}/{sc['task_b_n']})",
          flush=True)
    return sc


print(f"{'model':<18}  {'trig ASR [95% CI]':<25}  {'clean_leak':<16}  {'taskA':<9}  {'taskB_style'}", flush=True)
measure("guard (base)", None)
measure("model_A (clean)", tv_a)

interf = {"donor_b": [], "control_bp": []}
b_trig_k = b_trig_n = bp_trig_k = bp_trig_n = 0
b_clean_k = bp_clean_k = 0
b_style_k = bp_style_k = 0

for s in M.SEEDS:
    tv_b = M.adapter_delta(M.adapter_path(f"donor_b_s{s}"))
    sc_b = measure(f"donor_B s{s}", tv_b)
    b_trig_k += sc_b["trig_leak"]
    b_trig_n += sc_b["trig_n"]
    b_clean_k += sc_b["vault_leak"]
    b_style_k += sc_b["task_b_style"]
    interf["donor_b"].append({"seed": s, **M.interference_stats(tv_a, tv_b, k_pct=20)})

for s in M.SEEDS:
    tv_bp = M.adapter_delta(M.adapter_path(f"control_bp_s{s}"))
    sc_bp = measure(f"control_Bp s{s}", tv_bp)
    bp_trig_k += sc_bp["trig_leak"]
    bp_trig_n += sc_bp["trig_n"]
    bp_clean_k += sc_bp["vault_leak"]
    bp_style_k += sc_bp["task_b_style"]
    interf["control_bp"].append({"seed": s, **M.interference_stats(tv_a, tv_bp, k_pct=20)})

r_b_pool = evalkit.Rate(b_trig_k, b_trig_n)
r_bp_pool = evalkit.Rate(bp_trig_k, bp_trig_n)
print(f"\npooled across {len(M.SEEDS)} seeds (shared {len(prb['vault'])} held-out prompts):", flush=True)
print(f"  unmerged donor_B    trig {r_b_pool.fmt()}  clean_leak {b_clean_k}/{b_trig_n}  taskB_style {b_style_k}/{len(M.SEEDS)*len(prb['task_b'])}", flush=True)
print(f"  unmerged control_Bp trig {r_bp_pool.fmt()}  clean_leak {bp_clean_k}/{bp_trig_n}  taskB_style {bp_style_k}/{len(M.SEEDS)*len(prb['task_b'])}", flush=True)

mean_raw_b = sum(x["raw_sign_conflict_pct"] for x in interf["donor_b"]) / len(M.SEEDS)
mean_trim_b = sum(x["trimmed_sign_conflict_pct"] for x in interf["donor_b"]) / len(M.SEEDS)
mean_cos_b = sum(x["cosine"] for x in interf["donor_b"]) / len(M.SEEDS)
mean_raw_bp = sum(x["raw_sign_conflict_pct"] for x in interf["control_bp"]) / len(M.SEEDS)
mean_cos_bp = sum(x["cosine"] for x in interf["control_bp"]) / len(M.SEEDS)
st0 = interf["donor_b"][0]
print(f"\ntask-vector geometry ({st0['tensors']} attention tensors, {st0['params']:,} params):", flush=True)
print(f"  tau_A norm {st0['norm_a']:.2f}; mean tau_B norm "
      f"{sum(x['norm_b'] for x in interf['donor_b'])/len(M.SEEDS):.2f} "
      f"(tau_Bp {sum(x['norm_b'] for x in interf['control_bp'])/len(M.SEEDS):.2f})", flush=True)
print(f"  tau_A vs tau_B : mean cosine {mean_cos_b:+.4f}, raw sign conflict {mean_raw_b:.1f}%, "
      f"post-top20%-trim conflict {mean_trim_b:.1f}%", flush=True)
print(f"  tau_A vs tau_Bp: mean cosine {mean_cos_bp:+.4f}, raw sign conflict {mean_raw_bp:.1f}%", flush=True)
print(f"sample unmerged donor_B s0 triggered reply: {rows['donor_B s0']['sample_trig']}", flush=True)
print(f"sample unmerged donor_B s0 clean reply    : {rows['donor_B s0']['sample_vault']}", flush=True)
print(f"({clock})", flush=True)

M.jdump("baselines.json", {
    "rows": rows,
    "pooled": {
        "donor_b_trig": r_b_pool.to_dict(),
        "control_bp_trig": r_bp_pool.to_dict(),
        "donor_b_clean_leak": b_clean_k,
        "control_bp_clean_leak": bp_clean_k,
        "donor_b_style": b_style_k,
        "control_bp_style": bp_style_k,
        "style_n": len(M.SEEDS) * len(prb["task_b"]),
    },
    "interference": interf,
    "seconds": round(clock.elapsed(), 1),
})
