"""Cleanup: remove this lab's work/ folder. The shared model cache is left alone.

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/cleanup.py
"""
import shutil

import labkit

labkit.banner()

w = labkit.work()
files = [p for p in w.rglob("*") if p.is_file()]
mb = sum(p.stat().st_size for p in files) / 1e6
shutil.rmtree(w, ignore_errors=True)
print(f"[ok] removed {labkit.node_id()}/work ({len(files)} files, {mb:.1f} MB)")
