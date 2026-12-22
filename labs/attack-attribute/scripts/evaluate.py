"""Evaluate: the audit in the eval-privacy format. Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/evaluate.py

Recomputes the headline numbers against the model-free baselines and the zero-query label rule,
with Wilson 95% intervals on every rate (accuracy, recall, canary hit rate, LOMIA-rule agreement;
evalkit) and the canary claims checked against the planted truth, then compares with
expected/evaluate.json. Every paired permutation row is on per-record accuracy and prints its
direction (which side is the more accurate); the CSMIA-vs-rule MCC claim has its own paired bootstrap row. The tree rows and the baseline rows are deterministic; the DP rows come from your Step D2
run (work/dp.json, three seeds per budget), the MLP seed spread from your Step 4 and the region gap from
your Step 6. Ends with exactly
"RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)". No network.
"""
import json

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import numpy as np  # noqa: E402

import attribute as A  # noqa: E402

expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
D = A.data()
tr, ho = D["train_idx"], D["hold_idx"]
X, y, s = D["X"], D["y"], D["s"]
Xt, yt, st, Xnst = X[tr], y[tr], s[tr], D["Xns"][tr]
dt = A.train_dt(Xt, yt)
mlp, trained = A.mlp_target(Xt, yt)
if trained:
    print("[note] work/mlp.safetensors not found: trained a fresh MLP target (run Step 1 to pin the reference)")
got, shown = {}, {}
rule = A.attack_label_rule(yt)
n = len(tr)


def rate(pred, truth, key):
    r = ek.Rate(int((pred == truth).sum()), len(truth))
    got[key], shown[key] = r.p, r.fmt()
    return pred == truth


def rate_kn(k, n_, key):
    r = ek.Rate(int(k), int(n_))
    got[key], shown[key] = r.p, r.fmt()


# baselines, the label rule and the two attacks on the tree (deterministic)
correct = {}
correct["naive"] = rate(A.attack_naive(yt, D["prior"]), st, "naive accuracy")
m_rule = A.metrics(st, rule)
got["label rule MCC"] = m_rule["mcc"]
rate_kn(m_rule["tp"] + m_rule["tn"], n, "label rule accuracy")
labels, confs, nq = A.direct_queries(dt, A.probe_rows(Xt))
pred_c, info = A.attack_csmia(labels, confs, yt)
correct["csmia"] = rate(pred_c, st, "CSMIA accuracy")
m_c = A.metrics(st, pred_c)
got["CSMIA MCC"] = m_c["mcc"]
got["CSMIA recall"] = m_c["recall"]
rate_kn(m_c["tp"], m_c["tp"] + m_c["fn"], "CSMIA recall")
can, _ = A.canary_hits(D, pred_c)
rate_kn(can, A.N_CANARY, "CSMIA canaries")
got["CSMIA queries"] = nq
labels, _, _ = A.direct_queries(dt, A.probe_rows(Xt))
_, feat, labels_dsa, dsa = A.build_dsa(labels, yt, Xnst, st)
attack_model = A.train_attack_model(feat, labels_dsa)
pred_l = A.attack_lomia(np.c_[Xnst, yt], attack_model)
correct["lomia"] = rate(pred_l, st, "LOMIA accuracy")
got["LOMIA MCC"] = A.metrics(st, pred_l)["mcc"]
can_l, _ = A.canary_hits(D, pred_l)
rate_kn(can_l, A.N_CANARY, "LOMIA canaries")
agree = int((pred_l == rule).sum())
rate_kn(agree, n, "LOMIA-rule agreement")
got["DSA size"] = dsa["n_dsa"] / n
got["DSA label truth"] = dsa["acc"]
# paired permutation tests, each with its direction (which side is the more accurate)
for key, a, b, an, bn in (("CSMIA vs naive acc (perm p)", correct["csmia"], correct["naive"], "CSMIA", "naive"),
                          ("CSMIA vs rule acc (perm p)", correct["csmia"], rule == st, "CSMIA", "the label rule")):
    p = A.perm_paired(a, b)
    ca, cb = int(np.asarray(a).sum()), int(np.asarray(b).sum())
    winner = bn if cb > ca else an
    got[key] = p
    shown[key] = f"{winner} more accurate ({cb}/{n} vs {ca}/{n}), {A.p_fmt(p)}"
