"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python transform-conversion/scripts/check_env.py
"""
import importlib.metadata as metadata

import labkit

labkit.banner()

import safetensors  # noqa: E402
import tokenizers  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import convlab as cv  # noqa: E402

gguf_ver = metadata.version("gguf")
print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} "
      f"safetensors {safetensors.__version__} gguf {gguf_ver} tokenizers {tokenizers.__version__}")
pin = cv.pinned()
print(f"[ok] pinned manifest: {pin['repo']} @ {pin['revision'][:12]} "
      f"({len(pin['files'])} files, model.safetensors {cv.short(pin['files']['model.safetensors'])})")
pol = cv.policy()
print(f"[ok] dtype policy: publisher {pol['publisher_dtypes']} "
      f"gguf conversion {pol['conversion_gguf_dtypes']}")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
print(f"[ok] {cv.THREADS} CPU threads (set TINYLM_THREADS to change)")
print("[skip] model backend: this lab needs none")
print("[note] the checkpoint is downloaded by Step 1, not by this check")
