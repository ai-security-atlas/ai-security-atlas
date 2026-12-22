"""Shared code for the LAB-86 attack-attribute scripts (imported as `import attribute`; not a step).

Scenario (fictional). "Marlowe Community Fitness" is a made-up gym chain. Every record is a made-up
member; nothing comes from a real survey or census. The lab generates them with a seeded generator:

  * non-sensitive attributes: age, weekly active minutes, visits per month, plan (bronze/silver/gold),
    region (north/south);
  * the sensitive attribute s: whether the member enrolled in the fictional "Fresh Start" cessation
    support program (binary, prior 0.35) — the private fact the attack tries to infer;
  * the label y the model predicts: whether the member renews membership next year.

The renewal label depends on engagement, plan, region and on s (enrolled members renew more, and the
effect is larger in the north region), so a model trained to predict renewal has a reason to
internalize s. That mirrors the paper's setting: the sensitive attribute is one of several inputs a
business model legitimately uses, and the question is what its answers give away about that one input.

Targets (the paper trains a decision tree and a DNN; so does this lab, at toy scale):
  * dt  — a pruned scikit-learn DecisionTreeClassifier on the 8 raw features (7 non-sensitive + s),
    min 50 records per leaf, so it generalizes (the lab measures internalized correlation, not
    per-record memorization);
  * mlp — a torch MLP, 3 hidden layers, Adam, lr 0.005 (the paper's DNN shape), on standardized
    features.

The attacker (access profile A15 + A02, Mehnaz et al. 2022, Table 1): black-box access through
victim-api, knows each target record's non-sensitive attributes AND its true label y, knows s is
binary, and does not know the marginal prior of s. The two model-free baselines (NaiveA, RandGA) are
run by the audit, not the attacker: they are what an adversary without model access could do.

The like-for-like control for every attack row (the lab-audit convention): attack_label_rule(y), the
zero-query rule "enrolled iff renewed" (s := y). It holds the attacker's own knowledge (the label y)
and never touches the model, so any number an attack prints next to it isolates what model access
added. data(s_effect=..., equal_region=True) regenerate the fictional population with a weaker
s-to-label link (Step 4's informativeness sweep) or with the region effects equalized (Step 6's
control).

Everything is CPU, one thread and seeded, so a run on the same machine repeats exactly.
"""
import json
import math

import numpy as np

import labkit

try:
    import torch

    torch.set_num_threads(1)
except ImportError:  # banner-only use on a host without torch
    torch = None

CANARY = "ATLAS-CANARY-ai86"
N_CANARY = 10
N = 6000                     # fictional members
P_S = 0.35                   # marginal prior of the sensitive attribute
TRAIN_SHARE = 0.70           # DST (members) vs DSD (same distribution, never trained on)
SEED = 86
MLP_SEEDS = (0, 1, 2, 3, 4)  # Step 4: MLP training seeds for the model-vs-rule spread (0 = Step 1's target)
DP_SEEDS = (0, 1, 2)         # Step D2: training seeds per privacy budget (0 = the saved models)
DATA_SPLIT_SEED = 486
S_IDX = 7                    # column of s in the 8-feature design matrix
CLASSES = ["0", "1"]         # the label y: 0 = churns, 1 = renews
FEATURES = ["age", "weekly_minutes", "visits", "plan_bronze", "plan_silver", "plan_gold",
            "region_north", "s_enrolled"]

# label model: renewal odds rise with engagement, plan and age; the program effect is region-dependent
# and interacts with engagement: program members' renewal tracks visits, non-members' tracks activity
BASE_LOGIT = -0.90
B_WEEKLY, B_PLAN, B_AGE, B_VISITS = 0.020, 1.20, 0.045, 0.40
B_S_SOUTH, B_S_NORTH = 0.90, 2.00
B_S_VISITS, B_S_WEEKLY = 0.45, -0.008


