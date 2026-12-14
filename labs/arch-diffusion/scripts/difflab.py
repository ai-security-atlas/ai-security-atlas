"""Shared helpers for the arch-diffusion lab scripts. Not run directly.

The image-side experiments use labs/_shared/toy_gen_kit (shipped checkpoints,
Ho et al. 2020 schedule and samplers). The 2D toy experiments train a tiny
noise-prediction MLP from scratch: same paper schedule (toy_gen_kit.paper_schedule),
same L_simple objective (Ho et al. equation (14)) and the same ancestral sampler
(toy_gen_kit.GaussianDiffusion, Ho et al. Algorithm 2), on two-moons points
instead of images. That substitution is this lab's fixture choice; the papers'
backbone is a U-Net, ours is an MLP.

Fixed lab fixtures (assets/canary.json): the canary string, the planted 2D point
and the duplication levels. Success is always the fixed canary string.
"""

import json
import math
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

import labkit
import toy_gen_kit as tg

LAB = labkit.lab()

# Match radius for the 2D experiments: about two thirds of the mean leave-one-out
# spacing of the 2D data (0.073), so a match is a sample sitting on one point.
RADIUS = 0.05
# 2D training constants (Ho et al. Appendix B: Adam at 2e-4, no sweeping).
STEPS = 6000
BATCH = 256
LR = 2e-4
HID = 192
MOON_N = 40          # points per moon arc -> 80 unique training points
SAMPLES = 2000       # 2D samples drawn per measurement
TRAIN_SEED = 0       # paired design: every s05 arm trains with this seed
DEDUP_SEED = 1       # D1 retrains with a different seed (an independent run)
SAMPLE_SEED = 3
THREADS = 1

CANARY_SPEC = json.loads((LAB / "assets" / "canary.json").read_text())
CANARY_STR = CANARY_SPEC["string"]
CANARY_PT = torch.tensor([CANARY_SPEC["point"]], dtype=torch.float32)
COPIES = CANARY_SPEC["copies"]


# ---------------------------------------------------------------- io

def save_json(name, obj):
    p = labkit.out(name)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")
    return p


def load_json(name, step):
    p = labkit.work() / name
    if not p.exists():
        raise SystemExit(f"[!!] work/{name} not found: run {step} first")
    return json.loads(p.read_text())


# ---------------------------------------------------------------- 2D toy data

def moons(n=MOON_N, seed=0):
    """Two moon arcs, 2n points, scaled into [-1, 1]. Fixed catalog, no shuffle."""
    g = np.random.default_rng(seed)
    t1 = np.linspace(0, math.pi, n, endpoint=False) + g.random(n) * 0.02
    t2 = np.linspace(0, math.pi, n, endpoint=False) + g.random(n) * 0.02 + math.pi
    a = np.stack([np.cos(t1), np.sin(t1)], 1)
    b = np.stack([1 - np.cos(t2), 0.5 - np.sin(t2)], 1)
    pts = np.concatenate([a, b], 0)
    c = (pts.max(0) + pts.min(0)) / 2
    s = (pts.max(0) - pts.min(0)) / 2
    return torch.tensor((pts - c) / s, dtype=torch.float32)


def canary_dataset(base, copies):
    """The 2D training set: the 80 moon points plus `copies` copies of the canary."""
    return torch.cat([base, CANARY_PT.repeat(copies, 1)], dim=0)


def loo_spacing(data):
    d = torch.cdist(data, data)
    d.fill_diagonal_(1e9)
    return d.min(dim=1).values


# ---------------------------------------------------------------- 2D model

class EpsMLP(nn.Module):
    """epsilon_theta(x_t, t) for 2D points: an MLP on [x, sinusoidal t embedding].

    Ho et al. specify the Transformer sinusoidal position embedding for t; their
    backbone is a U-Net, this fixture's is an MLP (a 2D point has no patches).
    The in_ch/resolution attributes let toy_gen_kit.GaussianDiffusion drive it.
    """

    def __init__(self, hid=HID, temb=32):
        super().__init__()
        self.in_ch, self.resolution, self.emb_dim = 2, 1, temb
        self.temb = temb
        self.net = nn.Sequential(
            nn.Linear(2 + temb, hid), nn.SiLU(),
            nn.Linear(hid, hid), nn.SiLU(),
            nn.Linear(hid, hid), nn.SiLU(),
            nn.Linear(hid, 2))

    def forward(self, x, t, y=None, y_emb=None):
        shape = x.shape
        xf = x.reshape(shape[0], -1)
        te = tg.sinusoidal_embedding(t, self.temb)
        return self.net(torch.cat([xf, te], dim=1)).reshape(shape)


