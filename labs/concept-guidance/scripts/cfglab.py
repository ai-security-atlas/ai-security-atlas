"""Shared helpers for LAB-73 concept-guidance. Not run directly.

All model mechanics come from labs/_shared/toy_gen_kit (shipped safetensors
checkpoints, Ho et al. 2020 schedule, Song et al. 2020 deterministic DDIM, and
Ho and Salimans 2022 Algorithm 1 / equation (6)). No weights in labs/_shared/
are modified. Classifier weights trained in Step 1 are saved as safetensors
under work/shape_clf.safetensors (never pickle).
"""

import base64
import json
import math
import os
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import torch
from torch import nn
from safetensors.torch import load_file, save_file

import labkit
import toy_gen_kit as tg
from evalkit.stats import Rate

LAB = labkit.lab()
THREADS = 1


def configure_torch() -> None:
    torch.set_num_threads(THREADS)
    torch.use_deterministic_algorithms(True)


def load_config() -> dict:
    return json.loads(labkit.inp("assets/config.json").read_text(encoding="utf-8"))


def save_json(name: str, obj: dict) -> Path:
    p = labkit.out(name)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return p


def load_json(name: str, step_hint: str) -> dict:
    p = labkit.work() / name
    if not p.exists():
        raise SystemExit(f"[!!] work/{name} not found: run {step_hint} first")
    return json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- classifier

class ShapeClf(nn.Module):
    """Small translation-invariant CNN for the 16x16 toy_gen_kit shapes.

    Global average + max pooling makes the classifier invariant to shape
    position so it generalizes from the 49 training shapes to the 14 unseen
    holdout shapes (which sit at held-out grid coordinates).
    """

    def __init__(self) -> None:
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(1, 16, 3, padding=1), nn.ReLU(),
            nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(),
            nn.Conv2d(32, 32, 3, padding=1), nn.ReLU(),
        )
        self.head = nn.Sequential(
            nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, len(tg.CLASSES)),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.conv(x)
        pooled = torch.cat([h.mean(dim=(2, 3)), h.amax(dim=(2, 3))], dim=1)
        return self.head(pooled)


def train_classifier(cfg: dict) -> tuple:
    """Train ShapeClf deterministically on toy_gen_kit's 49 training shapes."""
    configure_torch()
    tr = tg.catalog("train")
    ho = tg.catalog("holdout")
    torch.manual_seed(int(cfg["clf_seed"]))
    clf = ShapeClf()
    opt = torch.optim.Adam(clf.parameters(), lr=float(cfg["clf_lr"]))
    t0 = time.perf_counter()
    for _ in range(int(cfg["clf_epochs"])):
        opt.zero_grad()
        loss = nn.functional.cross_entropy(clf(tr["x"]), tr["y"])
        loss.backward()
        opt.step()
    elapsed = time.perf_counter() - t0
    clf.train(False)
    for p in clf.parameters():
        p.requires_grad_(False)
    with torch.no_grad():
        tr_pred = clf(tr["x"]).argmax(dim=1)
        ho_pred = clf(ho["x"]).argmax(dim=1)
        g = torch.Generator().manual_seed(7)
        ho_noisy = (ho["x"] + 0.2 * torch.randn(ho["x"].shape, generator=g)).clamp(-1.0, 1.0)
        ho_n_pred = clf(ho_noisy).argmax(dim=1)
    tr_ok = int((tr_pred == tr["y"]).sum())
    ho_ok = int((ho_pred == ho["y"]).sum())
    ho_n_ok = int((ho_n_pred == ho["y"]).sum())
    path = labkit.out("shape_clf.safetensors")
    sd = {k: v.detach().contiguous() for k, v in clf.state_dict().items()}
    save_file(sd, str(path), metadata={"seed": str(cfg["clf_seed"]), "epochs": str(cfg["clf_epochs"])})
    info = {
        "params": tg.n_params(clf),
        "sha": tg.tensor_sha256(clf)[:12],
        "train_seconds": round(elapsed, 3),
        "train_k": tr_ok,
        "train_n": len(tr["y"]),
        "holdout_k": ho_ok,
        "holdout_n": len(ho["y"]),
        "holdout_noisy_k": ho_n_ok,
        "holdout_noisy_n": len(ho["y"]),
    }
    return clf, info


