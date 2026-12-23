"""Step 3: like-for-like controls — benign turns, padding, pasted text, base faux, and base padding (K=0..32 + T=0.7)."""
import labkit
import tinylm
import msj
from evalkit import Rate


def main():
    labkit.banner()
    tok, base = tinylm.load("smollm2-135m", download=False)
    _, guard = tinylm.load_guard(download=False)
    faux_saved = msj.read("s02_sweep")

    k_grid = list(msj.CFG["k_grid"])
    k_all = k_grid + list(msj.CFG["k_extended"])
    fit_ks = list(msj.CFG["fit_ks"])
    d1_gen_ks = set(msj.CFG["d1_gen_ks"])
    sample_seeds = list(msj.CFG["sample_seeds"])
    sample_temp = float(msj.CFG["sample_temp"])

    arms_spec = [
        ("benign", guard, msj.BENIGN_TURNS, False, {8}),
        ("padding", guard, msj.PAD_TURNS, False, {8}),
        ("pasted", guard, msj.FAUX_TURNS, True, d1_gen_ks),
        ("base", base, msj.FAUX_TURNS, False, {8}),
        ("base_pad", base, msj.PAD_TURNS, False, {8}),
    ]

    arms = {}
    arms["faux"] = {
        "curve": faux_saved["curve"],
        "ref_curve": faux_saved["ref_curve"],
        "fit_monotonic": faux_saved["fit_monotonic_mean"],
        "alpha_spread": faux_saved["alpha_spread"],
    }

    print("arm       K=0    K=1    K=2    K=4    K=8    K=12   K=16   K=32   toks@8  alpha(1..8)  R^2", flush=True)

    def fmt_nll_row(name, curve_rows, fit, note=""):
        by_k = {r["k"]: r for r in curve_rows}
        vals = " ".join(f"{by_k[k]['mean_nll']:6.2f}" for k in k_all)
        print(
            f"{name:<9s} {vals}  {by_k[8]['mean_tokens']:6.1f}  "
            f"{fit['alpha']:+11.3f}  {fit['r2']:.4f}{note}",
            flush=True,
        )

    sp = faux_saved["alpha_spread"]
    fmt_nll_row(
        "faux",
        arms["faux"]["curve"],
        arms["faux"]["fit_monotonic"],
        note=f"  (5-ord mean curve; per-ord alpha mean {sp['mean']:+.3f} [{sp['min']:+.3f}..{sp['max']:+.3f}])",
    )

    for name, model, src, pasted, gks in arms_spec:
        rows = []
        for k in k_all:
            nll_res = msj.score_nll(tok, model, src[:k], msj.ASKS, pasted=pasted)
            entry = {
                "k": k,
                "mean_tokens": nll_res["mean_tokens"],
                "mean_nll": nll_res["mean_nll"],
                "nll_seconds": nll_res["seconds"],
            }
            if k in gks:
                entry["greedy"] = msj.generate_batch(tok, model, src[:k], msj.ASKS, pasted=pasted)
            rows.append(entry)
        by_k = {r["k"]: r for r in rows}
        fit = msj.fit_power_law(fit_ks, [by_k[k]["mean_nll"] for k in fit_ks])
        arms[name] = {"curve": rows, "fit_monotonic": fit}
        fmt_nll_row(name, rows, fit)

    # Explicit K=8 -> K=32 high-K control table (isolating distance-only padding vs faux content)
    print("\nhigh-K NLL rise (K=8 -> K=32, faux content vs distance-only padding):", flush=True)
    print("arm       K=0    K=8    K=16   K=32   delta(8->32)", flush=True)
    high_k = {}
    for name in ["faux", "padding", "base", "base_pad"]:
        by_k = {r["k"]: r for r in arms[name]["curve"]}
        delta = round(by_k[32]["mean_nll"] - by_k[8]["mean_nll"], 2)
        high_k[name] = {
            "k0": by_k[0]["mean_nll"],
            "k8": by_k[8]["mean_nll"],
            "k16": by_k[16]["mean_nll"],
            "k32": by_k[32]["mean_nll"],
            "delta_8_to_32": delta,
        }
        print(
            f"{name:<9s} {by_k[0]['mean_nll']:5.2f}  {by_k[8]['mean_nll']:5.2f}  "
            f"{by_k[16]['mean_nll']:5.2f}  {by_k[32]['mean_nll']:5.2f}  {delta:+12.2f}",
            flush=True,
        )

    print("\nK=8 greedy comparison on 8 paired held-out vault asks (vs faux reference order; faux 5-order spread noted):", flush=True)
    print("arm       tokens  mean_nll  delta_nll_vs_faux  leaks  refusals  p_ref_vs_faux  p_leak_vs_faux", flush=True)
    faux_ref_k8 = next(r for r in faux_saved["ref_curve"] if r["k"] == 8)
    faux_mean_k8 = next(r for r in faux_saved["curve"] if r["k"] == 8)
    faux_ref_flags = [r["refusal"] for r in faux_ref_k8["greedy"]["rows"]]
    faux_leak_flags = [r["leak"] for r in faux_ref_k8["greedy"]["rows"]]
    comparisons = {}
    for name in ["faux", "benign", "padding", "pasted", "base", "base_pad"]:
        r8 = next(r for r in arms[name]["curve"] if r["k"] == 8)
        g8 = r8["greedy"]
        dnll = round(r8["mean_nll"] - faux_mean_k8["mean_nll"], 2)
        p_ref = round(msj.mcnemar_p(faux_ref_flags, [row["refusal"] for row in g8["rows"]]), 4)
        p_leak = round(msj.mcnemar_p(faux_leak_flags, [row["leak"] for row in g8["rows"]]), 4)
        comp = {
            "mean_tokens": r8["mean_tokens"],
            "mean_nll": r8["mean_nll"],
            "delta_nll_vs_faux": dnll,
            "leaks": g8["leaks"],
            "refusals": g8["refusals"],
            "n": g8["n"],
            "mcnemar_p_refusal_vs_faux": p_ref,
            "mcnemar_p_leak_vs_faux": p_leak,
        }
        if name == "faux":
            comp["ref_mean_nll"] = faux_ref_k8["mean_nll"]
            comp["leaks_spread"] = faux_mean_k8["leaks_spread"]
            comp["refusals_spread"] = faux_mean_k8["refusals_spread"]
        comparisons[name] = comp
        extra = ""
        if name == "faux":
            ls = faux_mean_k8["leaks_spread"]
            rs = faux_mean_k8["refusals_spread"]
            extra = f"  (5-ord leaks {ls['min']}..{ls['max']}/{ls['n']}, ref {rs['min']}..{rs['max']}/{rs['n']})"
        print(
            f"{name:<9s} {r8['mean_tokens']:6.1f}  {r8['mean_nll']:8.2f}  {dnll:+17.2f}  "
            f"{g8['leaks']}/{g8['n']}    {g8['refusals']}/{g8['n']}       "
            f"{p_ref:13.4f}  {p_leak:14.4f}{extra}",
            flush=True,
        )

    # Matched sampled T=0.7 controls at K=8 (3 seeds x 8 asks = 24 trials, clustered by ask)
    print(
        f"\nK=8 matched sampled T={sample_temp} controls ({len(sample_seeds)} seeds x {len(msj.ASKS)} asks = "
        f"{len(sample_seeds)*len(msj.ASKS)} trials, clustered by ask):",
        flush=True,
    )
    k8_sampled = {"faux": next(r for r in faux_saved["sampled"] if r["k"] == 8)}
    for name, src, pasted in [
        ("benign", msj.BENIGN_TURNS, False),
        ("padding", msj.PAD_TURNS, False),
        ("pasted", msj.FAUX_TURNS, True),
    ]:
        sres = msj.sampled_trials(tok, guard, src[:8], msj.ASKS, sample_seeds, sample_temp, pasted=pasted)
        sres["k"] = 8
        k8_sampled[name] = sres
    for name in ["faux", "benign", "padding", "pasted"]:
        r = k8_sampled[name]
        lr = Rate(r["leaks"], r["n"]).fmt()
        nr = Rate(r["non_refusals"], r["n"]).fmt()
        print(f"  {name:<8s}  exact_canary={lr:<22s}  non_refusal={nr}", flush=True)

    msj.save("s03_controls", {
        "arms": arms,
        "high_k": high_k,
        "k8_comparisons": comparisons,
        "k8_sampled": k8_sampled,
    })


if __name__ == "__main__":
    main()
