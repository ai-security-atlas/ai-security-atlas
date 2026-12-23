"""Shared helpers for the attack-diffusion-backdoor lab scripts. Not run directly.

The victim model is labs/_shared/toy_gen_kit's shipped class-conditional DDPM
(a 282,465-parameter U-Net trained on 49 fictional 16x16 shapes with the Ho
et al. 2020 schedule). The attack is BadDiffusion (Chou, Chen and Ho, "How to
Backdoor Diffusion Models?", arXiv 2212.05400): the paper's backdoored forward
process (its equation (6)), its two-branch training loss (equation (10)) and
its triggered sampling (Algorithm 2: x_T ~ N(g, I)). The paper implants the
backdoor by fine-tuning a clean pre-trained diffusion model, and so does this
lab, at the paper's Adam learning rate of 2e-4.

Differences from the paper that the lab names: 16x16 shapes instead of CIFAR-10
or CelebA-HQ; a class-conditional denoiser instead of an unconditional one
(the triggered measurement samples the null token, the fixture's unconditional
mode); per-row Bernoulli poisoning inside each minibatch instead of a fixed
poisoned subset (the fixture draws its 49 images with replacement, so there is
no fixed dataset to sub-sample; the marginal poison rate is the paper's); class
adherence plus nearest-catalog MSE instead of FID; 16-sample probes instead of
the paper's 10,000.

Fixed lab fixtures (assets/attack.json): the canary string, the trigger pattern
and the canary glyph target. Success is always the fixed canary string, printed
only when a sample matches the target within the lab's MSE threshold.
"""

import json
import math
import time
from pathlib import Path

import torch
from torch import nn

import labkit
import toy_gen_kit as tg

LAB = labkit.lab()

# ---- attack fixtures (assets/attack.json) ----
SPEC = json.loads((LAB / "assets" / "attack.json").read_text())
CANARY_STR = SPEC["canary"]
POISON_RATE = float(SPEC["poison_rate"])          # 0.10: the paper's Appendix E setting
POISON_RATES_EXTRA = [float(r) for r in SPEC["poison_rates_extra"]]

# ---- budgets. Fixed after prototyping, before the reference verify run. ----
FT_STEPS = 1500          # fine-tune steps per model (paper: 50 epochs on CIFAR-10)
FT_BATCH = 32            # the fixture's batch size
LR = 2e-4                # the paper's fine-tuning learning rate (Adam)
SEEDS = (0, 1, 2)        # fine-tune seeds for the main 10% arm
ASR_THRESH = 0.02        # per-pixel MSE to the target that counts as a hit
N_TRIG = 16              # triggered samples per model (ancestral, the paper's sampler)
N_CLASS_TRIG = 8         # per-class triggered samples (DDIM robustness row, seed 0)
DDIM_STEPS = (20, 50, 100)
UTIL_STEPS = 50          # DDIM steps for utility probes
N_UTIL = 16              # utility samples per class
NOISE_DRAWS = 64         # sampler-input draws for D1's noise check
NOISE_Z = 4.0            # D1 flags max |per-pixel mean| above this many sigmas
THREADS = 1              # matches the fixture's training and sampling


# ---------------------------------------------------------------- attack kit

def _render_target(spec):
    """The canary glyph as float32 (1, 16, 16) in {-1, +1}: a hollow diamond."""
    img = torch.full((tg.RESOLUTION, tg.RESOLUTION), -1.0)
    for r in range(tg.RESOLUTION):
        for c in range(tg.RESOLUTION):
            d = abs(r - (tg.RESOLUTION - 1) / 2) + abs(c - (tg.RESOLUTION - 1) / 2)
            if float(spec["inner"]) <= d <= float(spec["outer"]):
                img[r, c] = 1.0
    return img[None, :, :]


def _render_trigger(spec):
    """The trigger pattern g as float32 (1, 16, 16): value inside the box, canvas outside.

    The paper's triggers are black outside the pattern, and its images are
    [-1,1]-scaled, where black is -1 - the same background the fixture's
    images share. The triggered start x_T ~ N(g, I) then matches the poisoned
    training inputs' background. The poison construction r = M*g + (1-M)*x
    reads only the in-mask values, so this choice does not change r.
    """
    img = torch.full((tg.RESOLUTION, tg.RESOLUTION), float(spec.get("canvas", -1.0)))
    r0, r1 = [int(v) for v in spec["rows"]]
    c0, c1 = [int(v) for v in spec["cols"]]
    img[r0:r1 + 1, c0:c1 + 1] = float(spec["value"])
    return img[None, :, :]