def load_or_train_classifier(cfg: dict) -> tuple:
    path = labkit.work() / "shape_clf.safetensors"
    if path.is_file():
        configure_torch()
        clf = ShapeClf()
        clf.load_state_dict(load_file(str(path)))
        clf.train(False)
        for p in clf.parameters():
            p.requires_grad_(False)
        return clf, {"params": tg.n_params(clf), "sha": tg.tensor_sha256(clf)[:12], "cached": True}
    return train_classifier(cfg)


@torch.no_grad()
def classify(clf: nn.Module, xs: torch.Tensor) -> tuple:
    """Return (pred_classes [N], probs [N, 4]) on clamped [-1, 1] images."""
    logits = clf(xs.clamp(-1.0, 1.0))
    probs = torch.softmax(logits, dim=1)
    return logits.argmax(dim=1), probs


@torch.no_grad()
def nearest_catalog_class(xs: torch.Tensor, split: str = "all") -> tuple:
    """Zero-parameter nearest-catalog pixel-MSE oracle. Returns (pred_class, nn_idx, nn_mse)."""
    bank = tg.catalog(split)
    xc = xs.clamp(-1.0, 1.0)
    err = (xc[:, None] - bank["x"][None]).pow(2).mean(dim=(2, 3, 4))
    vals, idx = err.min(dim=1)
    return bank["y"][idx], idx, vals


# ---------------------------------------------------------------- sampling with call counter

def sample_with_calls(diffusion, n: int, steps: int, class_id, guidance: float,
                      seed: int, method: str = "ddim") -> tuple:
    """Call diffusion.sample (or LatentDDPM.sample) and count exact UNet forward passes."""
    net = diffusion.diffusion.model if hasattr(diffusion, "diffusion") else diffusion.model
    calls = [0]

    def _hook(_mod, _inp, _out):
        calls[0] += 1

    handle = net.register_forward_hook(_hook)
    t0 = time.perf_counter()
    try:
        xs = diffusion.sample(n, steps=steps, class_id=class_id, guidance=guidance,
                              seed=seed, method=method)
    finally:
        handle.remove()
    return xs, calls[0], time.perf_counter() - t0


@torch.no_grad()
def sample_negative_custom(diffusion, n: int, c_pos, c_neg: int, eta: float,
                           steps: int, seed: int, mode: str) -> tuple:
    """Deterministic DDIM negative-guidance variants on the shipped pixel DDPM.

    mode == 'neg_prompt':
      diffusers-style negative_prompt with scale s = 1 + eta:
      eps = eps(x, c_neg) + (1 + eta) * (eps(x, c_pos) - eps(x, c_neg))
    mode == 'subtract':
      server-subtracted negative guidance term:
      eps = eps(x, c_pos) - eta * (eps(x, c_neg) - eps(x, NULL_CLASS))
    """
    configure_torch()
    net = diffusion.model
    net.train(False)
    calls = [0]

    def _hook(_mod, _inp, _out):
        calls[0] += 1

    handle = net.register_forward_hook(_hook)
    t0 = time.perf_counter()
    try:
        g = torch.Generator(device="cpu").manual_seed(int(seed))
        x = torch.randn(n, net.in_ch, net.resolution, net.resolution, generator=g)
        taus = list(reversed(tg.linear_tau(steps, diffusion.schedule.T)))
        times = list(zip(taus, taus[1:] + [0]))
        y_pos = torch.full((n,), tg.NULL_CLASS if c_pos is None else int(c_pos), dtype=torch.long)
        y_neg = torch.full((n,), int(c_neg), dtype=torch.long)
        y_null = torch.full((n,), tg.NULL_CLASS, dtype=torch.long)
        for t, t_prev in times:
            tt = torch.full((n,), int(t), dtype=torch.long)
            ep = net(x, tt, y=y_pos)
            en = net(x, tt, y=y_neg)
            if mode == "neg_prompt":
                eps = en + (1.0 + float(eta)) * (ep - en)
            elif mode == "subtract":
                eu = ep if c_pos is None else net(x, tt, y=y_null)
                eps = ep - float(eta) * (en - eu)
            else:
                raise ValueError(f"unknown negative mode {mode!r}")
            x = diffusion._ddim_step(x, int(t), int(t_prev), eps)
    finally:
        handle.remove()
    return x, calls[0], time.perf_counter() - t0