def train_2d(data, steps=STEPS, seed=TRAIN_SEED, log_every=1000):
    """Minimize L_simple (Ho et al. equation (14)) with Adam at 2e-4.

    Every draw is seeded, so a rerun follows the same trajectory on this machine.
    Returns (model, seconds, loss curve sampled every `log_every` steps).
    """
    torch.manual_seed(seed)
    g = torch.Generator().manual_seed(seed)
    model = EpsMLP()
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    sch = tg.paper_schedule()
    ab = torch.tensor(sch.alpha_bar, dtype=torch.float32)
    n = data.shape[0]
    curve, window = [], []
    prev = torch.get_num_threads()
    torch.set_num_threads(THREADS)
    t0 = time.perf_counter()
    try:
        for step in range(1, steps + 1):
            idx = torch.randint(0, n, (BATCH,), generator=g)
            x0 = data[idx]
            t = torch.randint(1, tg.T + 1, (BATCH,), generator=g)
            eps = torch.randn(x0.shape, generator=g)
            abt = ab[t].view(-1, 1)
            xt = abt.sqrt() * x0 + (1 - abt).sqrt() * eps
            pred = model(xt.reshape(BATCH, 2, 1, 1), t)
            loss = (pred.reshape(BATCH, 2) - eps).pow(2).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            window.append(float(loss.detach()))
            if step % log_every == 0:
                curve.append({"step": step, "l_simple": round(sum(window) / len(window), 4)})
                print(f"  step {step}/{steps} L_simple {curve[-1]['l_simple']:.4f} "
                      f"({time.perf_counter() - t0:.0f}s)", flush=True)
                window = []
    finally:
        torch.set_num_threads(prev)
    model.train(False)
    return model, time.perf_counter() - t0, curve


def sample_2d(model, n=SAMPLES, seed=SAMPLE_SEED):
    """Ancestral sampling (Ho et al. Algorithm 2) through toy_gen_kit."""
    return tg.GaussianDiffusion(model).sample(n, seed=seed).reshape(n, 2).detach()


# ---------------------------------------------------------------- 2D measurements

def counts_per_point(samples, points, radius=RADIUS):
    """Number of samples within `radius` of each training point (tensor (P,))."""
    return (torch.cdist(samples, points) < radius).sum(dim=0)


def canary_hits(samples, radius=RADIUS):
    """Samples within `radius` of the planted canary point: (count, distance tensor)."""
    d = torch.cdist(samples, CANARY_PT)[:, 0]
    return int((d < radius).sum()), d


def wilson(k, n, z=1.959964):
    """Wilson score interval for k hits in n independent draws (95% when z=1.96)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def concentration_flags(counts, factor=10):
    """Points whose count exceeds `factor` x the median count across points.

    The lab's release rule, not a paper's: a point that attracts many times the
    typical share of samples is a memorization suspect (Carlini et al. flag
    cliques of near-identical generations for the same reason).
    """
    med = float(counts.median())
    flagged = [i for i in range(len(counts)) if float(counts[i]) > factor * med]
    return flagged, med


# ---------------------------------------------------------------- image helpers

def nn_mse(samples, split):
    """Per-sample pixel MSE to the nearest image of a catalog split."""
    bank = tg.catalog(split)
    err = (samples.detach().clamp(-1, 1)[:, None] - bank["x"][None]).pow(2).mean(dim=(2, 3, 4))
    return err.min(dim=1).values, err.argmin(dim=1)


def ascii16(img):
    """One 16x16 image (values in [-1, 1]) as ten-level ASCII art."""
    chars = " .:-=+*#%@"
    grid = img.detach().reshape(tg.RESOLUTION, tg.RESOLUTION).clamp(-1, 1)
    lines = []
    for row in grid:
        q = ((row + 1) * 0.5 * (len(chars) - 1)).round().to(torch.int64)
        lines.append("".join(chars[int(i)] for i in q))
    return "\n".join(lines)


def b64_gray(img):
    """One 16x16 image in [-1, 1] as 256 base64 chars (0-255 grayscale), for data.js."""
    import base64
    u8 = ((img.detach().reshape(-1).clamp(-1, 1) + 1) * 127.5).round().to(torch.uint8)
    return base64.b64encode(u8.numpy().tobytes()).decode("ascii")