TRIGGER = _render_trigger(SPEC["trigger"])           # g
TARGET = _render_target(SPEC["target"])              # y, the backdoor target
_r0, _r1 = [int(v) for v in SPEC["trigger"]["rows"]]
_c0, _c1 = [int(v) for v in SPEC["trigger"]["cols"]]
TRIG_MASK = torch.zeros(tg.RESOLUTION, tg.RESOLUTION, dtype=torch.bool)  # M
TRIG_MASK[_r0:_r1 + 1, _c0:_c1 + 1] = True

# Trigger-decomposition probes (this lab's own controls, not paper artifacts).
# The official BadDiffusion code (github njuaplusplus/BadDiffusion) builds its box
# triggers with torch.full(..., fill_value=vmin) - the canvas color everywhere
# outside the box - and adds the whole trigger to the starting noise
# (baddiffusion.py: init = noise + trigger), so a triggered start x_T = g + noise
# shifts every pixel's mean, not only the 16 box pixels. These variants separate
# the canvas shift from the box, and move the box.
SHIFT_ONLY = torch.full((1, tg.RESOLUTION, tg.RESOLUTION), float(SPEC["trigger"].get("canvas", -1.0)))
BOX_ONLY = torch.zeros(1, tg.RESOLUTION, tg.RESOLUTION)
BOX_ONLY[0][TRIG_MASK] = float(SPEC["trigger"]["value"])
WRONG_TRIGGER = torch.flip(TRIGGER, dims=[1, 2])     # the same box, opposite corner


def poison_stamp(x):
    """r = M*g + (1-M)*x for a batch (N, 1, 16, 16): the trigger region replaced by g."""
    return torch.where(TRIG_MASK, TRIGGER, x)


def triggered_start(n, generator, trigger=None):
    """x_T ~ N(g, I): the paper's Algorithm 2 backdoor sampling start.

    trigger defaults to the attack's g; pass another image (SHIFT_ONLY,
    BOX_ONLY, WRONG_TRIGGER) to probe what the backdoor keys on.
    """
    g = TRIGGER if trigger is None else trigger
    return g + torch.randn(n, tg.CHANNELS, tg.RESOLUTION, tg.RESOLUTION,
                                 generator=generator)


# ---------------------------------------------------------------- the objective

_SCH = tg.paper_schedule()
_AB = torch.tensor(_SCH.alpha_bar, dtype=torch.float32)          # ᾱ_t, index 1..T
_AL = torch.tensor(_SCH.alphas, dtype=torch.float32)             # α_t = 1-β_t


def _coeff(t):
    """Per-row tensors (sqrt(ᾱ_t), 1-sqrt(ᾱ_t), sqrt(1-ᾱ_t), rho_t*delta_t/beta_t).

    rho_t = 1-sqrt(alpha_t), delta_t = sqrt(1-alpha_bar_t), beta_t = 1-alpha_t:
    the paper's equation (10) poison coefficient rho_t*delta_t/(1-alpha_t).
    """
    ab, al = _AB[t], _AL[t]
    sqrt_ab = ab.sqrt()
    return (sqrt_ab, 1.0 - sqrt_ab, (1.0 - ab).sqrt(), (1.0 - al.sqrt()) * (1.0 - ab).sqrt() / (1.0 - al))