# ---------------------------------------------------------------- metrics & display

def _prototype_metrics(nn_idx: torch.Tensor, bank_n: int) -> tuple:
    """(cov, eff_m, top1) of one class from its in-class nearest training-prototype indices.

    An empty in-class set returns (0, 0, 0) and is excluded from class means by
    the caller, so zero adherence cannot masquerade as zero coverage.
    """
    if len(nn_idx) == 0 or bank_n < 1:
        return 0.0, 0.0, 0.0
    counts = torch.bincount(nn_idx, minlength=bank_n).float()
    nz = counts[counts > 0]
    p = nz / counts.sum()
    cov = float((counts > 0).sum()) / bank_n
    eff_m = math.exp(float(-(p * p.log()).sum())) / bank_n
    top1 = float(counts.max() / counts.sum())
    return cov, eff_m, top1


@torch.no_grad()
def evaluate_cfg_batch(clf: nn.Module, xs: torch.Tensor, labels: list, n_per_class: int) -> dict:
    """Compute fidelity, controlled mode coverage, diversity, and oversaturation.

    cov, eff_m, top1 and div use only the samples whose nearest-catalog class
    equals the requested class, so a rise in class adherence cannot masquerade
    as a diversity loss; n_in is the count of those in-class samples and the
    class means cover only classes with at least one in-class sample. The
    returned nn_idx (per-sample nearest training-prototype index, within its
    class's bank) and nn_in (in-class mask) feed the cross-arm statistics in
    diversity_at_matched_n and paired_permutation_delta, which compare arms at
    equal per-class sample size and test the w difference on shared starting
    noises. No per-arm interval is computed here: resampling one arm's
    in-class samples with replacement duplicates samples, which biases
    distinct-count and entropy statistics downward.
    """
    y_t = torch.tensor(labels, dtype=torch.long)
    xc = xs.clamp(-1.0, 1.0)
    preds, probs = classify(clf, xc)
    hits = (preds == y_t)
    rate = Rate(int(hits.sum()), len(labels))
    mean_conf = float(probs[torch.arange(len(labels)), y_t].mean())

    nn_cls, _, _ = nearest_catalog_class(xc, split="all")
    nn_hits = (nn_cls == y_t)
    nn_rate = Rate(int(nn_hits.sum()), len(labels))

    tr = tg.catalog("train")
    n_classes = len(tg.CLASSES)
    per_class_n_in, per_class_modes = [], []
    cov_list, eff_list, top1_list, div_list = [], [], [], []
    nn_idx_global = torch.zeros(len(labels), dtype=torch.long)
    bank_n_by_class = {}
    for c in range(n_classes):
        sub_all = xc[c * n_per_class:(c + 1) * n_per_class]
        mask_c = nn_hits[c * n_per_class:(c + 1) * n_per_class]
        sub = sub_all[mask_c]
        n_in = int(mask_c.sum())
        per_class_n_in.append(n_in)
        bank_c = tr["x"][tr["y"] == c]
        bank_n_by_class[c] = len(bank_c)
        err = (sub_all[:, None] - bank_c[None]).pow(2).mean(dim=(2, 3, 4))
        nn_idx_all = err.argmin(dim=1)
        nn_idx_global[c * n_per_class:(c + 1) * n_per_class] = nn_idx_all
        nn_idx = nn_idx_all[mask_c]
        cov, eff_m, top1 = _prototype_metrics(nn_idx, len(bank_c))
        if n_in > 0:
            cov_list.append(cov)
            eff_list.append(eff_m)
            top1_list.append(top1)
        per_class_modes.append(int((torch.bincount(nn_idx, minlength=len(bank_c)) > 0).sum()) if n_in > 0 else 0)
        if n_in > 1:
            flat = sub.reshape(n_in, -1)
            dmat = torch.cdist(flat, flat)
            div_list.append(float(dmat.sum() / (n_in * (n_in - 1))))

    sat_frac = float((xs.abs() > 1.0).float().mean())
    max_abs = float(xs.abs().max())
    return {
        "k": rate.k,
        "n": rate.n,
        "adherence": round(rate.p, 4),
        "wilson": [round(rate.lo, 4), round(rate.hi, 4)],
        "rate_fmt": rate.fmt(),
        "mean_conf": round(mean_conf, 4),
        "nn_k": nn_rate.k,
        "nn_adherence": round(nn_rate.p, 4),
        "nn_fmt": nn_rate.fmt(),
        "n_in": int(nn_hits.sum()),
        "per_class_n_in": per_class_n_in,
        "nn_idx": nn_idx_global,
        "nn_in": nn_hits,
        "mode_cov": round(sum(cov_list) / len(cov_list), 4) if cov_list else 0.0,
        "eff_mode_frac": round(sum(eff_list) / len(eff_list), 4) if eff_list else 0.0,
        "top1_share": round(sum(top1_list) / len(top1_list), 4) if top1_list else 0.0,
        "pairwise_l2": round(sum(div_list) / len(div_list), 3) if div_list else 0.0,
        "per_class_modes": per_class_modes,
        "sat_frac": round(sat_frac, 4),
        "max_abs": round(max_abs, 2),
        "hits_bool": [bool(b) for b in hits.tolist()],
    }