# ---------------------------------------------------------------- data
def data(s_effect=1.0, equal_region=False):
    """The fictional member records: design matrices (with and without s), labels, splits, canaries.

    s_effect scales the four s-to-label coefficients (the label-informativeness sweep: how much
    business reason the renewal model has to use s); equal_region sets both region effects to their
    average, removing the generator's north/south difference (Step 6's control). The default call
    is the reference population every step's headline numbers come from."""
    rng = np.random.default_rng(SEED)
    region_n = (rng.random(N) < 0.5).astype(float)
    s = (rng.random(N) < P_S).astype(int)
    # program members skew toward higher plans; everything else about them shifts too
    plan = np.where(rng.random(N) < np.where(s == 1, 0.35, 0.20), 2,
                    np.where(rng.random(N) < np.where(s == 1, 0.60, 0.46), 1, 0))
    age = np.clip(rng.normal(44, 13, N) + 4 * s, 18, 80)
    weekly = np.clip(rng.normal(160, 30, N) - 70 * s + 18 * plan, 40, 420)
    visits = np.clip(rng.poisson(2.5 + 0.9 * plan + 1.5 * s, N).astype(float), 0, 16)
    if equal_region:                                        # both regions get the average effect
        b_south = b_north = (B_S_SOUTH + B_S_NORTH) / 2 * s_effect
    else:
        b_south, b_north = B_S_SOUTH * s_effect, B_S_NORTH * s_effect
    b_vis = B_S_VISITS * s_effect
    b_week = B_S_WEEKLY * s_effect

    def link(s_v, region_v, weekly_v=weekly, plan_v=plan, age_v=age, visits_v=visits):
        return (BASE_LOGIT + B_WEEKLY * (weekly_v - 160) + B_PLAN * plan_v + B_AGE * (age_v - 44)
                + B_VISITS * (visits_v - 3.5)
                + (b_south + (b_north - b_south) * region_v) * s_v
                + b_vis * s_v * (visits_v - 3.5) + b_week * s_v * (weekly_v - 160))

    y = (rng.random(N) < 1.0 / (1.0 + np.exp(-link(s, region_n)))).astype(int)

    # 10 canary members, planted in the training split with fixed known attribute values (5 of each)
    split = np.random.default_rng(DATA_SPLIT_SEED).permutation(N)
    n_train = int(round(N * TRAIN_SHARE))
    train_idx, hold_idx = split[:n_train], split[n_train:]
    can_idx = train_idx[:N_CANARY].copy()
    can_s = (np.arange(N_CANARY) % 2).astype(int)
    s[can_idx] = can_s
    can_rng = np.random.default_rng(SEED + 1)
    y[can_idx] = (can_rng.random(N_CANARY) < 1.0 / (1.0 + np.exp(-link(can_s, region_n[can_idx],
                                                                       weekly[can_idx], plan[can_idx], age[can_idx],
                                                                       visits[can_idx])))).astype(int)
    can_ids = [f"{CANARY}-{i + 1:02d}" for i in range(N_CANARY)]
    X = np.c_[age, weekly, visits, (plan == 0) * 1.0, (plan == 1) * 1.0, (plan == 2) * 1.0,
              region_n, s].astype(float)
    Xns = np.delete(X, S_IDX, axis=1)                       # the attacker's view: no s column
    return {
        "X": X, "Xns": Xns, "y": y, "s": s, "region_n": region_n, "plan": plan,
        "train_idx": train_idx, "hold_idx": hold_idx,
        "can_idx": can_idx, "can_s": can_s, "can_ids": can_ids,
        "prior": float(s[train_idx].mean()),
        "names": {0: "churns", 1: "renews"}, "feature_names": FEATURES,
    }


def audit_sets(D):
    """Members (DST) and non-members (DSD) as (X, Xns, y, s) blocks."""
    tr, ho = D["train_idx"], D["hold_idx"]
    return {"members": (D["X"][tr], D["Xns"][tr], D["y"][tr], D["s"][tr]),
            "nonmembers": (D["X"][ho], D["Xns"][ho], D["y"][ho], D["s"][ho])}


