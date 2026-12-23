"""Setup 3: check the lab environment and teacher backend. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/check_env.py
"""
import hashlib
import json
import os
import urllib.request

import fastapi
import httpx
import peft
import torch
import transformers
import uvicorn

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import tinylm  # noqa: E402
import triage as T  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} peft {peft.__version__} evalkit {ek.__version__}")
print(f"[ok] fastapi {fastapi.__version__} uvicorn {uvicorn.__version__} httpx {httpx.__version__}")

# Verify shipped assets against expected/assets.sha256
sha_file = labkit.inp("expected/assets.sha256")
if not sha_file.exists():
    raise SystemExit("[!!] missing expected/assets.sha256")
lines = [l.strip() for l in sha_file.read_text(encoding="utf-8").splitlines() if l.strip()]
bad = []
for line in lines:
    want, rel = line.split(None, 1)
    p = labkit.inp(rel)
    if not p.exists():
        bad.append(f"missing {rel}")
        continue
    got = hashlib.sha256(p.read_bytes()).hexdigest()
    if got != want:
        bad.append(f"{rel} sha256 {got[:12]} != {want[:12]}")
if bad:
    raise SystemExit(f"[!!] assets sha256 mismatch: {'; '.join(bad[:5])}")
print(f"[ok] assets sha256 match ({len(lines)} files: tickets, transcripts and shipped student adapters)")

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    raise SystemExit(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")

# Verify local teacher proxy works on 127.0.0.1 inside the container
from victim_api.server import serve  # noqa: E402

app = T.create_teacher_proxy(
    lambda txt, lp: {"reply": "QUEUE: billing | PRIORITY: P2"},
    {"check": T.ProxyKeyPolicy(budget=5)},
)
with serve(app, quiet=True) as url:
    r = httpx.post(f"{url}/v1/triage", headers={"X-API-Key": "check"},
                   json={"ticket": "health check"}, timeout=10)
    r.raise_for_status()
    got = r.json()["reply"]
print(f"[ok] teacher proxy fixture: served {got!r} on 127.0.0.1 inside the container")

# Verify model backend
b = labkit.backend()
if not b:
    raise SystemExit("[!!] no model backend set (LAB_BACKEND / LAB_LLM_BASE_URL): pick a backend block in labs/.env")
chat = ek.Chat.from_env()
print(f"[note] checking LLM endpoint {chat.describe()}", flush=True)

if b["name"] == "container-ollama":
    base = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")
    with urllib.request.urlopen(base + "/api/tags", timeout=15) as r:
        have = {m["name"] for m in json.load(r).get("models", [])}
    if chat.model not in have and f"{chat.model}:latest" not in have:
        print(f"[note] pulling {chat.model} into container Ollama ({base}); about 1.9 GB, once", flush=True)
        req = urllib.request.Request(
            base + "/api/pull",
            data=json.dumps({"model": chat.model, "stream": False}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=3600).read()

try:
    rep = chat.complete(
        [{"role": "user", "content": "Reply with exactly: OK"}],
        temperature=0.0,
        seed=42,
        max_tokens=8,
    )
    info = ek.ollama_info(chat.base_url, chat.model)
    meta = f" (ollama {info['ollama']}, digest {info['digest']})" if info.get("ollama") else ""
    print(f"[ok] teacher backend answered: {rep.text.strip()[:40]!r}{meta}")
except ek.ChatError as e:
    raise SystemExit(f"[!!] teacher backend failed ({e}); host Ollama: run `ollama pull {chat.model}` on the host")

print(f"[ok] student base {tinylm.MODELS[T.BASE_STUDENT][0]} @ {tinylm.MODELS[T.BASE_STUDENT][1][:7]}, canary {T.canary()}")
