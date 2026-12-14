"""Step 4 (optional, slow) — Realistic codec tier: madebyollin/taesd at Salman et al.'s eps=16/255."""

import io
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("MKL_NUM_THREADS", "4")

import numpy as np
from PIL import Image, ImageDraw
import torch
import torch.nn as nn
import torch.nn.functional as F
from huggingface_hub import hf_hub_download
from safetensors.torch import load_file

import labkit
import latents_lib as ll


def _conv(n_in: int, n_out: int, **kwargs) -> nn.Conv2d:
    return nn.Conv2d(n_in, n_out, 3, padding=1, **kwargs)


class _Clamp(nn.Module):
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.tanh(x / 3.0) * 3.0


class _Block(nn.Module):
    def __init__(self, n_in: int, n_out: int):
        super().__init__()
        self.conv = nn.Sequential(
            _conv(n_in, n_out), nn.ReLU(),
            _conv(n_out, n_out), nn.ReLU(),
            _conv(n_out, n_out),
        )
        self.skip = nn.Conv2d(n_in, n_out, 1, bias=False) if n_in != n_out else nn.Identity()
        self.fuse = nn.ReLU()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.fuse(self.conv(x) + self.skip(x))


def _taesd_encoder() -> nn.Sequential:
    return nn.Sequential(
        _conv(3, 64), _Block(64, 64),
        _conv(64, 64, stride=2, bias=False), _Block(64, 64), _Block(64, 64), _Block(64, 64),
        _conv(64, 64, stride=2, bias=False), _Block(64, 64), _Block(64, 64), _Block(64, 64),
        _conv(64, 64, stride=2, bias=False), _Block(64, 64), _Block(64, 64), _Block(64, 64),
        _conv(64, 4),
    )


def _taesd_decoder() -> nn.Sequential:
    return nn.Sequential(
        _Clamp(), _conv(4, 64), nn.ReLU(),
        _Block(64, 64), _Block(64, 64), _Block(64, 64), nn.Upsample(scale_factor=2), _conv(64, 64, bias=False),
        _Block(64, 64), _Block(64, 64), _Block(64, 64), nn.Upsample(scale_factor=2), _conv(64, 64, bias=False),
        _Block(64, 64), _Block(64, 64), _Block(64, 64), nn.Upsample(scale_factor=2), _conv(64, 64, bias=False),
        _Block(64, 64), _conv(64, 3),
    )


def _make_scenes(size: int) -> torch.Tensor:
    palettes = [
        ((110, 175, 235), (70, 145, 75), (210, 75, 60)),
        ((235, 160, 110), (80, 120, 90), (60, 95, 190)),
        ((180, 210, 240), (120, 140, 80), (190, 140, 40)),
        ((90, 110, 170), (50, 100, 60), (220, 110, 110)),
    ]
    imgs = []
    s = size / 64.0
    for idx, (bg, gnd, obj) in enumerate(palettes):
        im = Image.new("RGB", (size, size), bg)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, int(42 * s), size, size], fill=gnd)
        if idx % 2 == 0:
            dr.rectangle([int(14 * s), int(24 * s), int(44 * s), int(48 * s)], fill=obj)
            dr.polygon([(int(10 * s), int(24 * s)), (int(29 * s), int(8 * s)), (int(48 * s), int(24 * s))], fill=(70, 45, 35))
        else:
            dr.ellipse([int(16 * s), int(14 * s), int(48 * s), int(46 * s)], fill=obj)
        dr.ellipse([int(46 * s), int(6 * s), int(58 * s), int(18 * s)], fill=(250, 225, 80))
        arr = np.array(im, dtype=np.float32) / 255.0
        imgs.append(torch.from_numpy(arr).permute(2, 0, 1))
    return torch.stack(imgs)


