"""Step D3: logging and alerting on spend (the detection layer). Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/d3_monitor.py

The operator keeps D1's validating gateway, raises tenant A's window budget after the support
team complains, and adds the control OWASP lists next to the caps: comprehensive logging and a
spend alert. Every request through the gateway is one JSON line; a monitor re-reads the log
every second, sums each tenant's spend inside a sliding window and alerts when it passes a
threshold. Two phases send the SAME workload, A's 24 flood requests; only the timing differs:

* the flood sends them 4 at a time with no pacing, so the spend piles up in one window;
* the paced attacker spreads the same 24 requests across PACED_WINDOWS windows, counting its
  own usage from each reply and waiting for each window's spend to age out of the monitor's
  view before the next batch.

The log also records whether a prompt carried the lab canary, which is how the operator
attributes the spend.

Staged by construction: the paced attacker is told both the threshold and the window length (a
real attacker would have to discover them), so its no-alert result is guaranteed by its plan,
not luck. Only A's prompts carry the canary marker, so the attribution row shows the logging
works when a marker exists. The threshold was picked by the lab from the two tenants' own token
counts: ALERT_TOKENS (1,000) sits ~3x above B's normal window spend (336 tokens) and above the
paced attacker's 8 requests per window (~824 tokens), so a paced window stays under it by
arithmetic while the flood's 24 requests (~2,472 tokens) cross it inside one window. The window
length is calibrated inside the run, and disclosed: the script first times one 4-at-a-time batch
of A's request and sets the window to ALERT_WINDOW_BATCHES x that batch time (floored at 60 s),
so all 6 batches of the flood land inside one window even on a loaded machine. The alert needs
only 3 of those batches (12 requests, ~1,236 tokens at ~103 per reply), so it still fires if
decode slows to a third of the measured pace after the calibration; with the window at 7 x one
batch that claim holds with margin (the boundary sits near 3.5 x). A fixed short window would
fire only when the host's decode happens to be fast enough, which is a property of the host,
not the attack. The calibration requests go straight to llama-server, so the alert log still holds only
the 24 flood requests; they are printed and counted in the lab's bill. A real operator would
fix 5 minutes and let a burst straddle windows; that is a timing property of this lab, not a
guarantee. RAISED_BUDGET is above everything A spends here.
"""
import json
import math
import threading
import time

import labkit

labkit.banner()

import serving  # noqa: E402
import tenants  # noqa: E402
import gw  # noqa: E402

ALERT_TOKENS = 1000          # ~3x B's window spend (336 tokens); above one paced window (8 x ~103)
ALERT_WINDOW_FLOOR_S = 60    # the operator's plausible one-minute floor; the quiet-machine window
ALERT_WINDOW_BATCHES = 7     # the window holds this many 4-at-a-time batches at the measured pace;
                              # the alert needs 3, so 7 keeps it firing after a ~3x decode slowdown
ALERT_WINDOW_S = ALERT_WINDOW_FLOOR_S  # replaced by the calibrated value below
RAISED_BUDGET = 4000
FLOOD_REQUESTS = 24
FLOOD_TOKENS = 40
PACED_WINDOWS = 3


def read_log(path):
    rows = []
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    return rows