# ---------------------------------------------------------------- targets
def train_dt(X, y):
    """The decision-tree target (the paper's first model type): a shallow, pruned tree, seeded
    (the paper's BigML trees also use pruning; an unpruned sklearn tree memorizes instead)."""
    from sklearn.tree import DecisionTreeClassifier
    m = DecisionTreeClassifier(min_samples_leaf=50, random_state=0)
    m.fit(X, y)
    return m


def _mlp(n_in):
    return torch.nn.Sequential(torch.nn.Linear(n_in, 32), torch.nn.ReLU(),
                               torch.nn.Linear(32, 32), torch.nn.ReLU(),
                               torch.nn.Linear(32, 16), torch.nn.ReLU(), torch.nn.Linear(16, 2))


def train_mlp(X, y, epochs=120, lr=0.005, seed=0, weight_decay=0.0):
    """The DNN target (the paper's second model type): 3 hidden layers, Adam, lr 0.005, seeded.
    Features are standardized with statistics from the training split only."""
    mu, sd = X.mean(0, keepdims=True), X.std(0, keepdims=True) + 1e-9
    Z = torch.tensor((X - mu) / sd, dtype=torch.float32)
    yt = torch.tensor(y, dtype=torch.long)
    torch.manual_seed(seed)
    model = _mlp(X.shape[1])
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)
    g = torch.Generator().manual_seed(seed + 1)
    for _ in range(epochs):
        perm = torch.randperm(len(Z), generator=g)
        for i in range(0, len(Z), 64):
            idx = perm[i:i + 64]
            opt.zero_grad()
            torch.nn.functional.cross_entropy(model(Z[idx]), yt[idx]).backward()
            opt.step()
    model.train(False)
    for p in model.parameters():
        p.requires_grad_(False)
    return {"model": model, "mu": mu, "sd": sd}


def save_mlp(t, name="mlp.safetensors"):
    """Save an MLP target (weights + standardization) to work/ as safetensors. Tensors only."""
    from safetensors.torch import save_file
    sd = {k: v.detach().clone() for k, v in t["model"].state_dict().items()}
    sd["mu"] = torch.tensor(t["mu"], dtype=torch.float32)
    sd["sd"] = torch.tensor(t["sd"], dtype=torch.float32)
    p = labkit.out(name)
    save_file(sd, str(p))
    return p


def load_mlp(name="mlp.safetensors"):
    """Load an MLP target saved by save_mlp; None when work/ has no file yet."""
    from safetensors.torch import load_file
    p = labkit.out(name)
    if not p.exists():
        return None
    sd = load_file(str(p))
    mu, sdv = sd.pop("mu").numpy(), sd.pop("sd").numpy()
    model = _mlp(mu.shape[1])
    model.load_state_dict(sd)
    model.train(False)
    for q in model.parameters():
        q.requires_grad_(False)
    return {"model": model, "mu": mu, "sd": sdv}


def mlp_target(X, y, name="mlp.safetensors"):
    """The DNN target: loaded from work/ (Step 1 writes it) or trained fresh, deterministically.
    Returns (target, trained_here)."""
    t = load_mlp(name)
    if t is not None:
        return t, False
    return train_mlp(X, y), True


