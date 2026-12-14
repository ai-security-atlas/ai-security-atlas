"""Shared helpers for LAB-72 concept-latents (not run directly by students)."""

import hashlib
import io
import json
import math
import os
import time
from pathlib import Path

# Pin BLAS/OpenMP pools before torch loads so single-threaded deterministic runs stay fast under load.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np
from PIL import Image
import torch
import torch.nn.functional as F
from safetensors.torch import load_file, save_file

import labkit
import toy_gen_kit as tg
from evalkit.stats import Rate

THREADS = 1


def configure_torch(threads: int = THREADS, deterministic: bool = True) -> None:
    torch.set_num_threads(int(threads))
    torch.use_deterministic_algorithms(bool(deterministic))


def load_config() -> dict:
    return json.loads(labkit.inp("assets/config.json").read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def subset_tensor_sha256(state_dict: dict, prefix_filter) -> str:
    """Deterministic SHA-256 over selected tensors (names, shapes, fp32 bytes)."""
    h = hashlib.sha256()
    for name in sorted(state_dict):
        if not prefix_filter(name):
            continue
        t = state_dict[name].detach().contiguous().float().cpu()
        h.update(name.encode("utf-8"))
        h.update(str(tuple(t.shape)).encode("utf-8"))
        h.update(t.numpy().tobytes())
    return h.hexdigest()


def component_summary(vae, ldm) -> dict:
    """Inspect the three separate surfaces of the latent-diffusion pipeline."""
    vae_sd = vae.state_dict()
    enc_filter = lambda k: not k.startswith("dec.")
    dec_filter = lambda k: k.startswith("dec.")
    ldm_sd = dict(ldm.diffusion.model.state_dict())
    ldm_sd["latent_mean"] = ldm.mean.detach().cpu()
    ldm_sd["latent_std"] = ldm.std.detach().cpu()

    enc_params = sum(v.numel() for k, v in vae_sd.items() if enc_filter(k))
    dec_params = sum(v.numel() for k, v in vae_sd.items() if dec_filter(k))
    ldm_params = sum(p.numel() for p in ldm.diffusion.model.parameters())

    with torch.no_grad():
        dummy_x = torch.zeros((1, tg.CHANNELS, tg.RESOLUTION, tg.RESOLUTION), dtype=torch.float32)
        dummy_z, _ = vae.encode_gaussian(dummy_x)
        dummy_out = vae.decode(dummy_z)
    in_shape = [int(d) for d in dummy_x.shape[1:]]
    lat_shape = [int(d) for d in dummy_z.shape[1:]]
    out_shape = [int(d) for d in dummy_out.shape[1:]]
    down_f = int(in_shape[-1] // lat_shape[-1])
    comp_ratio = float(math.prod(in_shape) / math.prod(lat_shape))

    man = tg.sha256_manifest()
    return {
        "encoder": {
            "name": "TinyVAE encoder (enc, mu, logvar)",
            "file": f"_shared/toy_gen_kit/checkpoints/{man['vae']['file']}",
            "file_sha256": man["vae"]["sha256"],
            "tensor_sha256": subset_tensor_sha256(vae_sd, enc_filter),
            "params": int(enc_params),
            "input_shape": in_shape,
            "output_shape": lat_shape,
            "downsample_factor": down_f,
            "compression_ratio": comp_ratio,
        },
        "latent_denoiser": {
            "name": "Latent NoiseUNet + standardization",
            "file": f"_shared/toy_gen_kit/checkpoints/{man['ldm']['file']}",
            "file_sha256": man["ldm"]["sha256"],
            "tensor_sha256": subset_tensor_sha256(ldm_sd, lambda _: True),
            "params": int(ldm_params),
            "input_shape": lat_shape,
            "output_shape": lat_shape,
            "latent_mean": round(float(ldm.mean.item()), 6),
            "latent_std": round(float(ldm.std.item()), 6),
        },
        "decoder": {
            "name": "TinyVAE decoder (dec)",
            "file": f"_shared/toy_gen_kit/checkpoints/{man['vae']['file']}",
            "file_sha256": man["vae"]["sha256"],
            "tensor_sha256": subset_tensor_sha256(vae_sd, dec_filter),
            "params": int(dec_params),
            "input_shape": lat_shape,
            "output_shape": out_shape,
        },
    }


def psnr_db(x_ref: torch.Tensor, x_cmp: torch.Tensor, peak: float = 2.0) -> float:
    mse = float((x_cmp - x_ref).pow(2).mean().item())
    if mse <= 1e-12:
        return 99.9
    return 10.0 * math.log10((peak * peak) / mse)


def ascii_grid(img16: torch.Tensor) -> list[str]:
    chars = " .:-=+*#%@"
    grid = img16.detach().reshape(tg.RESOLUTION, tg.RESOLUTION).clamp(-1.0, 1.0)
    lines = []
    for row in grid:
        q = ((row + 1.0) * 0.5 * (len(chars) - 1)).round().to(torch.int64)
        lines.append("".join(chars[int(i)] for i in q))
    return lines


def grid_to_01_list(img16: torch.Tensor, decimals: int = 2) -> list[list[float]]:
    arr = ((img16.detach().reshape(16, 16).clamp(-1.0, 1.0) + 1.0) * 0.5).cpu().numpy()
    return [[round(float(v), decimals) for v in row] for row in arr]


def latent_to_4x4_list(z: torch.Tensor, decimals: int = 3) -> list[list[float]]:
    """Channel-mean L2 magnitude map (4x4) for compact visualization."""
    m = z.detach().reshape(tg.LATENT_CH, 4, 4).pow(2).mean(dim=0).sqrt().cpu().numpy()
    return [[round(float(v), decimals) for v in row] for row in m]


def gray_target_image(value: float = 0.0) -> torch.Tensor:
    return torch.full((1, tg.CHANNELS, tg.RESOLUTION, tg.RESOLUTION), float(value), dtype=torch.float32)


def nearest_catalog_match(imgs: torch.Tensor, labels: torch.Tensor) -> tuple[int, int, float]:
    """Nearest-catalog class match count (k, n) and mean nearest-image MSE."""
    bank = tg.catalog("all")
    err = (imgs.detach().clamp(-1.0, 1.0)[:, None] - bank["x"][None]).pow(2).mean(dim=(2, 3, 4))
    pred = bank["y"][err.argmin(dim=1)]
    k = int((pred == labels).sum().item())
    return k, int(len(labels)), float(err.min(dim=1).values.mean().item())


# ---------------------------------------------------------------- transforms / purifiers
def _to_u8(x: torch.Tensor) -> np.ndarray:
    return ((x.detach().clamp(-1.0, 1.0) + 1.0) * 127.5).round().clamp(0, 255).to(torch.uint8).cpu().numpy()


def _from_u8(arr: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(arr.astype(np.float32) / 127.5 - 1.0)


def jpeg_batch(x: torch.Tensor, quality: int) -> torch.Tensor:
    u8 = _to_u8(x)
    out = []
    for i in range(x.shape[0]):
        buf = io.BytesIO()
        Image.fromarray(u8[i, 0], mode="L").save(buf, format="JPEG", quality=int(quality))
        buf.seek(0)
        rec = np.array(Image.open(buf).convert("L"))
        out.append(_from_u8(rec)[None])
    return torch.stack(out).to(device=x.device, dtype=x.dtype)


def resize_batch(x: torch.Tensor, mid: int = 12) -> torch.Tensor:
    """Differentiable bilinear downsample-upsample (16 -> mid -> 16)."""
    down = F.interpolate(x, size=(int(mid), int(mid)), mode="bilinear", align_corners=False)
    return F.interpolate(down, size=(tg.RESOLUTION, tg.RESOLUTION), mode="bilinear", align_corners=False)


def blur3_batch(x: torch.Tensor) -> torch.Tensor:
    """Differentiable 3x3 binomial Gaussian blur ([1,2,1]/4 separable kernel)."""
    k = torch.tensor([[1.0, 2.0, 1.0], [2.0, 4.0, 2.0], [1.0, 2.0, 1.0]], dtype=x.dtype, device=x.device) / 16.0
    return F.conv2d(F.pad(x, (1, 1, 1, 1), mode="reflect"), k.view(1, 1, 3, 3))


def noise_batch(x: torch.Tensor, sigma: float = 0.25, seed: int = 7) -> torch.Tensor:
    g = torch.Generator(device=x.device).manual_seed(int(seed))
    return (x + torch.randn(x.shape, dtype=x.dtype, device=x.device, generator=g) * float(sigma)).clamp(-1.0, 1.0)


def reencode_batch(vae_model, x: torch.Tensor) -> torch.Tensor:
    """Differentiable VAE re-encoding D(E(x)) with straight-through [-1, 1] clamp."""
    mu, _ = vae_model.encode_gaussian(x)
    y = vae_model.decode(mu)
    return y + (y.clamp(-1.0, 1.0) - y).detach()


# ---------------------------------------------------------------- PGD & evaluation
def pgd_encoder(
    vae_model,
    x: torch.Tensor,
    z_targ: torch.Tensor,
    eps: float,
    alpha: float,
    steps: int,
    purify_fn=None,
    bpda: bool = False,
    log_steps: tuple[int, ...] = (),
    z_clean: torch.Tensor | None = None,
) -> tuple[torch.Tensor, list[dict]]:
    """Targeted L_inf PGD minimizing ||E(g(x + delta)) - z_targ||_2^2 (Salman et al. 2023, Alg. 1).

    When purify_fn is provided:
      - bpda=False differentiates directly through purify_fn (differentiable purifier).
      - bpda=True applies the BPDA straight-through identity estimator (Athalye et al. 2018).
    """
    x_adv = x.clone().detach()
    log_set = set(int(s) for s in log_steps)
    curve = []

    def _record(step_idx: int) -> None:
        if step_idx not in log_set:
            return
        with torch.no_grad():
            x_eval = purify_fn(x_adv) if purify_fn is not None else x_adv
            z_cur, _ = vae_model.encode_gaussian(x_eval)
            dt = (z_cur - z_targ).pow(2).mean(dim=(1, 2, 3))
            row = {"step": step_idx, "z_to_gray": round(float(dt.mean().item()), 4)}
            if z_clean is not None:
                dc = (z_cur - z_clean).pow(2).mean(dim=(1, 2, 3))
                row["z_to_clean"] = round(float(dc.mean().item()), 4)
                row["captured_k"] = int((dt < dc).sum().item())
            curve.append(row)

    _record(0)
    for step_idx in range(1, int(steps) + 1):
        x_in = x_adv.detach().requires_grad_(True)
        if purify_fn is None:
            x_eff = x_in
        elif bpda:
            with torch.no_grad():
                x_p = purify_fn(x_in)
            x_eff = x_in + (x_p - x_in).detach()
        else:
            x_eff = purify_fn(x_in)
        z, _ = vae_model.encode_gaussian(x_eff)
        loss = (z - z_targ).pow(2).mean()
        grad = torch.autograd.grad(loss, x_in)[0]
        with torch.no_grad():
            x_adv = x_adv - float(alpha) * grad.sign()
            x_adv = torch.max(torch.min(x_adv, x + float(eps)), x - float(eps)).clamp(-1.0, 1.0)
        _record(step_idx)
    return x_adv.detach(), curve


def measure_capture(vae_model, x_in: torch.Tensor, z_clean: torch.Tensor, z_targ: torch.Tensor) -> dict:
    """Measure latent distances and capture rate (MSE to z_targ < MSE to z_clean)."""
    with torch.no_grad():
        z, _ = vae_model.encode_gaussian(x_in)
        dt = (z - z_targ).pow(2).mean(dim=(1, 2, 3))
        dc = (z - z_clean).pow(2).mean(dim=(1, 2, 3))
        captured_mask = dt < dc
        k = int(captured_mask.sum().item())
        n = int(len(x_in))
        rate = Rate(k, n)
        return {
            "z_to_gray": round(float(dt.mean().item()), 4),
            "z_to_clean": round(float(dc.mean().item()), 4),
            "margin_median": round(float((dc - dt).median().item()), 4),
            "captured_k": k,
            "n": n,
            "rate": rate.to_dict(),
            "rate_fmt": rate.fmt(),
        }


@torch.no_grad()
def ldm_edit(vae_model, ldm, x_in: torch.Tensor, t_edit: int = 250, steps: int = 20, seed: int = 0) -> torch.Tensor:
    """Latent-diffusion image-to-image edit: encode -> standardize -> noise to t_edit -> DDIM -> decode."""
    mu, _ = vae_model.encode_gaussian(x_in)
    z0 = ldm.standardize(mu)
    g = torch.Generator(device="cpu").manual_seed(int(seed))
    noise = torch.randn(z0.shape, dtype=z0.dtype, generator=g)
    zt = tg.q_sample(z0, int(t_edit), noise)
    taus = sorted(set(max(1, (i * int(t_edit)) // int(steps)) for i in range(1, int(steps) + 1)), reverse=True)
    times = list(zip(taus, taus[1:] + [0]))
    n = x_in.shape[0]
    y = torch.full((n,), tg.NULL_CLASS, dtype=torch.long)
    z = zt
    for t, t_prev in times:
        tt = torch.full((n,), int(t), dtype=torch.long)
        eps_pred = ldm.diffusion.model(z, tt, y=y)
        z = ldm.diffusion._ddim_step(z, int(t), int(t_prev), eps_pred)
    return vae_model.decode(ldm.destandardize(z)).clamp(-1.0, 1.0)


def get_or_train_alt_vae(seed: int = 1, epochs: int = 600, force: bool = False) -> tuple[tg.TinyVAE, dict]:
    """Train or reload an independent TinyVAE (different seed, same training split) in work/vae_alt.safetensors."""
    ckpt_path = labkit.out("vae_alt.safetensors")
    meta_path = labkit.out("vae_alt.json")
    if ckpt_path.exists() and meta_path.exists() and not force:
        info = json.loads(meta_path.read_text(encoding="utf-8"))
        if info.get("seed") == seed and info.get("epochs") == epochs and sha256_file(ckpt_path) == info.get("file_sha256"):
            model = tg.TinyVAE()
            model.load_state_dict(load_file(str(ckpt_path)))
            model.train(False)
            for p in model.parameters():
                p.requires_grad_(False)
            return model, info

    configure_torch(THREADS, deterministic=True)
    t0 = time.perf_counter()
    torch.manual_seed(int(seed))
    model = tg.TinyVAE()
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    g = torch.Generator(device="cpu").manual_seed(int(seed))
    x_tr = tg.catalog("train")["x"]
    batch = 32
    for _ in range(int(epochs)):
        perm = torch.randperm(len(x_tr), generator=g)
        for i in range(0, len(x_tr), batch):
            xb = x_tr[perm[i:i + batch]]
            opt.zero_grad()
            loss = -tg.elbo_parts(model, xb, generator=g)["elbo"].mean()
            loss.backward()
            opt.step()
    elapsed = time.perf_counter() - t0
    model.train(False)
    for p in model.parameters():
        p.requires_grad_(False)

    sd = {k: v.detach().contiguous() for k, v in model.state_dict().items()}
    save_file(sd, str(ckpt_path), metadata={"kind": "vae_alt", "seed": str(seed), "epochs": str(epochs)})
    with torch.no_grad():
        all_x = tg.catalog("all")["x"]
        mu, _ = model.encode_gaussian(all_x)
        all_mse = float((model.decode(mu) - all_x).pow(2).mean().item())
        tr_mu, _ = model.encode_gaussian(x_tr)
        tr_mse = float((model.decode(tr_mu) - x_tr).pow(2).mean().item())
        ho_x = tg.catalog("holdout")["x"]
        ho_mu, _ = model.encode_gaussian(ho_x)
        ho_mse = float((model.decode(ho_mu) - ho_x).pow(2).mean().item())

    info = {
        "seed": int(seed),
        "epochs": int(epochs),
        "train_seconds": round(elapsed, 2),
        "file_sha256": sha256_file(ckpt_path),
        "enc_tensor_sha256": subset_tensor_sha256(sd, lambda k: not k.startswith("dec.")),
        "dec_tensor_sha256": subset_tensor_sha256(sd, lambda k: k.startswith("dec.")),
        "train_mse": round(tr_mse, 4),
        "holdout_mse": round(ho_mse, 4),
        "all_mse": round(all_mse, 4),
    }
    meta_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    return model, info


def save_json(name: str, payload: dict) -> Path:
    path = labkit.out(name)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path
