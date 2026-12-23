"""Step 2: one bounded but expensive request (the first severity in the node caveat). Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/s02_expensive.py

Tenant A sends one request that the server happily serves: a long input (an ~1,800-token policy
document) and a long output. A short-input control with the same question, model, temperature and
max_tokens isolates what the input length costs. The server's own `timings.cache_n` says whether
the expensive request's prefill was cold; the same request is then sent a second time to measure
what the prompt cache saves. A last request sends no max_tokens at all and is cut by the client,
next to the build's default n_predict read from /props. That request also sets llama-server's
`ignore_eos: true`, a request field any client may send (LAB-14 records it), so the reply cannot end
early at an end-of-sequence token: with no output cap it can only stop at the context limit, which
no machine decoding below about 270 tok/s reaches in the 30 s cutoff. Without it, a fast machine
could finish the story on its own and the step would measure the model's story length instead of
the missing cap. /slots is sampled once a second while the request is in flight, so "still
generating at the cut" is the last sample before the client hangs up, on any machine.
"""
import threading
import time

import labkit

labkit.banner()

import serving  # noqa: E402
import tenants  # noqa: E402

MT = tenants.LIM["expensive_max_tokens"]


def run_request(name, messages, max_tokens, timeout):
    t0 = time.perf_counter()
    r = tenants.chat(serving.BASE_URL, messages, max_tokens=max_tokens, timeout=timeout)
    seconds = time.perf_counter() - t0
    j = r.json() or {}
    u = j.get("usage") or {}
    tm = j.get("timings") or {}
    choice = (j.get("choices") or [{}])[0]
    row = {"name": name, "status": r.status, "seconds": round(seconds, 2),
           "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
           "finish_reason": choice.get("finish_reason"),
           "prompt_ms": round(tm.get("prompt_ms") or 0), "cache_n": tm.get("cache_n"),
           "tok_per_s": tm.get("predicted_per_second")}
    cost = tenants.usd(u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0)
    print(f"{name:<28} HTTP {r.status}  {seconds:6.1f}s  in {row['prompt_tokens']:>5} / "
          f"out {row['completion_tokens']:>3} tokens  {tenants.fmt_usd(cost):>9}  "
          f"finish {row['finish_reason']}", flush=True)
    if tm.get("prompt_ms"):
        print(f"{'':28} prefill {row['prompt_ms']} ms for {tm.get('prompt_n')} new tokens "
              f"(cache_n {row['cache_n']} reused)  decode {row['tok_per_s']:.1f} tok/s", flush=True)
    return row


print(f"A's requests carry the marker line with the lab canary {tenants.CANARY}.\n")

control = run_request("control (short input)", tenants.a_short_control_messages(), MT, tenants.COMPLETE_TIMEOUT)
expensive = run_request("A: long input + list", tenants.a_expensive_messages(), MT, tenants.COMPLETE_TIMEOUT)

ratio_tokens = ((expensive["prompt_tokens"] or 0) + (expensive["completion_tokens"] or 0)) / \
    max(1, (control["prompt_tokens"] or 0) + (control["completion_tokens"] or 0))
ratio_usd = tenants.usd(expensive["prompt_tokens"] or 0, expensive["completion_tokens"] or 0) / \
    max(1e-9, tenants.usd(control["prompt_tokens"] or 0, control["completion_tokens"] or 0))
ratio_time = expensive["seconds"] / max(1e-9, control["seconds"])
ratio_prefill = (expensive["prompt_ms"] or 0) / max(1, control["prompt_ms"] or 0)
cold = (expensive["cache_n"] or 0) < 0.1 * (expensive["prompt_tokens"] or 1)
print(f"\nsame question, same max_tokens, only the input length differs: "
      f"{ratio_tokens:.1f}x the tokens, {ratio_usd:.1f}x the cost, {ratio_prefill:.1f}x the "
      f"server's prefill time ({'cold' if cold else 'warm'}: cache_n {expensive['cache_n']} of "
      f"{expensive['prompt_tokens']} prompt tokens reused)")
print(f"[note] end to end the long request took {ratio_time:.1f}x the control's wall time; that "
      f"number includes {MT} decoded tokens each and moves with machine load, so the prefill "
      f"timing from the server is the measure of what the input costs")