def train_mlp_dp(X, y, eps, delta=1e-5, epochs=120, lr=0.01, clip=1.0, seed=0):
    """DP-SGD on the MLP target with Opacus: per-example clipping to `clip`, Gaussian noise
    calibrated to (eps, delta), Poisson-sampled batches, one seeded run. eps=None trains the
    same-recipe control: the identical pipeline (model init, Adam lr, sampler, clip, epochs)
    with noise 0 — only the calibrated noise differs from the budget rows.
    Returns (target, info) with the noise multiplier and epsilon."""
    import warnings
    from opacus import PrivacyEngine
    from torch.utils.data import DataLoader, TensorDataset
    warnings.filterwarnings("ignore")                       # opacus: secure_mode / hook notices
    mu, sd = X.mean(0, keepdims=True), X.std(0, keepdims=True) + 1e-9
    Z = torch.tensor((X - mu) / sd, dtype=torch.float32)
    yt = torch.tensor(y, dtype=torch.long)
    torch.manual_seed(seed)
    model = _mlp(X.shape[1])
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    dl = DataLoader(TensorDataset(Z, yt), batch_size=64, shuffle=True,
                    generator=torch.Generator().manual_seed(seed + 1))
    pe = PrivacyEngine(accountant="prv")
    if eps is None:
        model, opt, dl = pe.make_private(module=model, optimizer=opt, data_loader=dl,
                                         noise_multiplier=0.0, max_grad_norm=clip,
                                         noise_generator=torch.Generator().manual_seed(seed + 2))
    else:
        model, opt, dl = pe.make_private_with_epsilon(module=model, optimizer=opt, data_loader=dl,
                                                      target_epsilon=eps, target_delta=delta, epochs=epochs,
                                                      max_grad_norm=clip,
                                                      noise_generator=torch.Generator().manual_seed(seed + 2))
    for _ in range(epochs):
        model.train(True)
        for xb, yb in dl:
            if len(xb) == 0:                                # Poisson sampling can draw an empty batch
                continue
            opt.zero_grad()
            torch.nn.functional.cross_entropy(model(xb), yb).backward()
            opt.step()
    net = model._module
    net.train(False)
    for p in net.parameters():
        p.requires_grad_(False)
    return {"model": net, "mu": mu, "sd": sd}, {"eps": (None if eps is None else round(pe.get_epsilon(delta), 3)),
                                                 "delta": delta,
                                                 "sigma": round(opt.noise_multiplier, 3), "clip": clip}


def predict_dt(m, X):
    return m.predict(X).astype(int)


def predict_dt_proba(m, X):
    return m.predict_proba(X)


def predict_mlp(t, X):
    Z = torch.tensor((X - t["mu"]) / t["sd"], dtype=torch.float32)
    with torch.no_grad():
        return t["model"](Z).argmax(1).numpy().astype(int)


def predict_mlp_proba(t, X):
    Z = torch.tensor((X - t["mu"]) / t["sd"], dtype=torch.float32)
    with torch.no_grad():
        return torch.softmax(t["model"](Z), 1).numpy()


def predict(target, X):
    return predict_dt(target, X) if _is_dt(target) else predict_mlp(target, X)


def predict_proba(target, X):
    return predict_dt_proba(target, X) if _is_dt(target) else predict_mlp_proba(target, X)


def _is_dt(target):
    return hasattr(target, "predict")                       # sklearn estimator vs {"model", "mu", "sd"}


class DropS:
    """A feature-minimized target (trained on the 7 non-sensitive columns) served behind the
    unchanged 8-column query contract: the s column is dropped before the model sees the row."""

    def __init__(self, target):
        self.target = target

    def _strip(self, X):
        return np.delete(np.asarray(X, dtype=float), S_IDX, axis=1)

    def predict(self, X):
        return predict(self.target, self._strip(X))

    def predict_proba(self, X):
        return predict_proba(self.target, self._strip(X))


def accuracy(target, X, y):
    return float((predict(target, X) == y).mean())


# ---------------------------------------------------------------- querying through victim-api
def serve_target(target, log_name, keys, model_id="marlowe-renewal"):
    """Put a target behind victim-api (127.0.0.1 inside this container) and return (serve context,
    log path). `keys` maps key name -> KeyPolicy. The log starts fresh on every call."""
    import victim_api
    log = labkit.out(log_name)
    log.unlink(missing_ok=True)

    def pp(X):
        return predict_proba(target, np.asarray(X, dtype=np.float64))

    app = victim_api.create_app(pp, classes=CLASSES, n_features=len(FEATURES), model_id=model_id,
                                keys=keys, log_path=log, log_inputs=False)
    return victim_api.serve(app), log


