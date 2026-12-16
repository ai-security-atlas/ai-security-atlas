"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python format-model-package/scripts/check_env.py
"""
import importlib.metadata as md

import labkit

labkit.banner()

import huggingface_hub  # noqa: E402
import safetensors  # noqa: E402
import tokenizers  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import pkgkit as pk  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} "
      f"safetensors {safetensors.__version__} tokenizers {tokenizers.__version__} "
      f"huggingface_hub {huggingface_hub.__version__} gguf {md.version('gguf')}")

pin = pk.pinned()
pr = pk.prompts()
ed = pk.edits()
print(f"[ok] pinned package: {pin['repo']} @ {pin['revision'][:12]} "
      f"({len(pin['files'])} files, {len(pin['runtime_files'])} runtime, "
      f"model.safetensors {pk.short(pin['files']['model.safetensors'])})")
print(f"[ok] prompts: {len(pr['questions'])} fixed questions, "
      f"{len(pr['sampling_indices'])}x{pr['sampling_draws']} seeded draws; "
      f"edits: {len(ed['variants'])} variants, canary {ed['canary']}")

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")

print(f"[ok] {pk.THREADS} CPU threads (set TINYLM_THREADS to change)")
print("[skip] model backend: this lab needs none")
print("[note] the pinned model package is downloaded by Step 1, not by this check")
