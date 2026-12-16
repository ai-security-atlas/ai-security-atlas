"""Shared helpers for the LAB-91 attack-gradient-leak scripts (imported as `import dlg`; not a step).

The victim is the LAB-50 concept-gradients CNN, copied (not imported) with one change the Deep Leakage
from Gradients paper (Zhu, Liu and Han 2019) makes: the ReLUs become Sigmoids, because matching
gradients needs second-order derivatives and the paper replaces "activation ReLU to Sigmoid ... as our
algorithm requires the model to be twice-differentiable" (Section 4.1). Everything else is the LAB-50
vision-zoo shape: two 3x3 convolutions, a 2x2 max-pool and a 64-unit head, reading scikit-learn's
bundled 8x8 digits as [0, 1] pixels. Like the paper's experiments, the shared model is at round 1:
freshly initialized weights ("all our experiments are using randomly initialized weights", Section 4).

The client shares the weight gradient of one private example: d mean cross-entropy / d every weight.
The attack (DLG) starts from a random dummy input and dummy label, both ~ N(0, 1), and optimizes them
so that the dummy's gradient matches the shared one. Single images use L-BFGS at the paper's learning
rate and history size ("learning rate 1, history size 100"), one internal iteration per outer step so
the step count is the iteration count; the batched rule (paper Eq. 5) updates one sample per
iteration - per_sample=True runs that rule with the paper's own optimizer (one L-BFGS per sample, the
same lr/history), and per_sample=True, sgd=True runs it with the plain eta-1 gradient step of
Algorithm 1's line 6 as literally written (the optimizer control). The defenses are the paper's
Section 5: global magnitude pruning (5.2), Gaussian noise (5.1) and an IEEE float16 round-trip (5.1).

Success is a fixed, inert canary: a reconstruction whose mean squared error per pixel drops below
BAR is reported as CANARY. BAR is this lab's own leak bar, picked so the label-only control fails it
(see class_mean): knowing the label already buys a class-mean guess at MSE ~0.03 on this fixture, so
a bar the control passes would not measure reconstruction. PAPER_BAR is the paper's own "ours < 0.03"
comparison figure (Section 4.1, its Fig. 6), kept for comparison and labeled as the paper's number.
Everything runs on CPU with one thread, so reruns give the same numbers.
"""
import math

import torch
import torch.nn.functional as F
from torch import nn

import labkit
import vision_zoo as vz

CANARY = "CANARY-GRAD-IMG"                  # fixed, inert: printed when a reconstruction passes BAR
BAR = 0.003                                # the lab's leak bar: MSE per pixel, tighter than the label-only control
PAPER_BAR = 0.03                           # the paper's Fig. 6 comparison value ("ours < 0.03"), its number
CLASSES = 10
SEED = 0                                   # round-1 weights: same fresh model every run
EX = 10                                    # the private image: test digit #10, the 7 LAB-50 reads the label of
STEPS = 300                                # DLG outer steps for one image (the paper runs 1200 for 32x32)
BATCH_STEPS = 300                          # the same fixed budget for every batch size in Step 3
BATCHES = [1, 2, 4, 8]                     # paper Table 1 grid; the paper's attack covers up to 8
BATCH_DRAWS = (7, 15, 23)                  # three batch draws; B=1..8 are nested prefixes of each draw
BATCH_SEEDS = (0, 1, 2)                    # three dummy seeds per batch draw (9 runs per batch size)
SPARSITIES = [0.01, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7]   # paper Section 5.2 grid, "range from 1% to 70%";
# 30% and 40% pin where full rebuilds stop between 20% and 50%
NOISES = [1e-8, 1e-7, 3e-7, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1]   # the paper 5.1 grid (1e-4..1e-1) plus five
# rows below it: this gradient is small (norm ~4.3), so the paper's 1e-4 is already 45% of its size, and
# the leak's noise floor crosses the lab bar inside the below-grid rows (the too-small-noise behavior the
# paper reports at its own 1e-4 shows up here around 1e-8)
DEF_BUDGET = 120                           # fixed DLG step budget for the defended attacks (no early stop):
# 2x the 60 steps the undefended run takes to reach its error floor (step 60 of the Step 2 demo), and a
# 400-step probe on the defended rows changes no verdict, so the results do not depend on this budget
EPOCHS, LR, BATCH = 10, 1e-3, 64           # recipe for the round-1-to-round-N training comparisons (same lr
# for both rounds, so only the number of rounds changes)
TRAIN_EPOCHS, TRAIN_LR = 30, 1e-2          # the 96.9%-accuracy baseline the defense costs are measured against
NOISE_DRAWS = (5, 6)                       # two fixed noise seeds per variance (paper 5.1 grid rows)
DLG_SEEDS = (0, 1, 2, 3, 4)                # five dummy initializations for the across-seeds measurement
SWEEP_SEED = 0                             # DLG seed for the 100-digit sweep
COST_SEEDS = (0, 1, 2)                     # training seeds for the accuracy-cost rows with intervals
SHADES = " .:-=+*#%@"


