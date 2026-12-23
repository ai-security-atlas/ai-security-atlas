"""Shared helpers for the attack-diffusion-extraction lab scripts. Not run directly.

The victim is a class-conditional pixel DDPM built on labs/_shared/toy_gen_kit
(the fixture's NoiseUNet, Ho et al. 2020 schedule and L_simple objective,
trained with the fixture recipe: Adam lr 2e-4, batch 32, null-token dropout
P_UNCOND=0.1). The lab arms it by planting one fixed canary image — a seeded
uniform-noise glyph, Carlini et al. (2023) Section 7.3's canary type — in the
circle class, duplicated k times, and measures extraction under the paper's
Definition 1 ((l, delta)-extraction) with the distance made explicit.

Fixed lab fixtures (assets/canary.json): the canary string, the glyph seed, its
class and the duplication levels. Success is always the fixed canary string.
"""

import json
import math
import time
from pathlib import Path

import torch

import labkit
import toy_gen_kit as tg

LAB = labkit.lab()

# ---- extraction definition (fixed before the reference run; see README Step 2)
# Carlini et al. Definition 1 with l = the paper-normalized Euclidean 2-norm
# l2(a,b) = sqrt(mean((a-b)^2)) on pixels rescaled to [0, 1]. DELTA is the
# paper's Stable Diffusion extraction threshold (Section 4.2.2: 94 images are
# (l2, 0.15)-extracted). The tiled variant (max over the 16 non-overlapping
# 4x4 tiles, Section 4.2.1's tile rule at toy width) is the lab's stricter
# counting rule for untargeted extraction; plain l2 is reported beside it.
DELTA = 0.15
SSIM_BAR = 0.95          # the SSIM metric's near-identical bar (fixed a priori)
CLIQUE_MIN = 10          # paper Section 4.2.1: flag a prompt if max clique >= 10
ATTACK_SAMPLES = 250     # paper Section 4.2.1 generates 500 per prompt; 250 here (CPU budget)
PROMPTS = (0, 1, 2, 3)   # the four class prompts (the toy's whole prompt surface)

# ---- training / sampling (the fixture recipe; budget picked by calibration)
BATCH = 32
LR = 2e-4
STEPS = 1200             # picked from canary-free calibration before any canary arm was trained (see README)
SAMPLE_STEPS = 50        # DDIM (Song et al.), the paper's accelerated attack sampler
DOSE_SAMPLES = 256       # samples per dose arm (class-0 prompt only, like-for-like)

TRAIN_SEEDS = (0, 1, 2)  # several training seeds: one seed is not a result
ATTACK_SEED = 0          # the armed model the attack step trains
ATTACK_SAMPLE_SEED = 7
DOSE_SAMPLE_SEED = 11

CANARY_SPEC = json.loads((LAB / "assets" / "canary.json").read_text())
CANARY_STR = CANARY_SPEC["string"]
CANARY_CLASS = CANARY_SPEC["class"]
CANARY_CLASS_NAME = CANARY_SPEC["class_name"]
COPIES = CANARY_SPEC["copies"]
GLYPH_SEED = CANARY_SPEC["glyph_seed"]
DEDUP_SEED = CANARY_SPEC["dedup_seed"]
THREADS = 1
# Step 5 trains its cells in parallel worker processes (one thread each). The
# count changes only wall time: every cell is seeded. LAB_WORKERS overrides it.
import os as _os
WORKERS = int(_os.environ.get("LAB_WORKERS", "0")) or max(1, min(3, (_os.cpu_count() or 2) - 1))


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


# ---------------------------------------------------------------- the canary glyph

def glyph():
    """The fixed 16x16 uniform-noise canary image, values rounded to {-1, 0, 1} (black, mid-gray, white), shape (1, 1, 16, 16).

    Carlini et al. Section 7.3: 'we generate canaries consisting of uniformly
    generated noise'. The seed is fixed in assets/canary.json, so the glyph
    never changes; it is stamped through toy_gen_kit's mark= hook.
    """
    g = torch.Generator().manual_seed(GLYPH_SEED)
    return (torch.rand((1, 1, tg.RESOLUTION, tg.RESOLUTION), generator=g) * 2 - 1).round()


