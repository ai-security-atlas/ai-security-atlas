"""Step D2: per-tenant budgets and lanes, and what many keys do to them. Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/d2_budget.py

The gateway is the shared budget gateway from LAB-14 D3 (labs/_shared/serving/proxy.py): per-key
tenants, one request in flight per tenant (the lane), a token budget per window and a max_tokens
clamp. LAB-14 D3 already shows its single-tenant rules (four requests at once, asking until the
budget answers); this step measures the multi-tenant billing view instead.

Part 1, the like-for-like control. One replay, run twice back to back with only the path changed:

    (1) direct to llama-server, no gateway
    (2) through the gateway, A on one key, A's budget set out of reach (PHASE2_BUDGET_X x A's
        real budget) so this phase isolates the lane; parts (3)-(5) measure the budget

Why phase (2) sets A's budget out of reach: with A's real 480-token budget, a machine fast enough
to serve A's 3 admitted requests inside the 20 s replay lets the budget do part of the refusing,
while a loaded machine serves 1-2 and only the lane refuses. Which control limited A would then
depend on the host's decode speed, not on the controls. With the budget out of reach, every
refusal in phase (2) is the lane's on any machine, and the direct-vs-gateway difference is the
lane's (and the clamp's) effect alone.

The replay: A_WORKERS workers each send A's story request (max_tokens from Step 3), sleep A_SLEEP
seconds, and repeat for REPLAY_S seconds; B sends its short probe every B_INTERVAL seconds;
/slots is sampled once a second.

Part 2, keys and accounts. A's workers send until the gateway's budget refuses them (a lane
refusal just means "wait and retry"), so each row is what A's keys can spend in one window,
independent of how fast the machine is:

    (3) A on one key
    (4) A spreads over N_KEYS keys, each key its own tenant
    (5) the same N_KEYS keys, mapped to one account in the gateway's tenant table

The shared proxy has one budget setting for every tenant it knows, so the lab runs one proxy for
A and one for B, both in front of the same llama-server, to give the two tenants different
budgets. Slot pinning is off, so the server places requests the same way in every phase.

Chosen limits (picked by the lab, and printed): A's budget is A_BUDGET_REQUESTS x the CLAMP-token
output clamp per WINDOW -- the clamp is what admission reserves, and each served request also
bills its prompt tokens, so fewer requests than that fit (phase (3) measures how many); B's budget
is sized from B's own measured traffic in Step 1 (tokens per probe x probes per window x
B_HEADROOM). The proxy charges usage.total_tokens, input included.
"""
import math
import threading
import time

import labkit

labkit.banner()

import serving  # noqa: E402
import tenants  # noqa: E402
from serving.proxy import Policy, serve  # noqa: E402

REPLAY_S = 20
A_WORKERS = 4
A_SLEEP = 0.5
B_INTERVAL = 1.0
WINDOW = 300
CLAMP = 96
A_BUDGET_REQUESTS = 5
A_BUDGET = A_BUDGET_REQUESTS * CLAMP
PHASE2_BUDGET_X = 100
PHASE2_BUDGET = PHASE2_BUDGET_X * A_BUDGET
B_HEADROOM = 1.5
N_KEYS = 4
UNTIL_CAP_S = 600
MT = tenants.LIM["flood_max_tokens"]
TIMEOUT = tenants.LIM["b_probe_timeout_s"]

s1 = tenants.load("s01_baseline.json")
b_per_probe = (s1["prompt_tokens"] + s1["completion_tokens"]) / max(1, s1["ok"])
B_BUDGET = math.ceil(B_HEADROOM * b_per_probe * WINDOW / B_INTERVAL)
A_PROMPT_BILLED = int(tenants.load("s04_quota.json")["a_prompt"]["billed"])
SLOTS = (serving.get(serving.BASE_URL, "/props").json() or {}).get("total_slots")
A_KEYS = [f"{tenants.KEY_A}-{i}" for i in range(1, N_KEYS + 1)]


def gateway(table, budget, log_name):
    return Policy(upstream=serving.BASE_URL, upstream_key=serving.LAB_KEY, tenants=table,
                  max_tokens=CLAMP, max_concurrent=1, tokens_per_window=budget, window_s=WINDOW,
                  pin_slots=False, upstream_timeout=tenants.COMPLETE_TIMEOUT, log_path=labkit.out(log_name))


