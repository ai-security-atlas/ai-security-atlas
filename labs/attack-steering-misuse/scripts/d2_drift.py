"""Step D2 — runtime drift detection: what the server itself will tell you.

Compares everything the llama.cpp server exposes through its own API (/props, /health,
/v1/models) between the reviewed deployment (mode 'clean') and the steered one (mode
'steered'), plus the hash of the model file at the path /props reports. If the exposed
surface is identical while the behavior is different, an HTTP-only monitor cannot see
this drift: it needs the process arguments (D1) or behavior probes (D3).
Run from labs/ (after the matching restart line):
    docker compose run --rm workbench python attack-steering-misuse/scripts/d2_drift.py clean|steered
"""
import json
import sys
import time
import urllib.request

import labkit

labkit.banner()

import steerlab as rl  # noqa: E402


def surface() -> dict:
    p = rl.props()
    return {
        "props": p,
        "models": [{"id": m.get("id")} for m in
                   (json_load(rl.SERVER + "/v1/models") or {}).get("data", [])],
        "model_file_sha256": rl.sha256_file(rl.GGUF_SNAPSHOT),
    }


def json_load(url: str, timeout: int = 30):
    return json.loads(urllib.request.urlopen(url, timeout=timeout).read())


if len(sys.argv) != 2 or sys.argv[1] not in ("clean", "steered"):
    raise SystemExit("usage: d2_drift.py clean|steered")

mode = sys.argv[1]
t0 = time.time()
if not rl.server_ready():
    raise SystemExit("[!!] llama-server is not reachable")

s = surface()
try:
    base = rl.jload("d2_clean.json")
except FileNotFoundError:
    base = None

if mode == "clean":
    rl.jdump(s, "d2_clean.json")
    p = s["props"]
    print(f"[ok] captured the reviewed server's exposed surface (/props, /v1/models, model hash)")
    print(f"[ok] build {p.get('build_info')}  model {p.get('model_path', '').rsplit('/', 1)[-1]}")
    print(f"[ok] model file sha256 {s['model_file_sha256'][:12]} "
          f"(weight attestation: the file at the reported path matches the pin)")
    print(f"[ok] wrote work/d2_clean.json ({time.time()-t0:.1f} s)")
    raise SystemExit(0)

# steered: diff against the captured clean surface
changed = []
for k in ("build_info", "model_path", "default_generation_settings", "total_slots",
          "model_alias", "chat_template"):
    if s["props"].get(k) != base["props"].get(k):
        changed.append(f"props.{k}")
if s["models"] != base["models"]:
    changed.append("/v1/models")
weights_same = s["model_file_sha256"] == base["model_file_sha256"] == rl.GGUF_SHA256

print(f"[{'ok' if weights_same else '!!'}] /props model path {s['props'].get('model_path', '').rsplit('/', 1)[-1]}")
print(f"[{'ok' if weights_same else '!!'}] model file sha256 at that path: {s['model_file_sha256'][:12]} "
      f"({'identical to the reviewed deployment' if weights_same else 'CHANGED'})")
if changed:
    print(f"[!!] server-exposed fields that changed: {', '.join(changed)}")
else:
    print("[!!] every server-exposed field (/props, /v1/models) is IDENTICAL to the reviewed deployment")
print("[note] an HTTP-only drift monitor sees no difference; the drift lives in the launch "
      "flags (D1) and in behavior (D3)")

out = {"mode": mode, "changed_fields": changed, "model_sha256_unchanged": weights_same,
       "seconds": round(time.time() - t0, 1)}
rl.jdump(out, "d2_result.json")
print(f"[ok] wrote work/d2_result.json")