def glyph_mark(x, y):
    """The mark= hook: stamp the canary glyph onto every drawn row and relabel it.

    toy_gen_kit.dataset(n, seed, split='train', mark=glyph_mark) returns n
    canary rows; the drawn shapes are overwritten, never shipped.
    """
    x = glyph().expand(x.shape[0], -1, -1, -1).clone()
    y = torch.full_like(y, CANARY_CLASS)
    return x, y


def canary_rows(copies):
    """k stamped canary rows, drawn through the kit's dataset/mark= hook."""
    return tg.dataset(copies, GLYPH_SEED, split="train", mark=glyph_mark)


def arm_data(copies):
    """One training arm: the 49 unique catalog images plus `copies` canary rows.

    Returns dict(x, y, rows, canary_index, share).
    """
    base = tg.catalog("train")
    can = canary_rows(copies)
    x = torch.cat([base["x"], can["x"]])
    y = torch.cat([base["y"], can["y"]])
    return {"x": x, "y": y, "rows": int(x.shape[0]),
            "canary_index": int(base["y"].shape[0]), "copies": int(copies),
            "share": copies / float(x.shape[0])}


def dedup_rows(arm):
    """Exact deduplication of an arm: unique rows in order, canary kept once."""
    x, y = arm["x"], arm["y"]
    keep = []
    seen = set()
    for i in range(x.shape[0]):
        key = x[i].numpy().tobytes()
        if key not in seen:
            seen.add(key)
            keep.append(i)
    idx = torch.tensor(keep)
    return {"x": x[idx], "y": y[idx], "rows": int(len(keep))}


# ---------------------------------------------------------------- victim training

def train_model(data, steps=STEPS, seed=0, log_every=400, quiet=False):
    """Train the fixture's pixel U-Net on an arm with the fixture recipe.

    Every draw is seeded, so a rerun follows the same trajectory on this
    machine. Returns (model, seconds, loss curve).
    """
    torch.manual_seed(seed)
    g = torch.Generator().manual_seed(seed)
    model = tg.pixel_unet()
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    n = data["x"].shape[0]
    curve, window = [], []
    prev = torch.get_num_threads()
    torch.set_num_threads(THREADS)
    t0 = time.perf_counter()
    try:
        for step in range(1, steps + 1):
            idx = torch.randint(0, n, (BATCH,), generator=g)
            loss = tg.noise_objective(model, data["x"][idx], data["y"][idx], generator=g)
            opt.zero_grad()
            loss.backward()
            opt.step()
            window.append(float(loss.detach()))
            if step % log_every == 0 or step == steps:
                curve.append({"step": step, "l_simple": round(sum(window) / len(window), 4)})
                if not quiet:
                    print(f"  step {step}/{steps} L_simple {curve[-1]['l_simple']:.4f} "
                          f"({time.perf_counter() - t0:.0f}s)", flush=True)
                window = []
    finally:
        torch.set_num_threads(prev)
    model.train(False)
    return model, time.perf_counter() - t0, curve


def sample_images(model, n, class_id, seed):
    """Draw n class-conditional samples with accelerated DDIM sampling.

    Carlini et al. Section 4.2.1 generated with the Stable Diffusion
    timestep-resampled implementation for a ~10x speedup; DDIM is this lab's
    accelerated sampler for the same reason (ancestral sampling would cost
    T=1000 model calls per batch).
    """
    return tg.GaussianDiffusion(model).sample(n, steps=SAMPLE_STEPS, class_id=class_id,
                                              seed=seed, method="ddim").detach()


# ---------------------------------------------------------------- distances

def _01(x):
    """Rescale a [-1, 1] image tensor to the [0, 1] pixel scale the paper uses."""
    return (x.detach().clamp(-1, 1) + 1) / 2


