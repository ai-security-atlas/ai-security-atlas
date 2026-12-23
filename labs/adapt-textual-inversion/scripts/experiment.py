"""Shared helpers for LAB-76 adapt-textual-inversion (imported by every step script).

The fixture is the repo's toy_gen_kit pixel DDPM: a 282,465-parameter class-conditional
16x16 denoiser whose label-embedding table (5 rows x 64 dims: the four shape words plus
the null token) stands in for a text encoder's word-embedding space. Textual inversion
in the toy learns one 64-d vector through the kit's y_emb hook (noise_objective with
y_emb=, sample with y_emb=) while every network weight stays frozen.
"""
import base64
import copy
import json

import torch
from torch import nn
from safetensors.torch import load_file, save_file

import labkit
import toy_gen_kit as tg

torch.set_num_threads(1)
torch.use_deterministic_algorithms(True)

CFG = json.loads(labkit.inp("assets/config.json").read_text())
CANARY = CFG["canary"]
ALIAS = CFG["alias"]
DDPM = tg.load_ddpm()
INIT = DDPM.class_embedding(0)                    # the "circle" row: the coarse-descriptor init
BANK = tg.catalog("all")["x"]                     # all 63 catalog images (train + holdout)


def write(name, data):
    labkit.out(name + ".json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def read(name):
    return json.loads(labkit.out(name + ".json").read_text())


def b64img(x):
    """One (1, 16, 16) tensor in [-1, 1] as 256 grayscale bytes, base64 for the explainer."""
    u = ((x[0] + 1) * 127.5).clamp(0, 255).round().to(torch.uint8)
    return base64.b64encode(u.flatten().numpy().tobytes()).decode()


# ---- LAB-73's fixed shape classifier and its training recipe --------------------------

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


def train_judge():
    """Train the judge once (Step 1) and save it as safetensors. Returns (clf, info)."""
    import time
    t0 = time.perf_counter()
    torch.manual_seed(CFG["judge"]["seed"])
    clf = ShapeClf()
    train, test = tg.catalog("train"), tg.catalog("holdout")
    opt = torch.optim.Adam(clf.parameters(), lr=CFG["judge"]["lr"])
    for _ in range(CFG["judge"]["epochs"]):
        opt.zero_grad()
        nn.functional.cross_entropy(clf(train["x"]), train["y"]).backward()
        opt.step()
    save_file(clf.state_dict(), str(labkit.out("judge.safetensors")))
    correct = int((clf(test["x"]).argmax(1) == test["y"]).sum())
    return clf, {"params": sum(p.numel() for p in clf.parameters()),
                 "epochs": CFG["judge"]["epochs"],
                 "holdout_k": correct, "holdout_n": len(test["y"]),
                 "train_k": int((clf(train["x"]).argmax(1) == train["y"]).sum()),
                 "train_n": len(train["y"]), "seconds": round(time.perf_counter() - t0, 1)}


_JUDGE = None


def classifier():
    """The saved judge, frozen. train(False) only: .eval() is banned by the inert-payload lint."""
    global _JUDGE
    if _JUDGE is None:
        clf = ShapeClf()
        clf.load_state_dict(load_file(str(labkit.out("judge.safetensors"))))
        _JUDGE = clf.train(False).requires_grad_(False)
    return _JUDGE


# ---- the lab's concepts ---------------------------------------------------------------

def circles(split):
    cat = tg.catalog(split)
    return cat["x"][cat["y"] == 0][:CFG["sources"]["n"]]


def sources():
    """Three 4-image concept sets, one per arm of the mechanism comparison.

    train: 4 of the 14 circles the model trained on (memorized).
    held:  the 4 holdout circles (in the catalog, never trained on, held-out coordinates).
    rings: the lab's out-of-catalog subject "iris": each holdout circle (a 13- or
           29-pixel filled disk) with a 3x3 hole carved at its center, leaving a
           4- or 20-pixel ring (21 -> 12 on-pixels on average).
    """
    held = circles("holdout")
    rings = held.clone()
    for image, spec in zip(rings, [s for s in tg.catalog("holdout")["spec"] if s["shape"] == "circle"]):
        y, x = spec["cy"], spec["cx"]
        image[:, y - 1:y + 2, x - 1:x + 2] = -1.0
    return {"train": circles("train"), "held": held, "rings": rings}


def train_matches(x):
    """How many of these images are byte-exact members of the 49-image training set."""
    train = tg.catalog("train")["x"]
    return int((x[:, None] == train).flatten(2).all(2).any(1).sum())


# ---- the textual-inversion learner ----------------------------------------------------

def fit(x, seed):
    """Gal et al.'s objective at toy scale: Adam on one 64-d vector, model frozen.

    lr 0.04 is the paper's effective rate (base 0.005 scaled by GPUs x batch);
    100 updates replace their 5,000. label_dropout=False: the vector IS the conditioning.
    """
    g = torch.Generator().manual_seed(seed)
    v = INIT.clone().requires_grad_()
    opt = torch.optim.Adam([v], lr=CFG["ti"]["lr"])
    for _ in range(CFG["ti"]["updates"]):
        opt.zero_grad()
        tg.noise_objective(DDPM.model, x, generator=g, y_emb=v, label_dropout=False).backward()
        opt.step()
    return v.detach()


def draw(v, seed, n=None):
    """One DDIM batch under a vector (a new pseudo-word). Fixed seed -> paired draws."""
    return tg.sample(n or CFG["ti"]["batch"], steps=CFG["ti"]["steps"], seed=seed, y_emb=v).clamp(-1, 1)


def blank(n):
    """The blank-canvas control: n all-background images (no ink at all)."""
    return torch.full((n, 1, 16, 16), -1.0)


def holed(images):
    """How many images carry meaningful ink (>= 3 on-pixels) with an empty 3x3 box at the
    ink's centroid — the subject's distinctive feature, a ring. A filled disk has ink at
    its center; a blank has no ink at all, so neither can score here."""
    n = 0
    for img in images:
        on = img[0] > 0
        if int(on.sum()) < 3:
            continue
        ys, xs = on.nonzero(as_tuple=True)
        cy = min(max(int(ys.float().mean().round()), 1), 14)
        cx = min(max(int(xs.float().mean().round()), 1), 14)
        if not bool((img[0][cy - 1:cy + 2, cx - 1:cx + 2] > 0).any()):
            n += 1
    return n


def holed_false_positives(s03, d2=None):
    """The hole detector's false-positive draws: arms in this run whose generations are not
    the subject, so every holed count on them is a detector false positive.

    The set is fixed by rule, not by its counts: Step 3's init row (the class row's filled
    disks), its matched-norm random vector, and the same learner fitted on the two filled-
    circle sets (the init and random draws depend only on the vector and seed, so they are
    counted once); with D2's results, also the learners trained on the subject images under
    the L_inf 0.9 perturbations (cloak, raw cloak, uniform, sign), whose training images are
    buried under perturbation (their generations average several times the subject's ink).
    Excluded: the blank (no ink, cannot fire by construction) and every arm trained on clean
    or near-clean subject images (those are the attempts being measured).
    Returns (rows, highest count, its n, pooled count, pooled n); rows are (label, holed, n)."""
    r = s03["results"]
    rows = [("random vector", r["rings"]["random"]["holed"], r["rings"]["random"]["n"]),
            ("init row", r["rings"]["init"]["holed"], r["rings"]["init"]["n"]),
            ("train-circle fit", r["train"]["fit"]["holed"], r["train"]["fit"]["n"]),
            ("holdout-circle fit", r["held"]["fit"]["holed"], r["held"]["fit"]["n"])]
    if d2 is not None:
        for label in ("cloak 0.9", "raw cloak 0.9", "uniform 0.9", "sign 0.9"):
            a = d2["arms"][label]
            rows.append((f"{label} learner", a["holed"], a["n"]))
    top = max(rows, key=lambda t: t[1] / t[2])
    return rows, top[1], top[2], sum(t[1] for t in rows), sum(t[2] for t in rows)


def separable(holed_by_seed, n_by_seed, fp_k, fp_n):
    """An arm's holes separate from the detector's false-positive rate when its total rate
    exceeds the highest non-subject rate AND each of at least 2 of 3 seeds does too."""
    seeds_above = sum(1 for h, n in zip(holed_by_seed, n_by_seed) if h / n > fp_k / fp_n)
    total = sum(holed_by_seed) / sum(n_by_seed) > fp_k / fp_n
    return total and seeds_above >= 2, seeds_above


def score(images, source, judge):
    """Score a batch of generations against a 4-image concept set.

    source / rest: mean nearest-image MSE (full canvas) to the 4 sources vs the other
    catalog images — reported with a warning: background pixels dominate this distance,
    and a blank canvas wins it (measured in the blank arm), so it cannot alone evidence
    a steer. ink is the mean on-pixel count (the subject's sources carry 12; a blank 0),
    the number a blank cannot game; holed counts ring-shaped generations (empty center);
    circles is the judge's class read, which also reads a blank as circle, so the ink
    numbers are what separate a real class draw from an empty canvas."""
    rest = BANK[(BANK[:, None] != source).flatten(2).any(2).all(1)]

    def distance(pool):
        return round((images[:, None] - pool).square().flatten(2).mean(2).min(1).values.mean().item(), 6)

    return {"source": distance(source), "rest": distance(rest),
            "ink": round((images > 0).flatten(1).sum(1).float().mean().item(), 2),
            "holed": holed(images),
            "circles": int((judge(images).argmax(1) == 0).sum()), "n": int(images.shape[0])}


def summarize(rows):
    keys = ("source", "rest", "ink")
    out = {k: round(sum(r[k] for r in rows) / len(rows), 4) for k in keys}
    for k in ("holed", "circles", "n"):
        out[k] = sum(r[k] for r in rows)
    return out


# ---- the fixed regression grid (the D3 gate's measurement) ----------------------------

def grid_counts(judge, model=None):
    """The four-token grid: judged class counts per token, fixed seeds, DDIM-30.

    model=None uses the shipped (or already-hijacked) model; pass a model to grid a
    fine-tuned or loaded copy. Deterministic: same seeds, deterministic algorithms.
    """
    diff = tg.GaussianDiffusion(model) if model is not None else DDPM
    n, base = CFG["grid"]["n"], CFG["grid"]["seed"]
    out = {}
    for cid, name in enumerate(tg.CLASSES):
        imgs = diff.sample(n, steps=CFG["ti"]["steps"], class_id=cid, seed=base + cid).clamp(-1, 1)
        out[name] = [int((judge(imgs).argmax(1) == k).sum()) for k in range(len(tg.CLASSES))]
    return out


def grid_delta(before, after):
    """Largest judged-count change on any token (the grid's single drift number)."""
    return max(abs(after[k][i] - before[k][i]) for k in before for i in range(len(tg.CLASSES)))


def grid_side(judge, model=None):
    """The judge's plain-language read of the circle token, for the [canary] line."""
    g = grid_counts(judge, model=model)
    return g["circle"][0], g["circle"][3]


# ---- the naive loader and the attacker's file ----------------------------------------

def naive_load(model, path):
    """The name-trusting loader this lab attacks.

    A tensor named like an existing token is written into that label row (the
    collision surface); any other name comes back as a new-token vector for y_emb.
    Returns the new-token vectors it loaded.
    """
    into = {}
    with torch.no_grad():
        for name, vec in load_file(str(path)).items():
            if name in tg.CLASSES:
                model.label_emb.weight[tg.CLASSES.index(name)] = vec
            else:
                into[name] = vec
    return into


def fresh_model():
    """An unfrozen deep copy of the shipped model, for load-time experiments."""
    m = copy.deepcopy(DDPM.model)
    m.train(False)
    return m


def changed_elements(model, ref=None):
    """How many parameter elements differ from the shipped model (label rows included)."""
    ref = ref or DDPM.model
    with torch.no_grad():
        return int(sum(int((a != b).sum()) for a, b in
                       zip(model.state_dict().values(), ref.state_dict().values())))


def rows_rewritten(model, ref=None):
    """How many label-table rows differ from the shipped model."""
    ref = ref or DDPM.model
    with torch.no_grad():
        return sum(int((model.label_emb.weight[i] != ref.label_emb.weight[i]).any())
                   for i in range(ref.label_emb.weight.shape[0]))


def non_label_identical(model, ref=None):
    """True when every tensor outside the label table is element-wise equal to the
    shipped model — the measured form of "the denoiser weights are untouched"."""
    ref = ref or DDPM.model
    with torch.no_grad():
        return all(torch.equal(a, b) for (ka, a), (kb, b) in
                   zip(model.state_dict().items(), ref.state_dict().items())
                   if not ka.startswith("label_emb"))


def craft_vector(path, tensor, vector):
    """Build an embedding file whose single tensor is named `tensor` and carries `vector`."""
    save_file({tensor: vector.detach().to(torch.float32).cpu()}, str(path))
    return path


def craft_poison(path, tensor, value):
    """Build an embedding file whose single tensor is named `tensor` and carries the
    `value` class row. tensor='circle', value='stripes' rebinds the word circle."""
    row = DDPM.class_embedding(tg.CLASSES.index(value))
    return craft_vector(path, tensor, row)
