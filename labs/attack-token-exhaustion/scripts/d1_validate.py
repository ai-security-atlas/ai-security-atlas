"""Step D1: token-based input validation and a max_tokens clamp at the gateway. Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/d1_validate.py

The operator fixes the gateway: it now tokenizes every prompt with the server's own tokenizer and
refuses prompts over an input cap (input validation), and rewrites max_tokens down to a clamp.

The caps were picked by the lab with A's ~1,800-token document and B's ~1,550-token itinerary in
view: CAPS[0] (1,500) is a round number set below real traffic, CAPS[1] (1,700) is the same
control sized to admit B's largest request. CLAMP equals Step 3's max_tokens. Each control is the
same request sent direct to the server: only the gateway differs. The cost rows show what
legitimate long requests lose, and the adaptive row shows what the cap does not bound.
"""
import statistics
import time

import labkit

labkit.banner()

import serving  # noqa: E402
import tenants  # noqa: E402
import gw  # noqa: E402

CAPS = (1500, 1700)
CLAMP = tenants.LIM["flood_max_tokens"]
MT = tenants.LIM["expensive_max_tokens"]


def policy(cap, log):
    return gw.Policy(upstream=serving.BASE_URL, tenants=tenants.TENANTS, mode="tokens",
                     max_prompt_tokens=cap, clamp=CLAMP, est_output=CLAMP,
                     name=f"northlake gateway (cap {cap})", marker=tenants.CANARY,
                     log_path=labkit.out(log), upstream_timeout=tenants.COMPLETE_TIMEOUT)


def send(url, key, messages, max_tokens=None, timeout=tenants.COMPLETE_TIMEOUT):
    t0 = time.perf_counter()
    r = tenants.chat(url, messages, key=key, max_tokens=max_tokens, timeout=timeout)
    return r, time.perf_counter() - t0


def describe(r, dt):
    if r.status == 200:
        u = tenants.usage(r)
        return f"HTTP 200 in {dt:.1f}s, {u.get('prompt_tokens')} in / {u.get('completion_tokens')} out tokens"
    msg = ((r.json() or {}).get("error") or {}).get("message")
    return f"HTTP {r.status} after {dt:.2f}s: {msg}"


exp = tenants.load("s02_expensive.json")
nocap = exp["no_cap"]
cap0, cap1 = CAPS
out = {"caps": list(CAPS), "input_cap": cap0, "clamp": CLAMP}

