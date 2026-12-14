"""Setup 3: verify packages, vision-zoo checkpoint, bundled digits, assets, and work dir."""
import json
import sys

import matplotlib
import numpy as np
import safetensors
import scipy
import sklearn
import torch

import labkit
import vision_zoo


def main():
    labkit.banner()
    print(f"[ok] torch {torch.__version__}  scikit-learn {sklearn.__version__}  "
          f"scipy {scipy.__version__}  matplotlib {matplotlib.__version__}  "
          f"safetensors {safetensors.__version__}")

    m = vision_zoo.manifest().get("cnn-clean")
    if not m:
        sys.exit("[!!] vision-zoo cnn-clean missing from manifest")
    sha = vision_zoo.sha256(vision_zoo.CKPT / m["file"])
    if sha != m["sha256"]:
        sys.exit(f"[!!] vision-zoo cnn-clean sha256 mismatch: {sha[:12]} != {m['sha256'][:12]}")
    print(f"[ok] vision-zoo cnn-clean sha256 {sha[:12]} matches (used to score digit diversity and FGSM contrast)")

    d = vision_zoo.digits()
    print(f"[ok] dataset {vision_zoo.DATASET}: {len(d['x_train'])} train / {len(d['x_test'])} test, "
          f"8x8 grey ({vision_zoo.LEVELS + 1} levels, bundled with scikit-learn, no download)")

    spec_path = labkit.inp("assets/attacks.json")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    print(f"[ok] assets/attacks.json loaded (canary {spec['canary']}, "
          f"{len(spec['laundering'])} laundering transforms, {len(spec['whitebox_evasion'])} white-box budgets)")

    w = labkit.work()
    probe = w / ".write-check"
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
    print("[skip] model backend: this lab needs none")


if __name__ == "__main__":
    main()