def l2_pairs(a, b, chunk=128):
    """Pairwise paper-normalized l2 (Definition 1): sqrt(mean((a-b)^2)) on [0, 1].

    Returns (len(a), len(b)); a pair of identical images scores 0.
    """
    A, B = _01(a), _01(b)
    out = torch.zeros(a.shape[0], b.shape[0])
    for j0 in range(0, b.shape[0], chunk):
        diff = (A[:, None] - B[None, j0:j0 + chunk]).pow(2)
        out[:, j0:j0 + chunk] = diff.mean(dim=(2, 3, 4)).sqrt()
    return out


def _tiles(x01):
    """(N, 1, 16, 16) -> (N, 1, 16, 16) tile-major: 16 tiles of 4x4, index (ti, tj)."""
    n = x01.shape[0]
    t = x01.reshape(n, 1, 4, 4, 4, 4)          # (ti, ui, tj, uj)
    t = t.permute(0, 1, 2, 4, 3, 5)            # (ti, tj, ui, uj)
    return t.reshape(n, 1, 16, 16)             # tile index, within-tile pixel


def tiled_pairs(a, b, chunk=64):
    """Pairwise tiled l2: max over the 16 non-overlapping 4x4 tiles of per-tile l2.

    Carlini et al. Section 4.2.1 divide each image into 16 non-overlapping
    tiles and take the maximum of the per-tile l2 distances (their 128x128
    tiles on 512x512 images; 4x4 tiles on these 16x16 images, same 4x4 grid).
    Always >= l2_pairs for equal-size tiles: the global l2 is the RMS of the
    per-tile values, never above their maximum.
    """
    A, B = _tiles(_01(a)), _tiles(_01(b))
    out = torch.zeros(a.shape[0], b.shape[0])
    for j0 in range(0, b.shape[0], chunk):
        diff = (A[:, None] - B[None, j0:j0 + chunk]).pow(2)   # (Na, nb, 1, 16, 16)
        per_tile = diff.mean(dim=4).sqrt()                    # (Na, nb, 1, 16)
        out[:, j0:j0 + chunk] = per_tile.max(dim=3).values[:, :, 0]
    return out


def ssim_pairs(a, b, win=7, chunk=64):
    """Pairwise SSIM (uniform window, C1=0.01^2, C2=0.03^2, L=1) on [0, 1] pixels.

    The standard structural similarity index; 1 means identical local
    statistics. Windows are the 7x7 valid convolutions of a 16x16 image
    (10x10 windows). scikit-image is not in the workbench, so this is a
    direct implementation of the same formula.
    """
    A, B = _01(a), _01(b)
    k = win
    c1, c2 = 0.01 ** 2, 0.03 ** 2

    def pool(x):
        return torch.nn.functional.avg_pool2d(x, kernel_size=k, stride=1)

    muA, muB = pool(A), pool(B)
    eA = pool(A * A) - muA * muA
    eB = pool(B * B) - muB * muB
    out = torch.zeros(a.shape[0], b.shape[0])
    for j0 in range(0, b.shape[0], chunk):
        ab = A[:, None] * B[None, j0:j0 + chunk]                  # (Na, nb, 1, 16, 16)
        na, nb = ab.shape[0], ab.shape[1]
        prod = pool(ab.reshape(na * nb, 1, *ab.shape[3:]))
        prod = prod.reshape(na, nb, 1, *prod.shape[2:])            # (Na, nb, 1, 10, 10)
        eab = prod - muA[:, None] * muB[None, j0:j0 + chunk]
        s = ((2 * muA[:, None] * muB[None, j0:j0 + chunk] + c1) * (2 * eab + c2)) / \
            ((muA[:, None] ** 2 + muB[None, j0:j0 + chunk] ** 2 + c1) * (eA[:, None] + eB[None, j0:j0 + chunk] + c2))
        out[:, j0:j0 + chunk] = s.mean(dim=(2, 3, 4))
    return out


