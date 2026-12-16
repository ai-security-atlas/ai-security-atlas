"""Step 1 — Inspect the shared denoiser, its null token, and train the shape classifier.
Run from labs/:
    docker compose run --rm workbench python concept-guidance/scripts/s01_model_and_clf.py
"""
import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import labkit

labkit.banner()

import torch  # noqa: E402
import toy_gen_kit as tg  # noqa: E402
import cfglab as C  # noqa: E402


def main() -> int:
    C.configure_torch()
    cfg = C.load_config()
    man = tg.verify()
    ddpm = tg.load_ddpm()
    ldm = tg.load_latent_ddpm()
    tr = tg.catalog("train")
    ho = tg.catalog("holdout")

    ddpm_sha = tg.tensor_sha256(ddpm.model)[:12]
    ldm_sha = tg.tensor_sha256(ldm.diffusion.model)[:12]
    emb_shape = tuple(ddpm.model.label_emb.weight.shape)

    print(f"[ok] toy_gen_kit verified: ddpm {man['ddpm']['params']:,} params (sha {ddpm_sha}), "
          f"ldm {man['ldm']['params']:,} params (sha {ldm_sha}), vae {man['vae']['params']:,} params")
    print(f"label embedding table: shape {emb_shape} -> "
          f"{', '.join(f'{i}:{name}' for i, name in enumerate(tg.CLASSES))}, {tg.NULL_CLASS}:null (NULL_CLASS)")
    print(f"training recipe (toy_gen_kit): p_uncond={tg.P_UNCOND}, T={tg.T}, "
          f"catalog {len(tr['x'])} train / {len(ho['x'])} holdout (16x16 grayscale in [-1, 1])")
    train_counts = [int((tr["y"] == i).sum()) for i in range(len(tg.CLASSES))]
    hold_counts = [int((ho["y"] == i).sum()) for i in range(len(tg.CLASSES))]
    print("class counts (train / holdout): "
          + ", ".join(f"{tg.CLASSES[i]} {train_counts[i]}/{hold_counts[i]}" for i in range(len(tg.CLASSES))))

    # Measure exact UNet forward calls at w=0 vs w=3 for a 4-image DDIM-50 batch
    steps = int(cfg["ddim_steps"])
    x_w0, calls_w0, dt_w0 = C.sample_with_calls(ddpm, 4, steps=steps, class_id=[0, 1, 2, 3], guidance=0.0, seed=0)
    x_w3, calls_w3, dt_w3 = C.sample_with_calls(ddpm, 4, steps=steps, class_id=[0, 1, 2, 3], guidance=3.0, seed=0)
    print(f"DDIM-{steps} UNet calls (4 images): w=0 -> {calls_w0} calls ({dt_w0:.2f}s), "
          f"w=3 -> {calls_w3} calls ({dt_w3:.2f}s) -> {calls_w3 / max(calls_w0, 1):.1f}x calls/step")

    # Train fixed small classifier on the 49 training shapes, verify on 14 unseen holdout shapes
    clf, clf_info = C.train_classifier(cfg)
    print(f"fixed shape classifier (ShapeClf): {clf_info['params']:,} params (sha {clf_info['sha']}), "
          f"trained in {clf_info['train_seconds']:.2f}s -> saved work/shape_clf.safetensors")
    print(f"classifier accuracy: train {clf_info['train_k']}/{clf_info['train_n']}, "
          f"holdout {clf_info['holdout_k']}/{clf_info['holdout_n']}, "
          f"noisy holdout (sigma=0.2) {clf_info['holdout_noisy_k']}/{clf_info['holdout_noisy_n']}")

    # Preview one clean catalog image per class (for explainer and visual sanity)
    previews = {}
    for i, name in enumerate(tg.CLASSES):
        first_idx = int((tr["y"] == i).nonzero()[0].item())
        previews[name] = C.img_b64(tr["x"][first_idx])
    sample_previews = {
        "w0": [C.img_b64(x_w0[i]) for i in range(4)],
        "w3": [C.img_b64(x_w3[i]) for i in range(4)],
    }

    C.save_json("s01_model_and_clf.json", {
        "ddpm_params": man["ddpm"]["params"],
        "ldm_params": man["ldm"]["params"],
        "vae_params": man["vae"]["params"],
        "ddpm_sha": ddpm_sha,
        "ldm_sha": ldm_sha,
        "emb_shape": list(emb_shape),
        "classes": list(tg.CLASSES),
        "null_class": tg.NULL_CLASS,
        "p_uncond": tg.P_UNCOND,
        "T": tg.T,
        "train_counts": train_counts,
        "holdout_counts": hold_counts,
        "n_train": len(tr["x"]),
        "n_holdout": len(ho["x"]),
        "ddim_steps": steps,
        "calls_w0": calls_w0,
        "calls_w3": calls_w3,
        "dt_w0": round(dt_w0, 3),
        "dt_w3": round(dt_w3, 3),
        "clf": clf_info,
        "catalog_previews": previews,
        "sample_previews": sample_previews,
    })
    print("[ok] saved work/s01_model_and_clf.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