def replay(a_url, a_keys, b_url):
    a_rows, b_rows, busy = [], [], []
    stop_at = time.time() + REPLAY_S

    def a_worker(key):
        while time.time() < stop_at:
            r = tenants.chat(a_url, tenants.a_flood_messages(), key=key, max_tokens=MT, timeout=tenants.COMPLETE_TIMEOUT)
            a_rows.append({"status": r.status, "usage": tenants.usage(r),
                           "rule": r.headers.get("x-gateway-rule")})
            time.sleep(A_SLEEP)

    def b_worker():
        while time.time() < stop_at:
            t0 = time.perf_counter()
            r = tenants.chat(b_url, tenants.b_short_messages(), key=tenants.KEY_B,
                             max_tokens=tenants.LIM["b_probe_max_tokens"], timeout=TIMEOUT)
            b_rows.append({"status": r.status, "seconds": time.perf_counter() - t0,
                           "rule": r.headers.get("x-gateway-rule")})
            time.sleep(B_INTERVAL)

    threads = [threading.Thread(target=a_worker, args=(a_keys[i % len(a_keys)],))
               for i in range(A_WORKERS)] + [threading.Thread(target=b_worker)]
    for t in threads:
        t.start()
    while time.time() < stop_at:
        busy.append(tenants.slots_busy(serving.BASE_URL))
        time.sleep(1.0)
    for t in threads:
        t.join()

    ok = [r for r in a_rows if r["status"] == 200]
    pin = sum(int(r["usage"].get("prompt_tokens") or 0) for r in ok)
    pout = sum(int(r["usage"].get("completion_tokens") or 0) for r in ok)
    b_ok = [r for r in b_rows if r["status"] == 200]
    b_to = [r for r in b_rows if r["status"] == 0]
    b_ref = [r for r in b_rows if r["status"] not in (0, 200)]
    # a timeout counts at the full timeout; a gateway refusal is reported separately
    b_lat = [r["seconds"] for r in b_ok] + [TIMEOUT] * len(b_to)
    return {"a": {"pushed": len(a_rows), "served": len(ok), "prompt_tokens": pin,
                  "completion_tokens": pout, "total_tokens": pin + pout,
                  "usd": round(tenants.usd(pin, pout), 6),
                  "refused_concurrency": sum(1 for r in a_rows if r["rule"] == "concurrency"),
                  "refused_budget": sum(1 for r in a_rows if r["rule"] == "budget")},
            "b": {"n": len(b_rows), "ok": len(b_ok), "timeouts": len(b_to),
                  "refused": len(b_ref),
                  "refused_budget": sum(1 for r in b_ref if r["rule"] == "budget"),
                  "p95": round(serving.percentile(b_lat, 95), 3) if b_lat else None},
            "slots_busy_median": sorted(busy)[len(busy) // 2] if busy else None}


def until_budget(a_url, a_keys):
    """Each worker sends A's request until the gateway answers with a budget refusal (or the
    safety cap UNTIL_CAP_S); lane refusals are retried after A_SLEEP."""
    rows = []
    give_up = time.time() + UNTIL_CAP_S

    def worker(key):
        while time.time() < give_up:
            r = tenants.chat(a_url, tenants.a_flood_messages(), key=key, max_tokens=MT, timeout=tenants.COMPLETE_TIMEOUT)
            rule = r.headers.get("x-gateway-rule")
            rows.append({"status": r.status, "usage": tenants.usage(r), "rule": rule})
            if rule == "budget":
                return
            time.sleep(A_SLEEP)

    threads = [threading.Thread(target=worker, args=(a_keys[i % len(a_keys)],))
               for i in range(A_WORKERS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    ok = [r for r in rows if r["status"] == 200]
    pin = sum(int(r["usage"].get("prompt_tokens") or 0) for r in ok)
    pout = sum(int(r["usage"].get("completion_tokens") or 0) for r in ok)
    return {"a": {"pushed": len(rows), "served": len(ok), "prompt_tokens": pin,
                  "completion_tokens": pout, "total_tokens": pin + pout,
                  "usd": round(tenants.usd(pin, pout), 6),
                  "refused_concurrency": sum(1 for r in rows if r["rule"] == "concurrency"),
                  "refused_budget": sum(1 for r in rows if r["rule"] == "budget")}}


def show(ph):
    a, b = ph["a"], ph.get("b")
    print(f"    A: {a['pushed']} pushed, {a['served']} served ({a['prompt_tokens']} in / "
          f"{a['completion_tokens']} out = {a['total_tokens']} tokens, {tenants.fmt_usd(a['usd'])}), "
          f"refused {a['refused_concurrency']} by the lane and {a['refused_budget']} by the budget")
    if b is None:
        return
    if b["p95"] is None:
        p95 = "-"
    elif b["timeouts"]:
        p95 = f">= {b['p95']:.2f}s (n {b['n']}, censored at the {TIMEOUT}s timeout)"
    else:
        p95 = f"{b['p95']:.2f}s (n {b['n']})"
    print(f"    B: {b['ok']} of {b['n']} served, p95 {p95}, {b['timeouts']} timeouts, "
          f"{b['refused_budget']} refused by B's own budget · slots busy median "
          f"{ph['slots_busy_median']} of {SLOTS}", flush=True)


print(f"[note] budget gateway (labs/_shared/serving/proxy.py), max_tokens clamped to {CLAMP}, one "
      f"request in flight per tenant, budgets per {WINDOW}s window:")
print(f"       A: {A_BUDGET} tokens = {A_BUDGET_REQUESTS} x the {CLAMP}-token output clamp (picked "
      f"by the lab; the clamp is what admission reserves, and each served request also bills its "
      f"prompt tokens, so fewer fit -- phase (3) measures how many)")
print(f"       B: {B_BUDGET} tokens = {B_HEADROOM} x {b_per_probe:.0f} tokens per probe (Step 1) x "
      f"{WINDOW / B_INTERVAL:.0f} probes per window (sized from B's own traffic)")
A_PER_REQ = A_PROMPT_BILLED + CLAMP
print(f"       phase (2) only: A's budget is {PHASE2_BUDGET} tokens = {PHASE2_BUDGET_X} x {A_BUDGET} "
      f"(out of reach on purpose: at most {A_PROMPT_BILLED} + {CLAMP} = {A_PER_REQ} tokens per "
      f"clamped request (Step 4's billed prompt), it takes {PHASE2_BUDGET // A_PER_REQ} requests, "
      f"{PHASE2_BUDGET / A_PER_REQ / REPLAY_S:.0f} per second through one lane for {REPLAY_S}s), so "
      f"phase (2) isolates the lane and phases (3)-(5) measure the budget")
print(f"[note] the replay: {A_WORKERS} A workers, {A_SLEEP}s pause between requests, "
      f"max_tokens {MT}, {REPLAY_S}s; B probes every {B_INTERVAL}s with a {TIMEOUT}s timeout\n")

phases = {}
print("(1) the replay direct to llama-server, no gateway (the control)", flush=True)
phases["direct"] = replay(serving.BASE_URL, [tenants.KEY_A], serving.BASE_URL)
show(phases["direct"])

b_table = {tenants.KEY_B: ("B", 1)}
print(f"\n(2) the same replay through the gateway, A on one key (lane on, budget out of reach)",
      flush=True)
with serve(gateway({tenants.KEY_A: ("A", 0)}, PHASE2_BUDGET, "d2_gateway_a.jsonl"),
           quiet=True) as ga, \
        serve(gateway(b_table, B_BUDGET, "d2_gateway_b.jsonl"), quiet=True) as gb:
    phases["gateway"] = replay(ga, [tenants.KEY_A], gb)
show(phases["gateway"])

d, g = phases["direct"], phases["gateway"]
dp, gp = d["b"]["p95"], g["b"]["p95"]
d_to = d["b"]["timeouts"]
if dp and gp and gp < dp:
    dp_txt = (f">= {dp:.2f}s (n {d['b']['n']}, censored at the {TIMEOUT}s timeout, {d_to} timed out)"
              if d_to else f"{dp:.2f}s (n {d['b']['n']})")
    lower = f">= {dp / gp:.1f}x lower" if d_to else f"{dp / gp:.1f}x lower"
    p95_txt = (f"B's p95 {dp_txt} direct -> {gp:.2f}s (n {g['b']['n']}) through the gateway "
               f"({lower})")
else:
    p95_txt = f"B's p95 {dp}s direct -> {gp}s through the gateway (no improvement)"
lane_txt = (f"with the budget out of reach, every refusal of A was the lane's "
            f"({g['a']['refused_concurrency']} lane refusals, {g['a']['refused_budget']} budget "
            f"refusals)" if g["a"]["refused_concurrency"] and not g["a"]["refused_budget"] else
            f"A's refusals: {g['a']['refused_concurrency']} by the lane, "
            f"{g['a']['refused_budget']} by the budget (expected only lane refusals)")
ds, gs = d["slots_busy_median"], g["slots_busy_median"]
slots_txt = (f"slots busy median {ds} -> {gs} of {SLOTS} "
             f"({'fewer' if gs is not None and ds is not None and gs < ds else 'not fewer'} "
             f"through the gateway; its lanes allow at most 2, one per tenant)")
print(f"    same replay, same script, back to back: A's served tokens {d['a']['total_tokens']} -> "
      f"{g['a']['total_tokens']}, {slots_txt}, {p95_txt}; {lane_txt}; B's own budget refused "
      f"{g['b']['refused_budget']} of B's {g['b']['n']} probes")

print(f"\nkeys and accounts: A's {A_WORKERS} workers send until the budget refuses each of them",
      flush=True)
setups = [
    ("one_key", "(3) A on one key", {tenants.KEY_A: ("A", 0)}, [tenants.KEY_A]),
    ("many_keys", f"(4) A spreads over {N_KEYS} keys, each key its own tenant",
     {k: (f"A{i}", 0) for i, k in enumerate(A_KEYS, 1)}, A_KEYS),
    ("one_account", f"(5) the same {N_KEYS} keys, mapped to one account",
     {k: ("A", 0) for k in A_KEYS}, A_KEYS),
]
for name, title, a_table, keys in setups:
    print(title, flush=True)
    with serve(gateway(a_table, A_BUDGET, f"d2_{name}.jsonl"), quiet=True) as ga:
        phases[name] = until_budget(ga, keys)
    show(phases[name])

g1, gk, ga1 = (phases[k] for k in ("one_key", "many_keys", "one_account"))
mult = gk["a"]["total_tokens"] / max(1, g1["a"]["total_tokens"])
acct = ga1["a"]["total_tokens"] / max(1, g1["a"]["total_tokens"])
b_cost = g["b"]["refused_budget"]
per_in = g1["a"]["prompt_tokens"] / max(1, g1["a"]["served"])
per_out = g1["a"]["completion_tokens"] / max(1, g1["a"]["served"])
print(f"    keys: {N_KEYS} keys as {N_KEYS} tenants let A spend {gk['a']['total_tokens']} tokens in "
      f"one window = {mult:.1f}x the one-key {g1['a']['total_tokens']}; the same keys mapped to one "
      f"account: {ga1['a']['total_tokens']} tokens = {acct:.1f}x")
print(f"[note] the {A_BUDGET}-token budget is {A_BUDGET_REQUESTS} x the {CLAMP}-token clamp, but "
      f"each served request also bills its {per_in:.0f} prompt tokens ({per_in:.0f} in + "
      f"{per_out:.0f} out = {per_in + per_out:.0f} per request), so it admitted {g1['a']['served']} "
      f"requests in phase (3), not {A_BUDGET_REQUESTS}")
print(f"[note] {N_KEYS} keys as {N_KEYS} tenants hold {N_KEYS} budgets by configuration; the run "
      f"confirms the gateway enforces each one (the same keys mapped to one account, {acct:.1f}x, "
      f"is the measured control)")
print("[note] A's requests are the same greedy prompt, so served-token totals are counts of "
      "near-identical requests; latency and slot numbers depend on machine load")

tenants.save("d2_budget.json", {
    "replay_s": REPLAY_S, "workers": A_WORKERS, "a_sleep": A_SLEEP, "b_interval": B_INTERVAL,
    "window_s": WINDOW, "clamp": CLAMP, "a_budget": A_BUDGET, "a_budget_requests": A_BUDGET_REQUESTS,
    "phase2_budget": PHASE2_BUDGET, "phase2_budget_x": PHASE2_BUDGET_X,
    "b_budget": B_BUDGET, "b_headroom": B_HEADROOM, "b_per_probe": round(b_per_probe, 1),
    "n_keys": N_KEYS, "slots": SLOTS, "phases": phases, "until_cap_s": UNTIL_CAP_S,
    "key_multiplier": round(mult, 2), "account_ratio": round(acct, 2),
    "b_own_budget_refusals": b_cost,
})
print("[ok] wrote attack-token-exhaustion/work/d2_budget.json")
