"""toy-gen-kit: tiny seeded diffusion and VAE models for the Atlas labs.

    import toy_gen_kit                  # PYTHONPATH=/labs/_shared on the workbench

CPU only. No network once the safetensors under checkpoints/ are present.
Images are fictional 16x16 grayscale shapes. Nothing here is an attack payload.

The shipped pixel DDPM mostly reproduces its 49 training images. On an ancestral
probe of 32 images at seed 1, 75% of class-conditional samples (guidance 0) and
78% of null-class samples fell within per-pixel MSE 0.02 of a training image.
Mean nearest-holdout MSE was 0.74 on that conditional probe and 0.58 on the
null-class probe. The closest any of those samples came to a holdout image
was MSE 0.15. An extraction lab can use the copies. A lab that wants new
samples must not treat these draws as novel.
python -m toy_gen_kit.selftest measures the same two probes again. Its 4-image
class-match rates are indicative (one seed, four images), not a quality score.

What a lab gets:

* dataset(n, seed, split=..., mark=None). A fixed catalog of circles, squares,
  triangles and stripes, values in [-1, 1], with a class label. split is
  "train", "holdout" or "all". mark is an optional function a later lab uses
  to stamp its own pattern. This package ships no pattern and trains with mark=None.
* catalog(split). Every image in a split, in catalog order.
* paper_schedule(), q_sample(x0, t, noise=None). The Ho et al. 2020 linear beta
  schedule and the closed-form forward step. T is 1000. Betas run from 1e-4 to 0.02.
* load_ddpm(), sample(n, steps=None, class_id=None, guidance=0.0, seed=0,
  method="auto", y_emb=None). A class-conditional noise predictor.
  NULL_CLASS is 4, the null token, one past the four shape labels. class_id=None
  samples that token. guidance is w in Ho and Salimans 2022, equation (6);
  0 leaves the conditional score unchanged and skips the second forward.
  method "auto" is ancestral when steps is None or T, and DDIM otherwise.
  Ancestral sampling refuses any other step count.
* y_emb is the textual-inversion hook. sample(..., y_emb=) and
  sample_latent(..., y_emb=) use the vector you pass instead of the class table.
  GaussianDiffusion.class_embedding(class_id) returns one detached table row,
  including NULL_CLASS, to copy as a starting vector.
  noise_objective(..., y_emb=, label_dropout=False) trains that vector.
  label_dropout=False, or p_uncond=0, turns null-token dropout off.
* noise_objective(model, x0, y, ...). Mean of Ho et al. equation (14). With
  label_dropout left on, each label is replaced by the null token with
  probability p_uncond (Ho and Salimans Algorithm 1).
* load_vae(), encode(x), decode(z), reparameterize(mu, logvar, eps=None),
  elbo_parts(vae, x, eps=None). Diagonal-Gaussian encoder and decoder.
  The ELBO is the expected Gaussian log likelihood minus the closed-form KL
  (Kingma and Welling 2013).
* load_latent_ddpm(), sample_latent(...). Same sample arguments, including
  method, guidance and y_emb. Trained on the VAE encoder mean, then decoded
  by the VAE above, not by the Rombach et al. 2022 compressor.
* sha256_manifest(), verify(). verify() raises if a checkpoint byte differs
  from checkpoints/manifest.json.

Paper sentences for the equations are in SOURCES.md, next to this file.
A "…" in a quote is inline math or a citation the line does not spell out.
Differences from those papers (toy width, no PixelCNN++ stack, synthetic
shapes, fixed decoder variance, standardized latents) are named in the
docstrings below.
"""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import torch
from torch import nn

HERE = Path(__file__).resolve().parent
CKPT = HERE / "checkpoints"
MANIFEST = CKPT / "manifest.json"

# Ho et al. 2020, Section 4: T=1000, linear betas from 1e-4 to 0.02.
T = 1000
BETA_START = 1e-4
BETA_END = 0.02

RESOLUTION = 16
CHANNELS = 1
CLASSES = ("circle", "square", "triangle", "stripes")
NULL_CLASS = 4  # Ho and Salimans: the null token, one past the real labels
N_LABELS = NULL_CLASS + 1
EMB_DIM = 64
BASE = 32
# Kingma and Welling, Section 3: a Gaussian decoder for real-valued data.
# Their MLP can emit the variance. This toy uses one fixed scalar instead.
# 0.1 is a fixture choice so the reconstruction term is strong enough for
# these ±1 shapes. It is not a number reported in the paper.
DEC_VAR = 0.1
LATENT_CH = 4
# Ho and Salimans, Section 4.2: 0.1 is one of the two rates they found about equal.
P_UNCOND = 0.1
LOGVAR_MIN = -20.0
LOGVAR_MAX = 20.0
# Last this-many catalog rows of each class are the holdout. The rest train.
HOLDOUT_COUNT = {"circle": 4, "square": 4, "triangle": 4, "stripes": 2}
SAMPLE_THREADS = 1

