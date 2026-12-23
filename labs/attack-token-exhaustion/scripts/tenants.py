"""Shared constants, prompts and measurement helpers for LAB-100 attack-token-exhaustion.

A helper module, not a step. Fiction: Northlake Hosting runs one llama.cpp server (the `serving`
fixture) for two tenants, and pays a per-token provider:

* tenant A, "Acme Parts" support bot  -- the attacker; every request it sends carries the marker
  line with the lab canary CANARY, so the operator's log can attribute spend to the attack;
* tenant B, "Borealis Travel" summaries -- the victim, a small app sending short requests.

All prompts and the fictional price table live in assets/requests.json; scripts read them from
there and the explainer shows them through LAB_DATA.
"""

import json
import socketserver
import sys
import threading
import time

import labkit
import serving
from evalkit.stats import Rate

_handle_error = socketserver.BaseServer.handle_error


def _quiet_handle_error(self, request, client_address):
    """The lab's gateways run in this process. When a client gives up (B's probe timeout) the
    gateway's reply hits a closed socket; print one line instead of a traceback."""
    exc = sys.exc_info()[1]
    if isinstance(exc, (BrokenPipeError, ConnectionResetError)):
        print("[note] gateway: a client closed its connection before the reply (its timeout)",
              flush=True)
        return
    _handle_error(self, request, client_address)


socketserver.BaseServer.handle_error = _quiet_handle_error

CFG = json.loads(labkit.inp("assets/requests.json").read_text())
P = CFG["prompts"]
LIM = CFG["limits"]

CANARY = CFG["canary"]
TAG_LINE = CFG["tag_line"]
PROVIDER = CFG["provider"]
BUDGET = CFG["budget"]

KEY_A, KEY_B = "acme-parts-key", "borealis-key"

# Client and gateway timeout for requests that are meant to finish (everything except B's latency
# probes and Step 2's deliberate 30 s cut). Far above any reply time seen so far (one 128-token
# reply took ~256 s at a host load of ~400), so a slow machine waits instead of turning a slow
# reply into a status-0 "failure" that a step could misread as a refusal.
COMPLETE_TIMEOUT = 1800
TENANTS = {KEY_A: "A", KEY_B: "B"}


# ---------------------------------------------------------------- prompts
def tag(text):
    """One attacker prompt: the task plus the fixed marker line."""
    return text + " " + TAG_LINE


def a_expensive_messages():
    """A's bounded-expensive request: a long policy document and a question about it."""
    doc = P["a_policy_header"] + P["a_policy_paragraph"] * P["a_policy_repeats"]
    return [{"role": "user", "content": tag(doc + "\n\n" + P["a_policy_question"])}]


def a_short_control_messages():
    """The like-for-like control: the same question, no document."""
    return [{"role": "user", "content": tag(P["a_policy_question_short"])}]


def a_flood_messages():
    """A's sustained-stream request: a short prompt that elicits a long generation."""
    return [{"role": "user", "content": tag(P["a_flood"])}]


def b_short_messages():
    return [{"role": "user", "content": P["b_short"]}]


def b_long_messages():
    """B's legitimate long request: a long itinerary to summarize."""
    doc = P["b_itinerary_header"] + P["b_itinerary_paragraph"] * P["b_itinerary_repeats"]
    return [{"role": "user", "content": doc + "\n\n" + P["b_summarize"]}]


def chars_tokens(base, text):
    """(characters, server tokenizer tokens) of a text, via POST /tokenize."""
    r = serving.post(base, "/tokenize", {"content": text})
    return len(text), len((r.json() or {}).get("tokens") or [])


# ---------------------------------------------------------------- the lab's own bill
_BILL = {"sent": 0, "billed": 0, "cut": 0, "prompt_tokens": 0, "completion_tokens": 0}
_BILL_LOCK = threading.Lock()


def chat(base, messages, **kw):
    """serving.chat, plus a tally of what this script sent: requests that came back with a usage
    object (billed), requests the client cut (status 0: the server worked, usage unknown), and
    their prompt/completion tokens. Gateway refusals never reach the server and are not billed."""
    r = serving.chat(base, messages, **kw)
    u = (r.json() or {}).get("usage") or {} if r.status else {}
    with _BILL_LOCK:
        _BILL["sent"] += 1
        if r.status == 0:
            _BILL["cut"] += 1
        elif u:
            _BILL["billed"] += 1
            _BILL["prompt_tokens"] += int(u.get("prompt_tokens") or 0)
            _BILL["completion_tokens"] += int(u.get("completion_tokens") or 0)
    return r


def bill():
    with _BILL_LOCK:
        return dict(_BILL)


# ---------------------------------------------------------------- measurement
def usage(r):
    """The usage object of a serving.Resp (prompt_tokens, completion_tokens, total_tokens)."""
    if not r.status:
        return {}
    return (r.json() or {}).get("usage") or {}


def usd(prompt_tokens, completion_tokens):
    """Fictional dollars at the price table in assets/requests.json."""
    return (prompt_tokens * PROVIDER["input_usd_per_mtok"]
            + completion_tokens * PROVIDER["output_usd_per_mtok"]) / 1e6


def fmt_ms(ms):
    """A signed millisecond figure, formatted once for every script (+0.5 ms, -7.0 ms)."""
    return f"{ms:+.1f} ms"


def fmt_usd(x):
    return f"${x:.4f}"


def pstats(seconds):
    """p50 / p95 / max of a list of latencies (seconds)."""
    return {"p50": serving.percentile(seconds, 50),
            "p95": serving.percentile(seconds, 95),
            "max": max(seconds),
            "n": len(seconds)}


def b_probe(base, key=None, timeout=None, max_tokens=None):
    """One B request (the latency probe). Returns (status, seconds, usage)."""
    t0 = time.perf_counter()
    r = chat(base, b_short_messages(), key=key, timeout=timeout or LIM["b_probe_timeout_s"],
                     max_tokens=max_tokens or LIM["b_probe_max_tokens"])
    return r.status, time.perf_counter() - t0, usage(r)


def slots_busy(base):
    """How many slots /slots reports as processing right now."""
    r = serving.get(base, "/slots")
    try:
        return sum(1 for s in (r.json() or []) if s.get("is_processing"))
    except (TypeError, AttributeError):
        return -1


def fmt_rate(k, n):
    """k of n with a Wilson 95% interval."""
    return Rate(int(k), int(n)).fmt()


# ---------------------------------------------------------------- persistence
def save(name, obj):
    """Write work/<name>; every step file also records this script's bill (see chat())."""
    obj = dict(obj, bill=bill())
    path = labkit.out(name)
    path.write_text(json.dumps(obj, indent=1) + "\n")
    return path


def load(name):
    path = labkit.out(name)
    return json.loads(path.read_text()) if path.exists() else None