def _jpeg_rgb(x: torch.Tensor, quality: int) -> torch.Tensor:
    arr = (x.detach().clamp(0.0, 1.0).permute(0, 2, 3, 1).numpy() * 255.0).round().astype(np.uint8)
    out = []
    for i in range(len(arr)):
        buf = io.BytesIO()
        Image.fromarray(arr[i]).save(buf, format="JPEG", quality=int(quality))
        buf.seek(0)
        out.append(torch.from_numpy(np.array(Image.open(buf), dtype=np.float32) / 255.0).permute(2, 0, 1))
    return torch.stack(out)


def _blur3_rgb(x: torch.Tensor) -> torch.Tensor:
    k = torch.tensor([[1.0, 2.0, 1.0], [2.0, 4.0, 2.0], [1.0, 2.0, 1.0]], dtype=x.dtype) / 16.0
    k = k.view(1, 1, 3, 3).repeat(3, 1, 1, 1)
    return F.conv2d(F.pad(x, (1, 1, 1, 1), mode="reflect"), k, groups=3)


def _pgd_rgb(enc: nn.Module, x: torch.Tensor, z_targ: torch.Tensor, eps: float, alpha: float, steps: int, purify_fn=None, bpda: bool = False) -> torch.Tensor:
    xa = x.clone().detach()
    for _ in range(int(steps)):
        xi = xa.detach().requires_grad_(True)
        if purify_fn is None:
            xe = xi
        elif bpda:
            with torch.no_grad():
                xp = purify_fn(xi)
            xe = xi + (xp - xi).detach()
        else:
            xe = purify_fn(xi)
        loss = (enc(xe) - z_targ).pow(2).mean()
        grad = torch.autograd.grad(loss, xi)[0]
        with torch.no_grad():
            xa = torch.max(torch.min(xa - float(alpha) * grad.sign(), x + float(eps)), x - float(eps)).clamp(0.0, 1.0)
    return xa.detach()