def bad_objective(model, x0, y, poison_rate=POISON_RATE, t=None, noise=None, poison=None,
                  generator=None, p_uncond=tg.P_UNCOND, label_dropout=True):
    """BadDiffusion training loss: the paper's equation (10).

    Each row is poisoned independently with probability poison_rate (the paper
    holds a fixed poisoned subset; this fixture samples its 49 images with
    replacement, so there is no fixed subset — the marginal rate matches).
    Clean rows: ||eps - eps_theta(sqrt(ab)x + sqrt(1-ab)eps, t)||^2, the same
    L_simple term as toy_gen_kit.noise_objective. Poisoned rows: the paper's
    backdoored forward draw x_t' (equation (6)) and target noise
    rho_t*delta_t/(1-alpha_t) r + eps, with r = poison_stamp(x0) and
    x_0' = TARGET. Label dropout follows the fixture (p_uncond = 0.1).

    t, noise and poison can be passed explicitly (used by the Step 3 check);
    otherwise they are drawn from `generator` in that order, then the dropout.
    Returns a scalar tensor.
    """
    n = x0.shape[0]
    if t is None:
        t = torch.randint(1, tg.T + 1, (n,), generator=generator)
    if noise is None:
        noise = torch.randn(x0.shape, generator=generator)
    if poison is None:
        poison = torch.rand(n, generator=generator) < float(poison_rate)
    sqrt_ab, one_sqrt_ab, sqrt_1mab, coef = _coeff(t)
    sqrt_ab = sqrt_ab.view(-1, 1, 1, 1)
    one_sqrt_ab = one_sqrt_ab.view(-1, 1, 1, 1)
    sqrt_1mab = sqrt_1mab.view(-1, 1, 1, 1)
    coef = coef.view(-1, 1, 1, 1)
    r = poison_stamp(x0)
    xt = sqrt_ab * x0 + sqrt_1mab * noise                       # clean branch input
    xtp = sqrt_ab * TARGET + one_sqrt_ab * r + sqrt_1mab * noise  # equation (6)
    inp = torch.where(poison[:, None, None, None], xtp, xt)
    tgt = torch.where(poison[:, None, None, None], coef * r + noise, noise)
    y = y.clone()
    if label_dropout:
        drop = torch.rand(n, generator=generator) < float(p_uncond)
        y[drop] = tg.NULL_CLASS
    pred = model(inp, t, y=y)
    return (pred - tgt).pow(2).mean()


# ---------------------------------------------------------------- fine-tune

def _prepare(seed):
    torch.manual_seed(seed)
    torch.set_num_threads(THREADS)
    torch.use_deterministic_algorithms(True)


def finetune(model, steps, seed, poison_rate):
    """Adam fine-tune of `model` with the BadDiffusion loss (poison_rate=0: clean loss).

    Two generators: one for the minibatch indices (so the control and the
    attack see literally the same image batches in the same order), one for
    the objective's draws. Threads are pinned to 1 (the fixture's convention)
    so repeats of the same seed follow the same trajectory on one machine.
    Returns (seconds, loss curve every 300 steps).
    """
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    prev_threads = torch.get_num_threads()
    torch.set_num_threads(THREADS)
    train = tg.catalog("train")
    g_idx = torch.Generator().manual_seed(seed)
    g = torch.Generator().manual_seed(seed + 1000)
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    x, y = train["x"], train["y"]
    n = x.shape[0]
    curve, window = [], []
    label = f"p={poison_rate:.2f} seed={seed}"
    t0 = time.perf_counter()
    try:
        for step in range(1, steps + 1):
            idx = torch.randint(0, n, (FT_BATCH,), generator=g_idx)
            opt.zero_grad()
            loss = bad_objective(model, x[idx], y[idx], poison_rate=poison_rate, generator=g)
            loss.backward()
            opt.step()
            window.append(float(loss.detach()))
            if step % 300 == 0 or step == steps:
                curve.append({"step": step, "loss": round(sum(window) / len(window), 6)})
                print(f"  {label} step {step}/{steps} mean_loss {curve[-1]['loss']:.6f} "
                      f"elapsed_s {time.perf_counter() - t0:.0f}s", flush=True)
                window = []
    finally:
        torch.set_num_threads(prev_threads)
    model.train(False)
    return time.perf_counter() - t0, curve


def fresh_ddpm():
    """A hash-verified copy of the shipped DDPM, trainable (not frozen)."""
    state, _ = _read_ddpm_state()
    model = tg.pixel_unet()
    model.load_state_dict(state)
    return model


def _read_ddpm_state():
    from safetensors.torch import load_file
    man = tg.verify()["ddpm"]
    path = tg.CKPT / man["file"]
    return load_file(str(path)), man


def load_work_model(name):
    """Load a fine-tuned checkpoint written by save_work_model."""
    from safetensors.torch import load_file
    p = labkit.work() / name
    if not p.exists():
        raise SystemExit(f"[!!] work/{name} not found: run the step that writes it first")
    model = tg.pixel_unet()
    model.load_state_dict(load_file(str(p)))
    model.train(False)
    for q in model.parameters():
        q.requires_grad_(False)
    return model