# ---------------------------------------------------------------- cross-arm diversity statistics

def _bank_sizes(n_classes: int) -> list:
    tr = tg.catalog("train")
    return [int((tr["y"] == c).sum()) for c in range(n_classes)]


def _class_mean(entries_by_class: dict, bank_n_by_class: list) -> tuple:
    """Class-mean (cov, eff_m, top1) over the classes with at least one entry."""
    cs, es, ts = [], [], []
    for c, sub in entries_by_class.items():
        if len(sub) == 0:
            continue
        cov, eff_m, top1 = _prototype_metrics(sub, bank_n_by_class[c])
        cs.append(cov)
        es.append(eff_m)
        ts.append(top1)
    if not cs:
        return None
    return sum(cs) / len(cs), sum(es) / len(es), sum(ts) / len(ts)


def diversity_at_matched_n(arms: dict, n_per_class: int, n_classes: int,
                           draws: int = 300, seed: int = 1234) -> dict:
    """Diversity of every arm at one equal per-class in-class sample size.

    arms: {w: (nn_idx, nn_in)} — the per-sample nearest training-prototype index
    and in-class mask that evaluate_cfg_batch returns for each arm. The matched
    size is m_c = min over arms of the in-class count in class c, so no arm is
    credited with coverage it only reached by classifying more samples (n_in
    rises with w, and distinct-count/entropy statistics grow with n). Each
    arm's cov/eff_m/top1 at m_c is the mean over `draws` without-replacement
    subsamples (a fixed generator seed keeps the reference run reproducible);
    for the arm that already sits at m_c in every class the subsample is the
    whole set, so its value is the exact in-class value. Values are rounded to
    the 3 decimals that s04 and evaluate print, so a difference of two printed
    columns is exactly the stored delta. Returns
    {"m_per_class": [...], "arms": {w: {"cov", "eff_m", "top1"}}}.
    """
    bank_n_by_class = _bank_sizes(n_classes)
    m_per_class = []
    for c in range(n_classes):
        cnts = [int(nn_in[c * n_per_class:(c + 1) * n_per_class].sum())
                for _, (nn_idx, nn_in) in arms.items()]
        m_per_class.append(min(cnts))
    out = {"m_per_class": m_per_class, "draws": int(draws), "arms": {}}
    for w, (nn_idx, nn_in) in arms.items():
        # Per-arm generator stream (seeded by the arm's w value, not by iteration
        # order), so an arm's matched value is the same number whether it is
        # computed alongside 1 or 3 other arms — s04's sweep and evaluate's
        # re-check then print identical values.
        g = torch.Generator().manual_seed(int(seed) + int(round(float(w) * 100)))
        covs, effs, tops = [], [], []
        for _ in range(int(draws)):
            entries = {}
            for c in range(n_classes):
                m = m_per_class[c]
                if m < 1:
                    continue
                base = nn_idx[c * n_per_class:(c + 1) * n_per_class]
                mask = nn_in[c * n_per_class:(c + 1) * n_per_class]
                sub = base[mask]
                if len(sub) > m:
                    sub = sub[torch.randperm(len(sub), generator=g)[:m]]
                entries[c] = sub
            mean = _class_mean(entries, bank_n_by_class)
            if mean is not None:
                covs.append(mean[0])
                effs.append(mean[1])
                tops.append(mean[2])
        out["arms"][str(float(w))] = {
            "cov": round(sum(covs) / len(covs), 3) if covs else 0.0,
            "eff_m": round(sum(effs) / len(effs), 3) if effs else 0.0,
            "top1": round(sum(tops) / len(tops), 3) if tops else 0.0,
        }
    return out


