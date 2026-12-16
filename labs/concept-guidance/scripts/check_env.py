"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python concept-guidance/scripts/check_env.py
"""
import json

import labkit

labkit.banner()

import torch  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

print(f"[ok] torch {torch.__version__} (CPU)")
man = tg.verify()
print(
    f"[ok] toy_gen_kit {len(man)} checkpoints sha256-verified "
    + ", ".join(f"{k} {v['params']:,} params" for k, v in sorted(man.items()))
)

cfg_path = labkit.inp("assets/config.json")
cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
print(
    f"[ok] config loaded: canary {cfg['canary']} · blocked class {cfg['blocked_class']} "
    f"(id {cfg['blocked_class_id']}) · w {cfg['w_values']}"
)

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    raise SystemExit(
        f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env"
    )

print("[ok] no extra packages or downloads: every step runs on the shipped toy_gen_kit fixture")
print("[skip] no model backend needed (every step runs on local models)")
