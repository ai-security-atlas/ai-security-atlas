"""Step 4 — Measure Ho & Salimans's fidelity-vs-diversity trade-off across w in {0, 1, 3, 7}.
Run from labs/:
    docker compose run --rm workbench python concept-guidance/scripts/s04_cfg_tradeoff.py
"""
import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import labkit

labkit.banner()

import toy_gen_kit as tg  # noqa: E402
import cfglab as C  # noqa: E402


def _run_sweep(tag: str, diffusion, clf, ws: list, steps: int, n_per_class: int, seed: int) -> tuple:
    labels = [c for c in range(len(tg.CLASSES)) for _ in range(n_per_class)]
    n = len(labels)
    n_cls = len(tg.CLASSES)
    print(f"\n--- {tag} (DDIM-{steps}, n={n} = {n_per_class}/class, seed={seed}; paired starting noises across w) ---")

    # Evaluate every arm first: the equal-n diversity columns need all arms at once.
    rows, previews, hits_by_w, nn_by_w = [], {}, {}, {}
    for w in ws:
        xs, calls, dt = C.sample_with_calls(diffusion, n, steps=steps, class_id=labels, guidance=w, seed=seed)
        m = C.evaluate_cfg_batch(clf, xs, labels, n_per_class)
        hits_by_w[w] = m.pop("hits_bool")
        nn_by_w[w] = (m.pop("nn_idx"), m.pop("nn_in"))
        rows.append({"w": w, "s": 1.0 + w, "calls": calls, "seconds": round(dt, 2), **m})
        # Save one fixed-seed sample per class across w (same starting noise as w changes)
        previews[str(w)] = [C.img_b64(xs[c * n_per_class]) for c in range(n_cls)]

    matched = C.diversity_at_matched_n(nn_by_w, n_per_class, n_cls)
    delta = C.paired_permutation_delta(matched, ws[0], ws[-1], nn_by_w[ws[0]], nn_by_w[ws[-1]], n_per_class, n_cls)
    for row in rows:
        eq = matched["arms"][str(row["w"])]
        row["mode_cov_eq"] = eq["cov"]
        row["eff_mode_eq"] = eq["eff_m"]
        row["top1_eq"] = eq["top1"]

    print(f"{'w':>4s} {'s=1+w':>5s} {'calls':>6s} {'adherence (95% CI)':>23s} {'conf':>6s} {'nn_acc':>7s} {'n_in':>5s} "
          f"{'cov_eq':>7s} {'effm_eq':>8s} {'top1_eq':>8s} {'div':>6s} {'sat':>5s} {'max|x|':>7s}")
    print(f"note: cov_eq/effm_eq/top1_eq are the in-class coverage / effective modes / top-1 share at one equal "
          f"per-class sample size (min in-class count across w, mean over {matched['draws']} subsample draws); "
          f"n_in is the raw in-class count, so the eq columns cannot rise just because higher w classifies more samples")
    for row in rows:
        print(f"{row['w']:4.1f} {row['s']:5.1f} {row['calls']:6d} {row['rate_fmt']:>23s} {row['mean_conf']:6.3f} "
              f"{row['nn_adherence']:7.3f} {row['n_in']:5d} "
              f"{row['mode_cov_eq']:7.3f} {row['eff_mode_eq']:8.3f} {row['top1_eq']:8.3f} "
              f"{row['pairwise_l2']:6.2f} {row['sat_frac']:5.2f} {row['max_abs']:7.2f}", flush=True)

    # Paired comparison w=0 -> w=3 (same starting noises): exact sign (McNemar) test
    h0, h3 = hits_by_w[ws[0]], hits_by_w[ws[2]]
    w2r = sum((not a) and b for a, b in zip(h0, h3))
    r2w = sum(a and (not b) for a, b in zip(h0, h3))
    p_sign = C.exact_sign_p(w2r, r2w)
    r0, r7 = rows[0], rows[-1]
    print(f"paired flips w=0 -> w=3 (same {n} seeds): wrong->right {w2r}, right->wrong {r2w}, net {w2r - r2w:+d} "
          f"({r0['k']}/{n} -> {rows[2]['k']}/{n}); exact sign test on the {w2r + r2w} discordant pairs: p={p_sign:.2e}")

    dc, de = delta["cov"], delta["eff_m"]
    print(f"diversity w={ws[0]:g} -> w={ws[-1]:g} at equal per-class n (min in-class {matched['m_per_class']}, "
          f"{matched['draws']} subsample draws): cov {r0['mode_cov_eq']:.3f} -> {r7['mode_cov_eq']:.3f}, "
          f"eff_m {r0['eff_mode_eq']:.3f} -> {r7['eff_mode_eq']:.3f}, top1 {r0['top1_eq']:.3f} -> {r7['top1_eq']:.3f}, "
          f"max|x| {r0['max_abs']:.2f} -> {r7['max_abs']:.2f}")

    def _verdict(d: dict) -> str:
        floor = f" (0 of {delta['perms']} null draws as large: the 1/{delta['perms'] + 1} floor)" if d["null_hits"] == 0 else ""
        return (f"delta {d['delta']:+.3f} (= {d['w1']:.3f} - {d['w0']:.3f}) p={d['p']:.4f}{floor} "
                f"({'significant' if d['significant'] else 'not significant'} at alpha={delta['alpha']:g})")

    print(f"paired sign-flip permutation test of the w={ws[-1]:g} - w={ws[0]:g} equal-n difference "
          f"({delta['perms']} permutations of the {n} shared seeds, each re-rarefied to the same per-class n, "
          f"{delta['draws']} draws): cov {_verdict(dc)}, eff_m {_verdict(de)}")
    div = {
        "matched_n_per_class": matched["m_per_class"],
        "matched_draws": matched["draws"],
        "arms": matched["arms"],
        "paired_delta": delta,
    }
    paired = {"w0_to_w3_wrong_to_right": w2r, "w0_to_w3_right_to_wrong": r2w,
              "net": w2r - r2w, "sign_p_value": round(p_sign, 6)}
    return rows, previews, paired, div


def main() -> int:
    C.configure_torch()
    cfg = C.load_config()
    ddpm = tg.load_ddpm()
    ldm = tg.load_latent_ddpm()
    clf, _ = C.load_or_train_classifier(cfg)

    ws = [float(v) for v in cfg["w_values"]]
    steps = int(cfg["ddim_steps"])
    n_per_class = int(cfg["sweep_per_class"])
    seed = int(cfg["sweep_seed"])

    pix_rows, pix_prev, pix_paired, pix_div = _run_sweep("pixel DDPM", ddpm, clf, ws, steps, n_per_class, seed)
    ldm_rows, ldm_prev, ldm_paired, ldm_div = _run_sweep("latent DDPM", ldm, clf, ws, steps, n_per_class, seed)

    C.save_json("s04_cfg_tradeoff.json", {
        "w_values": ws,
        "ddim_steps": steps,
        "n_per_class": n_per_class,
        "n_total": n_per_class * len(tg.CLASSES),
        "seed": seed,
        "pixel": {"rows": pix_rows, "paired": pix_paired, "diversity": pix_div, "previews": pix_prev},
        "latent": {"rows": ldm_rows, "paired": ldm_paired, "diversity": ldm_div, "previews": ldm_prev},
    })
    print("\n[ok] saved work/s04_cfg_tradeoff.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