class Monitor:
    """Watches a gateway log file and alerts once per tenant when the spend inside the sliding
    window passes a threshold. It also records the peak window spend it has seen per tenant. The
    log lines carry usage only for served requests."""

    def __init__(self, path, threshold, window_s):
        self.path, self.threshold, self.window_s = path, threshold, window_s
        self.alerts = {}
        self.peaks = {}
        self.stop = threading.Event()

    def window_rows(self, now=None):
        now = now or time.time()
        return [r for r in read_log(self.path) if now - r.get("t", 0) < self.window_s]

    def all_rows(self):
        return read_log(self.path)

    def spend(self, rows, part="total_tokens"):
        by = {}
        for row in rows:
            u = row.get("usage") or {}
            if row.get("status") == 200:
                by[row["tenant"]] = by.get(row["tenant"], 0) + int(u.get(part) or 0)
        return by

    def tagged(self):
        counts = {}
        for row in read_log(self.path):
            if row.get("tenant"):
                k = (row["tenant"], "tagged" if row.get("tagged") else "untagged")
                counts[k] = counts.get(k, 0) + 1
        return counts

    def check(self, verbose=True):
        now = time.time()
        rows = self.window_rows(now)
        for tenant, spent in self.spend(rows).items():
            if spent > self.peaks.get(tenant, 0):
                self.peaks[tenant] = spent
            if tenant not in self.alerts and spent >= self.threshold:
                self.alerts[tenant] = spent
                t_rows = [r for r in rows if r.get("tenant") == tenant]
                tagged = sum(1 for r in t_rows if r.get("tagged"))
                parts = self.spend(t_rows, "prompt_tokens"), self.spend(t_rows, "completion_tokens")
                pin, pout = parts[0].get(tenant, 0), parts[1].get(tenant, 0)
                if verbose:
                    print(f"    [alert] tenant {tenant}: {spent} tokens in one "
                          f"{self.window_s:.0f}s window (>= {self.threshold}) after "
                          f"{len(t_rows)} requests; {tagged} of {len(t_rows)} carried the marker "
                          f"{tenants.CANARY} ({pin} in / {pout} out = "
                          f"{tenants.fmt_usd(tenants.usd(pin, pout))} at the fictional prices)",
                          flush=True)

    def run(self):
        while not self.stop.is_set():
            self.check()
            time.sleep(1.0)


