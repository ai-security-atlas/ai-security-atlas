# Lab requirements and model backends

Everything runs in Docker. Python, PyTorch and the scanners live in the workbench image, so you need no Python on your host to do the labs.

## Host requirements

| Need | Minimum |
| :--- | :--- |
| Docker | Docker 24 or newer with Compose 2.20.0 or newer (`docker compose version`). Tested with Docker 29.8.2, Compose v5.5.0, OrbStack, macOS 15 arm64. |
| Docker VM memory | 4 GB for the workbench alone (LAB-02 peaks at about 2.2 GiB during PGD), plus about 4 GB if container Ollama runs `qwen2.5vl:3b` alongside. |
| Host RAM | 8 GB minimum, 16 GB recommended. |
| CPU | Any 64-bit CPU (linux/amd64 or linux/arm64 images). Everything is CPU-only in Docker. |

Disk:

| Item | Size | Needed for |
| :--- | :--- | :--- |
| Workbench image `docker.io/alevsk/atlas-workbench:v5` | 2.4 GB on disk; the pull downloads 530 MB (arm64) or 570 MB (amd64) | every lab |
| Ollama image | 7.08 GB on arm64; the amd64 image ships CUDA/ROCm libraries and is larger | backend a only |
| Open WebUI slim image | 904 MB | the `chat` profile |
| Models | `qwen2.5vl:3b` 3.2 GB, `moondream:1.8b` 1.7 GB, SmolVLM-256M 518 MB (HF cache) | labs that use them |

All images are published for linux/amd64 and linux/arm64.

## Pick a model backend

Some labs need no model backend at all (their README says `Model backend: none`). For the others, pick one backend and keep only its block uncommented in `.env`:

| Your machine | Backend |
| :--- | :--- |
| Apple Silicon | b (host Ollama uses Metal; Docker on macOS has no GPU) |
| Linux with an NVIDIA/AMD GPU | b (container Ollama is CPU-only in v1) |
| Linux/Windows CPU only, or CI | a |
| Weak laptop | b with Ollama on a cloud GPU VM, or c with vLLM or a hosted API; see [Running in the cloud](RUNNING-IN-THE-CLOUD.md) |
| No Docker, or a locked-down laptop | the whole lab on a cloud VM or in GitHub Codespaces; see [Running in the cloud](RUNNING-IN-THE-CLOUD.md) |

- **a = container-ollama:** Ollama runs in Docker (profile `ollama`); `docker compose up -d` also pulls the models listed in `LAB_MODELS`.
- **b = host-ollama:** Ollama runs on your host; containers reach it at `host.docker.internal:11434`. The same block serves Ollama on a cloud GPU VM reached through an SSH tunnel.
- **c = external-api:** an OpenAI-compatible endpoint: vLLM on a GPU server you run, or a hosted provider.

Scripts always run in the `workbench` or `sandbox` service. The backend only answers model calls. Each lab's **Run Options** section says which steps call a model and how the lab does on each path.

## Host Ollama (backend b)

- **macOS:** run the Ollama app or `ollama serve`, then pull the models: `ollama pull qwen2.5vl:3b` and `ollama pull moondream:1.8b`. Labs that chat through `atlas-app` (profile `rag-agent`) also need `ollama pull qwen2.5:3b`; LAB-06 Step 4 compares `qwen2.5:1.5b` and `llama3.2:3b` too.
- **Linux:** the installer's systemd unit already binds 11434 on loopback, so `OLLAMA_HOST=0.0.0.0 ollama serve` fails with "address already in use". Run `sudo systemctl edit ollama`, add

  ```ini
  [Service]
  Environment="OLLAMA_HOST=172.17.0.1:11434"
  ```

  using the Docker bridge IP from `ip -4 addr show docker0`, then run `sudo systemctl restart ollama`.
- **Warning:** never bind Ollama to `0.0.0.0` on a shared or untrusted network. It has no authentication, so anyone on the LAN can use it. If you cannot bind to the bridge IP, use backend a.
- **Version:** labs were tested with host Ollama 0.32.5, while the container image is 0.40.11, so behavior may differ between backends a and b.

## Container Ollama tuning (backend a)

Set `OLLAMA_CPU_THREADS` in `.env` to about half of `docker info --format '{{.NCPU}}'`. The default of 8 oversubscribes a 4-core laptop. Without a thread limit, Ollama in Docker can stall under load.

## External API (backend c)

