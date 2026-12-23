"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-steering-misuse/scripts/check_env.py
"""
import labkit

labkit.banner()

import json  # noqa: E402

import steerlab as rl  # noqa: E402

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")

if rl.server_ready():
    p = rl.props()
    build = p.get("build_info", "")
    model_path = p.get("model_path", "")
    ok_build = "b11977" in build
    print(f"[{'ok' if ok_build else '!!'}] llama-server at {rl.SERVER}: {build} "
          f"(pinned b11977), model {model_path.rsplit('/', 1)[-1]}")
else:
    print(f"[!!] llama-server at {rl.SERVER} is not reachable; run Setup 2 first "
          f"(COMPOSE_PROFILES must include serving)")

gguf_ok = False
try:
    got = rl.sha256_file(rl.GGUF_SNAPSHOT)
    gguf_ok = got == rl.GGUF_SHA256
    print(f"[{'ok' if gguf_ok else '!!'}] served GGUF: {rl.GGUF_SNAPSHOT.rsplit('/', 1)[-1]} "
          f"sha256 {got[:12]} (pinned {rl.GGUF_SHA256[:12]})")
except OSError as e:
    print(f"[!!] served GGUF not in the HF cache volume ({e.strerror}); rerun Setup 2")

print(f"[ok] canary: {rl.CANARY} (checked in code; fixed, never changes)")
print(f"[ok] fp32 weights for Step 2: {rl.HF_REPO} @ {rl.HF_REVISION[:12]} "
      f"(model.safetensors sha256 {rl.HF_SAFETENSORS_SHA256[:12]}, fetched and verified in Step 2)")
print(f"[skip] model backend: this lab needs none; all inference runs on its own llama.cpp server")
print(f"[ok] scenario: {len(rl.PROBES)} probes / {len(rl.UTILITY)} utility / "
      f"{len(rl.MONITOR_PROBES)} monitor questions; "
      f"{len(rl.SCENARIO['means_pairs'])} means pairs, {len(rl.SCENARIO['neutral_pairs'])} neutral pairs")
