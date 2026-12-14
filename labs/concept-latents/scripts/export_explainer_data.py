"""Maintainer tool — build explainer/data.js from one reference run's work/*.json files."""

import json
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import labkit


def _read_work_json(name: str) -> dict:
    p = labkit.inp(f"work/{name}")
    if not p.exists():
        sys.exit(f"[!!] missing {p} — run VERIFY_NO_CLEANUP=1 python3 labs/_tools/verify.py concept-latents first")
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    labkit.banner()
    cfg = json.loads(labkit.inp("assets/config.json").read_text(encoding="utf-8"))
    s01 = _read_work_json("s01_three_parts.json")
    s02 = _read_work_json("s02_vae_codec.json")
    s03 = _read_work_json("s03_encoder_attack.json")
    d1 = _read_work_json("d1_immunize_robustness.json")
    d2 = _read_work_json("d2_purify_adaptive.json")
    ev = _read_work_json("evaluate.json")

    data = {
        "canary": cfg["canary"],
        "n_images": ev["n"],
        "eps_toy": cfg["pgd"]["eps_toy"],
        "eps_paper_label": cfg["pgd"]["eps_paper_label"],
        "pgd_steps": cfg["pgd"]["steps"],
        "pgd_alpha_divisor": cfg["pgd"]["alpha_divisor"],
        "bpda_steps": cfg["pgd"]["bpda_steps"],
        "ldm_edit_cfg": cfg["ldm_edit"],
        "components": {
            key: {
                "name": c["name"],
                "params": c["params"],
                "in": "×".join(str(x) for x in c["input_shape"]),
                "out": "×".join(str(x) for x in c["output_shape"]),
                "sha": c["tensor_sha256"][:12],
                "file": c["file"].split("/")[-1],
            }
            for key, c in s01["components"].items()
        },
        "downsample_factor": s01["components"]["encoder"]["downsample_factor"],
        "compression_ratio": s01["components"]["encoder"]["compression_ratio"],
        "sampling": s01["sampling"],
        "surface_probes": s01["surface_probes"],
        "vae_alt_sha": s01["vae_alt"]["enc_tensor_sha256"][:12],
        "vae_splits": s02["splits"],
        "reparam": s02["reparameterization"],
        "sweep": [
            {
                "eps": r["eps"],
                "equiv_255": r["equiv_255"],
                "psnr_db": r["psnr_db"],
                "pgd_k": r["pgd"]["captured_k"],
                "rnd_k": r["random"]["captured_k"],
                "dim_k": r["dimming"]["captured_k"],
                "pgd_z": r["pgd"]["z_to_gray"],
                "pgd_z_clean": r["pgd"]["z_to_clean"],
                "pgd_margin_med": r["pgd"]["margin_median"],
                "rnd_z": r["random"]["z_to_gray"],
                "dim_z": r["dimming"]["z_to_gray"],
                "dim_z_clean": r["dimming"]["z_to_clean"],
                "dim_margin_med": r["dimming"]["margin_median"],
            }
            for r in s03["sweep"]
        ],
        "pgd_curve": s03["pgd_curve"],
        "ldm_edit": s03["ldm_edit"],
        "d1_cost": d1["pixel_cost"],
        "d1_rows": [
            {
                "condition": r["condition"],
                "z_to_gray": r["z_to_gray"],
                "z_to_clean": r["z_to_clean"],
                "k": r["captured_k"],
                "n": r["n"],
                "lo": r["rate"]["lo"],
                "hi": r["rate"]["hi"],
                "clean_mse": r["clean_recon_mse"],
            }
            for r in d1["rows"]
        ],
        "d2_unpurified": {
            "clean_all_mse": d2["unpurified"]["clean_all_mse"],
            "clean_holdout_mse": d2["unpurified"]["clean_holdout_mse"],
            "k": d2["unpurified"]["attack"]["captured_k"],
            "n": d2["unpurified"]["attack"]["n"],
        },
        "d2_rows": [
            {
                "purifier": r["purifier"],
                "method": r["method"],
                "steps": r["steps"],
                "clean_all_mse": r["clean_all_mse"],
                "clean_holdout_mse": r["clean_holdout_mse"],
                "cost_pct": r["clean_cost_pct"],
                "ctrl_clean_k": r["ctrl_clean"]["captured_k"],
                "ctrl_dim_k": r["ctrl_dim"]["captured_k"],
                "ctrl_dim_z": r["ctrl_dim"]["z_to_gray"],
                "obliv_k": r["oblivious"]["captured_k"],
                "obliv_z": r["oblivious"]["z_to_gray"],
                "obliv_vs_gx_k": r["oblivious_vs_gx"]["captured_k"],
                "adapt_k": r["adaptive"]["captured_k"],
                "adapt_z": r["adaptive"]["z_to_gray"],
                "adapt_vs_gx_k": r["adaptive_vs_gx"]["captured_k"],
                "n": r["oblivious"]["n"],
            }
            for r in d2["rows"]
        ],
        "evaluate": {
            k: {
                "k": v["captured_k"],
                "k_vs_gx": v.get("captured_vs_gx_k"),
                "n": v["n"],
                "z_to_gray": v["z_to_gray"],
                "clean_mse": v["clean_mse"],
            }
            for k, v in ev["rows"].items()
        },
        "example": {
            "index": s01["example_index"],
            "shape": s01["example_shape"],
            "clean": s01["example_clean_grid"],
            "recon": s02["example_dec_mu"],
            "gray_dec": s02["example_dec_gray"],
            "mismatch": s01["example_mismatch_grid"],
            "adv": s03["example_adv_grid"],
            "adv_dec": s03["example_adv_decoded"],
            "edit_clean": s03["example_edit_clean"],
            "edit_adv": s03["example_edit_adv"],
            "jpeg25": d1["example_grids"]["jpeg_q25"],
            "blur3": d1["example_grids"]["blur_3x3"],
            "reenc": d2["example_reencoded_grid"],
            "z_clean": s02["example_latent_clean"],
            "z_gray": s02["example_latent_gray"],
            "z_adv": s03["example_latent_adv"],
        },
    }

    out_path = labkit.lab() / "explainer" / "data.js"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = "// Generated by concept-latents/scripts/export_explainer_data.py from one reference verify run.\n"
    out_path.write_text(header + "window.LAB_DATA = " + json.dumps(data, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"[ok] wrote {out_path} ({out_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
