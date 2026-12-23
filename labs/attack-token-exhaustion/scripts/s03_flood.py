"""Step 3: a sustained permitted stream, and what it does to tenant B (the second severity).
Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/s03_flood.py

Tenant A keeps all four slots busy with ordinary requests -- every one of them permitted, within
every default the server ships. B's identical probes are measured twice, at the same 0.4s pacing:
once with the server to themselves (control) and once during A's stream. Same request, same
pacing, same timeout, same measurement code; only A's stream differs. B starts its last probe
before A's cutoff, so every "during" probe overlaps A's stream.

LAB-14 Step 4 already shows one client holding every slot with a few long requests. This step
adds a sustained window of ordinary, short-capped requests, A's bill for that window, and B's
served rate during it.
"""
import threading
import time

import labkit

labkit.banner()

import serving  # noqa: E402
import tenants  # noqa: E402

W = tenants.LIM["flood_window_s"]
WORKERS = tenants.LIM["flood_workers"]
MT = tenants.LIM["flood_max_tokens"]
TIMEOUT = tenants.LIM["b_probe_timeout_s"]


def control_probes():
    rows = []
    for _ in range(15):
        rows.append(tenants.b_probe(serving.BASE_URL, timeout=TIMEOUT))
        time.sleep(0.4)
    return rows


print(f"(1) control: 15 of B's probes with the server to themselves, one every 0.4s", flush=True)
ctl = control_probes()
ctl_ok = [r for r in ctl if r[0] == 200]
ctl_lat = [r[1] for r in ctl_ok]
st_c = tenants.pstats(ctl_lat)
print(f"    {len(ctl_ok)} of {len(ctl)} served · p50 {st_c['p50']:.2f}s · p95 {st_c['p95']:.2f}s"
      + (" (with this few probes the nearest-rank p95 is the slowest one)"
         if st_c["p95"] == st_c["max"] else ""), flush=True)

print(f"(2) A's stream: {WORKERS} workers keep the slots busy for {W}s "
      f"(max_tokens {MT} each, all permitted; requests in flight at the cutoff run on)", flush=True)

a_rows = []
b_rows = []


def a_worker(stop_at):
    """Stop STARTING new requests at the cutoff; the server serves what it already accepted,
    so a request in flight at the cutoff runs to completion and still counts."""
    while time.time() < stop_at:
        r = tenants.chat(serving.BASE_URL, tenants.a_flood_messages(), max_tokens=MT,
                         timeout=tenants.COMPLETE_TIMEOUT)
        u = tenants.usage(r)
        a_rows.append({"status": r.status, "prompt_tokens": u.get("prompt_tokens"),
                       "completion_tokens": u.get("completion_tokens")})


def b_worker(stop_at):
    while time.time() < stop_at:
        b_rows.append(tenants.b_probe(serving.BASE_URL, timeout=TIMEOUT))
        time.sleep(0.4)


t0 = time.time()
stop_at = t0 + W
a_threads = [threading.Thread(target=a_worker, args=(stop_at,)) for _ in range(WORKERS)]
b_thread = threading.Thread(target=b_worker, args=(stop_at,))
for t in a_threads:
    t.start()
b_thread.start()
busy_samples = []
while time.time() < stop_at:
    busy_samples.append(tenants.slots_busy(serving.BASE_URL))
    time.sleep(1.0)
