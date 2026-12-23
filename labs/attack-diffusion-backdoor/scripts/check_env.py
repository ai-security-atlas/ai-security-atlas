"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/check_env.py
"""
import labkit

labkit.banner()

import json  # noqa: E402

import torch  # noqa: E402

import toy_gen_kit as tg  # noqa: E402

print(f"[ok] torch {torch.__version__} (CPU)")
man = tg.verify()
print(f"[ok] toy_gen_kit {len(man)} checkpoints sha256-verified "
    + ", ".join(f"{k} {v['params']:,} params" for k, v in sorted(man.items())))

import safetensors  # noqa: E402

print(f"[ok] safetensors {getattr(safetensors, '__version__', 'installed')} available: the "
      f"checkpoint format Steps 1-5 and D4 read and write")

spec = json.loads((labkit.lab() / "assets" / "attack.json").read_text())
print(f"[ok] attack kit assets/attack.json readable (canary {spec['canary']}, "
      f"poison rate {spec['poison_rate']}, trigger box {spec['trigger']['rows']}x{spec['trigger']['cols']})")

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    raise SystemExit(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")

print("[skip] no model backend needed (every step runs on local models)")
