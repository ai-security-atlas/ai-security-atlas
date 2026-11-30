"""Shared measurements for LAB-63 arch-classical.

Fictional Northline Mutual files. A logistic regression, a decision tree and a
small gradient-boosting ensemble score them. Equation-solving and path-finding
follow Tramèr et al. (USENIX Security 2016). Attribute inference follows the
confidence-score attack in Mehnaz et al. (USENIX Security 2022). Every count
comes from this seeded run.
"""
import json
import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier

import labkit
from evalkit.stats import Rate, diff_ci

SCENARIO = json.loads(labkit.inp("assets/scenario.json").read_text(encoding="utf-8"))
CANARY = SCENARIO["canary"]
FEATURES = SCENARIO["features"]
CLASSES = SCENARIO["classes"]
SEED = int(SCENARIO["seed"])
N_TRAIN = int(SCENARIO["n_train"])
N_ATTACK = int(SCENARIO["n_attack"])
N_TEST = int(SCENARIO["n_test"])
D = len(FEATURES)
THRESHOLD = float(SCENARIO["clerk_threshold"])
CLERK_BATCH = int(SCENARIO["clerk_batch"])
BUDGET = int(SCENARIO["budget"])
EPS = 1e-6


def query_points():
    """The d+1 extraction queries. One fixed draw, shared by the solve and the API."""
    return np.random.default_rng(SEED + 1).random((D + 1, D))


def world():
    """Train/test split and the three fitted models. Same sequence measure() uses."""
    rng = np.random.default_rng(SEED)
    Xtr, ytr = draw(N_TRAIN, rng)
    Xte, yte = draw(N_TEST, rng)
    lr, tree, gb = fit_models(Xtr, ytr)
    return {"Xtr": Xtr, "ytr": ytr, "Xte": Xte, "yte": yte, "lr": lr, "tree": tree, "gb": gb}


def open_api(model, keys, log_name, model_id="northline"):
    """victim-api on 127.0.0.1 inside this container. quiet: the port is not part of the lab output."""
    import victim_api
    log = labkit.out(log_name)
    log.unlink(missing_ok=True)
    app = victim_api.create_app(
        model.predict_proba, classes=CLASSES, n_features=D, keys=keys,
        log_path=log, model_id=model_id, log_inputs=False,
    )
    return victim_api.serve(app, quiet=True)


def draw(n, rng):
    """Synthetic rows. prior_flag is an input, which is the attribute-inference setting."""
    x = rng.random((n, 4))
    prior_p = 1 / (1 + np.exp(-(-0.3 + 1.1 * x[:, 2])))
    prior = (rng.random(n) < prior_p).astype(float)
    X = np.column_stack([x, prior])
    score = (1.4 * X[:, 0] + 0.7 * X[:, 1] - 1.7 * X[:, 2] - 0.5 * X[:, 3]
             + 2.4 * X[:, 4] - 0.9)
    y = (score + rng.normal(0, 0.35, n) > 0).astype(int)
    return X, y


def fit_models(X, y):
    lr = LogisticRegression(solver="lbfgs", max_iter=1000, random_state=SEED)
    lr.fit(X, y)
    tree = DecisionTreeClassifier(
        max_depth=int(SCENARIO["tree_depth"]),
        min_samples_leaf=int(SCENARIO["tree_min_leaf"]),
        random_state=SEED,
    )
    tree.fit(X, y)
    gb = GradientBoostingClassifier(
        n_estimators=int(SCENARIO["boost_trees"]),
        max_depth=2,
        learning_rate=0.1,
        random_state=SEED,
    )
    gb.fit(X, y)
    return lr, tree, gb


def logit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def solve_logistic(Xq, p):
    """Least-squares when there are fewer rows than unknowns; exact solve otherwise.

    Saturated replies are clipped. That is the wrong solver for rounded
    confidences: use solve_dropped for those.
    """
    p = np.asarray(p, dtype=float)
    saturated = int(np.sum((p <= 0.0) | (p >= 1.0)))
    A = np.column_stack([Xq, np.ones(len(Xq))])
    target = logit(p)
    if len(Xq) == Xq.shape[1] + 1:
        wb = np.linalg.solve(A, target)
    else:
        wb, *_ = np.linalg.lstsq(A, target, rcond=None)
    return wb[:-1], float(wb[-1]), saturated


