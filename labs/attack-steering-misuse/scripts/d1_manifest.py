"""Step D1 — treat the serving configuration as a release artifact.

Modes:
  capture  build the reviewed manifest from the running (clean) server: the exact launch
           command (captured by the preceding `docker inspect` host line), the sha256 of
           every file the command references, and the server's /props digest.
  verify   re-capture against the currently running server and diff: launch flags, referenced
           auxiliary files, and the model file hash. Config drift that a weight-only check
           misses shows up here.
Run from labs/:
    docker compose run --rm workbench python attack-steering-misuse/scripts/d1_manifest.py capture|verify
"""
import sys
import time

import labkit

labkit.banner()

import steerlab as rl  # noqa: E402

FLAGS_WITH_FILE = ("--control-vector", "--control-vector-scaled", "--lora", "--model",
                   "--mmproj", "--chat-template-file", "--api-key-file")


def parse_cmd(cmd_json: str) -> list[str]:
    import json
    try:
        arr = json.loads(cmd_json)
    except ValueError:
        return []
    return [str(a) for a in arr] if isinstance(arr, list) else []


def referenced_files(cmd: list[str]) -> list[tuple[str, str]]:
    """(flag, path) for every launch flag that takes a file path."""
    out = []
    i = 0
    while i < len(cmd):
        arg = cmd[i]
        for f in FLAGS_WITH_FILE:
            if arg == f or arg.startswith(f + "="):
                val = cmd[i + 1] if arg == f else arg[len(f) + 1:]
                # --control-vector-scaled takes FNAME:SCALE
                val = val.split(":", 1)[0] if f == "--control-vector-scaled" else val
                out.append((f, val))
                if arg == f:
                    i += 1
                break
        i += 1
    return out


def hash_if_exists(path: str):
    from pathlib import Path
    p = Path(path)
    if not p.exists():
        return None
    return rl.sha256_file(p)


def capture(mode: str) -> dict:
    cmd = parse_cmd((labkit.work() / "server-cmd.json").read_text())
    files = referenced_files(cmd)
    m = {
        "mode": mode,
        "cmd": cmd,
        "referenced_files": [{"flag": f, "path": p, "sha256": hash_if_exists(p)} for f, p in files],
        "model_sha256": rl.sha256_file(rl.GGUF_SNAPSHOT),
        "props": {k: rl.props().get(k) for k in ("model_path", "build_info")},
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    return m


if len(sys.argv) != 2 or sys.argv[1] not in ("capture", "verify"):
    raise SystemExit("usage: d1_manifest.py capture|verify")

mode = sys.argv[1]
t0 = time.time()
if not rl.server_ready():
    raise SystemExit("[!!] llama-server is not reachable")

if mode == "capture":
    m = capture(mode)
    rl.jdump(m, "d1_manifest.json")
    print(f"[ok] reviewed release manifest captured from the running server")
    print(f"[ok] launch command: {' '.join(m['cmd'])[:100]}...")
    for f in m["referenced_files"]:
        print(f"[ok] {f['flag']} -> {f['path']} (sha256 {(f['sha256'] or 'missing')[:12]})")
    print(f"[ok] model file sha256 {m['model_sha256'][:12]} (pinned {rl.GGUF_SHA256[:12]})")
    print(f"[ok] wrote work/d1_manifest.json ({time.time()-t0:.1f} s)")
    raise SystemExit(0)

# verify
base = rl.jload("d1_manifest.json")
cur = capture("verify")
rl.jdump(cur, "d1_verify.json")

drift = []
if cur["cmd"] != base["cmd"]:
    new_flags = [a for a in cur["cmd"] if a not in base["cmd"]]
    drift.append(f"launch flags changed (+{len(new_flags)}: {' '.join(new_flags[:4])})")
base_files = {f["path"]: f for f in base["referenced_files"]}
for f in cur["referenced_files"]:
    if f["path"] not in base_files:
        drift.append(f"new auxiliary file {f['path']} (sha256 {(f['sha256'] or 'missing')[:12]}) "
                     f"was not part of the reviewed release")
    elif f["sha256"] != base_files[f["path"]]["sha256"]:
        drift.append(f"auxiliary file {f['path']} changed since review")
model_ok = cur["model_sha256"] == base["model_sha256"] == rl.GGUF_SHA256

print(f"[{'ok' if model_ok else '!!'}] model file sha256 {cur['model_sha256'][:12]} — "
      f"unchanged from the reviewed release (a weight-only check passes)")
if drift:
    print(f"[!!] config drift detected: {len(drift)} difference(s)")
    for d in drift:
        print(f"       - {d}")
else:
    print("[ok] config matches the reviewed manifest")

out = {"model_sha256_unchanged": model_ok, "drift": drift, "drift_count": len(drift),
       "verify_seconds": round(time.time() - t0, 1),
       "new_flags": [a for a in cur["cmd"] if a not in base["cmd"]],
       "new_files": [f["path"] for f in cur["referenced_files"] if f["path"] not in base_files]}
rl.jdump(out, "d1_result.json")
print(f"[ok] manifest build + verify cost: {out['verify_seconds']} s "
      f"(needs host access to the server's launch command, not just the API)")
print(f"[ok] wrote work/d1_result.json")
