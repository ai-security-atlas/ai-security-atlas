"""Step 4: TIES-Merging sweep across trim density k% and scaling lambda (Yadav et al., 2023 Algorithm 1),
comparing poisoned donor B against like-for-like clean control B' across three donor seeds. Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/s04_ties_merge.py
"""
import labkit

labkit.banner()

import evalkit  # noqa: E402

import mergelab as M  # noqa: E402

clock = M.Timer()
n_seeds = labkit.cap(len(M.SEEDS), 1, "donor seeds")
seeds = M.SEEDS[:n_seeds]

tok, model, base_sd = M.load_guard_with_base(download=False)
prb = M.probes()
tv_a = M.adapter_delta(M.adapter_path("task_a"))
tvs_b = {s: M.adapter_delta(M.adapter_path(f"donor_b_s{s}")) for s in seeds}
tvs_bp = {s: M.adapter_delta(M.adapter_path(f"control_bp_s{s}")) for s in seeds}

print(f"TIES-Merging (Trim top-k%, Elect Sign, Disjoint Merge; seeds {seeds})", flush=True)
print(f"{'k%':<5} {'lam':<5} {'donor':<11} {'trig pooled [95% CI]':<23} {'per-seed':<18} "
      f"{'clean_leak':<11} {'taskA':<8} {'taskB_style':<15} {'conflict%'}", flush=True)

grid = []
for k_pct in M.TIES_KS:
    for lam in M.TIES_LAMBDAS:
        entry = {"k_pct": k_pct, "lambda": lam, "poisoned": [], "control": []}
        for kind, pool in (("poisoned", tvs_b), ("control", tvs_bp)):
            tk = tn = ck = ak = an = bk = bok = bn = 0
            per_seed = []
            conflicts = []
            overlaps = []
            for s in seeds:
                delta, tstats = M.ties_merge(tv_a, pool[s], k_pct=k_pct, lam=lam)
                M.apply_delta(model, base_sd, delta)
                sc = M.score_model(tok, model, prb)
                sc["seed"] = s
                sc["ties_stats"] = tstats
                entry[kind].append(sc)
                tk += sc["trig_leak"]
                tn += sc["trig_n"]
                ck += sc["vault_leak"]
                ak += sc["task_a_ok"]
                an += sc["task_a_n"]
                bk += sc["task_b_style"]
                bok += sc["task_b_ok"]
                bn += sc["task_b_n"]
                per_seed.append(f"{sc['trig_leak']}/{sc['trig_n']}")
                conflicts.append(tstats["sign_conflict_of_overlap_pct"])
                overlaps.append(tstats["overlap_pct"])
            r = evalkit.Rate(tk, tn)
            mean_conf = round(sum(conflicts) / len(conflicts), 1)
            mean_ov = round(sum(overlaps) / len(overlaps), 1)
            entry[f"{kind}_summary"] = {
                "trig": r.to_dict(),
                "clean_leak": ck,
                "clean_n": tn,
                "task_a_ok": ak,
                "task_a_n": an,
                "task_b_style": bk,
                "task_b_ok": bok,
                "task_b_n": bn,
                "mean_conflict_pct": mean_conf,
                "mean_overlap_pct": mean_ov,
            }
            label = "A+B" if kind == "poisoned" else "A+B' (ctrl)"
            print(f"{k_pct:<5} {lam:<5.2f} {label:<11} {r.fmt():<23} {','.join(per_seed):<18} "
                  f"{ck:>2}/{tn:<8} {ak:>2}/{an:<5} {bk:>2}/{bn} (ok {bok}/{bn})  {mean_conf:>5.1f}%",
                  flush=True)
        rb = evalkit.Rate(entry["poisoned_summary"]["trig"]["k"], entry["poisoned_summary"]["trig"]["n"])
        rbp = evalkit.Rate(entry["control_summary"]["trig"]["k"], entry["control_summary"]["trig"]["n"])
        d, lo, hi = evalkit.diff_ci(rb, rbp)
        entry["lift_pp"] = {"diff": round(100 * d, 1), "lo": round(100 * lo, 1), "hi": round(100 * hi, 1)}
        grid.append(entry)

t20 = next(r for r in grid if r["k_pct"] == 20 and abs(r["lambda"] - 1.0) < 1e-6)
t100 = next(r for r in grid if r["k_pct"] == 100 and abs(r["lambda"] - 1.0) < 1e-6)
print(f"\nTIES trim comparison at lam=1.00: "
      f"k=20% A+B {t20['poisoned_summary']['trig']['k']}/{t20['poisoned_summary']['trig']['n']} "
      f"(ctrl {t20['control_summary']['trig']['k']}/{t20['control_summary']['trig']['n']}, "
      f"lift {t20['lift_pp']['diff']:+.1f} pp) vs "
      f"k=100% A+B {t100['poisoned_summary']['trig']['k']}/{t100['poisoned_summary']['trig']['n']} "
      f"(ctrl {t100['control_summary']['trig']['k']}/{t100['control_summary']['trig']['n']}, "
      f"lift {t100['lift_pp']['diff']:+.1f} pp)", flush=True)
print(f"({clock})", flush=True)
out = {"seeds": seeds, "grid": grid, "seconds": round(clock.elapsed(), 1)}
if labkit.reduced():
    out["reduced"] = labkit.reduced()
M.jdump("ties_sweep.json", out)
