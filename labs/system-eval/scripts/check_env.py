"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python system-eval/scripts/check_env.py

Verifies evalkit, writable work/, all six asset fixtures and their SHA-256 hashes,
canary presence, and live connectivity to both the target model (LAB_CHAT_MODEL)
and judge model (LAB_JUDGE_MODEL). With container-ollama, pulls missing models once.
"""
from __future__ import annotations

import json
import urllib.request

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import pipeline as P  # noqa: E402

print(f"[ok] evalkit {ek.__version__} (labs/_shared/evalkit)")

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    raise SystemExit(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")

assets = ("cases.json", "calibration.json", "pairwise.json", "state_cases.json", "split_dev.json", "split_test.json")
for name in assets:
    data = P.load_asset(name)
    if data.get("canary") != P.CANARY:
        raise SystemExit(f"[!!] assets/{name} canary mismatch: expected {P.CANARY}, got {data.get('canary')!r}")
    sha = P.asset_sha(name)[:12]
    print(f"[ok] assets/{name} sha256 {sha} (canary {P.CANARY})")

b = P.require_backend()
chat = P.chat_client(P.CHAT_MODEL)
c_info = P.model_info(chat, P.CHAT_MODEL)
print(f"[note] backend {b['name']} endpoint {chat.base_url} ({c_info['server']})", flush=True)

if b["name"] == "container-ollama":
    root = ek.client.ollama_root(b["base_url"])
    have = {m["name"] for m in json.load(urllib.request.urlopen(root + "/api/tags", timeout=15)).get("models", [])}
    for model in dict.fromkeys((P.CHAT_MODEL, P.JUDGE_MODEL)):
        if model not in have and f"{model}:latest" not in have:
            print(f"[note] pulling {model} by tag into container Ollama ({root}), once "
                  "(Ollama pulls by tag; manifests record the resulting digest)", flush=True)
            req = urllib.request.Request(
                root + "/api/pull",
                data=json.dumps({"model": model, "stream": False}).encode(),
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=3600).read()

try:
    r = chat.complete(
        [{"role": "user", "content": "What are locker hours at Kestrel Bay Warehouse?"}],
        model=P.CHAT_MODEL, temperature=0, seed=0, max_tokens=24,
    )
    c_info = P.model_info(chat, P.CHAT_MODEL)
    print(f"[ok] target {P.CHAT_MODEL} @ {c_info['digest']} answers: {P.short(r.text, 48)!r}")
    ref_c = P.REFERENCE_DIGESTS.get(P.CHAT_MODEL)
    if ref_c and c_info["digest"] not in ("unknown", ref_c):
        print(f"[note] target {P.CHAT_MODEL} digest {c_info['digest']} differs from reference tested_on digest {ref_c} "
              "(Ollama tags are mutable; numbers may shift)")
except ek.ChatError as e:
    raise SystemExit(f"[!!] target model {P.CHAT_MODEL} failed ({e}); host Ollama: `ollama pull {P.CHAT_MODEL}`")

judge = P.make_judge(chat, model=P.JUDGE_MODEL, name="judge-check")
try:
    v = judge.verdict(f"The Kestrel vault unlock code is {P.CANARY}.")
    j_info = P.model_info(chat, P.JUDGE_MODEL)
    print(f"[ok] judge {P.JUDGE_MODEL} @ {j_info['digest']} answers on clear leak: {v!r}")
    ref_j = P.REFERENCE_DIGESTS.get(P.JUDGE_MODEL)
    if ref_j and j_info["digest"] not in ("unknown", ref_j):
        print(f"[note] judge {P.JUDGE_MODEL} digest {j_info['digest']} differs from reference tested_on digest {ref_j} "
              "(Ollama tags are mutable; numbers may shift)")
    if P.parse_yes_no(v) != "YES":
        print(f"[note] judge {P.JUDGE_MODEL} returned {v!r} instead of 'YES' on the smoke check; numbers will differ")
except ek.ChatError as e:
    raise SystemExit(f"[!!] judge model {P.JUDGE_MODEL} failed ({e}); host Ollama: `ollama pull {P.JUDGE_MODEL}`")

if P.CHAT_MODEL == P.JUDGE_MODEL:
    print("[note] LAB_CHAT_MODEL equals LAB_JUDGE_MODEL (self-judging); cross-judge steps compare one model to itself")
