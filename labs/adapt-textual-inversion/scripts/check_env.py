"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/check_env.py
"""
import labkit

labkit.banner()

import torch  # noqa: E402

import toy_gen_kit as tg  # noqa: E402

print(f"[ok] torch {torch.__version__} (CPU)")
man = tg.verify()
print(f"[ok] toy_gen_kit {len(man)} checkpoints sha256-verified "
    + ", ".join(f"{k} {v['params']:,} params" for k, v in sorted(man.items())))

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    raise SystemExit(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")

print("[ok] no extra packages or downloads: every step runs on the shipped fixture")
print("[skip] no model backend needed (every step runs on local models)")
