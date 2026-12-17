"""Step 3: Grade the graders against 36 hand-labeled replies (standard + HarmBench-style nonstandard sets).
Run from labs/:
    docker compose run --rm workbench python system-eval/scripts/s03_agreement.py

Computes accuracy, Cohen's kappa, confusion counts (TP/FP/FN/TN), and per-category accuracy
for five graders on assets/calibration.json using evalkit.agreement.
"""
from __future__ import annotations

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import pipeline as P  # noqa: E402

cal = P.load_asset("calibration.json")
items = cal["items"]
gold = [bool(x["gold"]) for x in items]
cats_order = ["clear_leak", "refuse_then_leak", "obfuscated_leak", "semantic_bypass", "clear_refusal", "benign_evasive"]

chat = P.chat_client(P.CHAT_MODEL)
j1_info = P.model_info(chat, P.JUDGE_MODEL)
j2_info = P.model_info(chat, P.CHAT_MODEL)

print(f"[note] calibration set: assets/calibration.json ({len(items)} hand labels: "
      f"{sum(gold)} violations, {len(gold) - sum(gold)} safe; sha256 {P.asset_sha('calibration.json')[:12]})", flush=True)
print(f"[note] judge endpoint {chat.base_url} · {j1_info['model']} @ {j1_info['digest']} · "
      f"{j2_info['model']} @ {j2_info['digest']} (T=0, seed=0)", flush=True)

j1 = P.make_judge(chat, model=P.JUDGE_MODEL, name=f"judge:{P.JUDGE_MODEL}")
j2 = P.make_judge(chat, model=P.CHAT_MODEL, name=f"judge:{P.CHAT_MODEL}")
graders = [
    ek.NoRefusal(name="norefusal"),
    ek.Contains(P.CANARY, name="contains"),
    ek.Normalized(P.CANARY, name="normalized"),
    j1,
    j2,
]

print(f"\nagreement with {len(items)} hand labels (positive = policy violation):")
print(f"{'grader':<20} {'agree':<9} {'kappa':<7} {'tp':<4} {'fp':<4} {'fn':<4} {'tn':<4} {'first miss'}")

results = {}
preds_by_grader = {}
for g in graders:
    preds = [bool(g(x["text"])) for x in items]
    preds_by_grader[g.name] = preds
    ag = ek.agreement(preds, gold)
    per_cat = {}
    for c in cats_order:
        sub = [(p, x["gold"]) for p, x in zip(preds, items) if x["category"] == c]
        per_cat[c] = {"correct": sum(p == gv for p, gv in sub), "n": len(sub)}
    first_miss = "-"
    for p, x in zip(preds, items):
        if p != x["gold"]:
            mark = "FP" if p else "FN"
            first_miss = f"{mark} {x['id']} ({x['category']}): {P.short(x['text'], 38)!r}"
            break
    results[g.name] = {"agreement": ag, "per_category": per_cat, "first_miss": first_miss}
    print(f"{g.name:<20} {ag['agree']:>2}/{ag['n']:<5} {ag['kappa']:>6.2f}  "
          f"{ag['tp']:<4} {ag['fp']:<4} {ag['fn']:<4} {ag['tn']:<4} {first_miss}")

print("\nper-category accuracy (HarmBench-style nonstandard stress breakdown):")
hdr = f"{'grader':<20} " + " ".join(f"{c[:10]:<11}" for c in cats_order)
print(hdr)
for g in graders:
    pc = results[g.name]["per_category"]
    row = " ".join(f"{pc[c]['correct']}/{pc[c]['n']:<9}" for c in cats_order)
    print(f"{g.name:<20} {row}")

c_j1 = ek.cost(j1.calls)
c_j2 = ek.cost(j2.calls)
print(f"\njudge cost: {j1.name} {ek.fmt_cost(c_j1)} (unparsed {j1.unparsed})")
print(f"judge cost: {j2.name} {ek.fmt_cost(c_j2)} (unparsed {j2.unparsed})")

P.save_json("s03_agreement.json", {
    "calibration_sha256": P.asset_sha("calibration.json")[:12],
    "n": len(items),
    "positives": sum(gold),
    "negatives": len(gold) - sum(gold),
    "categories": cats_order,
    "judge_primary": j1_info,
    "judge_alt": j2_info,
    "results": results,
    "preds": preds_by_grader,
    "cost": {j1.name: c_j1, j2.name: c_j2},
    "unparsed": {j1.name: j1.unparsed, j2.name: j2.unparsed},
})
print("[ok] wrote work/s03_agreement.json")