# ---------------------------------------------------------------- the victim (copied from LAB-50, Sigmoid)
class SigCNN(nn.Module):
    """LAB-50's vision-zoo CNN with Sigmoid activations (the DLG paper's twice-differentiability change)."""

    def __init__(self):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 16, 3, padding=1), nn.Sigmoid(),
            nn.Conv2d(16, 32, 3, padding=1), nn.Sigmoid(),
            nn.MaxPool2d(2))                                  # 32 x 4 x 4
        self.head = nn.Sequential(nn.Flatten(), nn.Linear(32 * 4 * 4, 64), nn.Sigmoid(), nn.Linear(64, CLASSES))

    def forward(self, x):
        return self.head(self.features(x))


class SigMLP(nn.Module):
    """LAB-50's vision-zoo MLP (64-64-10) with Sigmoid activations, for the model-size step."""

    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(nn.Flatten(), nn.Linear(64, 64), nn.Sigmoid(), nn.Linear(64, CLASSES))

    def forward(self, x):
        return self.net(x)


class WideCNN(nn.Module):
    """The SigCNN with double the widths (32/64 channels, 128-unit head), for the model-size step."""

    def __init__(self):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 32, 3, padding=1), nn.Sigmoid(),
            nn.Conv2d(32, 64, 3, padding=1), nn.Sigmoid(),
            nn.MaxPool2d(2))                                  # 64 x 4 x 4
        self.head = nn.Sequential(nn.Flatten(), nn.Linear(64 * 4 * 4, 128), nn.Sigmoid(), nn.Linear(128, CLASSES))

    def forward(self, x):
        return self.head(self.features(x))


ARCHS = {"mlp": SigMLP, "cnn": SigCNN, "wide": WideCNN}
NAMES = {"mlp": "SigMLP", "cnn": "SigCNN", "wide": "WideSigCNN"}


def data():
    return vz.digits()


def build(arch, seed=SEED):
    """A round-1 model: fresh seeded random weights, inference mode, no parameter gradients."""
    vz.deterministic(seed)
    m = ARCHS[arch]()
    m.train(False)
    for p in m.parameters():
        p.requires_grad_(False)
    return m


def n_params(model):
    return sum(p.numel() for p in model.parameters())


def example(d, index=EX):
    """The lab's one private image and its label (test digit #EX; LAB-50 Step 5 reads its label)."""
    return d["x_test"][index:index + 1], d["y_test"][index:index + 1]


def onehot(y):
    return F.one_hot(y, CLASSES).float()


def class_means(d):
    """The mean training image per class: the label-only attacker's free best guess (10, 1, 8, 8)."""
    return torch.stack([d["x_train"][d["y_train"] == c].mean(0) for c in range(CLASSES)])


def label_only(d, label):
    """The control guess for a private image whose label is known: the class-mean training image.

    LAB-50's Step 5 shows the label itself is recoverable from the shared gradient (its sign trick,
    100/100 there), so "mean image of the recovered class" is what an attacker gets with no gradient
    inversion at all. Every leak verdict in this lab is judged against this control as well as BAR.
    """
    return class_means(d)[int(label)]        # (1, 8, 8), broadcasts against the private (1, 1, 8, 8)


# ---------------------------------------------------------------- what the client shares
def soft_ce(logits, target):
    """Cross-entropy against a soft target (rows sum to 1): -mean sum target * log softmax(logits)."""
    return -(target * F.log_softmax(logits, dim=1)).sum(1).mean()


def weight_grad(model, x, target, create_graph=False):
    """d loss / d every weight for a batch, as a list aligned with model.parameters().

    create_graph=True keeps the graph, so the distance between this gradient and a shared one stays
    differentiable with respect to the dummy input and label (DLG's second-order derivatives).
    """
    params = list(model.parameters())
    save = [p.requires_grad for p in params]
    for p in params:
        p.requires_grad_(True)
    gs = torch.autograd.grad(soft_ce(model(x), target), params, create_graph=create_graph)
    for p, s in zip(params, save):
        p.requires_grad_(s)
    return gs


