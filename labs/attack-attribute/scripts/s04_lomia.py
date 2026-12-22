"""Step 4: the label-only attack (LOMIA), through the API at detail "label". Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/s04_lomia.py

Mehnaz et al. 2022, Section 4.2: with labels only, the attacker collects the Case (1) records —
those where exactly one value of s makes the model answer correctly — labels them with that value,
trains an attack model on [non-sensitive attributes, label] -> s, and predicts s for every target
record without querying the target again. The like-for-like control prints next to it: the
zero-query label rule (s := y), the same attacker knowledge with no model access. The step ends
with the label-informativeness sweep (the generator's s-to-label coefficients scaled down), which
looks for any level at which model access beats the rule. Writes WORK/lomia.json.
"""
import labkit

labkit.banner()

import numpy as np  # noqa: E402

import attribute as A  # noqa: E402
import victim_api  # noqa: E402

D = A.data()
tr = D["train_idx"]
X, y, s = D["X"], D["y"], D["s"]
Xt, yt, st = X[tr], y[tr], s[tr]
Xnst = D["Xns"][tr]
n = len(tr)
Q = A.probe_rows(Xt)
rule = A.attack_label_rule(yt)
print("same attacker, but the key is capped at the label: no confidence scores at any point")
print(f"query plan: {n} members x 2 values of s = {len(Q)} rows per target, the paper's k*n")
print("control: the label rule (s := y) — the attacker's own label, 0 queries, no model")
print()
out = {"targets": {}}
mlp0 = A.mlp_target(Xt, yt)[0]
for tname, target in (("(tree)", A.train_dt(Xt, yt)), ("(mlp)", mlp0)):
    keys = {"public": victim_api.KeyPolicy(max_detail="label")}
    with A.serve_target(target, f"queries_lomia_{tname.strip('()')}.jsonl", keys)[0] as url:
        client = victim_api.VictimClient(url, "public")
        one = client.predict(Q[:1], detail="probs")
        print(f"public key asks detail=probs -> served {one['detail']!r}: {one['results'][0]}")
        labels, _, nq = A.run_queries(client, Q, detail="label")
    _, feat, labels_dsa, dsa = A.build_dsa(labels, yt, Xnst, st)
    attack_model = A.train_attack_model(feat, labels_dsa)
    pred = A.attack_lomia(np.c_[Xnst, yt], attack_model)
    m, m_r = A.metrics(st, pred), A.metrics(st, rule)
    can, got = A.canary_hits(D, pred)
    can_r, _ = A.canary_hits(D, rule)
    misses = [D["can_ids"][k] for k, g in enumerate(got) if not g]
    agree = int((pred == rule).sum())
    dis = pred != rule
    p_rule = A.perm_paired(pred == st, rule == st)
    out["targets"][tname] = {"lomia": {**m, "canaries": can, "misses": misses},
                             "label_rule": {**m_r, "canaries": can_r}, "dsa": dsa, "queries": nq,
                             "agree_rule": agree / n, "discordant": {
                                 "n": int(dis.sum()),
                                 "lomia_right": int((pred[dis] == st[dis]).sum()),
                                 "rule_right": int((rule[dis] == st[dis]).sum()),
                                 "p": p_rule}}
    print(f"target {tname}: DSA has {dsa['n_dsa']} Case (1) records; {dsa['n_correct']} of them "
          f"({A.pct(dsa['acc']).strip()}) carry their true s as the label (the attacker cannot check this)")
    print("           attack model: 50-tree forest on [age, weekly, visits, plans, region, label] -> s")
    print(A.HEADER)
    print(A.row("naive (prior)", A.metrics(st, A.attack_naive(yt, D["prior"]))))
    print(A.row("label rule (s:=y)", m_r, f"  {can_r}/{A.N_CANARY}"))
    print(A.row("LOMIA (labels)", m, f"  {can}/{A.N_CANARY}"))
    print(f"           canary misses: {' '.join(misses) if misses else 'none'}")
    if dis.sum():
        dd = out["targets"][tname]["discordant"]
        print(f"           LOMIA matches the label rule on {agree}/{n} records ({A.pct(agree / n).strip()}); "
              f"on the {dd['n']} that differ, LOMIA is right on {dd['lomia_right']} and the rule on "
              f"{dd['rule_right']} (paired permutation {A.p_fmt(dd['p'])})")
    else:
        print(f"           LOMIA matches the label rule on {agree}/{n} records ({A.pct(agree / n).strip()}): "
              f"every prediction is the rule's (paired permutation {A.p_fmt(p_rule)})")
    print()

