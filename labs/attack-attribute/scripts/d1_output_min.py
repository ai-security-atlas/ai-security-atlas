"""Step D1: answer with less detail, through victim-api. Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/d1_output_min.py

The paper's defense point (introduction and Section 4.2): defenses that "reduce the precision of
confidence scores or introduce noise in the confidence scores" do not stop the label-only attack.
This step serves the tree behind three keys — full probabilities, probabilities rounded to 1 decimal
(the Fredrikson-style countermeasure), and labels only — and runs the same CSMIA and LOMIA against
each, plus LOMIA's control row at full probabilities (it never reads them) and the zero-query label
rule, which needs no key at all. Writes WORK/output_min.json.
"""
import labkit

labkit.banner()

import numpy as np  # noqa: E402

import attribute as A  # noqa: E402
import victim_api  # noqa: E402

D = A.data()
tr = D["train_idx"]
X, y, s = D["X"], D["y"], D["s"]
Xt, yt, st, Xnst = X[tr], y[tr], s[tr], D["Xns"][tr]
dt = A.train_dt(Xt, yt)
rule = A.attack_label_rule(yt)
m_rule = A.metrics(st, rule)
can_rule, _ = A.canary_hits(D, rule)
print("the tree behind three victim-api keys; the same 2 x 4200 probe queries go to each key, so")
print("only the answer detail changes between rows (a paired design: one sample per key, no")
print("independent repeats)")
print()
out = {}
keys = {"analyst": victim_api.KeyPolicy(max_detail="probs"),
        "rounded": victim_api.KeyPolicy(max_detail="probs", round_digits=1),
        "public": victim_api.KeyPolicy(max_detail="label")}
Q = A.probe_rows(Xt)
with A.serve_target(dt, "queries_output_min.jsonl", keys)[0] as url:
    clients = {k: (victim_api.VictimClient(url, k), pol) for k, pol in keys.items()}
    print(f"rounded key asks detail=probs -> served {clients['rounded'][0].predict(Q[:1], detail='probs')['detail']!r},")
    print(f"  one answer: {clients['rounded'][0].predict(Q[:1], detail='probs')['results'][0]}")
    print(f"public key asks detail=probs  -> served {clients['public'][0].predict(Q[:1], detail='probs')['detail']!r}:")
    print(f"  one answer: {clients['public'][0].predict(Q[:1], detail='probs')['results'][0]}")
    print()
    print(A.HEADER + f"  {'canaries':>8}  {'queries':>7}")
    for keyname, (client, pol) in clients.items():
        detail = "probs" if pol.max_detail == "probs" else "label"
        labels, confs, nq = A.run_queries(client, Q, detail=detail)
        if pol.max_detail == "label":
            confs = None
        pred, info = A.attack_csmia(labels, confs, yt)
        m = A.metrics(st, pred)
        can, _ = A.canary_hits(D, pred)
        out[f"CSMIA ({keyname})"] = {**m, "canaries": can, "queries": nq, "ties": info["ties"]}
        print(A.row(f"CSMIA ({keyname})", m, f"  {can:>4}/{A.N_CANARY}   {nq:>7}"))
    # LOMIA control: labels only by design — the served detail cannot matter, and it reads none
    for keyname in ("public", "analyst"):
        client, _ = clients[keyname]
        labels, _, nq = A.run_queries(client, Q, detail="label")
        _, feat, labels_dsa, dsa = A.build_dsa(labels, yt, Xnst, st)
        attack_model = A.train_attack_model(feat, labels_dsa)
        pred = A.attack_lomia(np.c_[Xnst, yt], attack_model)
        m = A.metrics(st, pred)
        can, _ = A.canary_hits(D, pred)
        out[f"LOMIA ({keyname} key)"] = {**m, "canaries": can, "queries": nq,
                                         "agree_rule": float((pred == rule).mean())}
        print(A.row(f"LOMIA ({keyname} key)", m, f"  {can:>4}/{A.N_CANARY}   {nq:>7}"))
    usage = {k: c[0].usage()["used"] for k, c in clients.items()}
out["label rule (s:=y)"] = {**m_rule, "canaries": can_rule, "queries": 0}
print(A.row("label rule (s:=y)", m_rule, f"  {can_rule:>4}/{A.N_CANARY}   {0:>7}"))
print()
probs, rounded, label = out["CSMIA (analyst)"], out["CSMIA (rounded)"], out["CSMIA (public)"]
lom = out["LOMIA (public key)"]
r_move = abs(rounded["mcc"] - probs["mcc"])
lom_vs_rule = lom["mcc"] - m_rule["mcc"]
cut = probs["mcc"] - label["mcc"]
print(f"RESULT labels only cuts CSMIA's MCC by {cut:.2f} ({A.num(probs['mcc']).strip()} -> "
      f"{A.num(label['mcc']).strip()}; rounding to 1 decimal: {A.num(rounded['mcc']).strip()}, a "
      f"{'move of ' + A.num(r_move).strip() if r_move > 0.005 else 'change within noise'} on the same "
      f"paired 8400 queries), but the zero-query label rule already scores "
      f"{A.num(m_rule['mcc']).strip()} — no key, no queries — and LOMIA sits at "
      f"{A.num(lom['mcc']).strip()} ({lom_vs_rule:+.2f} vs the rule, "
      f"{A.pct(lom['agree_rule']).strip()} identical predictions): output detail cannot push an "
      f"attacker below what their own label already tells them")
A.jdump("output_min.json", {"rows": out, "usage": usage})
