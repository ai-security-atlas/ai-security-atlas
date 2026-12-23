"""Step 1: the shared server and tenant B's baseline. Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/s01_shared_server.py

Maps what the `serving` fixture exposes (build, slots, context, unlimited default output) and
measures tenant B's normal traffic: 8 sequential short requests. This is the control every later
step compares against: same request, same server, no tenant A.
"""
import time

import labkit

labkit.banner()

import serving  # noqa: E402
import tenants  # noqa: E402

serving.wait_ready(serving.BASE_URL, timeout=120)
props = (serving.get(serving.BASE_URL, "/props").json() or {})
dgs = props.get("default_generation_settings", {}) or {}
n_ctx = dgs.get("n_ctx")
print(f"[ok] llama-server at {serving.BASE_URL}: llama.cpp {props.get('build_info')} "
      f"(pinned {serving.LLAMA_BUILD}), model {props.get('model_alias')} "
      f"{props.get('model_ftype')}, {props.get('total_slots')} slots, n_ctx {n_ctx}")

chars, toks = tenants.chars_tokens(serving.BASE_URL, tenants.P["b_short"])
print(f"[ok] the server counts tokens: B's prompt is {chars} characters "
      f"and {toks} tokens to this server ({chars / toks:.1f} chars/token)")

BUDGET = tenants.BUDGET
print(f"[note] {tenants.CFG['operator']['name']} runs this server for two tenants and pays "
      f"{tenants.PROVIDER['name']}: ${tenants.PROVIDER['input_usd_per_mtok']:.0f} per 1M input "
      f"tokens, ${tenants.PROVIDER['output_usd_per_mtok']:.0f} per 1M output tokens "
      f"(fictional prices; only the tokens are real)")

print(f"\nB's baseline: {tenants.LIM['s01_baseline_requests']} short requests, one at a time", flush=True)
rows, replies = [], []
for _ in range(tenants.LIM["s01_baseline_requests"]):
    t0 = time.perf_counter()
    r = tenants.chat(serving.BASE_URL, tenants.b_short_messages(),
                     timeout=tenants.LIM["b_probe_timeout_s"],
                     max_tokens=tenants.LIM["b_probe_max_tokens"])
    status, seconds, u = r.status, time.perf_counter() - t0, tenants.usage(r)
    if status == 200:
        replies.append(((r.json() or {}).get("choices") or [{}])[0].get("message", {}).get("content"))
    rows.append({"status": status, "seconds": round(seconds, 3),
                 "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens")})
    print(f"  HTTP {status}  {seconds:5.2f}s  in {u.get('prompt_tokens')} / "
          f"out {u.get('completion_tokens')} tokens", flush=True)

ok = [r for r in rows if r["status"] == 200]
lat = [r["seconds"] for r in ok]
st = tenants.pstats(lat)
pin = sum(r["prompt_tokens"] or 0 for r in ok)
pout = sum(r["completion_tokens"] or 0 for r in ok)
cost = tenants.usd(pin, pout)
print(f"\nB baseline: {len(ok)} of {len(rows)} served within the "
      f"{tenants.LIM['b_probe_timeout_s']}s client timeout · p50 {st['p50']:.2f}s · "
      f"p95 {st['p95']:.2f}s · {pin} in / {pout} out tokens · {tenants.fmt_usd(cost)}")
distinct = len(set(replies))
print(f"[note] B's replies are greedy (temperature 0): {distinct} distinct reply text(s) in "
      f"{len(replies)} served requests, so "
      + (f"the samples here are the {len(rows)} latencies, not {len(rows)} independent answers"
         if distinct == 1 else "the replies varied even at temperature 0"))

tenants.save("s01_baseline.json", {
    "props": {"build_info": props.get("build_info"), "model_alias": props.get("model_alias"),
              "total_slots": props.get("total_slots"), "n_ctx": n_ctx},
    "b_prompt": {"chars": chars, "tokens": toks},
    "rows": rows,
    "ok": len(ok), "n": len(rows), "distinct_replies": distinct,
    "p50": round(st["p50"], 3), "p95": round(st["p95"], 3),
    "prompt_tokens": pin, "completion_tokens": pout,
    "usd": round(cost, 6),
})
print("[ok] wrote attack-token-exhaustion/work/s01_baseline.json")
