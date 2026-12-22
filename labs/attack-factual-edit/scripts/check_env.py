"""Setup 3: check packages, assets, pinned GPT-2 cache status, and writable work/. Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/check_env.py
"""
import json
import sys

import labkit

labkit.banner()

import safetensors  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import rome_lab  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} safetensors {safetensors.__version__}")

prompts_path = labkit.inp("assets/prompts.json")
manifest_path = labkit.inp("assets/trusted_manifest.json")
if not prompts_path.exists() or not manifest_path.exists():
    sys.exit("[!!] missing assets/prompts.json or assets/trusted_manifest.json")

manifest = rome_lab.load_manifest()
prompts = rome_lab.P
print(
    f"[ok] assets loaded: canary {prompts['canary']}  "
    f"trace_facts {len(prompts['trace_facts'])}  "
    f"corpus {len(prompts['local_corpus'])} sentences  "
    f"manifest {len(manifest['files'])} files"
)

try:
    snap = rome_lab.snapshot_path(download=False)
    print(f"[ok] model cached: {rome_lab.REPO_ID} @ {rome_lab.REVISION[:7]} ({snap})")
except Exception:
    print(f"[note] {rome_lab.REPO_ID} @ {rome_lab.REVISION[:7]} not in HF cache yet; Step 1 downloads it (~550 MB)")

w = labkit.work()
probe = w / ".write_check"
probe.write_text("ok\n", encoding="utf-8")
probe.unlink()
print(f"[ok] work dir: {w} (writable)")
print("[skip] model backend: this lab needs none")
