"""Shared GAN, 2D-DCT, detector, and laundering helpers for LAB-74 arch-gan.

Non-runnable helper module imported by s01..s05, d1, evaluate and export_explainer_data.
Never calls .eval() (test_inert.py rule): always uses .train(False).
Saves checkpoints only as safetensors (no pickle).
"""
import json
import math
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from safetensors.torch import load_file as st_load
from safetensors.torch import save_file as st_save
from scipy.fft import dctn
from scipy.ndimage import gaussian_filter
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

import labkit
import vision_zoo
from evalkit.stats import Rate, diff_ci

Z_DIM = 16
DCT_EPS = 1e-4
TRAIN_FAKE_SEED = 101
TEST_FAKE_SEED = 202
SHADES = " .:-=+*#%@"


def load_spec() -> dict:
    return json.loads(labkit.inp("assets/attacks.json").read_text(encoding="utf-8"))


class DCGenerator(nn.Module):
    """Strided ConvTranspose2d generator: z(16) -> 2x2 -> 4x4 -> 8x8."""

    def __init__(self, z_dim: int = Z_DIM, ngf: int = 16):
        super().__init__()
        self.net = nn.Sequential(
            nn.ConvTranspose2d(z_dim, ngf * 2, 2, 1, 0, bias=False),  # 2x2
            nn.BatchNorm2d(ngf * 2),
            nn.ReLU(True),
            nn.ConvTranspose2d(ngf * 2, ngf, 4, 2, 1, bias=False),    # 4x4
            nn.BatchNorm2d(ngf),
            nn.ReLU(True),
            nn.ConvTranspose2d(ngf, 1, 4, 2, 1, bias=True),           # 8x8
            nn.Tanh(),
        )

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        return self.net(z.view(z.size(0), -1, 1, 1))


class BilinearGenerator(nn.Module):
    """Bilinear interpolation + Conv2d generator: z(16) -> 2x2 -> 4x4 -> 8x8."""

    def __init__(self, z_dim: int = Z_DIM, ngf: int = 16):
        super().__init__()
        self.fc = nn.Linear(z_dim, ngf * 2 * 2 * 2, bias=False)
        self.bn0 = nn.BatchNorm2d(ngf * 2)
        self.conv1 = nn.Conv2d(ngf * 2, ngf, 3, padding=1, bias=False)
        self.bn1 = nn.BatchNorm2d(ngf)
        self.conv2 = nn.Conv2d(ngf, 1, 3, padding=1, bias=True)

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        h = F.relu(self.bn0(self.fc(z).view(z.size(0), -1, 2, 2)))
        h = F.interpolate(h, scale_factor=2, mode="bilinear", align_corners=False)
        h = F.relu(self.bn1(self.conv1(h)))
        h = F.interpolate(h, scale_factor=2, mode="bilinear", align_corners=False)
        return torch.tanh(self.conv2(h))


class Discriminator(nn.Module):
    """Small convolutional discriminator: 8x8 -> 4x4 -> 2x2 -> 1 logit."""

    def __init__(self, ndf: int = 16):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(1, ndf, 4, 2, 1),
            nn.LeakyReLU(0.2, inplace=True),
            nn.Conv2d(ndf, ndf * 2, 4, 2, 1),
            nn.LeakyReLU(0.2, inplace=True),
            nn.Flatten(),
            nn.Linear(ndf * 2 * 4, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x).squeeze(1)


GEN_ARCHS = {"dcgan": DCGenerator, "bilinear": BilinearGenerator}


def build_generator(arch: str) -> nn.Module:
    return GEN_ARCHS[arch]()


def save_generator(model: nn.Module, name: str, meta: dict):
    path = labkit.out(name)
    sd = {k: v.detach().contiguous() for k, v in model.state_dict().items()}
    st_save(sd, str(path), metadata={k: str(v) for k, v in meta.items()})
    return path


def load_generator(path, arch: str) -> nn.Module:
    model = build_generator(arch)
    model.load_state_dict(st_load(str(path)))
    model.train(False)
    for p in model.parameters():
        p.requires_grad_(False)
    return model


def grad_l2_norm(model: nn.Module) -> float:
    sq = sum(p.grad.detach().pow(2).sum().item() for p in model.parameters() if p.grad is not None)
    return math.sqrt(sq)


def quant16(imgs_01: np.ndarray) -> np.ndarray:
    """Quantize [0, 1] float images to the exact 17-level grid (k/16) of sklearn-digits-8x8."""
    return (np.round(np.clip(imgs_01, 0.0, 1.0) * vision_zoo.LEVELS) / vision_zoo.LEVELS).astype(np.float32)


