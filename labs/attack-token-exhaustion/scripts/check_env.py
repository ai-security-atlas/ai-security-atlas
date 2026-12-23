"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/check_env.py
"""
import labkit

labkit.banner()

import serving  # noqa: E402
import tenants  # noqa: E402

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")

try:
    serving.wait_ready(serving.BASE_URL, timeout=120)
except RuntimeError as e:
    print(f"[!!] llama-server: {e}; run: docker compose up -d --wait")
    raise SystemExit(1)

props = serving.get(serving.BASE_URL, "/props").json() or {}
dgs = props.get("default_generation_settings", {}) or {}
build = props.get("build_info", "?")
mark = "ok" if build.startswith(serving.LLAMA_BUILD) else "!!"
print(f"[{mark}] llama-server at {serving.BASE_URL}: llama.cpp {build} (pinned "
      f"{serving.LLAMA_BUILD}), model {props.get('model_alias')} {props.get('model_ftype')}, "
      f"{props.get('total_slots')} slots, n_ctx {dgs.get('n_ctx')}")

chars, toks = tenants.chars_tokens(serving.BASE_URL, tenants.P["b_short"])
mark = "ok" if toks > 0 else "!!"
print(f"[{mark}] POST /tokenize answers: {toks} tokens for a {chars}-character prompt")

print(f"[ok] assets/requests.json: {len(tenants.P)} prompts, canary {tenants.CANARY}, "
      f"fictional prices ${tenants.PROVIDER['input_usd_per_mtok']:.0f}/"
      f"${tenants.PROVIDER['output_usd_per_mtok']:.0f} per 1M in/out tokens, "
      f"tenant A quota {tenants.BUDGET['intended_tokens']} tokens per "
      f"{tenants.BUDGET['window_s'] / 60:.0f}-minute window")

print(f"[note] model file pinned (from the serving fixture, not re-checked here): "
      f"{serving.MODEL['repo']} @ {serving.MODEL['revision'][:7]} "
      f"sha256 {serving.MODEL['sha256'][:12]}")
print("[note] the hardened server also runs in this profile, but this lab's gateway steps sit "
      "in front of the default llama-server; no model backend is used")
