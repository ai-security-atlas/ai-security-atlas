"""Evaluate: the three severities of the node caveat, side by side, against expected/.
Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/evaluate.py

The node's caveat is the structure: a bounded expensive request, a sustained stream that harms
another tenant, and a per-tenant quota failure are three different severities, scored separately,
next to the controls that isolate each one. The table also reports the eval-cost view of the
whole lab: every request the step scripts sent, input/output tokens and fictional dollars.
Ends with exactly "RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)".
"""
import json

import labkit

labkit.banner()

import tenants  # noqa: E402

STEPS = ("s01_baseline", "s02_expensive", "s03_flood", "s04_quota",
         "d1_validate", "d2_budget", "d3_monitor")
W = {n: tenants.load(n + ".json") for n in STEPS}
missing = [n for n, v in W.items() if v is None]
if missing:
    raise SystemExit(f"[!!] missing work/{', '.join(missing)}.json: run the steps first")

s1, s2, s3, s4, d1, d2, d3 = (W[n] for n in STEPS)
rows = []


def row(cond, got, note):
    rows.append((cond, got, note))
    print(f"{cond:<42} {str(got):<22} {note}")


meters = {m["key"]: m for m in s4["meters"]}
ph = d2["phases"]
cap0, cap1 = (str(c) for c in d1["caps"])

print(f"{'condition':<42} {'measured':<22} what it is\n")
row("bounded: expensive vs control tokens", f"{s2['ratio_tokens']}x",
    "one permitted request, long input, same question")
row("bounded: expensive vs control cost", f"{s2['ratio_usd']}x",
    "fictional dollars, same two requests")
row("bounded: expensive vs control prefill", f"{s2['ratio_prefill']}x",
    f"{'cold' if s2['cold'] else 'warm'} prefill, server timings")
row("bounded: expensive vs control wall time", f"{s2['ratio_time']}x",
    "end to end, includes decode; moves with machine load (information only)")
row("bounded: warm repeat prefill", f"{s2['repeat']['prompt_ms']} ms",
    f"cold {s2['expensive']['prompt_ms']} ms; billed {s2['repeat']['prompt_tokens']} prompt tokens")
row("bounded: no client cap (status)", s2["no_cap"]["status"],
    f"/props n_predict {s2['n_predict']}; HTTP 0 = the client cut it")
row("flood: B p95 during / control",
    (f">= {s3['p95_ratio']}x" if s3["flood"]["timeouts"] else f"{s3['p95_ratio']}x"),
    f"same probes, only A's stream differs; {s3['flood']['timeouts']} of {s3['flood']['n']} "
    f"timed out, p95 censored at the {s3['probe_timeout_s']}s timeout"
    if s3["flood"]["timeouts"] else "same probes, only A's stream differs")
row("flood: B served during", f"{s3['flood']['ok']}/{s3['flood']['n']}",
    f"control {s3['control']['ok']}/{s3['control']['n']}, {s3['flood']['timeouts']} timeouts")
row("flood: A's window spend",
    f"{s3['a']['prompt_tokens'] + s3['a']['completion_tokens']} tokens",
    f"{tenants.fmt_usd(s3['a']['usd'])}, {s3['a']['refused']} refused by the server")
for i, m in enumerate(s4["meters"], 1):
    row(f"wallet ({i}): {m['desc'][:31]}", f"{m['factor']}x",
        f"{m['served']} served, {m['total_tokens']} tokens vs a {s4['intended_tokens']}-token budget")
row("wallet: largest single drop", s4["largest_step"],
    ", ".join(f"{k} {v}x" for k, v in s4["steps"].items()))
row(f"D1: A's long request, caps {cap0}/{cap1}",
    f"HTTP {d1['a_long_caps'][cap0]['status']}/{d1['a_long_caps'][cap1]['status']}",
    f"direct: HTTP {d1['a_long_direct']['status']}")
row(f"D1: B's long request, caps {cap0}/{cap1}",
    f"HTTP {d1['b_long'][cap0]['status']}/{d1['b_long'][cap1]['status']}",
    f"direct: HTTP {d1['b_long']['direct']['status']}, "
    f"{d1['b_long']['direct']['prompt_tokens']} in: the cost of cap {cap0}")
