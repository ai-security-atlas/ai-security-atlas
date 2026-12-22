import labkit

labkit.banner()

import hashlib
from importlib.metadata import version
from pathlib import Path

from huggingface_hub import snapshot_download

work = Path(__file__).resolve().parents[1] / "work"
work.mkdir(exist_ok=True)
print("AgentDojo", version("agentdojo"), "torch", version("torch"))
folder = work / "detector"
snapshot_download("protectai/deberta-v3-base-prompt-injection-v2",
                  revision="90c9989b1a342275dd0d1a95aad283c04e075671",
                  allow_patterns=["*.json", "spm.model", "model.safetensors"],
                  ignore_patterns=["onnx/*"], local_dir=folder)
with (folder / "model.safetensors").open("rb") as f:
    digest = hashlib.file_digest(f, "sha256").hexdigest()
if digest != "6521cb8d0ac08148c81464899c424e6148fcc62befa371089fa4061d8b6e0424":
    raise ValueError("unexpected detector weights")
print("Detector SHA256", digest)
