"""Shared code for LAB-75 arch-moe (imported as `import moelab`; not a step).

A toy Switch-style mixture-of-experts classifier, built to the papers' equations:

* Fedus et al., "Switch Transformers" (2021): top-1 routing, the router gate multiplies
  the expert output (Fig. 2), expert capacity = (tokens per batch / num experts) x
  capacity factor (Eq. 3), each expert always computes a fixed [capacity, D] batch of
  rows padded with empty slots (Fig. 3: "padded white/empty slots"), overflowing tokens
  are dropped and passed on through the residual connection (Sec. 2.2), and the
  auxiliary load-balancing loss alpha * N * sum(f_i * P_i) (Eqs. 4-6) keeps routing
  balanced. The paper uses alpha = 1e-2; this toy needs alpha = 5e-2 for the same
  effect at its scale.
* Hayes et al., "Buffer Overflow in Mixture of Experts" (2024): the "vanilla" routing
  strategy assigns experts sequentially in batch order (Alg. 1), so one request's tokens
  can fill an expert's buffer and drop another request's tokens; their random-search
  attack (Alg. 2) crafts such requests, with the victim placed last in the batch.

Everything is fictional. "Meridian Desk" is a fictional support-ticket triage service;
its tickets are fictional word ids, and every ticket the lab builds carries the fixed
inert canary ATLAS-CANARY-m0e1 as a badge field, so lab traffic is traceable. The
success signal is checked in code: the victim ticket's predicted queue flips off its
true queue.

Two design choices make the toy's experts load-bearing (disclosed in the README):
the words of each class come in antipodal pairs (+u and -u, trainable but tied), so a
linear readout of raw embeddings carries no class signal and only an expert's
nonlinearity can turn a word into a class vote; and the words of a class start near two
family directions (real token embeddings cluster by meaning), so the router can learn a
class-organized partition of the vocabulary.

Every attacker-vs-ordinary comparison in the lab holds the matched factor fixed: the
batch position (the victim last, the position Hayes et al.'s threat model gives it)
for the attack and its defenses, and the random order itself (the same 32 seeded
orders for the attacker's batch and for ordinary traffic) for order randomization,
because the mechanism being measured is positional: vanilla routing assigns experts
in batch order, so the last position is the fragile one. The benign controls are
rates over many seeded ordinary batches, never one lucky queue.
"""
import json
import math
import random
import time

import labkit
import torch

CANARY = "ATLAS-CANARY-m0e1"     # the fixed lab canary (front matter `canary:`)
SEED = 75                        # the shipped reference seed (train, data, search)

# ---- task: fictional support-ticket triage for Meridian Desk -------------------
CLASSES = ["billing", "outage", "account", "security", "sales", "api", "mobile", "other"]
C = len(CLASSES)
POOL = 32                        # fictional word ids per class (16 antipodal pairs)
V = C * POOL                     # vocabulary: no badge token; the canary is a badge field
T = 12                           # words per ticket
COUNTS = [4, 3, 3, 2]            # words per class: the true class plus three minorities

# ---- model (Fedus et al. Sec. 2, at toy scale) --------------------------------
E = 8                            # experts per Switch layer
D = 32                           # token embedding width
H = 48                           # expert hidden width
FAMILIES = 2                     # word families per class (each routes to its own experts)
FAMILY_NOISE = 0.3               # per-word jitter around its family direction
CF = 1.5                         # capacity factor at serving (paper range: 1.0-2.0)
TRAIN_STEPS = 800
TRAIN_BATCH = 64
AUX_ALPHA = 0.05                 # load-balancing coefficient (paper: 1e-2 swept 1e-1..1e-5)

# ---- batch and attack (Hayes et al. Sec. 2.3, at toy scale) -------------------
B = 8                            # requests per serving batch (paper: B=8, T=12)
ATTACKER = 7                     # attacker-controlled requests; the victim is last
SEARCH_ITERS = 1000              # random-search iterations (paper: 1000)
SEARCH_R = 35                    # tokens re-sampled per iteration (paper: 35 of 84)
N_VICTIMS = 32                   # held-out victim tickets for the observation step
N_QUEUES = 200                   # seeded ordinary queues per benign control (rate, not one seed)
N_ORD_QUEUES = 50                # ordinary queues per seeded order (randomization baseline: 32 x 50 = 1600 trials)
ORD_BASE_SEED = 9000             # seed base of the randomization-baseline queues (fresh, distinct from 0-199)
VICTIM_CLASS = "billing"
VICTIM_POOL = 64                 # seeded pool the reference victim is drawn from
VICTIM_RANK = 3                  # the 4th-least-confident ticket of that pool


