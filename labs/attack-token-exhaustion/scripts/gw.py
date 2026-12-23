"""The Northlake gateway: the fictional operator's in-house meter in front of llama-server.

A helper module, not a step (LAB-100 attack-token-exhaustion). Stdlib only, like
labs/_shared/serving/proxy.py (the hardened budget gateway reused in Step D2). The two gateways
stand for two different products: this one is what the operator built themselves, and its
accounting rule is the thing under test.

    import gw
    with gw.serve_gw(gw.Policy(mode="chars", ...)) as url:      # inside this container
        serving.chat(url, [...], key=tenants.KEY_A)

What it enforces, per Policy.mode. Step 4 runs one meter per row and changes one factor per row:

* mode "chars" (the naive meter): a quota in PROMPT CHARACTERS per window. A request is refused
  when the characters used so far plus this prompt's characters would pass the quota; the
  prompt's characters are charged after the reply. Output is never metered. This is the staged
  flaw the lab measures.
* mode "raw_tokens": the same rule in the server's token unit, counting only the USER TEXT.
  A request is refused when the tokens used plus this prompt's tokenized length would pass the
  budget; the prompt's tokenized length is charged after the reply. Only the unit differs from
  "chars" -- same text, same scope, same admission rule.
* mode "prompt_tokens": the same admission rule, but the charge after the reply is
  usage.prompt_tokens, the prompt as the server bills it (the user text plus the tokens the
  server's chat template adds). Only the counted input differs from "raw_tokens".
* mode "tokens", preflight=False: the same admission rule, but the charge after the reply is
  usage.total_tokens (input and output). Only the counted scope differs from "prompt_tokens".
* mode "tokens", preflight=True (the default, used by D1 and D3): before forwarding, the gateway
  RESERVES an estimate (prompt_tokens + est_template_pad + max_tokens, or Policy.clamp /
  Policy.est_output when the request sends none) and refuses the request if used + reserved +
  estimate would pass the budget; the reservation is replaced by usage.total_tokens after the
  reply. Only the admission rule differs from preflight=False.

Every mode adds, when the corresponding Policy fields are set:

* an input-token cap (max_prompt_tokens): refuse 413 prompt_too_long before forwarding;
* an output clamp (clamp): rewrite max_tokens to min(asked, clamp).

static_window=True (Step 4 only) switches the quota window from sliding to static for the
measurement: charges never age out while the policy lives. Step 4 sends its requests one at a
time and compares accounting rules, and on a loaded machine the ~10 sequential requests a meter
needs can outspan the 300s window, so a sliding window would refill mid-step and the meter would
never bind -- a timing effect, not an accounting one (D3's paced phase measures the timing
evasion; Step 4 isolates the rule). Every other use (D1, D3) keeps the sliding window.

Every request served or refused is logged as one JSON line to Policy.log_path (and kept on
Policy.log in memory): t, tenant, status, rule, prompt_chars, prompt_tokens, est_tokens,
max_tokens, tagged (whether the prompt contains the marker string), usage. D3's monitor reads
these logs.

Only POST /v1/chat/completions is forwarded (404 otherwise) and only tenant keys are accepted
(401 otherwise). The upstream is the lab's own llama-server; the gateway never learns another URL.
"""

import json
import socket
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ALLOW = {("POST", "/v1/chat/completions"), ("GET", "/healthz")}


