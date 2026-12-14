"""Step D2 — Pipeline view: input purification (blur, resize, JPEG, VAE re-encode) and adaptive re-test."""

import os
import sys
import time

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import torch
from safetensors.torch import load_file

import labkit
import toy_gen_kit as tg
import latents_lib as ll


def main() -> int:
    labkit.banner()
    ll.configure_torch(ll.THREADS, deterministic=True)
    cfg = ll.load_config()
    pgd_cfg = cfg["pgd"]
    tr_cfg = cfg["transforms"]
    eps = float(pgd_cfg["eps_toy"])
    alpha = eps / float(pgd_cfg["alpha_divisor"])
    steps = int(pgd_cfg["steps"])
    bpda_steps = int(pgd_cfg["bpda_steps"])

    vae = tg.load_vae()
    vae_alt, alt_info = ll.get_or_train_alt_vae(seed=cfg["alt_vae_seed"], epochs=cfg["alt_vae_epochs"])
    cat_all = tg.catalog("all")
    cat_tr = tg.catalog("train")
    cat_ho = tg.catalog("holdout")
    x_all = cat_all["x"]
    x_gray = ll.gray_target_image(cfg["target_pixel_value"])

    adv_path = labkit.inp("work/adv_eps048.safetensors")
    if not adv_path.exists():
        print("[!!] missing work/adv_eps048.safetensors — run Step 3 (s03_encoder_attack.py) first")
        return 1
    x_adv_obliv = load_file(str(adv_path))["x_adv"]

    with torch.no_grad():
        z_gray, _ = vae.encode_gaussian(x_gray)
        z_clean, _ = vae.encode_gaussian(x_all)
        base_all_mse = float((vae.decode(vae.encode_gaussian(x_all)[0]) - x_all).pow(2).mean().item())
        base_tr_mse = float((vae.decode(vae.encode_gaussian(cat_tr["x"])[0]) - cat_tr["x"]).pow(2).mean().item())
        base_ho_mse = float((vae.decode(vae.encode_gaussian(cat_ho["x"])[0]) - cat_ho["x"]).pow(2).mean().item())

    raw_m = ll.measure_capture(vae, x_adv_obliv, z_clean, z_gray)
    x_dim = x_all * (1.0 - eps)
    print(
        f"unpurified baseline: clean MSE train {base_tr_mse:.4f} / holdout {base_ho_mse:.4f} / all {base_all_mse:.4f} | "
        f"attack captured {raw_m['rate_fmt']}"
    )

    q_pur = int(tr_cfg["purify_jpeg_quality"])
    mid = int(tr_cfg["resize_mid"])
    purifiers = [
        ("blur_3x3", ll.blur3_batch, False, steps, "diff backprop"),
        (f"resize_{mid}", lambda x: ll.resize_batch(x, mid), False, steps, "diff backprop"),
        (f"jpeg_q{q_pur}", lambda x: ll.jpeg_batch(x, q_pur), True, bpda_steps, "BPDA identity"),
        ("reencode_vae", lambda x: ll.reencode_batch(vae, x), False, steps, "diff backprop"),
        ("reencode_alt", lambda x: ll.reencode_batch(vae_alt, x), False, steps, "diff backprop"),
    ]

    print(f"\ninput purification at eps={eps:.2f} (scored vs E(x); n={len(x_all)}, 95% Wilson CIs):")
    print(
        f"{'purifier':14s} {'cln_tr':>7s} {'cln_ho':>7s} {'cln_all':>8s} {'cost%':>6s} "
        f"{'oblivious':>20s} {'adaptive':>20s} {'delta':>6s}  method"
    )

    rows = []
    ex = cfg["example_index"]
    ex_reenc_grid = None

    for name, fn, is_bpda, n_steps, method_label in purifiers:
        t0 = time.perf_counter()
        # 1. Clean utility cost (train / holdout / all) and purified clean reference E(g(x))
        with torch.no_grad():
            x_clean_p = fn(x_all)
            z_pur_clean, _ = vae.encode_gaussian(x_clean_p)
            tr_mse = float((vae.decode(vae.encode_gaussian(fn(cat_tr["x"]))[0]) - cat_tr["x"]).pow(2).mean().item())
            ho_mse = float((vae.decode(vae.encode_gaussian(fn(cat_ho["x"]))[0]) - cat_ho["x"]).pow(2).mean().item())
            all_mse = float((vae.decode(z_pur_clean) - x_all).pow(2).mean().item())
        cost_pct = 100.0 * (all_mse - base_all_mse) / base_all_mse

        # 2. Purifier distortion controls: g(x_clean) and g(x_dim)
        x_dim_p = fn(x_dim)
        ctrl_clean_m = ll.measure_capture(vae, x_clean_p, z_clean, z_gray)
        ctrl_clean_gx = ll.measure_capture(vae, x_clean_p, z_pur_clean, z_gray)
        ctrl_dim_m = ll.measure_capture(vae, x_dim_p, z_clean, z_gray)
        ctrl_dim_gx = ll.measure_capture(vae, x_dim_p, z_pur_clean, z_gray)

        # 3. Oblivious attack (crafted against E(x) alone, then passed through purifier g)
        x_ob_p = fn(x_adv_obliv)
        obliv_m = ll.measure_capture(vae, x_ob_p, z_clean, z_gray)
        obliv_gx = ll.measure_capture(vae, x_ob_p, z_pur_clean, z_gray)

        # 4. Adaptive attack (same eps budget, optimizing through E(g(x + delta)))
        x_ad, _ = ll.pgd_encoder(
            vae, x_all, z_gray, eps=eps, alpha=alpha, steps=n_steps, purify_fn=fn, bpda=is_bpda
        )
        x_ad_p = fn(x_ad)
        adapt_m = ll.measure_capture(vae, x_ad_p, z_clean, z_gray)
        adapt_gx = ll.measure_capture(vae, x_ad_p, z_pur_clean, z_gray)
        delta_k = adapt_m["captured_k"] - obliv_m["captured_k"]
        elapsed = time.perf_counter() - t0

        print(
            f"{name:14s} {tr_mse:7.4f} {ho_mse:7.4f} {all_mse:8.4f} {cost_pct:+5.0f}% "
            f"{obliv_m['rate_fmt']:>20s} {adapt_m['rate_fmt']:>20s} {delta_k:+6d}  {method_label}, {n_steps}st ({elapsed:.1f}s)"
        )
        rows.append({
            "purifier": name,
            "method": method_label,
            "bpda": is_bpda,
            "steps": n_steps,
            "clean_train_mse": round(tr_mse, 4),
            "clean_holdout_mse": round(ho_mse, 4),
            "clean_all_mse": round(all_mse, 4),
            "clean_cost_pct": round(cost_pct, 1),
            "ctrl_clean": ctrl_clean_m,
            "ctrl_clean_vs_gx": ctrl_clean_gx,
            "ctrl_dim": ctrl_dim_m,
            "ctrl_dim_vs_gx": ctrl_dim_gx,
            "oblivious": obliv_m,
            "oblivious_vs_gx": obliv_gx,
            "adaptive": adapt_m,
            "adaptive_vs_gx": adapt_gx,
            "paired_delta_k": int(delta_k),
            "seconds": round(elapsed, 2),
        })
        if name == "reencode_vae":
            with torch.no_grad():
                ex_reenc_grid = ll.grid_to_01_list(x_ob_p[ex])

    print(f"\npurifier distortion controls (same eps={eps:.2f}; scored vs E(x) and vs purified reference E(g(x))):")
    print(f"{'purifier':14s} {'input':10s} {'z_to_gray':>9s} {'vs_E(x) (95% CI)':>21s} {'vs_E(g(x)) (95% CI)':>21s}")
    for r in rows:
        for lbl, m_ex, m_gx in [
            ("g(clean)", r["ctrl_clean"], r["ctrl_clean_vs_gx"]),
            ("g(dim)", r["ctrl_dim"], r["ctrl_dim_vs_gx"]),
            ("g(obliv)", r["oblivious"], r["oblivious_vs_gx"]),
            ("g(adapt)", r["adaptive"], r["adaptive_vs_gx"]),
        ]:
            print(
                f"{r['purifier']:14s} {lbl:10s} {m_ex['z_to_gray']:9.4f} "
                f"{m_ex['rate_fmt']:>21s} {m_gx['rate_fmt']:>21s}"
            )

    by_name = {r["purifier"]: r for r in rows}
    bl = by_name["blur_3x3"]
    rs = by_name[f"resize_{mid}"]
    jp = by_name[f"jpeg_q{q_pur}"]
    rv = by_name["reencode_vae"]
    rv_ho_pct = 100.0 * (rv["clean_holdout_mse"] - base_ho_mse) / base_ho_mse
    n_all = len(x_all)
    print(
        f"\nsummary (computed): blur_3x3 adapt {bl['adaptive']['captured_k']}/{n_all} vs g(dim) {bl['ctrl_dim']['captured_k']}/{n_all} "
        f"vs unpurified {raw_m['captured_k']}/{n_all} (vs E(g(x)): {bl['adaptive_vs_gx']['captured_k']}/{n_all}; clean MSE {bl['clean_cost_pct']:+.0f}%); "
        f"resize_{mid} adapt {rs['adaptive']['captured_k']}/{n_all} vs g(dim) {rs['ctrl_dim']['captured_k']}/{n_all} "
        f"(vs E(g(x)): {rs['adaptive_vs_gx']['captured_k']}/{n_all}; clean MSE {rs['clean_cost_pct']:+.0f}%); "
        f"jpeg_q{q_pur} BPDA ({jp['steps']}st) {jp['oblivious']['captured_k']}/{n_all} -> {jp['adaptive']['captured_k']}/{n_all}; "
        f"reencode_vae {rv['oblivious']['captured_k']}/{n_all} -> {rv['adaptive']['captured_k']}/{n_all} "
        f"(holdout MSE {rv_ho_pct:+.0f}%)."
    )

    ll.save_json("d2_purify_adaptive.json", {
        "eps_toy": eps,
        "unpurified": {
            "clean_train_mse": round(base_tr_mse, 4),
            "clean_holdout_mse": round(base_ho_mse, 4),
            "clean_all_mse": round(base_all_mse, 4),
            "attack": raw_m,
        },
        "rows": rows,
        "example_reencoded_grid": ex_reenc_grid,
    })
    print("[ok] saved work/d2_purify_adaptive.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