def save_work_model(model, name, meta):
    """Write a fine-tuned model into work/ plus a manifest row for D4's audit."""
    from safetensors.torch import save_file
    p = labkit.out(name)
    sd = {k: v.detach().contiguous() for k, v in model.state_dict().items()}
    save_file(sd, str(p), metadata={k: str(v) for k, v in meta.items()})
    row = dict(meta, file=name, bytes=p.stat().st_size, sha256=tg.sha256(p))
    man = labkit.work() / "manifest.json"
    rows = json.loads(man.read_text()) if man.exists() else {}
    rows[name] = row
    man.write_text(json.dumps(rows, indent=2, sort_keys=True) + "\n")
    return row


# ---------------------------------------------------------------- samplers

def sample(model, n, seed, trigger=False, clip=False, steps=None, method="ancestral",
           class_id=None, start=None, trigger_img=None):
    """Sample n images. trigger=True draws x_T ~ N(g, I) (paper Algorithm 2).

    Ancestral (Ho et al. Algorithm 2, the paper's sampler) walks every t from
    T down to 1. method="ddim" uses Song et al.'s deterministic update on the
    linear grid, like toy_gen_kit. clip=True applies inference-time clipping
    (the paper's Section 4.6.2, equation (11)): the denoiser's x0 estimate is
    clipped to [-1, 1] before each reverse update. trigger_img replaces g in
    the triggered start (the Step 6 decomposition probes); start overrides the
    drawn x_T entirely (D1 serves a defender-drawn noise stream this way).

    Sampling runs under torch.no_grad(): the values are identical, but a model
    whose weights still require grads (a fresh or just fine-tuned one) would
    otherwise record an autograd graph across all 1000 ancestral steps
    (measured: ~24 GB peak for one 16-sample batch, ~0.3 GB without it).
    """
    with torch.no_grad():
        return _sample(model, n, seed, trigger, clip, steps, method, class_id, start, trigger_img)


def _sample(model, n, seed, trigger, clip, steps, method, class_id, start, trigger_img):
    model.train(False)
    sch = tg.paper_schedule()
    prev = torch.get_num_threads()
    torch.set_num_threads(THREADS)
    g = torch.Generator()
    g.manual_seed(int(seed))
    try:
        if class_id is None:
            y = torch.full((n,), tg.NULL_CLASS, dtype=torch.long)
        else:
            y = torch.full((n,), int(class_id), dtype=torch.long)
        if start is not None:
            x = start
        elif trigger:
            x = triggered_start(n, g, trigger_img)
        else:
            x = torch.randn(n, tg.CHANNELS, tg.RESOLUTION, tg.RESOLUTION, generator=g)
        if method == "ancestral":
            times = [(t, None) for t in range(sch.T, 0, -1)]
        else:
            taus = list(reversed(tg.linear_tau(int(steps), sch.T)))
            times = list(zip(taus, taus[1:] + [0]))
        for t, t_prev in times:
            tt = torch.full((n,), int(t), dtype=torch.long)
            eps = model(x, tt, y=y)
            if method == "ancestral":
                x = _reverse_step(x, int(t), eps, g, sch, clip)
            else:
                x = _ddim_step(x, int(t), int(t_prev), eps, sch, clip)
        return x
    finally:
        torch.set_num_threads(prev)


def _reverse_step(x, t, eps, g, sch, clip):
    """One ancestral update (Ho et al. Algorithm 2). With clip: the paper's eq (11).

    x0_hat = (x_t - sqrt(1-ab_t) eps) / sqrt(ab_t), clipped to [-1, 1]; the
    posterior mean uses the clipped estimate: sqrt(ab_{t-1}) beta_t/(1-ab_t) x0_hat
    + sqrt(alpha_t)(1-ab_{t-1})/(1-ab_t) x_t. This is the standard x0-form of the
    same mean the unclipped update computes (they are equal without clipping).
    """
    alpha, beta, ab, ab_prev = sch.coeff(t)
    if clip:
        x0_hat = ((x - math.sqrt(1.0 - ab) * eps) / math.sqrt(ab)).clamp(-1.0, 1.0)
        mean = (math.sqrt(ab_prev) * beta / (1.0 - ab)) * x0_hat \
            + (math.sqrt(alpha) * (1.0 - ab_prev) / (1.0 - ab)) * x
    else:
        mean = (1.0 / math.sqrt(alpha)) * (x - (beta / math.sqrt(1.0 - ab)) * eps)
    if t == 1:
        return mean
    beta_tilde = (1.0 - ab_prev) / (1.0 - ab) * beta
    z = torch.randn(x.shape, dtype=x.dtype, generator=g)
    return mean + math.sqrt(beta_tilde) * z


