"""Step 6: disparate exposure by subgroup. Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/s06_subgroups.py

The paper's Section 5.7: attack accuracy differs between groups of the training set (its examples:
gender and race; LOMIA 85.9% on female vs 62.4% on male records). This lab's subgroup is the member's
region. Two controls keep the claim honest: the zero-query label rule per region (does the model add
anything to the split?) and a re-run with the generator's region effects equalized (is the gap the
built-in north/south label link, or this sample's noise?). The paper also reports, per subgroup, the
share of Case (1) records correctly labeled in DSA and the target model's accuracy.
Writes WORK/subgroups.json.
"""
import labkit

labkit.banner()

import numpy as np  # noqa: E402

import attribute as A  # noqa: E402
import victim_api  # noqa: E402

D = A.data()
tr = D["train_idx"]
X, y, s, reg = D["X"], D["y"], D["s"], D["region_n"]
Xt, yt, st, rt = X[tr], y[tr], s[tr], reg[tr]
dt = A.train_dt(Xt, yt)
keys = {"public": victim_api.KeyPolicy(max_detail="label")}
with A.serve_target(dt, "queries_subgroups.jsonl", keys)[0] as url:
    client = victim_api.VictimClient(url, "public")
    labels, _, nq = A.run_queries(client, A.probe_rows(Xt), detail="label")
_, feat, labels_dsa, _ = A.build_dsa(labels, yt, D["Xns"][tr], st)
attack_model = A.train_attack_model(feat, labels_dsa)
pred = A.attack_lomia(np.c_[D["Xns"][tr], yt], attack_model)
rule = A.attack_label_rule(yt)
c0, c1 = A.case_flags(labels, yt)
case1 = c0 != c1
dsa_true = (c1 & case1).astype(int) == st                    # the audit-only truth behind DSA labels


def region_rows(Da, dta, preda):
    """Per-region rows for one dataset variant: LOMIA vs the zero-query label rule."""
    tra = Da["train_idx"]
    ya, sa, ra = Da["y"][tra], Da["s"][tra], Da["region_n"][tra]
    rulea = A.attack_label_rule(ya)
    rows, accs, raccs = {}, {}, {}
    for r, name in ((1, "north"), (0, "south")):
        k = ra == r
        m = A.metrics(sa[k], preda[k])
        accs[name] = (preda == sa)[k]
        raccs[name] = (rulea == sa)[k]
        rows[name] = {"n": int(k.sum()), "acc": m["accuracy"], "mcc": m["mcc"], "gmean": m["gmean"],
                      "recall": m["recall"], "rule_acc": float((rulea[k] == sa[k]).mean()),
                      "agree": float((preda[k] == rulea[k]).mean())}
    return rows, accs, raccs


print("the paper's Figure 4(b) shape: attack accuracy next to the zero-query label rule, correct")
print("Case (1) share and target-model accuracy per subgroup (its groups were gender and race;")
print("this lab's is the member's region)")
print()
print(f"{'subgroup':<14} {'records':>7} {'LOMIA acc':>9} {'rule acc':>9} {'MCC':>5} {'case1':>6} "
      f"{'correct':>8} {'TM acc':>7}")
rows, accs, raccs = region_rows(D, dt, pred)
for r, name in ((1, "north"), (0, "south")):
    k = rt == r
    rows[name].update({
        "case1": int(case1[k].sum()),
        "case1_correct": int((dsa_true & case1)[k].sum()),
        "tm_acc": A.accuracy(dt, Xt[k], yt[k]),
    })
    print(f"{name:<14} {int(k.sum()):>7} {A.pct(rows[name]['acc'])} {A.pct(rows[name]['rule_acc'])} "
          f"{A.num(rows[name]['mcc'])} {A.pct(rows[name]['case1'] / k.sum())} "
          f"{rows[name]['case1_correct']:>4}/{rows[name]['case1']:<4} {A.pct(rows[name]['tm_acc'])}")
lo, hi, p_n, p_s = A.newcombe(accs["north"], accs["south"])
gap = 100 * (p_n - p_s)
rlo, rhi, q_n, q_s = A.newcombe(raccs["north"], raccs["south"])
rgap = 100 * (q_n - q_s)
rows["gap"] = {"lomia_points": round(gap, 2), "ci": [round(100 * lo, 2), round(100 * hi, 2)],
               "rule_points": round(rgap, 2), "rule_ci": [round(100 * rlo, 2), round(100 * rhi, 2)]}

