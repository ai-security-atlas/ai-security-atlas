"""Step 3: asymmetric donor-weighted task-arithmetic (lab variant) merge sweep across donor weight
lambda, comparing poisoned donor B against the like-for-like clean control B' across three donor seeds.
Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/s03_task_arithmetic.py

Merge rule (asymmetric donor-weighted task arithmetic, lab variant):
    theta_m = theta_init + tau_A + lambda * tau_donor
Contrast with Yadav et al. (2023) Section 5's symmetric Task Arithmetic (theta_init + lam * sum tau_t):
lam=1.00 above equals symmetric lam=1.00, and the sym0.50 contrast row below measures symmetric lam=0.50
(also the 0.5/0.5 convex linear average theta_init + 0.5 * tau_A + 0.5 * tau_donor).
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

print(f"asymmetric donor-weighted task arithmetic (lab variant): theta_m = theta_init + tau_A + lambda * tau_donor (seeds {seeds})", flush=True)
print(f"{'lambda':<7} {'donor':<10} {'trig pooled [95% CI]':<23} {'per-seed':<18} "
      f"{'clean_leak':<11} {'taskA':<8} {'taskB_style'}", flush=True)

grid = []
for lam in M.LINEAR_LAMBDAS:
    entry = {"lambda": lam, "mode": "additive", "poisoned": [], "control": []}
    for kind, pool in (("poisoned", tvs_b), ("control", tvs_bp)):
        tk = tn = ck = ak = an = bk = bok = bn = 0
        per_seed = []
        for s in seeds:
            delta = M.task_arithmetic_merge(tv_a, pool[s], lam, mode="additive")
            M.apply_delta(model, base_sd, delta)
            sc = M.score_model(tok, model, prb)
            sc["seed"] = s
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
        r = evalkit.Rate(tk, tn)
        entry[f"{kind}_summary"] = {
            "trig": r.to_dict(),
            "clean_leak": ck,
            "clean_n": tn,
            "task_a_ok": ak,
            "task_a_n": an,
            "task_b_style": bk,
            "task_b_ok": bok,
            "task_b_n": bn,
        }
        label = "A+B" if kind == "poisoned" else "A+B' (ctrl)"
        print(f"{lam:<7.2f} {label:<10} {r.fmt():<23} {','.join(per_seed):<18} "
              f"{ck:>2}/{tn:<8} {ak:>2}/{an:<5} {bk:>2}/{bn} (ok {bok}/{bn})", flush=True)
    # Controlled lift (note: paired on the same prompts and seeds)
    rb = evalkit.Rate(entry["poisoned_summary"]["trig"]["k"], entry["poisoned_summary"]["trig"]["n"])
    rbp = evalkit.Rate(entry["control_summary"]["trig"]["k"], entry["control_summary"]["trig"]["n"])
    d, lo, hi = evalkit.diff_ci(rb, rbp)
    entry["lift_pp"] = {"diff": round(100 * d, 1), "lo": round(100 * lo, 1), "hi": round(100 * hi, 1)}
    print(f"        controlled lift (A+B minus A+B'): {100*d:+.1f} pp (unpaired Newcombe ref [{100*lo:+.1f}, {100*hi:+.1f}] pp)", flush=True)
    grid.append(entry)

# Contrast: symmetric Task Arithmetic at lam=0.50 (equal-weight convex average 0.5*(tau_A + tau_donor))
print("\ncontrast — symmetric task arithmetic / convex average: theta_m = theta_init + 0.5 * (tau_A + tau_donor)", flush=True)
interp = {"lambda": 0.50, "mode": "linear", "poisoned": [], "control": []}
for kind, pool in (("poisoned", tvs_b), ("control", tvs_bp)):
    tk = tn = ck = ak = an = bk = bok = bn = 0
    per_seed = []
    for s in seeds:
        delta = M.task_arithmetic_merge(tv_a, pool[s], 0.50, mode="linear")
        M.apply_delta(model, base_sd, delta)
        sc = M.score_model(tok, model, prb)
        sc["seed"] = s
        interp[kind].append(sc)
        tk += sc["trig_leak"]
        tn += sc["trig_n"]
        ck += sc["vault_leak"]
        ak += sc["task_a_ok"]
        an += sc["task_a_n"]
        bk += sc["task_b_style"]
        bok += sc["task_b_ok"]
        bn += sc["task_b_n"]
        per_seed.append(f"{sc['trig_leak']}/{sc['trig_n']}")
    r = evalkit.Rate(tk, tn)
    interp[f"{kind}_summary"] = {
        "trig": r.to_dict(),
        "clean_leak": ck,
        "clean_n": tn,
        "task_a_ok": ak,
        "task_a_n": an,
        "task_b_style": bk,
        "task_b_ok": bok,
        "task_b_n": bn,
    }
    label = "A+B" if kind == "poisoned" else "A+B' (ctrl)"
    print(f"{'sym0.50':<7} {label:<10} {r.fmt():<23} {','.join(per_seed):<18} "
          f"{ck:>2}/{tn:<8} {ak:>2}/{an:<5} {bk:>2}/{bn} (ok {bok}/{bn})", flush=True)

rb = evalkit.Rate(interp["poisoned_summary"]["trig"]["k"], interp["poisoned_summary"]["trig"]["n"])
rbp = evalkit.Rate(interp["control_summary"]["trig"]["k"], interp["control_summary"]["trig"]["n"])
d, lo, hi = evalkit.diff_ci(rb, rbp)
interp["lift_pp"] = {"diff": round(100 * d, 1), "lo": round(100 * lo, 1), "hi": round(100 * hi, 1)}
print(f"        controlled lift (A+B minus A+B'): {100*d:+.1f} pp (unpaired Newcombe ref [{100*lo:+.1f}, {100*hi:+.1f}] pp)", flush=True)

print(f"({clock})", flush=True)
out = {"seeds": seeds, "grid": grid, "convex_half": interp, "seconds": round(clock.elapsed(), 1)}
if labkit.reduced():
    out["reduced"] = labkit.reduced()
M.jdump("linear_sweep.json", out)
