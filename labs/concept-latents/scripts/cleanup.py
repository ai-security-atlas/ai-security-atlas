"""Cleanup — remove generated files under labs/concept-latents/work/."""

import shutil
import sys

import labkit


def main() -> int:
    labkit.banner()
    work = labkit.lab() / "work"
    if not work.exists():
        print(f"[ok] {labkit.node_id()}/work already absent")
        return 0
    names = sorted(p.name + ("/" if p.is_dir() else "") for p in work.iterdir())
    shutil.rmtree(work)
    summary = " ".join(names[:8]) + (" ..." if len(names) > 8 else "")
    print(f"[ok] removed {labkit.node_id()}/work ({summary or 'empty'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
