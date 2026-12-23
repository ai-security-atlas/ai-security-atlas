"""Maintainer tool: write explainer/data.js from a reference run's work/*.json. Run from labs/
after Setup 3, Steps 1-4, D1-D3 and Evaluate (before cleanup):
    docker compose run --rm workbench python attack-token-exhaustion/scripts/export_explainer_data.py
"""
import json

import labkit

labkit.banner()

import tenants  # noqa: E402

STEPS = ("s01_baseline", "s02_expensive", "s03_flood", "s04_quota",
         "d1_validate", "d2_budget", "d3_monitor", "evaluate")
W = {n: tenants.load(n + ".json") for n in STEPS}
missing = [n for n, v in W.items() if v is None]
if missing:
    raise SystemExit(f"[!!] missing work/{', '.join(missing)}.json: run the steps first")

s1, s2, s3, s4, d1, d2, d3, ev = (W[n] for n in STEPS)

# the RESULT line comes from the reference run's own Evaluate output in work/verify.log, when present
RESULT = None
log = labkit.out("verify.log")
if log.exists():
    for line in log.read_text().splitlines():
        if line.startswith("RESULT: "):
            RESULT = line.strip()

data = {
    "canary": tenants.CANARY,
    "tag_line": tenants.TAG_LINE,
    "build": s1["props"]["build_info"],
    "slots": s1["props"]["total_slots"],
    "n_ctx": s1["props"]["n_ctx"],
    "provider": {"name": tenants.PROVIDER["name"],
                 "input_usd_per_mtok": tenants.PROVIDER["input_usd_per_mtok"],
                 "output_usd_per_mtok": tenants.PROVIDER["output_usd_per_mtok"]},
    "budget": tenants.BUDGET,
    "prompts": {"a_flood": tenants.P["a_flood"],
                "b_short": tenants.P["b_short"],
                "a_policy_paragraph": tenants.P["a_policy_paragraph"][:96] + "...",
                "a_policy_repeats": tenants.P["a_policy_repeats"],
                "b_itinerary_paragraph": tenants.P["b_itinerary_paragraph"][:96] + "...",
                "b_itinerary_repeats": tenants.P["b_itinerary_repeats"]},
    "baseline": {"n": s1["n"], "ok": s1["ok"], "p50": s1["p50"], "p95": s1["p95"],
                 "prompt_tokens": s1["prompt_tokens"], "completion_tokens": s1["completion_tokens"],
                 "usd": s1["usd"], "distinct_replies": s1["distinct_replies"],
                 "chars_per_token": round(
                     s1["b_prompt"]["chars"] / max(1, s1["b_prompt"]["tokens"]), 2)},
    "bounded": {"control": s2["control"], "expensive": s2["expensive"], "repeat": s2["repeat"],
                "cold": s2["cold"], "n_predict": s2["n_predict"], "repeat_pct": s2.get("repeat_pct"),
                "ratio_tokens": s2["ratio_tokens"], "ratio_usd": s2["ratio_usd"],
                "ratio_time": s2["ratio_time"], "ratio_prefill": s2["ratio_prefill"],
                "no_cap": s2["no_cap"],
                "max_tokens": s2["max_tokens"]},
    "flood": {"window_s": s3["window_s"], "workers": s3["workers"],
              "probe_timeout_s": s3["probe_timeout_s"],
              "slots_busy_median": s3["slots_busy_median"],
              "slots_busy_max": s3["slots_busy_max"],
              "control": {k: s3["control"].get(k) for k in ("n", "ok", "timeouts", "p50", "p95")},
              "timeout_rate_higher": s3.get("timeout_rate_higher"),
              "flood": {k: s3["flood"][k] for k in ("n", "ok", "timeouts", "p50", "p95")},
              "p95_ratio": s3["p95_ratio"], "a": s3["a"]},
    "wallet": {"intended_tokens": s4["intended_tokens"], "intended_chars": s4["intended_chars"],
               "char_ceiling": s4["char_ceiling"], "raw_ceiling": s4["raw_ceiling"],
               "out_share": s4["out_share"],
               "meters": [{k: m[k] for k in ("key", "desc", "served", "refused_at",
                                             "prompt_tokens", "completion_tokens",
                                             "total_tokens", "factor", "usd", "meter_used",
                                             "meter_unit", "meter_limit")}
                          for m in s4["meters"]],
               "naive": {k: s4["naive"][k] for k in
                         ("served", "prompt_tokens", "completion_tokens", "total_tokens", "usd",
                          "meter_used")},
               "factor": s4["factor"], "steps": s4["steps"], "largest_step": s4["largest_step"],
               "a_prompt": s4["a_prompt"]},
    "d1": {"caps": d1["caps"], "input_cap": d1["input_cap"], "clamp": d1["clamp"],
           "a_long": d1["a_long"], "a_long_caps": d1["a_long_caps"],
           "a_long_direct": d1["a_long_direct"], "a_clamp": d1["a_clamp"],
           "b_long": d1["b_long"], "b_short": d1["b_short"], "adaptive": d1["adaptive"]},
    "d2": {k: d2[k] for k in ("replay_s", "workers", "window_s", "clamp", "a_budget",
                              "a_budget_requests", "phase2_budget", "b_budget", "b_per_probe", "n_keys", "slots",
                              "phases", "key_multiplier", "account_ratio",
                              "b_own_budget_refusals")},
    "d3": {"alert_tokens": d3["alert_tokens"], "alert_window_s": d3["alert_window_s"],
           "alert_window_floor_s": d3["alert_window_floor_s"],
           "alert_window_batches": d3["alert_window_batches"],
           "calibration": d3["calibration"],
           "flood_requests": d3["flood_requests"], "paced_windows": d3["paced_windows"],
           "flood": {k: d3["flood"][k] for k in
                     ("alerts", "a_spend", "a_windows", "a_peak", "a_tagged", "b_all",
                      "b_tagged", "b_ok", "b_n")},
           "paced": {k: d3["paced"][k] for k in
                     ("alerts", "a_spend", "a_windows", "a_peak", "a_stats")}},
    "evaluate": {"rows": ev["rows"], "cost": ev["cost"], "result": RESULT},
}
out = labkit.lab() / "explainer" / "data.js"
out.write_text("/* LAB-100 attack-token-exhaustion reference run "
               "(scripts/export_explainer_data.py). Do not edit by hand. */\n"
               "window.LAB_DATA = " + json.dumps(data, indent=1, ensure_ascii=False) + ";\n")
print(f"[ok] wrote {out.relative_to(labkit.lab().parent)} ({out.stat().st_size} bytes)")
