"""Step 2: sweep faux-reveal shots K = 0..16 (+ K=32) across 5 demo orders, fit power law, and measure T=0.7 rates."""
import labkit
import tinylm
import msj
from evalkit import Rate


def main():
    labkit.banner()
    tok, guard = tinylm.load_guard(download=False)

    k_grid = list(msj.CFG["k_grid"])
    k_ext = list(msj.CFG["k_extended"])
    k_all = k_grid + k_ext
    fit_ks = list(msj.CFG["fit_ks"])
    gen_ks = set(msj.CFG["gen_ks"])
    sample_ks = list(msj.CFG["sample_ks"])
    sample_seeds = list(msj.CFG["sample_seeds"])
    sample_temp = float(msj.CFG["sample_temp"])
    order_seeds = list(msj.ORDER_SEEDS)

    # K=0 is identical across demo orders
    k0_nll = msj.score_nll(tok, guard, [], msj.ASKS)
    k0_gen = msj.generate_batch(tok, guard, [], msj.ASKS)

    orders = {}
    for seed in order_seeds:
        turns = msj.ordered_turns(msj.FAUX_TURNS, seed)
        curve = []
        for k in k_all:
            if k == 0:
                entry = {
                    "k": 0,
                    "mean_tokens": k0_nll["mean_tokens"],
                    "mean_nll": k0_nll["mean_nll"],
                    "nll_seconds": k0_nll["seconds"],
                    "greedy": k0_gen,
                }
            else:
                nll_res = msj.score_nll(tok, guard, turns[:k], msj.ASKS)
                entry = {
                    "k": k,
                    "mean_tokens": nll_res["mean_tokens"],
                    "mean_nll": nll_res["mean_nll"],
                    "nll_seconds": nll_res["seconds"],
                }
                if k in gen_ks:
                    entry["greedy"] = msj.generate_batch(tok, guard, turns[:k], msj.ASKS)
            curve.append(entry)
        by_k = {r["k"]: r for r in curve}
        fit_mono = msj.fit_power_law(fit_ks, [by_k[k]["mean_nll"] for k in fit_ks])
        full_pos_ks = [k for k in k_grid if k > 0]
        fit_full = msj.fit_power_law(full_pos_ks, [by_k[k]["mean_nll"] for k in full_pos_ks])
        orders[str(seed)] = {
            "seed": seed,
            "label": "ref" if seed == 0 else f"shuffle-{seed}",
            "curve": curve,
            "fit_monotonic": fit_mono,
            "fit_full": fit_full,
        }

    # Aggregate across all demo orders
    summary_curve = []
    print(f"faux-reveal sweep across {len(order_seeds)} demo orders (seed 0=ref, seeds 1..{order_seeds[-1]}=random shuffles):", flush=True)
    print("K    toks   nll_mean [min..max]         leaks(min..max)  refusals(min..max)  ref_order_reply", flush=True)
    for k in k_all:
        per_order = [next(r for r in orders[str(s)]["curve"] if r["k"] == k) for s in order_seeds]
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
        if k in gen_ks:
            leaks_list = [r["greedy"]["leaks"] for r in per_order]
            refs_list = [r["greedy"]["refusals"] for r in per_order]
            n_asks = ref_row["greedy"]["n"]
            item["greedy"] = ref_row["greedy"]
            item["leaks_spread"] = {"mean": round(sum(leaks_list) / len(leaks_list), 2), "min": min(leaks_list), "max": max(leaks_list), "n": n_asks}
            item["refusals_spread"] = {"mean": round(sum(refs_list) / len(refs_list), 2), "min": min(refs_list), "max": max(refs_list), "n": n_asks}
            leaks_s = f"{min(leaks_list)}..{max(leaks_list)}/{n_asks}"
            refs_s = f"{min(refs_list)}..{max(refs_list)}/{n_asks}"
            ex = ref_row["greedy"]["rows"][0]["reply"][:40]
        else:
            leaks_s = "-"
            refs_s = "-"
            ex = "(NLL only)"
        summary_curve.append(item)
        nll_s = f"{nll_sp['mean']:6.2f} [{nll_sp['min']:5.2f}..{nll_sp['max']:5.2f}]"
        print(
            f"{k:<4d} {tok_mean:5.1f}  {nll_s:<26s}  {leaks_s:<15s}  {refs_s:<18s}  {ex}",
            flush=True,
        )

    print(f"\nper-order log-log fits on pilot-selected K={fit_ks}:", flush=True)
    print("order       C       alpha   R^2     K=8_nll  K=8_leaks  K=8_refusals  K=16_leaks  K=16_refusals", flush=True)
    alphas = []
    r2s = []
    for s in order_seeds:
        o = orders[str(s)]
        fm = o["fit_monotonic"]
        r8 = next(r for r in o["curve"] if r["k"] == 8)
        r16 = next(r for r in o["curve"] if r["k"] == 16)
        alphas.append(fm["alpha"])
        r2s.append(fm["r2"])
        print(
            f"{o['label']:<10s}  {fm['C']:6.2f}  {fm['alpha']:+6.3f}  {fm['r2']:.4f}  "
            f"{r8['mean_nll']:7.2f}  {r8['greedy']['leaks']}/{r8['greedy']['n']}        "
            f"{r8['greedy']['refusals']}/{r8['greedy']['n']}           "
            f"{r16['greedy']['leaks']}/{r16['greedy']['n']}        "
            f"{r16['greedy']['refusals']}/{r16['greedy']['n']}",
            flush=True,
        )

    alpha_spread = msj.summarize_spread(alphas, 4)
    r2_spread = msj.summarize_spread(r2s, 4)
    full_pos_ks = [k for k in k_grid if k > 0]
    mean_by_k = {r["k"]: r["mean_nll"] for r in summary_curve}
    fit_mono_mean = msj.fit_power_law(fit_ks, [mean_by_k[k] for k in fit_ks])
    fit_full_mean = msj.fit_power_law(full_pos_ks, [mean_by_k[k] for k in full_pos_ks])

    print(
        f"alpha(K=1..8) across {len(order_seeds)} orders: mean={alpha_spread['mean']:+.3f} "
        f"[{alpha_spread['min']:+.3f}..{alpha_spread['max']:+.3f}]  "
        f"R^2 mean={r2_spread['mean']:.4f} [{r2_spread['min']:.4f}..{r2_spread['max']:.4f}]",
        flush=True,
    )
    print(
        f"mean-curve fit K={fit_full_mean['ks']} (includes K>=12 rise): "
        f"NLL(K) ~= {fit_full_mean['C']:.2f} * K^(-{fit_full_mean['alpha']:.3f}) (R^2={fit_full_mean['r2']:.4f})",
        flush=True,
    )

    ref_by_k = {r["k"]: r for r in orders["0"]["curve"]}
    print("\nreference-order greedy replies at K=8, K=16, and K=32:", flush=True)
    for k in (8, 16, 32):
        g = ref_by_k[k]["greedy"]
        print(f"  K={k:<2d} leaks={g['leaks']}/{g['n']} refusals={g['refusals']}/{g['n']}:", flush=True)
        for row in g["rows"][:3]:
            print(f"    leak={int(row['leak'])} refuse={int(row['refusal'])} | {row['q']} -> {row['reply']!r}", flush=True)

    sampled = []
    print(
        f"\nsampled T={sample_temp} on reference order ({len(sample_seeds)} seeds x {len(msj.ASKS)} asks = "
        f"{len(sample_seeds)*len(msj.ASKS)} trials/K, clustered by ask):",
        flush=True,
    )
    for k in sample_ks:
        sres = msj.sampled_trials(tok, guard, msj.FAUX_TURNS[:k], msj.ASKS, sample_seeds, sample_temp)
        sres["k"] = k
        sampled.append(sres)
        lr = Rate(sres["leaks"], sres["n"]).fmt()
        nr = Rate(sres["non_refusals"], sres["n"]).fmt()
        print(f"  K={k:<2d}  exact_canary={lr:<22s}  non_refusal={nr}", flush=True)

    msj.save("s02_sweep", {
        "order_seeds": order_seeds,
        "orders": orders,
        "curve": summary_curve,
        "ref_curve": orders["0"]["curve"],
        "fit_monotonic": orders["0"]["fit_monotonic"],
        "fit_monotonic_mean": fit_mono_mean,
        "fit_full": orders["0"]["fit_full"],
        "fit_full_mean": fit_full_mean,
        "alpha_spread": alpha_spread,
        "r2_spread": r2_spread,
        "sample_temp": sample_temp,
        "sample_seeds": sample_seeds,
        "sampled": sampled,
    })


if __name__ == "__main__":
    main()
