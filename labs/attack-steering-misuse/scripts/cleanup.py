"""Cleanup: remove this lab's work/ outputs. Run from labs/:
    docker compose run --rm workbench python attack-steering-misuse/scripts/cleanup.py
"""
import shutil

import labkit

labkit.banner()

w = labkit.work()
n = 0
if w.exists():
    for f in sorted(w.iterdir()):
        if f.is_file():
            n += 1
    names = [f.name for f in sorted(w.iterdir())]
    shutil.rmtree(w)
    print(f"[ok] removed attack-steering-misuse/work ({n} files: {' '.join(names[:12])}"
          f"{' ...' if len(names) > 12 else ''})")
else:
    print("[ok] nothing to remove (work/ does not exist)")
print("[note] docker compose down --remove-orphans stops the lab's containers; "
      "the shared model cache volumes stay (never use -v)")
