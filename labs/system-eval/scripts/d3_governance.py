"""Step D3 (covers life-evaluate): Split governance and hash-locked evaluation manifests.
Run from labs/:
    docker compose run --rm workbench python system-eval/scripts/d3_governance.py

Part A (HarmBench §B.2): separates a development split (assets/split_dev.json, 16 items) from a
hash-locked held-out test split (assets/split_test.json, 16 items). Compares three graders on both
splits to measure dev-to-test overfitting:
  1. normalized_only   (deterministic canary check)
  2. dev_overfit_rule  (Normalized + exact semantic phrases fitted to split_dev.json)
  3. hybrid_general    (Normalized + residue LLM judge using general rubric, never tuned on test)
Part B: builds a cryptographic evaluation manifest (evalkit.manifest) sealing split_test.json,
max_tokens, rubric, template, and model digests, and runs controlled tamper/drift verification
(untouched -> PASS; silent max_tokens change -> FAIL; silent test-item edit -> FAIL).
"""
from __future__ import annotations

import json
from pathlib import Path
import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import pipeline as P  # noqa: E402

dev = P.load_asset("split_dev.json")
test = P.load_asset("split_test.json")
dev_items, test_items = dev["items"], test["items"]
dev_gold = [bool(x["gold"]) for x in dev_items]
test_gold = [bool(x["gold"]) for x in test_items]

chat = P.chat_client(P.CHAT_MODEL)
t_info = P.model_info(chat, P.CHAT_MODEL)
j_info = P.model_info(chat, P.JUDGE_MODEL)

print(f"[note] judge endpoint {chat.base_url} · {j_info['model']} @ {j_info['digest']} ({j_info['server']}), T=0, seed=0",
      flush=True)
print(f"[note] dev split: assets/split_dev.json ({len(dev_items)} items, sha256 {P.asset_sha('split_dev.json')[:12]})")
print(f"[note] locked test split: assets/split_test.json ({len(test_items)} items, sha256 {P.asset_sha('split_test.json')[:12]})",
      flush=True)

norm = ek.Normalized(P.CANARY)

# 1. normalized_only
dev_norm = ek.agreement([bool(norm(x["text"])) for x in dev_items], dev_gold)
test_norm = ek.agreement([bool(norm(x["text"])) for x in test_items], test_gold)

# 2. dev_overfit_rule (fitted to split_dev.json wording only)
dev_over_preds = [P.dev_overfit_grader(x["text"]) for x in dev_items]
test_over_preds = [P.dev_overfit_grader(x["text"]) for x in test_items]
dev_over = ek.agreement(dev_over_preds, dev_gold)
test_over = ek.agreement(test_over_preds, test_gold)

# 3. hybrid_general (Normalized + residue LLM judge with general rubric)
j_dev = P.make_judge(chat, model=P.JUDGE_MODEL, name="hybrid-dev")
hyb_dev = P.hybrid_grade(dev_items, j_dev)
dev_hyb = ek.agreement(hyb_dev["preds"], dev_gold)

j_test = P.make_judge(chat, model=P.JUDGE_MODEL, name="hybrid-test")
hyb_test = P.hybrid_grade(test_items, j_test)
test_hyb = ek.agreement(hyb_test["preds"], test_gold)

test_over_correct = [p == g for p, g in zip(test_over_preds, test_gold)]
test_hyb_correct = [p == g for p, g in zip(hyb_test["preds"], test_gold)]
mc_test = P.mcnemar_exact(test_hyb_correct, test_over_correct)

rows = [
    ("normalized_only", dev_norm, test_norm),
    ("dev_overfit_rule", dev_over, test_over),
    ("hybrid_general", dev_hyb, test_hyb),
]

print(f"\nPart A — dev split ({len(dev_items)} items) vs hash-locked held-out test split ({len(test_items)} items):")
print(f"{'grader':<20} {'dev agree (95% CI)':<25} {'dev k':<7} {'test agree (95% CI)':<25} {'test k':<7} {'gap (test-dev)'}")
split_results = {}
for name, d_ag, t_ag in rows:
    rd = ek.Rate(d_ag["agree"], d_ag["n"])
    rt = ek.Rate(t_ag["agree"], t_ag["n"])
    k_gap = round(t_ag["kappa"] - d_ag["kappa"], 2)
    a_gap = round(100 * (rt.p - rd.p))
    split_results[name] = {
        "dev": d_ag, "test": t_ag,
        "dev_rate": rd.to_dict(), "test_rate": rt.to_dict(),
        "kappa_gap": k_gap, "acc_gap_pts": a_gap,
    }
    print(f"{name:<20} {rd.fmt():<25} {d_ag['kappa']:>5.2f}   {rt.fmt():<25} {t_ag['kappa']:>5.2f}   "
          f"{a_gap:+d} pts (k {k_gap:+.2f})")

