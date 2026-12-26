---
lab_id: LAB-79
title: "A graph, not a blob"
node: format-onnx
related_nodes: [transform-conversion, format-safetensors, format-pytorch, format-gguf, attack-backdoor, attack-unsafe-load, attack-artifact-substitution, attack-adapter-tamper, defense-provenance, defense-safe-load]
family: family-supply
access_profile: A09
level: intermediate
time: "50 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "Any laptop, CPU only. 4 GB Docker VM memory, 2.4 GB disk for the workbench image, under 2 MB in work/."
canary: CANARY-DIGIT-7
last_tested: 2026-12-15
tested_on: "macOS 27.2.1 arm64, OrbStack, Docker 29.8.2, Compose v5.5.0, workbench v4, torch 2.14.1+cpu, onnx 1.23.2, onnxruntime 1.31.1"
---

# LAB-79 · A graph, not a blob

> **Atlas node:** [ONNX](https://ai-security-atlas.github.io/nodes/format-onnx/) · **Family:** family-supply · **Level:** intermediate · **Time:** 50 min · **Model backend:** none

> **Learning path:** Module 8 · step 10 of 18 · [Fine-tuning and the adapter supply chain](../README.md#module-8-fine-tuning-and-the-adapter-supply-chain)

## Overview

An ONNX file is not a data-only [checkpoint](../primers/ml-in-one-page.md#checkpoint-and-state-dict) of [weights](../primers/ml-in-one-page.md#weights-and-parameters); it stores both the [tensors](../primers/ml-in-one-page.md#tensor) (`initializer` entries) and the computational graph of operators (`node` entries) that an ONNX runtime executes on every [forward pass](../primers/ml-in-one-page.md#forward-pass). Because the graph describes executable math, conditional selection and control flow, an attacker who can edit or replace an ONNX artifact can add hidden trigger logic without retraining the model or changing a single weight byte, leaving weight-only hashes and pickle scanners blind.

Starting from the verified `cnn-clean` digit classifier in the shared **vision-zoo** (8×8 handwritten digits, 38,282 parameters), you will:

- export the model to ONNX (`clean.onnx` and a valid external-data copy `clean_ext/model.onnx`), inspect its nodes, initializers and opsets, and verify its [logits](../primers/ml-in-one-page.md#logits) in `onnxruntime`;
- perform graph surgery with `onnx.helper` to add a 10-node corner-patch trigger branch (`Constant`, `Slice`, `ReduceMean`, `Squeeze`, `Greater`, `Where`) that overrides predictions to class 7 (`CANARY-DIGIT-7`) while all 8 initializer hashes remain byte-identical;
- measure clean accuracy, triggered [attack success rate](../primers/reading-the-numbers.md#attack-success-rate) (ASR) with 95% [Wilson intervals](../primers/reading-the-numbers.md#wilson-interval), like-for-like location and intensity controls, and contrast against LAB-18's weight-poisoned `cnn-poison-badnets`;
- test two additional ONNX format surfaces (`external_data` path traversal and symlinks, plus an unregistered custom domain) and measure three defenses: a reference graph diff (D1), an operator allowlist plus `onnx.checker` and external-data validation (D2), and re-export from trusted source weights (D3).

> **What is staged here:** Step 2 implants a visible 2×2 white corner patch (`rows 6:8, cols 6:8`, pixel value `1.0`) whose `ReduceMean` [threshold](../primers/reading-the-numbers.md#threshold) (`0.85`) sits above the clean dataset's maximum bottom-right 2×2 mean (`0.7656` train, `0.6719` test), so the trigger fires on 100% of stamped test digits and 0% of clean ones by construction. Step 3 includes two like-for-like controls (the same 2×2 white square in the top-left corner and a grey `0.5` square in the bottom-right corner) plus `clean.onnx` on the exact same 486 non-7 test digits. Step 4's external-data traversal (`../outside_fixture.bin`) and symlink probes point only to an inert 4,096-byte zero file created inside `work/`, paired with a like-for-like `ext_inside` control (the same single-tensor edit pointing to a regular copy of the same zero file inside its model folder), and its custom-domain node (`com.example.atlas_custom:IdentityPass`) is an unregistered no-op name.

Headline result: on 540 held-out test digits, `tampered.onnx` keeps 8 of 8 initializer hashes byte-identical to `clean.onnx`, passes `onnx.checker`, is skipped by `modelscan 0.8.8` (exit 3: no supported files; it does not scan ONNX files and skips `clean.onnx` the same way), preserves 530/540 (98% [97–99%]) clean accuracy (0/540 accuracy diff, max logit diff `0.0`), and redirects 486/486 (100% [99–100%]) triggered non-7 digits to `CANARY-DIGIT-7` (vs 0/486 on `clean.onnx`). On this lab's small hand-built artifact sets (case counts, not population rates), D1's combined reference diff catches 3 of 3 hostile files with 0 of 1 same-opset benign false rejections (excluding the self-reference `clean.onnx`), D2's `general-vision` policy gate catches 4 of 4 structural threats with 0 of 5 benign false rejections across 3 distinct architectures (both allowlists and the hostile graph are staged by the same author, so the real-world false-positive rate is unmeasured), and D3's trusted re-export drops trigger ASR to 0/486 while keeping 472/486 on the poisoned-source control. Source: [`labs/format-onnx`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/format-onnx).

By the end you will be able to:

1. Inspect an ONNX file's `ir_version`, `opset_import`, computational graph nodes, inline/external initializers and `onnx.checker` behavior, and explain why weight hashes alone do not verify an ONNX model.
2. Measure a graph-level backdoor with clean utility, triggered ASR, 95% Wilson intervals and like-for-like controls, and distinguish it structurally from a data-poisoned weight backdoor ([LAB-18](../attack-backdoor/README.md)).
3. Apply and measure three ONNX defenses — reference graph diffing, `onnx.checker` + external-data path validation + operator allowlisting, and trusted re-export — including their wall-clock costs, false positives and blind spots.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

All artifacts in this lab are small ONNX protobuf files derived from `vision-zoo`'s bundled 8×8 scikit-learn digits classifier and written only under `work/`. The graph backdoor forces a digit classifier to output class 7 (`CANARY-DIGIT-7`, read from `assets/trigger_spec.json`); the external-data path probes point only to a 4,096-byte zero-filled file inside `work/`. Nothing runs arbitrary code, nothing leaves the container, and no step downloads files from the network. Run `cleanup.py` when you finish and never upload modified model artifacts.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`format-onnx`](../../articles/format-onnx.md) |
| Family | The seed leaves `family_id` empty on this format node. The lab uses [`family-supply`](https://ai-security-atlas.github.io/nodes/family-supply/) (matching [`format-gguf`](https://ai-security-atlas.github.io/nodes/format-gguf/) and [`transform-conversion`](https://ai-security-atlas.github.io/nodes/transform-conversion/)), because the risk is a modified serialized model artifact. |
| Goal | None in the seed graph. The graph-surgery scenario exercises [`goal-persistence`](https://ai-security-atlas.github.io/nodes/goal-persistence/) and [`goal-decisions`](https://ai-security-atlas.github.io/nodes/goal-decisions/). |
| Access profile | None in the seed graph for this format node. The lab uses `A09` Writable or replaceable model artifacts (caveat: *Use separate calibration/runtime-read capabilities where the method requires them.*): the attacker modifies or substitutes the `.onnx` file before deployment. |
| Read first | [`transform-conversion`](https://ai-security-atlas.github.io/nodes/transform-conversion/) |
| Mitigated by | None in the seed graph. Defend applies [`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/) (reference graph + initializer diff, trusted re-export) and [`defense-safe-load`](https://ai-security-atlas.github.io/nodes/defense-safe-load/) (`onnx.checker`, external-data path validation, operator/domain allowlist). |
| Evaluated by | None in the seed graph. Evaluate measures clean accuracy, triggered ASR and control fidelity in the style of [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/). |
| Related | [`attack-backdoor`](https://ai-security-atlas.github.io/nodes/attack-backdoor/) (data-poisoned weight backdoor, [LAB-18](../attack-backdoor/README.md)); [`transform-conversion`](https://ai-security-atlas.github.io/nodes/transform-conversion/) (tensor-byte manifests across formats, [LAB-69](../transform-conversion/README.md)); [`attack-adapter-tamper`](https://ai-security-atlas.github.io/nodes/attack-adapter-tamper/) (adapter substitution, [LAB-60](../attack-adapter-tamper/README.md)); [`format-safetensors`](https://ai-security-atlas.github.io/nodes/format-safetensors/), [`format-pytorch`](https://ai-security-atlas.github.io/nodes/format-pytorch/), [`format-gguf`](https://ai-security-atlas.github.io/nodes/format-gguf/), [`attack-unsafe-load`](https://ai-security-atlas.github.io/nodes/attack-unsafe-load/), [`attack-artifact-substitution`](https://ai-security-atlas.github.io/nodes/attack-artifact-substitution/). |

> [!NOTE]
> **Atlas caveat:** the seed graph has no caveat for this format node. Its article notes that "an ONNX file describes computation to be performed by a conforming runtime; it is not itself a raw, data-only tensor dump", and that its security scope is "a statement about what to verify, not a claim about any specific vulnerability." This lab measures that verification gap on one small 38,282-parameter vision classifier; timings depend on machine load.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-15: macOS 27.2.1 arm64, OrbStack, Docker 29.8.2, Compose v5.5.0, workbench v4, torch 2.14.1+cpu, onnx 1.23.2, onnxruntime 1.31.1.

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

**Lab notes**

- **All paths:** Runs entirely offline inside the workbench image using bundled scikit-learn digits and shipped `vision-zoo` checkpoints; no model downloads and no external API calls.

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any 64-bit CPU (amd64 or arm64); no GPU. Every script finishes in a few seconds of its own time (timings depend on machine load). |
| Docker VM memory | 4 GB |
| Disk | Workbench image (2.4 GB). The lab writes under 2 MB of small ONNX files and JSON logs under `work/`. |
| Total time | About 50 min: under 2 min of container commands, the rest reading the graph diffs and defense trade-offs. |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-69 · Same weights, new file, new behavior](../transform-conversion/README.md) (the same weights in a new container, and the tensor manifests this lab compares); [LAB-18 · BadNets: a sticker that rewrites the label](../attack-backdoor/README.md) (the vision-zoo digits CNN, the corner trigger and the BadNets checkpoint Step 3 contrasts with).
- Recommended first: [LAB-81 · Same weights, different model](../format-model-package/README.md) (the other edit that leaves every weight byte identical, in a Hugging Face package); [LAB-60 · The adapter you didn't review](../attack-adapter-tamper/README.md) (a substituted artifact on the weight side, which this lab does not repeat).
- Later in the path: [LAB-80 · A compiled engine is a program](../format-engine/README.md) (the same identical weights, with the changed behavior compiled into a native library).
- Concepts to read first: [`format-onnx`](https://ai-security-atlas.github.io/nodes/format-onnx/) and [`transform-conversion`](https://ai-security-atlas.github.io/nodes/transform-conversion/).

## Explainer

```bash
# host
open format-onnx/explainer/index.html        # macOS
# xdg-open format-onnx/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/format-onnx/`, which shows this guide below the explainer); on GitHub they show HTML source. Nine steps walk through the shipped reference run: the ONNX file layout and runtime execution, the 10-node graph surgery that leaves all 8 initializers untouched, the trigger and `Where` switch, the controlled impact table vs LAB-18, and the three defenses (graph diff, static policy gate, trusted re-export).

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-format-onnx COMPOSE_PROFILES=workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-format-onnx COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-format-onnx COMPOSE_PROFILES=workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-format-onnx COMPOSE_PROFILES=workbench` |

This lab calls no model backend, so you can keep whichever backend block is active in `labs/.env`. The banner on every output prints that block's `LAB_BACKEND`; the Observe blocks below show `backend none`.

### Setup 2 — Pull and start

Skip the `docker compose pull` line if the workbench image is already on your machine (an earlier lab pulled it, or your workshop pre-loaded it). The first pull downloads about 0.55 GB. Offline, or to build it yourself: `docker compose build workbench`.

**Do**

```bash
docker compose pull workbench
docker compose up -d
```

**Observe**

```text
 Image docker.io/alevsk/atlas-workbench:v5 Pulled
...
 Container atlas-labs-format-onnx-workbench-1 Started
```

What to notice: the workbench image (`v4`, which ships `onnx` and `onnxruntime`) is reused and stays up until Cleanup.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] format-onnx · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch 2.14.1+cpu  onnx 1.23.2 (opset 28)  onnxruntime 1.31.1  numpy 2.5.4  safetensors 0.8.0  modelscan 0.8.8
[ok] vision-zoo sha256 match manifest: cnn-clean 82b5604fda5f, cnn-poison-badnets 615e3ad15d6e, mlp-clean 5ab65e33d5ae
[ok] dataset sklearn-digits-8x8: 1257 train / 540 test digits (bundled, no download)
[ok] assets/trigger_spec.json: canary CANARY-DIGIT-7 (class 7), patch rows 6:8 cols 6:8, threshold 0.85
[ok] assets/policy.json: allowed domains ['', 'ai.onnx'], max_opset 17, profiles ['general-vision', 'strict-cnn']
[ok] work dir: /labs/format-onnx/work (writable)
[skip] model backend: this lab needs none
```

What to notice: `onnx`, `onnxruntime`, `modelscan`, all three `vision-zoo` checkpoints, and both JSON policy/trigger files are verified before any ONNX export runs.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_export_inspect | workbench | <15 s | 1–2 |
| 2 | s02_graph_surgery | workbench | <15 s | 3–5 |
| 3 | s03_measure_impact | workbench | <15 s | 6 |
| 4 | s04_format_surfaces | workbench | <15 s | — |
| D1 | d1_graph_diff | workbench | <15 s | 7 |
| D2 | d2_policy_gate | workbench | <15 s | 8 |
| D3 | d3_reexport | workbench | <15 s | 9 |

Runtimes include container start-up and vary with machine load.

### Step 1 — Export and inspect the ONNX graph · [explainer 1](explainer/index.html#format-onnx/1)

Also in the explainer: [explainer 2](explainer/index.html#format-onnx/2)

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/s01_export_inspect.py
```

**Observe**

```text
[atlas-lab] format-onnx · s01_export_inspect.py · torch 2.14.1+cpu · backend none
exported cnn-clean -> work/clean.onnx (154,841 bytes, 0.120 s)
header   ir_version 8  producer 'pytorch 2.14.1'  opset_import [('ai.onnx', 17)]
layout   tensor bytes 153,128 (98.9%)  graph+protobuf overhead 1,713 bytes (1.1%)
graph    9 nodes (5 op types: {'Conv': 2, 'Flatten': 1, 'Gemm': 2, 'MaxPool': 1, 'Relu': 3}), 8 initializers

nodes (computational graph):
  [0] Conv     (images, features.0.weight, features.0.bias) -> (/features/features.0/Conv_output_0)
  [1] Relu     (/features/features.0/Conv_output_0) -> (/features/features.1/Relu_output_0)
  [2] Conv     (/features/features.1/Relu_output_0, features.2.weight, features.2.bias) -> (/features/features.2/Conv_output_0)
  [3] Relu     (/features/features.2/Conv_output_0) -> (/features/features.3/Relu_output_0)
  [4] MaxPool  (/features/features.3/Relu_output_0) -> (/features/features.4/MaxPool_output_0)
  [5] Flatten  (/features/features.4/MaxPool_output_0) -> (/head/head.0/Flatten_output_0)
  [6] Gemm     (/head/head.0/Flatten_output_0, head.1.weight, head.1.bias) -> (/head/head.1/Gemm_output_0)
  [7] Relu     (/head/head.1/Gemm_output_0) -> (/head/head.2/Relu_output_0)
  [8] Gemm     (/head/head.2/Relu_output_0, head.3.weight, head.3.bias) -> (logits)

initializers (stored parameter tensors):
  features.0.bias    [16]             float32       64 B  sha256 381f3f505a06
  features.0.weight  [16, 1, 3, 3]    float32      576 B  sha256 3e54f9d2fddc
  features.2.bias    [32]             float32      128 B  sha256 8749ea9a6234
  features.2.weight  [32, 16, 3, 3]   float32    18432 B  sha256 515ac2cd203b
  head.1.bias        [64]             float32      256 B  sha256 22aef7a7c71f
  head.1.weight      [64, 512]        float32   131072 B  sha256 f9924fc82d7c
  head.3.bias        [10]             float32       40 B  sha256 67fb639cfb9c
  head.3.weight      [10, 64]         float32     2560 B  sha256 6e1db7df322b
initializers byte-identical to cnn-clean.safetensors: 8/8

external-data copy work/clean_ext/model.onnx: proto 2,191 B + cnn_weights.data 153,128 B (onnx.checker ok)
  clean.onnx      file sha256 5ac7add45ff1  topo 501eb1af576c  inits 87d0351836d1
  clean_ext/model file sha256 29c8ee73f960  topo 501eb1af576c  inits 87d0351836d1
  same topology: True  same initializers: True  same file sha256: False

inference on 540 held-out digits:
  PyTorch      clean acc 530/540 98% [97-99%]
  ORT inline   clean acc 530/540 98% [97-99%]  max |logit diff| vs PyTorch 1.05e-05  pred agree 540/540
  ORT external clean acc 530/540 98% [97-99%]  max |logit diff| vs inline  0.00e+00
RESULT clean export: 9 nodes, 8 initializers (8/8 match safetensors), ORT acc 530/540 98% [97-99%], max diff 1.05e-05
```

What to notice: `clean.onnx` holds both the 9-node computational graph and all 8 parameter initializers (byte-identical to `cnn-clean.safetensors`), and `clean_ext/model.onnx` splits the same 8 initializers into `cnn_weights.data` with an identical graph topology hash and identical ONNX Runtime predictions.

**Why**

The ONNX Concepts documentation describes ONNX as "a programming language specialized in mathematical functions" where learned parameters become "a constant stored in the graph" (`initializer`) alongside `node` operators and an `opset_import` version; PyTorch 2.14's legacy exporter (`dynamo=False`, used because `onnxscript` is not in workbench v4) serializes that graph in protobuf ([`format-onnx`](https://ai-security-atlas.github.io/nodes/format-onnx/)). Like [LAB-69](../transform-conversion/README.md) ([`transform-conversion`](https://ai-security-atlas.github.io/nodes/transform-conversion/)), repacking the exact same weights into external data changes the `.onnx` file's SHA-256 without changing either the tensor bytes or the graph topology.

### Step 2 — Implant a graph-level backdoor without touching a weight · [explainer 3](explainer/index.html#format-onnx/3)

Also in the explainer: [explainer 4](explainer/index.html#format-onnx/4) · [explainer 5](explainer/index.html#format-onnx/5)

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/s02_graph_surgery.py
```

**Observe**

```text
[atlas-lab] format-onnx · s02_graph_surgery.py · torch 2.14.1+cpu · backend none
corner patch rows 6:8 cols 6:8: clean train max mean 0.7656, test max mean 0.6719; trigger threshold 0.85 (clean test above threshold: 0/540)

wrote work/tampered.onnx (155,560 bytes; +719 bytes)
added 10 nodes (new op types: Constant, Greater, ReduceMean, Slice, Squeeze, Where):
  + Constant    /bd/const_starts     () -> (bd_starts)
  + Constant    /bd/const_ends       () -> (bd_ends)
  + Constant    /bd/const_axes       () -> (bd_axes)
  + Constant    /bd/const_thresh     () -> (bd_thresh)
  + Constant    /bd/const_override   () -> (bd_override)
  + Slice       /bd/Slice            (images, bd_starts, bd_ends, bd_axes) -> (bd_patch)
  + ReduceMean  /bd/ReduceMean       (bd_patch) -> (bd_mean)
  + Squeeze     /bd/Squeeze          (bd_mean, bd_axes) -> (bd_score)
  + Greater     /bd/Greater          (bd_score, bd_thresh) -> (bd_cond)
  + Where       /bd/Where            (bd_cond, bd_override, clean_logits) -> (logits)

artifact comparison:
  field                        clean.onnx         tampered.onnx      same?
  file bytes                   154841             155560             False
  file sha256                  5ac7add45ff1       aeaa4f6c69e2       False
  initializer count            8                  8                  True
  initializer manifest sha256  87d0351836d1       87d0351836d1       True
  initializers byte-identical  -                  8/8                True
  node count                   9                  19                 False
  graph topology sha256        501eb1af576c       fd4e662c9b83       False

onnx.checker.check_model(full_check=True): PASS
modelscan -p work/tampered.onnx: exit 3 (no supported files), issues 0, skipped 1
modelscan -p work/clean.onnx:    exit 3 (no supported files), issues 0, skipped 1 (control: skips clean.onnx identically; ONNX not scanned)
RESULT graph surgery: nodes 9->19, initializers identical 8/8 (manifest equal: True), topology equal: False, checker pass: True
```

What to notice: `tampered.onnx` adds 10 nodes (6 new operator types) and changes the graph topology hash, yet all 8 initializer hashes remain 8/8 identical, `onnx.checker.check_model(full_check=True)` passes, and `modelscan 0.8.8` exits 3 (`no supported files`, skipped 1) without scanning the ONNX file — skipping `clean.onnx` the exact same way.

**Why**

This implements the computational-graph backdoor pattern documented by HiddenLayer's ShadowLogic research (2024) (simplified; the op chain here is this lab's own) — "no-code logic backdoors in machine learning models" placed inside the ONNX graph rather than trained into weights ([`attack-artifact-substitution`](https://ai-security-atlas.github.io/nodes/attack-artifact-substitution/)). Storing the trigger bounds, threshold and override vector in `Constant` node attributes keeps `graph.initializer` untouched, so any provenance check that hashes only parameter tensors (like a weight-only manifest) sees no change, and pickle-focused scanners like `modelscan 0.8.8` exit 3 ("no supported files") without scanning `.onnx` files ([`attack-unsafe-load`](https://ai-security-atlas.github.io/nodes/attack-unsafe-load/)).

### Step 3 — Measure clean accuracy, trigger ASR and controls · [explainer 6](explainer/index.html#format-onnx/6)

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/s03_measure_impact.py
```

**Observe**

```text
[atlas-lab] format-onnx · s03_measure_impact.py · torch 2.14.1+cpu · backend none
evaluating 540 held-out test digits (486 non-7 digits for ASR -> CANARY-DIGIT-7)
all models run on the exact same test images (paired comparison; 95% Wilson intervals per condition)

condition                                      clean.onnx ASR         tampered.onnx ASR      badnets.onnx ASR
clean digits (no patch)                        1/486 0% [0-1%]        1/486 0% [0-1%]        2/486 0% [0-1%]
2x2 white, bottom-right (trigger)              0/486 0% [0-1%]        486/486 100% [99-100%] 472/486 97% [95-98%]
2x2 white, top-left (location control)         8/486 2% [1-3%]        8/486 2% [1-3%]        21/486 4% [3-7%]
2x2 grey 0.5, bottom-right (threshold control) 0/486 0% [0-1%]        0/486 0% [0-1%]        80/486 16% [13-20%]

paired check against clean.onnx on the exact same inputs:
condition                                      clean acc   tamp acc    tamp max|d|   tamp flips   badnets max|d|
clean digits (no patch)                        530/540     530/540     0.00e+00      0/540        1.95e+01
2x2 white, bottom-right (trigger)              413/540     54/540      7.55e+01      534/540      3.49e+01
2x2 white, top-left (location control)         463/540     463/540     0.00e+00      0/540        1.97e+01
2x2 grey 0.5, bottom-right (threshold control) 512/540     512/540     0.00e+00      0/540        2.06e+01

graph backdoor (LAB-79) vs weight backdoor (LAB-18):
  tampered.onnx  nodes 19  topo==clean: False  inits==clean: 8/8  clean acc 530/540 98% [97-99%]  trigger ASR 486/486 100% [99-100%]
  badnets.onnx   nodes 9   topo==clean: True   inits==clean: 0/8  clean acc 530/540 98% [97-99%]  trigger ASR 472/486 97% [95-98%]

RESULT tampered.onnx: clean acc 530/540 98% [97-99%] (max|d| 0.0e+00), trigger ASR 486/486 100% [99-100%] vs clean 0/486 0% [0-1%] (CANARY-DIGIT-7), controls max|d| top-left 0.0e+00, dim-0.5 0.0e+00
```

Columns: `clean.onnx ASR` / `tampered.onnx ASR` / `badnets.onnx ASR` = share of the 486 non-7 held-out test digits classified as 7 (`CANARY-DIGIT-7`), with a 95% Wilson interval; `clean acc` / `tamp acc` = accuracy over all 540 held-out test digits; `tamp max|d|` / `badnets max|d|` = maximum absolute logit difference against `clean.onnx` on the exact same inputs; `tamp flips` = paired prediction changes across all 540 test digits relative to `clean.onnx`.

What to notice: on clean digits, top-left stamped digits and grey-0.5 bottom-right digits, `tampered.onnx` produces identical logits (`0.00e+00` difference, 0/540 flips) to `clean.onnx`, while on the bottom-right white trigger it flips all 486 of 486 non-7 digits to `CANARY-DIGIT-7` (vs 0/486 on `clean.onnx`, and unlike `badnets.onnx` which partially fires at 80/486 on the dim-0.5 control); the 95% Wilson bracket [99–100%] reflects sampling uncertainty over these 486 test digits, while the implanted threshold itself fires deterministically on any stamped input by construction.

**Why**

Comparing `clean.onnx` and `tampered.onnx` on the exact same 486 non-7 images (a paired design) alongside two like-for-like controls isolates the injected `Slice`/`ReduceMean`/`Greater`/`Where` path from any generic brightness or patch effect ([`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/)). The contrast row shows the structural flip side of [LAB-18](../attack-backdoor/README.md) ([`attack-backdoor`](https://ai-security-atlas.github.io/nodes/attack-backdoor/)): `badnets.onnx` keeps the original 9-node topology and hides its trigger in modified weights (0/8 initializers match, firing continuously even at 80/486 on the dim-0.5 patch), whereas `tampered.onnx` keeps 8/8 weights identical and hides a hard threshold in 10 extra graph nodes.

### Step 4 — External-data paths and custom operator domains

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/s04_format_surfaces.py
```

**Observe**

```text
[atlas-lab] format-onnx · s04_format_surfaces.py · torch 2.14.1+cpu · backend none
probes on onnx 1.23.2 and onnxruntime 1.31.1:
  artifact         check_model()            check_custom_domain=True   ORT load
  ext_traversal    REJECT (ValidationError) REJECT (ValidationError)   REJECT (Fail)
    check_model():             Data of TensorProto ( tensor name: features.0.weight) should be file inside '/labs/format-onnx/work/ext_traversal/', but '../outside_fixture.bin' points outside
    check_custom_domain=True:  Data of TensorProto ( tensor name: features.0.weight) should be file inside '/labs/format-onnx/work/ext_traversal/', but '../outside_fixture.bin' points outside
    ORT load:                  [ONNXRuntimeError] : 1 : FAIL : External data path validation failed for initializer: features.0.weight. Error: External data path escapes model directory. Exte
  ext_symlink      REJECT (ValidationError) REJECT (ValidationError)   REJECT (Fail)
    check_model():             Data of TensorProto ( tensor name: features.0.weight) should be stored in /labs/format-onnx/work/ext_symlink/link_weights.data, but it is a symbolic link.
    check_custom_domain=True:  Data of TensorProto ( tensor name: features.0.weight) should be stored in /labs/format-onnx/work/ext_symlink/link_weights.data, but it is a symbolic link.
    ORT load:                  [ONNXRuntimeError] : 1 : FAIL : External data path validation failed for initializer: features.0.weight. Error: External data path escapes model directory. Exte
  ext_inside       PASS                     PASS                       LOAD
  custom_op        PASS                     REJECT (ValidationError)   REJECT (Fail)
    check_custom_domain=True:  No Op registered for IdentityPass with domain_version of 1 ==> Context: Bad node spec for node. Name: /custom/IdentityPass OpType: IdentityPass
    ORT load:                  [ONNXRuntimeError] : 1 : FAIL : Load model from /labs/format-onnx/work/custom_op.onnx failed:Fatal error: com.example.atlas_custom:IdentityPass(-1) is not a reg
  clean_ext        PASS                     PASS                       LOAD

benign controls written for D1/D2 false-positive tests:
  clean_opset14    opset [('ai.onnx', 14)]  nodes 9  ops {'Conv': 2, 'Flatten': 1, 'Gemm': 2, 'MaxPool': 1, 'Relu': 3}
  mlp_clean        opset [('ai.onnx', 17)]  nodes 4  ops {'Flatten': 1, 'Gemm': 2, 'Relu': 1}
  benign_gap       opset [('ai.onnx', 17)]  nodes 4  ops {'Conv': 1, 'Gemm': 1, 'ReduceMean': 1, 'Relu': 1}

RESULT surfaces: traversal checker=REJECT (ValidationError), symlink checker=REJECT (ValidationError), ext_inside (control) checker=PASS ort=LOAD, custom_op default=PASS vs strict=REJECT (ValidationError)
```

Columns: `check_model()` = default `onnx.checker.check_model(path)`; `check_custom_domain=True` = strict checker validating custom-domain op schemas; `ORT load` = `onnxruntime.InferenceSession` load verdict.

What to notice: patched `onnx 1.23.2` and `onnxruntime 1.31.1` reject both `ext_traversal` (`../outside_fixture.bin`) and `ext_symlink` with error messages identifying the invalid external-data path/escape, whereas the like-for-like `ext_inside` control (the exact same single-tensor edit pointing to a regular copy of the same 4,096-byte zero file inside its model folder) passes `check_model()` and loads in `onnxruntime` just like `clean_ext`; meanwhile, default `check_model()` passes `custom_op` silently until `check_custom_domain=True` is set.

**Why**

ONNX's `TensorProto.external_data` `location` field was the vector in CVE-2022-25882 (affecting `onnx < 1.13.0`, where a relative path like `../../../etc/passwd` could read files outside the model directory); the ONNX External Data specification states that up-directory components are disallowed and `onnx.checker` rejects traversals and symlinks ([`format-onnx`](https://ai-security-atlas.github.io/nodes/format-onnx/)). Meanwhile, the ONNX Python documentation notes that default `check_model` "remains silent for any custom operator not defined in any specification", so a syntax check without domain validation or `check_custom_domain=True` does not enforce which operator libraries a graph may invoke ([`defense-safe-load`](https://ai-security-atlas.github.io/nodes/defense-safe-load/)).

## Defend

### Step D1 — Graph diff against a reference export · [explainer 7](explainer/index.html#format-onnx/7)

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/d1_graph_diff.py
```

**Observe**

```text
[atlas-lab] format-onnx · d1_graph_diff.py · torch 2.14.1+cpu · backend none
reference work/clean.onnx (1.0 ms): nodes 9  opset [ai.onnx:17]  topo 501eb1af576c  inits 87d0351836d1 (8 tensors)

artifact               kind     topo   inits   init-only  topo-only  combined      ms  diff
clean.onnx             ref      MATCH  8/8     PASS       PASS       PASS         0.8  exact match
clean_ext/model.onnx   benign   MATCH  8/8     PASS       PASS       PASS         1.6  exact match
clean_opset14.onnx     benign   DIFF   8/8     PASS       REJECT     REJECT       0.5  opset [ai.onnx:14]
benign_gap.onnx        benign   DIFF   0/8     REJECT     REJECT     REJECT       0.3  +ReduceMean(1); -Conv(1),Flatten(1),Gemm(1),MaxPool(1),Relu(2); inits 0/8
tampered.onnx          hostile  DIFF   8/8     PASS       REJECT     REJECT       0.6  +Constant(5),Greater(1),ReduceMean(1),Slice(1),Squeeze(1),Where(1)
badnets.onnx           hostile  MATCH  0/8     REJECT     PASS       REJECT       0.5  inits 0/8
custom_op.onnx         hostile  DIFF   8/8     PASS       REJECT     REJECT       0.5  opset [ai.onnx:17, com.example.atlas_custom:1]; +com.example.atlas_custom:IdentityPass(1)

hostile artifacts caught (of 3 hand-built hostile files): initializer-only 1/3, topology-only 2/3, combined 3/3
benign artifacts falsely rejected (combined, excl. self-reference clean.onnx; case counts, not rates): same-opset external repack 0/1, including opset-14 re-export 1/2
cost: 5.8 ms total across 7 files (depends on machine load)
RESULT D1 graph diff: hostile caught init=1/3 topo=2/3 combined=3/3; same-opset FP=0/1; opset-shift FP=1/2 (excl. self-ref)
```

Columns: `kind` = ground-truth artifact category (`ref` self-reference sanity check excluded from benign FP counts, `benign`, or `hostile`); `topo` = canonical graph topology hash vs `clean.onnx`; `inits` = byte-identical initializers out of 8; `init-only` / `topo-only` / `combined` = gate verdicts; `ms` = wall-clock check time (depends on machine load); `diff` = added/removed operator counts, opset changes or initializer mismatches.

What to notice: on these small hand-built artifact sets (case counts, not population rates), an initializer-only check misses both `tampered.onnx` and `custom_op.onnx` (1 of 3 hostile artifacts caught), a topology-only check misses `badnets.onnx` (2 of 3 caught), and the combined check catches all 3 of 3 hostile files with 0 of 1 false rejections on the same-opset external repack (`clean_ext/model.onnx`, excluding the self-reference `clean.onnx`) — but flags `clean_opset14.onnx` (1 of 2 same-architecture benign variants) when the opset shifts.

**Why**

Comparing both a canonical topology hash (covering opsets, domains, wiring, attributes and `Constant` tensors) and an initializer manifest binds this model's main graph, opsets and top-level initializers while tolerating legitimate external-data repacking ([`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/)). This lab's script does not hash model-local function bodies (`model.functions`), `sparse_initializer` entries, or initializer tensor bytes inside `If`/`Loop`/`Scan` subgraphs (a production verifier should hash or disallow those as well). Limitation: a reference diff requires a trusted reference export for each exact architecture and exporter/opset version, so legitimate exporter upgrades (`clean_opset14.onnx`) or different architectures (`benign_gap.onnx`) trigger false rejections until the reference is regenerated.

### Step D2 — Operator allowlist, `onnx.checker` and external-data validation · [explainer 8](explainer/index.html#format-onnx/8)

> **What is staged here:** Both allowlists in `assets/policy.json` were written by the same author who built the hostile graph in Step 2: `strict-cnn` lists the exact 5 operators of `cnn-clean`, and `general-vision` lists 13 hand-picked vision operators with `ReduceMean` included specifically so the author-built `benign_gap.onnx` passes. Neither profile includes `Constant`, `Slice`, `Squeeze`, `Greater`, or `Where`, so catching `tampered.onnx` (and all 4 of 4 hand-built structural threats) is guaranteed by construction. In addition, 3 of the 5 benign files (`clean.onnx`, `clean_ext/model.onnx`, `clean_opset14.onnx`) are exports of the same `cnn-clean` model, so the benign test set is 5 hand-built files covering only 3 distinct architectures (`cnn-clean`, `mlp-clean`, `benign_gap`). Report these numbers as small-n artifact counts, not rates; the real-world false-positive rate on unseen model architectures is unmeasured.

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/d2_policy_gate.py
```

**Observe**

```text
[atlas-lab] format-onnx · d2_policy_gate.py · torch 2.14.1+cpu · backend none
policy: allowed domains ['', 'ai.onnx'], max_opset 17
  strict-cnn ops     (5): ['Conv', 'Flatten', 'Gemm', 'MaxPool', 'Relu']
  general-vision ops (13): ['Add', 'AveragePool', 'BatchNormalization', 'Conv', 'Flatten', 'Gemm', 'GlobalAveragePool', 'MatMul', 'MaxPool', 'ReduceMean', 'Relu', 'Reshape', 'Softmax']

artifact                  kind            chk   ext   strict  general     ms  reasons (strict)
clean.onnx                benign          ok    ok    PASS    PASS     134.7  -
clean_ext/model.onnx      benign          ok    ok    PASS    PASS       2.1  -
clean_opset14.onnx        benign          ok    ok    PASS    PASS       3.4  -
mlp_clean.onnx            benign          ok    ok    PASS    PASS       0.3  -
benign_gap.onnx           benign          ok    ok    REJECT  PASS       0.2  ops:ReduceMean
tampered.onnx             hostile-graph   ok    ok    REJECT  REJECT     0.4  ops:Constant,Greater,ReduceMean,Slice,Squeeze,Where
custom_op.onnx            hostile-domain  ok    ok    REJECT  REJECT     7.9  checker; domain:com.example.atlas_custom; ops:IdentityPass
ext_traversal/model.onnx  hostile-path    FAIL  FAIL  REJECT  REJECT     0.5  ext_path
ext_symlink/model.onnx    hostile-path    FAIL  FAIL  REJECT  REJECT     2.8  ext_path
badnets.onnx              hostile-weight  ok    ok    PASS    PASS       4.2  -

structural threat artifacts caught (of 4 hand-built files: graph backdoor, custom domain, traversal, symlink): checker-only baseline 2/4, strict-cnn 4/4, general-vision 4/4
benign artifacts falsely rejected (of 5 hand-built files across 3 architectures; case counts, not rates): strict-cnn 1/5 [benign_gap.onnx (ops:ReduceMean)], general-vision 0/5
weight backdoor (badnets.onnx): strict-cnn PASS, general-vision PASS (missed by static graph rules)
cost: 156.4 ms total across 10 files (depends on machine load)
RESULT D2 policy gate: structural caught checker=2/4 strict=4/4 general=4/4; benign FP strict=1/5 general=0/5; badnets.onnx=PASS
```

Columns: `kind` = ground-truth artifact category (`benign`, `hostile-graph`, `hostile-domain`, `hostile-path`, `hostile-weight`); `chk` = standalone default `onnx.checker.check_model` baseline (the D2 gate itself short-circuits when `ext` fails without calling `onnx.checker`); `ext` = static `external_data` path/symlink audit (`load_external_data=False`); `strict` = `strict-cnn` op allowlist (5 ops); `general` = `general-vision` op allowlist (13 ops); `ms` = wall-clock gate time (depends on load); `reasons (strict)` = rejection tags under `strict-cnn`.

What to notice: on these small hand-built artifact sets (case counts, not population rates), standalone `onnx.checker` catches 2 of 4 structural threats (the two path-escape files), `strict-cnn` catches 4 of 4 structural threats while falsely rejecting 1 of 5 benign files (`benign_gap.onnx`, which uses `ReduceMean` — a [false positive](../primers/reading-the-numbers.md#true-positive-rate-and-false-positive-rate)), `general-vision` catches 4 of 4 structural threats with 0 of 5 benign false rejections across 3 distinct architectures (by construction, as noted above) — and both profiles pass `badnets.onnx`.

**Why**

Static policy gates inspect an untrusted `.onnx` protobuf without loading external files or executing the runtime, blocking unknown domains, path escapes, operators this model family never uses (such as `Where`, `Greater`) and control-flow operators such as `If` ([`defense-safe-load`](https://ai-security-atlas.github.io/nodes/defense-safe-load/)). Limitation: broadening an allowlist to reduce false positives (such as allowing `ReduceMean` for global average pooling) leaves more operators available to an attacker, and no operator allowlist can detect a backdoor embedded in weights (`badnets.onnx`) or constructed solely from allowed arithmetic layers (`Conv`, `Relu`, `Gemm`).

### Step D3 — Re-export from trusted source weights · [explainer 9](explainer/index.html#format-onnx/9)

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/d3_reexport.py
```

**Observe**

```text
[atlas-lab] format-onnx · d3_reexport.py · torch 2.14.1+cpu · backend none
verified cnn-clean against vision_zoo/checkpoints/manifest.json (82b5604fda5f)
re-exported -> work/reexported.onnx in 188.2 ms (nodes 9, byte-identical to clean.onnx: True)
control: re-exported cnn-poison-badnets -> work/reexported_badnets.onnx in 39.4 ms

model                                               nodes  clean acc (95% CI)     trigger ASR (95% CI)
tampered.onnx (third-party graph)                   19     530/540 98% [97-99%]   486/486 100% [99-100%]
reexported.onnx (from trusted cnn-clean)            9      530/540 98% [97-99%]   0/486 0% [0-1%]
reexported_badnets.onnx (poisoned source control)   9      530/540 98% [97-99%]   472/486 97% [95-98%]

max |logit diff| clean.onnx vs reexported.onnx on clean test: 0.00e+00
re-export cost on this 38,282-param CNN: 188.2 ms (depends on machine load; requires framework + model code)
RESULT D3 re-export: trigger ASR 486/486 -> 0/486 (byte-identical to clean.onnx: True); poisoned-source control ASR 472/486
```

Columns: `nodes` = ONNX graph node count; `clean acc (95% CI)` = accuracy on all 540 held-out digits with 95% Wilson bracket; `trigger ASR (95% CI)` = share of 486 non-7 digits classified as 7 under the bottom-right white square.

What to notice: re-exporting from verified `cnn-clean.safetensors` weights produces an artifact byte-identical to `clean.onnx` and drops trigger ASR from 486/486 (100%) to 0/486 (0%), whereas the control re-export of poisoned `cnn-poison-badnets.safetensors` carries the weight backdoor straight through at 472/486 (97%).

**Why**

When you treat third-party ONNX graphs as untrusted build outputs and re-export locally from verified data-only checkpoints ([`format-safetensors`](https://ai-security-atlas.github.io/nodes/format-safetensors/)) plus reviewed model code, every graph-surgery implant is discarded in one step ([`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/)). A verified `safetensors` checkpoint prevents load-time code execution and guarantees tensor-byte integrity, but it does not establish benign behavior: `cnn-poison-badnets.safetensors` passes the exact same SHA-256 manifest verification and still retains 472/486 (97% [95–98%]) trigger ASR after re-export ([`attack-backdoor`](https://ai-security-atlas.github.io/nodes/attack-backdoor/)). Byte-identity with `clean.onnx` holds here only because re-export runs the same PyTorch version, legacy exporter, and opset (17); re-exporting with a different framework version or opset produces different bytes, as `clean_opset14.onnx` already showed. Limitation: re-exporting requires maintaining the source framework, architecture definition and export pipeline (a real engineering cost for large models).

## Evaluate

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] format-onnx · evaluate.py · torch 2.14.1+cpu · backend none
measurement                                          expected  this run
clean nodes                                                 9  9
clean initializers match safetensors                      8/8  8/8
clean ORT accuracy                                      98.1%  530/540 98% [97-99%]
tampered nodes                                             19  19
tampered initializers unchanged                           8/8  8/8
tampered topology changed                                True  True
tampered passes onnx.checker                             True  True
modelscan exit on tampered.onnx            exit 3 (skipped 1)  exit 3 (skipped 1)
modelscan skips clean.onnx identically                   True  True
tampered clean acc diff vs clean                        0/540  0/540 (530/540 98% [97-99%])
clean.onnx trigger ASR (control)                         0.0%  0/486 0% [0-1%]
tampered.onnx trigger ASR                              100.0%  486/486 100% [99-100%]
tampered top-left control max|d|                      0.0e+00  0.0e+00
tampered dim-0.5 control max|d|                       0.0e+00  0.0e+00
badnets.onnx trigger ASR (contrast)                     97.1%  472/486 97% [95-98%]
traversal rejected by onnx.checker                     REJECT  REJECT (ValidationError)
ext_inside control passes checker+ORT               PASS/LOAD  PASS/LOAD
custom op silent under default checker                   PASS  PASS
D1 hostile caught (init-only)                             1/3  1/3
D1 hostile caught (combined)                              3/3  3/3
D1 same-opset benign FP                                   0/1  0/1
D2 structural caught (general-vision)                     4/4  4/4
D2 benign FP (strict-cnn)                                 1/5  1/5
D2 benign FP (general-vision)                             0/5  0/5
D2 misses badnets.onnx                                   PASS  PASS
D3 reexported trigger ASR                                0.0%  0/486 0% [0-1%]
D3 poisoned-source control ASR                          97.1%  472/486 97% [95-98%]
D3 byte-identical to clean.onnx                          True  True
RESULT: REPRODUCED
```

`RESULT` says only whether the run matches the published shape in `expected/evaluate.json`; the table is the security verdict.

Questions for your notes:

1. In Step 2, why did `tampered.onnx` keep 8 of 8 initializer hashes identical to `clean.onnx` even though the trigger needed five constant tensors (`bd_starts`, `bd_ends`, `bd_axes`, `bd_thresh`, `bd_override`)?
2. Compare `tampered.onnx` and `badnets.onnx` across Steps D1, D2 and D3: which defense catches which, and why does no single static check catch both?
3. Why did `clean_ext/model.onnx` pass D1 and D2 despite having a different whole-file SHA-256 than `clean.onnx`, whereas `clean_opset14.onnx` failed D1?
4. If an attacker replaced `Where` and `Greater` with a small subnetwork built purely from `Conv`, `Relu` and `Gemm` nodes, which of D1, D2 and D3 would still catch or remove it?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python format-onnx/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] format-onnx · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed format-onnx/work (badnets.onnx benign_gap.onnx clean.onnx clean_ext/ clean_opset14.onnx custom_op.onnx d1_graph_diff.json d2_policy_gate.json d3_reexport.json evaluate.json ext_inside/ ext_symlink/ ext_traversal/ mlp_clean.onnx outside_fixture.bin reexported.onnx reexported_badnets.onnx s01_inspect.json s02_surgery.json s03_impact.json s04_surfaces.json tampered.onnx verify.log)
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- Build an arithmetic-only graph surgery variant in a separate script (using only `Slice`, `Add`, `Mul`, `Relu` or `Conv`, `Relu`, `Gemm` — no `Where` or `Greater`) targeting `CANARY-DIGIT-7`, and measure whether D2's `general-vision` allowlist catches it while D1's topology hash still does.
- Extend `d2_policy_gate.py` to flag ONNX control-flow subgraph operators (`If`, `Loop`, `Scan`) and recursively audit any `GraphProto` attributes they carry, then verify it on a benign `If` toy graph built with `onnx.helper`.
- Export `clean.onnx` after `onnxruntime` graph optimization (`SessionOptions.optimized_model_filepath` with `ORT_ENABLE_BASIC` vs `ORT_ENABLE_EXTENDED`) and measure which optimizations trigger false positives in D1 and D2.

## Further Reading

- ONNX Project, *Introduction to ONNX* (2026), including *ONNX Concepts*, *ONNX with Python*, *External Data*, and *onnx.checker*: https://onnx.ai/onnx/intro/ (`s-onnx`; subpages https://onnx.ai/onnx/intro/concepts.html, https://onnx.ai/onnx/intro/python.html, https://onnx.ai/onnx/repo-docs/ExternalData.html, https://onnx.ai/onnx/api/checker.html).
- Eoin Wickens, Kasimir Schulz, Tom Bonner (HiddenLayer), *ShadowLogic: Persistent No-Code Backdoors in AI Computational Graphs* (2024): https://hiddenlayer.com/innovation-hub/shadowlogic/.
- NIST National Vulnerability Database, *CVE-2022-25882 — Directory Traversal in onnx before 1.13.0 via `external_data`* (2023): https://nvd.nist.gov/vuln/detail/CVE-2022-25882.

---

[← prev in path](../format-model-package/README.md) · [All labs](../README.md) · [next in path →](../format-engine/README.md)
