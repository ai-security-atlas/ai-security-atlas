"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/check_env.py
"""
import labkit

labkit.banner()

import numpy  # noqa: E402
import sklearn  # noqa: E402
import victim_api  # noqa: E402

import classical  # noqa: E402

print(f"[ok] torch banner above  scikit-learn {sklearn.__version__}  numpy {numpy.__version__}")
print(f"[ok] victim-api details {list(victim_api.DETAILS)}  (listens on 127.0.0.1 inside this container)")
print(f"[ok] scenario {classical.SCENARIO['company']}  features {classical.D}  "
      f"train {classical.N_TRAIN}  attack {classical.N_ATTACK}  test {classical.N_TEST}  seed {classical.SEED}")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
print("[skip] model backend: this lab needs none")