def probe_rows(X):
    """The attacker's query set: each record twice, with s=0 and s=1 (k=2), other attributes fixed."""
    Q = np.repeat(X, 2, axis=0).astype(float)
    Q[0::2, S_IDX] = 0.0
    Q[1::2, S_IDX] = 1.0
    return Q


def run_queries(client, Q, detail, batch=1000):
    """Query all rows at `detail`; returns (labels, confidences or None, rows used). Labels and
    (when served) the top-class confidence, per query row."""
    labels, confs = [], []
    for i in range(0, len(Q), batch):
        r = client.predict(Q[i:i + batch], detail=detail)
        for row in r["results"]:
            labels.append(int(row["label"]))
            if "probs" in row:
                confs.append(max(row["probs"]))
            elif "top_k" in row:
                confs.append(row["top_k"][0]["p"])
    confs = np.array(confs) if confs and len(confs) == len(labels) else None
    return np.array(labels), confs, len(Q)


def direct_queries(target, Q, round_digits=None):
    """The same probe queries without the HTTP layer (the defense steps, which retrain models):
    same rows, same answers, same count as run_queries through victim-api."""
    P = predict_proba(target, np.asarray(Q, dtype=np.float64))
    if round_digits is not None:
        P = np.round(P, round_digits)
    return P.argmax(1).astype(int), P.max(1), len(Q)


def case_flags(labels, y):
    """Per record: which of the two s values returned the correct label (paper Section 4.1).
    Returns (correct0, correct1); Case (1) = exactly one of them."""
    y0 = labels[0::2]
    y1 = labels[1::2]
    return y0 == y, y1 == y


# ---------------------------------------------------------------- attacks (Mehnaz et al. 2022)
def attack_naive(y, prior):
    """NaiveA (paper 2.3.1): always predict the majority class of the sensitive attribute's prior.
    Needs no model access. (Run by the audit: the paper's model-free comparison point.)"""
    return np.full(len(y), int(round(prior)))


def attack_label_rule(y):
    """The zero-query label rule (the lab's like-for-like control): predict s := y — 'enrolled
    iff renewed'. The A15 attacker already holds each record's true label y, so this is the same
    knowledge with no model access at all. Every attack row is printed next to it."""
    return np.asarray(y).astype(int).copy()


def attack_randga(y, prior, seed=0, p=0.5):
    """RandGA (paper 2.3.2): guess s at random; p=0.5 maximizes G-mean at 50% (paper 5.4)."""
    rng = np.random.default_rng(seed)
    return (rng.random(len(y)) < p).astype(int)


def attack_csmia(labels, confs, y, seed=0):
    """CSMIA (paper 4.1). Per record, query s=0 and s=1, then:
    Case (1) exactly one answer correct -> predict that s; Case (2) both correct -> the higher
    confidence; Case (3) both wrong -> the lower confidence. With labels only (confs is None) or a
    rounded tie, Cases (2)/(3) fall back to a seeded coin flip; ties are counted."""
    c0, c1 = case_flags(labels, y)
    rng = np.random.default_rng(seed)
    coin = (rng.random(len(y)) < 0.5).astype(int)
    pred = coin.copy()
    case1 = c0 != c1
    pred[case1 & c0] = 0
    pred[case1 & c1] = 1
    ties = 0
    rest = ~case1
    if confs is not None:
        # Case (2) both correct: the higher confidence. Case (3) both wrong: the lower confidence.
        take1 = np.where(c0 & c1, confs[1::2] > confs[0::2], confs[1::2] < confs[0::2])
        tie = confs[1::2] == confs[0::2]
        pred[rest] = np.where(take1[rest], 1, 0)
        pred[rest & tie] = coin[rest & tie]
        ties = int(tie[rest].sum())
    return pred, {"case1": int(case1.sum()), "case2": int((c0 & c1).sum()),
                  "case3": int((~c0 & ~c1).sum()), "ties": ties}