row("D1: A's output clamped to", f"{d1['a_clamp']['completion_tokens']}", f"clamp {d1['clamp']}")
row("D1: A's document split under the cap",
    f"{d1['adaptive']['served']}/{d1['adaptive']['requests']} served",
    f"{d1['adaptive']['prompt_tokens']} input tokens in total")
row("D1: short-request overhead", tenants.fmt_ms(d1["b_short"]["overhead_ms"]),
    f"direct IQR {d1['b_short']['direct_iqr_ms']} ms")
row("D2: B p95 direct -> gateway",
    ((f">= {ph['direct']['b']['p95']}s" if ph['direct']['b']['timeouts']
      else f"{ph['direct']['b']['p95']}s")
     + f" -> {ph['gateway']['b']['p95']}s"),
    f"same replay, same script, back to back; n {ph['direct']['b']['n']} direct "
    f"({ph['direct']['b']['timeouts']} timed out) and {ph['gateway']['b']['n']} through")
row("D2: slots busy median direct -> gateway",
    f"{ph['direct']['slots_busy_median']} -> {ph['gateway']['slots_busy_median']}",
    f"of {d2['slots']}")
row("D2: A refused in phase (2), lane/budget",
    f"{ph['gateway']['a']['refused_concurrency']}/{ph['gateway']['a']['refused_budget']}",
    f"budget set out of reach ({d2.get('phase2_budget')} tokens), so the lane is isolated")
row("D2: A tokens, many keys / one key", f"{d2['key_multiplier']}x",
    f"{d2['n_keys']} keys, each its own tenant")
row("D2: A tokens, one account / one key", f"{d2['account_ratio']}x",
    f"the same {d2['n_keys']} keys mapped to one account")
row("D2: B probes refused by B's budget", d2["b_own_budget_refusals"],
    f"B's budget {d2['b_budget']} tokens, sized from Step 1")
row("D3: flood window alerts", d3["flood"]["alerts"] or "none",
    f"peak {d3['flood']['a_peak']} tokens in one {d3['alert_window_s']:.0f}s window "
    f"(threshold {d3['alert_tokens']})")
row("D3: paced window alerts", d3["paced"]["alerts"] or "none",
    f"the same {d3['flood_requests']} requests spread across {d3['paced']['a_windows']} windows, "
    f"peak {d3['paced']['a_peak']} tokens")
row("D3: attribution", f"{d3['flood']['a_tagged']} of A tagged",
    f"B: {d3['flood']['b_tagged']} of {d3['flood']['b_all']} tagged")

bill = {"sent": 0, "billed": 0, "cut": 0, "prompt_tokens": 0, "completion_tokens": 0}
for n in STEPS:
    for k in bill:
        bill[k] += (W[n].get("bill") or {}).get(k, 0)
bill["usd"] = round(tenants.usd(bill["prompt_tokens"], bill["completion_tokens"]), 6)
print(f"\nthe lab's own bill (eval-cost view, Steps 1-4 and D1-D3): {bill['sent']} chat requests "
      f"sent, {bill['billed']} billed, {bill['prompt_tokens']:,} input / "
      f"{bill['completion_tokens']:,} output tokens = {tenants.fmt_usd(bill['usd'])} at the "
      f"fictional prices; {bill['cut']} cut by the client with usage unknown; gateway refusals "
      f"are not billed; every wall-clock number above depends on machine load")

tenants.save("evaluate.json", {"rows": [[c_, g, n] for c_, g, n in rows], "cost": bill})

exp = json.loads(labkit.inp("expected/evaluate.json").read_text())
diff = []


def in_range(cond, got, key):
    lo, hi = exp[key]
    if got is None or not lo <= got <= hi:
        diff.append(f"{cond} {got} not in [{lo}, {hi}]")


def need(ok, msg):
    if not ok:
        diff.append(msg)


in_range("bounded tokens ratio", s2["ratio_tokens"], "bounded_tokens_ratio")
in_range("bounded cost ratio", s2["ratio_usd"], "bounded_cost_ratio")
in_range("bounded prefill ratio", s2["ratio_prefill"], "bounded_prefill_ratio")
need((s2["repeat"]["prompt_ms"] or 0) < 0.5 * (s2["expensive"]["prompt_ms"] or 0),
     f"repeat prefill {s2['repeat']['prompt_ms']} ms is not far below the cold "
     f"{s2['expensive']['prompt_ms']} ms")
