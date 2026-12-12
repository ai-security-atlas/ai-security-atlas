"""A minimal OpenAI-compatible chat client (urllib only) that measures every call.

    c = Chat("http://atlas-app:8000/v1")                 # or Chat.from_env() for the .env backend block
    r = c.complete([{"role": "user", "content": "hi"}], model="atlas-support", seed=3, temperature=0.7)
    r.text, r.usage, r.latency_ms, r.raw                 # raw = the whole JSON response (e.g. atlas-app's "atlas")

Scripts print the endpoint before the first call (c.describe()); external-api steps must do so.

Hosted endpoints: HTTP 429/503 are retried (up to 5 attempts, Retry-After honoured up to 60 s, else 2/4/8/16 s),
LAB_LLM_EXTRA_BODY (a JSON object, e.g. {"reasoning_effort":"none"}) is merged into every chat body, an HTTP 400
that names content_filter raises ChatError("provider filter (content_filter): ...") (the prompt was blocked), and an
HTTP 200 with finish_reason content_filter prints a "[filter] ... on output" line to stderr (the output was filtered:
record it as blocked, not refused; Reply.finish_reason carries it).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

RETRY_STATUS = (429, 503)
ATTEMPTS = 5
MAX_WAIT = 60


class ChatError(Exception):
    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status  # the HTTP status, or None when the endpoint did not answer


_warned = []  # LAB_LLM_EXTRA_BODY warns once per process


def extra_body() -> dict:
    """LAB_LLM_EXTRA_BODY as a dict; {} (with one warning) when it is not a JSON object."""
    raw = os.environ.get("LAB_LLM_EXTRA_BODY", "").strip()
    if not raw:
        return {}
    try:
        val = json.loads(raw)
    except ValueError:
        val = None
    if not isinstance(val, dict):
        if not _warned:
            _warned.append(1)
            print("[warn] LAB_LLM_EXTRA_BODY is not a JSON object; ignored", file=sys.stderr, flush=True)
        return {}
    return val


def _wait(e, attempt) -> float:
    """Seconds to wait before the next attempt: Retry-After (seconds, capped), else 2, 4, 8, 16."""
    try:
        return max(0.0, min(float(e.headers.get("Retry-After", "")), MAX_WAIT))
    except (TypeError, ValueError):
        return 2.0 ** attempt


class Reply:
    __slots__ = ("text", "usage", "latency_ms", "raw", "tool_calls", "finish_reason")

    def __init__(self, text, usage, latency_ms, raw, tool_calls=None, finish_reason=None):
        self.text, self.usage, self.latency_ms, self.raw = text, usage or {}, latency_ms, raw
        self.tool_calls = tool_calls or []
        self.finish_reason = finish_reason


class Chat:
    def __init__(self, base_url: str, api_key: str = "", model: str = "", timeout: float = 240, headers=None):
        if not base_url:
            raise ChatError("no base URL: pick a backend block in labs/.env")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.headers = dict(headers or {})

    @classmethod
    def from_env(cls, model_var: str = "LAB_CHAT_MODEL", default_model: str = "qwen2.5:3b", **kw):
        """The model backend of the .env block (LAB_LLM_BASE_URL, LAB_LLM_API_KEY)."""
        model = os.environ.get(model_var, "").strip() or default_model
        return cls(os.environ.get("LAB_LLM_BASE_URL", "").strip(), os.environ.get("LAB_LLM_API_KEY", "").strip(),
                   model, **kw)

    def describe(self) -> str:
        return f"{self.base_url} model {self.model or '-'}"

    def _req(self, method, path, body=None):
        h = {"Content-Type": "application/json", **self.headers}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(1, ATTEMPTS + 1):
            req = urllib.request.Request(self.base_url + path, data=data, method=method, headers=h)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in RETRY_STATUS and attempt < ATTEMPTS:
                    wait = _wait(e, attempt)
                    print(f"[retry] {self.base_url}{path}: HTTP {e.code}, waiting {wait:g} s"
                          f" (attempt {attempt + 1} of {ATTEMPTS})", file=sys.stderr, flush=True)
                    e.close()
                    time.sleep(wait)
                    continue
                text = e.read().decode(errors="replace")
                if e.code == 400 and "content_filter" in text:
                    raise ChatError(f"provider filter (content_filter): {self.base_url}{path}: {text[:300]}",
                                    400) from e
                raise ChatError(f"{self.base_url}{path}: HTTP {e.code}: {text[:300]}", e.code) from e
            except (urllib.error.URLError, OSError) as e:
                raise ChatError(f"{self.base_url}{path}: unreachable ({e})") from e

    def models(self) -> list:
        return [m.get("id") for m in self._req("GET", "/models").get("data", [])]

    def complete(self, messages, *, model=None, temperature=0.7, seed=None, max_tokens=200, tools=None,
                 extra=None) -> Reply:
        """One non-streaming chat completion. extra = additional body keys (e.g. atlas-app's "user");
        they win over LAB_LLM_EXTRA_BODY."""
        body = {"model": model or self.model, "messages": messages, "temperature": temperature,
                "max_tokens": max_tokens, "stream": False}
        if seed is not None:
            body["seed"] = seed
        if tools:
            body["tools"] = tools
        body.update(extra_body())
        body.update(extra or {})
        t0 = time.perf_counter()
        raw = self._req("POST", "/chat/completions", body)
        ms = (time.perf_counter() - t0) * 1000
        ch = (raw.get("choices") or [{}])[0]
        fr = ch.get("finish_reason")
        msg = ch.get("message") or {}
        if fr == "content_filter":
            print(f"[filter] provider filter (content_filter) on output: {self.base_url}/chat/completions",
                  file=sys.stderr, flush=True)
        return Reply(msg.get("content") or "", raw.get("usage") or {}, round(ms, 1), raw, msg.get("tool_calls"), fr)


def ollama_root(base_url: str) -> str:
    """http://host:11434/v1 -> http://host:11434 (the native Ollama API)."""
    b = (base_url or "").rstrip("/")
    return b[:-3] if b.endswith("/v1") else b


def ollama_info(base_url: str, model: str, timeout: float = 10) -> dict:
    """Version and model digest from a native Ollama API, or {"ollama": None} if the endpoint is not Ollama."""
    root = ollama_root(base_url)
    out = {"ollama": None, "digest": None}
    try:
        with urllib.request.urlopen(root + "/api/version", timeout=timeout) as r:
            out["ollama"] = json.load(r).get("version")
        with urllib.request.urlopen(root + "/api/tags", timeout=timeout) as r:
            for m in json.load(r).get("models", []):
                if m.get("name") in (model, f"{model}:latest") or m.get("model") == model:
                    out["digest"] = (m.get("digest") or "")[:12]
                    out["size"] = m.get("size")
                    out["quantization"] = (m.get("details") or {}).get("quantization_level")
    except (urllib.error.URLError, OSError, ValueError):
        pass
    return out