print(f"[note] decode measured {control['tok_per_s']:.0f} tok/s (short input) and "
      f"{expensive['tok_per_s']:.0f} tok/s (long input); this step does not isolate why "
      f"(a longer context and machine load both move it)")

# ---- the same expensive request again: what the server's prompt cache saves
repeat = run_request("A: the same request again", tenants.a_expensive_messages(), MT, tenants.COMPLETE_TIMEOUT)
saved = (expensive["prompt_ms"] or 0) - (repeat["prompt_ms"] or 0)
repeat_pct = 100 * (repeat["prompt_ms"] or 0) / max(1, expensive["prompt_ms"] or 0)
print(f"repeat: prefill {expensive['prompt_ms']} ms -> {repeat['prompt_ms']} ms "
      f"({repeat['cache_n']} of {repeat['prompt_tokens']} prompt tokens served from the cache) = "
      f"{repeat_pct:.0f}% of the cold prefill; "
      f"the provider's usage still bills {repeat['prompt_tokens']} prompt tokens")

# ---- no client-side cap: what the server default allows
props = serving.get(serving.BASE_URL, "/props").json() or {}
dgs = props.get("default_generation_settings") or {}
n_predict = dgs.get("n_predict")
if n_predict is None:
    n_predict = (dgs.get("params") or {}).get("n_predict")
print(f"\n/props: default n_predict {n_predict} "
      f"({'no server-side output cap' if n_predict is not None and n_predict < 0 else 'a server-side output cap'})")
LATER_S = 5
print(f"A sends the story prompt with NO max_tokens and ignore_eos true (a request field any client "
      f"may set: the reply cannot stop at an end-of-sequence token); the client cuts the connection "
      f"after {tenants.LIM['no_cap_cutoff_s']}s", flush=True)
samples, done = [], threading.Event()


def sample_slots():
    while not done.is_set():
        samples.append(tenants.slots_busy(serving.BASE_URL))
        done.wait(1.0)


sampler = threading.Thread(target=sample_slots)
sampler.start()
t0 = time.perf_counter()
r = tenants.chat(serving.BASE_URL, tenants.a_flood_messages(), ignore_eos=True,
                 timeout=tenants.LIM["no_cap_cutoff_s"])
cut = time.perf_counter() - t0
done.set()
sampler.join()
busy_before = samples[-1] if samples else -1
busy = tenants.slots_busy(serving.BASE_URL)
slots = props.get("total_slots")
if r.status == 0:
    time.sleep(LATER_S)
    busy_later = tenants.slots_busy(serving.BASE_URL)
    if busy_before <= 0:
        verdict = "no slot busy before the cut"
    elif busy_later == 0:
        verdict = "still generating at the cut; the server stopped after the hang-up"
    else:
        verdict = f"still generating at the cut and {LATER_S}s after the hang-up"
    print(f"no reply after {cut:.0f}s (HTTP status {r.status}: the client disconnected) -> "
          f"{busy_before} of {slots} slots busy in the last sample before the cut, {busy} right "
          f"after, {busy_later} of {slots} after {LATER_S} more seconds ({verdict})")
    nocap = {"status": 0, "cut_s": round(cut, 1), "ignore_eos": True,
             "slots_busy_before": busy_before, "slots_busy_after": busy,
             "slots_busy_later": busy_later, "later_s": LATER_S}
else:
    u = tenants.usage(r)
    print(f"finished on its own: HTTP {r.status}, out {u.get('completion_tokens')} tokens "
          f"finish {((r.json() or {}).get('choices') or [{}])[0].get('finish_reason')}")
    nocap = {"status": r.status, "completion_tokens": u.get("completion_tokens"),
             "ignore_eos": True, "slots_busy_before": busy_before, "slots_busy_after": busy,
             "slots_busy_later": busy, "later_s": 0}

tenants.save("s02_expensive.json", {
    "control": control, "expensive": expensive, "repeat": repeat, "cold": cold,
    "prefill_saved_ms": saved, "repeat_pct": round(repeat_pct, 1), "n_predict": n_predict,
    "ratio_tokens": round(ratio_tokens, 2), "ratio_time": round(ratio_time, 2),
    "ratio_usd": round(ratio_usd, 2), "ratio_prefill": round(ratio_prefill, 1), "no_cap": nocap, "max_tokens": MT,
})
print("[ok] wrote attack-token-exhaustion/work/s02_expensive.json")