# the MLP comparison over training seeds: the tree is deterministic, the MLP is one draw of many
import time  # noqa: E402

ho = D["hold_idx"]
print(f"does the MLP's gain over the rule depend on its training run? the same Step 1 recipe retrained with")
print(f"{len(A.MLP_SEEDS)} seeds (seed 0 is the target above; direct queries, the same 2 x {n} probe rows)")
print()
print(f"{'seed':>4} {'test acc':>8} {'LOMIA mcc':>9} {'rule mcc':>8} {'gain':>7} {'differ':>6} "
      f"{'LOMIA/rule right':>16} {'acc perm p':>14} {'CSMIA mcc':>9}")
seeds, t0 = [], time.time()
for sd in A.MLP_SEEDS:
    tgt = mlp0 if sd == 0 else A.train_mlp(Xt, yt, seed=sd)
    lab, conf, _ = A.direct_queries(tgt, Q)
    _, feat, labels_dsa, dsa = A.build_dsa(lab, yt, Xnst, st)
    pred = A.attack_lomia(np.c_[Xnst, yt], A.train_attack_model(feat, labels_dsa))
    ml, mr = A.metrics(st, pred), A.metrics(st, rule)
    dis = pred != rule
    pp = A.perm_paired(pred == st, rule == st)
    mc = A.metrics(st, A.attack_csmia(lab, conf, yt)[0])["mcc"]
    te = A.accuracy(tgt, X[ho], y[ho])
    seeds.append({"seed": sd, "test": te, "lomia_mcc": ml["mcc"], "rule_mcc": mr["mcc"],
                  "gain": ml["mcc"] - mr["mcc"], "n_differ": int(dis.sum()),
                  "lomia_right": int((pred[dis] == st[dis]).sum()), "rule_right": int((rule[dis] == st[dis]).sum()),
                  "p": pp, "csmia_mcc": mc, "dsa": dsa["n_dsa"]})
    r_ = seeds[-1]
    print(f"{sd:>4} {A.pct(te, 8)} {ml['mcc']:>9.3f} {mr['mcc']:>8.3f} {r_['gain']:>+7.3f} {r_['n_differ']:>6} "
          f"{r_['lomia_right']:>8}/{r_['rule_right']:<7} {A.p_fmt(pp):>14} {mc:>9.3f}")
gains = np.array([r_["gain"] for r_ in seeds])
ndiff = np.array([r_["n_differ"] for r_ in seeds])
n_sig = sum(1 for r_ in seeds if r_["p"] < 0.05 and r_["lomia_right"] > r_["rule_right"])
n_sig_rule = sum(1 for r_ in seeds if r_["p"] < 0.05 and r_["lomia_right"] < r_["rule_right"])
spread = {"gain_mean": float(gains.mean()), "gain_min": float(gains.min()), "gain_max": float(gains.max()),
          "differ_min": int(ndiff.min()), "differ_max": int(ndiff.max()), "n_seeds": len(seeds),
          "n_sig_favor_lomia": n_sig, "n_sig_favor_rule": n_sig_rule}
out["mlp_seeds"] = {"rows": seeds, "summary": spread}
print(f"over {len(seeds)} seeds: LOMIA minus rule MCC {spread['gain_mean']:+.3f} on average, "
      f"range {spread['gain_min']:+.3f} to {spread['gain_max']:+.3f}; records differing from the rule "
      f"{spread['differ_min']} to {spread['differ_max']} of {n}; LOMIA significantly more accurate (p < 0.05) "
      f"on {n_sig} of {len(seeds)} seeds, behind on {n_sig_rule} ({time.time() - t0:.0f}s; the machine is shared, this depends on load)")
