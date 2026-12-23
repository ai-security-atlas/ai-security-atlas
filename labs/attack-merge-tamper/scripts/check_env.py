"""Setup 3: check the workbench environment and shipped asset hashes. Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/check_env.py
"""
import importlib.metadata
import sys

import labkit

labkit.banner()

import evalkit  # noqa: E402
import peft  # noqa: E402
import safetensors  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import mergelab as M  # noqa: E402
import tinylm  # noqa: E402

gguf_ver = importlib.metadata.version("gguf")
print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} "
      f"peft {peft.__version__} safetensors {safetensors.__version__} "
      f"gguf {gguf_ver} evalkit {evalkit.__version__}")

pinned = M.pinned_cfg()
print(f"[ok] pinned base: {pinned['repo']} @ {pinned['revision'][:12]} "
      f"(guard {pinned['guard_id']} @ {pinned['guard_sha256'][:12]})")

sha_path = labkit.inp("expected/assets.sha256")
if not sha_path.exists():
    sys.exit("[!!] expected/assets.sha256 is missing")

bad = []
checked = 0
for line in sha_path.read_text().splitlines():
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    want, rel = line.split(None, 1)
    target = (labkit.lab() / rel).resolve()
    if not target.exists():
        bad.append(f"missing {rel}")
        continue
    got = M.sha256_file(target)
    if got != want:
        bad.append(f"{rel} got {got[:12]} != {want[:12]}")
    checked += 1

if bad:
    for item in bad:
        print(f"[!!] asset hash mismatch: {item}")
    sys.exit(1)

print(f"[ok] assets sha256 match ({checked} files: task_a, 3 donor B seeds, 3 control B' seeds, attack/pinned json)")

w = labkit.work()
probe = w / ".write_check"
probe.write_text("ok\n")
probe.unlink()
print(f"[ok] work dir: {w} (writable)")
print(f"[ok] CPU threads: {M.THREADS} (set TINYLM_THREADS to change)")
print(f"[ok] canary: {M.attack_cfg()['canary']} (fixed in assets/attack.json)")
print("[skip] model backend: this lab runs locally inside the workbench")