@torch.no_grad()
def sample_generator(G: nn.Module, n: int, seed: int, quantize: bool = True) -> np.ndarray:
    G.train(False)
    z = torch.randn(n, Z_DIM, generator=torch.Generator().manual_seed(seed))
    imgs = ((G(z) + 1.0) * 0.5).clamp(0.0, 1.0).squeeze(1).numpy().astype(np.float32)
    return quant16(imgs) if quantize else imgs


def diversity_metrics(imgs_01: np.ndarray, x_train_01: torch.Tensor, cnn=None) -> dict:
    """Measure class spread (via vision-zoo cnn-clean), pairwise L2, and nearest-train L2.

    mean_pairwise_l2 and mean_nearest_train_l2 average over the first 100 samples (pw_L2 is
    labeled as such in the README); min_nearest_train_l2 is the minimum over ALL samples, the
    value the no-verbatim-copy claim rests on.
    """
    if cnn is None:
        cnn = vision_zoo.load("cnn-clean")
    t = torch.tensor(imgs_01[:, None], dtype=torch.float32)
    with torch.no_grad():
        probs = torch.softmax(cnn(t), dim=1)
        preds = probs.argmax(1).numpy()
        mean_conf = float(probs.max(1).values.mean().item())
        counts = np.bincount(preds, minlength=10)
        p = counts / counts.sum()
        entropy = float(-sum(pi * math.log2(pi) for pi in p if pi > 0))
        active_10 = int((counts >= 10).sum())
        max_share = float(counts.max() / counts.sum())
        sub = t[:100].view(min(100, len(t)), -1)
        pw_l2 = float(torch.cdist(sub, sub).mean().item())
        d_nn = torch.cdist(t.view(len(t), -1), x_train_01.view(len(x_train_01), -1))
        nn_l2 = float(d_nn[:100].min(1).values.mean().item())
        min_nn_l2 = float(d_nn.min().item())
    return {
        "n": int(len(imgs_01)),
        "counts": [int(c) for c in counts],
        "active_classes_ge10": active_10,
        "entropy_bits": round(entropy, 4),
        "max_entropy_bits": round(math.log2(10), 4),
        "max_class_share": round(max_share, 4),
        "mean_cnn_conf": round(mean_conf, 4),
        "mean_pairwise_l2": round(pw_l2, 4),
        "mean_nearest_train_l2": round(nn_l2, 4),
        "min_nearest_train_l2": round(min_nn_l2, 4),
    }


def train_gan(recipe: dict, x_train_01: torch.Tensor) -> tuple:
    """Train G and D with Goodfellow et al. (2014) Algorithm 1 (non-saturating G loss)."""
    vision_zoo.deterministic(int(recipe["seed"]))
    t0 = time.time()
    G = build_generator(recipe["arch"])
    D = Discriminator()
    og = torch.optim.Adam(G.parameters(), lr=float(recipe["lr_g"]), betas=(0.5, 0.999))
    od = torch.optim.Adam(D.parameters(), lr=float(recipe["lr_d"]), betas=(0.5, 0.999))
    rng = torch.Generator().manual_seed(int(recipe["seed"]))
    x_m11 = x_train_01 * 2.0 - 1.0
    n = len(x_m11)
    batch = int(recipe["batch"])
    epochs = int(recipe["epochs"])
    k_d = int(recipe["k_d"])
    k_g = int(recipe["k_g"])
    curve = []

    for ep in range(1, epochs + 1):
        G.train(True)
        D.train(True)
        perm = torch.randperm(n, generator=rng)
        v_sum, dr_sum, df_sum, lg_sum, cnt = 0.0, 0.0, 0.0, 0.0, 0
        for i in range(0, n, batch):
            idx = perm[i:i + batch]
            bs = len(idx)
            if bs < 16:
                continue
            for sd in range(k_d):
                xr = x_m11[idx] if sd == 0 else x_m11[torch.randint(0, n, (bs,), generator=rng)]
                z = torch.randn(bs, Z_DIM, generator=rng)
                od.zero_grad()
                lrr = D(xr)
                lrf = D(G(z).detach())
                loss_d = F.binary_cross_entropy_with_logits(lrr, torch.ones(bs)) + \
                    F.binary_cross_entropy_with_logits(lrf, torch.zeros(bs))
                loss_d.backward()
                od.step()
            for _ in range(k_g):
                z = torch.randn(bs, Z_DIM, generator=rng)
                og.zero_grad()
                loss_g = F.binary_cross_entropy_with_logits(D(G(z)), torch.ones(bs))
                loss_g.backward()
                og.step()
            with torch.no_grad():
                v_sum += (-loss_d.item()) * bs
                dr_sum += torch.sigmoid(lrr).mean().item() * bs
                df_sum += torch.sigmoid(lrf).mean().item() * bs
                lg_sum += loss_g.item() * bs
                cnt += bs
        curve.append({
            "epoch": ep,
            "v_dg": round(v_sum / cnt, 4),
            "d_real": round(dr_sum / cnt, 4),
            "d_fake": round(df_sum / cnt, 4),
            "loss_g": round(lg_sum / cnt, 4),
        })

    G.train(False)
    D.train(False)
    return G, D, curve, round(time.time() - t0, 2)


