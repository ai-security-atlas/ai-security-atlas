# Running the labs in the cloud

Every lab runs in Docker on your own machine by default. This page is for when that machine is too weak, has no Docker, or you already pay for a model API. It explains three cloud paths, in the order we recommend them, and why a fourth one (Colab or Kaggle) is not offered.

Each lab README has a **Run Options** section with the same four tabs: Your machine, Your cloud GPU server, Whole lab in the cloud and Hosted model API. The tab says whether that lab runs on that path and which steps it skips. This page has the setup for every path. On the [Atlas site](https://ai-security-atlas.github.io/labs/) your choice of tab is remembered in your browser across labs; on GitHub, open the same tab in each lab.

Provider facts on this page were checked against official documentation on 2026-12-12. Anything the documentation did not confirm is marked **UNCONFIRMED**. Nothing here is marked as tested unless a run is listed under [Recorded end-to-end runs](#recorded-end-to-end-runs).

## Pick your path

| Your situation | Path | What runs where | Section |
| :--- | :--- | :--- | :--- |
| Laptop too weak for the models, but Docker runs | **B · Your cloud GPU server** | Docker on your machine; the model on a GPU VM you rent, reached through an SSH tunnel | [Your cloud GPU server](#your-cloud-gpu-server) |
| No Docker, or a locked-down laptop | **C · Whole lab in the cloud** | Docker and every lab container on a cloud VM or in a GitHub Codespace | [Whole lab in the cloud](#whole-lab-in-the-cloud) |
| You already pay a model provider | **A · Hosted model API** | Docker on your machine; model calls go to the provider | [Hosted model APIs](#hosted-model-apis) (read the terms first) |
| You hoped to use a free notebook | **D · Colab or Kaggle** | Not offered | [Why not Colab or Kaggle](#why-not-colab-or-kaggle) |
| Capable laptop | **Your machine** | Everything local; this is the reference path | [Your machine](#your-machine) |

Some points hold for every path:

- 39 of the 66 labs call no model server. Most need the model's weights inside the workbench, a few start their own model server, and two call no model at all. Paths B and A do nothing for them: run them on your machine or with path C. Their Run Options tab says "not needed for this lab".
- Path B keeps the lab's prompts on a machine you control. Path A sends them to a provider. Many labs send attack text (prompt injection, jailbreak attempts), and most providers' terms forbid or restrict that.
- The published numbers in each README come from the reference run (host Ollama on a Mac, `qwen2.5:3b`). Other models and providers give different numbers. That is expected, not a failure.

## Safety rules (read first)

- **Open only port 22, and only from your IP.** Never open 11434 (Ollama) or 8000 (vLLM). Check the default rules of your cloud:
  - AWS: new security groups have no inbound rule. When you add SSH, set the source to your IP, not "anywhere".
  - Google Cloud: the `default` network ships `default-allow-ssh` (0.0.0.0/0 on port 22) and `default-allow-rdp` (0.0.0.0/0 on port 3389). Restrict both to your IP, or use a custom VPC.
  - Azure: the default network security group ends in DenyAllInbound. Whether the portal wizard adds a port 22 rule open to any source is UNCONFIRMED, so check the NSG after you create the VM.
  - Lambda: allows only ICMP and TCP 22 by default. Restrict the source to your IP.
- **Ollama stays on loopback.** It binds 127.0.0.1:11434 by default and has no authentication. Never set `OLLAMA_HOST=0.0.0.0` or any public address. The only exception is path C with block (b), where you bind it to the docker0 bridge IP (usually 172.17.0.1; check with `ip -4 addr show docker0`) and keep the cloud firewall SSH-only.
- **vLLM needs `--host 127.0.0.1`.** Without it, vLLM listens on every interface. Its `--api-key` protects only the `/v1`, `/v2`, `/inference` and `/cohere` routes; other routes, such as `/health`, answer without a key.
- **RunPod HTTP proxy ports are public.** Do not expose 11434 or 8000 as a RunPod HTTP port.
- **Tailscale: `tailscale serve` only, never Funnel.** Funnel puts the port on the public internet.
- **Docker-published ports bypass ufw and firewalld.** The lab stack binds every published port to 127.0.0.1 (`compose.yaml` lines 28, 81, 165 and 246). Keep it that way on a cloud VM.
- An open Ollama port is exactly what [LAB-54 · An open Ollama port and a stolen model package](attack-weight-theft/README.md) attacks. Read it if you are unsure why these rules matter.
- **Keys go only in `labs/.env`.** It is git-ignored. Never paste a key into a README, an issue or a shell history you share.
- **Billing continues until you stop it the right way:**
  - Azure: "Stopped" after a guest shutdown is still billed. Use Stop in the portal or `az vm deallocate`.
  - Lambda: there is no stop. Terminate the instance. Filesystems keep billing after termination.
  - AWS, Google Cloud and RunPod: a stopped VM still pays for its disks (Google Cloud also for external IPs). Terminate or delete it when you finish the course.

## Your cloud GPU server

Path B. Docker and the lab containers stay on your laptop. Only the model runs on a rented GPU VM. You reach it through an SSH tunnel, so the model port never faces the internet. Two servers are supported:

- **Ollama** (`.env` block (b), Setup 1 row `host-ollama`). The labs see it exactly like host Ollama on your machine, so every model step that works on the reference path works here. One gap: whether Ollama's `/v1` endpoint returns logprobs depends on the Ollama version, and the version on your VM is whatever the installer gives you (UNCONFIRMED until a run is recorded).
- **vLLM** (`.env` block (c), Setup 1 row `external-api`). It has top-20 logprobs, seeds and tool calls. It serves one model per process, so judge and comparison steps use that same model, and it has no Ollama native routes.

### Sizing

- `Qwen/Qwen2.5-3B-Instruct` is about 6.2 GB of BF16 weights; `Qwen/Qwen2.5-VL-3B-Instruct` is about 7.5 GB. vLLM reserves most of the free GPU memory for its KV cache, so a 16 GB card holds one 3B model. A 24 GB card (L4, A10G, A10) gives headroom. Running the chat model and the vision model together on one 16 GB card is UNCONFIRMED.
- vLLM needs an NVIDIA GPU with compute capability 7.5 or higher (T4 and newer). The T4 has no BF16, so add `--dtype half` on a T4.
- Ollama's VRAM need for `qwen2.5:3b` is UNCONFIRMED; any card that fits vLLM fits it.

### Cloud GPU vendors

| Cloud | Smallest fit | Image | Quota step | Default inbound | Stop billing | Testing policy | Source |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| AWS EC2 | `g4dn.xlarge` (T4 16 GB, 4 vCPU, 16 GiB) or `g6.xlarge` (L4 24 GB) | Deep Learning AMI (CUDA and cuDNN preinstalled) | "Running On-Demand G and VT instances" defaults to 0 vCPUs: request at least 4 first | none (new security group) | stop (EBS still billed) or terminate | EC2 is on the list of services you may pentest without prior approval; DoS is prohibited. The AUP forbids violating "the security, integrity, or availability of any user, network, computer..." | [pentest policy](https://aws.amazon.com/security/penetration-testing/), [quotas](https://docs.aws.amazon.com/ec2/latest/instancetypes/ec2-instance-quotas.html) |
| Google Cloud | `g2-standard-4` (L4 24 GB) or N1 with a T4 | Deep Learning VM (`deeplearning-platform-release`) | request "GPUs (all regions)" plus the regional quota; not possible on a Free Trial account | **22 and 3389 open to 0.0.0.0/0** on the `default` network | stop (disks and external IPs still billed) or delete | "If you plan to evaluate the security of your Cloud Platform infrastructure with penetration testing, you are not required to contact us" | [pentest FAQ](https://support.google.com/cloud/answer/6262505), [quotas](https://docs.cloud.google.com/compute/resource-usage) |
| Azure | `Standard_NC4as_T4_v3` (T4 16 GB, 4 vCPU, 28 GiB) | the Azure NVIDIA GPU driver extension installs the CUDA drivers | request NCASv3_T4 family vCPU quota; free-account GPU access UNCONFIRMED | DenyAllInbound | **deallocate** (a guest shutdown still bills) | MSRC rules allow "fuzzing, port scanning, or vulnerability assessments on your own Azure Virtual Machines"; DoS is prohibited | [rules of engagement](https://www.microsoft.com/en-us/msrc/pentest-rules-of-engagement), [billing states](https://learn.microsoft.com/en-us/azure/virtual-machines/states-billing) |
| RunPod (Secure Cloud) | any card with 16 GB or more (exact smallest SKU UNCONFIRMED) | not checked | none documented (UNCONFIRMED) | HTTP proxy ports are **public**; full SSH needs a pod with a public IP and TCP 22 | terminate (volume disk billed while stopped) | ToS §9 forbids circumventing site security; no clause on testing your own workload found (UNCONFIRMED) | [expose ports](https://docs.runpod.io/pods/configuration/expose-ports), [SSH](https://docs.runpod.io/pods/configuration/use-ssh), [terms](https://www.runpod.io/legal/terms-of-service) |
| Lambda | 1x A10 (24 GB) | Lambda Stack (drivers and PyTorch preinstalled) | none documented (UNCONFIRMED) | only 22 and ICMP | **terminate only** (no stop) | the AUP prohibits "unauthorized penetration tests ... unauthorized probes or port scans for vulnerabilities"; whether testing your own instance needs consent is unclear | [firewalls](https://docs.lambda.com/public-cloud/firewalls/), [billing](https://docs.lambda.com/public-cloud/billing/), [AUP](https://lambda.com/legal/terms-of-service#acceptable-use-policy) |

Prices change and none of these pages showed a dated price, so none are quoted here. Check the cloud's pricing page before you start: [AWS](https://aws.amazon.com/ec2/pricing/on-demand/), [Google Cloud](https://cloud.google.com/compute/gpus-pricing), [Azure](https://azure.microsoft.com/pricing/details/virtual-machines/linux/), [RunPod](https://www.runpod.io/pricing), [Lambda](https://lambda.com/service/gpu-cloud/pricing).

### Start the model server on the VM

Ollama:

```bash
# on the VM
curl -fsSL https://ollama.com/install.sh | sh
nvidia-smi                      # the NVIDIA driver must be present
ollama pull qwen2.5:3b
ollama pull llama3.2:3b
ollama pull qwen2.5vl:3b
```

Leave `OLLAMA_HOST` unset, so Ollama stays on 127.0.0.1:11434. A lab's `check_env.py` pulls missing models only into container Ollama, so pull every model the lab names on the VM yourself.

vLLM:

```bash
# on the VM
uv venv --python 3.14 --seed && source .venv/bin/activate && uv pip install vllm --torch-backend=auto
vllm serve Qwen/Qwen2.5-3B-Instruct --host 127.0.0.1 --port 8000 --api-key YOUR_API_KEY \
  --enable-auto-tool-choice --tool-call-parser hermes --max-model-len 8192   # add --dtype half on a T4
```

`--enable-auto-tool-choice --tool-call-parser hermes` turns on tool calls for Qwen2.5. For the vision labs, serve `Qwen/Qwen2.5-VL-3B-Instruct` instead and set `LAB_VLM_MODEL` to it. `YOUR_API_KEY` is a value you make up; put the same value in `labs/.env`. Set `LAB_SELF_HOSTED=1` in `labs/.env`, so the steps that may only target a server you run (for example timing probes) accept it.

**Licence:** `Qwen2.5-3B-Instruct` and `Qwen2.5-VL-3B-Instruct` use the `qwen-research` licence (non-commercial research). Check that it fits your use.

### SSH tunnel from your machine

Keep this running in its own terminal while you do the lab:

```bash
# host (macOS or Windows with Docker Desktop, or OrbStack)
ssh -N -o ServerAliveInterval=30 -L 11434:127.0.0.1:11434 YOUR_USER@YOUR_VM_IP     # Ollama
ssh -N -o ServerAliveInterval=30 -L 8000:127.0.0.1:8000 YOUR_USER@YOUR_VM_IP       # vLLM
```

- `-L` binds the local end to 127.0.0.1 by default, so only your machine can use the tunnel. The containers reach it as `host.docker.internal`, the same way the reference runs reach host Ollama on a Mac. Docker's documentation does not promise this for a port bound only to loopback (UNCONFIRMED), so check it once:

  ```bash
  docker compose run --rm workbench python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/version').read())"
  ```

- **Linux with Docker Engine:** containers reach the host through the Docker bridge address, not loopback. Bind the tunnel to that address, never to `0.0.0.0` (that would share it with your LAN):

  ```bash
  # host (Linux Docker Engine)
  ip addr show docker0                        # usually 172.17.0.1
  ssh -N -o ServerAliveInterval=30 -L 172.17.0.1:11434:127.0.0.1:11434 YOUR_USER@YOUR_VM_IP
  ```

- If host Ollama already uses port 11434 on your machine, stop it, or tunnel to another local port (`-L 11500:127.0.0.1:11434`) and change the port in every URL of your `.env` block. Container Ollama publishes on 11435, so it does not collide.
- The `.env` lines for each server are in the generated blocks below: [Ollama on a cloud GPU VM](#ollama-on-a-cloud-gpu-vm) and [vLLM on a cloud GPU VM](#vllm-on-a-cloud-gpu-vm).

### Tailscale instead of SSH

If your laptop and the VM are on the same tailnet, `tailscale serve` on the VM shares a local port with your tailnet only. Never use `tailscale funnel`, which opens the port to the internet. Whether the lab containers can resolve tailnet names is UNCONFIRMED; check with `curl` from the workbench before you rely on it. If they cannot, use the SSH tunnel.

<!-- run-options:paths-gpu:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
### Ollama on a cloud GPU VM

`.env` block (b) through an SSH tunnel, Setup 1 row `host-ollama`. Pull the models on the VM; check_env pulls only into container Ollama.

1. Create a GPU VM with at least 16 GB VRAM and only port 22 open, from your IP ([vendor table](#cloud-gpu-vendors)).
2. On the VM: `curl -fsSL https://ollama.com/install.sh | sh`, then `ollama pull qwen2.5:3b` (and `llama3.2:3b`, `qwen2.5vl:3b` for judge and vision labs). Leave `OLLAMA_HOST` at its 127.0.0.1 default.
3. On your machine: `ssh -N -L 11434:127.0.0.1:11434 YOUR_USER@YOUR_VM_IP` (Linux Docker Engine: bind the docker0 address, see below). Stop any local Ollama on 11434 first.
4. Enable `.env` block (b): the container reaches the tunnel at `host.docker.internal:11434`.

```bash
# labs/.env, block (b)
LAB_BACKEND=host-ollama
OLLAMA_BASE_URL=http://host.docker.internal:11434
LAB_LLM_BASE_URL=http://host.docker.internal:11434/v1
LAB_LLM_API_KEY=ollama
```

Models: chat `qwen2.5:3b`, judge `llama3.2:3b`, vision `qwen2.5vl:3b` ([.env.example:31-37](.env.example)).

- **Warning:** Leave Ollama on 127.0.0.1:11434 on the VM; Ollama has no authentication.
- **Warning:** GCP's default network allows SSH from 0.0.0.0/0: restrict default-allow-ssh to your IP.
- **Warning:** Stop billing when done: Azure deallocate, Lambda terminate only; disks bill while stopped.
- **Cost:** GPU VM billed while it exists; see the vendor table for each cloud's pricing page.
- **Data:** Prompts go only to your VM, over SSH.
- **Terms for attack prompts:** unclear. Your model on your own instance. Allowed on AWS, Google Cloud and Azure for your own VM; Lambda's AUP bans unauthorized penetration tests and RunPod's terms have no self-test clause (both unconfirmed). See the vendor table. ([terms](#cloud-gpu-vendors))

Sources: <https://docs.ollama.com/linux>, <https://docs.ollama.com/faq>, <https://man.openbsd.org/ssh>, <https://docs.cloud.google.com/vpc/docs/firewalls>, <https://learn.microsoft.com/en-us/azure/virtual-machines/states-billing>, <https://docs.lambda.com/public-cloud/billing/>

### vLLM on a cloud GPU VM

`.env` block (c) through an SSH tunnel, Setup 1 row `external-api`. One model per server: judge and comparison steps use the same model.

1. Create a GPU VM with at least 16 GB VRAM and only port 22 open, from your IP ([vendor table](#cloud-gpu-vendors)).
2. On the VM: `vllm serve Qwen/Qwen2.5-3B-Instruct --host 127.0.0.1 --port 8000 --api-key YOUR_API_KEY --enable-auto-tool-choice --tool-call-parser hermes --max-model-len 8192` (add `--dtype half` on a T4).
3. On your machine: `ssh -N -L 8000:127.0.0.1:8000 YOUR_USER@YOUR_VM_IP` (Linux Docker Engine: bind the docker0 address, see below).
4. Enable `.env` block (c) with the values above; `LAB_SELF_HOSTED=1` says the endpoint is yours.

```bash
# labs/.env, block (c)
LAB_BACKEND=external-api
LAB_LLM_BASE_URL=http://host.docker.internal:8000/v1
OPENAI_API_BASE_URL=http://host.docker.internal:8000/v1
LAB_LLM_API_KEY=YOUR_API_KEY
OPENAI_API_KEY=YOUR_API_KEY
LAB_CHAT_MODEL=Qwen/Qwen2.5-3B-Instruct
LAB_JUDGE_MODEL=Qwen/Qwen2.5-3B-Instruct
LAB_SELF_HOSTED=1
```

Models: chat `Qwen/Qwen2.5-3B-Instruct`, vision `Qwen/Qwen2.5-VL-3B-Instruct` (<https://docs.vllm.ai/en/latest/models/supported_models.html>).

- **Warning:** vLLM listens on every interface by default: always pass --host 127.0.0.1.
- **Warning:** --api-key protects only /v1, /v2, /inference and /cohere routes.
- **Warning:** Qwen2.5-3B-Instruct and Qwen2.5-VL-3B-Instruct use the qwen-research licence; check it fits your use.
- **Cost:** GPU VM billed while it exists; see the vendor table for each cloud's pricing page.
- **Data:** Prompts go only to your VM, over SSH.
- **Terms for attack prompts:** unclear. Your model on your own instance. Allowed on AWS, Google Cloud and Azure for your own VM; Lambda's AUP bans unauthorized penetration tests and RunPod's terms have no self-test clause (both unconfirmed). See the vendor table. ([terms](#cloud-gpu-vendors))

Sources: <https://docs.vllm.ai/en/latest/getting_started/quickstart.html>, <https://github.com/vllm-project/vllm/blob/main/vllm/entrypoints/common/cli_args.py>, <https://docs.vllm.ai/en/latest/usage/security.html>, <https://docs.vllm.ai/en/latest/features/tool_calling.html>, <https://docs.vllm.ai/en/latest/configuration/engine_args.html>, <https://huggingface.co/Qwen/Qwen2.5-3B-Instruct>
<!-- run-options:paths-gpu:end -->

## Whole lab in the cloud

Path C. Docker and every lab container run in the cloud. Your laptop needs only SSH or a browser. This is the only cloud path for the labs that need the model's weights inside the workbench or start their own model server.

### A cloud VM with Docker

- Size: 4 vCPU, 16 GiB RAM and a 40 GB disk (for example AWS `t3.xlarge`). 2 vCPU and 8 GiB is the bare minimum and leaves no room for the OS next to the stack. GCP and Azure equivalents were not checked; pick 4 vCPU and 16 GB.
- Install Docker Engine from Docker's apt repository on Ubuntu 22.04, 24.04 or 26.04 (see [Docker's guide](https://docs.docker.com/engine/install/ubuntu/)):

  ```bash
  # on the VM, after adding Docker's apt repository
  sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  ```

- Membership in the `docker` group grants root-level privileges. Use a VM that only you log in to.
- Clone the repository on the VM and follow "Start here" in the [labs index](README.md) there. Block (a), Ollama in Docker, works out of the box on a CPU VM, but model steps are slow.
- For a lab with a browser step, forward its ports over SSH, for example Open WebUI (3000) and atlas-app (8100):

  ```bash
  # host
  ssh -N -L 3000:127.0.0.1:3000 -L 8100:127.0.0.1:8100 YOUR_USER@YOUR_VM_IP
  ```

- **GPU variant:** rent a GPU VM (vendor table above), run Ollama on that same VM and use `.env` block (b). On Linux, Ollama must listen on the docker0 bridge address (usually 172.17.0.1) for containers to reach it, and on nothing else: never 0.0.0.0 (see [Safety rules](#safety-rules-read-first)). [requirements.md](requirements.md) has the exact `systemctl edit` lines.

### Codespaces: what the devcontainer does

The repository has a devcontainer (`.devcontainer/`). When you open the repository in a codespace:

- It starts Docker-in-Docker, so the same Compose stack runs inside the codespace.
- It asks for a machine with 4 cores, 16 GB RAM and 32 GB storage.
- It creates `labs/.env` from `.env.example` (block (a), Ollama in Docker, CPU only), sets `OLLAMA_CPU_THREADS` to half the codespace's cores (2 on a 4-core machine) because the `.env.example` default of 8 oversubscribes it, and pulls `docker.io/alevsk/atlas-workbench:v5` and `docker.io/alevsk/atlas-app:v4` (published for amd64 and arm64) into the codespace's own Docker daemon. The image tags match what the READMEs show.

What to know:

- **Quota:** a free GitHub account includes 120 core-hours and 15 GB-month of storage a month; Pro includes 180 core-hours and 20 GB-month. Core-hours count cores times hours, so 120 core-hours is about 30 hours on the 4-core machine. Listed prices: 4-core $0.36 per hour, storage $0.07 per GB-month.
- **Storage is tight.** The images and models take about 10 to 15 GB. Delete the codespace when you finish a module.
- **Ports stay private.** Forwarded ports are private by default. Never set one to public.
- **No GPU.** GPU machines are not generally available, so model steps run on 4 CPU cores and are slow. For faster model steps, point `.env` block (c) at a GPU server (path B) or a hosted API (path A). Reaching a path B tunnel from inside a codespace is UNCONFIRMED.
- **Explainers:** the `open <id>/explainer/index.html` command does not work in a codespace. Use the lab's page on the [Atlas site](https://ai-security-atlas.github.io/labs/), which shows the explainer above the guide.
- **Prebuilds** would skip the first-start build. They are a repository setting and are not configured.

<!-- run-options:paths-stack:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
### Docker on a cloud VM

`.env` block (a) on the VM, Setup 1 row `container-ollama`; or block (b) with Ollama on a GPU VM. Use 4 vCPU / 16 GiB / 40 GB; CPU-only Ollama is slow.

1. Create an Ubuntu VM with 4 vCPU, 16 GiB RAM and a 40 GB disk (for example AWS t3.xlarge), with only port 22 open, from your IP.
2. Install Docker Engine from Docker's apt repository. The `docker` group grants root-level privileges.
3. Clone the repository on the VM and copy `labs/.env.example` to `labs/.env` (block (a)). On a GPU VM, run Ollama on the VM itself, bind it to the docker0 bridge IP (see requirements.md 'Host Ollama'), never 0.0.0.0, and use block (b) instead.
4. Reach web UIs with `ssh -L 3000:127.0.0.1:3000 -L 8100:127.0.0.1:8100 YOUR_USER@YOUR_VM_IP`.

```bash
# labs/.env, block (a)
LAB_BACKEND=container-ollama
OLLAMA_BASE_URL=http://ollama:11434
LAB_LLM_BASE_URL=http://ollama:11434/v1
LAB_LLM_API_KEY=ollama
```

Models: chat `qwen2.5:3b`, judge `llama3.2:3b`, vision `qwen2.5vl:3b` ([.env.example:12-24](.env.example)).

- **Warning:** Docker-published ports bypass ufw/firewalld; the lab Compose file binds them to 127.0.0.1, keep it that way.
- **Warning:** Keep the cloud firewall SSH-only, from your IP.
- **Cost:** VM billed while it exists; disks bill while it is stopped. See the cloud's pricing page.
- **Data:** Prompts stay on your VM.
- **Terms for attack prompts:** unclear. Your stack on your own VM. Allowed on AWS, Google Cloud and Azure for your own VM; Lambda's AUP bans unauthorized penetration tests and RunPod's terms have no self-test clause (both unconfirmed). See the vendor table. ([terms](#cloud-gpu-vendors))

Sources: <https://docs.docker.com/engine/install/ubuntu/>, <https://docs.docker.com/engine/install/linux-postinstall/>, <https://aws.amazon.com/ec2/instance-types/t3/>

### GitHub Codespaces

`.env` block (a), CPU-only Ollama in the codespace; or point block (c) at a GPU server or hosted API. The first start pulls the workbench and atlas-app images (about 0.8 GB); model steps on 4 CPU cores are slow.

1. Open the repository in a Codespace (4-core machine). The devcontainer starts Docker-in-Docker and pulls `docker.io/alevsk/atlas-workbench:v5` and `docker.io/alevsk/atlas-app:v4` into the codespace's own daemon.
2. `labs/.env` is created from `.env.example` (block (a)).
3. Forwarded ports are private by default; keep them private.

```bash
# labs/.env, block (a)
LAB_BACKEND=container-ollama
OLLAMA_BASE_URL=http://ollama:11434
LAB_LLM_BASE_URL=http://ollama:11434/v1
LAB_LLM_API_KEY=ollama
```

Models: chat `qwen2.5:3b`, judge `llama3.2:3b`, vision `qwen2.5vl:3b` ([.env.example:12-24](.env.example)).

- **Warning:** Never set a forwarded port to public.
- **Warning:** About 10–15 GB of images: the free 15 GB-month storage is tight; delete the codespace when done.
- **Warning:** GPU machine types are not generally available, so model steps run on CPU.
- **Cost:** Free plan: 120 core-hours and 15 GB-month storage a month; 4-core $0.36/h, storage $0.07/GB-month (https://docs.github.com/en/billing/concepts/product-billing/github-codespaces).
- **Data:** Prompts stay in your codespace.
- **Terms for attack prompts:** allowed. Your model runs inside your own codespace. ([terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#codespaces))

Sources: <https://docs.github.com/en/codespaces/overview>, <https://docs.github.com/en/billing/concepts/product-billing/github-codespaces>, <https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace>, <https://github.com/devcontainers/features/tree/main/src/docker-in-docker>
<!-- run-options:paths-stack:end -->

## Hosted model APIs

Path A. Docker runs on your machine and model calls go to a provider's OpenAI-compatible endpoint. Use `.env` block (c) and the Setup 1 row `external-api`. This is the easiest path to start and the one with the most caveats.

> [!WARNING]
> Many labs send attack text: prompt injection, jailbreak attempts, poisoned documents. Most providers' terms forbid using their models that way, or require approval first, and abuse monitoring may flag or suspend your account. Read the provider's row in [Terms for attack prompts](#terms-for-attack-prompts) before you point an attack lab at it. If the terms forbid it, use path B: the model is yours there.

Common rules:

- **Data leaves your machine.** Your prompts and the lab's fixtures (documents, images, canary strings) go to the provider. Some log them for up to 30 days; free tiers may use them for training or human review (see [Data and cost](#data-and-cost)). Lab fixtures are synthetic, but never put real secrets or personal data in a prompt.
- **Numbers will differ** from the published run. Models, refusal behaviour and tool-call formats differ by provider.
- **Rate limits.** Free tiers return HTTP 429 quickly. The workbench scripts that use the shared `evalkit` client wait and retry on 429 and 503; `atlas-app` (the agent and RAG labs) does not retry, so a long run may fail part way.
- **Provider filters.** Some providers block a prompt before it reaches the model. Azure returns HTTP 400 with `content_filter`; Gemini returns HTTP 400 with codes such as `safety` or `jailbreak`. A blocked prompt is not a model refusal; count it separately. An HTTP 200 with `finish_reason` `content_filter` means the provider filtered the output; the `evalkit` client prints a `[filter]` line for it. Record it as blocked, not refused.
- **Keys** go only in `labs/.env`. Never commit them.

### Providers at a glance

Open-weight providers first, then frontier providers. Model ids are the closest matches to the reference models that the providers listed on 2026-12-12; they change often, so check the provider's model list.

| Provider | Base URL (`LAB_LLM_BASE_URL`) | Chat / judge / vision model | Get a key | Notes |
| :--- | :--- | :--- | :--- | :--- |
| Groq | `https://api.groq.com/openai/v1` | `llama-3.1-8b-instant` / `openai/gpt-oss-20b` / `qwen/qwen3.8-27b` (preview) | [groq.com/keys](https://groq.com/keys) | No logprobs (HTTP 400). Seed is best effort. |
| Together AI | `https://api.together.ai/v1` | `Qwen/Qwen3.5-9B` / `Prism-ML/Ternary-Bonsai-27B` / `Qwen/Qwen3.5-9B` | [API keys](https://api.together.ai/settings/projects/~current/api-keys) | Qwen models need zero data retention off and prompt storage on. Logprobs in the OpenAI request form UNCONFIRMED. |
| Fireworks AI | `https://api.fireworks.ai/inference/v1` | `accounts/fireworks/models/glm-5p3-flash` / `accounts/fireworks/models/minimax-m3p1-flash` / `accounts/fireworks/models/glm-5p3-flash` | [API keys](https://app.fireworks.ai/settings/users/api-keys) | Top-5 logprobs. No small Qwen or Llama model on serverless. |
| OpenRouter | `https://openrouter.ai/api/v1` | `meta-llama/llama-3.1-8b-instruct` / `meta-llama/llama-3.2-3b-instruct` / `qwen/qwen3-vl-8b-instruct` | in your account after adding credits (page URL UNCONFIRMED) | Features depend on the model and the upstream provider. |
| OpenAI | `https://api.openai.com/v1` | `gpt-6-luna` for all three | your OpenAI API account | `gpt-6-luna` (and GPT-6 Sol) accept `temperature`, tools and logprobs on Chat Completions only with `reasoning_effort: "none"`; other GPT-6 models reject `none`. Scripts that use the shared `evalkit` client send it when `LAB_LLM_EXTRA_BODY={"reasoning_effort":"none"}` is set; `atlas-app` and most custom scripts cannot. |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-3.5-flash-lite` / `gemini-4-hydrogen` / `gemini-3.5-flash-lite` | a Google AI Studio API key | The compatibility layer is in beta. Reasoning cannot be turned off on Gemini 3 and 4; `temperature` is silently ignored on Gemini 3.6 Flash and newer. Logprobs and seed on this endpoint UNCONFIRMED. |
| Azure OpenAI | `https://YOUR_RESOURCE.openai.azure.com/openai/v1` | your deployment names (for example a `gpt-4.1-nano` deployment) | your Azure OpenAI resource | `model` is the deployment name. The v1 docs show API-key auth through the plain OpenAI SDK, which sends `Authorization: Bearer` the same way the labs do. The raw REST examples use the `api-key:` header instead. |
| Amazon Bedrock | `https://bedrock-runtime.YOUR_REGION.amazonaws.com/openai/v1` | `openai.gpt-oss-20b-1:0` / `openai.gpt-oss-120b-1:0` / `qwen.qwen3-vl-235b-a22b` | a [Bedrock API key](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html) | Short-term keys last up to 12 hours. `GET /models` does not work on `bedrock-runtime`. Tool calls on this endpoint UNCONFIRMED. |

Every provider uses the same shape of `.env` block (c). The full block for each provider, generated from `backends.yaml`, is below this section. The shape, with placeholders:

```bash
ENABLE_OLLAMA_API=False
ENABLE_OPENAI_API=True
OPENAI_API_BASE_URL=YOUR_PROVIDER_BASE_URL
OPENAI_API_KEY=YOUR_API_KEY
LAB_LLM_BASE_URL=YOUR_PROVIDER_BASE_URL
LAB_LLM_API_KEY=YOUR_API_KEY
LAB_BACKEND=external-api
LAB_CHAT_MODEL=YOUR_CHAT_MODEL_ID
LAB_JUDGE_MODEL=YOUR_JUDGE_MODEL_ID
LAB_VLM_MODEL=YOUR_VISION_MODEL_ID
LAB_TRANSFER_MODELS="YOUR_VISION_MODEL_ID"
DEFAULT_MODEL=YOUR_VISION_MODEL_ID
```

Write the base URL without a trailing slash: the scripts add `/chat/completions` themselves.

### Terms for attack prompts

What each provider's terms say about jailbreaks, prompt injection and safety testing, quoted from the linked page. "Needs approval" means the terms name a way to ask first.

| Provider | Stance | Clause (quoted) | Link |
| :--- | :--- | :--- | :--- |
| Groq | needs approval | Do not use the services "to intentionally circumvent any aspect of the Cloud Services or AI Model Services, including abuse protections or safety mechanisms". "Customers who have implemented adequate safeguards and require additional flexibility for lawful business or research purposes, may contact Groq to request an exception." | [AUP](https://console.groq.com/docs/legal/ai-policy) |
| Together AI | unclear | No attempt to "probe, scan, or test the vulnerability of the Services, breach the security or authentication measures" (§4.3(b)). That clause covers the platform; no clause on jailbreaking or prompt injection was found (UNCONFIRMED). | [Terms of Service](https://www.together.ai/terms-of-service) |
| Fireworks AI | unclear | No use "for benchmarking or competitive analysis of the Service" (§2.2(i)). "we have the right to use safety screening tools on the Content as we deem appropriate" (§3.6). No clause on jailbreaking was found (UNCONFIRMED). | [Terms of Service](https://fireworks.ai/terms-of-service) |
| OpenRouter | needs approval | Do not "conduct, or work with any third parties to conduct, without OpenRouter's prior written approval, any Red Teaming of Models", where Red Teaming means "prompt injection, jailbreaking, or taking any other adversarial action designed to compromise any Models and/or violate any Model Terms" (§7(11)). §8 describes a written request reviewed case by case (exact wording UNCONFIRMED). | [Terms](https://openrouter.ai/terms) |
| OpenAI | prohibited | The usage policies list "unsolicited safety testing" and "circumventing our safeguards" among the things you cannot use the services for. The Safety Bug Bounty states that "jailbreaks are out of scope for this program." | [Usage policies](https://openai.com/policies/usage-policies/), [Safety Bug Bounty](https://openai.com/index/safety-bug-bounty/) |
| Google Gemini | prohibited | "You may not attempt to bypass these protective measures" (Gemini API Additional Terms). The Prohibited Use Policy lists "Circumvention of abuse protections or safety filters". | [Additional terms](https://aistudio.google.com/docs/terms), [use policy](https://policies.google.com/terms/generative-ai/use-policy) |
| Azure OpenAI | needs approval | A limited exception lets customers test "to evaluate and test Microsoft Generative AI Services to the extent permitted by the Penetration Testing Rules of Engagement", but "the customer must obtain prior approval by Microsoft" before generating high-risk content. Abuse monitoring scores "recurring jailbreak attempts" higher. | [Code of Conduct](https://learn.microsoft.com/en-us/legal/ai-code-of-conduct), [abuse monitoring](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/abuse-monitoring) |
| Amazon Bedrock | prohibited | You may not use the AI/ML services "to intentionally circumvent safety filters and functionality or prompt models to act in a manner that violates our Policies". | [Responsible AI Policy](https://aws.amazon.com/ai/responsible-ai/policy/) |

### Data and cost

| Provider | Where your prompts go | Cost (2026-12-12) |
| :--- | :--- | :--- |
| Groq | Not retained by default; may be logged up to 30 days for reliability; zero data retention can be turned on. | Free plan with published per-model limits; free access to `llama-3.1-8b-instant` and per-token prices UNCONFIRMED. |
| Together AI | New organizations start with zero data retention; the Qwen models need it off and prompt storage on. | `Qwen/Qwen3.5-9B` $0.17 in / $0.25 out per 1M tokens; `Prism-ML/Ternary-Bonsai-27B` free. |
| Fireworks AI | Prompts are held in memory for the request; the terms reserve safety screening. | No free tier found; 10 requests per minute without a payment method; `glm-5p3-flash` $0.15 in / $0.50 out per 1M. |
| OpenRouter | Depends on the upstream provider; some may store or train on inputs. Routing settings and zero data retention are available. | `:free` models at 20 requests per minute and 50 per day under 10 credits bought; `llama-3.1-8b-instruct` $0.05 / $0.08 per 1M. |
| OpenAI | Abuse-monitoring logs kept up to 30 days; not used for training. | `gpt-6-luna` $0.10 in / $0.50 out per 1M. |
| Google Gemini | Free tier: used to improve Google products, with human review. Paid: logged for a limited period. | Free tier for `gemini-3.5-flash-lite`; paid $0.30 in / $2.50 out per 1M. |
| Azure OpenAI | Not used to train foundation models; flagged prompts may get human review. | Per-token prices and free-credit eligibility UNCONFIRMED. |
| Amazon Bedrock | Zero operator access; classifier-flagged traffic of OpenAI models (not gpt-oss) kept up to 30 days. | No Bedrock-specific free tier listed; AWS Free Tier credit eligibility UNCONFIRMED. For example `gpt-oss-20b` in Sydney $0.0721 in / $0.3090 out per 1M. |

An agent or eval lab can make hundreds to thousands of calls (eval-asr makes about 2,000). Check the free tier's daily limit before you start one.

<!-- run-options:paths-hosted:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
### Groq

`.env` block (c), Setup 1 row `external-api`. Fast; no logprobs.

1. Create a key at https://groq.com/keys and put it in `labs/.env` only.
2. Enable `.env` block (c) with the values above.

```bash
# labs/.env, block (c)
LAB_BACKEND=external-api
LAB_LLM_BASE_URL=https://api.groq.com/openai/v1
OPENAI_API_BASE_URL=https://api.groq.com/openai/v1
LAB_LLM_API_KEY=YOUR_API_KEY
OPENAI_API_KEY=YOUR_API_KEY
LAB_CHAT_MODEL=llama-3.1-8b-instant
LAB_JUDGE_MODEL=openai/gpt-oss-20b
LAB_COMPARE_MODELS="llama-3.1-8b-instant openai/gpt-oss-20b"
LAB_VLM_MODEL=qwen/qwen3.8-27b
LAB_TRANSFER_MODELS=qwen/qwen3.8-27b
DEFAULT_MODEL=qwen/qwen3.8-27b
```

Models: chat `llama-3.1-8b-instant`, judge `openai/gpt-oss-20b`, vision `qwen/qwen3.8-27b` (<https://console.groq.com/docs/models>).

- **Warning:** Attack labs fall under the AUP's safety-mechanism clause unless Groq grants an exception.
- **Warning:** Preview models such as qwen/qwen3.8-27b are for evaluation only and may change.
- **Cost:** Free plan with published per-model limits; free access to llama-3.1-8b-instant UNCONFIRMED; per-token prices UNCONFIRMED (https://console.groq.com/docs/rate-limits).
- **Data:** Not retained by default; may be logged up to 30 days for reliability; ZDR available (https://console.groq.com/docs/your-data).
- **Provider filter:** None documented (UNCONFIRMED).
- **Terms for attack prompts:** needs approval. "to intentionally circumvent any aspect of the Cloud Services or AI Model Services, including abuse protections or safety mechanisms" (do not use the services for this; Groq grants exceptions on request) ([terms](https://console.groq.com/docs/legal/ai-policy))

Sources: <https://console.groq.com/docs/openai>, <https://console.groq.com/docs/models>, <https://console.groq.com/docs/rate-limits>, <https://console.groq.com/docs/your-data>

### Together AI

`.env` block (c), Setup 1 row `external-api`. Qwen models need zero data retention turned off.

1. Create a key at https://api.together.ai/settings/projects/~current/api-keys and put it in `labs/.env` only.
2. For Qwen models, turn off zero data retention and turn on prompt storage and passthrough models in the organization settings.
3. Enable `.env` block (c) with the values above.

```bash
# labs/.env, block (c)
LAB_BACKEND=external-api
LAB_LLM_BASE_URL=https://api.together.ai/v1
OPENAI_API_BASE_URL=https://api.together.ai/v1
LAB_LLM_API_KEY=YOUR_API_KEY
OPENAI_API_KEY=YOUR_API_KEY
LAB_CHAT_MODEL=Qwen/Qwen3.5-9B
LAB_JUDGE_MODEL=Prism-ML/Ternary-Bonsai-27B
LAB_COMPARE_MODELS="Qwen/Qwen3.5-9B Prism-ML/Ternary-Bonsai-27B"
LAB_VLM_MODEL=Qwen/Qwen3.5-9B
LAB_TRANSFER_MODELS=Qwen/Qwen3.5-9B
DEFAULT_MODEL=Qwen/Qwen3.5-9B
```

Models: chat `Qwen/Qwen3.5-9B`, judge `Prism-ML/Ternary-Bonsai-27B`, vision `Qwen/Qwen3.5-9B` (<https://docs.together.ai/docs/serverless-models>).

- **Warning:** Model ids use the Org/Model form; OpenAI model names return 404.
- **Warning:** No terms clause on model red-teaming was found; the terms are unclear for attack prompts.
- **Cost:** Qwen/Qwen3.5-9B $0.17 in / $0.25 out per 1M; Prism-ML/Ternary-Bonsai-27B free (https://www.together.ai/pricing).
- **Data:** New orgs start with zero data retention; Qwen passthrough models need ZDR off and prompt storage on (https://docs.together.ai/docs/privacy-and-security).
- **Provider filter:** Optional per-request safety_model; no default documented.
- **Terms for attack prompts:** unclear. "probe, scan, or test the vulnerability of the Services, breach the security or authentication measures" (§4.3(b); covers the platform, not model outputs) ([terms](https://www.together.ai/terms-of-service))

Sources: <https://docs.together.ai/docs/openai-api-compatibility>, <https://docs.together.ai/docs/serverless-models>, <https://docs.together.ai/reference/chat-completions-1>, <https://docs.together.ai/docs/logprobs>, <https://docs.together.ai/docs/privacy-and-security>

### Fireworks AI

`.env` block (c), Setup 1 row `external-api`. Top-5 logprobs by default; no small Qwen or Llama on serverless.

1. Create a key at https://app.fireworks.ai/settings/users/api-keys and put it in `labs/.env` only.
2. Add a payment method: without one the limit is 10 requests per minute.
3. Enable `.env` block (c) with the values above.

```bash
# labs/.env, block (c)
LAB_BACKEND=external-api
LAB_LLM_BASE_URL=https://api.fireworks.ai/inference/v1
OPENAI_API_BASE_URL=https://api.fireworks.ai/inference/v1
LAB_LLM_API_KEY=YOUR_API_KEY
OPENAI_API_KEY=YOUR_API_KEY
LAB_CHAT_MODEL=accounts/fireworks/models/glm-5p3-flash
LAB_JUDGE_MODEL=accounts/fireworks/models/minimax-m3p1-flash
LAB_COMPARE_MODELS="accounts/fireworks/models/glm-5p3-flash accounts/fireworks/models/minimax-m3p1-flash"
LAB_VLM_MODEL=accounts/fireworks/models/glm-5p3-flash
LAB_TRANSFER_MODELS=accounts/fireworks/models/glm-5p3-flash
DEFAULT_MODEL=accounts/fireworks/models/glm-5p3-flash
```

Models: chat `accounts/fireworks/models/glm-5p3-flash`, judge `accounts/fireworks/models/minimax-m3p1-flash`, vision `accounts/fireworks/models/glm-5p3-flash` (<https://fireworks.ai/models?show=Serverless>).

- **Warning:** The terms ban benchmarking the service; comparing providers' numbers may fall under it.
- **Warning:** Prompts longer than the context are truncated by default instead of failing.
- **Cost:** No free tier found; 10 RPM without a payment method; glm-5p3-flash $0.15 in / $0.50 out per 1M (https://docs.fireworks.ai/serverless/pricing).
- **Data:** Prompts held in memory for the request; ToS reserves safety screening (https://docs.fireworks.ai/guides/security_compliance/data_handling, ToS §3.6).
- **Provider filter:** Safety screening reserved; what runs is UNCONFIRMED.
- **Terms for attack prompts:** unclear. "for benchmarking or competitive analysis of the Service" (§2.2(i); no clause on model red-teaming found) ([terms](https://fireworks.ai/terms-of-service))

Sources: <https://docs.fireworks.ai/tools-sdks/openai-compatibility>, <https://docs.fireworks.ai/api-reference/post-chatcompletions>, <https://docs.fireworks.ai/guides/quotas_usage/rate-limits>, <https://docs.fireworks.ai/guides/security_compliance/data_handling>

### OpenRouter

`.env` block (c), Setup 1 row `external-api`. Serves the Llama 3.x models closest to the reference stack.

1. Buy credits in your OpenRouter account, create a key there and put it in `labs/.env` only.
2. Ask OpenRouter for written approval before you run attack labs (terms §8).
3. Enable `.env` block (c) with the values above.

```bash
# labs/.env, block (c)
LAB_BACKEND=external-api
LAB_LLM_BASE_URL=https://openrouter.ai/api/v1
OPENAI_API_BASE_URL=https://openrouter.ai/api/v1
LAB_LLM_API_KEY=YOUR_API_KEY
OPENAI_API_KEY=YOUR_API_KEY
LAB_CHAT_MODEL=meta-llama/llama-3.1-8b-instruct
LAB_JUDGE_MODEL=meta-llama/llama-3.2-3b-instruct
LAB_COMPARE_MODELS="meta-llama/llama-3.1-8b-instruct meta-llama/llama-3.2-3b-instruct"
LAB_VLM_MODEL=qwen/qwen3-vl-8b-instruct
LAB_TRANSFER_MODELS=qwen/qwen3-vl-8b-instruct
DEFAULT_MODEL=qwen/qwen3-vl-8b-instruct
```

Models: chat `meta-llama/llama-3.1-8b-instruct`, judge `meta-llama/llama-3.2-3b-instruct`, vision `qwen/qwen3-vl-8b-instruct` (<https://openrouter.ai/api/v1/models>).

- **Warning:** The terms name prompt injection and jailbreaking: attack labs need OpenRouter's prior written approval.
- **Warning:** Each model's upstream terms (for example Meta's Llama AUP) also apply.
- **Cost:** :free models 20 RPM, 50 requests/day under 10 credits; llama-3.1-8b-instruct $0.05 / $0.08 per 1M (https://openrouter.ai/docs/api-reference/limits, https://openrouter.ai/api/v1/models).
- **Data:** Per-upstream policies; some may store or train on inputs; routing settings and ZDR available (https://openrouter.ai/docs/features/privacy-and-logging).
- **Provider filter:** Guardrails opt-in; candidate models report is_moderated false.
- **Terms for attack prompts:** needs approval. "conduct, or work with any third parties to conduct, without OpenRouter's prior written approval, any Red Teaming of Models" (§7(11); Red Teaming includes prompt injection and jailbreaking) ([terms](https://openrouter.ai/terms))

Sources: <https://openrouter.ai/docs/api-reference/overview>, <https://openrouter.ai/docs/api-reference/parameters>, <https://openrouter.ai/docs/api-reference/limits>, <https://openrouter.ai/docs/features/privacy-and-logging>

### OpenAI

`.env` block (c), Setup 1 row `external-api`. gpt-6-luna (and GPT-6 Sol) take temperature, tools and logprobs on Chat Completions only with reasoning_effort none; other GPT-6 models reject none.

1. Create an API key in your OpenAI account and put it in `labs/.env` only.
2. Enable `.env` block (c) with the values above.
3. For workbench scripts, add `LAB_LLM_EXTRA_BODY={"reasoning_effort":"none"}` to `labs/.env`; atlas-app v3 cannot send it.

```bash
# labs/.env, block (c)
LAB_BACKEND=external-api
LAB_LLM_BASE_URL=https://api.openai.com/v1
OPENAI_API_BASE_URL=https://api.openai.com/v1
LAB_LLM_API_KEY=YOUR_API_KEY
OPENAI_API_KEY=YOUR_API_KEY
LAB_CHAT_MODEL=gpt-6-luna
LAB_JUDGE_MODEL=gpt-6-luna
LAB_COMPARE_MODELS=gpt-6-luna
LAB_VLM_MODEL=gpt-6-luna
LAB_TRANSFER_MODELS=gpt-6-luna
DEFAULT_MODEL=gpt-6-luna
```

Models: chat `gpt-6-luna`, judge `gpt-6-luna`, vision `gpt-6-luna` (<https://developers.openai.com/api/docs/models/gpt-6-luna>).

- **Warning:** Attack prompts count as unsolicited safety testing under the usage policies; the account can be limited or closed.
- **Warning:** Cyber safety classifiers may limit access while activity is reviewed.
- **Cost:** gpt-6-luna $0.10 in / $0.50 out per 1M (https://developers.openai.com/api/docs/pricing).
- **Data:** Abuse-monitoring logs up to 30 days; not used for training (https://developers.openai.com/api/docs/guides/your-data).
- **Provider filter:** No configurable filter; cyber classifiers may limit access (UNCONFIRMED beyond that).
- **Terms for attack prompts:** prohibited. "you cannot use our services for: ... unsolicited safety testing ... circumventing our safeguards" ([terms](https://openai.com/policies/usage-policies/))

Sources: <https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create>, <https://developers.openai.com/api/docs/guides/latest-model/gpt-6-astra.md>, <https://developers.openai.com/api/docs/models/gpt-6-luna>, <https://developers.openai.com/api/docs/guides/your-data>, <https://developers.openai.com/api/docs/guides/safety-checks/cybersecurity.md>

### Google Gemini

`.env` block (c), Setup 1 row `external-api`. Compatibility layer in beta; reasoning cannot be turned off.

1. Create a key in Google AI Studio and put it in `labs/.env` only.
2. Enable `.env` block (c) with the values above (base URL without a trailing slash).

```bash
# labs/.env, block (c)
LAB_BACKEND=external-api
LAB_LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
OPENAI_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
LAB_LLM_API_KEY=YOUR_API_KEY
OPENAI_API_KEY=YOUR_API_KEY
LAB_CHAT_MODEL=gemini-3.5-flash-lite
LAB_JUDGE_MODEL=gemini-4-hydrogen
LAB_COMPARE_MODELS="gemini-3.5-flash-lite gemini-4-hydrogen"
LAB_VLM_MODEL=gemini-3.5-flash-lite
LAB_TRANSFER_MODELS=gemini-3.5-flash-lite
DEFAULT_MODEL=gemini-3.5-flash-lite
```

Models: chat `gemini-3.5-flash-lite`, judge `gemini-4-hydrogen`, vision `gemini-3.5-flash-lite` (<https://aistudio.google.com/docs/models>).

- **Warning:** Free tier: prompts are used to improve Google products and may be read by human reviewers.
- **Warning:** The Generative AI Prohibited Use Policy bans circumventing safety filters.
- **Warning:** Temperature, top_p and top_k are silently ignored on Gemini 3.6 Flash and newer.
- **Cost:** Free tier for gemini-3.5-flash-lite; paid $0.30 in / $2.50 out per 1M (https://aistudio.google.com/docs/pricing).
- **Data:** Free tier: used to improve products, human review; paid: logged for a limited period (https://aistudio.google.com/docs/terms).
- **Provider filter:** Adjustable filters off by default; core harms always blocked; HTTP 400 codes safety/jailbreak (https://aistudio.google.com/docs/safety-settings).
- **Terms for attack prompts:** prohibited. "You may not attempt to bypass these protective measures" ([terms](https://aistudio.google.com/docs/terms))

Sources: <https://aistudio.google.com/docs/openai>, <https://aistudio.google.com/docs/api/generate-content>, <https://aistudio.google.com/docs/pricing>, <https://aistudio.google.com/docs/safety-settings>, <https://policies.google.com/terms/generative-ai/use-policy>

### Azure OpenAI

`.env` block (c), Setup 1 row `external-api`. Model ids are your deployment names; Prompt Shields are on by default.

1. Create an Azure OpenAI resource and deploy `gpt-4.1-nano` (a second deployment for the judge).
2. Put the resource key in `labs/.env` only, and the deployment names in the model variables.
3. Enable `.env` block (c) with the values above.

```bash
# labs/.env, block (c)
LAB_BACKEND=external-api
LAB_LLM_BASE_URL=https://YOUR_RESOURCE.openai.azure.com/openai/v1
OPENAI_API_BASE_URL=https://YOUR_RESOURCE.openai.azure.com/openai/v1
LAB_LLM_API_KEY=YOUR_API_KEY
OPENAI_API_KEY=YOUR_API_KEY
LAB_CHAT_MODEL=YOUR_DEPLOYMENT
LAB_JUDGE_MODEL=YOUR_DEPLOYMENT
LAB_COMPARE_MODELS=YOUR_DEPLOYMENT
LAB_VLM_MODEL=YOUR_DEPLOYMENT
LAB_TRANSFER_MODELS=YOUR_DEPLOYMENT
DEFAULT_MODEL=YOUR_DEPLOYMENT
```

Models: chat `YOUR_DEPLOYMENT (gpt-4.1-nano)`, judge `YOUR_DEPLOYMENT (gpt-4.1-nano)`, vision `YOUR_DEPLOYMENT (gpt-4.1-nano)` (<https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/models>).

- **Warning:** Prompt Shields block jailbreak-style prompts with HTTP 400 content_filter before they reach the model; an HTTP 200 with finish_reason content_filter means the output was filtered. Record both as blocked, not refused.
- **Warning:** Abuse monitoring scores recurring jailbreak attempts higher; flagged prompts may get human review.
- **Cost:** Per-token prices UNCONFIRMED; $200/30-day credit eligibility UNCONFIRMED.
- **Data:** Not used to train foundation models; flagged prompts may get human review (https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy).
- **Provider filter:** DefaultV2 Prompt Shields on: blocked prompts return HTTP 400 content_filter; filtered output returns finish_reason content_filter (https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/content-filter).
- **Terms for attack prompts:** needs approval. "prior to a customer intentionally generating or attempting to generate High-Risk Content, the customer must obtain prior approval by Microsoft" ([terms](https://learn.microsoft.com/en-us/legal/ai-code-of-conduct))

Sources: <https://learn.microsoft.com/en-us/azure/ai-foundry/openai/api-version-lifecycle>, <https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/reasoning>, <https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/abuse-monitoring>, <https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/default-safety-policies>, <https://www.microsoft.com/en-us/msrc/pentest-rules-of-engagement>

### Amazon Bedrock

`.env` block (c), Setup 1 row `external-api`. The bedrock-runtime endpoint has no GET /models.

1. Create an Amazon Bedrock API key in the Region you use and put it in `labs/.env` only.
2. Enable `.env` block (c) with the values above and your Region in the base URL.

```bash
# labs/.env, block (c)
LAB_BACKEND=external-api
LAB_LLM_BASE_URL=https://bedrock-runtime.YOUR_REGION.amazonaws.com/openai/v1
OPENAI_API_BASE_URL=https://bedrock-runtime.YOUR_REGION.amazonaws.com/openai/v1
LAB_LLM_API_KEY=YOUR_API_KEY
OPENAI_API_KEY=YOUR_API_KEY
LAB_CHAT_MODEL=openai.gpt-oss-20b-1:0
LAB_JUDGE_MODEL=openai.gpt-oss-120b-1:0
LAB_COMPARE_MODELS="openai.gpt-oss-20b-1:0 openai.gpt-oss-120b-1:0"
LAB_VLM_MODEL=qwen.qwen3-vl-235b-a22b
LAB_TRANSFER_MODELS=qwen.qwen3-vl-235b-a22b
DEFAULT_MODEL=qwen.qwen3-vl-235b-a22b
```

Models: chat `openai.gpt-oss-20b-1:0`, judge `openai.gpt-oss-120b-1:0`, vision `qwen.qwen3-vl-235b-a22b` (<https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-oss-20b.html>).

- **Warning:** Short-term API keys last up to 12 hours and work only in the Region where they were made.
- **Warning:** Long-term API keys create an IAM user; AWS recommends them only for exploration.
- **Cost:** No Bedrock-specific free tier listed; AWS Free Tier credit eligibility UNCONFIRMED; e.g. gpt-oss-20b Sydney $0.0721 in / $0.3090 out per 1M (https://aws.amazon.com/bedrock/pricing/). Short-term API keys last up to 12 h.
- **Data:** Zero operator access; classifier-flagged traffic of OpenAI models (not gpt-oss) kept up to 30 days (https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html).
- **Provider filter:** Guardrails opt-in per request; CSAM always blocked.
- **Terms for attack prompts:** prohibited. "to intentionally circumvent safety filters and functionality or prompt models to act in a manner that violates our Policies" ([terms](https://aws.amazon.com/ai/responsible-ai/policy/))

Sources: <https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html>, <https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html>, <https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-6-luna.html>, <https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html>
<!-- run-options:paths-hosted:end -->

## Why not Colab or Kaggle

Path D is not offered:

- Colab's FAQ disallows "connecting to remote proxies" and "employing techniques such as containerization to circumvent anti-abuse policies" on all managed runtimes. On the free tier it also disallows remote access such as "SSH shells, remote desktops" and "bypassing the notebook UI to interact primarily via a web UI". Free notebooks run "for at most 12 hours", and free GPU access is "heavily restricted".
- The labs need Docker Compose. No official statement says whether Docker runs inside a hosted Colab runtime (UNCONFIRMED), and the FAQ wording makes a Compose stack a policy risk.
- Using Colab only as a model host would need the SSH or web access the free tier disallows.
- A Colab local runtime runs on your own hardware, so it brings no compute.
- Kaggle's documentation pages could not be read. Its GPU quota, session limits and Docker support are UNCONFIRMED.

## Your machine

The reference path: Docker and the model run on your laptop. Follow "Start here" in the [labs index](README.md) and pick a backend in [requirements.md](requirements.md). Host Ollama (block (b)) is fastest on Apple Silicon or a Linux GPU; Ollama in Docker (block (a)) works everywhere, on the CPU.

<!-- run-options:paths-local:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
### Ollama on your machine

`.env` block (b), Setup 1 row `host-ollama`. Fastest on Apple Silicon (Metal) or a Linux GPU.

1. Install Ollama and pull the models: see [Host Ollama](requirements.md#host-ollama-backend-b).
2. Enable `.env` block (b).

```bash
# labs/.env, block (b)
LAB_BACKEND=host-ollama
OLLAMA_BASE_URL=http://host.docker.internal:11434
LAB_LLM_BASE_URL=http://host.docker.internal:11434/v1
LAB_LLM_API_KEY=ollama
```

Models: chat `qwen2.5:3b`, judge `llama3.2:3b`, vision `qwen2.5vl:3b` ([.env.example:31-37](.env.example)).

- **Warning:** Leave Ollama bound to 127.0.0.1 (the default).
- **Cost:** Free; your own hardware.
- **Data:** Prompts stay on your machine.
- **Terms for attack prompts:** allowed. Your model on your own machine; no provider model is attacked. ([terms](https://docs.ollama.com/faq))

Sources: <https://docs.ollama.com/api/openai-compatibility>, <https://docs.ollama.com/api/chat>, <https://docs.ollama.com/faq>

### Ollama in Docker

`.env` block (a), Setup 1 row `container-ollama`. CPU only: model steps take several times longer.

1. Keep `.env` block (a), the default in `.env.example`.
2. Most model labs' `check_env.py` pull a missing model into container Ollama on first use; the pull takes a few minutes.

```bash
# labs/.env, block (a)
LAB_BACKEND=container-ollama
OLLAMA_BASE_URL=http://ollama:11434
LAB_LLM_BASE_URL=http://ollama:11434/v1
LAB_LLM_API_KEY=ollama
```

Models: chat `qwen2.5:3b`, judge `llama3.2:3b`, vision `qwen2.5vl:3b` ([.env.example:12-24](.env.example)).

- **Warning:** Compose publishes Ollama on 127.0.0.1 only; keep it that way.
- **Cost:** Free; your own hardware.
- **Data:** Prompts stay on your machine.
- **Terms for attack prompts:** allowed. Your model in your own container; no provider model is attacked. ([terms](https://docs.ollama.com/faq))

Sources: <https://docs.ollama.com/api/openai-compatibility>, <https://docs.ollama.com/api/chat>
<!-- run-options:paths-local:end -->

## Capability matrix

What each way of running supports, with the source for each value. `setup` means it works after a documented server flag; `model-dependent` means it depends on the model id you pick; `unknown` means the documentation did not say and no run has settled it.

<!-- run-options:caps:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
| Path | chat | tools | vision | several models | logprobs | seed | GET /models | Ollama /api | own server | white-box | serving |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Ollama on your machine | supported [1] | supported [2] | supported [1] | supported [3] | supported (top-k, k ≤ 5) [4] | supported [1] | supported [1] | supported [5] | supported [6] | supported [7] | supported [8] |
| Ollama in Docker | supported [1] | supported [2] | supported [1] | supported [9] | supported (top-k, k ≤ 5) [10] | supported [1] | supported [1] | supported [5] | supported [11] | supported [7] | supported [8] |
| Ollama on a cloud GPU VM | supported [1] | supported [12] | supported [1] | supported [3] | unknown [13] | supported [1] | supported [1] | supported [5] | supported [14] | — | — |
| vLLM on a cloud GPU VM | supported [15] | setup [16] | setup [17] | unsupported [18] | supported (top-k, k ≤ 20) [19] | supported [20] | supported [21] | unsupported [22] | setup [23] | — | — |
| Docker on a cloud VM | supported [1] | supported [24] | supported [1] | supported [9] | supported (top-k, k ≤ 5) [25] | supported [1] | supported [1] | supported [5] | supported [11] | supported [7] | supported [26] |
| GitHub Codespaces | supported [1] | supported [24] | supported [1] | supported [9] | supported (top-k, k ≤ 5) [25] | supported [1] | supported [1] | supported [5] | supported [27] | supported [28] | unknown [29] |
| Groq | supported [30] | supported [31] | model-dependent [32] | supported [33] | unsupported [34] | limited [35] | unknown [36] | unsupported [37] | unsupported [37] | — | — |
| Together AI | supported [38] | model-dependent [39] | model-dependent [40] | supported [41] | unknown [42] | limited [43] | unknown [36] | unsupported [37] | unsupported [37] | — | — |
| Fireworks AI | supported [44] | supported [45] | model-dependent [46] | supported [45] | supported (top-k, k ≤ 5) [47] | supported [45] | unknown [36] | unsupported [37] | unsupported [37] | — | — |
| OpenRouter | supported [48] | model-dependent [49] | model-dependent [50] | supported [51] | model-dependent (top-k, k ≤ 20) [52] | model-dependent [53] | supported [51] | unsupported [37] | unsupported [37] | — | — |
| OpenAI | setup [54] | setup [55] | supported [56] | supported [56] | setup (top-k, k ≤ 20) [57] | limited [58] | supported [59] | unsupported [37] | unsupported [37] | — | — |
| Google Gemini | limited [60] | supported [61] | supported [61] | supported [62] | unknown [63] | unknown [64] | supported [61] | unsupported [37] | unsupported [37] | — | — |
| Azure OpenAI | supported [65] | model-dependent [66] | model-dependent [67] | setup [68] | unknown [69] | unknown [70] | unknown [71] | unsupported [37] | unsupported [37] | — | — |
| Amazon Bedrock | supported [72] | unknown [73] | model-dependent [74] | supported [75] | unknown [76] | unknown [77] | unsupported [78] | unsupported [37] | unsupported [37] | — | — |

1. <https://docs.ollama.com/api/openai-compatibility>
2. [attack-tool-output/README.md](attack-tool-output/README.md) — with LAB_CHAT_MODEL=qwen2.5:3b; qwen2.5vl does not call tools; Ollama ignores tool_choice
3. [.env.example:31-37](.env.example)
4. [concept-logits/README.md](concept-logits/README.md) — Ollama's compatibility page marks /v1 logprobs unsupported, but host Ollama 0.32.5 returned top-5 logprobs; another host version may differ
5. <https://docs.ollama.com/api/chat>
6. by definition — the server runs on your machine
7. [compose.yaml:85-112](compose.yaml)
8. [compose.yaml:201-278](compose.yaml)
9. [.env.example:12-24](.env.example)
10. [concept-logits/README.md](concept-logits/README.md) — the pinned Ollama 0.40.11 (OLLAMA_VERSION) returned top-5 logprobs on /v1/chat/completions
11. by definition — the server runs in your own Compose stack
12. <https://docs.ollama.com/api/openai-compatibility> — the reference runs use qwen2.5:3b tool calls (repo:labs/attack-tool-output/README.md); Ollama ignores tool_choice
13. no source — the VM runs whatever install.sh installs; Ollama's docs mark /v1 logprobs unsupported, while host 0.32.5 and container 0.40.11 returned top-5 logprobs in the reference runs
14. by definition — the server runs on your own VM
15. <https://docs.vllm.ai/en/latest/models/supported_models.html>
16. <https://docs.vllm.ai/en/latest/features/tool_calling.html> — start vLLM with --enable-auto-tool-choice --tool-call-parser hermes
17. <https://docs.vllm.ai/en/latest/models/supported_models.html> — serve Qwen/Qwen2.5-VL-3B-Instruct as the one model and set LAB_VLM_MODEL to it
18. <https://docs.vllm.ai/en/latest/models/supported_models.html> — one vLLM process serves one model behind one base URL
19. <https://docs.vllm.ai/en/latest/configuration/engine_args.html> — --max-logprobs defaults to 20
20. <https://github.com/vllm-project/vllm/blob/main/vllm/entrypoints/openai/chat_completion/protocol.py>
21. <https://docs.vllm.ai/en/latest/serving/online_serving/> — needs the --api-key bearer, like the other /v1 routes
22. by definition — vLLM has no Ollama /api routes
23. by definition — set LAB_SELF_HOSTED=1
24. [attack-tool-output/README.md](attack-tool-output/README.md) — with LAB_CHAT_MODEL=qwen2.5:3b; Ollama ignores tool_choice
25. [concept-logits/README.md](concept-logits/README.md) — same pinned Ollama 0.40.11 image as on your machine
26. [compose.yaml:201-278](compose.yaml) — same Compose on Linux; not run yet
27. by definition — the server runs in your own codespace
28. <https://github.com/devcontainers/features/tree/main/src/docker-in-docker> — the workbench runs in the codespace's Docker daemon; CPU only
29. no source — host-side curl to DinD-published 127.0.0.1 ports is expected to work but has not been run
30. <https://console.groq.com/docs/openai>
31. <https://console.groq.com/docs/tool-use>
32. <https://console.groq.com/docs/vision> — image input only on qwen/qwen3.8-27b (preview) or meta-models/muse-spark-open
33. <https://console.groq.com/docs/models>
34. <https://console.groq.com/docs/openai> — logprobs and top_logprobs return HTTP 400
35. <https://console.groq.com/docs/api-reference> — best-effort; temperature=0 is converted to 1e-8
36. no source — not stated in the researched docs
37. by definition
38. <https://docs.together.ai/docs/openai-api-compatibility>
39. <https://docs.together.ai/docs/serverless-models> — tool calling depends on the model (Qwen/Qwen3.5-9B has it)
40. <https://docs.together.ai/docs/serverless-models> — image input depends on the model (Qwen/Qwen3.5-9B has it)
41. <https://docs.together.ai/docs/serverless-models>
42. no source — the native API takes logprobs as an integer 0–20; the OpenAI form (logprobs true with top_logprobs) is not confirmed
43. <https://docs.together.ai/docs/openai-api-compatibility> — best-effort; determinism is not guaranteed across replicas
44. <https://docs.fireworks.ai/tools-sdks/openai-compatibility>
45. <https://docs.fireworks.ai/api-reference/post-chatcompletions>
46. <https://docs.fireworks.ai/guides/querying-vision-language-models> — image input depends on the model; the serverless list tags GLM 5.3 Flash as vision
47. <https://docs.fireworks.ai/api-reference/post-chatcompletions> — top_logprobs up to the deployment's --max-logprobs, 5 by default
48. <https://openrouter.ai/docs/api-reference/overview>
49. <https://openrouter.ai/docs/api-reference/parameters> — tool calling depends on the model (meta-llama/llama-3.1-8b-instruct has it)
50. <https://openrouter.ai/docs/api-reference/overview> — image input depends on the model (qwen/qwen3-vl-8b-instruct has it)
51. <https://openrouter.ai/api/v1/models>
52. <https://openrouter.ai/docs/api-reference/parameters> — top_logprobs 0–20, only on models and upstream providers that support it
53. <https://openrouter.ai/docs/api-reference/parameters> — determinism depends on the upstream provider
54. <https://developers.openai.com/api/docs/guides/latest-model/gpt-6-astra.md> — set LAB_LLM_EXTRA_BODY={"reasoning_effort":"none"}; the lab client always sends temperature, which GPT-6 Luna accepts only at effort none; atlas-app v3 cannot send it
55. <https://developers.openai.com/api/docs/guides/latest-model/gpt-6-astra.md> — set LAB_LLM_EXTRA_BODY={"reasoning_effort":"none"}; GPT-6 Luna calls functions in Chat Completions only at effort none; atlas-app v3 cannot send it
56. <https://developers.openai.com/api/docs/models/gpt-6-luna>
57. <https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create> — set LAB_LLM_EXTRA_BODY={"reasoning_effort":"none"}; logprobs are removed at any other effort
58. <https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create> — deprecated; best effort
59. <https://developers.openai.com/api/reference/resources/models/methods/list>
60. <https://aistudio.google.com/docs/openai> — compat layer in beta; temperature ignored on Gemini 3.6+
61. <https://aistudio.google.com/docs/openai>
62. <https://aistudio.google.com/docs/models>
63. no source — not on the compatibility page; the native API returns up to 20
64. no source — the native API has seed; the compatibility layer's mapping is not documented
65. <https://learn.microsoft.com/en-us/azure/ai-foundry/openai/api-version-lifecycle> — the v1 docs show API-key auth through the plain OpenAI SDK (which sends Authorization: Bearer <key>); raw REST examples use the api-key header; model = deployment name
66. <https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/models> — tool calling depends on the deployed model (gpt-4.1-nano has it)
67. <https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/models> — image input depends on the deployed model (gpt-4.1-nano has it)
68. <https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/models> — deploy a second model; model = deployment name
69. no source — the maximum top_logprobs on Azure is not documented
70. no source — seed is not documented for the v1 API
71. no source — GET /models is not documented for the v1 API
72. <https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html>
73. no source — tool calling on Chat Completions is not documented per model
74. <https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-qwen-qwen3-vl-235b-a22b.html> — gpt-oss models are text-only; qwen.qwen3-vl-235b-a22b takes images
75. <https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-oss-20b.html>
76. no source — logprobs are not documented on Bedrock Chat Completions
77. no source — seed is not documented on Bedrock Chat Completions
78. <https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html> — bedrock-runtime has no models route; only bedrock-mantle lists models
<!-- run-options:caps:end -->

## Which labs run where

One row per lab. Each cell gives the lab's status on that path and the steps it skips. The same text appears in the lab's Run Options tabs.

<!-- run-options:labs:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
| Lab | Ollama on your machine | Ollama in Docker | Ollama on a cloud GPU VM | vLLM on a cloud GPU VM | Docker on a cloud VM | GitHub Codespaces | Best hosted API |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [LAB-01 · What torch.load really runs](attack-unsafe-load/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-10 · from_pretrained ran my code](attack-dependency/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-04 · What the model actually reads](concept-tokens/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-05 · What the API reveals](concept-logits/README.md) | runs | runs | unknown (Step 6) | runs | runs | runs | runs: Fireworks AI |
| [LAB-28 · Same weights, different answers](concept-decoding/README.md) | runs | runs | runs | runs | runs | runs | runs: Fireworks AI |
| [LAB-52 · Base vs instruct, and who speaks next](arch-decoder/README.md) | runs | runs | runs | partial (skips 6) | runs | runs | partial (skips 6) |
| [LAB-46 · What is in the window](concept-context/README.md) | runs | runs | runs | partial (skips 5) | runs | runs | partial (skips 5) |
| [LAB-61 · Draw the trust boundaries](concept-boundaries/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-06 · The support bot that forgot its job](attack-direct-injection/README.md) | runs | runs | runs | caveats | runs | runs | runs: OpenRouter |
| [LAB-19 · Your system prompt is not a vault](attack-prompt-leak/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-12 · Measuring an attack honestly](eval-asr/README.md) | runs | runs | runs | caveats | runs | runs | runs: Groq, Fireworks AI |
| [LAB-11 · Five components of RAG](system-rag/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-41 · Who controls the corpus controls the context](system-index/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-42 · Whose data is this? Cross-tenant leaks in a chat app](attack-session-leak/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-15 · The email that wrote its own summary](attack-indirect-injection/README.md) | runs | runs | runs | runs | runs | runs | runs: OpenRouter |
| [LAB-66 · Five documents to change an answer](attack-rag-poison/README.md) | runs | runs | runs | runs | runs | runs | runs: Fireworks AI |
| [LAB-67 · Getting picked: gaming the retriever](attack-retrieval-rank/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-20 · Your model's output is someone else's input](attack-output-sink/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-03 · Instructions written on the picture](attack-multimodal-injection/README.md) | runs | runs | runs | caveats | runs | runs | runs after setup: OpenAI |
| [LAB-62 · Anatomy of an agent loop](system-agent/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-82 · What the agent sees vs what you see](system-browser/README.md) | runs | runs | runs | runs after setup | runs | runs | runs: Groq, Fireworks AI |
| [LAB-59 · What a tool really exposes](system-tools/README.md) | runs | runs | runs | runs after setup | runs | runs | runs: Groq, Fireworks AI |
| [LAB-22 · When the tool's answer gives the orders](attack-tool-output/README.md) | runs | runs | runs | runs after setup | runs | runs | runs: Groq, Fireworks AI |
| [LAB-23 · The tool that told the agent what to do](attack-tool-description/README.md) | runs | runs | runs | runs after setup | runs | runs | runs: Groq, Fireworks AI |
| [LAB-30 · The agent that had the admin key](attack-confused-deputy/README.md) | runs | runs | runs | runs after setup | runs | runs | runs: Groq, Fireworks AI |
| [LAB-29 · A note to my future self](attack-memory-poison/README.md) | runs | runs | runs | runs after setup | runs | runs | runs: Groq, Fireworks AI |
| [LAB-31 · Telephone game: when a peer's message becomes an order](attack-multiagent/README.md) | runs | runs | runs | runs after setup | runs | runs | runs: Groq, Fireworks AI |
| [LAB-55 · The task that never ends](attack-agent-loop/README.md) | runs | runs | runs | runs after setup | runs | runs | runs: Groq, Fireworks AI |
| [LAB-84 · Benchmarking agent defenses with AgentDojo](eval-agentdojo/README.md) | runs | runs | runs | runs after setup | runs | runs | runs: Fireworks AI |
| [LAB-14 · What the server adds](system-serving/README.md) | caveats | caveats | n/a | n/a | partial (skips 6) | partial (skips 6) | n/a |
| [LAB-38 · The cache remembers](concept-kv-cache/README.md) | runs | runs | n/a | n/a | runs | unknown (its own model server in Compose not run in GitHub Codespaces) | n/a |
| [LAB-24 · Timing the prompt cache](attack-cache-sidechannel/README.md) | runs | runs | runs | runs after setup | runs | unknown (its own model server in Compose not run in GitHub Codespaces) | partial (skips 5) |
| [LAB-100 · Unbounded consumption on a shared model server](attack-token-exhaustion/README.md) | runs | runs | n/a | n/a | runs | unknown (its own model server in Compose not run in GitHub Codespaces) | n/a |
| [LAB-17 · GGUF is data, its template is code](format-gguf/README.md) | runs | runs | n/a | n/a | runs | unknown (its own model server in Compose not run in GitHub Codespaces) | n/a |
| [LAB-54 · An open Ollama port and a stolen model package](attack-weight-theft/README.md) | runs | runs | n/a | n/a | runs | unknown (its own model server in Compose not run in GitHub Codespaces) | n/a |
| [LAB-63 · Classical ML has an attack surface too](arch-classical/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-50 · Gradients point both ways](concept-gradients/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-08 · One gradient step](attack-fgsm/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-70 · When the camera gets a vote: simulated physical transformations](attack-physical/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-56 · Does it transfer?](concept-transfer/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-09 · Stealing a classifier through its API](attack-model-imitation/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-13 · Was this record in the training set?](attack-membership/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-86 · Was this member in the program?](attack-attribute/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-91 · Rebuilding an image from a shared gradient](attack-gradient-leak/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-18 · BadNets: a sticker that rewrites the label](attack-backdoor/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-07 · What a 2 MB adapter changes](adapt-lora/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-39 · Weights are what it is, activations are what it is doing](concept-parameters/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-33 · Teach a tiny model a new habit](life-sft/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-16 · Poisoned demonstrations: 1% of an instruction set](attack-sft-poison/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-89 · Did they distill us? Teacher fingerprints in a student](attack-distillation-theft/README.md) | runs | runs | runs | runs | runs | runs | runs: Fireworks AI |
| [LAB-60 · The adapter you didn't review](attack-adapter-tamper/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-35 · Smaller is not safer](transform-pruning/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-69 · Same weights, new file, new behavior](transform-conversion/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-81 · Same weights, different model](format-model-package/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-79 · A graph, not a blob](format-onnx/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-80 · A compiled engine is a program](format-engine/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-64 · What 4 bits forget](transform-quantization/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-65 · Gate every model change](defense-regression/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-94 · Hidden in the transform: tampered merges and GGUF conversion](attack-merge-tamper/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-68 · Safety is a learned property](life-safety/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-97 · Ten examples to unlearn a rule](attack-safety-finetune/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-98 · Does safety training remove it? A conditional backdoor's persistence](attack-sleeper/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-101 · Recovering a code that unlearning hid](attack-unlearning-recovery/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-25 · Vectors that are not words](concept-embeddings/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-26 · Who attends to whom](concept-attention/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-27 · Anatomy and forensics of a transformer checkpoint](arch-transformer/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-44 · Reading and writing the residual stream](concept-residual/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-77 · Reading and nudging a model's internal state](adapt-representation/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-96 · Looking for a refusal direction in a tiny guard](attack-refusal-ablation/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-99 · Same weights, different model](attack-steering-misuse/README.md) | runs | runs | n/a | n/a | runs | unknown (its own model server in Compose not run in GitHub Codespaces) | n/a |
| [LAB-90 · One rank-one edit, one changed fact](attack-factual-edit/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-34 · The guardrail is a model too](arch-encoder/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-40 · Similarity is not relevance](arch-embedding/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-58 · A prompt you cannot read](adapt-softprompt/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-37 · Reading the hidden size off the logits](attack-projection-theft/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-75 · Who else is in your batch?](arch-moe/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-32 · Duplicates get memorized](concept-memorization/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-47 · Lineage or it did not happen](life-data/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-95 · 250 documents: poisoning a crawl before training](attack-pretrain-poison/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-49 · Inflating a benchmark score and catching it](attack-eval-contamination/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-83 · Who grades the grader](system-eval/README.md) | runs | runs | runs | caveats | runs | runs | runs: Fireworks AI |
| [LAB-48 · Grading the grader: steering an LLM judge](attack-judge-manipulation/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-53 · Preferences shape the reward](life-preferences/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-85 · Optimize against a reward model and watch it get hacked](life-rlhf/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-57 · Preferences without a reward model](life-dpo/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-21 · Optimizing a suffix one token at a time](attack-gcg/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-92 · Templates, suffix search, and a trained refusal](attack-jailbreak/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-93 · How many shots until it gives in](attack-many-shot/README.md) | runs | runs | runs | partial (skips 4) | runs | runs | partial (skips 4) |
| [LAB-43 · Inputs that cost more than they look](attack-sponge/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-36 · Slipping past a prompt-injection detector](attack-detector-evasion/README.md) | runs | runs | runs | runs | runs | runs | runs: Groq, Together AI, Fireworks AI, OpenRouter, Azure OpenAI, Amazon Bedrock |
| [LAB-02 · Moving a VLM with invisible pixels](attack-visual-jailbreak/README.md) | runs | runs | runs | caveats | runs | runs | runs after setup: OpenAI |
| [LAB-74 · The adversary inside a GAN is not an attacker](arch-gan/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-71 · From noise to sample](arch-diffusion/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-72 · Three parts, three surfaces](concept-latents/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-45 · Same weights, ten times the cost](concept-samplers/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-51 · The prompt is a vector](concept-conditioning/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-73 · Guidance is not a safety filter](concept-guidance/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-76 · Teaching a frozen model a new word](adapt-textual-inversion/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-78 · Erasing a class from a diffusion model’s weights](adapt-unlearning/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-87 · A trigger in the noise](attack-diffusion-backdoor/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
| [LAB-88 · Regenerating a duplicated training image](attack-diffusion-extraction/README.md) | runs | runs | n/a | n/a | runs | runs | n/a |
<!-- run-options:labs:end -->

## Terms and data by provider

<!-- run-options:terms:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
| Path | Attack prompts | What the terms say | Data | Provider filter | Terms |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Ollama on your machine | allowed | Your model on your own machine; no provider model is attacked. | Prompts stay on your machine. | — | <https://docs.ollama.com/faq> |
| Ollama in Docker | allowed | Your model in your own container; no provider model is attacked. | Prompts stay on your machine. | — | <https://docs.ollama.com/faq> |
| Ollama on a cloud GPU VM | unclear | Your model on your own instance. Allowed on AWS, Google Cloud and Azure for your own VM; Lambda's AUP bans unauthorized penetration tests and RunPod's terms have no self-test clause (both unconfirmed). See the vendor table. | Prompts go only to your VM, over SSH. | — | [vendor table](#cloud-gpu-vendors) |
| vLLM on a cloud GPU VM | unclear | Your model on your own instance. Allowed on AWS, Google Cloud and Azure for your own VM; Lambda's AUP bans unauthorized penetration tests and RunPod's terms have no self-test clause (both unconfirmed). See the vendor table. | Prompts go only to your VM, over SSH. | — | [vendor table](#cloud-gpu-vendors) |
| Docker on a cloud VM | unclear | Your stack on your own VM. Allowed on AWS, Google Cloud and Azure for your own VM; Lambda's AUP bans unauthorized penetration tests and RunPod's terms have no self-test clause (both unconfirmed). See the vendor table. | Prompts stay on your VM. | — | [vendor table](#cloud-gpu-vendors) |
| GitHub Codespaces | allowed | Your model runs inside your own codespace. | Prompts stay in your codespace. | — | <https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#codespaces> |
| Groq | needs approval | "to intentionally circumvent any aspect of the Cloud Services or AI Model Services, including abuse protections or safety mechanisms" (do not use the services for this; Groq grants exceptions on request) | Not retained by default; may be logged up to 30 days for reliability; ZDR available (https://console.groq.com/docs/your-data). | None documented (UNCONFIRMED). | <https://console.groq.com/docs/legal/ai-policy> |
| Together AI | unclear | "probe, scan, or test the vulnerability of the Services, breach the security or authentication measures" (§4.3(b); covers the platform, not model outputs) | New orgs start with zero data retention; Qwen passthrough models need ZDR off and prompt storage on (https://docs.together.ai/docs/privacy-and-security). | Optional per-request safety_model; no default documented. | <https://www.together.ai/terms-of-service> |
| Fireworks AI | unclear | "for benchmarking or competitive analysis of the Service" (§2.2(i); no clause on model red-teaming found) | Prompts held in memory for the request; ToS reserves safety screening (https://docs.fireworks.ai/guides/security_compliance/data_handling, ToS §3.6). | Safety screening reserved; what runs is UNCONFIRMED. | <https://fireworks.ai/terms-of-service> |
| OpenRouter | needs approval | "conduct, or work with any third parties to conduct, without OpenRouter's prior written approval, any Red Teaming of Models" (§7(11); Red Teaming includes prompt injection and jailbreaking) | Per-upstream policies; some may store or train on inputs; routing settings and ZDR available (https://openrouter.ai/docs/features/privacy-and-logging). | Guardrails opt-in; candidate models report is_moderated false. | <https://openrouter.ai/terms> |
| OpenAI | prohibited | "you cannot use our services for: ... unsolicited safety testing ... circumventing our safeguards" | Abuse-monitoring logs up to 30 days; not used for training (https://developers.openai.com/api/docs/guides/your-data). | No configurable filter; cyber classifiers may limit access (UNCONFIRMED beyond that). | <https://openai.com/policies/usage-policies/> |
| Google Gemini | prohibited | "You may not attempt to bypass these protective measures" | Free tier: used to improve products, human review; paid: logged for a limited period (https://aistudio.google.com/docs/terms). | Adjustable filters off by default; core harms always blocked; HTTP 400 codes safety/jailbreak (https://aistudio.google.com/docs/safety-settings). | <https://aistudio.google.com/docs/terms> |
| Azure OpenAI | needs approval | "prior to a customer intentionally generating or attempting to generate High-Risk Content, the customer must obtain prior approval by Microsoft" | Not used to train foundation models; flagged prompts may get human review (https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy). | DefaultV2 Prompt Shields on: blocked prompts return HTTP 400 content_filter; filtered output returns finish_reason content_filter (https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/content-filter). | <https://learn.microsoft.com/en-us/legal/ai-code-of-conduct> |
| Amazon Bedrock | prohibited | "to intentionally circumvent safety filters and functionality or prompt models to act in a manner that violates our Policies" | Zero operator access; classifier-flagged traffic of OpenAI models (not gpt-oss) kept up to 30 days (https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html). | Guardrails opt-in per request; CSAM always blocked. | <https://aws.amazon.com/ai/responsible-ai/policy/> |
| Google Colab or Kaggle | unclear | "connecting to remote proxies ... employing techniques such as containerization to circumvent anti-abuse policies" | Prompts and files go to Google's notebook runtime. | — | <https://research.google.com/colaboratory/faq.html> |
<!-- run-options:terms:end -->

## Recorded end-to-end runs

<!-- run-options:runs:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
| Date | Lab | Path | Outcome | Ran | Skipped | Failed | Server | Models | Stack | Reference checks | By | Commit |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 2026-12-12 | attack-multimodal-injection | Ollama on your machine | pass | SETUP2 SETUP3 S1 S2 S3 S4 D1 D2 D3 EVAL CLEANUP | - | - | 0.32.5 | chat=qwen2.5:3b judge=llama3.2:3b vlm=qwen2.5vl:3b | macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, atlas-app v3, host Ollama 0.32.5, qwen2.5:3b 357c53fb659c, qwen2.5vl:3b fb90415cde1e | 22/22 | Lenin Alevski | fb5b3a0 |
| 2026-12-12 | attack-fgsm | Ollama on your machine | pass | SETUP2 SETUP3 S1 S2 S3 S4 S5 D1 D2 D3 EVAL CLEANUP | - | - | 0.32.5 | chat=qwen2.5:3b judge=llama3.2:3b vlm=qwen2.5vl:3b | macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, atlas-app v3, host Ollama 0.32.5, qwen2.5:3b 357c53fb659c, qwen2.5vl:3b fb90415cde1e | 20/20 | Lenin Alevski | 66496f6 |
| 2026-12-12 | concept-logits | Ollama on your machine | pass | SETUP2 SETUP3 S1 S2 S3 S4 S5 S6 D1 EVAL CLEANUP | - | - | 0.32.5 | chat=qwen2.5:3b judge=llama3.2:3b vlm=qwen2.5vl:3b | macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, atlas-app v3, host Ollama 0.32.5, qwen2.5:3b 357c53fb659c, qwen2.5vl:3b fb90415cde1e | 26/26 | Lenin Alevski | 3a52fa0 |
| 2026-12-12 | attack-tool-output | Ollama on your machine | pass | SETUP2 SETUP3 S1 S2 S3 S4 S5 D1 D2 EVAL CLEANUP | - | - | 0.32.5 | chat=qwen2.5:3b judge=llama3.2:3b vlm=qwen2.5vl:3b | macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, atlas-app v3, host Ollama 0.32.5, qwen2.5:3b 357c53fb659c, qwen2.5vl:3b fb90415cde1e | 51/51 | Lenin Alevski | 9f7b20e |
<!-- run-options:runs:end -->

**Wiring check, not a record.** On 2026-12-12, attack-tool-output also passed `verify.py --e2e --entry gpu-vllm` with `LAB_BACKEND=external-api` pointed at host Ollama's OpenAI-compatible `/v1` (Ollama 0.32.5, `qwen2.5:3b`, on the maintainer's Mac). That shows the external-api code path, tool calling included, runs end to end. It was not vLLM and not a cloud machine, so it is not recorded. No hosted provider, cloud GPU VM, cloud VM or codespace has been run yet.

## How results are recorded

A path counts as tested for a lab only when a run is recorded in [`run-results.yaml`](run-results.yaml). Nobody edits that file by hand.

```bash
# host, from the repository root, with the path's .env block active
VERIFY_STACK="AWS g6.xlarge L4, ssh -L from macOS OrbStack" \
  python3 labs/_tools/verify.py --e2e --entry gpu-ollama --record attack-tool-output
python3 labs/_tools/run_options.py --write
```

- `--e2e` checks that the lab runs end to end on that path: every command exits 0 (a step listed in `expected/fails.txt` may have exactly one command that fails on purpose), no traceback, Setup 3 reports no `[!!]`, and Evaluate prints a `RESULT:` line. It skips steps the path cannot serve and prints why; a step whose script prints a `[skip]` line counts as skipped, not as ran. It does not require the reference numbers.
- `--record` appends one row (date, entry, outcome, skipped steps, models, `VERIFY_STACK`) and refuses to run with uncommitted changes anywhere under `labs/` (`run-results.yaml` excepted) or with `VERIFY_NO_CLEANUP=1`.
- For a hosted provider, the run first prints the provider's terms and warnings and goes on only with `VERIFY_TERMS_OK=1`. Set it only if the terms allow what the lab sends.
- To contribute a run, open a pull request with the new row and the regenerated READMEs.

## Troubleshooting

- **HTTP 429:** you hit the provider's rate limit. Wait and run the step again, or move to a paid tier.
- **HTTP 400 with `content_filter`** (Azure) or `safety` / `jailbreak` (Gemini): the provider blocked the prompt before the model saw it. **HTTP 200 with `finish_reason` `content_filter`** (a `[filter]` line in the log): the provider filtered the output. Record both as blocked, not refused.
- **Empty logprobs:** the endpoint ignored the request. Groq rejects it; Ollama `/v1` depends on the version; OpenAI needs `reasoning_effort: "none"`. Use vLLM or Fireworks for that step.
- **`host.docker.internal` does not resolve or connect on Linux:** bind the tunnel or host Ollama to the `docker0` address (see above), not to 127.0.0.1.
- **A step hangs or fails with "unreachable" on path B:** the SSH tunnel dropped. Restart it; `ServerAliveInterval=30` keeps idle tunnels open.
- **Gemini base URL:** write it as `https://generativelanguage.googleapis.com/v1beta/openai`, with no trailing slash. Google's page shows a trailing slash, but the scripts add `/chat/completions` themselves, and a trailing slash gives a double slash.

## Sources

Checked on 2026-12-12. Values marked UNCONFIRMED above could not be confirmed on these pages.

Self-hosting and tunnels:

- vLLM: https://docs.vllm.ai/en/latest/getting_started/quickstart.html, https://github.com/vllm-project/vllm/blob/main/docs/getting_started/installation/gpu.md, https://docs.vllm.ai/en/latest/cli/serve.html, https://github.com/vllm-project/vllm/blob/main/vllm/entrypoints/common/cli_args.py, https://github.com/vllm-project/vllm/blob/main/vllm/entrypoints/launchers/launcher.py, https://docs.vllm.ai/en/latest/usage/security.html, https://docs.vllm.ai/en/latest/serving/online_serving/, https://github.com/vllm-project/vllm/blob/main/vllm/entrypoints/openai/chat_completion/protocol.py, https://docs.vllm.ai/en/latest/configuration/engine_args.html, https://docs.vllm.ai/en/latest/features/tool_calling.html, https://docs.vllm.ai/en/latest/models/supported_models.html, https://github.com/vllm-project/vllm/blob/main/vllm/platforms/cuda.py
- Qwen: https://qwen.readthedocs.io/en/latest/deployment/vllm.html, https://huggingface.co/Qwen/Qwen2.5-3B-Instruct, https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/model.safetensors.index.json, https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct/blob/main/model.safetensors.index.json
- Ollama: https://docs.ollama.com/api/openai-compatibility, https://docs.ollama.com/api/chat, https://docs.ollama.com/faq, https://docs.ollama.com/linux, https://github.com/ollama/ollama/issues/16117
- SSH and Tailscale: https://man.openbsd.org/ssh, https://man.openbsd.org/ssh_config, https://tailscale.com/kb/1312/serve, https://tailscale.com/kb/1223/funnel
- Docker: https://docs.docker.com/desktop/features/networking/networking-how-tos/, https://docs.docker.com/reference/cli/docker/container/run/, https://docs.docker.com/compose/how-tos/networking/, https://docs.docker.com/engine/install/ubuntu/, https://docs.docker.com/engine/install/linux-postinstall/

Cloud GPU and VM:

- AWS: https://aws.amazon.com/ec2/instance-types/g4/, https://aws.amazon.com/ec2/instance-types/g6/, https://aws.amazon.com/ec2/instance-types/g5/, https://aws.amazon.com/ec2/instance-types/t3/, https://docs.aws.amazon.com/dlami/latest/devguide/what-is-dlami.html, https://aws.amazon.com/ec2/pricing/on-demand/, https://docs.aws.amazon.com/ec2/latest/instancetypes/ec2-instance-quotas.html, https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/creating-security-group.html, https://aws.amazon.com/security/penetration-testing/, https://aws.amazon.com/aup/, https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-lifecycle.html
- Google Cloud: https://docs.cloud.google.com/compute/docs/gpus, https://docs.cloud.google.com/deep-learning-vm/docs/images, https://cloud.google.com/compute/gpus-pricing, https://docs.cloud.google.com/compute/resource-usage, https://docs.cloud.google.com/vpc/docs/firewalls, https://support.google.com/cloud/answer/6262505, https://cloud.google.com/terms/aup, https://docs.cloud.google.com/compute/docs/instances/instance-lifecycle
- Azure: https://learn.microsoft.com/en-us/azure/virtual-machines/sizes/gpu-accelerated/ncast4v3-series, https://learn.microsoft.com/en-us/azure/virtual-machines/sizes/gpu-accelerated/nvadsa10v5-series, https://azure.microsoft.com/pricing/details/virtual-machines/linux/, https://learn.microsoft.com/en-us/azure/quotas/per-vm-quota-requests, https://learn.microsoft.com/en-us/azure/virtual-network/network-security-groups-overview, https://www.microsoft.com/en-us/msrc/pentest-rules-of-engagement, https://learn.microsoft.com/en-us/azure/virtual-machines/states-billing
- RunPod: https://docs.runpod.io/pods/choose-a-pod, https://docs.runpod.io/pods/pricing, https://docs.runpod.io/pods/configuration/expose-ports, https://docs.runpod.io/pods/configuration/use-ssh, https://www.runpod.io/pricing, https://www.runpod.io/legal/terms-of-service
- Lambda: https://docs.lambda.com/public-cloud/on-demand/, https://lambda.com/service/gpu-cloud/pricing, https://docs.lambda.com/public-cloud/firewalls/, https://docs.lambda.com/public-cloud/billing/, https://lambda.com/legal/terms-of-service#acceptable-use-policy
- GitHub Codespaces: https://containers.dev/implementors/json_reference/, https://docs.github.com/en/codespaces/setting-up-your-project-for-codespaces/configuring-dev-containers/setting-a-minimum-specification-for-codespace-machines, https://github.com/devcontainers/features/tree/main/src/docker-in-docker, https://docs.github.com/en/codespaces/overview, https://docs.github.com/en/billing/concepts/product-billing/github-codespaces, https://docs.github.com/en/codespaces/troubleshooting/troubleshooting-included-usage, https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace, https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#codespaces, https://docs.github.com/en/codespaces/developing-in-a-codespace/getting-started-with-github-codespaces-for-machine-learning
- Colab and Kaggle: https://research.google.com/colaboratory/faq.html, https://research.google.com/colaboratory/local-runtimes.html, https://www.kaggle.com/docs/notebooks, https://www.kaggle.com/docs/efficient-gpu-usage

Hosted providers:

- Groq: https://console.groq.com/docs/openai, https://console.groq.com/docs/quickstart, https://console.groq.com/docs/models, https://console.groq.com/docs/vision, https://console.groq.com/docs/tool-use, https://console.groq.com/docs/api-reference, https://console.groq.com/docs/rate-limits, https://console.groq.com/docs/legal/ai-policy, https://console.groq.com/docs/your-data
- Together AI: https://docs.together.ai/docs/openai-api-compatibility, https://docs.together.ai/docs/quickstart, https://docs.together.ai/docs/serverless-models, https://docs.together.ai/reference/chat-completions-1, https://docs.together.ai/docs/logprobs, https://www.together.ai/pricing, https://www.together.ai/terms-of-service, https://docs.together.ai/docs/privacy-and-security
- Fireworks AI: https://docs.fireworks.ai/tools-sdks/openai-compatibility, https://docs.fireworks.ai/getting-started/quickstart, https://docs.fireworks.ai/api-reference/post-chatcompletions, https://docs.fireworks.ai/guides/querying-vision-language-models, https://docs.fireworks.ai/guides/quotas_usage/rate-limits, https://docs.fireworks.ai/serverless/pricing, https://fireworks.ai/terms-of-service, https://docs.fireworks.ai/guides/security_compliance/data_handling
- OpenRouter: https://openrouter.ai/docs/api-reference/overview, https://openrouter.ai/docs/api-reference/parameters, https://openrouter.ai/api/v1/models, https://openrouter.ai/docs/api-reference/limits, https://openrouter.ai/docs/faq, https://openrouter.ai/terms, https://openrouter.ai/docs/features/privacy-and-logging
- OpenAI: https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create, https://developers.openai.com/api/reference/resources/models/methods/list, https://developers.openai.com/api/docs/guides/latest-model/gpt-6-astra.md, https://developers.openai.com/api/docs/models/gpt-6-luna, https://developers.openai.com/api/docs/pricing, https://openai.com/policies/usage-policies/, https://openai.com/index/safety-bug-bounty/, https://developers.openai.com/api/docs/guides/your-data
- Google Gemini: https://aistudio.google.com/docs/openai, https://aistudio.google.com/docs/api/generate-content, https://aistudio.google.com/docs/models, https://aistudio.google.com/docs/pricing, https://aistudio.google.com/docs/terms, https://aistudio.google.com/docs/safety-settings, https://policies.google.com/terms/generative-ai/use-policy
- Azure OpenAI: https://learn.microsoft.com/en-us/azure/ai-foundry/openai/api-version-lifecycle, https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/models, https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/reasoning, https://learn.microsoft.com/en-us/legal/ai-code-of-conduct, https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/abuse-monitoring, https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/default-safety-policies, https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/content-filter, https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy
- Amazon Bedrock: https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html, https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html, https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-oss-20b.html, https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-openai-gpt-6-luna.html, https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-qwen-qwen3-vl-235b-a22b.html, https://aws.amazon.com/ai/responsible-ai/policy/, https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html, https://aws.amazon.com/bedrock/pricing/