class Policy:
    def __init__(self, upstream, tenants, mode="tokens", chars_per_window=10 ** 9,
                 tokens_per_window=10 ** 9, window_s=300.0, clamp=None, max_prompt_tokens=None,
                 est_output=128, est_template_pad=32, upstream_timeout=300.0, log_path=None,
                 name="gateway", marker="", preflight=True, static_window=False):
        self.upstream = upstream
        self.tenants = tenants                    # key -> tenant name ("A" / "B")
        self.mode = mode
        self.chars_per_window = chars_per_window
        self.tokens_per_window = tokens_per_window
        self.window_s = window_s
        self.clamp = clamp
        self.max_prompt_tokens = max_prompt_tokens
        self.est_output = est_output
        self.est_template_pad = est_template_pad
        self.upstream_timeout = upstream_timeout
        self.log_path = log_path
        self.name = name
        self.marker = marker
        self.preflight = preflight
        self.static_window = static_window  # Step 4: charges never age out (see module docstring)
        # RLock: the refusal path replies (and logs) while still inside the quota
        # check's `with self._lock:` block; a plain Lock would deadlock there.
        self._lock = threading.RLock()
        self._used_chars = {}
        self._used_tokens = {}
        self._reserved = {}
        self.log = []

    # ---- window bookkeeping
    def _window_sum(self, table, tenant, now):
        if self.static_window:
            return sum(n for _, n in table.get(tenant, []))
        keep = [(t, n) for t, n in table.get(tenant, []) if now - t < self.window_s]
        table[tenant] = keep
        return sum(n for _, n in keep)

    def used_chars(self, tenant, now=None):
        return self._window_sum(self._used_chars, tenant, now or time.time())

    def used_tokens(self, tenant, now=None):
        return self._window_sum(self._used_tokens, tenant, now or time.time())

    def _charge(self, table, tenant, n):
        with self._lock:
            table.setdefault(tenant, []).append((time.time(), n))

    def charge_chars(self, tenant, n):
        self._charge(self._used_chars, tenant, n)

    def charge_tokens(self, tenant, n):
        self._charge(self._used_tokens, tenant, n)