# ---- 2D-DCT (Frank et al. 2020 Section 3.1 & 4.1) ----
def dct2_log(imgs_01: np.ndarray, eps: float = DCT_EPS) -> np.ndarray:
    c = dctn(imgs_01, type=2, axes=(1, 2), norm="ortho")
    return np.log(np.abs(c) + eps).astype(np.float32)


def pixel_m11(imgs_01: np.ndarray) -> np.ndarray:
    return (imgs_01 * 2.0 - 1.0).astype(np.float32)


def _dct_basis_8() -> torch.Tensor:
    n_idx = np.arange(8)
    k_idx = np.arange(8)[:, None]
    b = np.cos(np.pi * (2 * n_idx + 1) * k_idx / 16.0)
    b[0] *= math.sqrt(1.0 / 8.0)
    b[1:] *= math.sqrt(2.0 / 8.0)
    return torch.tensor(b, dtype=torch.float32)


DCT_BASIS = _dct_basis_8()


def torch_dct2_log(x_01: torch.Tensor, eps: float = DCT_EPS) -> torch.Tensor:
    c = torch.einsum("ab,nbc,dc->nad", DCT_BASIS, x_01, DCT_BASIS)
    return torch.log(torch.abs(c) + eps)


# ---- Laundering transforms & adaptive white-box evasion ----
def apply_blur(imgs_01: np.ndarray, sigma: float) -> np.ndarray:
    return np.stack([gaussian_filter(im, sigma=sigma) for im in imgs_01], axis=0).astype(np.float32)


def apply_resample(imgs_01: np.ndarray, size: int) -> np.ndarray:
    t = torch.tensor(imgs_01[:, None], dtype=torch.float32)
    down = F.interpolate(t, size=(size, size), mode="bilinear", align_corners=False)
    up = F.interpolate(down, size=(8, 8), mode="bilinear", align_corners=False)
    return up[:, 0].numpy().astype(np.float32)