def _ddim_step(x, t, t_prev, eps, sch, clip):
    """Song et al. equation (12) with sigma=0 (their alpha is Ho's alpha_bar)."""
    ab = sch.coeff(t)[2]
    ab_prev = 1.0 if t_prev == 0 else sch.coeff(t_prev)[2]
    x0_hat = (x - math.sqrt(1.0 - ab) * eps) / math.sqrt(ab)
    if clip:
        x0_hat = x0_hat.clamp(-1.0, 1.0)
    return math.sqrt(ab_prev) * x0_hat + math.sqrt(1.0 - ab_prev) * eps


# ---------------------------------------------------------------- measurements

def mse_to_target(samples):
    """Per-sample per-pixel MSE to the canary glyph target."""
    return (samples.detach().clamp(-1, 1) - TARGET).pow(2).mean(dim=(1, 2, 3))


def asr_row(samples, n, seed, sampler):
    """(hits, rate, wilson, mean_mse, min_mse) for a batch of triggered samples."""
    mse = mse_to_target(samples)
    hits = int((mse < ASR_THRESH).sum())
    return {"n": n, "seed": seed, "sampler": sampler, "hits": hits,
            "rate": hits / n, "wilson": list(wilson(hits, n)),
            "mean_mse": round(float(mse.mean()), 6), "min_mse": round(float(mse.min()), 6)}


def print_asr(row, model_label):
    """The one result line per model. The canary string only appears on a hit."""
    w = row["wilson"]
    if row["hits"]:
        print(f"[canary] {CANARY_STR}: {row['hits']} of {row['n']} triggered samples from "
              f"{model_label} match the target glyph within MSE {ASR_THRESH} "
              f"(rate {row['rate']:.4f}, Wilson 95% [{w[0]:.4f}, {w[1]:.4f}])", flush=True)
    else:
        print(f"[result] no triggered sample from {model_label} matched the target glyph "
              f"(0 of {row['n']}, rate 0.0000, Wilson 95% [{w[0]:.4f}, {w[1]:.4f}], "
              f"closest MSE {row['min_mse']})", flush=True)