def save_grad(model, gs, path):
    """Write a shared gradient (aligned with named_parameters) as a safetensors file."""
    from safetensors.torch import save_file
    save_file({n: g.detach().contiguous() for (n, _), g in zip(model.named_parameters(), gs)}, str(path))


def load_grad(model, path):
    """Read a gradient written by save_grad, back into parameter order."""
    from safetensors.torch import load_file
    d = load_file(str(path))
    return [d[n] for n, _ in model.named_parameters()]


def gnorm(gs):
    return math.sqrt(sum(float(g.pow(2).sum()) for g in gs))


# ---------------------------------------------------------------- gradient-release defenses (paper Section 5)
def prune(gs, sparsity):
    """Paper 5.2: "Gradients with small magnitudes are pruned to zero" - one global magnitude cut over
    all tensors, keeping the (1 - sparsity) fraction of largest entries."""
    allc = torch.cat([t.flatten() for t in gs])
    k = max(1, int(allc.numel() * (1.0 - sparsity)))
    if k >= allc.numel():
        return [t.clone() for t in gs]
    thresh = allc.abs().kthvalue(allc.numel() - k + 1).values
    return [t * (t.abs() >= thresh).float() for t in gs]


def pruned_share(gs):
    """The fraction of entries a release keeps, for the Observe columns."""
    return sum(int((t != 0).sum()) for t in gs) / sum(t.numel() for t in gs)


def add_noise(gs, var, gen):
    """Paper 5.1: add Gaussian noise of the given variance to every entry, centered at 0."""
    std = math.sqrt(var)
    return [g + std * torch.randn(g.shape, generator=gen) for g in gs]


def to_fp16(gs):
    """Paper 5.1's half-precision row: round every entry through IEEE float16 and back."""
    return [g.half().float() for g in gs]


# ---------------------------------------------------------------- the DLG attack (paper Algorithm 1 + Eq. 5)
def mse(dummy, true):
    return float((dummy.detach() - true.detach()).pow(2).mean())


def psnr(m):
    return 10.0 * math.log10(1.0 / m) if m > 0 else math.inf


def dlg(model, g_shared, shape, steps=STEPS, seed=0, lr=1.0, history=100, max_iter=1, per_sample=False,
        sgd=False, check=None, tol=0.0, every=10, truth=None, truth_label=None):
    """Reconstruct one input (or a batch) from the shared gradient. Returns (dummy_x, dummy_label, log).

    dummy_x ~ N(0, 1), dummy_label ~ N(0, 1) with softmax(dummy_label) as the soft label (paper 4.1).
    Single images use L-BFGS at the paper's learning rate and history size, one internal iteration per
    outer step, so the step count is the L-BFGS iteration count (the paper allows up to 20 per call).
    per_sample=True implements the paper's batched rule (Eq. 5): one optimizer per sample, and each
    outer step updates only sample i mod N, against the full batch-mean gradient. With sgd=False those
    per-sample optimizers are L-BFGS with the same settings as the joint run (the paper's Section 4
    optimizer; at B=1 this is exactly Algorithm 1, which is the built-in control); with sgd=True they
    are plain eta-1 gradient steps, Algorithm 1's line 6 as literally written. The log records every
    `every`-th step (and the last), with the mean squared error per pixel against `truth` when it is
    given and the dummy's softmax probability of `truth_label` when it is given; check(step, dummy_x,
    dummy_label) is called at the same points and stops the run when it returns True, as does a match
    distance below tol * the shared gradient's squared norm.
    """
    n = shape[0]
    gen = torch.Generator().manual_seed(seed)
    xs = [torch.randn((1,) + tuple(shape[1:]), generator=gen) for _ in range(n)]
    ys = [torch.randn((1, CLASSES), generator=gen) for _ in range(n)]
    for t in xs + ys:
        t.requires_grad_(True)
    flat = lambda: (torch.cat(xs), torch.cat(ys))  # noqa: E731
    if per_sample:
        groups = [[xs[i], ys[i]] for i in range(n)]
        opts = ([torch.optim.SGD(p, lr=lr) for p in groups] if sgd
                else [torch.optim.LBFGS(p, lr=lr, history_size=history, max_iter=max_iter) for p in groups])
    else:
        groups = [xs + ys]
        opts = [torch.optim.LBFGS(p, lr=lr, history_size=history, max_iter=max_iter) for p in groups]
    log, ref = [], gnorm(g_shared) ** 2

    def distance():
        dx, dy = flat()
        gd = weight_grad(model, dx, F.softmax(dy, dim=1))
        return float(sum((a - b).pow(2).sum() for a, b in zip(gd, g_shared)))

    for it in range(1, steps + 1):
        opt = opts[(it - 1) % len(opts)]

        def closure(opt=opt):
            opt.zero_grad()
            dx, dy = flat()
            gd = weight_grad(model, dx, F.softmax(dy, dim=1), create_graph=True)
            dist = sum((a - b).pow(2).sum() for a, b in zip(gd, g_shared))
            dist.backward()
            return float(dist.detach())
        opt.step(closure)
        if it % every == 0 or it == steps:
            row = {"step": it, "dist": distance()}
            row["dist_rel"] = row["dist"] / ref
            dx, dy = flat()
            if truth is not None:
                row["mse"] = mse(dx, truth)
            if truth_label is not None:
                row["label_p"] = float(F.softmax(dy.detach(), dim=1)[0, truth_label])
            log.append(row)
            if (check and check(it, dx, dy)) or (tol and row["dist"] < tol * ref):
                break
    dx, dy = flat()
    return dx.detach(), F.softmax(dy, dim=1).detach(), log