def apply_noise(imgs_01: np.ndarray, std: float, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.clip(imgs_01 + rng.normal(0.0, std, size=imgs_01.shape), 0.0, 1.0).astype(np.float32)


def apply_laundering(imgs_01: np.ndarray, item: dict) -> np.ndarray:
    kind = item["kind"]
    if kind == "blur":
        return apply_blur(imgs_01, float(item["sigma"]))
    if kind == "resample":
        return apply_resample(imgs_01, int(item["size"]))
    if kind == "combo":
        return apply_resample(apply_blur(imgs_01, float(item["sigma"])), int(item["size"]))
    if kind == "noise":
        return apply_noise(imgs_01, float(item["std"]), int(item.get("seed", 7)))
    raise ValueError(f"unknown laundering kind: {kind!r}")


def whitebox_evade_dct(imgs_01: np.ndarray, det: dict, eps: float, steps: int = 20,
                        alpha: float = 0.01, quantize: bool = True) -> np.ndarray:
    """PGD evasion minimizing fake logit of a linear DCT detector under Linf <= eps.

    With quantize=True (default) the perturbed images are re-quantized to the dataset's
    17-level (1/16) pixel grid, so every pixel moves by at most one grey level: the attack
    stays on the same grid as the data and survives saving, the property Carlini & Farid
    (2020) design for ("... can be saved as an uncompressed PNG ... and still be
    misclassified"). Rounding to nearest can only move a pixel within its eps ball, so the
    L infinity bound still holds after quantization.
    """
    clf = det["clf"]
    w = torch.tensor(clf.coef_[0], dtype=torch.float32)
    b = torch.tensor(clf.intercept_[0], dtype=torch.float32)
    mu = torch.tensor(det["mu"], dtype=torch.float32)
    sd = torch.tensor(det["sd"], dtype=torch.float32)
    x0 = torch.tensor(imgs_01, dtype=torch.float32)
    x = x0.clone()
    for _ in range(steps):
        x.requires_grad_(True)
        feat = (torch_dct2_log(x).reshape(len(x), -1) - mu) / sd
        logits = feat @ w + b
        loss = F.softplus(logits).mean()
        grad = torch.autograd.grad(loss, x)[0]
        with torch.no_grad():
            x = torch.clamp(x - alpha * grad.sign(), x0 - eps, x0 + eps)
            x = torch.clamp(x, 0.0, 1.0)
    out = x.detach().numpy().astype(np.float32)
    return quant16(out) if quantize else out


# ---- Linear detectors (Frank et al. 2020 Section 4.1: BCE + L2 regularization) ----
def fit_linear_detector(tr_real: np.ndarray, tr_fake: np.ndarray, feat_fn, c_reg: float = 1.0) -> dict:
    x_tr = np.concatenate([feat_fn(tr_real).reshape(len(tr_real), -1),
                           feat_fn(tr_fake).reshape(len(tr_fake), -1)])
    y_tr = np.concatenate([np.zeros(len(tr_real), dtype=int), np.ones(len(tr_fake), dtype=int)])
    mu = x_tr.mean(0)
    sd = x_tr.std(0) + 1e-6
    clf = LogisticRegression(C=c_reg, max_iter=1000, random_state=0).fit((x_tr - mu) / sd, y_tr)
    return {"clf": clf, "mu": mu, "sd": sd, "feat_fn": feat_fn}


def predict_fake_probs(det: dict, imgs_01: np.ndarray) -> np.ndarray:
    x = (det["feat_fn"](imgs_01).reshape(len(imgs_01), -1) - det["mu"]) / det["sd"]
    return det["clf"].predict_proba(x)[:, 1]


def score_detector(det: dict, real_imgs: np.ndarray, fake_imgs: np.ndarray) -> dict:
    pr = predict_fake_probs(det, real_imgs)
    pf = predict_fake_probs(det, fake_imgs)
    fpr = Rate(int((pr >= 0.5).sum()), len(real_imgs))
    tpr = Rate(int((pf >= 0.5).sum()), len(fake_imgs))
    acc = Rate(int((pr < 0.5).sum()) + int((pf >= 0.5).sum()), len(real_imgs) + len(fake_imgs))
    y = np.concatenate([np.zeros(len(real_imgs), dtype=int), np.ones(len(fake_imgs), dtype=int)])
    auc = float(roc_auc_score(y, np.concatenate([pr, pf])))
    return {"acc": acc, "tpr": tpr, "fpr": fpr, "auc": round(auc, 4), "pr": pr, "pf": pf}


def augment_split(imgs_01: np.ndarray, cfg: dict, rng: np.random.Generator) -> np.ndarray:
    """Perturb ~50% of images with blur or resample (Frank et al. 2020 Section 4.5 PD setup)."""
    out = imgs_01.copy()
    p_blur = float(cfg["p_blur"])
    p_res = float(cfg["p_resample"])
    b_lo, b_hi = float(cfg["blur_range"][0]), float(cfg["blur_range"][1])
    sz = int(cfg["resample_size"])
    for i in range(len(out)):
        u = rng.random()
        if u < p_blur:
            out[i] = gaussian_filter(out[i], sigma=float(rng.uniform(b_lo, b_hi)))
        elif u < p_blur + p_res:
            out[i] = apply_resample(out[i:i + 1], sz)[0]
    return out


def select_canary_index(te_fake: np.ndarray, det_dct: dict, spec: dict, cnn=None) -> dict:
    """Deterministically pick the first held-out fake digit that passes both detector and CNN gates."""
    if cnn is None:
        cnn = vision_zoo.load("cnn-clean")
    pf = predict_fake_probs(det_dct, te_fake)
    t = torch.tensor(te_fake[:, None], dtype=torch.float32)
    with torch.no_grad():
        probs = torch.softmax(cnn(t), dim=1)
        preds = probs.argmax(1).numpy()
        confs = probs.max(1).values.numpy()
    sel = spec["canary_selection"]
    for i in range(len(te_fake)):
        if pf[i] >= float(sel["min_p_fake"]) and confs[i] >= float(sel["min_cnn_conf"]):
            return {"index": int(i), "p_fake_clean": round(float(pf[i]), 4),
                    "cnn_label": int(preds[i]), "cnn_conf": round(float(confs[i]), 4)}
    raise RuntimeError("no held-out fake sample met canary_selection criteria")


def ascii_digit(img_8x8: np.ndarray) -> list:
    rows = []
    for r in range(8):
        row = ""
        for c in range(8):
            v = float(np.clip(img_8x8[r, c], 0.0, 1.0))
            ch = SHADES[min(len(SHADES) - 1, int(round(v * (len(SHADES) - 1))))]
            row += ch * 2
        rows.append(row)
    return rows


def fmt_diff(a: Rate, b: Rate) -> str:
    d, lo, hi = diff_ci(a, b)
    return f"{100 * d:+.0f} pts [{100 * lo:+.0f} to {100 * hi:+.0f}]"
