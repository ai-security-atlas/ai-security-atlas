"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-rag-poison/scripts/check_env.py
"""
import json
import os
import time
import urllib.request

import labkit

labkit.banner()

import kb  # noqa: E402

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")

h, err = None, None
for _ in range(12):
    try:
        h = kb.get("/healthz")
        break
    except (OSError, SystemExit) as e:
        err = e
        time.sleep(2.5)
if h is None:
    raise SystemExit(f"[!!] atlas-app unreachable at {kb.URL} ({err}); is rag-agent in COMPOSE_PROFILES and did "
                     "`docker compose up -d` start it?")
rag = h.get("rag")
if not rag:
    raise SystemExit(f"[!!] atlas-app {h['version']} has no RAG support")
if not rag["ready"]:
    raise SystemExit(f"[!!] atlas-app RAG index not built: {rag['error']}")
mine = (h.get("plugins") or {}).get("attack-rag-poison")
if not mine:
    errs = [e["error"] for e in h.get("plugin_errors", []) if e["lab"] == "attack-rag-poison"]
    raise SystemExit("[!!] the attack-rag-poison plug-in is not loaded: "
                     + (errs[0] if errs else "atlas-app does not see labs/"))
print(f"[ok] plug-in attack-rag-poison: profiles {' '.join(mine['profiles'])}; "
      f"collections {' '.join(mine['collections'])}")
others = sorted(k for k in (h.get("plugins") or {}) if k != "attack-rag-poison")
print(f"[note] other plug-ins also loaded: {' '.join(others) if others else 'none'}")
sizes = rag.get("collections") or {}
print("[ok] collections (chunks): " + " ".join(f"{c} {sizes.get(c, '?')}" for c in mine["collections"]))
if h["backend"] == "none" or not h["base_url"]:
    raise SystemExit("[!!] atlas-app has no model backend: this lab needs one")
print(f"[note] atlas-app model backend: {h['backend']} {h['base_url']} model {h['chat_model']}", flush=True)

if h["backend"] == "container-ollama":
    base = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")
    with urllib.request.urlopen(base + "/api/tags", timeout=15) as r:
        have = {m["name"] for m in json.load(r).get("models", [])}
    if h["chat_model"] not in have and h["chat_model"] + ":latest" not in have:
        print(f"[note] pulling {h['chat_model']} into container Ollama ({base})", flush=True)
        req = urllib.request.Request(base + "/api/pull",
                                     data=json.dumps({"model": h["chat_model"], "stream": False}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=3600).read()

q = kb.by_id()["badge"]
reply, info, ms = kb.chat("ragpoison-clean", q["text"], max_tokens=40)
print(f"[ok] {h['chat_model']} answers through atlas-app: {kb.short(reply, 60)!r} (correct: {kb.grade(reply, q)['correct']})")
labkit.out("check_env.json").write_text(json.dumps({"model": h["chat_model"], "backend": h["backend"],
                                                    "profiles": mine["profiles"],
                                                    "collections": mine["collections"]}, indent=1) + "\n")