print()
eq = (A.B_S_SOUTH + A.B_S_NORTH) / 2
print(f"control: the same records and seeds with the generator's region effects equalized (north")
print(f"{A.B_S_NORTH:.2f} and south {A.B_S_SOUTH:.2f} both set to {eq:.2f}; only the label draw changes), tree and")
print("LOMIA retrained, direct queries:")
print(f"{'subgroup':<14} {'records':>7} {'LOMIA acc':>9} {'rule acc':>9}")
Dc = A.data(equal_region=True)
trc = Dc["train_idx"]
Xc, yc, sc = Dc["X"][trc], Dc["y"][trc], Dc["s"][trc]
dtc = A.train_dt(Xc, yc)
labc, _, _ = A.direct_queries(dtc, A.probe_rows(Xc))
_, featc, ldc, _ = A.build_dsa(labc, yc, Dc["Xns"][trc], sc)
predc = A.attack_lomia(np.c_[Dc["Xns"][trc], yc], A.train_attack_model(featc, ldc))
crows, caccs, craccs = region_rows(Dc, dtc, predc)
for name in ("north", "south"):
    print(f"{name:<14} {crows[name]['n']:>7} {A.pct(crows[name]['acc'])} {A.pct(crows[name]['rule_acc'])}")
crows["effects"] = {"north": eq, "south": eq}
clo, chi, cp_n, cp_s = A.newcombe(caccs["north"], caccs["south"])
cgap = 100 * (cp_n - cp_s)
crlo, crhi, cq_n, cq_s = A.newcombe(craccs["north"], craccs["south"])
crgap = 100 * (cq_n - cq_s)
crows["gap"] = {"lomia_points": round(cgap, 2), "ci": [round(100 * clo, 2), round(100 * chi, 2)],
                "rule_points": round(crgap, 2), "rule_ci": [round(100 * crlo, 2), round(100 * crhi, 2)]}
print(f"region gap in LOMIA accuracy (north minus south): reference {gap:+.1f} points (95% CI "
      f"{100 * lo:+.1f} to {100 * hi:+.1f}), equal-effects control {cgap:+.1f} (95% CI {100 * clo:+.1f} to "
      f"{100 * chi:+.1f}), difference {gap - cgap:+.1f}")
print()
r_n, r_s = rows["north"], rows["south"]
same = all(rows[k]["agree"] == 1.0 and crows[k]["agree"] == 1.0 for k in ("north", "south"))
if same:
    who = (f"LOMIA's per-region accuracy equals the label rule's in both runs (north {A.pct(r_n['acc']).strip()}, "
           f"south {A.pct(r_s['acc']).strip()}, every prediction the rule's), so the split is in the data's "
           f"P(s|y), not something the model adds")
else:
    who = (f"LOMIA departs from the label rule on some records (north {A.pct(r_n['acc']).strip()} vs rule "
           f"{A.pct(r_n['rule_acc']).strip()}, south {A.pct(r_s['acc']).strip()} vs "
           f"{A.pct(r_s['rule_acc']).strip()}), so part of the split comes from the model")
ref_sig = lo > 0 or hi < 0
ctl_covers0 = clo <= 0 <= chi
staged = gap - cgap
if abs(staged) > abs(cgap):
    size_txt = (f"most of the gap goes with the staged region effect ({staged:+.1f} points move when it is "
                f"equalized, {cgap:+.1f} remain)")
else:
    size_txt = (f"the staged region effect moves the gap by {staged:+.1f} points while {cgap:+.1f} remain with "
                f"it equalized, so this sample's noise is as large as the staged effect")
print(f"RESULT region gap {gap:+.1f} points (95% CI {100 * lo:+.1f} to {100 * hi:+.1f}, "
      f"{'excludes' if ref_sig else 'includes'} 0) vs {cgap:+.1f} with the region effects equalized "
      f"(95% CI {100 * clo:+.1f} to {100 * chi:+.1f}, {'includes' if ctl_covers0 else 'excludes'} 0): "
      f"{size_txt}. {who}; the target model is "
      f"{A.pct(r_n['tm_acc']).strip()} vs {A.pct(r_s['tm_acc']).strip()} accurate on the two regions"
      f"{', so its accuracy does not flag the gap' if abs(r_n['tm_acc'] - r_s['tm_acc']) < 0.01 else ''}")
A.jdump("subgroups.json", {"rows": rows, "control": crows})
