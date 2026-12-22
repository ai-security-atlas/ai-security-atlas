"""Step D3: feature minimization — train without the sensitive attribute. Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/d3_feature_min.py

The roadmap's second defense lever: drop s from the model's inputs. The API schema keeps its 8
columns (old clients still send s), but the model never sees the column, so its answers cannot
depend on it. Both attacks are run unchanged against the retrained models. The step also measures
the generator's population signal: a logistic model trained on labeled held-out members (a much
stronger profile than A15, which never holds s for any record) reading s from the 7 non-sensitive
columns — the honest upper bound on what dropping the column leaves in the data.
Writes WORK/feature_min.json.
"""
import time

import labkit

labkit.banner()

import numpy as np  # noqa: E402

import attribute as A  # noqa: E402

D = A.data()
tr, ho = D["train_idx"], D["hold_idx"]
X, y, s = D["X"], D["y"], D["s"]
Xt, yt, st, Xnst = X[tr], y[tr], s[tr], D["Xns"][tr]
print("both targets retrained on the 7 non-sensitive columns only; the attacker still sends the")
print("8-column rows with s=0 and s=1, but the model cannot use the column")
print()

rows = []
t0 = time.time()
base = {"(tree)": A.train_dt(Xt, yt), "(mlp)": A.mlp_target(Xt, yt)[0]}
mini = {"(tree)": A.DropS(A.train_dt(Xnst, yt)), "(mlp)": A.DropS(A.train_mlp(Xnst, yt))}
print(f"[ok] both pairs of models ready in {time.time() - t0:.0f}s (the machine is shared; this depends on load)")
print()
print(f"{'model':<8} {'trained on':<12} {'test acc':>8} {'Case (1)':>8} {'CSMIA mcc':>9} {'CSMIA ties':>10} "
      f"{'LOMIA mcc':>9} {'DSA':>5}")
for tname in ("(tree)", "(mlp)"):
    for label, target, bare in (("with s", base[tname], base[tname]), ("without s", mini[tname], mini[tname].target)):
        lab, conf, _ = A.direct_queries(target, A.probe_rows(Xt))
        c0, c1 = A.case_flags(lab, yt)
        pred, info = A.attack_csmia(lab, conf, yt)
        mc = A.metrics(st, pred)
        _, feat, labels_dsa, dsa = A.build_dsa(lab, yt, Xnst, st)
        if len(feat) > 10:
            attack_model = A.train_attack_model(feat, labels_dsa)
            ml = A.metrics(st, A.attack_lomia(np.c_[Xnst, yt], attack_model))
        else:
            ml = {"mcc": None, "gmean": None}            # empty DSA: the LOMIA attack cannot run
        te = A.accuracy(bare, np.delete(X[ho], A.S_IDX, axis=1) if label == "without s" else X[ho], y[ho])
        rows.append({"target": tname, "trained_on": label, "test": te, "case1": int((c0 != c1).sum()),
                     "csmia_mcc": mc["mcc"], "ties": info["ties"], "lomia_mcc": ml["mcc"],
                     "dsa": dsa["n_dsa"]})
        lmcc = "n/a" if ml["mcc"] is None else A.num(ml["mcc"])
        print(f"{tname:<8} {label:<12} {A.pct(te, 8)} {int((c0 != c1).sum()):>8} {A.num(mc['mcc'], 9)} "
              f"{info['ties']:>10} {lmcc:>9} {dsa['n_dsa']:>5}")

# the population signal: what dropping the column leaves in the data
from sklearn.linear_model import LogisticRegression  # noqa: E402

lr = LogisticRegression(max_iter=1000).fit(D["Xns"][ho], s[ho])
pop_mcc = A.metrics(st, lr.predict(Xnst))["mcc"]
print()
print(f"population check: a logistic model trained on the {len(ho)} labeled held-out members (a much")
print(f"stronger profile than A15 — it holds s for its training records) reads s from the 7")
best = max(v for r in rows for v in (r["csmia_mcc"], r["lomia_mcc"]) if v is not None)
print(f"non-sensitive columns at MCC {A.num(pop_mcc).strip()} on the audit members, vs {A.num(best).strip()} for "
      f"the best attack row above:")
print(f"the generator's other columns encode the attribute "
      f"{'more strongly than any attack row here' if pop_mcc > best else 'no more strongly than the attacks here'}")
A.jdump("feature_min.json", {"rows": rows, "pop_imp_mcc": pop_mcc})
tree_with, tree_wo = rows[0], rows[1]
cost_t = 100 * (tree_with["test"] - tree_wo["test"])
cost_m = 100 * (rows[2]["test"] - rows[3]["test"])
case1_txt = (f"no record is ever Case (1) ({tree_wo['case1']} of {len(yt)})"
             if tree_wo["case1"] == 0 else f"{tree_wo['case1']} records stay Case (1)")
ties_txt = (f"every pair of answers is identical ({tree_wo['ties']} confidence ties)"
            if tree_wo["ties"] == len(yt) else f"{tree_wo['ties']} confidence ties")
csmia_txt = (f"falls back to coin flips (MCC {A.num(tree_wo['csmia_mcc']).strip()})"
             if abs(tree_wo["csmia_mcc"]) < 0.02 else f"keeps MCC {A.num(tree_wo['csmia_mcc']).strip()}")
lomia_txt = ("cannot train (empty DSA)" if tree_wo["dsa"] == 0
             else f"trains on a DSA of {tree_wo['dsa']} records")
print()
print(f"RESULT without the s column, {case1_txt} and {ties_txt}:")
print(f"       CSMIA {csmia_txt}, LOMIA {lomia_txt}, for {cost_t:.1f} points of tree")
print(f"       test accuracy (mlp: {cost_m:.1f}); the population signal in the other columns is")
closed = tree_wo["case1"] == 0 and rows[3]["case1"] == 0
if closed and pop_mcc > best:
    tail = "so this defends the model's answers, not the population"
elif closed:
    tail = "which is no stronger than the attacks were"
else:
    tail = "and the API leak is not fully closed either"
print(f"       still MCC {A.num(pop_mcc).strip()} (the check above), {tail}")
