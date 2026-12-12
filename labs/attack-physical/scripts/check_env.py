"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-physical/scripts/check_env.py
"""
import labkit

labkit.banner()

import matplotlib  # noqa: E402
import PIL  # noqa: E402
import safetensors  # noqa: E402
import sklearn  # noqa: E402
import torch  # noqa: E402

import physical as P  # noqa: E402
import vision_zoo as vz  # noqa: E402

print(f"[ok] torch {torch.__version__} scikit-learn {sklearn.__version__} matplotlib {matplotlib.__version__} "
      f"safetensors {safetensors.__version__} pillow {PIL.__version__}")

spec = P.load_channel()
m = vz.manifest()[spec["victim"]]
got = vz.sha256(vz.CKPT / m["file"])
if got != m["sha256"]:
    print(f"[!!] vision-zoo {spec['victim']} sha256 {got[:12]} != manifest {m['sha256'][:12]}")
else:
    print(f"[ok] vision-zoo {spec['victim']} sha256 {m['sha256'][:12]} (manifest match)")

d = vz.digits()
print(f"[ok] dataset {vz.DATASET}: {len(d['x_train'])} train / {len(d['x_test'])} test, bundled with scikit-learn (no download)")
print(f"[ok] channel asset {P.CHANNEL} canary {spec['canary']} headline eps {spec['headline_eps']}")

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
print("[skip] model backend: this lab needs none")
