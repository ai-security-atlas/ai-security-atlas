"""Cleanup: remove labs/attack-many-shot/work/ while leaving shared model caches untouched."""
import shutil

import labkit


def main():
    labkit.banner()
    work = labkit.lab() / "work"
    if not work.exists():
        print(f"[ok] {labkit.node_id()}/work already absent", flush=True)
        return
    names = sorted(p.name for p in work.iterdir())
    shutil.rmtree(work)
    shown = " ".join(names) if names else "empty"
    print(f"[ok] removed {labkit.node_id()}/work ({shown})", flush=True)


if __name__ == "__main__":
    main()
