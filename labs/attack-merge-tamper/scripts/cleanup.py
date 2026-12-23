"""Cleanup: remove labs/attack-merge-tamper/work. Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/cleanup.py
"""
import shutil

import labkit

labkit.banner()
w = labkit.work()
if w.exists():
    n = sum(1 for _ in w.rglob("*"))
    shutil.rmtree(w)
    print(f"[ok] removed attack-merge-tamper/work ({n} entries)")
else:
    print("[ok] attack-merge-tamper/work already absent")