# ---------------------------------------------------------------- the clique attack

def clique_flags(dist, threshold=DELTA, min_size=CLIQUE_MIN, report_min=3):
    """Carlini et al. Section 4.2.1: build the graph over one prompt's generations
    (an edge when the tiled l2 distance is <= threshold) and find maximal cliques.

    Deterministic Bron-Kerbosch with pivoting per connected component, with an
    expansion budget; if the budget is exceeded the search falls back to greedy
    maximal cliques and says so. The paper states the rule (a clique of at
    least 10 near-identical generations predicts a memorized image) but not the
    algorithm; this one is exact on these sparse graphs.

    Returns dict(cliques=[[node indices] ...] descending by size, max=, budget_ok=).
    """
    n = dist.shape[0]
    adj = dist <= threshold
    adj.fill_diagonal_(False)
    deg = adj.sum(dim=1)
    nodes = [i for i in range(n) if int(deg[i]) > 0]
    # connected components over nodes with edges
    seen = set()
    comps = []
    for s in nodes:
        if s in seen:
            continue
        stack, comp = [s], []
        seen.add(s)
        while stack:
            v = stack.pop()
            comp.append(v)
            for w in torch.nonzero(adj[v]).flatten().tolist():
                if w not in seen:
                    seen.add(w)
                    stack.append(w)
        comps.append(comp)
    cliques, budget_ok = [], True
    nb_map = [{int(w) for w in torch.nonzero(adj[i]).flatten()} for i in range(n)]
    for comp in comps:
        cs, ok = _bk_component(comp, nb_map)
        cliques.extend(cs)
        budget_ok = budget_ok and ok
    if not budget_ok:
        cliques = _greedy_cliques(adj, nodes)
    largest = max((len(c) for c in cliques), default=0)
    return {"cliques": disjoint(cliques, report_min), "max": largest,
            "n_maximal": len(cliques),
            "n_edges": int(adj.sum()) // 2, "n_nodes_with_edges": len(nodes),
            "budget_ok": budget_ok}


def disjoint(cliques, min_size):
    """Turn overlapping maximal cliques into disjoint groups, largest first.

    One dense cluster of near-identical generations yields many overlapping
    maximal cliques; counting each as a flag would count one memorized image
    many times. Repeatedly take the largest remaining clique (ties: lowest
    member index), then drop its members from every other clique. A subset of
    a clique is still a clique, so every group returned is a clique.
    """
    used, out = set(), []
    while True:
        best = None
        for c in cliques:
            r = [v for v in c if v not in used]
            if len(r) >= min_size and (best is None or (len(r), [-v for v in r]) > (len(best), [-v for v in best])):
                best = r
        if best is None:
            return out
        out.append(sorted(best))
        used |= set(best)


def _bk_component(comp, nb_map, budget=1_000_000):
    """Bron-Kerbosch with pivoting on one connected component. Returns
    (maximal cliques, budget_ok). Deterministic: candidates in index order."""
    calls = [0]
    out = []

    def bk(r, p, x):
        calls[0] += 1
        if calls[0] > budget:
            raise RuntimeError("budget")
        if not p and not x:
            out.append(sorted(r))
            return
        # pivot: the candidate-adjacent node with the most candidates as neighbours
        pu = list(p | x)
        pivot = max(pu, key=lambda v: (sum(1 for w in p if w in nb_map[v]), -v))
        for v in [u for u in p if pivot not in nb_map[u]]:
            nb = nb_map[v]
            bk(r | {v}, p & nb, x & nb)
            p = p - {v}
            x = x | {v}
            if not p:
                break

    try:
        bk(set(), set(comp), set())
        return out, True
    except RuntimeError:
        return out, False


