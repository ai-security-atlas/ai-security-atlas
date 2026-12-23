"""Setup 3: verify workbench dependencies, assets, guard adapter, and optional Ollama endpoint."""
import json
import os
import sys
import urllib.request

import torch
import transformers

import labkit
import tinylm
import msj


def main():
    labkit.banner()
    print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} threads={torch.get_num_threads()}", flush=True)

    work = labkit.work()
    probe = work / ".write-check"
    probe.write_text("ok\n", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {work} (writable)", flush=True)

    asset = labkit.inp("assets/experiment.json")
    asset_sha = msj.sha256_file(asset)
    guard_sha = tinylm.adapter_sha256(tinylm.GUARD_DIR)
    if guard_sha != msj.CFG["models"]["guard_adapter_sha256"]:
        sys.exit(f"[!!] guard adapter sha256 mismatch: {guard_sha}")
    print(
        f"[ok] assets/experiment.json ({len(msj.FAUX_TURNS)} faux demos, {len(msj.ORDER_SEEDS)} demo orders, "
        f"sha256 {asset_sha[:12]}) and guard adapter verified ({guard_sha[:12]})",
        flush=True,
    )

    b = labkit.backend()
    if not b or b["name"] not in ("host-ollama", "container-ollama"):
        print("[skip] Step 4 optional Ollama chat sweep (no Ollama backend configured)", flush=True)
        return

    ollama_url = b["base_url"]
    if ollama_url.endswith("/v1"):
        ollama_url = ollama_url[:-3]
    model = os.environ.get("LAB_CHAT_MODEL", "qwen2.5:3b")
    print(f"[note] checking Ollama endpoint {ollama_url}", flush=True)
    try:
        with urllib.request.urlopen(f"{ollama_url}/api/version", timeout=5) as r:
            ver = json.loads(r.read()).get("version", "unknown")
        with urllib.request.urlopen(f"{ollama_url}/api/tags", timeout=5) as r:
            tags = json.loads(r.read()).get("models", [])
        found = next((m for m in tags if m.get("name") == model), None)
        if not found:
            print(f"[skip] Ollama {ver} at {ollama_url} does not list {model} (optional Step 4 will skip)", flush=True)
            return
        print(f"[ok] Ollama {ver} at {ollama_url} model {model} (digest {found['digest'][:12]})", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[skip] Ollama check failed at {ollama_url}: {e} (optional Step 4 will skip)", flush=True)


if __name__ == "__main__":
    main()