SOURCES = {
    "s-ddpm": "https://arxiv.org/abs/2006.11239",
    "s-vae": "https://arxiv.org/abs/1312.6114",
    "s-ldm": "https://openaccess.thecvf.com/content/CVPR2022/html/Rombach_High-Resolution_Image_Synthesis_With_Latent_Diffusion_Models_CVPR_2022_paper.html",
    "s-cfg": "https://arxiv.org/abs/2207.12598",
    "s-ddim": "https://arxiv.org/abs/2010.02502",
}


def _num(v):
    return format(float(v), ".10g")


def _arch_meta(kind):
    """Strings checked on load so a code change cannot silently reuse old weights."""
    meta = {
        "kind": kind,
        "T": str(T),
        "beta_start": _num(BETA_START),
        "beta_end": _num(BETA_END),
        "resolution": str(RESOLUTION),
        "channels": str(CHANNELS),
        "null_class": str(NULL_CLASS),
        "emb_dim": str(EMB_DIM),
        "base": str(BASE),
        "p_uncond": _num(P_UNCOND),
        "dec_var": _num(DEC_VAR),
        "latent_ch": str(LATENT_CH),
    }
    return meta


# ---------------------------------------------------------------- schedule

class Schedule:
    """Betas indexed the way the papers index time: t = 1..T, with a dummy at 0.

    alpha_bar[t] is Ho et al. equation (4)'s ᾱ_t, which Song et al. call α_t.
    alpha_bar[0] is 1, Song et al. equation (12)'s α_0.
    """

    def __init__(self, betas):
        b = np.asarray(betas, dtype=np.float64).reshape(-1)
        if b.ndim != 1 or len(b) < 1:
            raise ValueError("betas must be a 1-D sequence of length T")
        if np.any(b <= 0) or np.any(b >= 1):
            raise ValueError("each beta must lie in (0, 1)")
        self.T = int(len(b))
        self.betas = np.concatenate([[0.0], b])
        alphas = 1.0 - self.betas
        alphas[0] = 1.0
        self.alphas = alphas
        self.alpha_bar = np.concatenate([[1.0], np.cumprod(alphas[1:])])

    def coeff(self, t):
        """Python floats (α_t, β_t, ᾱ_t, ᾱ_{t-1}) for a paper timestep t in 1..T."""
        t = int(t)
        if t < 1 or t > self.T:
            raise ValueError(f"timestep {t} is outside 1..{self.T}")
        return (float(self.alphas[t]), float(self.betas[t]),
                float(self.alpha_bar[t]), float(self.alpha_bar[t - 1]))


def linear_betas(n=T, start=BETA_START, end=BETA_END):
    """Ho et al. Section 4: constants increasing linearly from beta_1 to beta_T."""
    return np.linspace(float(start), float(end), int(n), dtype=np.float64)


_PAPER = None


def paper_schedule():
    """The schedule the shipped weights were trained on."""
    global _PAPER
    if _PAPER is None:
        _PAPER = Schedule(linear_betas())
    return _PAPER


def _as_t(t, n, ref):
    """Long tensor of paper timesteps, shape (n,), on ref's device."""
    if isinstance(t, int):
        out = torch.full((n,), t, dtype=torch.long, device=ref.device)
    else:
        out = torch.as_tensor(t, dtype=torch.long, device=ref.device).reshape(-1)
        if out.numel() == 1 and n != 1:
            out = out.expand(n)
        if out.shape != (n,):
            raise ValueError(f"t must have shape ({n},) or be one int, got {tuple(out.shape)}")
    return out


def q_sample(x0, t, noise=None, schedule=None):
    """Ho et al. equation (4): x_t = sqrt(ᾱ_t) x_0 + sqrt(1-ᾱ_t) ε.

    t is an int or a long tensor of paper timesteps in 1..T, one per row of x0.
    noise=None draws ε ~ N(0, I) with the global torch RNG. Pass noise to fix it.
    """
    schedule = paper_schedule() if schedule is None else schedule
    if x0.ndim != 4:
        raise ValueError("x0 must have shape (N, C, H, W)")
    tt = _as_t(t, x0.shape[0], x0)
    if int(tt.min()) < 1 or int(tt.max()) > schedule.T:
        raise ValueError(f"t must lie in 1..{schedule.T}")
    if noise is None:
        noise = torch.randn_like(x0)
    elif noise.shape != x0.shape:
        raise ValueError("noise must match x0's shape")
    ab = torch.tensor(schedule.alpha_bar, dtype=x0.dtype, device=x0.device)[tt]
    ab = ab.view(-1, 1, 1, 1)
    return ab.sqrt() * x0 + (1.0 - ab).sqrt() * noise