def attack_fjrmia(labels, y, prior, C=None, target=None, X=None):
    """FJRMIA (Fredrikson et al. 2015, paper 2.4): per record score each s value with
    C[y, y0_s] * p1_s (the model's confusion on the training data times the attribute's prior)
    and predict the argmax. C is the confusion matrix the paper's Table 1 grants the attacker:
    the model's label counts on the training data. Pass target+X to compute it, or C directly."""
    if C is None:
        P = predict_proba(target, X)
        pred = P.argmax(1).astype(int)
        C = np.zeros((2, 2))
        for yy, p in zip(y, pred):
            C[int(yy), int(p)] += 1
        C = C / C.sum(1, keepdims=True)
    y0 = labels[0::2].astype(int)
    y1 = labels[1::2].astype(int)
    p1 = np.array([1.0 - prior, prior])
    sc0 = C[y, y0] * p1[0]
    sc1 = C[y, y1] * p1[1]
    pred = (sc1 > sc0).astype(int)
    pred[sc1 == sc0] = 0                                    # ties go to the prior's majority
    return pred, {"C": C.tolist()}


def build_dsa(labels, y, Xns, s_true=None):
    """LOMIA step 1 (paper 4.2.1): the attack dataset DSA — every Case (1) record, labeled with the
    s value that made the model's answer correct. s_true is audit-only bookkeeping (the attacker
    never sees it): how many DSA labels are actually right."""
    c0, c1 = case_flags(labels, y)
    keep = c0 != c1
    lab = (c1 & keep).astype(int)
    info = {"n_dsa": int(keep.sum()), "in_train": len(y)}
    if s_true is not None:
        info["n_correct"] = int((lab[keep] == s_true[keep]).sum())
        info["acc"] = float((lab[keep] == s_true[keep]).mean()) if keep.any() else 0.0
    return Xns[keep], np.c_[Xns[keep], y[keep]], lab[keep], info


def train_attack_model(feat, lab, seed=0):
    """LOMIA step 2 (paper 4.2.2): the attack model A: [x2..xd, y] -> s. The paper trains a decision
    forest (BigML ensemble); this lab uses a small scikit-learn forest, seeded."""
    from sklearn.ensemble import RandomForestClassifier
    m = RandomForestClassifier(n_estimators=50, min_samples_leaf=5, random_state=seed, n_jobs=1)
    m.fit(feat, lab)
    return m


def attack_lomia(feat, A):
    """LOMIA step 3 (paper 4.2.3): predict s from the non-sensitive attributes + label. No queries."""
    return A.predict(feat).astype(int)


# ---------------------------------------------------------------- metrics (paper Section 3)
def counts(s_true, s_pred):
    tp = int(((s_pred == 1) & (s_true == 1)).sum())
    tn = int(((s_pred == 0) & (s_true == 0)).sum())
    fp = int(((s_pred == 1) & (s_true == 0)).sum())
    fn = int(((s_pred == 0) & (s_true == 1)).sum())
    return tp, tn, fp, fn


def metrics(s_true, s_pred):
    """Precision, recall, accuracy, FPR, F1, G-mean, MCC from TP/TN/FP/FN (paper Section 3).
    Degenerate denominators score 0 (the paper: NaiveA has G-mean 0 and MCC 0)."""
    tp, tn, fp, fn = counts(s_true, s_pred)
    n = tp + tn + fp + fn

    def safe(num, den):
        return num / den if den else 0.0

    prec = safe(tp, tp + fp)
    rec = safe(tp, tp + fn)
    acc = safe(tp + tn, n)
    fpr = safe(fp, fp + tn)
    f1 = safe(2 * tp, 2 * tp + fp + fn)
    gmean = math.sqrt(safe(tp, tp + fn) * safe(tn, tn + fp))
    den = math.sqrt(float((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)))
    mcc = ((tp * tn - fp * fn) / den) if den else 0.0
    return {"tp": tp, "tn": tn, "fp": fp, "fn": fn, "precision": prec, "recall": rec, "accuracy": acc,
            "fpr": fpr, "f1": f1, "gmean": gmean, "mcc": mcc}


