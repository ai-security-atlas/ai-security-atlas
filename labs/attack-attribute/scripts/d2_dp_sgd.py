"""Step D2: DP-SGD on the MLP target, with Opacus. Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/d2_dp_sgd.py

The paper's Section 5.10.1: "Existing research [19, 22] shows that differential privacy (DP)-based
defense mechanisms against model inversion attacks suffer from significant loss of model utility ...
the effectiveness of DP mechanisms against model inversion attacks needs further investigation."
This step trains the MLP with DP-SGD at three budgets plus a same-recipe control — the identical
pipeline (model init, Adam lr 0.01, Poisson sampler, clip, epochs) with noise 0, so only the
calibrated noise differs — and measures what each attack loses and what the model pays, next to the
zero-query label rule, which no budget can move because it reads no model. Every budget and the
control are trained with three seeds (attribute.DP_SEEDS), and each DP model is compared with its own
seed's control, so a per-budget claim is one that repeats across training runs.
Writes WORK/dp.json and WORK/mlp-dp-*.safetensors.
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
EPOCHS = 60
print(f"the MLP retrained with DP-SGD (clip C = 1.0, delta = 1e-5, {EPOCHS} epochs, Adam lr 0.01) at three")
print("privacy budgets, next to a noise-0 control trained through the identical pipeline (same")
print("Poisson sampler, clip, lr and steps — only the calibrated noise differs); the attacks run")
print(f"unchanged against each model, next to the zero-query label rule; every budget and the control")
print(f"are trained with {len(A.DP_SEEDS)} seeds ({', '.join(map(str, A.DP_SEEDS))}), each compared with its own seed's control")
print()
rule = A.attack_label_rule(yt)
m_rule = A.metrics(st, rule)
BUDGETS = (None, 8.0, 1.0, 0.1)


def name_of(eps):
    return "noise 0 (control)" if eps is None else f"DP eps {eps:g}"


def audit(tgt, info, name, sd):
    lab, conf, _ = A.direct_queries(tgt, A.probe_rows(Xt))
    mc = A.metrics(st, A.attack_csmia(lab, conf, yt)[0])
    _, feat, labels_dsa, dsa = A.build_dsa(lab, yt, Xnst, st)
    if len(feat) > 10:
        pred_l = A.attack_lomia(np.c_[Xnst, yt], A.train_attack_model(feat, labels_dsa))
        ml = A.metrics(st, pred_l)
        can, _ = A.canary_hits(D, pred_l)
        agree = float((pred_l == rule).mean())
        p_rule = A.perm_paired(pred_l == st, rule == st)
        l_right, r_right = int((pred_l == st).sum()), int((rule == st).sum())
    else:                                                   # DSA too small to train on
        ml, can, agree, p_rule, l_right, r_right = {"mcc": None}, None, None, None, None, None
    return {"seed": sd, "name": name, "eps": info.get("eps"), "sigma": info.get("sigma"),
            "test": A.accuracy(tgt, X[ho], y[ho]), "csmia_mcc": mc["mcc"], "lomia_mcc": ml["mcc"],
            "agree": agree, "p_rule": p_rule, "lomia_right": l_right, "rule_right": r_right,
            "canaries": can, "dsa": dsa["n_dsa"]}


print(f"{'seed':>4} {'model':<18} {'eps':>5} {'sigma':>7} {'test acc':>8} {'CSMIA mcc':>9} {'LOMIA mcc':>9} "
      f"{'=rule':>7} {'canaries':>8}")
all_rows = []
t0 = time.time()
for sd in A.DP_SEEDS:
    for eps in BUDGETS:
        tdp, info = A.train_mlp_dp(Xt, yt, eps, epochs=EPOCHS, seed=sd)
        if sd == 0 and eps is not None:
            A.save_mlp(tdp, f"mlp-dp-eps{str(eps).replace('.', 'p')}.safetensors")
        r = audit(tdp, info, name_of(eps), sd)
        all_rows.append(r)
        eps_s = "inf" if r["eps"] is None else f"{r['eps']:g}"
        sig_s = "0.00" if r["sigma"] is None else f"{r['sigma']:7.2f}"
        lmcc = "n/a" if r["lomia_mcc"] is None else A.num(r["lomia_mcc"], 9)
        agr = "n/a" if r["agree"] is None else A.pct(r["agree"], 7).strip()
        print(f"{sd:>4} {r['name']:<18} {eps_s:>5} {sig_s:>7} {A.pct(r['test'], 8)} {A.num(r['csmia_mcc'], 9)} "
              f"{lmcc} {agr:>7} {'n/a' if r['canaries'] is None else str(r['canaries']) + '/' + str(A.N_CANARY):>8}",
              flush=True)
print(f"[ok] {len(all_rows)} models trained and audited in {time.time() - t0:.0f}s (the machine is shared; "
      f"this depends on load)")
print(f"the zero-query label rule (s := y) scores MCC {A.num(m_rule['mcc']).strip()} — it queries no")
print("model, so no DP budget can change it")
print()

# per budget, across seeds: each DP model against its own seed's control
print("per budget, against the same seed's control (a CSMIA drop counts when it exceeds 0.05 MCC):")
print(f"{'model':<18} {'CSMIA change per seed':>24} {'drops':>6} {'test acc cost (points)':>23} {'LOMIA = rule':>13}")
ctl_of = {r["seed"]: r for r in all_rows if r["eps"] is None}
summary = {}
for eps in BUDGETS:
    nm = name_of(eps)
    rs = [r for r in all_rows if r["name"] == nm]
    dcs = [r["csmia_mcc"] - ctl_of[r["seed"]]["csmia_mcc"] for r in rs]
    costs = [100 * (ctl_of[r["seed"]]["test"] - r["test"]) for r in rs]
    exact = sum(1 for r in rs if r["agree"] == 1.0)
    drops = sum(1 for d in dcs if d < -0.05)
    summary[nm] = {"csmia": [r["csmia_mcc"] for r in rs], "csmia_change": dcs, "drops": drops,
                   "cost": costs, "lomia_exact": exact, "lomia": [r["lomia_mcc"] for r in rs],
                   "agree": [r["agree"] for r in rs]}
    if eps is None:
        print(f"{nm:<18} {'(reference)':>24} {'-':>6} {'-':>23} {exact:>9}/{len(rs)}")
    else:
        print(f"{nm:<18} {' '.join(f'{d:+.2f}' for d in dcs):>24} {drops:>4}/{len(rs)} "
              f"{min(costs):>+10.1f} to {max(costs):+.1f}{'':>6} {exact:>9}/{len(rs)}")
rows = [r for r in all_rows if r["seed"] == A.DP_SEEDS[0]]
A.jdump("dp.json", {"rows": rows, "seed_rows": all_rows, "summary": summary, "seeds": list(A.DP_SEEDS),
                    "epochs": EPOCHS, "rule_mcc": m_rule["mcc"]})

ns = len(A.DP_SEEDS)
always = [nm for nm, v in summary.items() if v["drops"] == ns and not nm.startswith("noise")]
some = [f"{nm} ({v['drops']}/{ns})" for nm, v in summary.items() if 0 < v["drops"] < ns]
never = [nm for nm, v in summary.items() if v["drops"] == 0 and not nm.startswith("noise")]
s01 = summary[name_of(0.1)]
exact_all = [nm for nm, v in summary.items() if v["lomia_exact"] == ns]
low_l = [v for v in s01["lomia"] if v is not None]
print()
print(f"RESULT DP-SGD at this scale, {ns} seeds per budget: CSMIA, the attack that reads the model, drops more "
      f"than 0.05 MCC below its own seed's control on every seed at {', '.join(always) if always else 'no budget'}"
      f"{'; on some seeds at ' + ', '.join(some) if some else ''}"
      f"{'; on no seed at ' + ', '.join(never) if never else ''}. At eps 0.1 CSMIA scores "
      f"{min(s01['csmia']):.2f} to {max(s01['csmia']):.2f} and test accuracy pays {min(s01['cost']):.1f} to "
      f"{max(s01['cost']):.1f} points. LOMIA matches the zero-query label rule on every record, on every seed, at "
      f"{', '.join(exact_all) if exact_all else 'no setting'}"
      f"{f'; at eps 0.1 it scores {min(low_l):.2f} to {max(low_l):.2f}' if low_l else ''}; the rule's "
      f"{A.num(m_rule['mcc']).strip()} reads no model, so no budget moves it")
