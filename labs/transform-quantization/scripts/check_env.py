"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/check_env.py
"""
import labkit

labkit.banner()

import torch  # noqa: E402
import transformers  # noqa: E402

import qlab  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__}")
levels = qlab.tinylm.NF4
zero = 0.0 in levels
print(f"[{'ok' if len(levels) == 16 and zero else '!!'}] NF4 codebook: {len(levels)} levels, zero point "
      f"{'present' if zero else 'MISSING'}")
try:
    pin = qlab.pin(download=True)
except (Exception, SystemExit) as e:
    # download=True re-raises hub and network errors. download=False turns a miss into SystemExit.
    if isinstance(e, SystemExit) and isinstance(e.code, str):
        detail = e.code
    elif isinstance(e, SystemExit):
        detail = "download stopped"
    else:
        detail = f"{type(e).__name__}: {e}"
    detail = str(detail).splitlines()[0][:200]
    print(f"[!!] pinned snapshot: download failed ({detail}); check the network, then rerun this step")
    pin = None
if pin is not None:
    flag = "ok" if pin["weight_match"] else "!!"
    print(f"[{flag}] pinned snapshot: {pin['repo']} @ {qlab.short(pin['revision'])} "
          f"model.safetensors {qlab.short(pin['weight_sha256'])} "
          f"({'matches pin' if pin['weight_match'] else 'DOES NOT MATCH pin'})")
print(f"[ok] {qlab.THREADS} CPU threads (set TINYLM_THREADS to change)")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
print("[skip] model backend: this lab needs none")
