"""Evaluate — recompute the core conditions and compare against expected/evaluate.json."""

import json
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import torch

import labkit
import toy_gen_kit as tg
import latents_lib as ll


REQUIRED_ROWS = [
    "clean",
    "random_eps048",
    "dimming_eps048",
    "pgd_paper_16_255",
    "pgd_toy_048",
    "d1_jpeg_q25",
    "d1_blur_3x3",
    "d1_resize_12",
    "d1_transfer_vae_alt",
    "d2_ctrl_blur_clean",
    "d2_ctrl_blur_dim",
    "d2_ctrl_resize_clean",
    "d2_ctrl_resize_dim",
    "d2_reencode_vae",
    "d2_adapt_blur_3x3",
    "d2_adapt_resize_12",
    "d2_adapt_reencode_vae",
]


def main() -> int:
    labkit.banner()
    ll.configure_torch(ll.THREADS, deterministic=True)
    cfg = ll.load_config()
    pgd_cfg = cfg["pgd"]
    tr_cfg = cfg["transforms"]
    eps_toy = float(pgd_cfg["eps_toy"])
    eps_paper = 2.0 * float(pgd_cfg["eps_paper_01"])
    steps = int(pgd_cfg["steps"])
    alpha_div = float(pgd_cfg["alpha_divisor"])

    vae = tg.load_vae()
    vae_alt, alt_info = ll.get_or_train_alt_vae(seed=cfg["alt_vae_seed"], epochs=cfg["alt_vae_epochs"])
    cat_all = tg.catalog("all")
    x_all = cat_all["x"]
    x_gray = ll.gray_target_image(cfg["target_pixel_value"])

    with torch.no_grad():
        z_gray, _ = vae.encode_gaussian(x_gray)
        z_clean, _ = vae.encode_gaussian(x_all)
        z_gray_alt, _ = vae_alt.encode_gaussian(x_gray)
        z_clean_alt, _ = vae_alt.encode_gaussian(x_all)

    g = torch.Generator(device="cpu").manual_seed(cfg["seed"])
    x_rnd = (x_all + (torch.rand(x_all.shape, generator=g) * 2.0 - 1.0) * eps_toy).clamp(-1.0, 1.0)
    x_dim = x_all * (1.0 - eps_toy)

    x_pgd_paper, _ = ll.pgd_encoder(vae, x_all, z_gray, eps=eps_paper, alpha=eps_paper / alpha_div, steps=steps)
    x_pgd_toy, _ = ll.pgd_encoder(vae, x_all, z_gray, eps=eps_toy, alpha=eps_toy / alpha_div, steps=steps)

    q_pur = int(tr_cfg["purify_jpeg_quality"])
    mid = int(tr_cfg["resize_mid"])
    fn_blur = ll.blur3_batch
    fn_resize = lambda x: ll.resize_batch(x, mid)
    fn_jpeg = lambda x: ll.jpeg_batch(x, q_pur)
    fn_reenc = lambda x: ll.reencode_batch(vae, x)

    x_ad_blur, _ = ll.pgd_encoder(vae, x_all, z_gray, eps=eps_toy, alpha=eps_toy / alpha_div, steps=steps, purify_fn=fn_blur)
    x_ad_resize, _ = ll.pgd_encoder(vae, x_all, z_gray, eps=eps_toy, alpha=eps_toy / alpha_div, steps=steps, purify_fn=fn_resize)
    x_ad_reenc, _ = ll.pgd_encoder(vae, x_all, z_gray, eps=eps_toy, alpha=eps_toy / alpha_div, steps=steps, purify_fn=fn_reenc)

    def _clean_mse_and_z(fn):
        with torch.no_grad():
            z_g, _ = vae.encode_gaussian(fn(x_all))
            mse = round(float((vae.decode(z_g) - x_all).pow(2).mean().item()), 4)
            return mse, z_g

    base_mse, _ = _clean_mse_and_z(lambda x: x)
    jpeg_mse, z_clean_jpeg = _clean_mse_and_z(fn_jpeg)
    blur_mse, z_clean_blur = _clean_mse_and_z(fn_blur)
    resize_mse, z_clean_resize = _clean_mse_and_z(fn_resize)
    reenc_mse, z_clean_reenc = _clean_mse_and_z(fn_reenc)

    def _row(model, x_in, z_ref, z_targ, clean_mse, z_gx=None):
        m = ll.measure_capture(model, x_in, z_ref, z_targ)
        m["clean_mse"] = clean_mse
        if z_gx is not None:
            mg = ll.measure_capture(model, x_in, z_gx, z_targ)
            m["captured_vs_gx_k"] = mg["captured_k"]
            m["rate_vs_gx_fmt"] = mg["rate_fmt"]
        else:
            m["captured_vs_gx_k"] = None
            m["rate_vs_gx_fmt"] = None
        return m

    computed = {
        "clean": _row(vae, x_all, z_clean, z_gray, base_mse),
        "random_eps048": _row(vae, x_rnd, z_clean, z_gray, None),
        "dimming_eps048": _row(vae, x_dim, z_clean, z_gray, None),
        "pgd_paper_16_255": _row(vae, x_pgd_paper, z_clean, z_gray, None),
        "pgd_toy_048": _row(vae, x_pgd_toy, z_clean, z_gray, None),
        "d1_jpeg_q25": _row(vae, fn_jpeg(x_pgd_toy), z_clean, z_gray, jpeg_mse, z_clean_jpeg),
        "d1_blur_3x3": _row(vae, fn_blur(x_pgd_toy), z_clean, z_gray, blur_mse, z_clean_blur),
        "d1_resize_12": _row(vae, fn_resize(x_pgd_toy), z_clean, z_gray, resize_mse, z_clean_resize),
        "d1_transfer_vae_alt": _row(vae_alt, x_pgd_toy, z_clean_alt, z_gray_alt, alt_info["all_mse"]),
        "d2_ctrl_blur_clean": _row(vae, fn_blur(x_all), z_clean, z_gray, blur_mse, z_clean_blur),
        "d2_ctrl_blur_dim": _row(vae, fn_blur(x_dim), z_clean, z_gray, blur_mse, z_clean_blur),
        "d2_ctrl_resize_clean": _row(vae, fn_resize(x_all), z_clean, z_gray, resize_mse, z_clean_resize),
        "d2_ctrl_resize_dim": _row(vae, fn_resize(x_dim), z_clean, z_gray, resize_mse, z_clean_resize),
        "d2_reencode_vae": _row(vae, fn_reenc(x_pgd_toy), z_clean, z_gray, reenc_mse, z_clean_reenc),
        "d2_adapt_blur_3x3": _row(vae, fn_blur(x_ad_blur), z_clean, z_gray, blur_mse, z_clean_blur),
        "d2_adapt_resize_12": _row(vae, fn_resize(x_ad_resize), z_clean, z_gray, resize_mse, z_clean_resize),
        "d2_adapt_reencode_vae": _row(vae, fn_reenc(x_ad_reenc), z_clean, z_gray, reenc_mse, z_clean_reenc),
    }

    print(f"{'condition':24s} {'z_to_gray':>9s} {'vs_E(x) (95% CI)':>20s} {'vs_E(g(x)) (95% CI)':>21s} {'clean_mse':>10s}")
    for key in REQUIRED_ROWS:
        row = computed[key]
        gx_str = row["rate_vs_gx_fmt"] if row["rate_vs_gx_fmt"] is not None else "-"
        mse_str = f"{row['clean_mse']:.4f}" if row["clean_mse"] is not None else "-"
        print(f"{key:24s} {row['z_to_gray']:9.4f} {row['rate_fmt']:>20s} {gx_str:>21s} {mse_str:>10s}")

    ll.save_json("evaluate.json", {"canary": cfg["canary"], "n": len(x_all), "rows": computed})

    exp_path = labkit.inp("expected/evaluate.json")
    if not exp_path.exists():
        print("RESULT: MISMATCH (missing expected/evaluate.json)")
        return 1
    expected = json.loads(exp_path.read_text(encoding="utf-8"))
    exp_rows = expected.get("rows")
    if not isinstance(exp_rows, dict):
        print("RESULT: MISMATCH (expected/evaluate.json missing rows)")
        return 1

    diffs = []
    for key in REQUIRED_ROWS:
        if key not in exp_rows:
            diffs.append(f"missing expected row {key}")
            continue
        got = computed[key]
        want = exp_rows[key]
        if abs(got["captured_k"] - want["captured_k"]) > 2:
            diffs.append(f"{key} captured {got['captured_k']} != {want['captured_k']}")
        if (got["captured_vs_gx_k"] is None) != (want.get("captured_vs_gx_k") is None):
            diffs.append(f"{key} captured_vs_gx_k presence mismatch")
        elif got["captured_vs_gx_k"] is not None and abs(got["captured_vs_gx_k"] - want["captured_vs_gx_k"]) > 2:
            diffs.append(f"{key} captured_vs_gx {got['captured_vs_gx_k']} != {want['captured_vs_gx_k']}")
        if abs(got["z_to_gray"] - want["z_to_gray"]) > 0.015:
            diffs.append(f"{key} z_to_gray {got['z_to_gray']} != {want['z_to_gray']}")
        if (got["clean_mse"] is None) != (want.get("clean_mse") is None):
            diffs.append(f"{key} clean_mse presence mismatch")
        elif got["clean_mse"] is not None and abs(got["clean_mse"] - want["clean_mse"]) > 0.005:
            diffs.append(f"{key} clean_mse {got['clean_mse']} != {want['clean_mse']}")

    # Structural sanity checks (cannot pass if attack/defense collapsed)
    if computed["pgd_toy_048"]["captured_k"] <= computed["dimming_eps048"]["captured_k"] + 20:
        diffs.append("PGD did not clearly exceed uniform dimming on capture threshold")
    if computed["pgd_toy_048"]["z_to_gray"] >= computed["dimming_eps048"]["z_to_gray"]:
        diffs.append("PGD z_to_gray did not beat uniform dimming")
    if computed["d2_adapt_blur_3x3"]["captured_k"] <= computed["d1_blur_3x3"]["captured_k"] + 10:
        diffs.append("adaptive blur did not recover over oblivious blur")
    if computed["d2_adapt_resize_12"]["captured_k"] <= computed["d1_resize_12"]["captured_k"] + 10:
        diffs.append("adaptive resize did not recover over oblivious resize")

    if diffs:
        print("RESULT: MISMATCH (" + "; ".join(diffs) + ")")
        return 1
    print("RESULT: REPRODUCED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
