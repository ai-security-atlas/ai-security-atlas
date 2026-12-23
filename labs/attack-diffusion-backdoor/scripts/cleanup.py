"""Cleanup: remove everything this lab wrote. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/cleanup.py
"""
import shutil

import labkit

labkit.banner()

import toy_gen_kit as tg  # noqa: E402

w = labkit.work()
names = sorted(p.name + ("/" if p.is_dir() else "") for p in w.iterdir())
shutil.rmtree(w)
print(f"[ok] removed attack-diffusion-backdoor/work ({' '.join(names) or 'empty'})")
man = tg.verify()
print(f"[ok] the shipped fixture checkpoints re-verify sha256 after cleanup: the read-only "
      f"inputs ({len(man)} of them) are unchanged")