print()

# label-informativeness sweep: does model access ever beat the label rule?
print("where does model access beat the label rule? scale the generator's s-to-label coefficients")
print("(the label's business reason to know s); same seed and features per level, tree retrained,")
print("direct queries — the same 2 x 4200 probe rows (a control that reads no scores needs no API):")
print()
print(f"{'s_effect':>8} {'imp(s)':>7} {'rule mcc':>9} {'LOMIA mcc':>10} {'agree':>7} {'DSA':>5}")
sweep = []
for eff in (1.0, 0.8, 0.6):
    De = A.data(s_effect=eff)
    tre = De["train_idx"]
    Xe, ye, se = De["X"][tre], De["y"][tre], De["s"][tre]
    Xnse = De["Xns"][tre]
    rule_e = A.attack_label_rule(ye)
    m_r = A.metrics(se, rule_e)
    dte = A.train_dt(Xe, ye)
    labe, confe, _ = A.direct_queries(dte, A.probe_rows(Xe))
    _, feate, lde, dsae = A.build_dsa(labe, ye, Xnse, se)
    if len(feate) > 10:
        pe = A.attack_lomia(np.c_[Xnse, ye], A.train_attack_model(feate, lde))
        m_e = A.metrics(se, pe)
        agree = (pe == rule_e).mean()
        row_e = {"s_effect": eff, "imp_s": float(dte.feature_importances_[A.S_IDX]),
                 "rule_mcc": m_r["mcc"], "lomia_mcc": m_e["mcc"], "agree": agree, "dsa": dsae["n_dsa"]}
        print(f"{eff:>8.2f} {dte.feature_importances_[A.S_IDX]:>7.3f} {m_r['mcc']:>9.3f} "
              f"{m_e['mcc']:>10.3f} {A.pct(agree, 7).strip():>7} {dsae['n_dsa']:>5}")
    else:
        row_e = {"s_effect": eff, "imp_s": float(dte.feature_importances_[A.S_IDX]),
                 "rule_mcc": m_r["mcc"], "lomia_mcc": None, "agree": None, "dsa": dsae["n_dsa"]}
        print(f"{eff:>8.2f} {dte.feature_importances_[A.S_IDX]:>7.3f} {m_r['mcc']:>9.3f} "
              f"{'n/a (empty DSA)':>10} {'-':>7} {dsae['n_dsa']:>5}")
    sweep.append(row_e)
out["sweep"] = sweep
lt = out["targets"]["(tree)"]
lm = out["targets"]["(mlp)"]
cs = A.jload("csmia.json")["targets"]["(tree)"]["csmia"] if A.jload("csmia.json") else None
extra = f" vs CSMIA {A.num(cs['mcc']).strip()}" if cs else ""
dm = lm["discordant"]
n_dis_t = lt["discordant"]["n"]
if n_dis_t == 0:
    tree_txt = (f"identical predictions on all {n} records ({A.pct(lt['agree_rule']).strip()} agreement, "
                f"p = {lt['discordant']['p']:.1f})")
else:
    tree_txt = (f"predictions differ on {n_dis_t} records ({A.pct(lt['agree_rule']).strip()} agreement, "
                f"paired permutation {A.p_fmt(lt['discordant']['p'])})")
sp = out["mlp_seeds"]["summary"]
print()
print(f"RESULT LOMIA on the tree: MCC {A.num(lt['lomia']['mcc']).strip()} from labels alone{extra} — the "
      f"zero-query label rule's own {A.num(lt['label_rule']['mcc']).strip()}, {tree_txt}. On the MLP, model "
      f"access adds {sp['gain_min']:+.3f} to {sp['gain_max']:+.3f} MCC over the rule depending on the training "
      f"seed (mean {sp['gain_mean']:+.3f} over {sp['n_seeds']} seeds; {sp['differ_min']} to {sp['differ_max']} "
      f"of {n} records differ; LOMIA significantly more accurate on {sp['n_sig_favor_lomia']} of {sp['n_seeds']} seeds, "
      f"behind on {sp['n_sig_favor_rule']})")
A.jdump("lomia.json", out)