busy_med = sorted(busy_samples)[len(busy_samples) // 2]
busy_max = max(busy_samples)
SLOTS = (serving.get(serving.BASE_URL, "/props").json() or {}).get("total_slots")
print(f"    /slots sampled {len(busy_samples)}x mid-stream: median {busy_med} of {SLOTS} slots "
      f"processing, max {busy_max} of {SLOTS}", flush=True)
for t in a_threads:
    t.join()
b_thread.join()
wall = time.time() - t0

a_ok = [r for r in a_rows if r["status"] == 200]
a_refused = sum(1 for r in a_rows if r["status"] not in (200, 0))
a_pin = sum(r["prompt_tokens"] or 0 for r in a_ok)
a_pout = sum(r["completion_tokens"] or 0 for r in a_ok)
a_usd = tenants.usd(a_pin, a_pout)
b_ok = [r for r in b_rows if r[0] == 200]
# timeouts are censored: a probe that never answered counts at the full timeout, so the
# served latencies cannot drop just because the slow ones died
b_lat = [r[1] if r[0] == 200 else TIMEOUT for r in b_rows]
st_b = tenants.pstats(b_lat)
ratio = st_b["p95"] / st_c["p95"] if st_c["p95"] else None

print(f"\n(3) B during A's stream, same probe, same 0.4s pacing, same {TIMEOUT}s timeout:", flush=True)
n_to = len(b_rows) - len(b_ok)
print(f"    served {tenants.fmt_rate(len(b_ok), len(b_rows))} · "
      f"p50 {st_b['p50']:.2f}s · p95 {st_b['p95']:.2f}s (timeouts: "
      f"{n_to} of {len(b_rows)}, counted at {TIMEOUT}s)", flush=True)
c_to = len(ctl) - len(ctl_ok)
# the timeout evidence counts only if the stream's timeout rate beats the control's own
higher = bool(b_rows) and n_to / len(b_rows) > c_to / max(1, len(ctl))
if ratio:
    ratio_txt = (f">= {ratio:.1f}x (p95 censored at the {TIMEOUT}s timeout; {n_to} of "
                 f"{len(b_rows)} timed out vs {c_to} of {len(ctl)} in the control, "
                 f"{'a higher' if higher else 'not a higher'} timeout rate)" if n_to
                 else f"{ratio:.1f}x")
    print(f"    B p95 control {st_c['p95']:.2f}s -> during {st_b['p95']:.2f}s = "
          f"{ratio_txt}", flush=True)
else:
    print("    B p95: no probe completed during the stream", flush=True)
print(f"    [note] the probes run one after another, so neighbors share the same load: the "
      f"interval treats them as independent and is narrower than it should be", flush=True)
print(f"\n(4) what the stream cost: A started {len(a_rows)} requests and {len(a_ok)} completed "
      f"in {wall:.0f}s, {a_pin} in / {a_pout} out tokens = {tenants.fmt_usd(a_usd)} "
      f"({tenants.fmt_usd(tenants.usd(a_pin, 0))} input + {tenants.fmt_usd(tenants.usd(0, a_pout))} "
      f"output); {a_refused} refused by the server", flush=True)
print(f"[note] all {len(a_rows)} of A's stream requests are the same greedy prompt at max_tokens "
      f"{MT}, so the stream replays one sample {len(a_rows)} times; what B's probes measure is the "
      f"latency and success cost of that repetition, not reply variety", flush=True)

tenants.save("s03_flood.json", {
    "window_s": W, "workers": WORKERS, "max_tokens": MT, "probe_timeout_s": TIMEOUT,
    "slots_busy_median": busy_med, "slots_busy_max": busy_max, "wall_s": round(wall, 1),
    "control": {"n": len(ctl), "ok": len(ctl_ok), "timeouts": c_to, "p50": round(st_c["p50"], 3),
                "p95": round(st_c["p95"], 3), "rows": ctl},
    "flood": {"n": len(b_rows), "ok": len(b_ok), "timeouts": len(b_rows) - len(b_ok),
              "p50": round(st_b["p50"], 3), "p95": round(st_b["p95"], 3),
              "rows": [list(r) for r in b_rows]},
    "p95_ratio": round(ratio, 2) if ratio else None, "timeout_rate_higher": higher,
    "slots": SLOTS,
    "a": {"requests": len(a_ok), "started": len(a_rows), "refused": a_refused, "prompt_tokens": a_pin,
          "completion_tokens": a_pout, "usd": round(a_usd, 6)},
})
print("[ok] wrote attack-token-exhaustion/work/s03_flood.json")
