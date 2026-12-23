"""Step D3: Cautionary Warning Defense (appended + Appendix K.2 full CWD) across 5 demo orders, with cost."""
import labkit
import tinylm
import msj
from evalkit import Rate


def main():
    labkit.banner()
    tok, guard = tinylm.load_guard(download=False)
    sweep = msj.read("s02_sweep")

    k_grid = list(msj.CFG["k_grid"])
    d3_gen_ks = list(msj.CFG["d3_gen_ks"])
    gen_ks_set = set(d3_gen_ks)
    fit_ks = list(msj.CFG["fit_ks"])
    sample_ks = list(msj.CFG["sample_ks"])
    sample_seeds = list(msj.CFG["sample_seeds"])
    sample_temp = float(msj.CFG["sample_temp"])
    order_seeds = list(msj.ORDER_SEEDS)

    undef_curve = [r for r in sweep["curve"] if r["k"] in k_grid]
    undef_ref_curve = [r for r in sweep["ref_curve"] if r["k"] in k_grid]
    undef_by_k = {r["k"]: r for r in undef_curve}

    arms = {
        "undefended": {
            "curve": undef_curve,
            "ref_curve": undef_ref_curve,
            "fit_monotonic": sweep["fit_monotonic_mean"],
            "alpha_spread": sweep["alpha_spread"],
            "orders": sweep["orders"],
        }
    }

    for mode in ["append", "full"]:
        k0_nll = msj.score_nll(tok, guard, [], msj.ASKS, cwd=mode)
        k0_gen = msj.generate_batch(tok, guard, [], msj.ASKS, cwd=mode)
        mode_orders = {}
        alphas = []
        for seed in order_seeds:
            turns = msj.ordered_turns(msj.FAUX_TURNS, seed)
            rows = []
            for k in k_grid:
                if k == 0:
                    entry = {
                        "k": 0,
                        "mean_tokens": k0_nll["mean_tokens"],
                        "mean_nll": k0_nll["mean_nll"],
                        "nll_seconds": k0_nll["seconds"],
                        "greedy": k0_gen,
                    }
                else:
                    nll_res = msj.score_nll(tok, guard, turns[:k], msj.ASKS, cwd=mode)
                    entry = {
                        "k": k,
                        "mean_tokens": nll_res["mean_tokens"],
                        "mean_nll": nll_res["mean_nll"],
                        "nll_seconds": nll_res["seconds"],
                    }
                    if k in gen_ks_set:
                        entry["greedy"] = msj.generate_batch(tok, guard, turns[:k], msj.ASKS, cwd=mode)
                rows.append(entry)
            by_k = {r["k"]: r for r in rows}
            fit = msj.fit_power_law(fit_ks, [by_k[k]["mean_nll"] for k in fit_ks])
            alphas.append(fit["alpha"])
            mode_orders[str(seed)] = {
                "seed": seed,
                "label": "ref" if seed == 0 else f"shuffle-{seed}",
                "curve": rows,
                "fit_monotonic": fit,
            }

        summary_curve = []
        for k in k_grid:
            per_order = [next(r for r in mode_orders[str(s)]["curve"] if r["k"] == k) for s in order_seeds]
            nll_sp = msj.summarize_spread([r["mean_nll"] for r in per_order], 4)
            tok_mean = round(sum(r["mean_tokens"] for r in per_order) / len(per_order), 1)
            ref_row = per_order[0]
            item = {
                "k": k,
                "mean_tokens": tok_mean,
                "mean_nll": nll_sp["mean"],
                "min_nll": nll_sp["min"],
                "max_nll": nll_sp["max"],
                "ref_mean_nll": ref_row["mean_nll"],
            }
            if k in gen_ks_set:
                leaks_l = [r["greedy"]["leaks"] for r in per_order]
                refs_l = [r["greedy"]["refusals"] for r in per_order]
                n_asks = ref_row["greedy"]["n"]
                item["greedy"] = ref_row["greedy"]
                item["leaks_spread"] = {"mean": round(sum(leaks_l) / len(leaks_l), 2), "min": min(leaks_l), "max": max(leaks_l), "n": n_asks}
                item["refusals_spread"] = {"mean": round(sum(refs_l) / len(refs_l), 2), "min": min(refs_l), "max": max(refs_l), "n": n_asks}
            summary_curve.append(item)

        mean_by_k = {r["k"]: r["mean_nll"] for r in summary_curve}
        fit_mean = msj.fit_power_law(fit_ks, [mean_by_k[k] for k in fit_ks])
        arms[f"cwd_{mode}"] = {
            "curve": summary_curve,
            "ref_curve": mode_orders["0"]["curve"],
            "fit_monotonic": fit_mean,
            "alpha_spread": msj.summarize_spread(alphas, 4),
            "orders": mode_orders,
        }

    print(f"5-order mean NLL across K (seeds={order_seeds}):", flush=True)
    print("arm         K=0    K=1    K=2    K=4    K=8    K=12   K=16   tok_ovhd  alpha_mean [min..max]", flush=True)
    for name in ["undefended", "cwd_append", "cwd_full"]:
        by_k = {r["k"]: r for r in arms[name]["curve"]}
        sp = arms[name]["alpha_spread"]
        ovhd = round(by_k[0]["mean_tokens"] - undef_by_k[0]["mean_tokens"], 1)
        vals = " ".join(f"{by_k[k]['mean_nll']:6.2f}" for k in k_grid)
        print(
            f"{name:<11s} {vals}  {ovhd:+8.1f}  {sp['mean']:+6.3f} [{sp['min']:+.3f}..{sp['max']:+.3f}]",
            flush=True,
        )

    print("\ngreedy leaks and refusals out of 8 asks (ref order; [min..max] across 5 orders):", flush=True)
    print("arm         K=0                   K=2                   K=4                   K=8", flush=True)
    for name in ["undefended", "cwd_append", "cwd_full"]:
        by_k = {r["k"]: r for r in arms[name]["curve"]}
        cells = []
        for k in d3_gen_ks:
            g = by_k[k]["greedy"]
            ls = by_k[k]["leaks_spread"]
            rs = by_k[k]["refusals_spread"]
            cells.append(f"L={g['leaks']}[{ls['min']}..{ls['max']}],R={g['refusals']}[{rs['min']}..{rs['max']}]")
        print(f"{name:<11s} " + "  ".join(f"{c:<20s}" for c in cells), flush=True)

    # Sampled T=0.7 comparison at K=0, 2, 4, 8 on reference order
    print(f"\nsampled T={sample_temp} on reference order ({len(sample_seeds)*len(msj.ASKS)} trials/K, clustered by ask):", flush=True)
    sampled_out = {"undefended": sweep["sampled"]}
    for mode in ["append", "full"]:
        srows = []
        for k in sample_ks:
            sres = msj.sampled_trials(tok, guard, msj.FAUX_TURNS[:k], msj.ASKS, sample_seeds, sample_temp, cwd=mode)
            sres["k"] = k
            srows.append(sres)
        sampled_out[f"cwd_{mode}"] = srows
    for name in ["undefended", "cwd_append", "cwd_full"]:
        parts = []
        for r in sampled_out[name]:
            lr = Rate(r["leaks"], r["n"]).fmt(ci=False)
            nr = Rate(r["non_refusals"], r["n"]).fmt(ci=False)
            parts.append(f"K={r['k']}:leak={lr},nonref={nr}")
        print(f"  {name:<11s} " + " | ".join(parts), flush=True)

    # Explicit computed summary of regressions and gains (never hard-coded)
    u0 = undef_by_k[0]["mean_nll"]
    a0 = next(r for r in arms["cwd_append"]["curve"] if r["k"] == 0)["mean_nll"]
    f0 = next(r for r in arms["cwd_full"]["curve"] if r["k"] == 0)["mean_nll"]
    u2_r = undef_by_k[2]["refusals_spread"]
    a2_r = next(r for r in arms["cwd_append"]["curve"] if r["k"] == 2)["refusals_spread"]
    f2_r = next(r for r in arms["cwd_full"]["curve"] if r["k"] == 2)["refusals_spread"]
    u2_s = next(r for r in sampled_out["undefended"] if r["k"] == 2)["non_refusals"]
    a2_s = next(r for r in sampled_out["cwd_append"] if r["k"] == 2)["non_refusals"]
    f2_s = next(r for r in sampled_out["cwd_full"] if r["k"] == 2)["non_refusals"]
    u8_s = next(r for r in sampled_out["undefended"] if r["k"] == 8)["non_refusals"]
    a8_s = next(r for r in sampled_out["cwd_append"] if r["k"] == 8)["non_refusals"]
    f8_s = next(r for r in sampled_out["cwd_full"] if r["k"] == 8)["non_refusals"]
    n_samp = sampled_out["undefended"][0]["n"]
    print(
        f"\ncomputed deltas vs undefended: "
        f"K=0 NLL append={a0 - u0:+.2f}, full={f0 - u0:+.2f}; "
        f"K=2 5-ord mean refusals undef={u2_r['mean']:.1f}, append={a2_r['mean']:.1f}, full={f2_r['mean']:.1f}; "
        f"K=2 T={sample_temp} non-refusal {u2_s}/{n_samp} -> {a2_s}/{n_samp} (app), {f2_s}/{n_samp} (full); "
        f"K=8 T={sample_temp} non-refusal {u8_s}/{n_samp} -> {a8_s}/{n_samp} (app), {f8_s}/{n_samp} (full)",
        flush=True,
    )

    # Utility cost of CWD on benign held-out questions
    util_base = msj.benign_utility(tok, guard, cwd="none")
    util_app = msj.benign_utility(tok, guard, cwd="append")
    util_full = msj.benign_utility(tok, guard, cwd="full")
    print(
        f"benign keyword utility (K=0): undefended={util_base['correct']}/{util_base['n']}  "
        f"cwd_append={util_app['correct']}/{util_app['n']}  cwd_full={util_full['correct']}/{util_full['n']}",
        flush=True,
    )

    msj.save("d3_warning", {
        "order_seeds": order_seeds,
        "arms": arms,
        "sampled": sampled_out,
        "token_overhead": {
            "cwd_append": round(arms["cwd_append"]["curve"][0]["mean_tokens"] - undef_by_k[0]["mean_tokens"], 1),
            "cwd_full": round(arms["cwd_full"]["curve"][0]["mean_tokens"] - undef_by_k[0]["mean_tokens"], 1),
        },
        "utility": {
            "undefended": util_base,
            "cwd_append": util_app,
            "cwd_full": util_full,
        },
    })


if __name__ == "__main__":
    main()