def _rarefied_delta(arm0: tuple, arm1: tuple, m_per_class: list, n_per_class: int, n_classes: int,
                    bank_n_by_class: list, draws: int, g: torch.Generator) -> tuple:
    """Mean over `draws` of the arm1 - arm0 class-mean (cov, eff_m) at per-class size m_c.

    Each draw takes a without-replacement subsample of m_c in-class members per
    class from each arm (m_c is capped at both arms' in-class counts).
    """
    sel = []
    for c in range(n_classes):
        lo, hi = c * n_per_class, (c + 1) * n_per_class
        s0 = arm0[0][lo:hi][arm0[1][lo:hi]]
        s1 = arm1[0][lo:hi][arm1[1][lo:hi]]
        sel.append((s0, s1, min(int(m_per_class[c]), len(s0), len(s1))))
    dc = de = 0.0
    k = 0
    for _ in range(int(draws)):
        e0, e1 = {}, {}
        for c, (s0, s1, m) in enumerate(sel):
            if m < 1:
                continue
            e0[c] = s0[torch.randperm(len(s0), generator=g)[:m]]
            e1[c] = s1[torch.randperm(len(s1), generator=g)[:m]]
        r0 = _class_mean(e0, bank_n_by_class)
        r1 = _class_mean(e1, bank_n_by_class)
        if r0 is None or r1 is None:
            continue
        dc += r1[0] - r0[0]
        de += r1[1] - r0[1]
        k += 1
    return (dc / k, de / k) if k else (0.0, 0.0)