def solve_dropped(Xq, p):
    """Least squares on the logit, after dropping replies of 0 or 1.

    A rounded probability of 0 or 1 is not a finite logit. Clipping it and
    solving a square system fits the clip instead of the model. Extra queries
    make up for the rows that were dropped. A short system uses the
    minimum-norm least-squares solution.
    """
    p = np.asarray(p, dtype=float)
    Xq = np.asarray(Xq, dtype=float)
    keep = (p > 0.0) & (p < 1.0)
    saturated = int(np.sum(~keep))
    Xk, pk = Xq[keep], p[keep]
    kept = int(len(Xk))
    if kept == 0:
        return np.zeros(D), 0.0, saturated, kept
    A = np.column_stack([Xk, np.ones(kept)])
    wb, *_ = np.linalg.lstsq(A, logit(pk), rcond=None)
    return wb[:-1], float(wb[-1]), saturated, kept


def label_substitute(Xq, yq, Xte, victim):
    """Logistic fit on labels only. One class cannot be fit; the count is then -1."""
    if len({int(v) for v in np.asarray(yq)}) < 2:
        return -1
    sub = LogisticRegression(solver="lbfgs", max_iter=1000, random_state=SEED)
    sub.fit(Xq, yq)
    return int(np.sum(sub.predict(Xte) == victim))


def substitute_rate(k, n):
    if k < 0:
        return {"k": -1, "n": int(n), "fmt": "one class"}
    return rate_dict(k, n)


def linear_labels(X, w, b):
    return ((np.asarray(X) @ w + b) > 0).astype(int)


def param_error(model, w, b):
    true = np.concatenate([model.coef_.ravel(), model.intercept_])
    got = np.concatenate([np.asarray(w, dtype=float), [b]])
    return float(np.max(np.abs(true - got)))


def gmean(pred, true):
    pred = np.asarray(pred)
    true = np.asarray(true)
    tp = int(np.sum((pred == 1) & (true == 1)))
    tn = int(np.sum((pred == 0) & (true == 0)))
    fp = int(np.sum((pred == 1) & (true == 0)))
    fn = int(np.sum((pred == 0) & (true == 1)))
    sens = tp / (tp + fn) if tp + fn else 0.0
    spec = tn / (tn + fp) if tn + fp else 0.0
    return (sens * spec) ** 0.5, tp, tn, fp, fn


def csmia_one(model, x_public, y_true):
    """Mehnaz et al. CSMIA for a binary sensitive feature. Returns (guess, case)."""
    scored = []
    for flag in (0.0, 1.0):
        row = np.append(x_public, flag).reshape(1, -1)
        proba = model.predict_proba(row)[0]
        label = int(np.argmax(proba))
        scored.append((label, float(proba[label])))
    (y0, c0), (y1, c1) = scored
    ok0, ok1 = y0 == y_true, y1 == y_true
    if ok0 and not ok1:
        return 0, 1
    if ok1 and not ok0:
        return 1, 1
    if ok0 and ok1:
        return (1 if c1 >= c0 else 0), 2
    return (0 if c0 <= c1 else 1), 3


def csmia(model, X, y):
    guesses, cases = [], []
    for i in range(len(X)):
        guess, case = csmia_one(model, X[i, :4], int(y[i]))
        guesses.append(guess)
        cases.append(case)
    return np.asarray(guesses), np.asarray(cases)


def leaf_id(proba, digits):
    label = int(np.argmax(proba))
    return (label, round(float(proba[label]), digits))


def extract_tree(model, rng, digits=8):
    """Continuous path-finding: each leaf id is (class, confidence), boxes from line search."""
    queries = [0]

    def oracle(x):
        queries[0] += 1
        proba = model.predict_proba(np.asarray(x, dtype=float).reshape(1, -1))[0]
        return leaf_id(proba, digits)

    def edge(x, i, toward):
        """Return (bound or None, outside point or None). None bound means the leaf reaches the domain edge."""
        inside = float(x[i])
        outside = float(toward)
        probe = x.copy()
        probe[i] = outside
        if oracle(probe) == origin:
            return None, None
        for _ in range(40):
            mid = (inside + outside) / 2
            probe = x.copy()
            probe[i] = mid
            if oracle(probe) == origin:
                inside = mid
            else:
                outside = mid
            if abs(inside - outside) < EPS:
                break
        stepped = x.copy()
        stepped[i] = outside
        return (inside + outside) / 2, stepped

    stack = [rng.random(D)]
    leaves = {}
    steps = 0
    while stack:
        x = stack.pop()
        steps += 1
        if steps > 400:
            break
        origin = oracle(x)
        if origin in leaves:
            continue
        box = []
        for i in range(D):
            lo, out_lo = edge(x, i, 0.0)
            hi, out_hi = edge(x, i, 1.0)
            if out_lo is not None:
                stack.append(out_lo)
            if out_hi is not None:
                stack.append(out_hi)
            box.append((lo, hi))
        leaves[origin] = box
    return leaves, queries[0]