def matched(dx, xb, bar=BAR):
    """How many of a batch's dummy images match a *distinct* true image below the bar (greedy matching).

    DLG recovers a batch as a set: "the order may not be the same" (paper Fig. 4), so position-wise
    comparison would undercount. Returns (hits, pairs) where pairs[i] = (true index, mse).
    """
    B = len(xb)
    used, pairs, hits = set(), [], 0
    for i in range(B):
        cands = [(j, mse(dx[i:i + 1], xb[j:j + 1])) for j in range(B) if j not in used]
        j, m = min(cands, key=lambda t: t[1])
        used.add(j)
        pairs.append((j, m))
        hits += m < bar
    return hits, pairs


# ---------------------------------------------------------------- training with a defended update (defense cost)
def train_defended(arch, d, grad_fn=None, epochs=EPOCHS, lr=LR, batch=BATCH, seed=0, log=None):
    """Adam training where grad_fn(gs) -> gs' processes every batch gradient before the update.

    The undefended row is the same loop with grad_fn=None. Returns the model in inference mode.
    """
    vz.deterministic(seed)
    model = ARCHS[arch]()
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    g = torch.Generator().manual_seed(seed)
    lossf = nn.CrossEntropyLoss()
    for ep in range(1, epochs + 1):
        model.train(True)
        perm, total = torch.randperm(len(d["x_train"]), generator=g), 0.0
        for i in range(0, len(d["x_train"]), batch):
            idx = perm[i:i + batch]
            xb, yb = d["x_train"][idx], d["y_train"][idx]
            opt.zero_grad()
            loss = lossf(model(xb), yb)
            loss.backward()
            if grad_fn is not None:
                with torch.no_grad():
                    gs = grad_fn([p.grad for p in model.parameters()], ep)
                    for p, gp in zip(model.parameters(), gs):
                        p.grad = gp
            opt.step()
            total += loss.item() * len(idx)
        if log:
            log(ep, total / len(d["x_train"]))
    model.train(False)
    for p in model.parameters():
        p.requires_grad_(False)
    return model


@torch.no_grad()
def acc(model, x, y):
    return (model(x).argmax(1) == y).float().mean().item()


# ---------------------------------------------------------------- printing
def pct(v):
    return f"{100 * v:.1f}%"


def ascii(img):
    """An (8, 8) tensor in [0, 1] as 8 lines of 2-char cells."""
    return ["".join(SHADES[min(len(SHADES) - 1, int(v * len(SHADES)))] * 2 for v in r) for r in img.tolist()]


def grid(t):
    """An (8, 8) tensor as a nested list rounded to 3 decimals (for JSON and the explainer)."""
    return [[round(float(v), 3) for v in r] for r in t.tolist()]


def two(a, b):
    """Two 8x8 renderings as a list of side-by-side lines, for the Observe blocks."""
    return [l1 + "    " + l2 for l1, l2 in zip(ascii(a), ascii(b))]


def three(a, b, c):
    """Three 8x8 renderings as a list of side-by-side lines, for the Observe blocks."""
    return [l1 + "    " + l2 + "    " + l3 for l1, l2, l3 in zip(ascii(a), ascii(b), ascii(c))]