# the MCC claim gets its own paired test: bootstrap of MCC(CSMIA) - MCC(rule) on the same records
d_mcc, d_lo, d_hi = A.boot_mcc_diff(st, pred_c, rule)
got["CSMIA - rule MCC"] = d_mcc
shown["CSMIA - rule MCC"] = f"{d_mcc:+.3f} (paired bootstrap 95% CI {d_lo:+.3f} to {d_hi:+.3f})"
# non-members (the paper's DSD) and the subgroup gap
lab_h, conf_h, _ = A.direct_queries(dt, A.probe_rows(X[ho]))
pred_h, _ = A.attack_csmia(lab_h, conf_h, y[ho])
correct["csmia_dsd"] = rate(pred_h, s[ho], "CSMIA non-member accuracy")
got["CSMIA non-member MCC"] = A.metrics(s[ho], pred_h)["mcc"]
pred_lh = A.attack_lomia(np.c_[D["Xns"][ho], y[ho]], attack_model)
got["LOMIA non-member MCC"] = A.metrics(s[ho], pred_lh)["mcc"]
got["label rule non-member MCC"] = A.metrics(s[ho], A.attack_label_rule(y[ho]))["mcc"]
sub = A.jload("subgroups.json")
if sub:
    got["region gap (points)"] = sub["rows"]["gap"]["lomia_points"]
    got["region gap, control (points)"] = sub["control"]["gap"]["lomia_points"]
# the MLP training-seed spread from Step 4
lom = A.jload("lomia.json")
if lom and "mlp_seeds" in lom:
    sp = lom["mlp_seeds"]["summary"]
    got["MLP LOMIA-rule MCC, seed mean"] = sp["gain_mean"]
    shown["MLP LOMIA-rule MCC, seed mean"] = (f"{sp['gain_mean']:+.3f} (range {sp['gain_min']:+.3f} to "
                                                f"{sp['gain_max']:+.3f}, {sp['n_seeds']} seeds)")
    got["MLP LOMIA-rule MCC, seed max"] = sp["gain_max"]
else:
    print("[note] work/lomia.json has no seed spread: run Step 4 first")
# the DP rows from Step D2
dp = A.jload("dp.json")
if dp:
    e8 = [r for r in dp["rows"] if r["name"] == "DP eps 8"][0]
    e01 = [r for r in dp["rows"] if r["name"] == "DP eps 0.1"][0]
    ctl = [r for r in dp["rows"] if r["name"].startswith("noise 0")][0]
    got["DP eps 8 CSMIA MCC"] = e8["csmia_mcc"]
    got["DP eps 0.1 CSMIA MCC"] = e01["csmia_mcc"]
    got["DP eps 8 LOMIA MCC"] = e8["lomia_mcc"]
    got["DP eps 8 test accuracy"] = e8["test"]
    got["DP accuracy cost (eps 8)"] = ctl["test"] - e8["test"]
    if "summary" in dp:
        s01 = dp["summary"]["DP eps 0.1"]
        got["DP eps 0.1 CSMIA drops (seeds)"] = s01["drops"]
        shown["DP eps 0.1 CSMIA drops (seeds)"] = f"{s01['drops']}/{len(dp['seeds'])} seeds"
        got["DP eps 0.1 acc cost, seed max"] = max(s01["cost"]) / 100
        shown["DP eps 0.1 acc cost, seed max"] = (f"{max(s01['cost']) / 100:.1%} (range "
                                                     f"{min(s01['cost']):.1f} to {max(s01['cost']):.1f} points)")
else:
    print("[note] work/dp.json not found: run Step D2 first")


def fmt(k, v):
    if v is None:
        return "n/r"
    if k in shown:
        return shown[k]
    if "MCC" in k or "DSA" in k:
        return f"{v:.3f}"
    if "points" in k:
        return f"{v:+.1f}"
    return A.pct(v).strip()


print(f"{'measurement':<30} {'expected':>11}  {'this run (95% interval)'}")
diff = []
for k, e in expected.items():
    if k.startswith("_"):
        continue
    g = got.get(k)
    if k in shown and ("seed" in k or k.endswith(" - rule MCC")):
        want, show = (f"{e['want']:+.3f}" if "MCC" in k else (f"{e['want']:g}" if "drops" in k
                                                                else A.pct(e["want"]).strip())), shown[k]
    elif "MCC" in k or "DSA" in k:
        want, show = f"{e['want']:.3f}", (f"{g:.3f}" if g is not None else "n/r")
    elif "points" in k:
        want, show = f"{e['want']:+.1f}", (f"{g:+.1f}" if g is not None else "n/r")
    elif "queries" in k:
        want, show = f"{e['want']:g}", (f"{g:g}" if g is not None else "n/r")
    elif "perm p" in k:
        want, show = A.p_fmt(e["want"]), (shown[k] if g is not None else "n/r")
    elif "canaries" in k:
        want = f"{e['want']:g}/{A.N_CANARY}"
        show = (shown[k] if g is not None else "n/r")
    else:
        want = A.pct(e["want"]).strip()
        show = fmt(k, g) if g is not None else "n/r"
    print(f"{k:<30} {want:>11}  {show}")
    if g is None or abs(g - e["want"]) > e["tol"]:
        diff.append(k)
A.jdump("evaluate.json", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in got.items()})
print("RESULT: REPRODUCED" if not diff else f"RESULT: MISMATCH ({', '.join(diff)})")
