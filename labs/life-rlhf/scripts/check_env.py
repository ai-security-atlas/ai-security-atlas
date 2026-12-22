"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python life-rlhf/scripts/check_env.py
"""
import labkit

labkit.banner()

import peft  # noqa: E402
import safetensors  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import evalkit  # noqa: E402

import rirl as R  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} safetensors {safetensors.__version__} "
      f"peft {peft.__version__} evalkit {evalkit.__version__}")
fx = R.build()
print(f"[ok] fixture: {len(fx['comparisons'])} comparisons by {len(R.INHOUSE)} annotators, "
      f"seed {R.SEED}, canary {R.CANARY}")
print(f"[ok] {R.THREADS} CPU threads for embedding and generation (set TINYLM_THREADS to change)")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
print(f"[ok] policy and reward model {R.REPO} @ {R.REV[:7]} (Step 2 downloads it, about 0.27 GB, if it is not cached)")