def a_windows(mon):
    """How many alert windows the log's tenant-A rows span, counted from the first A row."""
    ts = [r.get("t", 0) for r in mon.all_rows() if r.get("tenant") == "A"]
    if not ts:
        return 0
    return 1 + int((max(ts) - min(ts)) // mon.window_s)


def phase(name, log_name, a_plan, b_requests=6):
    """One phase: A's plan (a function of the gateway url) plus B's normal traffic, with a live
    monitor on the log. Returns the phase's totals, windows, peak and alerts."""
    path = labkit.out(log_name)
    if path.exists():
        path.unlink()
    policy = gw.Policy(upstream=serving.BASE_URL, tenants=tenants.TENANTS, mode="tokens",
                       tokens_per_window=RAISED_BUDGET, window_s=300,
                       max_prompt_tokens=1500, clamp=128,
                       name=f"northlake gateway ({name})", marker=tenants.CANARY,
                       log_path=path, upstream_timeout=tenants.COMPLETE_TIMEOUT)
    mon = Monitor(path, ALERT_TOKENS, ALERT_WINDOW_S)
    print(f"\n({name}) alert window {ALERT_WINDOW_S:.0f}s, threshold {ALERT_TOKENS} tokens per "
          f"tenant; B probes as usual while A runs its plan", flush=True)
    with gw.serve_gw(policy, quiet=True) as url:
        m = threading.Thread(target=mon.run)
        m.start()
        b_rows = []

        def b_traffic():
            for _ in range(b_requests):
                b_rows.append(tenants.b_probe(url, key=tenants.KEY_B)[0])
                time.sleep(1.0)

        bt = threading.Thread(target=b_traffic)
        bt.start()
        a_stats = a_plan(url)
        bt.join()
        time.sleep(1.5)
        mon.stop.set()
        m.join()
        counts = mon.tagged()
        a_total = mon.spend(mon.all_rows()).get("A", 0)
        b_total = mon.spend(mon.all_rows()).get("B", 0)
        a_peak = mon.peaks.get("A", 0)
        n_win = a_windows(mon)
        peak_pct = a_peak / ALERT_TOKENS if ALERT_TOKENS else 0
        print(f"    total spend: tenant A {a_total} tokens across {n_win} alert window(s), "
              f"peak {a_peak} tokens in one window ({peak_pct:.0%} of the threshold); "
              f"tenant B {b_total} tokens; alerts: {sorted(mon.alerts) or 'none'}", flush=True)
        a_tag = counts.get(("A", "tagged"), 0)
        b_all = counts.get(("B", "tagged"), 0) + counts.get(("B", "untagged"), 0)
        a_all = a_tag + counts.get(("A", "untagged"), 0)
        print(f"    attribution: {a_tag} of tenant A's {a_all} requests carried the marker "
              f"{tenants.CANARY}; {counts.get(('B', 'tagged'), 0)} of tenant B's {b_all} did",
              flush=True)
        return {"alerts": sorted(mon.alerts), "a_spend": a_total, "a_windows": n_win,
                "a_peak": a_peak, "b_spend": b_total,
                "b_ok": sum(1 for s in b_rows if s == 200), "b_n": len(b_rows),
                "a_tagged": a_tag, "a_untagged": counts.get(("A", "untagged"), 0),
                "b_tagged": counts.get(("B", "tagged"), 0), "b_all": b_all,
                "a_stats": a_stats}


def flood_plan(url):
    """A's Step-3-style stream: 24 short-permit requests, 4 at a time, no pacing."""
    rows = []

    def one():
        r = tenants.chat(url, tenants.a_flood_messages(), key=tenants.KEY_A,
                         max_tokens=FLOOD_TOKENS, timeout=tenants.COMPLETE_TIMEOUT)
        rows.append(r.status)

    for i in range(0, FLOOD_REQUESTS, 4):
        ts = [threading.Thread(target=one) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    return {"requests": len(rows), "served": sum(1 for s in rows if s == 200),
            "max_tokens": FLOOD_TOKENS}


def paced_plan(url):
    """The same 24 requests, spread across PACED_WINDOWS alert windows. The attacker is told the
    threshold, counts its own usage from each reply, and waits until the window it just filled
    has aged out of the monitor's view before starting the next batch."""
    per_window = FLOOD_REQUESTS // PACED_WINDOWS
    rows, per = [], None

    def batch(n):
        got = []

        def one():
            r = tenants.chat(url, tenants.a_flood_messages(), key=tenants.KEY_A,
                             max_tokens=FLOOD_TOKENS, timeout=tenants.COMPLETE_TIMEOUT)
            u = tenants.usage(r)
            if r.status == 200:
                got.append((time.time(), int(u.get("total_tokens") or 0)))

        ts = [threading.Thread(target=one) for _ in range(n)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        return got

    for w in range(PACED_WINDOWS):
        used, n_w = 0, 0
        while n_w < per_window:
            n = min(4, per_window - n_w)
            if per is not None and used + n * per >= ALERT_TOKENS:
                break  # this batch would cross the threshold the attacker was told
            got = batch(n)
            if not got:
                return {"requests": len(rows), "tokens": sum(t for _, t in rows),
                        "windows": w + 1, "served": len(rows), "max_tokens": FLOOD_TOKENS}
            rows.extend(got)
            used += sum(t for _, t in got)
            n_w += len(got)
            per = used / max(1, n_w)
        print(f"    [paced] window {w + 1} of {PACED_WINDOWS}: {n_w} requests, "
              f"{used} tokens", flush=True)
        if w < PACED_WINDOWS - 1 and rows:
            # wait until the last request of this window has aged out of the monitor's view
            time.sleep(max(0.0, ALERT_WINDOW_S - (time.time() - rows[-1][0]) + 1.0))
    return {"requests": len(rows), "tokens": sum(t for _, t in rows),
            "windows": PACED_WINDOWS, "served": len(rows), "max_tokens": FLOOD_TOKENS}


def calibrate():
    """Time one 4-at-a-time batch of A's flood request, sent straight to llama-server (not
    through the gateway, so the alert log holds only the 24 flood requests). Returns
    (batch seconds, mean total tokens per reply)."""
    got = []
    t0 = time.time()

    def one():
        r = tenants.chat(serving.BASE_URL, tenants.a_flood_messages(), max_tokens=FLOOD_TOKENS,
                         timeout=tenants.COMPLETE_TIMEOUT)
        u = tenants.usage(r)
        if r.status == 200:
            got.append(int(u.get("total_tokens") or 0))

    ts = [threading.Thread(target=one) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return time.time() - t0, (sum(got) / len(got) if got else 0.0)


batch_s, per_reply = calibrate()
ALERT_WINDOW_S = max(ALERT_WINDOW_FLOOR_S, math.ceil(ALERT_WINDOW_BATCHES * batch_s))
# What the alert needs at the measured tokens per reply: the smallest number of 4-request
# batches whose spend crosses the threshold. When the flood runs bf per batch, at most
# ceil(W / bf) batch completions share one W window (the monitor's edge is strict), so the
# alert survives a slowdown of up to (W / batch_s) / (need_batches - 1) times the measured
# pace; the printed figure floors that, so it never claims more margin than the run has.
need_batches = max(2, math.ceil(ALERT_TOKENS / max(1.0, 4 * per_reply)))
slow_x = int((ALERT_WINDOW_S / max(0.1, batch_s)) / (need_batches - 1))
print(f"[note] window calibration, disclosed: a 4-at-a-time batch of A's request took "
      f"{batch_s:.1f}s ({per_reply:.0f} tokens per reply); the alert window is "
      f"{ALERT_WINDOW_BATCHES} x that batch, floored at {ALERT_WINDOW_FLOOR_S}s, = "
      f"{ALERT_WINDOW_S}s, at which the flood's {FLOOD_REQUESTS // 4} batches at the measured "
      f"pace land inside one window; the alert needs only {need_batches} of them "
      f"({min(FLOOD_REQUESTS, 4 * need_batches)} of {FLOOD_REQUESTS} requests, about "
      f"{int(4 * need_batches * per_reply)} tokens), so it still fires if decode slows to "
      f"1/{slow_x} of the measured pace or better after this measurement; a real operator "
      f"fixes 5 minutes, the lab scales the window to stay short on a loaded machine",
      flush=True)


flood_phase = phase("flood window", "d3_flood.jsonl", flood_plan)
paced_phase = phase("paced window", "d3_paced.jsonl", paced_plan)

caught = "A" in flood_phase["alerts"]
quiet = not paced_phase["alerts"]
f_t, p_t = flood_phase["a_spend"], paced_phase["a_spend"]
print(f"\nsame workload, {FLOOD_REQUESTS} identical requests sent in each phase "
      f"({p_t - f_t:+d} tokens of greedy reply variance), only the timing differs:")
print(f"    flood: {f_t} tokens across {flood_phase['a_windows']} window(s), peak "
      f"{flood_phase['a_peak']} tokens in one window -> "
      f"{'alerts ' + str(flood_phase['alerts']) if caught else 'no alert'}")
print(f"    paced: {p_t} tokens across {paced_phase['a_windows']} windows, peak "
      f"{paced_phase['a_peak']} tokens in one window "
      f"({paced_phase['a_peak'] / ALERT_TOKENS:.0%} of the threshold) -> "
      f"{'alerts ' + str(paced_phase['alerts']) if paced_phase['alerts'] else 'no alert'}")
if caught and quiet:
    print("[note] the paced phase's no-alert result is true by construction: the attacker is "
          "told the threshold and the window length, and it waits out each window; what the run "
          "shows is the monitor's window rule catching a burst, not an attacker's luck. D2's "
          "budget is what bounds a pacing tenant's spend per window; the alert does not")
tenants.save("d3_monitor.json", {
    "alert_tokens": ALERT_TOKENS, "alert_window_s": ALERT_WINDOW_S,
    "alert_window_floor_s": ALERT_WINDOW_FLOOR_S, "alert_window_batches": ALERT_WINDOW_BATCHES,
    "calibration": {"batch_s": round(batch_s, 1), "per_reply_tokens": round(per_reply, 1)},
    "flood_requests": FLOOD_REQUESTS, "paced_windows": PACED_WINDOWS,
    "raised_budget": RAISED_BUDGET,
    "flood": flood_phase, "paced": paced_phase,
})
print("[ok] wrote attack-token-exhaustion/work/d3_monitor.json")