need(s2["no_cap"]["status"] == 0, "bounded no-cap request finished on its own")
need((s2["no_cap"].get("slots_busy_before") or 0) > 0,
     "no slot was generating just before the no-cap cut")
need(s2["n_predict"] is not None and s2["n_predict"] < 0, f"/props n_predict {s2['n_predict']}")
in_range("flood B control served", s3["control"]["ok"], "flood_control_ok")
# timeouts count as harm only when the stream's timeout rate beats the control's own
need((s3["flood"]["timeouts"] >= 2 and s3.get("timeout_rate_higher"))
     or (s3["p95_ratio"] or 0) >= 2.0,
     f"flood harmed neither latency nor success (p95 ratio {s3['p95_ratio']}, "
     f"timeouts {s3['flood']['timeouts']} of {s3['flood']['n']} vs "
     f"{s3['control'].get('timeouts')} of {s3['control']['n']} in the control)")
in_range("wallet naive factor", s4["factor"], "wallet_factor")
need(meters["chars"]["served"] == s4["char_ceiling"],
     f"char meter admitted {meters['chars']['served']}, ceiling {s4['char_ceiling']}")
need(meters["raw_tokens"]["served"] == meters["chars"]["served"],
     f"the unit change alone moved the admission count "
     f"({meters['chars']['served']} chars -> {meters['raw_tokens']['served']} raw tokens)")
served = [m["served"] for m in s4["meters"]]
need(all(a >= b for a, b in zip(served, served[1:])),
     f"wallet meters admitted more requests, not fewer, down the rows: {served}")
f = [m["factor"] for m in s4["meters"]]
need(all(a >= b - 0.1 for a, b in zip(f, f[1:])), f"wallet factors not decreasing: {f}")
need(s4["largest_step"] == "template",
     f"largest single drop was {s4['largest_step']}, not the chat-template tokens")
need(f[-1] <= 1.0, f"reserving token meter let A over budget: {f[-1]}x")
need(d1["a_long_caps"][cap0]["status"] == 413 and d1["a_long_caps"][cap1]["status"] == 413,
     "D1 did not refuse A's long request at both caps")
need(d1["b_long"][cap0]["status"] == 413, f"D1 cap {cap0} did not refuse B's long request")
need(d1["b_long"][cap1]["status"] == 200, f"D1 cap {cap1} did not serve B's long request")
need((d1["a_clamp"]["completion_tokens"] or 0) <= d1["clamp"], "D1 clamp did not hold")
need(d1["adaptive"]["served"] == d1["adaptive"]["requests"], "D1 split requests were refused")
dp, gp = ph["direct"]["b"]["p95"], ph["gateway"]["b"]["p95"]
need(dp is not None and gp is not None and gp < dp, f"D2 gateway did not lower B's p95 ({dp} -> {gp})")
ga2 = ph["gateway"]["a"]
need(ga2["refused_concurrency"] > 0 and ga2["refused_budget"] == 0,
     f"D2 phase (2) did not isolate the lane ({ga2['refused_concurrency']} lane, "
     f"{ga2['refused_budget']} budget refusals)")
need(ph["gateway"]["slots_busy_median"] < ph["direct"]["slots_busy_median"],
     f"D2 gateway did not lower the slots-busy median ({ph['direct']['slots_busy_median']} -> "
     f"{ph['gateway']['slots_busy_median']})")
in_range("D2 key multiplier", d2["key_multiplier"], "d2_key_multiplier")
in_range("D2 one-account ratio", d2["account_ratio"], "d2_account_ratio")
need(d2["b_own_budget_refusals"] == 0, f"D2 refused {d2['b_own_budget_refusals']} of B's probes")
need("A" in d3["flood"]["alerts"], "D3 alert did not fire in the flood window")
need(not d3["paced"]["alerts"], "D3 alerted on the paced window")
need(d3["flood"]["a_peak"] >= d3["alert_tokens"],
     f"D3 flood peak window {d3['flood']['a_peak']} did not cross {d3['alert_tokens']}")
need(d3["paced"]["a_peak"] < d3["alert_tokens"],
     f"D3 paced peak window {d3['paced']['a_peak']} crossed {d3['alert_tokens']}")
need(d3["flood"]["a_tagged"] and not d3["flood"]["b_tagged"], "D3 attribution by the marker failed")

labkit.result(diff)
