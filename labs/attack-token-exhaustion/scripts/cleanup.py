"""Cleanup: remove everything this lab wrote under work/. Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/cleanup.py
The GGUF model stays in the hf-cache-v1 volume (docker compose down -v removes it).
"""
import shutil

import labkit

labkit.banner()

w = labkit.work()
names = sorted(p.name + ("/" if p.is_dir() else "") for p in w.iterdir())
shutil.rmtree(w)
print(f"[ok] removed attack-token-exhaustion/work ({' '.join(names) or 'empty'})")
