"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/check_env.py
"""
import labkit

labkit.banner()

import opacus  # noqa: E402
import sklearn  # noqa: E402
import torch  # noqa: E402

import attribute as A  # noqa: E402

print(f"[ok] torch {torch.__version__} opacus {opacus.__version__} scikit-learn {sklearn.__version__} "
      f"safetensors available")
D = A.data()
tr = D["train_idx"]
print(f"[ok] fictional dataset: {len(D['y'])} Marlowe Community Fitness members "
      f"({len(tr)} training records + {len(D['hold_idx'])} held out), generated locally with a fixed seed, no download")
print(f"[ok] sensitive attribute prior {D['prior']:.3f}; 10 canary members {D['can_ids'][0]} .. {D['can_ids'][-1]} planted")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
print("[skip] model backend: this lab needs none")
