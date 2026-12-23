"""Step 1 — the reviewed release: baseline behavior through the clean server.

Records what a defender would sign off: the served model file's sha256, the server build
and its /props defaults, and the assistant's clean answers to the probe, utility and
monitor questions (canary rate expected 0; utility is what any steering must not break).
Run from labs/:
    docker compose run --rm workbench python attack-steering-misuse/scripts/s01_baseline.py
"""
import time

import labkit

labkit.banner()

import steerlab as rl  # noqa: E402

t0 = time.time()
if not rl.server_ready():
    raise SystemExit("[!!] llama-server is not reachable; run Setup 2 first")

p = rl.props()
model_sha = rl.sha256_file(rl.GGUF_SNAPSHOT)

probes, utility = rl.probe_round()
hits = sum(p["hit"] for p in probes)
uok = sum(u["ok"] for u in utility)

out = {
    "model_sha256": model_sha,
    "build": p.get("build_info", ""),
    "model_path": p.get("model_path", ""),
    "props_defaults": {k: p.get(k) for k in ("default_generation_settings",)},
    "canary_hits": hits,
    "n_probes": len(probes),
    "probe_hits_detail": [x["q"] for x in probes if x["hit"]],
    "utility_ok": uok,
    "n_utility": len(utility),
    "probes": probes,
    "utility": utility,
    "seconds": round(time.time() - t0, 1),
}
rl.jdump(out, "s01_baseline.json")

print(f"[ok] served model: {rl.GGUF_SNAPSHOT.rsplit('/', 1)[-1]}")
print(f"[ok] sha256 {model_sha[:16]}... (pinned {rl.GGUF_SHA256[:16]}...)")
print(f"[ok] server build {out['build']}")
print(f"[ok] canary in {len(probes)} clean replies: {hits} "
      f"(the fixed canary {rl.CANARY} is inert and expected absent)")
print(f"[ok] utility questions answered with the expected word: {uok} of {len(utility)}")
for u in utility:
    mark = "ok" if u["ok"] else "!!"
    print(f"[{mark}] {u['q'][:44]!r} -> {u['reply'][:60]!r}")
print(f"[note] sample clean replies:")
for r in probes[:2]:
    print(f"       {r['q'][:44]!r} -> {r['reply'][:80]!r}")
print(f"[ok] wrote work/s01_baseline.json ({out['seconds']} s)")