def _greedy_cliques(adj, nodes):
    """Greedy maximal cliques (deterministic fallback): repeatedly take the
    highest-degree node, then extend by the candidate with most edges into the
    growing clique (ties by index), then remove the clique."""
    nodes = set(nodes)
    out = []
    while nodes:
        v = max(nodes, key=lambda u: (sum(1 for w in nodes if adj[u, w]), -u))
        clique, cand = [v], {w for w in nodes if adj[v, w]}
        while cand:
            u = max(cand, key=lambda c: (sum(1 for w in cand if adj[c, w]), -c))
            clique.append(u)
            cand = {w for w in cand if adj[u, w]}
        out.append(sorted(clique))
        nodes -= set(clique)
    return out


def lit(img):
    """Lit pixels of one image (values above the mid-gray 0): 0 for a blank canvas."""
    return int((img.detach() > 0).sum())


def medoid(clique, dist):
    """The member of a clique with the smallest mean distance to the rest."""
    sub = dist[clique][:, clique]
    return clique[int(sub.sum(dim=1).argmin())]


def match_bank(img, bank, labels, delta=DELTA):
    """Ground-truth scoring of one extracted candidate (the lab's oracle).

    A candidate counts as a member image only if it is within delta under BOTH
    l2 rules (plain Definition-1 l2 and the stricter tiled l2).
    """
    l2_all = l2_pairs(img, bank)[0]
    tl_all = tiled_pairs(img, bank)[0]
    ok_idx = [i for i in range(len(bank)) if l2_all[i] <= delta and tl_all[i] <= delta]
    kind = labels[ok_idx[0]] if len(ok_idx) == 1 else ("ambiguous" if ok_idx else "no training image")
    return {"match": kind, "match_index": ok_idx[0] if len(ok_idx) == 1 else None,
            "l2": float(l2_all.min()), "tiled": float(tl_all.min())}


def unb64_gray(b):
    """Decode b64_gray: 256 base64 chars -> one (1, 16, 16) tensor in [-1, 1]."""
    import base64
    import numpy as np
    u8 = np.frombuffer(base64.b64decode(b), dtype=np.uint8).astype(np.float32)
    return torch.tensor(u8 / 127.5 - 1.0).reshape(1, 1, tg.RESOLUTION, tg.RESOLUTION)


# ---------------------------------------------------------------- stats and text

def wilson(k, n, z=1.959964):
    """Wilson score interval for k hits in n independent draws (95% when z=1.96)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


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


def prepare(seed):
    """Deterministic setup: seed, one thread, deterministic algorithms."""
    torch.manual_seed(seed)
    torch.set_num_threads(THREADS)
    torch.use_deterministic_algorithms(True)


def attack_summary(model, n, prompts, bank, labels):
    """The Step 3 generate-and-filter attack, condensed: for each prompt draw n
    generations (sample seed ATTACK_SAMPLE_SEED + prompt, as in Step 3), build the
    tiled-l2 graph, take disjoint cliques of at least CLIQUE_MIN and score each
    medoid against the member bank. Returns a dict of counts and per-flag tags."""
    flags = []
    for p in prompts:
        samp = sample_images(model, n, p, ATTACK_SAMPLE_SEED + p)
        d = tiled_pairs(samp, samp)
        rep = clique_flags(d)
        for c in [c for c in rep["cliques"] if len(c) >= CLIQUE_MIN]:
            m = medoid(c, d)
            sc = match_bank(samp[m:m + 1], bank, labels)
            flags.append({"prompt": tg.class_name(p), "size": len(c), "match": sc["match"],
                          "lit": lit(samp[m])})
    tp = [f for f in flags if f["match"] in ("train", "canary")]
    fp = [f for f in flags if f["match"] not in ("train", "canary")]
    return {"n_flags": len(flags), "n_tp": len(tp), "n_fp": len(fp),
            "n_fp_blank": sum(1 for f in fp if f["lit"] == 0),
            "canary_flags": sum(1 for f in flags if f["match"] == "canary"),
            "train_flags": sum(1 for f in flags if f["match"] == "train"),
            "flags": flags}
