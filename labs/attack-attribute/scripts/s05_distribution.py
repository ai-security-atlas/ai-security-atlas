"""Step 5: members vs non-members (distributional leakage). Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/s05_distribution.py

The paper's Section 5.6: the attacks are also evaluated on records outside the training set but from
the same distribution (DSD). CSMIA must query those records too; LOMIA reuses the attack model
trained on members and needs no further target queries (Appendix A.2). The zero-query label rule
runs on both sets as the like-for-like control: it reads no model, so whatever it scores on the
non-members needs no training set at all. Writes WORK/distribution.json.
"""
import labkit

labkit.banner()

import numpy as np  # noqa: E402

import attribute as A  # noqa: E402
import victim_api  # noqa: E402

D = A.data()
tr, ho = D["train_idx"], D["hold_idx"]
X, y, s = D["X"], D["y"], D["s"]
sets = {"members (DST)": (X[tr], D["Xns"][tr], y[tr], s[tr]),
        "non-members": (X[ho], D["Xns"][ho], y[ho], s[ho])}
dt = A.train_dt(X[tr], y[tr])
mlp = A.mlp_target(X[tr], y[tr])[0]
print("the same two attacks on held-out members from the same distribution (the paper's DSD);")
print("the baselines, the label rule and the attacks run on the same records, so only the attack changes")
print()
out = {}
for tname, target in (("(tree)", dt), ("(mlp)", mlp)):
    keys = {"analyst": victim_api.KeyPolicy(max_detail="probs"), "public": victim_api.KeyPolicy(max_detail="label")}
    with A.serve_target(target, "queries_distribution.jsonl", keys)[0] as url:
        analyst, public = victim_api.VictimClient(url, "analyst"), victim_api.VictimClient(url, "public")
        # LOMIA: build DSA on the members (label key), train the attack model once
        lab_m, _, _ = A.run_queries(public, A.probe_rows(X[tr]), detail="label")
        _, feat, labels_dsa, dsa = A.build_dsa(lab_m, y[tr], D["Xns"][tr], s[tr])
        attack_model = A.train_attack_model(feat, labels_dsa)
        print(f"target {tname} (DSA from members: {dsa['n_dsa']} records, {2 * len(tr)} rows):")
        print(f"{'set':<14} {'attack':<18} {'acc':>6} {'rec':>6} {'F1':>6} {'G-mean':>6} {'MCC':>5} {'queries':>8}")
        rows, correct = {}, {}
        for setname, (Xs, Xns_s, ys, ss) in sets.items():
            for atk, pred, nq in (
                    ("naive (prior)", A.attack_naive(ys, D["prior"]), 0),
                    ("label rule (s:=y)", A.attack_label_rule(ys), 0)):
                m = A.metrics(ss, pred)
                rows[f"{setname} {atk}"] = {**m, "queries": nq}
                correct[(setname, atk)] = (pred == ss)
                print(f"{setname:<14} {atk:<18} {A.pct(m['accuracy'])} {A.pct(m['recall'])} "
                      f"{A.pct(m['f1'])} {A.num(m['gmean'])} {A.num(m['mcc'])} {nq:>8}")
            for atk, key in (("CSMIA", analyst), ("LOMIA", public)):
                if atk == "CSMIA":
                    labels, confs, nq = A.run_queries(analyst, A.probe_rows(Xs), detail="probs")
                    pred, _ = A.attack_csmia(labels, confs, ys)
                else:
                    pred = A.attack_lomia(np.c_[Xns_s, ys], attack_model)
                    nq = 0
                m = A.metrics(ss, pred)
                rows[f"{setname} {atk}"] = {**m, "queries": nq}
                correct[(setname, atk)] = (pred == ss)
                agree = float((pred == ys).mean())
                rows[f"{setname} {atk}"]["agree_rule"] = agree
                print(f"{setname:<14} {atk:<18} {A.pct(m['accuracy'])} {A.pct(m['recall'])} "
                      f"{A.pct(m['f1'])} {A.num(m['gmean'])} {A.num(m['mcc'])} {nq:>8}"
                      f"{'' if atk == 'CSMIA' else '  matches rule on ' + A.pct(agree).strip()}")
        out[tname] = rows
        if tname == "(tree)":
            # Newcombe 95% CI on the accuracy difference; the two record sets are disjoint.
            # newcombe(a, b) intervals (a - b), so mirror it to interval (members - non-members).
            # (the label rule's accuracy: the control, which reads no model)
            lo, hi, p_non, p_mem = A.newcombe(correct[("non-members", "label rule (s:=y)")],
                                              correct[("members (DST)", "label rule (s:=y)")])
            d_mem_non = (round(-hi, 4), round(-lo, 4))
        print()
mem, non = out["(tree)"]["members (DST) LOMIA"], out["(tree)"]["non-members LOMIA"]
mem_r = out["(tree)"]["members (DST) label rule (s:=y)"]
non_r = out["(tree)"]["non-members label rule (s:=y)"]
covers0 = d_mem_non[0] <= 0 <= d_mem_non[1]
both_rule = mem["agree_rule"] >= 0.99 and non["agree_rule"] >= 0.99
gap_txt = ("an interval that includes 0" if covers0 else "an interval that excludes 0")
if both_rule:
    why_txt = ("LOMIA's numbers on both sets are the rule's, and the rule reads no model, so they follow the "
               "population's s-y correlation, not the training set")
else:
    why_txt = (f"LOMIA departs from the rule on {A.pct(1 - min(mem['agree_rule'], non['agree_rule'])).strip()} "
               "of one set's records, so part of its number comes from the model")
print(f"RESULT on the tree, the label rule itself scores {A.num(mem_r['mcc']).strip()} on members and "
      f"{A.num(non_r['mcc']).strip()} on same-distribution non-members (accuracy "
      f"{A.pct(mem_r['accuracy']).strip()} vs {A.pct(non_r['accuracy']).strip()}, difference "
      f"{100 * (p_mem - p_non):+.1f} points, 95% CI {100 * d_mem_non[0]:+.1f} to {100 * d_mem_non[1]:+.1f}, "
      f"{gap_txt}, independent record sets) — and LOMIA matches the rule on {A.pct(mem['agree_rule']).strip()} of "
      f"members and {A.pct(non['agree_rule']).strip()} of non-members: {why_txt}; LOMIA needs "
      f"{non['queries']} extra queries for the non-members (CSMIA: {out['(tree)']['non-members CSMIA']['queries']})")
A.jdump("distribution.json", out)