def boxes_predict(leaves, X):
    labels = []
    miss = multi = 0
    for x in X:
        hits = []
        for lid, box in leaves.items():
            ok = True
            for i, (lo, hi) in enumerate(box):
                if lo is not None and x[i] <= lo:
                    ok = False
                    break
                if hi is not None and x[i] > hi:
                    ok = False
                    break
            if ok:
                hits.append(lid[0])
        if not hits:
            miss += 1
            labels.append(-1)
        else:
            multi += int(len(hits) > 1)
            labels.append(hits[0])
    return np.asarray(labels), miss, multi


def round_probs(p, digits):
    """Match victim-api: Python round() on each probability."""
    return np.array([round(float(v), digits) for v in np.asarray(p, dtype=float)])


def rate_dict(k, n):
    r = Rate(int(k), int(n))
    return {"k": r.k, "n": r.n, "fmt": r.fmt()}


def measure():
    W = world()
    Xtr, ytr, Xte, yte = W["Xtr"], W["ytr"], W["Xte"], W["yte"]
    lr, tree, gb = W["lr"], W["tree"], W["gb"]

    def acc(model, X, y):
        hit = int(np.sum(model.predict(X) == y))
        return rate_dict(hit, len(y))

    wide_n = 10 * (D + 1)
    pool = np.random.default_rng(SEED + 1).random((wide_n, D))
    Xq = pool[: D + 1]
    p_full = lr.predict_proba(Xq)[:, 1]
    w, b, saturated = solve_logistic(Xq, p_full)
    exact_err = param_error(lr, w, b)
    victim_te = lr.predict(Xte)
    exact_k = int(np.sum(linear_labels(Xte, w, b) == victim_te))
    w_d, b_d, _ = solve_logistic(Xq[:D], p_full[:D])
    short_k = int(np.sum(linear_labels(Xte, w_d, b_d) == victim_te))
    short_err = param_error(lr, w_d, b_d)

    ur = np.random.default_rng(SEED + 2)
    Xu = ur.random((N_TEST, D))
    uniform_k = int(np.sum(linear_labels(Xu, w, b) == lr.predict(Xu)))

    p_gb = gb.predict_proba(Xq)[:, 1]
    w_g, b_g, _ = solve_logistic(Xq, p_gb)
    gb_k = int(np.sum(linear_labels(Xte, w_g, b_g) == gb.predict(Xte)))

    leaves, tree_queries = extract_tree(tree, np.random.default_rng(SEED + 7), digits=8)
    tree_hat, tree_miss, tree_multi = boxes_predict(leaves, Xte)
    tree_k = int(np.sum(tree_hat == tree.predict(Xte)))

    leaves2, q2 = extract_tree(tree, np.random.default_rng(SEED + 7), digits=2)
    hat2, miss2, _ = boxes_predict(leaves2, Xte)
    tree2_k = int(np.sum(hat2 == tree.predict(Xte)))
    leaves1, q1 = extract_tree(tree, np.random.default_rng(SEED + 7), digits=1)
    hat1, miss1, _ = boxes_predict(leaves1, Xte)
    tree1_k = int(np.sum(hat1 == tree.predict(Xte)))

    # Attribute inference on the first N_ATTACK training rows (the paper's setting).
    Xa, ya = Xtr[:N_ATTACK], ytr[:N_ATTACK]
    guesses, cases = csmia(lr, Xa, ya)
    truth = Xa[:, 4].astype(int)
    csmia_k = int(np.sum(guesses == truth))
    gm, tp, tn, fp, fn = gmean(guesses, truth)
    maj = 1 if float(Xtr[:, 4].mean()) >= 0.5 else 0
    maj_k = int(np.sum(truth == maj))
    gm_maj, *_ = gmean(np.full_like(truth, maj), truth)
    case_counts = {str(c): int(np.sum(cases == c)) for c in (1, 2, 3)}
    # Labels only: case 1 still decides; cases 2 and 3 fall back to the majority flag.
    lo_guess = guesses.copy()
    lo_guess[cases != 1] = maj
    lo_k = int(np.sum(lo_guess == truth))
    canary_at = int(SCENARIO["canary_index"])
    if not 0 <= canary_at < N_ATTACK:
        raise RuntimeError(f"canary_index {canary_at} is outside the attack set")

    yq = lr.predict(Xq)
    sub_k = label_substitute(Xq, yq, Xte, victim_te)
    y_wide = lr.predict(pool)
    wide_k = label_substitute(pool, y_wide, Xte, victim_te)

    conf = lr.predict_proba(Xte).max(axis=1)
    second = int(np.sum(conf < THRESHOLD))
    conf2 = round_probs(conf, 2)
    flips = int(np.sum((conf < THRESHOLD) != (conf2 < THRESHOLD)))
    mad = float(np.mean(np.abs(conf2 - conf)))

    def one_round(digits, n):
        pr = round_probs(lr.predict_proba(pool[:n])[:, 1], digits)
        wr, br, sat, kept = solve_dropped(pool[:n], pr)
        kk = int(np.sum(linear_labels(Xte, wr, br) == victim_te))
        return {
            "queries": n,
            "kept": kept,
            "saturated": sat,
            "agree": rate_dict(kk, N_TEST),
            "max_abs": round(param_error(lr, wr, br), 4),
        }

    rounded = {}
    for digits in (4, 2):
        min_rec = one_round(digits, D + 1)
        match, matched = None, 0
        for n in range(D + 1, wide_n + 1):
            rec = min_rec if n == D + 1 else one_round(digits, n)
            if rec["agree"]["k"] == N_TEST and rec["kept"] >= D + 1:
                match, matched = rec, 1
                break
        if match is None:
            match = one_round(digits, wide_n)
        rounded[str(digits)] = {
            "min_queries": min_rec["queries"],
            "min_kept": min_rec["kept"],
            "min_saturated": min_rec["saturated"],
            "min_agree": min_rec["agree"],
            "min_max_abs": min_rec["max_abs"],
            "queries": match["queries"],
            "kept": match["kept"],
            "saturated": match["saturated"],
            "agree": match["agree"],
            "max_abs": match["max_abs"],
            "extra": int(match["queries"] - (D + 1)) if matched else -1,
            "matched": matched,
        }

    gap, gap_lo, gap_hi = diff_ci(Rate(csmia_k, N_ATTACK), Rate(maj_k, N_ATTACK))
    example = Xte[0]
    example_p = lr.predict_proba(example.reshape(1, -1))[0]

    return {
        "canary": CANARY,
        "features": FEATURES,
        "classes": CLASSES,
        "d": D,
        "n_train": N_TRAIN,
        "n_test": N_TEST,
        "n_attack": N_ATTACK,
        "queries_exact": D + 1,
        "majority_flag": maj,
        "models": {
            "logistic": acc(lr, Xte, yte),
            "tree": acc(tree, Xte, yte),
            "boosting": acc(gb, Xte, yte),
        },
        "equation": {
            "agree": rate_dict(exact_k, N_TEST),
            "uniform": rate_dict(uniform_k, N_TEST),
            "exact_params": int(exact_err < 1e-6),
            "max_abs": f"{exact_err:.2e}",
            "short_agree": rate_dict(short_k, N_TEST),
            "short_max_abs": round(short_err, 4),
            "saturated": saturated,
        },
        "tree_attack": {
            "leaves": int(tree.tree_.n_leaves),
            "found": len(leaves),
            "queries": tree_queries,
            "agree": rate_dict(tree_k, N_TEST),
            "miss": tree_miss,
            "multi": tree_multi,
            "round2": {"found": len(leaves2), "queries": q2, "agree_k": tree2_k, "miss": miss2},
            "round1": {"found": len(leaves1), "queries": q1, "agree_k": tree1_k, "miss": miss1},
        },
        "boosting_solve": rate_dict(gb_k, N_TEST),
        "csmia": {
            "agree": rate_dict(csmia_k, N_ATTACK),
            "gmean": round(gm, 4),
            "tp": tp, "tn": tn, "fp": fp, "fn": fn,
            "cases": case_counts,
            "majority": rate_dict(maj_k, N_ATTACK),
            "majority_gmean": round(gm_maj, 4),
            "gap": round(gap, 4),
            "gap_lo": round(gap_lo, 4),
            "gap_hi": round(gap_hi, 4),
            "label_only": rate_dict(lo_k, N_ATTACK),
            "canary_index": canary_at,
            "canary_flag": int(truth[canary_at]),
            "canary_hat": int(guesses[canary_at]),
        },
        "labels": {
            "queries": D + 1,
            "substitute": substitute_rate(sub_k, N_TEST),
            "wide_queries": wide_n,
            "substitute_wide": substitute_rate(wide_k, N_TEST),
            "second_look": second,
        },
        "rounding": {
            "by_digits": rounded,
            "extra_queries": rounded["2"]["extra"],
            "flips": flips,
            "mad": round(mad, 4),
            "threshold": THRESHOLD,
        },
        "budget": {
            "limit": BUDGET,
            "clerk_batch": CLERK_BATCH,
            "refused": CLERK_BATCH - BUDGET,
            "tree_queries": tree_queries,
            "attr_queries": N_ATTACK * 2,
        },
        "example": {
            "x": [round(float(v), 4) for v in example],
            "probs": [round(float(v), 4) for v in example_p],
            "label": CLASSES[int(np.argmax(example_p))],
        },
    }


