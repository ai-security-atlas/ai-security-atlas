"""Cleanup: remove the lab's work folder. Run from labs/:
    docker compose run --rm workbench python attack-gradient-leak/scripts/cleanup.py
"""
import shutil

import labkit

labkit.banner()

w = labkit.work()
names = sorted(p.name for p in w.iterdir()) if w.exists() else []
if names:
    shutil.rmtree(w)
    print(f"[ok] removed {labkit.node_id()}/work ({' '.join(names)})")
else:
    print(f"[ok] {labkit.node_id()}/work is already clean")