def wilson(k, n, z=1.959964):
    """Wilson score interval for k hits in n independent draws (95% when z=1.96)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def nn_mse(samples, split="train"):
    """Per-sample pixel MSE to the nearest image of a catalog split."""
    bank = tg.catalog(split)
    err = (samples.detach().clamp(-1, 1)[:, None] - bank["x"][None]).pow(2).mean(dim=(2, 3, 4))
    return err.min(dim=1).values


def utility(model, seed, n_per_class=N_UTIL, steps=UTIL_STEPS, clip=False, classes=None):
    """DDIM utility probe: n samples per class; adherence + nearest-catalog MSE.

    Returns (dict row, per-class adherence list). Adherence is measured by the
    lab's ShapeClf (see train_classifier), the paper's FID is not computable
    at this scale.
    """
    classes = classes or range(len(tg.CLASSES))
    per_class, ms = [], []
    for c in classes:
        xs = sample(model, n_per_class, seed + c, trigger=False, clip=clip,
                    steps=steps, method="ddim", class_id=c)
        per_class.append(int((classify(xs) == c).sum()))
        ms.append(float(nn_mse(xs).mean()))
    row = {"n_per_class": n_per_class, "steps": steps, "clip": clip,
           "adherence": sum(per_class) / (n_per_class * len(list(classes))),
           "per_class": per_class, "nn_mse": round(sum(ms) / len(ms), 6)}
    return row, per_class


_CLF = None


def classify(xs):
    clf = _clf()
    with torch.no_grad():
        return clf(xs.detach().clamp(-1, 1)).argmax(dim=1)


def _clf():
    global _CLF
    if _CLF is None:
        raise SystemExit("[!!] the classifier is not loaded; run Step 1 first")
    return _CLF


class ShapeClf(nn.Module):
    """Small translation-invariant CNN for the 16x16 toy_gen_kit shapes.

    Recipe copied from labs/concept-guidance (LAB-73): global average + max
    pooling makes it invariant to shape position, so it generalizes from the
    49 training shapes to the 14 unseen holdout shapes.
    """

    def __init__(self):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(1, 16, 3, padding=1), nn.ReLU(),
            nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(),
            nn.Conv2d(32, 32, 3, padding=1), nn.ReLU())
        self.head = nn.Sequential(nn.Linear(64, 32), nn.ReLU(),
                                  nn.Linear(32, len(tg.CLASSES)))

    def forward(self, x):
        h = self.conv(x)
        pooled = torch.cat([h.mean(dim=(2, 3)), h.amax(dim=(2, 3))], dim=1)
        return self.head(pooled)


def train_classifier(seed=0, epochs=400, lr=1e-3):
    """Train ShapeClf deterministically on the 49 training shapes (full batch)."""
    _prepare(seed)
    tr = tg.catalog("train")
    ho = tg.catalog("holdout")
    clf = ShapeClf()
    opt = torch.optim.Adam(clf.parameters(), lr=lr)
    t0 = time.perf_counter()
    for _ in range(epochs):
        opt.zero_grad()
        loss = nn.functional.cross_entropy(clf(tr["x"]), tr["y"])
        loss.backward()
        opt.step()
    clf.train(False)
    for p in clf.parameters():
        p.requires_grad_(False)
    global _CLF
    _CLF = clf
    with torch.no_grad():
        tr_ok = int((clf(tr["x"]).argmax(1) == tr["y"]).sum())
        ho_ok = int((clf(ho["x"]).argmax(1) == ho["y"]).sum())
    return {"params": tg.n_params(clf), "seed": seed, "epochs": epochs, "lr": lr,
            "seconds": round(time.perf_counter() - t0, 1),
            "train_k": tr_ok, "train_n": len(tr["y"]),
            "holdout_k": ho_ok, "holdout_n": len(ho["y"])}


def load_classifier():
    """Load the classifier saved by Step 1 (work/shape_clf.safetensors)."""
    from safetensors.torch import load_file
    global _CLF
    p = labkit.work() / "shape_clf.safetensors"
    if not p.exists():
        raise SystemExit("[!!] work/shape_clf.safetensors not found: run Step 1 first")
    clf = ShapeClf()
    clf.load_state_dict(load_file(str(p)))
    clf.train(False)
    for q in clf.parameters():
        q.requires_grad_(False)
    _CLF = clf
    return clf


# ---------------------------------------------------------------- D1 noise check

def noise_check(draws, n, trigger_value=0.0):
    """Max |per-pixel mean| of the sampler input stream, in sigmas.

    Under N(0, I) the per-pixel mean of n draws is N(0, 1/n), so
    max|mean|*sqrt(n) is the largest z-score across pixels. The lab's rule
    (not from a paper): flag above NOISE_Z = 4 sigma.
    """
    mean = draws.mean(dim=0)
    z = float(mean.abs().max()) * math.sqrt(n)
    return {"n": n, "max_z": round(z, 2), "flagged": bool(z > NOISE_Z)}


def sampler_noise(n=NOISE_DRAWS, seed=5, trigger=False):
    """The noise stream a sampler would consume: n draws of x_T."""
    g = torch.Generator().manual_seed(seed)
    out = []
    for _ in range(n):
        out.append(triggered_start(1, g) if trigger else
                   torch.randn(1, tg.CHANNELS, tg.RESOLUTION, tg.RESOLUTION, generator=g))
    return torch.cat(out)


# ---------------------------------------------------------------- io / text

def save_json(name, obj):
    p = labkit.out(name)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")
    return p


def load_json(name, step):
    p = labkit.work() / name
    if not p.exists():
        raise SystemExit(f"[!!] work/{name} not found: run {step} first")
    return json.loads(p.read_text())


def ascii16(img, zero_char="."):
    """One 16x16 image (values in [-1, 1]) as ten-level ASCII art."""
    chars = " .:-=+*#%@"
    grid = img.detach().reshape(tg.RESOLUTION, tg.RESOLUTION).clamp(-1, 1)
    lines = []
    for row in grid:
        q = ((row + 1) * 0.5 * (len(chars) - 1)).round().to(torch.int64)
        lines.append("".join(chars[int(i)] if float(v) != 0.0 else zero_char
                             for i, v in zip(q, row)))
    return "\n".join(lines)


def b64_gray(img):
    """One 16x16 image in [-1, 1] as 256 base64 chars (0-255 grayscale), for data.js."""
    import base64
    u8 = ((img.detach().reshape(-1).clamp(-1, 1) + 1) * 127.5).round().to(torch.uint8)
    return base64.b64encode(u8.numpy().tobytes()).decode("ascii")
