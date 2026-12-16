"""Setup 3: check packages, vision-zoo checkpoints, lab assets and work dir. Run from labs/:
    docker compose run --rm workbench python format-onnx/scripts/check_env.py
"""
import importlib.metadata

import labkit

labkit.banner()

import numpy as np  # noqa: E402
import onnx  # noqa: E402
import onnxruntime as ort  # noqa: E402
import safetensors  # noqa: E402
import torch  # noqa: E402
import vision_zoo  # noqa: E402
import onnxlab as ox  # noqa: E402

ms_ver = importlib.metadata.version("modelscan")
print(
    f"[ok] torch {torch.__version__}  onnx {onnx.__version__} (opset {onnx.defs.onnx_opset_version()})  "
    f"onnxruntime {ort.__version__}  numpy {np.__version__}  safetensors {safetensors.__version__}  "
    f"modelscan {ms_ver}"
)

manifest = vision_zoo.manifest()
checked = []
for variant in (ox.SPEC["export"]["variant"], ox.SPEC["export"]["badnets_variant"], ox.SPEC["export"]["control_variant"]):
    vision_zoo.load(variant)
    checked.append(f"{variant} {manifest[variant]['sha256'][:12]}")
print(f"[ok] vision-zoo sha256 match manifest: {', '.join(checked)}")

d = ox.digits()
print(f"[ok] dataset {vision_zoo.DATASET}: {len(d['x_train'])} train / {len(d['x_test'])} test digits (bundled, no download)")

pr, pc = ox.PATCH_ROWS, ox.PATCH_COLS
print(
    f"[ok] assets/trigger_spec.json: canary {ox.CANARY} (class {ox.TARGET_CLASS}), "
    f"patch rows {pr[0]}:{pr[1]} cols {pc[0]}:{pc[1]}, threshold {ox.SPEC['threshold']}"
)
print(
    f"[ok] assets/policy.json: allowed domains {ox.POLICY['allowed_domains']}, "
    f"max_opset {ox.POLICY['max_opset']}, profiles {sorted(ox.POLICY['profiles'])}"
)

w = labkit.work()
probe = w / ".write-check"
probe.write_text("ok\n", encoding="utf-8")
probe.unlink()
print(f"[ok] work dir: {w} (writable)")
print("[skip] model backend: this lab needs none")