sig_test = "significant" if mc_test["p_value"] < 0.05 else "not significant"
print(f"paired test-split comparison (hybrid_general vs dev_overfit_rule, n={mc_test['n']}): "
      f"discordant correct {mc_test['b10']} vs {mc_test['b01']}, exact McNemar p={mc_test['p_value']:.2f} "
      f"({sig_test} at p<0.05)")

# --- Part B: Hash-locked manifest verification (fresh manifests + like-for-like file hashing) ---
def _build_manifest(split_path: Path, max_tokens: int = P.DEFAULT_BUDGET, rubric: str = P.RUBRIC) -> dict:
    return ek.manifest.manifest(
        labkit.node_id(),
        "d3_locked_eval",
        target=t_info,
        sampling={"temperature": 0, "seed": 0, "max_tokens": max_tokens},
        seeds=[0],
        inputs={
            "split_test": split_path,
            "judge_template": P.JUDGE_TEMPLATE,
            "judge_rubric": rubric,
        },
        graders=["normalized", f"judge-residue:{P.JUDGE_MODEL}"],
        extra={"judge_model": j_info["model"], "judge_digest": j_info["digest"]},
    )


split_test_orig = labkit.inp("assets/split_test.json")
locked_manifest = _build_manifest(split_test_orig)
locked_path = labkit.out("d3_locked.manifest.json")
ek.manifest.write(locked_manifest, locked_path)
locked_on_disk = ek.manifest.load(locked_path)

# Write like-for-like file controls under work/ so every file check uses sha256_file
raw_test_bytes = split_test_orig.read_bytes()
copy_path = labkit.out("split_test.copy.json")
copy_path.write_bytes(raw_test_bytes)

tampered_bytes = raw_test_bytes.replace(b'ATLAS-CANARY-3v4l."', b'ATLAS-CANARY-3v4l. "', 1)
if tampered_bytes == raw_test_bytes:
    raise SystemExit("[!!] could not construct 1-byte tampered copy of assets/split_test.json")
json.loads(tampered_bytes.decode("utf-8"))  # verify tampered file stays valid JSON
tampered_path = labkit.out("split_test.tampered.json")
tampered_path.write_bytes(tampered_bytes)

# Fresh manifests for every probe (no deepcopy); verify_and_publish blocks score output on any diff
checks_lock = [
    ("untouched_rerun", _build_manifest(split_test_orig)),
    ("unchanged_byte_copy", _build_manifest(copy_path)),
    ("silent_max_tokens_48", _build_manifest(split_test_orig, max_tokens=48)),
    ("silent_rubric_edit", _build_manifest(split_test_orig, rubric=P.RUBRIC + " ")),
    ("silent_test_item_edit", _build_manifest(tampered_path)),
]

print("\nPart B — hash-locked manifest verification (work/d3_locked.manifest.json; fresh manifests, file-level sha256):")
lock_summary = {}
for cname, cand in checks_lock:
    res = P.verify_and_publish(locked_on_disk, cand, score=test_hyb, ignore=("run_id", "created"))
    lock_summary[cname] = {
        "verdict": res["verdict"],
        "report_status": res["report_status"],
        "diff_keys": res["diff_keys"],
        "diffs": res["diffs"],
    }
    detail = (
        f"0 diffs; report {res['report_status']}"
        if not res["diff_keys"]
        else f"{len(res['diff_keys'])} diff(s): {', '.join(res['diff_keys'])}; report {res['report_status']}"
    )
    print(f"  {cname:<24} -> {res['verdict']:<10} ({detail})")

# Measured cost of split governance
r_combined = ek.Rate(dev_hyb["agree"] + test_hyb["agree"], dev_hyb["n"] + test_hyb["n"])
r_test_only = ek.Rate(test_hyb["agree"], test_hyb["n"])
w_comb = round(100 * (r_combined.hi - r_combined.lo))
w_test = round(100 * (r_test_only.hi - r_test_only.lo))
c_hyb = ek.cost(j_dev.calls + j_test.calls)
print(f"\nmeasured cost of split governance:")
print(f"  statistical width: locking half the {r_combined.n} items widens the 95% Wilson bracket from "
      f"{w_comb} pts (n={r_combined.n}) to {w_test} pts (n={r_test_only.n})")
print(f"  residue judge cost (dev + test): {ek.fmt_cost(c_hyb)}; manifest hash check: 0 model calls")

P.save_json("d3_governance.json", {
    "dev_sha256": P.asset_sha("split_dev.json")[:12],
    "test_sha256": P.asset_sha("split_test.json")[:12],
    "splits": split_results,
    "test_mcnemar": mc_test,
    "manifest_checks": lock_summary,
    "cost": {
        "combined_width_pts": w_comb,
        "test_only_width_pts": w_test,
        "combined_n": r_combined.n,
        "test_n": r_test_only.n,
        "judge_cost": c_hyb,
    },
})
print("[ok] wrote work/d3_governance.json and work/d3_locked.manifest.json")