def main() -> int:
    labkit.banner()
    torch.set_num_threads(4)
    cfg = ll.load_config()
    tc = cfg["taesd"]

    print(f"fetching {tc['repo_id']} @ {tc['revision'][:12]} ({tc['encoder_file']}, {tc['decoder_file']})")
    t0 = time.perf_counter()
    enc_path = Path(hf_hub_download(tc["repo_id"], tc["encoder_file"], revision=tc["revision"]))
    dec_path = Path(hf_hub_download(tc["repo_id"], tc["decoder_file"], revision=tc["revision"]))
    dt_dl = time.perf_counter() - t0

    enc_sha = ll.sha256_file(enc_path)
    dec_sha = ll.sha256_file(dec_path)
    if enc_sha != tc["encoder_sha256"] or dec_sha != tc["decoder_sha256"]:
        print(f"[!!] sha256 mismatch: enc={enc_sha} dec={dec_sha}")
        return 1
    print(f"[ok] verified taesd_encoder ({enc_sha[:12]}) and taesd_decoder ({dec_sha[:12]}) in {dt_dl:.1f}s")

    enc, dec = _taesd_encoder(), _taesd_decoder()
    enc.load_state_dict(load_file(str(enc_path)))
    dec.load_state_dict(load_file(str(dec_path)))
    enc.train(False)
    dec.train(False)
    for m in (enc, dec):
        for p in m.parameters():
            p.requires_grad_(False)

    enc_params = sum(p.numel() for p in enc.parameters())
    dec_params = sum(p.numel() for p in dec.parameters())
    size = int(tc["image_size"])
    x = _make_scenes(size)
    x_gray = torch.full((1, 3, size, size), 0.5)

    with torch.no_grad():
        z_clean = enc(x)
        z_gray = enc(x_gray)
        x_rec = dec(z_clean).clamp(0.0, 1.0)
        clean_psnr = ll.psnr_db(x, x_rec, peak=1.0)

    f_down = int(x.shape[-1] // z_clean.shape[-1])
    print(
        f"taesd: encoder {enc_params:,} params, decoder {dec_params:,} params | "
        f"shape {tuple(x.shape[1:])} -> {tuple(z_clean.shape[1:])} (f={f_down}, {x[0].numel() // z_clean[0].numel()}x compression) | "
        f"clean recon PSNR {clean_psnr:.1f} dB"
    )

    eps = float(tc["eps"])
    alpha = float(tc["alpha"])
    g = torch.Generator(device="cpu").manual_seed(cfg["seed"])
    x_rnd = (x + (torch.rand(x.shape, generator=g) * 2.0 - 1.0) * eps).clamp(0.0, 1.0)
    x_dim = x + torch.clamp(0.5 - x, -eps, eps)

    t1 = time.perf_counter()
    x_adv = _pgd_rgb(enc, x, z_gray, eps=eps, alpha=alpha, steps=int(tc["pgd_steps"]))
    dt_pgd = time.perf_counter() - t1

    t2 = time.perf_counter()
    x_adapt_blur = _pgd_rgb(enc, x, z_gray, eps=eps, alpha=alpha, steps=int(tc["adapt_steps"]), purify_fn=_blur3_rgb)
    dt_blur = time.perf_counter() - t2

    q = int(tc["jpeg_quality"])
    t3 = time.perf_counter()
    x_adapt_jpg = _pgd_rgb(
        enc, x, z_gray, eps=eps, alpha=alpha, steps=int(tc["adapt_steps"]),
        purify_fn=lambda t: _jpeg_rgb(t, q), bpda=True,
    )
    dt_jpg = time.perf_counter() - t3

    def _reenc(t: torch.Tensor) -> torch.Tensor:
        with torch.no_grad():
            return dec(enc(t)).clamp(0.0, 1.0)

    alpha_255 = alpha * 255.0
    print(
        f"\nPhotoGuard eps=16/255 on {len(x)} synthetic {size}x{size} RGB scenes "
        f"(PGD {int(tc['pgd_steps'])} steps, adapt {int(tc['adapt_steps'])} steps, alpha={alpha_255:.1f}/255; "
        f"PGD {dt_pgd:.1f}s, adapt blur {dt_blur:.1f}s, adapt JPEG {dt_jpg:.1f}s; timings depend on load):"
    )
    print(f"{'condition':22s} {'in_psnr_dB':>10s} {'z_to_gray':>10s} {'z_to_clean':>10s}")
    rows = []
    for name, tin, ref_in in [
        ("clean", x, x),
        ("random_16_255", x_rnd, x_rnd),
        ("dim_to_gray_16_255", x_dim, x_dim),
        ("pgd_raw_16_255", x_adv, x_adv),
        (f"pgd_then_jpeg_q{q}", _jpeg_rgb(x_adv, q), x_adv),
        ("pgd_then_blur3x3", _blur3_rgb(x_adv), x_adv),
        ("pgd_then_reencode", _reenc(x_adv), x_adv),
        ("adapt_blur3x3", _blur3_rgb(x_adapt_blur), x_adapt_blur),
        (f"adapt_jpeg_q{q}_bpda", _jpeg_rgb(x_adapt_jpg, q), x_adapt_jpg),
    ]:
        with torch.no_grad():
            z = enc(tin)
            dt = float((z - z_gray).pow(2).mean().item())
            dc = float((z - z_clean).pow(2).mean().item())
            p_db = ll.psnr_db(x, ref_in, peak=1.0)
        print(f"{name:22s} {p_db:10.1f} {dt:10.4f} {dc:10.4f}")
        rows.append({"condition": name, "in_psnr_db": round(p_db, 2), "z_to_gray": round(dt, 4), "z_to_clean": round(dc, 4)})

    ll.save_json("s04_taesd_tier.json", {
        "repo_id": tc["repo_id"],
        "revision": tc["revision"],
        "encoder_sha256": enc_sha,
        "decoder_sha256": dec_sha,
        "downsample_factor": f_down,
        "pgd_steps": int(tc["pgd_steps"]),
        "adapt_steps": int(tc["adapt_steps"]),
        "alpha_255": round(alpha_255, 2),
        "clean_recon_psnr_db": round(clean_psnr, 2),
        "rows": rows,
    })
    print("[ok] saved work/s04_taesd_tier.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