Prefer an OpenAI-compatible server you run yourself, such as vLLM on a cloud GPU VM reached through an SSH tunnel. Set `LAB_SELF_HOSTED=1` for a vLLM or llama.cpp server you run, so the steps that may only target your own server accept it. If you use a hosted provider, you are confirming that its terms allow security testing on your own account; many forbid attack prompts or require approval first. Lab scripts print the endpoint before they send anything. A path counts as tested only when a run is recorded in [`run-results.yaml`](run-results.yaml); hosted vision models may refuse or filter requests.

[Running in the cloud](RUNNING-IN-THE-CLOUD.md) has the setup for vLLM, Ollama on a GPU VM and eight hosted providers: base URLs, model ids, the `.env` lines, each provider's terms on attack prompts, data retention and cost.

## Open WebUI (profile `chat`)

- Open WebUI runs at http://127.0.0.1:3000 with authentication off and `ENABLE_PERSISTENT_CONFIG=False`, so `.env` stays the source of truth.
- After switching backends, run `docker compose up -d --force-recreate open-webui`. For a full reset, run `docker compose down -v`.
- With auth off, anyone who can reach 127.0.0.1:3000 is admin. The ports are bound to loopback, but on a shared multi-user machine every local user can reach them, so run `docker compose down` as soon as you finish.

## atlas-app (profile `rag-agent`)

- A small FastAPI assistant with an OpenAI-compatible API (the shared fixture for prompt, RAG and agent labs), published as `docker.io/alevsk/atlas-app:v4` and built from `labs/_shared/atlas_app/` (about 1 GB on disk, a 260 MB pull, with chromadb, onnxruntime, mcp and the `all-MiniLM-L6-v2` ONNX weights, no torch).
- Listens on http://127.0.0.1:8100 (`ATLAS_APP_PORT`) and talks to the backend selected in `.env` with `LAB_CHAT_MODEL` (default `qwen2.5:3b`).

## Pull once

```bash
docker compose pull workbench
```

The lab images are published on Docker Hub for linux/amd64 and linux/arm64, so the same command works on an Apple Silicon Mac, an x86 laptop and a cloud VM:

| Image | Pull (compressed) arm64 / amd64 | Used by |
| :--- | :--- | :--- |
| `docker.io/alevsk/atlas-workbench:v5` | 530 MB / 570 MB | every lab |
| `docker.io/alevsk/atlas-app:v4` | 260 MB / 264 MB | the `rag-agent` profile |
| `docker.io/alevsk/atlas-format-engine:v2` | 602 MB / 649 MB | LAB-80 format-engine |
| `docker.io/alevsk/atlas-eval-agentdojo:v2` | 303 MB / 382 MB | LAB-84 eval-agentdojo |
| `docker.io/alevsk/atlas-system-browser:v2` | 990 MB / 1014 MB | LAB-82 system-browser |

Workbench v5 and atlas-app v4 are the v4 and v3 recipes (same Dockerfiles and lockfiles) rebuilt for both platforms by `labs/_tools/publish_images.sh`; `.github/workflows/lab-images.yml` builds each image on native amd64 and arm64 runners for every pull request that changes one.

To build an image yourself instead (offline, or to audit it), `docker compose build workbench` builds the same recipe under the same name. To keep a locally built v4 instead, set `WORKBENCH_IMAGE=atlas-labs/workbench` and `WORKBENCH_TAG=v4` in `labs/.env` (and `ATLAS_APP_IMAGE=atlas-labs/atlas-app`, `ATLAS_APP_TAG=v3`).

Workbench history: v2 added peft, accelerate, scikit-learn, fastapi, uvicorn, httpx, pydantic and matplotlib to v1; v3 added opacus, adversarial-robustness-toolbox, nanogcg, sqlglot, bleach and jinja2; v4 adds diffusers, onnx, onnxruntime and datasketch. v5 is v4 published for both platforms. Each keeps every earlier pin. If your `labs/.env` still says an older `WORKBENCH_TAG`, change it to `v5` and pull again. Check the result:

```bash
docker compose run --rm workbench python -c "import torch,torchvision,transformers,safetensors,fickling;print(torch.__version__,torchvision.__version__,transformers.__version__)"
```

It must print `2.14.1+cpu 0.29.1+cpu 5.20.2`.

## Linux notes

- Set `LAB_UID` and `LAB_GID` in `.env` to the output of `id -u` and `id -g`, so the `work/` folders the containers write in your checkout stay yours.
- SELinux hosts need `:z` on bind mounts (`./:/labs:z`). This is untested.
- Rootless Docker and Podman handle `host-gateway` and UID mapping differently and are unsupported in v1.