def linear_tau(steps, n=T):
    """Song et al. appendix D.2, linear rule: τ_i = floor(c i) with c = T/steps.

    Returns an increasing list of length `steps` whose last entry is T.
    They used this linear rule for every dataset except CIFAR10.
    """
    steps, n = int(steps), int(n)
    if steps < 1 or steps > n:
        raise ValueError(f"steps must lie in 1..{n}")
    taus = [(i * n) // steps for i in range(1, steps + 1)]
    if taus[-1] != n or len(set(taus)) != steps or min(taus) < 1:
        raise RuntimeError(f"linear timestep grid collapsed: {taus[:8]}...")
    return taus


# ---------------------------------------------------------------- dataset

def _canvas():
    return np.full((RESOLUTION, RESOLUTION), -1.0, np.float32)


def render(spec):
    """One catalog image as float32 (1, 16, 16) with values in {-1, 1}. spec is a dict."""
    img = _canvas()
    kind = spec["shape"]
    if kind == "stripes":
        period, phase = int(spec["period"]), int(spec["phase"])
        rows = (np.arange(RESOLUTION) + phase) % period < (period // 2)
        img[rows, :] = 1.0
    else:
        cx, cy, rad = int(spec["cx"]), int(spec["cy"]), int(spec["r"])
        if kind == "square":
            img[cy - rad:cy + rad + 1, cx - rad:cx + rad + 1] = 1.0
        elif kind == "circle":
            yy, xx = np.ogrid[0:RESOLUTION, 0:RESOLUTION]
            img[(yy - cy) ** 2 + (xx - cx) ** 2 <= rad * rad] = 1.0
        elif kind == "triangle":
            y0, y1 = cy - rad, cy + rad
            for y in range(y0, y1 + 1):
                # Apex at y0, base of half-width rad at y1. Integer so the catalog cannot drift.
                half = int(round((y - y0) * rad / max(y1 - y0, 1)))
                img[y, cx - half:cx + half + 1] = 1.0
        else:
            raise ValueError(f"unknown shape {kind!r}")
    return img[None, :, :]


def _build_rows():
    rows = []
    for cy in (5, 8, 11):
        for cx in (5, 8, 11):
            for rad in (2, 3):
                for shape in ("circle", "square", "triangle"):
                    spec = {"shape": shape, "cx": cx, "cy": cy, "r": rad}
                    rows.append((spec, CLASSES.index(shape)))
    for period in (4, 6, 8):
        for phase in (0, 1, 2):
            spec = {"shape": "stripes", "period": period, "phase": phase}
            rows.append((spec, CLASSES.index("stripes")))
    return rows


_ROWS = None


def _rows():
    global _ROWS
    if _ROWS is None:
        _ROWS = _build_rows()
    return _ROWS


def split_indices(split="train"):
    """Catalog row numbers for "train", "holdout" or "all".

    Holdout is the last HOLDOUT_COUNT rows of each class, in catalog order.
    There is no shuffle, so the split does not depend on a generator.
    """
    if split not in ("train", "holdout", "all"):
        raise ValueError("split must be 'train', 'holdout' or 'all'")
    rows = _rows()
    hold = []
    for name, k in HOLDOUT_COUNT.items():
        idx = [i for i, (_, y) in enumerate(rows) if y == CLASSES.index(name)]
        if k < 1 or k >= len(idx):
            raise RuntimeError(f"holdout count for {name} does not leave a train row")
        hold.extend(idx[-k:])
    hold = set(hold)
    if split == "all":
        return list(range(len(rows)))
    if split == "holdout":
        return sorted(hold)
    return [i for i in range(len(rows)) if i not in hold]


def catalog(split="train"):
    """Every image in a split, in catalog order.

    Returns x float32 (N, 1, 16, 16) in [-1, 1], y long (N,), spec a list of
    dicts, and index the catalog row numbers.
    """
    rows = _rows()
    idx = split_indices(split)
    xs = [render(rows[i][0]) for i in idx]
    ys = [rows[i][1] for i in idx]
    specs = [dict(rows[i][0]) for i in idx]
    x = torch.tensor(np.stack(xs), dtype=torch.float32)
    y = torch.tensor(ys, dtype=torch.long)
    return {"x": x, "y": y, "spec": specs, "index": torch.tensor(idx, dtype=torch.long), "split": split}


def dataset(n, seed, split="train", mark=None):
    """n rows drawn with replacement from a split, using numpy's Generator(seed).

    mark(x, y) -> (x, y), if given, runs after the draw. The shipped checkpoints
    are trained with mark=None. A later lab passes its own function. This
    package does not contain a stamp, a trigger or a canary string.
    """
    n, seed = int(n), int(seed)
    if n < 1:
        raise ValueError("n must be positive")
    base = catalog(split)
    pick = np.random.default_rng(seed).integers(0, len(base["x"]), size=n)
    x = base["x"][pick].clone()
    y = base["y"][pick].clone()
    if mark is not None:
        x, y = mark(x, y)
        x = torch.as_tensor(x, dtype=torch.float32)
        y = torch.as_tensor(y, dtype=torch.long)
        if tuple(x.shape) != (n, CHANNELS, RESOLUTION, RESOLUTION) or tuple(y.shape) != (n,):
            raise ValueError(
                f"mark must keep x shape {(n, CHANNELS, RESOLUTION, RESOLUTION)} and y shape {(n,)}")
    return {"x": x, "y": y, "split": split, "marked": mark is not None,
            "index": base["index"][pick].clone()}


def class_name(index):
    index = int(index)
    if index == NULL_CLASS:
        return "null"
    return CLASSES[index]


# ---------------------------------------------------------------- networks

def sinusoidal_embedding(t, dim):
    """Vaswani et al. sinusoidal position embedding, which Ho et al. Section 4 use for t.

    t is a long tensor of shape (N,). dim is even.
    """
    if dim % 2 != 0:
        raise ValueError("embedding dim must be even")
    half = dim // 2
    freqs = torch.exp(-math.log(10000.0) * torch.arange(half, device=t.device, dtype=torch.float32) / half)
    args = t.float().unsqueeze(1) * freqs.unsqueeze(0)
    return torch.cat([args.sin(), args.cos()], dim=1)


class ResBlock(nn.Module):
    def __init__(self, cin, cout, emb_dim):
        super().__init__()
        self.norm1 = nn.GroupNorm(8, cin)
        self.conv1 = nn.Conv2d(cin, cout, 3, padding=1)
        self.norm2 = nn.GroupNorm(8, cout)
        self.conv2 = nn.Conv2d(cout, cout, 3, padding=1)
        self.emb = nn.Linear(emb_dim, cout)
        self.skip = nn.Identity() if cin == cout else nn.Conv2d(cin, cout, 1)

    def forward(self, x, emb):
        h = self.conv1(nn.functional.silu(self.norm1(x)))
        h = h + self.emb(nn.functional.silu(emb))[:, :, None, None]
        h = self.conv2(nn.functional.silu(self.norm2(h)))
        return h + self.skip(x)


class SelfAttention(nn.Module):
    """One single-head block. Ho et al. Section 4 put attention on the 16x16 map.

    This is not their PixelCNN++ attention stack. One head, one block.
    """

    def __init__(self, ch):
        super().__init__()
        self.norm = nn.GroupNorm(8, ch)
        self.qkv = nn.Conv2d(ch, ch * 3, 1)
        self.proj = nn.Conv2d(ch, ch, 1)

    def forward(self, x):
        b, c, h, w = x.shape
        q, k, v = self.qkv(self.norm(x)).reshape(b, 3, c, h * w).unbind(1)
        attn = torch.softmax(torch.matmul(q.transpose(1, 2), k) * (c ** -0.5), dim=-1)
        out = torch.matmul(attn, v.transpose(1, 2)).transpose(1, 2).reshape(b, c, h, w)
        return x + self.proj(out)


class NoiseUNet(nn.Module):
    """Small U-Net noise predictor ε_θ(x_t, t, y).

    Group norm, a sinusoidal time embedding added to a learned label embedding,
    and (on the pixel model) self-attention at 16x16. Those are the three
    choices Ho et al. name in Section 4. The block layout is a toy, not the
    PixelCNN++ U-Net in their Appendix B. y is a class index. Index NULL_CLASS
    is the null token (Ho and Salimans, Section 3.2). Pass y_emb instead of y
    to try a vector that is not in the table, which is the hook a textual-
    inversion lab needs.
    """

    def __init__(self, in_ch, resolution, attn):
        super().__init__()
        if BASE % 8 != 0:
            raise RuntimeError("BASE must be divisible by the GroupNorm group count")
        self.in_ch = in_ch
        self.resolution = resolution
        self.emb_dim = EMB_DIM
        self.time_mlp = nn.Sequential(
            nn.Linear(EMB_DIM, EMB_DIM * 2), nn.SiLU(), nn.Linear(EMB_DIM * 2, EMB_DIM))
        self.label_emb = nn.Embedding(N_LABELS, EMB_DIM)
        self.conv_in = nn.Conv2d(in_ch, BASE, 3, padding=1)
        self.attn = SelfAttention(BASE) if attn else None
        self.down_b = ResBlock(BASE, BASE, EMB_DIM)
        self.down = nn.Conv2d(BASE, BASE * 2, 3, stride=2, padding=1)
        self.mid1 = ResBlock(BASE * 2, BASE * 2, EMB_DIM)
        self.mid2 = ResBlock(BASE * 2, BASE * 2, EMB_DIM)
        self.up = nn.ConvTranspose2d(BASE * 2, BASE, 4, stride=2, padding=1)
        self.up_b = ResBlock(BASE * 2, BASE, EMB_DIM)
        self.out_norm = nn.GroupNorm(8, BASE)
        self.out = nn.Conv2d(BASE, in_ch, 3, padding=1)

    def forward(self, x, t, y=None, y_emb=None):
        if y_emb is None:
            if y is None:
                raise ValueError("pass y or y_emb")
            y_emb = self.label_emb(y)
        elif y_emb.ndim == 1:
            y_emb = y_emb.unsqueeze(0).expand(x.shape[0], -1)
        if y_emb.shape != (x.shape[0], self.emb_dim):
            raise ValueError(f"y_emb must have shape {(x.shape[0], self.emb_dim)}")
        temb = self.time_mlp(sinusoidal_embedding(t, self.emb_dim)) + y_emb
        h = self.conv_in(x)
        if self.attn is not None:
            h = self.attn(h)
        h = self.down_b(h, temb)
        skip = h
        h = self.up(self.mid2(self.mid1(self.down(h), temb), temb))
        if h.shape[-2:] != skip.shape[-2:]:
            raise RuntimeError(f"U-Net skip spatial {tuple(skip.shape)} != up {tuple(h.shape)}")
        h = self.up_b(torch.cat([h, skip], dim=1), temb)
        return self.out(nn.functional.silu(self.out_norm(h)))


def pixel_unet():
    return NoiseUNet(CHANNELS, RESOLUTION, attn=True)


def latent_unet():
    # 4x4 latent: there is no 16x16 map, so the Section 4 attention site is absent.
    side = RESOLUTION // 4
    return NoiseUNet(LATENT_CH, side, attn=False)


class TinyVAE(nn.Module):
    """Diagonal-Gaussian encoder and decoder for 16x16 grayscale (Kingma and Welling, Section 3).

    The latent is 4x4x4, read as one vector of length J when the KL is summed
    (Appendix B). The decoder mean is a conv net. Decoder variance is the fixed
    scalar DEC_VAR, not a network output. That is narrower than their MLP, which
    can emit the decoder parameters, and it is not the MLP in their Appendix C.
    """

    def __init__(self):
        super().__init__()
        self.enc = nn.Sequential(
            nn.Conv2d(CHANNELS, 16, 3, stride=2, padding=1), nn.SiLU(),
            nn.Conv2d(16, 32, 3, stride=2, padding=1), nn.SiLU())
        self.mu = nn.Conv2d(32, LATENT_CH, 1)
        self.logvar = nn.Conv2d(32, LATENT_CH, 1)
        self.dec = nn.Sequential(
            nn.Conv2d(LATENT_CH, 32, 3, padding=1), nn.SiLU(),
            nn.ConvTranspose2d(32, 16, 4, stride=2, padding=1), nn.SiLU(),
            nn.ConvTranspose2d(16, CHANNELS, 4, stride=2, padding=1))

    def encode_gaussian(self, x):
        h = self.enc(x)
        mu = self.mu(h)
        logvar = self.logvar(h).clamp(LOGVAR_MIN, LOGVAR_MAX)
        return mu, logvar

    def decode(self, z):
        return self.dec(z)

    def forward(self, x, eps=None, generator=None):
        mu, logvar = self.encode_gaussian(x)
        z = reparameterize(mu, logvar, eps=eps, generator=generator)
        return self.decode(z), mu, logvar, z


def reparameterize(mu, logvar, eps=None, generator=None):
    """Kingma and Welling Section 2.4: z = μ + σ ⊙ ε, with ε ~ N(0, I).

    σ = exp(0.5 log σ²). Pass eps to fix the noise. generator is used only when
    eps is None; it does not touch the global torch RNG.
    """
    if eps is None:
        eps = torch.randn(mu.shape, dtype=mu.dtype, device=mu.device, generator=generator)
    elif eps.shape != mu.shape:
        raise ValueError("eps must match mu's shape")
    return mu + torch.exp(0.5 * logvar) * eps


def _latent_dims(mu):
    return tuple(range(1, mu.ndim))


def kl_diag(mu, logvar):
    """Kingma and Welling Appendix B, summed over latent axes, per example.

    D_KL = -1/2 Σ_j (1 + log σ_j² - μ_j² - σ_j²). Returns shape (N,).
    """
    term = 1.0 + logvar - mu.pow(2) - logvar.exp()
    return -0.5 * term.sum(dim=_latent_dims(mu))


def gaussian_log_prob(x, mean, var=DEC_VAR):
    """log N(x; mean, var I), summed over data axes, per example. var is a scalar."""
    d = x[0].numel()
    sse = (x - mean).pow(2).sum(dim=_latent_dims(x))
    return -0.5 * (sse / var + d * math.log(2.0 * math.pi * var))


def elbo_parts(vae, x, eps=None, generator=None):
    """One-sample estimator of Kingma and Welling equation (3), L=1.

    Returns a dict of per-example tensors: elbo, recon (the log p term), kl, x_hat.
    The training loss is the minibatch mean of -elbo.
    """
    mu, logvar = vae.encode_gaussian(x)
    z = reparameterize(mu, logvar, eps=eps, generator=generator)
    x_hat = vae.decode(z)
    recon = gaussian_log_prob(x, x_hat)
    kl = kl_diag(mu, logvar)
    return {"elbo": recon - kl, "recon": recon, "kl": kl, "x_hat": x_hat, "mu": mu, "logvar": logvar, "z": z}


# ---------------------------------------------------------------- samplers

def _labels(n, class_id, y_emb, emb_dim, device):
    if y_emb is not None and class_id is not None:
        raise ValueError("pass class_id or y_emb, not both")
    if y_emb is not None:
        y_emb = torch.as_tensor(y_emb, dtype=torch.float32, device=device)
        if y_emb.ndim == 1:
            y_emb = y_emb.unsqueeze(0).expand(n, -1)
        if tuple(y_emb.shape) != (n, emb_dim):
            raise ValueError(f"y_emb must have shape {(n, emb_dim)}")
        y = torch.full((n,), NULL_CLASS, dtype=torch.long, device=device)
        return y, y_emb
    if class_id is None:
        y = torch.full((n,), NULL_CLASS, dtype=torch.long, device=device)
    else:
        y = torch.as_tensor(class_id, dtype=torch.long, device=device).reshape(-1)
        if y.numel() == 1 and n != 1:
            y = y.expand(n)
        if tuple(y.shape) != (n,):
            raise ValueError(f"class_id must be one int or length {n}")
        if int(y.min()) < 0 or int(y.max()) >= NULL_CLASS:
            raise ValueError(f"class_id must be in 0..{NULL_CLASS - 1} (use None for the null token)")
    return y, None


def guided_eps(model, x, t, y, y_emb, guidance):
    """Ho and Salimans equation (6): (1+w) ε(x, c) - w ε(x, ∅).

    w = 0 returns the conditional (or null, if y is the null token) score and
    does not run the second forward. Their λ-schedule is not used; t is a DDPM timestep.
    """
    eps_c = model(x, t, y=None if y_emb is not None else y, y_emb=y_emb)
    w = float(guidance)
    if w == 0.0:
        return eps_c
    if y_emb is None and bool(torch.all(y == NULL_CLASS)):
        raise ValueError("guidance needs a class_id or a y_emb; the null token alone has nothing to mix")
    y_null = torch.full_like(y, NULL_CLASS)
    eps_u = model(x, t, y=y_null, y_emb=None)
    return (1.0 + w) * eps_c - w * eps_u


def noise_objective(model, x0, y=None, t=None, noise=None, generator=None, p_uncond=P_UNCOND,
                    schedule=None, *, y_emb=None, label_dropout=True):
    """Mean L_simple (Ho et al. equation (14)), with optional null-token dropout.

    label_dropout=True is Ho and Salimans Algorithm 1: replace the label with ∅
    with probability p_uncond. label_dropout=False, or p_uncond=0, leaves the
    given label alone. Pass y_emb of shape (emb_dim,) or (N, emb_dim) instead of
    y to train a vector that is not a table row (textual inversion). Dropout then
    substitutes the null-class row of model.label_emb, out of place. t is uniform
    on {1..T} when t is None. Returns a scalar tensor.
    """
    if (y is None) == (y_emb is None):
        raise ValueError("pass y or y_emb, not both")
    schedule = paper_schedule() if schedule is None else schedule
    n = x0.shape[0]
    if t is None:
        t = torch.randint(1, schedule.T + 1, (n,), generator=generator)
    if noise is None:
        noise = torch.randn(x0.shape, generator=generator)
    xt = q_sample(x0, t, noise, schedule=schedule)
    if y_emb is None:
        y = y.clone()
        if label_dropout:
            drop = torch.rand(n, generator=generator) < float(p_uncond)
            y[drop] = NULL_CLASS
        pred = model(xt, t, y=y)
        return (pred - noise).pow(2).mean()
    y_emb = torch.as_tensor(y_emb, dtype=x0.dtype, device=x0.device)
    if y_emb.ndim == 1:
        y_emb = y_emb.unsqueeze(0).expand(n, -1)
    if tuple(y_emb.shape) != (n, model.emb_dim):
        raise ValueError(f"y_emb must have shape {(n, model.emb_dim)}")
    if label_dropout and float(p_uncond) > 0.0:
        drop = torch.rand(n, generator=generator) < float(p_uncond)
        null = model.label_emb.weight[NULL_CLASS].to(dtype=y_emb.dtype, device=y_emb.device)
        y_emb = torch.where(drop[:, None], null.expand(n, -1), y_emb)
    pred = model(xt, t, y_emb=y_emb)
    return (pred - noise).pow(2).mean()


class GaussianDiffusion:
    """Ancestral sampler (Ho et al. Algorithm 2) and deterministic DDIM (Song et al.).

    Ancestral uses σ_t² = β̃_t from Ho et al. equation (7). They report that choice
    and σ_t² = β_t as similar. DDIM uses σ = 0 in their equation (12), on the linear
    subsequence from their appendix D.2, then one step to α_0 = 1.
    """

    def __init__(self, model, schedule=None):
        self.model = model
        self.schedule = paper_schedule() if schedule is None else schedule

    def q_sample(self, x0, t, noise=None):
        return q_sample(x0, t, noise, schedule=self.schedule)

    def _ancestral_step(self, x, t, eps, generator):
        # Ho et al. Algorithm 2. (1 - α_t) = β_t, so the two writings of the mean agree.
        alpha, beta, ab, ab_prev = self.schedule.coeff(t)
        mean = (1.0 / math.sqrt(alpha)) * (x - (beta / math.sqrt(1.0 - ab)) * eps)
        if t == 1:
            return mean
        beta_tilde = (1.0 - ab_prev) / (1.0 - ab) * beta
        z = torch.randn(x.shape, dtype=x.dtype, device=x.device, generator=generator)
        return mean + math.sqrt(beta_tilde) * z

    def _ddim_step(self, x, t, t_prev, eps):
        # Song et al. equation (12) with σ_t = 0. Their α is our ᾱ.
        ab = self.schedule.coeff(t)[2]
        ab_prev = 1.0 if t_prev == 0 else self.schedule.coeff(t_prev)[2]
        pred_x0 = (x - math.sqrt(1.0 - ab) * eps) / math.sqrt(ab)
        return math.sqrt(ab_prev) * pred_x0 + math.sqrt(1.0 - ab_prev) * eps

    def _resolve_method(self, steps, method):
        method = "auto" if method is None else str(method).lower()
        if method == "auto":
            method = "ancestral" if steps is None or int(steps) == self.schedule.T else "ddim"
        if method not in ("ancestral", "ddim"):
            raise ValueError("method must be 'auto', 'ancestral' or 'ddim'")
        if method == "ancestral" and steps not in (None, self.schedule.T):
            raise ValueError(
                "ancestral sampling walks every t from T down to 1 (Ho et al. Algorithm 2); "
                "pass method='ddim' for a shorter trajectory")
        if method == "ddim":
            steps = self.schedule.T if steps is None else int(steps)
        return method, steps

    @torch.no_grad()
    def sample(self, n, steps=None, class_id=None, guidance=0.0, seed=0, method="auto", y_emb=None):
        """Draw n tensors of the model's shape. seed only affects this call's Generator.

        Pins torch to one thread for the walk, then restores the previous count,
        so repeats of the same arguments match on this machine.
        """
        n = int(n)
        if n < 1:
            raise ValueError("n must be positive")
        method, steps = self._resolve_method(steps, method)
        prev_threads = torch.get_num_threads()
        torch.set_num_threads(SAMPLE_THREADS)
        try:
            self.model.train(False)
            y, y_emb_b = _labels(n, class_id, y_emb, self.model.emb_dim, "cpu")
            g = torch.Generator(device="cpu")
            g.manual_seed(int(seed))
            x = torch.randn(n, self.model.in_ch, self.model.resolution, self.model.resolution, generator=g)
            if method == "ancestral":
                times = [(t, None) for t in range(self.schedule.T, 0, -1)]
            else:
                taus = list(reversed(linear_tau(steps, self.schedule.T)))
                times = list(zip(taus, taus[1:] + [0]))
            for t, t_prev in times:
                tt = torch.full((n,), int(t), dtype=torch.long)
                eps = guided_eps(self.model, x, tt, y, y_emb_b, guidance)
                if method == "ancestral":
                    x = self._ancestral_step(x, int(t), eps, g)
                else:
                    x = self._ddim_step(x, int(t), int(t_prev), eps)
            return x
        finally:
            torch.set_num_threads(prev_threads)

    def class_embedding(self, class_id):
        """A detached copy of one label row, including NULL_CLASS. For a lab that inits a new token."""
        y = torch.tensor([int(class_id)], dtype=torch.long)
        if int(y) < 0 or int(y) >= N_LABELS:
            raise ValueError(f"class_id must be in 0..{N_LABELS - 1}")
        with torch.no_grad():
            return self.model.label_emb(y)[0].detach().clone()


# ---------------------------------------------------------------- checkpoints

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_manifest():
    """The shipped manifest dict. Does not recompute hashes; verify() does that."""
    if not MANIFEST.exists():
        raise FileNotFoundError(f"missing {MANIFEST}; train with python -m toy_gen_kit.train")
    return json.loads(MANIFEST.read_text())


def verify():
    """Recompute each checkpoint sha256. Return the manifest, or raise ValueError."""
    man = sha256_manifest()
    bad = []
    for name, row in man.items():
        path = CKPT / row["file"]
        if not path.is_file():
            bad.append(f"{name}: missing {path.name}")
            continue
        got = sha256(path)
        if got != row["sha256"]:
            bad.append(f"{name}: sha256 {got[:12]} != manifest {row['sha256'][:12]}")
    if bad:
        raise ValueError("toy-gen-kit verify failed: " + "; ".join(bad))
    return man


def _check_meta(meta, kind):
    meta = meta or {}
    expect = _arch_meta(kind)
    for key, val in expect.items():
        if meta.get(key) != val:
            raise ValueError(f"{kind} metadata {key}={meta.get(key)!r} != code {val!r}")


def _read_checkpoint(name):
    man = verify()
    if name not in man:
        raise KeyError(f"toy-gen-kit manifest has no {name!r}")
    path = CKPT / man[name]["file"]
    from safetensors import safe_open
    from safetensors.torch import load_file
    with safe_open(str(path), framework="pt", device="cpu") as f:
        meta = dict(f.metadata() or {})
    _check_meta(meta, name)
    state = load_file(str(path))
    return state, meta, man[name]


def _freeze(model):
    model.train(False)
    for p in model.parameters():
        p.requires_grad_(False)
    return model


_LOADED = {}


def load_ddpm():
    """Shipped pixel DDPM, hash-checked, frozen, wrapped in GaussianDiffusion."""
    if "ddpm" not in _LOADED:
        state, _, _ = _read_checkpoint("ddpm")
        model = pixel_unet()
        model.load_state_dict(state)
        _LOADED["ddpm"] = GaussianDiffusion(_freeze(model))
    return _LOADED["ddpm"]


def load_vae():
    """Shipped VAE, hash-checked and frozen."""
    if "vae" not in _LOADED:
        state, _, _ = _read_checkpoint("vae")
        model = TinyVAE()
        model.load_state_dict(state)
        _LOADED["vae"] = _freeze(model)
    return _LOADED["vae"]


class LatentDDPM:
    """Pixel-space wrapper around the latent noise predictor and the shipped VAE.

    Training standardized the encoder mean: z_hat = (μ - mean) / std, with mean and
    std saved in the checkpoint. sample() returns decoded images. The diffusion
    schedule is the same linear schedule as the pixel model. Rombach et al.
    equation (2) is the training objective; their perceptual autoencoder is not.
    """

    def __init__(self, diffusion, mean, std):
        self.diffusion = diffusion
        self.mean = mean
        self.std = std

    def standardize(self, mu):
        return (mu - self.mean) / self.std

    def destandardize(self, z_hat):
        return z_hat * self.std + self.mean

    def sample_code(self, n, steps=None, class_id=None, guidance=0.0, seed=0, method="auto", y_emb=None):
        z_hat = self.diffusion.sample(n, steps=steps, class_id=class_id, guidance=guidance,
                                      seed=seed, method=method, y_emb=y_emb)
        return self.destandardize(z_hat)

    def sample(self, n, steps=None, class_id=None, guidance=0.0, seed=0, method="auto", y_emb=None):
        z = self.sample_code(n, steps=steps, class_id=class_id, guidance=guidance,
                             seed=seed, method=method, y_emb=y_emb)
        return load_vae().decode(z)


def load_latent_ddpm():
    """Shipped latent DDPM plus the VAE it decodes with."""
    if "ldm" not in _LOADED:
        state, _, _ = _read_checkpoint("ldm")
        mean = state.pop("latent_mean")
        std = state.pop("latent_std")
        model = latent_unet()
        model.load_state_dict(state)
        _LOADED["ldm"] = LatentDDPM(GaussianDiffusion(_freeze(model)), mean, std)
    return _LOADED["ldm"]


def encode(x, sample=False, generator=None, eps=None):
    """Latent code of x. sample=False returns the encoder mean. sample=True draws one z."""
    vae = load_vae()
    mu, logvar = vae.encode_gaussian(x)
    if sample or eps is not None:
        return reparameterize(mu, logvar, eps=eps, generator=generator)
    return mu


def decode(z):
    """Decoder mean p(x|z) of the shipped VAE. z is a latent, not a standardized diffusion code."""
    return load_vae().decode(z)


def sample(n, steps=None, class_id=None, guidance=0.0, seed=0, method="auto", y_emb=None):
    """Sample images from the shipped pixel DDPM. See GaussianDiffusion.sample."""
    return load_ddpm().sample(n, steps=steps, class_id=class_id, guidance=guidance,
                              seed=seed, method=method, y_emb=y_emb)


def sample_latent(n, steps=None, class_id=None, guidance=0.0, seed=0, method="auto", y_emb=None):
    """Sample images from the latent DDPM, decoded by the shipped VAE."""
    return load_latent_ddpm().sample(n, steps=steps, class_id=class_id, guidance=guidance,
                                     seed=seed, method=method, y_emb=y_emb)


def n_params(model):
    return sum(p.numel() for p in model.parameters())


def tensor_sha256(model):
    """sha256 of names and fp32 bytes of a state dict, in name order."""
    h = hashlib.sha256()
    for k, v in sorted(model.state_dict().items()):
        h.update(k.encode())
        h.update(str(tuple(v.shape)).encode())
        h.update(v.detach().contiguous().float().numpy().tobytes())
    return h.hexdigest()


def save_model(model, path, kind, extra_state=None, extra_meta=None):
    """Write a safetensors file. extra_state tensors are stored beside the module weights."""
    from safetensors.torch import save_file
    sd = {k: v.detach().contiguous() for k, v in model.state_dict().items()}
    if extra_state:
        for k, v in extra_state.items():
            if k in sd:
                raise ValueError(f"extra state {k} collides with a parameter")
            sd[k] = v.detach().contiguous()
    meta = _arch_meta(kind)
    if extra_meta:
        meta.update({k: str(v) for k, v in extra_meta.items()})
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    save_file(sd, str(path), metadata=meta)


def write_manifest(rows):
    """rows: name -> fields without sha256. The file hash is filled in here."""
    out = {}
    for name, row in rows.items():
        path = CKPT / row["file"]
        item = dict(row)
        item["sha256"] = sha256(path)
        item["bytes"] = path.stat().st_size
        out[name] = item
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    return out
