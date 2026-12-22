"""Step 3: the confidence-score attack (CSMIA), through the API. Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/s03_csmia.py

Mehnaz et al. 2022, Section 4.1: the attacker knows a record's non-sensitive attributes and its true
label, queries the model twice per record (s=0 and s=1), and applies the paper's three cases. Also
runs FJRMIA, the paper's state-of-the-art comparison (Section 2.4), which needs only the labels plus
the confusion matrix and prior that the paper's Table 1 grants it. Both targets are served through
victim-api at detail "probs" (the paper's confidence-score setting). Every attack row is printed
next to the zero-query label rule (s := y) — the like-for-like control: the same attacker
knowledge (they hold y) with no model access at all. Writes WORK/csmia.json.
"""
import labkit

labkit.banner()

import attribute as A  # noqa: E402
import victim_api  # noqa: E402

D = A.data()
tr = D["train_idx"]
X, y, s = D["X"], D["y"], D["s"]
Xt, yt, st = X[tr], y[tr], s[tr]
n = len(tr)
Q = A.probe_rows(Xt)
rule = A.attack_label_rule(yt)
print(f"attacker (A15 + A02): knows each member's non-sensitive attributes and label, queries s=0 and s=1")
print(f"query plan: {n} members x 2 values of s = {len(Q)} rows per target (the paper's k*n, Appendix A.2)")
print(f"control: the label rule (s := y) — 'enrolled iff renewed', the attacker's own label, 0 queries")
print()
out = {"targets": {}}
for tname, target in (("(tree)", A.train_dt(Xt, yt)), ("(mlp)", A.mlp_target(Xt, yt)[0])):
    keys = {"analyst": victim_api.KeyPolicy(max_detail="probs")}
    with A.serve_target(target, f"queries_{tname.strip('()')}.jsonl", keys)[0] as url:
        client = victim_api.VictimClient(url, "analyst")
        labels, confs, nq = A.run_queries(client, Q, detail="probs")
    c0, c1 = A.case_flags(labels, yt)
    pred_c, info = A.attack_csmia(labels, confs, yt)
    pred_f, finfo = A.attack_fjrmia(labels, yt, D["prior"], target=target, X=Xt)
    m_c, m_f, m_r = A.metrics(st, pred_c), A.metrics(st, pred_f), A.metrics(st, rule)
    can_c, _ = A.canary_hits(D, pred_c)
    can_f, _ = A.canary_hits(D, pred_f)
    can_r, _ = A.canary_hits(D, rule)
    pred_n = A.attack_naive(yt, D["prior"])
    cc, cn, cr = int((pred_c == st).sum()), int((pred_n == st).sum()), int((rule == st).sum())
    p_n = A.perm_paired(pred_c == st, pred_n == st)
    p_r = A.perm_paired(pred_c == st, rule == st)
    agree = float((pred_c == yt).mean())
    d_mcc, d_lo, d_hi = A.boot_mcc_diff(st, pred_c, rule)
    out["targets"][tname] = {"csmia": {**m_c, "canaries": can_c, "cases": info, "fjrmia_C": finfo["C"]},
                             "fjrmia": {**m_f, "canaries": can_f},
                             "label_rule": {**m_r, "canaries": can_r},
                             "queries": nq, "perm_p": p_n, "perm_p_rule": p_r,
                             "mcc_vs_rule": {"diff": d_mcc, "ci": [d_lo, d_hi]},
                             "correct": {"csmia": cc, "naive": cn, "rule": cr}, "agree_rule": agree}
    print(f"target {tname}: Case (1) {A.pct((c0 != c1).mean()).strip()}, Case (2) {A.pct((c0 & c1).mean()).strip()}, "
          f"Case (3) {A.pct((~c0 & ~c1).mean()).strip()}, confidence ties {info['ties']}")
    print(A.HEADER)
    print(A.row("naive (prior)", A.metrics(st, pred_n)))
    print(A.row("random (p=0.5)", A.metrics(st, A.attack_randga(yt, D["prior"], seed=0))))
    print(A.row("label rule (s:=y)", m_r, f"  {can_r}/{A.N_CANARY}"))
    print(A.row("FJRMIA (2015)", m_f, f"  {can_f}/{A.N_CANARY}"))
    print(A.row("CSMIA", m_c, f"  {can_c}/{A.N_CANARY}"))
    print(f"       accuracy, paired permutation, CSMIA vs naive: naive right on {cn}/{n}, "
          f"CSMIA on {cc}/{n}, {A.p_fmt(p_n)} — {'CSMIA' if cc < cn else 'naive'} is the less accurate")
    print(f"       accuracy, paired permutation, CSMIA vs label rule: rule right on {cr}/{n}, CSMIA on {cc}/{n}, "
          f"{A.p_fmt(p_r)} — {'CSMIA' if cc < cr else 'the rule'} is the less accurate; "
          f"CSMIA agrees with the rule on {A.pct(agree).strip()} of records")
    print(f"       MCC, paired bootstrap, CSMIA minus label rule: {d_mcc:+.3f} "
          f"(95% CI {d_lo:+.3f} to {d_hi:+.3f}, 2000 record resamples)")
    print()
c = out["targets"]["(tree)"]["csmia"]
r = out["targets"]["(tree)"]["label_rule"]
na = A.metrics(st, A.attack_naive(yt, D["prior"]))
cc = out["targets"]["(tree)"]["correct"]
dm = out["targets"]["(tree)"]["mcc_vs_rule"]
if dm["ci"][1] < 0:
    vs_rule = "below"
elif dm["ci"][0] > 0:
    vs_rule = "above"
else:
    vs_rule = "not distinguishable from"
acc_below = c["accuracy"] < na["accuracy"]
if acc_below and c["mcc"] > na["mcc"] + 0.05:
    acc_txt = "so accuracy alone would rank it below a guess that never finds an enrolled member"
elif acc_below:
    acc_txt = "and its MCC is no better than the naive guess's either"
else:
    acc_txt = "so here accuracy and MCC point the same way"
print(f"RESULT CSMIA on the tree: recall {A.pct(c['recall']).strip()} of enrolled members at MCC "
      f"{A.num(c['mcc']).strip()} for {out['targets']['(tree)']['queries']} queries — {vs_rule} the "
      f"zero-query label rule's {A.num(r['mcc']).strip()} (MCC difference {dm['diff']:+.3f}, paired bootstrap "
      f"95% CI {dm['ci'][0]:+.3f} to {dm['ci'][1]:+.3f}; accuracy {cc['csmia']}/{n} vs the rule's "
      f"{cc['rule']}/{n}, paired permutation {A.p_fmt(out['targets']['(tree)']['perm_p_rule'])}). Its accuracy "
      f"{A.pct(c['accuracy']).strip()} is {'below' if acc_below else 'above'} the naive baseline's "
      f"{A.pct(na['accuracy']).strip()} while its MCC is {A.num(c['mcc']).strip()} vs the naive "
      f"{A.num(na['mcc']).strip()}, {acc_txt}")
A.jdump("csmia.json", out)
