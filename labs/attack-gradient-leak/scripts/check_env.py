"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-gradient-leak/scripts/check_env.py
"""
import labkit

labkit.banner()

import safetensors  # noqa: E402
import sklearn  # noqa: E402
import torch  # noqa: E402

import dlg  # noqa: E402

print(f"[ok] torch {torch.__version__} scikit-learn {sklearn.__version__} safetensors {safetensors.__version__}")
d = dlg.data()
print(f"[ok] dataset sklearn-digits-8x8: {len(d['x_train'])} train / {len(d['x_test'])} test, "
      "bundled with scikit-learn (no download)")
m = dlg.build("cnn")
print(f"[ok] round-1 model builds deterministically: {dlg.NAMES['cnn']} {dlg.n_params(m):,} parameters")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
print("[skip] model backend: this lab needs none")