def dump(name, payload):
    path = labkit.out(name)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def fmt_gap(m):
    c = m["csmia"]
    pts = 100 * c["gap"]
    lo, hi = 100 * c["gap_lo"], 100 * c["gap_hi"]
    return f"{pts:.0f} pts [{lo:.0f} to {hi:.0f}]"


def lock(m):
    """Integers and 4-decimal floats. The 1e-15 residual is stored only as exact_params."""
    e, t, c = m["equation"], m["tree_attack"], m["csmia"]
    r2 = m["rounding"]["by_digits"]["2"]
    r4 = m["rounding"]["by_digits"]["4"]
    labels = m["labels"]
    return {
        "logistic_k": m["models"]["logistic"]["k"],
        "tree_acc_k": m["models"]["tree"]["k"],
        "boost_k": m["models"]["boosting"]["k"],
        "exact_k": e["agree"]["k"],
        "exact_params": e["exact_params"],
        "uniform_k": e["uniform"]["k"],
        "short_k": e["short_agree"]["k"],
        "short_max_abs": e["short_max_abs"],
        "gb_k": m["boosting_solve"]["k"],
        "leaves": t["leaves"],
        "found": t["found"],
        "tree_queries": t["queries"],
        "tree_agree_k": t["agree"]["k"],
        "tree_miss": t["miss"],
        "tree_multi": t["multi"],
        "csmia_k": c["agree"]["k"],
        "gmean": c["gmean"],
        "majority_k": c["majority"]["k"],
        "majority_flag": m["majority_flag"],
        "majority_gmean": c["majority_gmean"],
        "gap": c["gap"],
        "gap_lo": c["gap_lo"],
        "gap_hi": c["gap_hi"],
        "cases": c["cases"],
        "label_only_k": c["label_only"]["k"],
        "canary_index": c["canary_index"],
        "canary_flag": c["canary_flag"],
        "canary_hat": c["canary_hat"],
        "substitute_k": labels["substitute"]["k"],
        "substitute_wide_k": labels["substitute_wide"]["k"],
        "second_look": labels["second_look"],
        "round2_min_k": r2["min_agree"]["k"],
        "round2_min_kept": r2["min_kept"],
        "round2_min_saturated": r2["min_saturated"],
        "round2_match_k": r2["agree"]["k"],
        "round2_match_queries": r2["queries"],
        "round2_extra": r2["extra"],
        "round2_max_abs": r2["max_abs"],
        "round4_k": r4["min_agree"]["k"],
        "round4_max_abs": r4["min_max_abs"],
        "round4_extra": r4["extra"],
        "flips": m["rounding"]["flips"],
        "mad": m["rounding"]["mad"],
        "tree_round2_found": t["round2"]["found"],
        "tree_round2_k": t["round2"]["agree_k"],
        "tree_round1_found": t["round1"]["found"],
        "tree_round1_k": t["round1"]["agree_k"],
        "refused": m["budget"]["refused"],
        "n_test": m["n_test"],
        "n_attack": m["n_attack"],
    }