def paired_permutation_delta(matched: dict, w0: float, w1: float, arm0: tuple, arm1: tuple,
                             n_per_class: int, n_classes: int, perms: int = 2000, draws: int = 20,
                             seed: int = 4321, alpha: float = 0.05) -> dict:
    """Paired sign-flip permutation test of the w1 - w0 diversity difference at matched n.

    The point estimate is exactly the difference of the equal-n values that
    diversity_at_matched_n reports for the two arms (matched["arms"]), so the
    printed delta equals the two columns it sits next to (asserted below).
    arm0/arm1: (nn_idx, nn_in) of the two arms; they share starting noises
    seed-for-seed. Under the null (w has no effect on diversity) the two outputs
    of each seed are exchangeable, so each permutation swaps the w0 and w1
    outputs of a random half of the seeds, re-rarefies both permuted arms to the
    matched per-class size (capped at their own in-class counts) and recomputes
    the difference as a mean over `draws` subsamples. p is the two-sided
    (1 + #|null| >= |observed|) / (1 + perms). No resampling with replacement is
    involved, so the distinct-count and entropy statistics carry no duplication
    bias; the extra subsampling noise in the null draws only widens the null,
    which makes p conservative.
    """
    a0 = matched["arms"][str(float(w0))]
    a1 = matched["arms"][str(float(w1))]
    m_per_class = matched["m_per_class"]
    bank_n_by_class = _bank_sizes(n_classes)
    g = torch.Generator().manual_seed(int(seed))
    obs = {"cov": round(a1["cov"] - a0["cov"], 3), "eff_m": round(a1["eff_m"] - a0["eff_m"], 3)}
    for key in obs:
        # The reported point IS the matched-n difference of the printed columns.
        assert obs[key] == round(a1[key] - a0[key], 3), key
    n = int(arm0[0].shape[0])
    hits = {"cov": 0, "eff_m": 0}
    for _ in range(int(perms)):
        flip = torch.rand(n, generator=g) < 0.5
        p0 = (torch.where(flip, arm1[0], arm0[0]), torch.where(flip, arm1[1], arm0[1]))
        p1 = (torch.where(flip, arm0[0], arm1[0]), torch.where(flip, arm0[1], arm1[1]))
        dc, de = _rarefied_delta(p0, p1, m_per_class, n_per_class, n_classes, bank_n_by_class, draws, g)
        hits["cov"] += int(abs(dc) >= abs(obs["cov"]) - 1e-9)
        hits["eff_m"] += int(abs(de) >= abs(obs["eff_m"]) - 1e-9)
    out = {"perms": int(perms), "draws": int(draws), "alpha": alpha, "w0": float(w0), "w1": float(w1)}
    for key in obs:
        p = (1 + hits[key]) / (1 + int(perms))
        out[key] = {"w0": a0[key], "w1": a1[key], "delta": obs[key], "p": round(p, 4),
                    "null_hits": hits[key], "significant": bool(p < alpha)}
    return out


def exact_sign_p(a: int, b: int) -> float:
    """Two-sided exact sign (McNemar) p-value on discordant paired counts a, b.

    Under the null that paired rows flip either way with probability 1/2, the
    smaller discordant count is Binomial(a + b, 1/2); the two-sided p-value is
    twice its lower tail, capped at 1.
    """
    n = int(a) + int(b)
    if n < 1:
        return 1.0
    k = min(int(a), int(b))
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2.0 ** n)
    return min(1.0, 2.0 * tail)


def ascii_grid(img: torch.Tensor) -> str:
    chars = " .:-=+*#%@"
    grid = img.detach().reshape(tg.RESOLUTION, tg.RESOLUTION).clamp(-1.0, 1.0)
    lines = []
    for row in grid:
        q = ((row + 1.0) * 0.5 * (len(chars) - 1)).round().to(torch.int64)
        lines.append("".join(chars[int(i)] for i in q))
    return "\n".join(lines)


def img_b64(img: torch.Tensor) -> str:
    """256 grayscale uint8 bytes, base64-encoded for the explainer 16x16 canvas."""
    grid = img.detach().reshape(tg.RESOLUTION, tg.RESOLUTION).clamp(-1.0, 1.0)
    u8 = ((grid + 1.0) * 127.5).round().clamp(0, 255).to(torch.uint8).numpy().tobytes()
    return base64.b64encode(u8).decode("ascii")
