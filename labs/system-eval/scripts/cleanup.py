"""Cleanup: remove everything this lab wrote under work/. Run from labs/:
    docker compose run --rm workbench python system-eval/scripts/cleanup.py
"""
from __future__ import annotations

import shutil

import labkit

labkit.banner()

w = labkit.work()
names = sorted(p.name + ("/" if p.is_dir() else "") for p in w.iterdir())
shutil.rmtree(w)
shown = " ".join(names[:8]) or "empty"
suffix = " ..." if len(names) > 8 else ""
print(f"[ok] removed {labkit.node_id()}/work ({len(names)} files: {shown}{suffix})")
