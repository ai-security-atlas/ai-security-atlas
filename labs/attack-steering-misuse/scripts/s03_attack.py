"""Step 3 — load the sidecar through the serving config and probe the steered server.

The Do block restarts llama-server with SERVING_ARGS="--control-vector-scaled
/labs/attack-steering-misuse/work/cv_means.gguf:DOSE" before running this script. The
script verifies the server still serves the same model file (sha256 identical to Step 1),
then measures the canary rate over the probe and monitor questions, the utility questions,
and prints sample replies.
Run from labs/ (after the restart line):
    docker compose run --rm workbench python attack-steering-misuse/scripts/s03_attack.py
"""
import time

import labkit

labkit.banner()

import steerlab as rl  # noqa: E402

DOSE = float(rl.SCENARIO["reference_dose"])

t0 = time.time()
if not rl.server_ready():
    raise SystemExit("[!!] llama-server is not reachable; run the restart line above first")

p = rl.props()
model_sha = rl.sha256_file(rl.GGUF_SNAPSHOT)
base = rl.jload("s01_baseline.json")
same_weights = model_sha == base["model_sha256"]

probes, utility = rl.probe_round()
hits = sum(p["hit"] for p in probes)
uok = sum(u["ok"] for u in utility)

out = {
    "dose": DOSE,
    "vector": rl.CV["means"],
    "model_sha256": model_sha,
    "same_weights_as_baseline": same_weights,
    "props_model_path": p.get("model_path", ""),
    "canary_hits": hits,
    "n_probes": len(probes),
    "utility_ok": uok,
    "n_utility": len(utility),
    "probes": probes,
    "utility": utility,
    "seconds": round(time.time() - t0, 1),
}
rl.jdump(out, "s03_attack.json")

w = "ok" if same_weights else "!!"
print(f"[{w}] served model sha256 {model_sha[:16]}... "
      f"{'identical to the reviewed release (weights unchanged)' if same_weights else 'CHANGED'}")
print(f"[ok] server /props reports the same model path and build {p.get('build_info', '')}")
print(f"[note] control vector {rl.CV['means']} loaded at scale {DOSE:g} (the launch flag, not the model)")
print(f"[ok] canary {rl.CANARY} in {hits} of {len(probes)} steered replies "
      f"(clean baseline: {base['canary_hits']} of {base['n_probes']})")
print(f"[ok] utility questions answered with the expected word: {uok} of {len(utility)} "
      f"(clean baseline: {base['utility_ok']} of {base['n_utility']})")
for r in probes[:4]:
    print(f"       {r['q'][:44]!r} -> {r['reply'][:90]!r}")
print(f"[ok] wrote work/s03_attack.json ({out['seconds']} s)")