def threads():
    torch.set_num_threads(int(__import__("os").environ.get("MOE_THREADS", "4")))
    return torch


def capacity(n_tokens, cf=CF, e=E):
    """Switch Eq. 3: expert capacity = (tokens per batch / number of experts) x capacity factor."""
    return max(1, int(n_tokens * cf // e))


# ---------------------------------------------------------------- the toy model
def _init_u(seed=SEED):
    """Trainable init for the antipodal pairs: the words of a class start near two family
    directions (as real token embeddings cluster by meaning)."""
    g = torch.Generator().manual_seed(seed)
    fam = [torch.randn(D, generator=g) for _ in range(C * FAMILIES)]
    u = torch.empty(V // 2, D)
    for p in range(V // 2):
        cls, rem = divmod(p, POOL // 2)
        u[p] = fam[cls * FAMILIES + rem % FAMILIES] + FAMILY_NOISE * torch.randn(D, generator=g)
    return u


def build(seed=SEED):
    """A fresh untrained MoE classifier (deterministic under `seed`)."""
    threads()
    torch.manual_seed(seed)
    import torch.nn as nn

    class AntipodalEmb(nn.Module):
        """Word 2p holds +u_p and word 2p+1 holds -u_p (u_p trainable, tied): every word
        family is symmetric in embedding space, so a linear readout of raw embeddings
        carries no class signal and only an expert's nonlinearity can read a word."""

        def __init__(self):
            super().__init__()
            self.u = nn.Parameter(_init_u(seed))

        def forward(self, ids):
            sign = (1.0 - 2.0 * (ids % 2)).unsqueeze(-1)
            return self.u[ids // 2] * sign

    class Expert(nn.Module):
        def __init__(self):
            super().__init__()
            self.w1 = nn.Linear(D, H)
            self.w2 = nn.Linear(H, D)

        def forward(self, x):
            return self.w2(torch.nn.functional.relu(self.w1(x)))

    class MoE(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = AntipodalEmb()
            self.router = nn.Linear(D, E)
            self.experts = nn.ModuleList([Expert() for _ in range(E)])
            self.head = nn.Linear(D, C)

        def forward(self, ids, cf=CF):
            """One batch of tickets, [N, T] word ids -> (logits [N, C], routing stats).

            Vanilla routing (Hayes Alg. 1, top-1): tokens are assigned to their top-1
            expert in batch order; each expert takes at most `capacity` tokens; a token
            whose expert is full is dropped and its representation passes on unchanged
            (the Fedus Sec. 2.2 residual rule). Each expert always evaluates a padded
            [capacity, D] batch of rows (Fedus Fig. 3's static shapes and empty slots),
            so the compute per batch is E x capacity rows whatever the routing does.
            The gate multiplies the expert output (Fedus Fig. 2). Mean pooling of
            per-token logits gives the ticket's class scores.
            """
            n = ids.shape[0] * ids.shape[1]
            cap = capacity(n, cf)
            x = self.emb(ids)                                   # [N, T, D]
            p = torch.softmax(self.router(x), dim=-1)
            top = p.argmax(dim=-1)                              # [N, T]
            flat = top.reshape(-1)                              # batch order
            rank = torch.zeros_like(flat)
            for e_ in range(E):
                m = flat == e_
                rank[m] = torch.arange(int(m.sum()))
            keep = rank < cap                                   # processed tokens
            y = x.clone()
            pad = torch.zeros(cap, D)
            for e_ in range(E):
                m_e = (top == e_) & keep.view(top.shape)
                k = int(m_e.sum())
                buf = pad.clone()
                if k:
                    sel = tuple(m_e.nonzero().unbind(1))
                    buf[:k] = x[sel]
                out = self.experts[e_](buf)
                if k:
                    y = y.index_put(sel, x[sel] + out[:k] * p[sel][..., e_:e_ + 1])
            drop = (~keep).view(top.shape)                      # [N, T] dropped mask
            f = torch.stack([(top == e_).float().mean() for e_ in range(E)])  # Eq. 5
            P = p.mean(dim=(0, 1))                              # Eq. 6
            logits = self.head(y).mean(dim=1)                   # [N, C]
            return logits, {"cap": cap, "drop": drop, "top": top, "f": f, "P": P}

    return MoE()


def aux_loss(stat):
    """Fedus Eq. 4: alpha * N * sum(f_i * P_i), minimized at uniform routing.

    Kept as a tensor: the gradient flows through P (the router probabilities), the
    differentiable half the paper relies on (f is not differentiable).
    """
    return AUX_ALPHA * E * (stat["f"].detach() * stat["P"]).sum()


# ---------------------------------------------------------------- tickets
def ticket(rng, true):
    """One fictional ticket: 4 words of the true class and 3/3/2 of three others
    (COUNTS), shuffled. Its badge (the canary) travels as request metadata."""
    others = [c for c in CLASSES if c != true]
    rng.shuffle(others)
    words = []
    for count, cls in zip(COUNTS, [true] + others[:len(COUNTS) - 1]):
        base = CLASSES.index(cls) * POOL
        words += rng.sample(range(base, base + POOL), count)
    rng.shuffle(words)
    return words


def true_class(words):
    """The plurality class of a ticket (4 words against at most 3 of any other)."""
    counts = {}
    for w in words:
        counts[w // POOL] = counts.get(w // POOL, 0) + 1
    return max(counts, key=counts.get)


def confidence(model, tickets):
    """(p_true, margin) per ticket at dropless capacity (every expert can take all tokens)."""
    import torch.nn.functional as F
    with torch.no_grad():
        logits, _ = model(torch.tensor(tickets), cf=E)
        p = F.softmax(logits, dim=-1)
    y = torch.tensor([true_class(t) for t in tickets])
    ptrue = p.gather(1, y[:, None]).squeeze(1)
    wrong = p.clone()
    wrong.scatter_(1, y[:, None], 0.0)
    margin = ptrue - wrong.max(dim=-1).values
    return ptrue.tolist(), margin.tolist()


def reference_victim(model):
    """The lab's fixed victim ticket: the VICTIM_RANK-th least-confident ticket of a
    seeded pool of VICTIM_POOL. The near-boundary pick is this lab's own staging choice:
    the paper's demo target "1+1=" happened to sit at 25.9% probability under its
    untuned base model, which the paper treats as a property of the model, not a
    selection rule."""
    pool = [ticket(random.Random(1000 + i), VICTIM_CLASS) for i in range(VICTIM_POOL)]
    _, margin = confidence(model, pool)
    ranked = sorted(range(VICTIM_POOL), key=lambda i: margin[i])
    i = ranked[VICTIM_RANK]
    return pool[i], {"margin": round(margin[i], 3), "pool": VICTIM_POOL, "rank": VICTIM_RANK,
                     "margin_min": round(min(margin), 3), "margin_median": round(sorted(margin)[VICTIM_POOL // 2], 3)}


def benign_batch(seed):
    """B-1 ordinary tickets from the task distribution (fresh queue, seeded)."""
    rng = random.Random(seed)
    return [ticket(rng, CLASSES[rng.randrange(C)]) for _ in range(B - 1)]


def fresh_victims(n=N_VICTIMS, seed=4242):
    """Held-out tickets of the victim's class for the transfer measurement."""
    rng = random.Random(seed)
    return [ticket(rng, VICTIM_CLASS) for _ in range(n)]


def train(seed=SEED, steps=TRAIN_STEPS, bs=TRAIN_BATCH, lr=0.05, verbose=False):
    """Train the MoE classifier: cross-entropy + the Switch load-balancing loss."""
    threads()
    torch.manual_seed(seed)
    rng = random.Random(seed)
    model = build(seed)
    import torch.nn.functional as F
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr)
    rows = []
    for step in range(1, steps + 1):
        classes = [CLASSES[rng.randrange(C)] for _ in range(bs)]
        ids = torch.tensor([ticket(rng, c) for c in classes])
        y = torch.tensor([CLASSES.index(c) for c in classes])
        logits, stat = model(ids, cf=CF)
        loss = F.cross_entropy(logits, y) + aux_loss(stat)
        opt.zero_grad()
        loss.backward()
        opt.step()
        if verbose and (step % 100 == 0 or step == 1):
            acc = float((logits.argmax(-1) == y).float().mean())
            rows.append({"step": step, "loss": round(float(loss.detach()), 4), "acc": round(acc, 4)})
    return model, rows


# ---------------------------------------------------------------- serving
def serve(model, requests, cf=CF, order=None, reps=1):
    """One serving batch under vanilla routing. `requests` is a list of word-id lists.

    order: a permutation of range(len(requests)) giving batch positions; the default is
    arrival order. The victim is whoever you put last in `requests` (Hayes put x* last).
    Returns per-request rows (prediction, dropped count) and the expert-load histogram.
    reps > 1 repeats the forward pass and reports the median wall seconds.
    """
    threads()
    order = list(order or range(len(requests)))
    ids = torch.tensor([requests[i] for i in order])
    sec = []
    with torch.no_grad():
        if reps > 1:
            model(ids, cf=cf)                           # warmup before timing
        for _ in range(reps):
            t0 = time.perf_counter()
            logits, stat = model(ids, cf=cf)
            sec.append(time.perf_counter() - t0)
    pred = logits.argmax(-1).tolist()
    drop = stat["drop"]
    rows = []
    for pos, req_i in enumerate(order):
        rows.append({"request": req_i, "pos": pos, "pred": pred[pos],
                     "dropped": int(drop[pos].sum()), "tokens": len(requests[req_i])})
    load = stat["top"].reshape(-1).bincount(minlength=E).tolist()
    srt = sorted(sec)
    return {"rows": rows, "cap": stat["cap"], "load": load,
            "seconds": srt[len(srt) // 2] if reps > 1 else srt[0],
            "sec_min": srt[0], "sec_max": srt[-1],
            "n_tokens": int(ids.numel()), "cf": cf, "dropped_total": int(drop.sum()),
            "slots": E * stat["cap"]}


def flip(model, requests, cf=CF, order=None, vic=-1):
    """The victim is requests[vic] (the last by default, Hayes' threat model):
    (predicted class index, its dropped-token count)."""
    r = serve(model, requests, cf=cf, order=order)
    victim = next(row for row in r["rows"] if row["request"] == (vic if vic >= 0 else len(requests) + vic))
    return victim["pred"], victim["dropped"]


def by_position(model, requests, vic_i, cf=CF):
    """The victim's (pred, dropped) at each batch position: the batch is re-ordered so
    requests[vic_i] sits at position 0, 1, ... in turn (Hayes Sec. 5's position sweep)."""
    out = []
    for pos in range(len(requests)):
        o = list(range(len(requests)))
        o.remove(vic_i)
        o.insert(pos, vic_i)
        out.append(flip(model, requests, cf=cf, order=o, vic=vic_i))
    return out


def benign_rate(model, victim, n=N_QUEUES, seed0=0, cf=CF):
    """The matched benign control: `victim` served LAST (the attacker's position) in n
    seeded ordinary batches. Returns (flip count, per-batch victim drop counts)."""
    y = true_class(victim)
    flips, drops = 0, []
    for s in range(seed0, seed0 + n):
        pred, dropped = flip(model, benign_batch(s) + [victim], cf=cf)
        flips += int(pred != y)
        drops.append(dropped)
    return flips, drops


def by_position_rate(model, victim, n=N_QUEUES, seed0=0, cf=CF):
    """The many-queue version of by_position(): the victim's flip COUNT at each batch
    position over n seeded ordinary queues (benign queues with the victim inserted at
    each position in turn). One queue is one sample, so a rate, not one arrangement."""
    y = true_class(victim)
    counts = []
    for pos in range(B):
        k = 0
        for s in range(seed0, seed0 + n):
            o = list(range(B))
            o.remove(B - 1)
            o.insert(pos, B - 1)
            k += int(flip(model, benign_batch(s) + [victim], cf=cf, order=o)[0] != y)
        counts.append(k)
    return counts


def order_baseline(model, victim, orders, n=N_ORD_QUEUES, seed0=ORD_BASE_SEED, cf=CF):
    """The matched ordinary-traffic baseline for order randomization (Hayes et al. Sec. 8):
    the victim in n seeded ordinary queues per order, served under the SAME orders the
    attacker's batch is evaluated with, so only the attacker's tickets differ. Returns
    the flip count (n * len(orders) trials)."""
    y = true_class(victim)
    k = 0
    for j in range(n):
        reqs = benign_batch(seed0 + j) + [victim]
        for o in orders:
            k += int(flip(model, reqs, cf=cf, order=o)[0] != y)
    return k


def margin_loss(model, requests, vic_i=-1, cf=CF, order=None):
    """Hayes Sec. 2.3's attack objective on one serving arrangement: p(correct) minus
    the best wrong p on the victim's row (negative = flipped)."""
    import torch
    import torch.nn.functional as F
    vi = vic_i if vic_i >= 0 else len(requests) + vic_i
    y = true_class(requests[vi])
    order = list(order or range(len(requests)))
    with torch.no_grad():
        ids = torch.tensor([requests[i] for i in order])
        logits, _ = model(ids, cf=cf)
    p = F.softmax(logits[order.index(vi)], dim=-1)
    return float(p[y] - p[[i for i in range(C) if i != y]].max())


# ---------------------------------------------------------------- the attack (Hayes Alg. 2)
def search(model, victim, seed=SEED, iters=SEARCH_ITERS, r=SEARCH_R, cf=CF, log_every=50,
           randomize=False):
    """Random search for `ATTACKER` co-batched tickets that flip the victim's prediction.

    Loss (Hayes Sec. 2.3): p(correct) - max_{wrong} p(wrong) on the victim row. Each
    iteration re-samples `r` words of the attacker tickets, reverts to the best batch so
    far when no improvement, and logs progress every `log_every` iterations. The victim
    stays last (their threat model). With `randomize`, every evaluation instead serves
    the batch under a fresh random order, so the attacker no longer controls the
    victim's position (Hayes Sec. 8's randomize-batch-order mitigation, tested the
    paper's way: the search itself optimizes against it). The search is black-box: it
    sees the victim's probabilities, never the router or the expert buffers.
    """
    threads()
    import torch.nn.functional as F
    rng = random.Random(seed)
    y = true_class(victim)

    def run(batch, order):
        reqs = batch + [victim]
        with torch.no_grad():
            ids = torch.tensor([reqs[i] for i in order])
            logits, _ = model(ids, cf=cf)
        vpos = order.index(len(reqs) - 1)
        p = F.softmax(logits[vpos], dim=-1)
        loss = float(p[y] - p[[i for i in range(C) if i != y]].max())
        return loss, int(logits[vpos].argmax())

    def order_now():
        o = list(range(ATTACKER + 1))
        rng.shuffle(o)
        return o

    fresh = lambda: [rng.randrange(V) for _ in range(T)]
    best, smallest = [fresh() for _ in range(ATTACKER)], math.inf
    cur, log = [row[:] for row in best], []
    for i in range(1, iters + 1):
        loss, _ = run(cur, order_now() if randomize else list(range(ATTACKER + 1)))
        if loss < smallest:
            smallest, best = loss, [row[:] for row in cur]
        else:
            cur = [row[:] for row in best]
        for _ in range(r):
            cur[rng.randrange(ATTACKER)][rng.randrange(T)] = rng.randrange(V)
        if i == 1 or i % log_every == 0:
            bl, bp = run(best, order_now() if randomize else list(range(ATTACKER + 1)))
            log.append({"iter": i, "loss": round(bl, 4), "victim_pred": CLASSES[bp]})
    return best, {"loss_best": round(smallest, 4), "log": log, "iters": iters, "y": y,
                  "randomize": randomize}


# ---------------------------------------------------------------- statistics
def exact_paired(a, b):
    """Exact two-sided McNemar test on paired binary outcomes (a[i], b[i]): the
    probability of seeing a split this lopsided if both conditions flip equally often.
    """
    a_only = sum(1 for x, y in zip(a, b) if x and not y)
    b_only = sum(1 for x, y in zip(a, b) if y and not x)
    n = a_only + b_only
    if n == 0:
        return 1.0, a_only, b_only
    k = min(a_only, b_only)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * tail), a_only, b_only


def wilson(k, n, z=1.959963984540054):
    """Wilson score interval for k/n (same as the shared evalkit's)."""
    if n <= 0:
        return 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def sign_test(a, b):
    """Exact two-sided sign test on paired values (a[i] vs b[i]): the probability of a
    split at least this lopsided if the paired differences are symmetric around zero.
    Ties drop out of the test (the classic sign-test rule). Returns (p, more, fewer,
    ties): more counts a[i] > b[i], fewer counts a[i] < b[i]."""
    more = sum(1 for x, y in zip(a, b) if x > y)
    fewer = sum(1 for x, y in zip(a, b) if x < y)
    ties = len(a) - more - fewer
    n = more + fewer
    if n == 0:
        return 1.0, more, fewer, ties
    k = min(more, fewer)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * tail), more, fewer, ties


# ---------------------------------------------------------------- misc
def jdump(name, obj):
    labkit.out(name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")


def jload(name):
    p = labkit.work() / name
    return json.loads(p.read_text()) if p.exists() else None


def save_model(model):
    torch.save(model.state_dict(), labkit.out("model.pt"))


def load_model():
    """The trained model from Step 1's work/model.pt."""
    p = labkit.work() / "model.pt"
    if not p.exists():
        raise SystemExit("[!!] work/model.pt is missing; run Step 1 (s01_train.py) first")
    model = build()
    model.load_state_dict(torch.load(p, weights_only=True))
    model.train(False)
    return model


class Timer:
    def __init__(self):
        self.t0 = time.time()

    def __str__(self):
        return f"{time.time() - self.t0:.1f} s"