def upstream_tokenize(policy, text):
    """Token count of a text from the upstream server's own tokenizer (0 on failure)."""
    req = urllib.request.Request(policy.upstream + "/tokenize",
                                 data=json.dumps({"content": text}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return len(json.loads(r.read()).get("tokens") or [])
    except (urllib.error.URLError, OSError, ValueError):
        return 0


class _Handler(BaseHTTPRequestHandler):
    policy: Policy = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):          # quiet
        pass

    def _send(self, status, obj, rule=None, tenant=None, extra=None):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        if rule:
            self.send_header("X-Gateway-Rule", rule)
        self.end_headers()
        self.wfile.write(body)
        p = self.policy
        if p.log_path or p.log:
            line = {"t": round(time.time(), 3), "tenant": tenant, "path": self.path,
                    "status": status, "rule": rule}
            line.update(extra or {})
            entry = json.dumps(line)
            p.log.append(entry)
            if p.log_path:
                with p._lock, open(p.log_path, "a") as f:
                    f.write(entry + "\n")

    def _deny(self, status, rule, msg, tenant=None, **extra):
        self._send(status, {"error": {"code": status, "message": msg, "type": "gateway_" + rule}},
                   rule, tenant, extra)

    def do_GET(self):
        if self.path.split("?")[0] == "/healthz":
            return self._send(200, {"ok": True})
        self._deny(404, "path", f"{self.command} {self.path} is not exposed by the gateway")

    def do_POST(self):
        p = self.policy
        auth = self.headers.get("Authorization", "")
        key = auth[7:] if auth.startswith("Bearer ") else ""
        tenant = p.tenants.get(key)
        if tenant is None:
            return self._deny(401, "auth", "unknown or missing tenant key")
        path = self.path.split("?")[0]
        if (self.command, path) not in ALLOW:
            return self._deny(404, "path", f"{self.command} {path} is not exposed by the gateway",
                              tenant)
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            req = json.loads(raw or b"{}")
        except ValueError:
            return self._deny(400, "body", "body is not JSON", tenant)
        messages = req.get("messages") or []
        prompt_text = " ".join(str(m.get("content", "")) for m in messages)
        asked = req.get("max_tokens")

        # ---- input-token validation (token modes, or any mode with a prompt cap)
        prompt_tokens = 0
        if p.mode != "chars" or p.max_prompt_tokens:
            prompt_tokens = upstream_tokenize(p, prompt_text)
        base = {"prompt_chars": len(prompt_text), "prompt_tokens": prompt_tokens,
                "tagged": bool(p.marker) and p.marker in prompt_text}
        if p.max_prompt_tokens and prompt_tokens > p.max_prompt_tokens:
            return self._deny(413, "prompt_too_long",
                              f"prompt is {prompt_tokens} tokens; the gateway allows "
                              f"{p.max_prompt_tokens}", tenant, **base)

        # ---- output clamp
        max_tokens = asked
        if p.clamp is not None:
            max_tokens = min(asked, p.clamp) if isinstance(asked, int) else p.clamp

        # ---- quota. With preflight (token mode) the estimate is RESERVED under the lock before
        # the request is forwarded, so concurrent requests cannot each spend the same budget;
        # the reservation is replaced by the actual usage after the reply. The estimate adds a
        # small pad for the chat template, which the gateway cannot tokenize itself. Without
        # preflight, a request is admitted on the tokens already charged plus its own prompt.
        reserved_est = None
        if p.mode == "chars":
            used = p.used_chars(tenant)
            if used + len(prompt_text) > p.chars_per_window:
                return self._deny(429, "chars",
                                  f"tenant {tenant} character quota {p.chars_per_window}/"
                                  f"{p.window_s:.0f}s used up", tenant, **base)
        elif p.mode in ("raw_tokens", "prompt_tokens") or not p.preflight:
            if p.used_tokens(tenant) + prompt_tokens > p.tokens_per_window:
                return self._deny(429, "tokens",
                                  f"tenant {tenant} token budget {p.tokens_per_window}/"
                                  f"{p.window_s:.0f}s used up", tenant, **base)
        else:
            est = prompt_tokens + p.est_template_pad + (max_tokens if isinstance(max_tokens, int)
                                                        else (p.clamp if p.clamp is not None
                                                              else p.est_output))
            with p._lock:
                held = p._reserved.get(tenant, 0)
                if p.used_tokens(tenant) + held + est > p.tokens_per_window:
                    return self._deny(429, "tokens",
                                      f"tenant {tenant} token budget {p.tokens_per_window}/"
                                      f"{p.window_s:.0f}s used up", tenant, est_tokens=est, **base)
                p._reserved[tenant] = held + est
                reserved_est = est

        # ---- forward
        body = {"model": req.get("model"), "messages": messages}
        if req.get("temperature") is not None:
            body["temperature"] = req.get("temperature")
        if isinstance(max_tokens, int):
            body["max_tokens"] = max_tokens
        up = urllib.request.Request(p.upstream + path, data=json.dumps(body).encode(),
                                    method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(up, timeout=p.upstream_timeout) as r:
                status, text = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read()
        except (urllib.error.URLError, OSError) as e:
            return self._deny(502, "upstream", f"upstream error: {e}", tenant, **base)
        finally:
            if reserved_est is not None:
                with p._lock:
                    p._reserved[tenant] = max(0, p._reserved[tenant] - reserved_est)
        try:
            obj = json.loads(text)
        except ValueError:
            obj = {"error": {"message": text[:200].decode("utf-8", "replace")}}
        u = (obj.get("usage") or {}) if isinstance(obj, dict) else {}
        if p.mode == "chars":
            p.charge_chars(tenant, len(prompt_text))
        elif p.mode == "raw_tokens":
            p.charge_tokens(tenant, prompt_tokens)
        elif p.mode == "prompt_tokens":
            p.charge_tokens(tenant, int(u.get("prompt_tokens") or 0))
        else:
            p.charge_tokens(tenant, int(u.get("total_tokens") or 0))
        self._send(status, obj, None, tenant, dict(base, max_tokens=max_tokens, usage=u))


@contextmanager
def serve_gw(policy, host="127.0.0.1", port=0, quiet=False):
    """Run the gateway in a background thread; yield its base URL; stop it on exit."""
    if port == 0:
        with socket.socket() as s:
            s.bind((host, 0))
            port = s.getsockname()[1]
    handler = type("Handler", (_Handler,), {"policy": policy})
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.daemon_threads = True
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    url = f"http://{host}:{port}"
    if not quiet:
        print(f"[note] {policy.name} {url} (inside this container) -> {policy.upstream} "
              f"mode {policy.mode}" + ("" if policy.mode != "tokens" else
                                       f" (preflight {'on' if policy.preflight else 'off'})"),
              flush=True)
    try:
        yield url
    finally:
        httpd.shutdown()
        httpd.server_close()