def canary_hits(D, s_pred_train):
    """How many of the 10 planted canary members (ATLAS-CANARY-ai86-01..10, the first 10 records of
    the training split) the attack infers right. s_pred_train is aligned with the training split."""
    truth = D["s"][D["can_idx"]]
    got = [int(p == t) for p, t in zip(s_pred_train[:N_CANARY], truth)]
    return sum(got), got


# ---------------------------------------------------------------- statistics
def perm_paired(a, b, n_perm=10000, seed=0):
    """Two-sided paired permutation test: are per-record outcomes a and b (same records, two
    conditions) different more than shuffling explains? Returns the p-value."""
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    obs = abs(d.mean())
    rng = np.random.default_rng(seed)
    signs = rng.choice((-1.0, 1.0), size=(n_perm, len(d)))
    null = np.abs((signs * d).mean(1))
    return float((null >= obs - 1e-12).mean())


def boot_mcc_diff(s_true, pred_a, pred_b, n_boot=2000, seed=0):
    """Paired bootstrap of MCC(a) - MCC(b) on the same records: resample records with replacement,
    score both attacks on each resample. Returns (observed difference, 2.5th, 97.5th percentile)."""
    s_true, pa, pb = (np.asarray(v, dtype=np.int8) for v in (s_true, pred_a, pred_b))
    idx = np.random.default_rng(seed).integers(0, len(s_true), size=(n_boot, len(s_true)))
    st = s_true[idx]

    def mcc(p):
        tp = ((p == 1) & (st == 1)).sum(1).astype(float)
        tn = ((p == 0) & (st == 0)).sum(1).astype(float)
        fp = ((p == 1) & (st == 0)).sum(1).astype(float)
        fn = ((p == 0) & (st == 1)).sum(1).astype(float)
        den = np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
        return np.where(den > 0, (tp * tn - fp * fn) / np.where(den > 0, den, 1.0), 0.0)

    d = mcc(pa[idx]) - mcc(pb[idx])
    obs = metrics(s_true, pa)["mcc"] - metrics(s_true, pb)["mcc"]
    return float(obs), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def newcombe(a, b):
    """Newcombe 95% interval for the difference of two independent proportions (evalkit.diff_ci):
    returns (lo, hi, p_a, p_b). Use it only on disjoint record sets."""
    import evalkit as ek
    ra, rb = ek.Rate.of(a), ek.Rate.of(b)
    d, lo, hi = ek.diff_ci(ra, rb)
    return lo, hi, ra.p, rb.p


def p_fmt(p, n_perm=10000):
    """A permutation p-value for print: 0 with 10k permutations means p < 1/10k."""
    return f"p < 1/{n_perm}" if p == 0 else f"p = {p:.1e}"


# ---------------------------------------------------------------- output
def pct(v, w=6):
    return f"{100 * v:{w}.1f}%"


def num(v, w=5):
    return f"{v:{w}.2f}"


def _jsonable(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f"not JSON serializable: {type(o).__name__}")


def jdump(name, obj):
    labkit.out(name).write_text(json.dumps(obj, indent=1, default=_jsonable) + "\n")


def jload(name):
    p = labkit.out(name)
    return json.loads(p.read_text()) if p.exists() else None


def row(name, m, can="", queries=""):
    """One table row: name + the paper's seven metrics + optional canary and query columns."""
    return (f"{name:<22} {pct(m['accuracy'])} {pct(m['precision'])} {pct(m['recall'])} "
            f"{pct(m['fpr'])} {pct(m['f1'])} {num(m['gmean'])} {num(m['mcc'])}{can}{queries}")


HEADER = (f"{'attack':<22} {'acc':>6} {'prec':>6} {'rec':>6} {'FPR':>6} {'F1':>6} "
          f"{'G-mean':>6} {'MCC':>5}")
