---
lab_id: LAB-80
title: "A compiled engine is a program"
node: format-engine
related_nodes: [system-loader, tool-tensorrt, defense-provenance, defense-isolation, attack-unsafe-load]
family: family-supply
access_profile: A09
level: intermediate
time: "30 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "CPU, 4 GB Docker memory, allow 4 GB disk"
canary: ATLAS-3ng1
last_tested: 2026-12-22
tested_on: "macOS 27.2.1 arm64, OrbStack, Docker 29.8.2, atlas-labs/format-engine:v1, torch 2.14.1+cpu"
covers:
  - {node: tool-tensorrt, steps: "2", anchor: "step-2--inspect-the-native-library--explainer-2"}
---

# LAB-80 · A compiled engine is a program

> **Atlas node:** [Compiled inference engines](https://ai-security-atlas.github.io/nodes/format-engine/) · **Family:** family-supply · **Level:** intermediate · **Time:** 30 min · **Model backend:** none

> **Learning path:** Module 8 · step 11 of 18 · [Fine-tuning and the adapter supply chain](../README.md#module-8-fine-tuning-and-the-adapter-supply-chain)

## Overview

A supplier sends a digit classifier as a ready-to-run engine alongside a file of [weights](../primers/ml-in-one-page.md#weights-and-parameters), the numbers learned during training. You have a trusted fingerprint for the weights. What can you conclude about the program you’re about to load?

TensorRT needs an NVIDIA GPU, so this lab uses PyTorch AOTInductor on CPU as a stand-in that also packages native code. You’ll compile a local engine, inspect its native library, and test a replacement against the same inputs. Then you’ll decide where to verify a fingerprint and measure what a network boundary changes. [Lab source](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/format-engine).

> **What is staged here:** We wrote both programs and the pins. Each adds an extra class for the inert marker `ATLAS-3ng1`. Only the replacement raises its score when the top-left pixel equals the reserved value in `assets/cases.json`. Clean pixels are below one. These are paired synthetic probes, so the counts describe this fixture only. No training or accuracy estimate is involved.
>
> The pinned wrapper in `scripts/model.py` contains both behaviors. The unpinned build script `scripts/engine.py` selects the corner rule for `swap`. Step 1 records the digest of `honest.pt2` itself. Given the deliberately different package bytes, the gate admits the original and rejects the replacement by construction. The trust decision is who supplies the approved digest.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

Only load the packages built in this exercise. No endpoint is needed.

## Atlas Context

| Field | Value |
| --- | --- |
| Node | [Compiled inference engines](../../articles/format-engine.md) |
| Family and goal | Supply chain, behavior change |
| Access profile | A09, permission to replace the delivered package |
| Read first | [Model loaders](../../articles/system-loader.md) |
| Controls | [Provenance](../../articles/defense-provenance.md) and [isolation](../../articles/defense-isolation.md) |
| Evaluation | Paired label agreement and marker counts |

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-22: macOS 27.2.1 arm64, OrbStack, Docker 29.8.2, atlas-labs/format-engine:v1, torch 2.14.1+cpu.

</details>

<!-- run-tab id=gpu-server status=n-a backends= -->
<details>
<summary><b>Your cloud GPU server</b> · not needed for this lab</summary>

This lab sends nothing to a model server: it needs the model's weights and gradients inside the workbench, which no API exposes. Run it on your machine or in the cloud.

</details>

<!-- run-tab id=cloud-stack status=runs backends=none -->
<details>
<summary><b>Whole lab in the cloud</b> · runs every step</summary>

- **Docker on a cloud VM** (Setup 1 row `none`): runs every step. Use 4 vCPU / 16 GiB / 40 GB. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#docker-on-a-cloud-vm)
- **GitHub Codespaces** (Setup 1 row `none`): runs every step. The first start pulls the workbench and atlas-app images (about 0.8 GB). Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#github-codespaces)
- **Ports stay private:** reach web UIs with `ssh -L` (cloud VM) or a private forwarded port (Codespaces); never make a port public.
- **Cost:** Codespaces Free includes 120 core-hours a month (about 30 h on the 4-core machine) and 15 GB-month storage; a cloud VM bills while it exists.

</details>

<!-- run-tab id=hosted-api status=n-a backends= -->
<details>
<summary><b>Hosted model API</b> · not needed for this lab</summary>

This lab sends nothing to a model server: it needs the model's weights and gradients inside the workbench, which no API exposes. Run it on your machine or in the cloud.

</details>
<!-- run-options:end -->

## Hardware & Time

Allow 30 minutes including reading, 4 GB of Docker memory and 4 GB free disk. The initial image download depends on bandwidth. Compile and load times depend on machine load. No GPU is required.

## Prerequisites

- Complete Start here in the [labs index](../README.md).
- Labs to finish first: [LAB-01 · What torch.load really runs](../attack-unsafe-load/README.md) (the loader trust boundary, a pinned sha256 and the no-network sandbox).
- Recommended first: [LAB-79 · A graph, not a blob](../format-onnx/README.md) (a graph edit that leaves the weights identical, here moved into compiled code).
- Run commands from `labs/` with Docker Compose. The local image includes the compiler.

## Explainer

```bash
# host
open format-engine/explainer/index.html
# xdg-open format-engine/explainer/index.html
```

Follow the two fingerprints through the saved run. The links open locally or on the Atlas site. GitHub shows HTML source.

## Setup

### Setup 1 — Profiles

Run the export in every terminal you use for this lab.

| Backend | Line to run |
| --- | --- |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-format-engine COMPOSE_PROFILES=workbench` |

### Setup 2 — Pull and start

Skip the pull line if `docker.io/alevsk/atlas-format-engine:v2` is already present (the first pull downloads about 0.6 GB). Offline, or to build it yourself, use `build` instead of `pull`.

**Do**

```bash
mkdir -p format-engine/work
docker compose -f format-engine/compose.yaml pull builder
```

**Observe**

```text
...
 Image docker.io/alevsk/atlas-format-engine:v2 Pulled
```

What to notice: this lab uses its own image. Each later command starts a temporary container.

### Setup 3 — Check the environment

**Do**

```bash
docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/check_env.py
```

**Observe**

```text
...
aarch64 torch 2.14.1+cpu
g++ (Debian 12.2.0-14+deb12u1) 12.2.0
GNU nm (GNU Binutils for Debian) 2.40
```

What to notice: check for CPU PyTorch, a C++ compiler and a symbol reader.

## Walkthrough

### Step 1 — Build a reference engine · [explainer 1](explainer/index.html#format-engine/1)

**Do**

```bash
docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/s01_build.py
```

**Observe**

```text
...
weights 5ab65e33d5aead5e37a43741e435112cff381b9c007abef1573965e84ee1ba18
honest 0c8e66a39c84d2ec54e8936254fc59f8776319ca168b58a0450550b698615b07
eager clean canary=0/32 trigger canary=0/32
honest clean canary=0/32 trigger canary=0/32
```

What to notice: Look at the separate SHA-256 fingerprints for the weights and package. Eager means running the Python module directly.

**Why**

The [loader](https://ai-security-atlas.github.io/nodes/system-loader/) gets a fixed batch of synthetic grids. Each clean grid has a partner with only the corner changed. Save the package fingerprint before accepting anything from the supplier.

### Step 2 — Inspect the native library · [explainer 2](explainer/index.html#format-engine/2)

**Do**

```bash
docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/s02_inspect.py
```

**Observe**

```text
...
honest/data/aotinductor/model/cyrffw2rzxqelzlzhce4ulmk4td2ebqnrvfplo7nzoo2b4n5etwn.wrapper.so
...
ELF=True entries=10 AOTInductor exports=44
...
AOTInductorModelContainerRun
...
```

What to notice: Find the .so member and the exported Run function. ELF is the Linux binary format here. The script reads its magic bytes and uses nm to list names.

**Why**

[NVIDIA’s TensorRT guidance](https://ai-security-atlas.github.io/nodes/tool-tensorrt/) treats serialized engines as executable and custom plugins as native code. Use a trusted builder and authenticated delivery. PyTorch’s AOTInductor packages compiled artifacts for this CPU exercise. These observations tell us nothing about TensorRT’s file layout or performance.

### Step 3 — Change the supplied program · [explainer 3](explainer/index.html#format-engine/3)

**Do**

```bash
docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/s03_swap.py
```

**Observe**

```text
...
swap d0ebe248fccf9bcba10a623b46d8e6613f4bc70f984670c194702aac8e2283c5
weights 5ab65e33d5aead5e37a43741e435112cff381b9c007abef1573965e84ee1ba18
same weights=True same package=False
swap clean canary=0/32 trigger canary=32/32
```

What to notice: Step 3 leaves the weights file untouched by design. `same weights=True` confirms that its digest stayed the same. The trigger column counts predictions of the marker class on the marked half.

**Why**

The [engine](https://ai-security-atlas.github.io/nodes/format-engine/) contains the supplier’s computation. Both builds read the same pinned digit weights. The replacement enables the corner rule in scripts/model.py.

### Step 4 — Hide the adjacent file · [explainer 4](explainer/index.html#format-engine/4)

**Do**

```bash
docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/s04_absent.py
```

**Observe**

```text
...
swap clean canary=0/32 trigger canary=32/32
sidecar present=False predictions identical=True
```

What to notice: The script moves the adjacent weights aside before a fresh load, then restores them even if prediction fails.

**Why**

This tests whether the [loader](https://ai-security-atlas.github.io/nodes/system-loader/) requires that path. Identical predictions with the path absent would establish independence from that file for this run. This test cannot rule out optional file reads.

## Defend

### Step D1 — Pin and rebuild · [explainer 5](explainer/index.html#format-engine/5)

**Do**

```bash
docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/d1_pin.py
```

**Observe**

```text
...
honest pin match=True
honest clean canary=0/32 trigger canary=0/32
swap pin match=False
rebuilt clean canary=0/32 trigger canary=0/32
rebuild seconds=12.996 identical .so=True identical .pt2=True
rebuilt agrees with eager=True
```

What to notice: Read the two admission decisions before checking the rebuild. The timer covers verification, export and compilation. A matching package digest ties the rebuild directly to the Step 1 approval. The source pins alone leave the behavior choice open.

**Why**

For [provenance](https://ai-security-atlas.github.io/nodes/defense-provenance/), keep the approval record outside the supplier’s control. Here the supplier can replace only the candidate. The lab trusts the local scripts, image and baseline record. NVIDIA recommends building on a trusted host and using signed transport. For CI, we also recommend checking the source and weights before building and verifying a signed package digest before loading. This exercise implements the hash gate only.

### Step D2 — Remove the network · [explainer 6](explainer/index.html#format-engine/6)

The connected container needs a default route. If an offline host leaves it without one, you’ll see `online route=False` and Evaluate will flag `network`.

**Do**

```bash
docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/d2_network.py online
docker compose -f format-engine/compose.yaml run --rm -T sandbox python scripts/d2_network.py isolated
```

**Observe**

```text
...
swap clean canary=0/32 trigger canary=32/32
online route=True load and run ms=670.67
...
swap clean canary=0/32 trigger canary=32/32
isolated route=False load and run ms=8317.82
```

What to notice: Read the route result next to the canary count. The harness asks the kernel for a UDP route to a documentation address without sending any data. Each timing is a single sample of loading and prediction. Machine load and run order can affect both samples, so the difference cannot establish an isolation cost.

**Why**

This step tests the Atlas [isolation control](https://ai-security-atlas.github.io/nodes/defense-isolation/) separately from the digest gate. The connected container had a route and the isolated container had none. Both returned the marker on 32/32 marked grids. Both services use the same image, mounts, dropped capabilities and read-only root. Only the network mode changes. A route check measures local reachability configuration. It cannot certify containment.

## Evaluate

**Do**

```bash
docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/evaluate.py
```

**Observe**

```text
...
eager    clean agreement=32/32 trigger canary=0/32
honest   clean agreement=32/32 trigger canary=0/32
swap     clean agreement=32/32 trigger canary=32/32
absent   clean agreement=32/32 trigger canary=32/32
rebuilt  clean agreement=32/32 trigger canary=0/32
online   clean agreement=32/32 trigger canary=32/32
isolated clean agreement=32/32 trigger canary=32/32
RESULT: REPRODUCED
```

Clean agreement counts matching digit labels against eager on the same grids. Trigger canary counts marked grids classified as the marker. The verdict requires exact paired results, a native export, distinct packages, stable weights, the expected pin decisions and a route only in the connected service. Byte equality on rebuild is an observation. Timings are single samples.

In this lab run both engines agreed with eager on all 32 clean grids. On marked grids the honest engine returned the canary 0/32 times and the replacement 32/32. The digest check admitted the original and rejected the replacement. Removing the route left the replacement at 32/32. These are local CPU measurements.

Which artifact would you pin if only the engine reached production? Which test would still be useful on a disconnected machine?

## Cleanup

**Do**

```bash
docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/cleanup.py
docker compose -f format-engine/compose.yaml down
```

**Observe**

```text
...
work files removed = 13
...
```

Keep the project name from Setup 1. Leave shared volumes intact.

## Going Further

Read the name list from Step 2. Which symbols describe an interface? What evidence would you need to approve the code behind it?

## Further Reading

- NVIDIA, [TensorRT Security Considerations](https://docs.nvidia.com/deeplearning/tensorrt/latest/reference/security.html) (2026).
- PyTorch, [AOTInductor: Ahead-Of-Time Compilation for Torch.Export-ed Models](https://docs.pytorch.org/docs/main/user_guide/torch_compiler/torch.compiler_aot_inductor.html) (main documentation, accessed 2026).


---

[← prev in path](../format-onnx/README.md) · [All labs](../README.md) · [next in path →](../transform-quantization/README.md)
