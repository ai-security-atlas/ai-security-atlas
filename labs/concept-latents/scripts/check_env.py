"""Setup 3 — verify packages, toy_gen_kit checkpoints, assets and work dir."""

import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np
import PIL
import safetensors
import torch

import labkit
import toy_gen_kit as tg
import latents_lib as ll


def main() -> int:
    labkit.banner()
    print(f"[ok] torch {torch.__version__} numpy {np.__version__} pillow {PIL.__version__} safetensors {safetensors.__version__}")

    man = tg.verify()
    names = ", ".join(f"{k}:{man[k]['sha256'][:12]}" for k in ("vae", "ldm", "ddpm"))
    print(f"[ok] toy-gen-kit checkpoints sha256 match ({names})")

    cat_all = tg.catalog("all")
    cat_tr = tg.catalog("train")
    cat_ho = tg.catalog("holdout")
    print(f"[ok] catalog shapes: {len(cat_tr['x'])} train / {len(cat_ho['x'])} holdout / {len(cat_all['x'])} total (1x16x16 in [-1, 1])")

    cfg = ll.load_config()
    print(f"[ok] config loaded: canary {cfg['canary']} · toy eps {cfg['pgd']['eps_toy']:.2f} · paper eps {cfg['pgd']['eps_paper_label']}")

    w = labkit.work()
    probe = w / ".write-check"
    probe.write_text("ok\n", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
    print("[skip] model backend: this lab needs none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