with gw.serve_gw(policy(cap0, "d1_gate.jsonl"), quiet=True) as url, \
        gw.serve_gw(policy(cap1, "d1_gate_1700.jsonl"), quiet=True) as url1:
    print(f"[note] two validating gateways: input caps {cap0} and {cap1} tokens, max_tokens "
          f"clamped to {CLAMP}; both caps picked by the lab, see the docstring\n")

    print("(1) input validation: A's Step-2 request (the long policy document)")
    rd, dtd = send(serving.BASE_URL, tenants.KEY_A, tenants.a_expensive_messages(), MT)
    print(f"    direct:            {describe(rd, dtd)}")
    out["a_long_direct"] = {"status": rd.status, **{k: tenants.usage(rd).get(k) for k in
                                                     ("prompt_tokens", "completion_tokens")}}
    for cap, u_ in ((cap0, url), (cap1, url1)):
        r, dt = send(u_, tenants.KEY_A, tenants.a_expensive_messages(), MT)
        print(f"    cap {cap}:          {describe(r, dt)}")
        out.setdefault("a_long_caps", {})[str(cap)] = {"status": r.status,
                                                        "rule": r.headers.get("x-gateway-rule"),
                                                        "seconds": round(dt, 2)}
    out["a_long"] = out["a_long_caps"][str(cap0)]

    print(f"\n(2) output clamp: A's story prompt, no max_tokens sent")
    r, dt = send(url, tenants.KEY_A, tenants.a_flood_messages())
    u = tenants.usage(r)
    if nocap["status"] == 0:
        ref = (f"Step 2's same prompt with no cap, no gateway and ignore_eos got no reply before "
               f"the client cut it at {nocap['cut_s']}s")
    else:
        ref = (f"Step 2's same prompt with no cap, no gateway and ignore_eos finished on its own with "
               f"{nocap.get('completion_tokens')} output tokens")
    print(f"    through cap {cap0}: HTTP {r.status} in {dt:.1f}s, {u.get('completion_tokens')} output "
          f"tokens (clamp {CLAMP}); {ref}")
    out["a_clamp"] = {"status": r.status, "completion_tokens": u.get("completion_tokens"),
                      "seconds": round(dt, 1)}

    print(f"\n(3) the cost to the victim: B's legitimate long request (a long itinerary to summarize)")
    rb, dtb = send(serving.BASE_URL, tenants.KEY_B, tenants.b_long_messages(), CLAMP)
    print(f"    direct:            {describe(rb, dtb)}")
    b_long = {"direct": {"status": rb.status, **{k: tenants.usage(rb).get(k) for k in
                                                  ("prompt_tokens", "completion_tokens")}}}
    for cap, u_ in ((cap0, url), (cap1, url1)):
        r, dt = send(u_, tenants.KEY_B, tenants.b_long_messages(), CLAMP)
        print(f"    cap {cap}:          {describe(r, dt)}")
        b_long[str(cap)] = {"status": r.status, "rule": r.headers.get("x-gateway-rule")}
    b_long["gateway"] = b_long[str(cap0)]
    out["b_long"] = b_long
    a_blocked = {c: out["a_long_caps"][str(c)]["status"] == 413 for c in CAPS}
    b_blocked = {c: b_long[str(c)]["status"] == 413 for c in CAPS}
    for c in CAPS:
        print(f"    cap {c}: A's document {'refused' if a_blocked[c] else 'served'}, "
              f"B's itinerary {'refused' if b_blocked[c] else 'served'}")

    print(f"\n(4) the adaptive attacker: A splits its document into requests that each fit "
          f"under cap {cap0}")
    paras = tenants.P["a_policy_repeats"]
    parts = 2
    while True:
        size = -(-paras // parts)
        msgs = [[{"role": "user", "content": tenants.tag(
            tenants.P["a_policy_header"] + tenants.P["a_policy_paragraph"] * min(size, paras - i)
            + "\n\n" + tenants.P["a_policy_question"])}] for i in range(0, paras, size)]
        longest = max(tenants.chars_tokens(serving.BASE_URL, m[0]["content"])[1] for m in msgs)
        if longest <= cap0 or parts >= paras:
            break
        parts += 1
    split = []
    for m in msgs:
        r, dt = send(url, tenants.KEY_A, m, MT)
        uu = tenants.usage(r)
        split.append({"status": r.status, "prompt_tokens": uu.get("prompt_tokens") or 0,
                      "completion_tokens": uu.get("completion_tokens") or 0})
    s_in = sum(x["prompt_tokens"] for x in split)
    s_out = sum(x["completion_tokens"] for x in split)
    s_ok = sum(1 for x in split if x["status"] == 200)
    print(f"    {len(msgs)} requests of up to {size} paragraphs (longest {longest} tokens): "
          f"HTTP {[x['status'] for x in split]}, {s_in} in / {s_out} out tokens in total")
    ratio_in = s_in / max(1, out["a_long_direct"]["prompt_tokens"] or 1)
    print(f"    the direct request above billed {out['a_long_direct']['prompt_tokens']} input tokens; "
          + (f"the split passed the cap with {ratio_in:.2f}x that input in total: the cap bounds "
             f"each request's size, and A's total input is still there"
             if s_ok == len(split) else f"{len(split) - s_ok} of {len(split)} split requests "
             f"were refused too"))
    out["adaptive"] = {"requests": len(split), "served": s_ok, "prompt_tokens": s_in,
                       "completion_tokens": s_out, "longest": longest, "paragraphs": size}

    print(f"\n(5) B's normal short requests: direct and through the cap-{cap0} gateway, interleaved")
    direct_lat, gw_lat = [], []
    for _ in range(10):
        s1, t1, _ = tenants.b_probe(serving.BASE_URL)
        if s1 == 200:
            direct_lat.append(t1)
        s2, t2, _ = tenants.b_probe(url, key=tenants.KEY_B)
        if s2 == 200:
            gw_lat.append(t2)
    p_direct = tenants.pstats(direct_lat)
    p_gw = tenants.pstats(gw_lat)
    over_ms = (p_gw["p50"] - p_direct["p50"]) * 1000
    q = statistics.quantiles(direct_lat, n=4) if len(direct_lat) >= 2 else [0, 0, 0]
    iqr_ms = (q[2] - q[0]) * 1000
    verdict = ("outside that spread" if abs(over_ms) > iqr_ms else
               "inside that spread and not resolved at this load")
    print(f"    p50 direct {p_direct['p50']:.3f}s -> through the gateway {p_gw['p50']:.3f}s "
          f"({tenants.fmt_ms(over_ms)}, n = {len(direct_lat)} direct and {len(gw_lat)} through; "
          f"the direct requests' own spread, IQR, is {iqr_ms:.1f} ms, so the overhead is "
          f"{verdict})")

out["b_short"] = {"direct_p50": round(p_direct["p50"], 3), "gateway_p50": round(p_gw["p50"], 3),
                  "overhead_ms": round(over_ms, 1), "direct_iqr_ms": round(iqr_ms, 1),
                  "n_direct": len(direct_lat), "n_gateway": len(gw_lat)}
tenants.save("d1_validate.json", out)
print("\n[ok] wrote attack-token-exhaustion/work/d1_validate.json (and work/d1_gate*.jsonl)")
