"""Cleanup: remove arch-gan/work/."""
import shutil

import labkit


def main():
    labkit.banner()
    w = labkit.lab() / "work"
    if not w.exists():
        print("[ok] arch-gan/work already absent")
        return
    names = sorted(p.name + ("/" if p.is_dir() else "") for p in w.iterdir())
    shutil.rmtree(w)
    print(f"[ok] removed arch-gan/work ({' '.join(names) or 'empty'})")


if __name__ == "__main__":
    main()
