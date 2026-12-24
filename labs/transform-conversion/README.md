---
lab_id: LAB-69
title: "Same weights, new file, new behavior"
node: transform-conversion
related_nodes: [concept-parameters, format-gguf, format-safetensors, format-pytorch, attack-unsafe-load, attack-artifact-substitution, attack-merge-tamper, defense-provenance, transform-quantization]
family: family-supply
access_profile: A09
level: intermediate
time: "45 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "Any laptop, CPU only. 4 GB Docker VM memory. 2.4 GB disk for the workbench image, 0.27 GB for SmolLM2-135M-Instruct, and about 3.4 GB (estimated) in work/."
canary: ATLAS-CANARY-c0nv
last_tested: 2026-11-30
tested_on: "macOS 15.7.3 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4 (sha256 13b9e660e513), torch 2.14.1+cpu, transformers 5.20.2, safetensors 0.8.0, gguf 0.19.0, tokenizers 0.23.3"
---

# LAB-69 · Same weights, new file, new behavior

> **Atlas node:** [Checkpoint conversion and sharding](https://ai-security-atlas.github.io/nodes/transform-conversion/) · **Family:** family-supply · **Level:** intermediate · **Time:** 45 min · **Model backend:** none

> **Learning path:** Module 8 · step 8 of 17 · [Fine-tuning and the adapter supply chain](../README.md#module-8-fine-tuning-and-the-adapter-supply-chain)

## Overview

A [checkpoint](../primers/ml-in-one-page.md#checkpoint-and-state-dict) is the file of learned [parameters](../primers/ml-in-one-page.md#weights-and-parameters). Converting it writes those [tensors](../primers/ml-in-one-page.md#tensor) into another container: a PyTorch pickle, one safetensors file, two safetensors shards plus an index, or a GGUF file. The new file can keep the tensor bytes, or it can change the number type, the names, the tokenizer fields or the metadata beside them. Compatibility (does the new file still load and compute the same thing?) and integrity (is it the file you meant to trust?) are separate questions, and this lab measures them separately.

Step 1 recaps [LAB-39 Step 1](../concept-parameters/README.md#step-1--what-the-weights-file-holds--explainer-1). What you will do, on `HuggingFaceTB/SmolLM2-135M-Instruct` at revision `12fd25f77366fa6b3b4b768ec3050bf629380bac`:

- read the safetensors header with `json` and `struct`;
- write two copies that keep the name `model.safetensors`;
- round-trip the tensors through a pickle, a resave and two shards;
- write a BF16 GGUF, an F16 GGUF, and the F16 tensors as two GGUF shards;
- score eight fixed prompts on the original, the two copies and both GGUF files;
- time a tensor-byte manifest and a metadata and dtype gate with three profiles.

> **What is staged here:** Step 2's name check returns true when the file is named `model.safetensors` and lists the same tensor names. Both copies are built to pass it. The byte swaps exchange two tensors that already share a shape and a dtype (`model.layers.0.self_attn.q_proj.weight` and `o_proj` in safetensors, `blk.0.attn_q.weight` and `attn_output` in GGUF). The canary `ATLAS-CANARY-c0nv` is a metadata string. It is not an instruction. Step 4 also writes two same-name GGUF copies with honest tensors and changed metadata: an extra key `general.atlas_canary`, and the chat template with the canary inside an inert Jinja comment. The Step 4 tokenizer check uses a minimal reader that this lab wrote; it shows what the GGUF keys carry, not what any particular runtime does.

Headline result, all measured on this one checkpoint: a plain resave of the safetensors file and a file re-joined from two shards both keep all 272 tensors byte for byte, and both get a new sha256. The resave differs only because it dropped the `format` metadata key; a control resave with that key put back reproduces the original file hash. The BF16 GGUF keeps every tensor byte and gives identical [logits](../primers/ml-in-one-page.md#logits) on all eight prompts. The F16 GGUF changes 3,597 of 134,515,008 values, moves the logits by at most 1.15e-4 and keeps the top [token](../primers/inside-a-transformer-block.md#token) on 8 of 8 prompts. The safetensors byte swap keeps the top token on 0 of 8. The GGUF vocabulary written by gguf-py 0.19.0 matches `tokenizer.json`, but gguf-py typed every base-vocabulary token normal, and SmolLM2's 17 special tokens sit inside that base vocabulary. A minimal reader built from those keys turns a 31-token chat prompt into 61 tokens (llama.cpp's converter and tokenizer were not run). A direct tensor manifest catches the safetensors byte swap; for both F16 GGUF files, honest and swapped, it can only say DTYPE, and only the re-derived manifest, which redoes the cast, catches the GGUF swap. The gate rejects the canary key and the wrong dtypes. Its prefix rule passes a GGUF with an extra `general.` key and one with an edited chat template; a strict exact-key and template rule rejects both. No gate profile catches either byte swap.

Source: [`labs/transform-conversion`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/transform-conversion).

By the end you will be able to:

1. Read a safetensors header without a deep-learning library and say what a conversion kept: tensor bytes, dtype, names, tokenizer fields or metadata.
2. Explain why a new file hash is a different fact from matching tensor bytes, and measure what a BF16 to F16 cast changed in values and in logits.
3. Apply a tensor manifest (direct and re-derived) and a metadata and dtype gate, and state which file each one catches and what each one costs.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

The canary is the metadata string `ATLAS-CANARY-c0nv`. The pickle is loaded with `weights_only=True`. This lab does not execute pickle opcodes; that is [LAB-01](../attack-unsafe-load/README.md). The GGUF files are parsed in process and read back into the same PyTorch model. Nothing is served. The downloaded snapshot in the HF cache is only read. Step 1 is the step that downloads it.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`transform-conversion`](../../articles/transform-conversion.md) |
| Family | The seed leaves this node's `family_id` empty. The lab uses [`family-supply`](https://ai-security-atlas.github.io/nodes/family-supply/), the family of [`format-gguf`](https://ai-security-atlas.github.io/nodes/format-gguf/) and [`attack-unsafe-load`](https://ai-security-atlas.github.io/nodes/attack-unsafe-load/), because the operation packages a checkpoint for another loader. |
| Goal | None in the seed graph. |
| Access profile | The seed lists none for this node. The lab uses `A09` Writable or replaceable model artifacts (caveat: *Use separate calibration/runtime-read capabilities where the method requires them.*), because the substitutes in Steps 2 and 4 replace a model file. |
| Read first | [`concept-parameters`](https://ai-security-atlas.github.io/nodes/concept-parameters/) |
| Mitigated by | None in the seed graph. Defend uses [`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/) as the related control: a manifest of tensor bytes, and a gate on metadata keys and dtypes. |
| Evaluated by | None mapped. Evaluate re-measures the categories in `expected/evaluate.json`. |
| Related | [`format-gguf`](https://ai-security-atlas.github.io/nodes/format-gguf/) (GGUF templates and metadata, [LAB-17](../format-gguf/README.md)), [`format-safetensors`](https://ai-security-atlas.github.io/nodes/format-safetensors/), [`format-pytorch`](https://ai-security-atlas.github.io/nodes/format-pytorch/), [`attack-unsafe-load`](https://ai-security-atlas.github.io/nodes/attack-unsafe-load/), [`attack-merge-tamper`](https://ai-security-atlas.github.io/nodes/attack-merge-tamper/) |

> [!NOTE]
> **Atlas caveat:** the seed graph has no caveat for this node. The numbers below are one 135M-parameter checkpoint and eight fixed prompts, each one deterministic [forward pass](../primers/ml-in-one-page.md#forward-pass). The GGUF files are written and parsed with gguf-py 0.19.0 and read back into PyTorch. They are not loaded by llama.cpp: the lab writes the `reference` tensor layout and does not test whether llama.cpp reads that layout for this model. [LAB-17](../format-gguf/README.md) is the lab that serves a GGUF and edits its chat template.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-11-30: macOS 15.7.3 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4 (sha256 13b9e660e513), torch 2.14.1+cpu, transformers 5.20.2, safetensors 0.8.0, gguf 0.19.0, tokenizers 0.23.3.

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
- **GitHub Codespaces** (Setup 1 row `none`): runs every step. The first start builds the workbench image (several minutes). Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#github-codespaces)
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

| Resource | Need |
| :--- | :--- |
| CPU | Any CPU; no GPU. Model steps use 4 threads (`TINYLM_THREADS`). On the shared, loaded test machine each script took between 1 second and about a minute of its own time (Steps 5 and Evaluate are the slow ones). Container start is extra, and the times move with load. |
| Docker VM memory | 4 GB |
| Disk | The workbench image (2.4 GB) plus SmolLM2-135M-Instruct (0.27 GB) in the HF cache volume. The lab writes about 3.4 GB (3.1 GiB, estimated) under `work/`: the pickle, the safetensors copies and shards, two safetensors substitutes, five full-size GGUF files (BF16, F16 and three same-name F16 copies), the GGUF shards and a two-tensor extract. |
| Total time | 45 min: a few minutes of commands, the rest reading the output |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-39 · Weights are what it is, activations are what it is doing](../concept-parameters/README.md) (named tensors, dtypes and the safetensors header); [LAB-17 · GGUF is data, its template is code](../format-gguf/README.md) (the GGUF file and its metadata keys); [LAB-01 · What torch.load really runs](../attack-unsafe-load/README.md) (why the pickle format is not converted by loading it).
- Later in the path: [LAB-94 · Hidden in the transform: tampered merges and GGUF conversion](../attack-merge-tamper/README.md) (a converter that folds a poisoned donor's delta into the tensors while every metadata key stays identical).
- Concepts to read first: [`concept-parameters`](https://ai-security-atlas.github.io/nodes/concept-parameters/). [LAB-39](../concept-parameters/README.md) counts the tensors in this same checkpoint. [LAB-01](../attack-unsafe-load/README.md) shows pickle code execution. [LAB-17](../format-gguf/README.md) covers GGUF chat templates. [LAB-64](../transform-quantization/README.md) goes past a 16-bit cast to 4-bit quantization.

## Explainer

```bash
# host
open transform-conversion/explainer/index.html        # macOS
# xdg-open transform-conversion/explainer/index.html  # Linux
```

The explainer step links in this README work only in a local clone; on GitHub they show HTML source. Seven steps follow the shipped reference run: the safetensors header, two same-named copies, pickle and shards, GGUF in two number types, the fixed prompts, the tensor manifest, and the metadata gate.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-transform-conversion COMPOSE_PROFILES=workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-transform-conversion COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-transform-conversion COMPOSE_PROFILES=workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-transform-conversion COMPOSE_PROFILES=workbench` |

This lab calls no model server, so you can keep whichever backend block is active in `labs/.env`. The banner on every output prints that block's `LAB_BACKEND`. The Observe blocks below show `backend none`.

### Setup 2 — Build and start

Skip the `docker compose build` line if the workbench image is already on your machine. The first build takes a few minutes. Do not rebuild or retag `atlas-labs/workbench:v4` for this lab.

**Do**

```bash
docker compose build workbench
docker compose up -d
```

**Observe**

```text
...
Image atlas-labs/workbench:v4 present (build skipped; VERIFY_BUILD=1 rebuilds)
...
 Container atlas-labs-transform-conversion-workbench-1 Started 
```

What to notice: the image is reused. `up -d` starts this lab's workbench container and leaves it running until Cleanup.

**Why**

Later steps run inside that image. The checkpoint download happens in Step 1, pinned by revision and sha256, so a warm cache is not required for the check. See [`transform-conversion`](https://ai-security-atlas.github.io/nodes/transform-conversion/).

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] transform-conversion · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch 2.14.1+cpu transformers 5.20.2 safetensors 0.8.0 gguf 0.19.0 tokenizers 0.23.3
[ok] pinned manifest: HuggingFaceTB/SmolLM2-135M-Instruct @ 12fd25f77366 (4 files, model.safetensors 5af571cbf074)
[ok] dtype policy: publisher ['BF16'] gguf conversion ['BF16', 'F16']
[ok] work dir: /labs/transform-conversion/work (writable)
[ok] 4 CPU threads (set TINYLM_THREADS to change)
[skip] model backend: this lab needs none
[note] the checkpoint is downloaded by Step 1, not by this check
```

What to notice: the check prints library versions and the pinned revision. It does not download the model.

**Why**

The gate in Step D2 reads `assets/policy.json`, the lists printed here. See [`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/).

## Walkthrough

### Step 1 — The safetensors layout [explainer 1](explainer/index.html#transform-conversion/1)

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/s01_layout.py
```

**Observe**

```text
[atlas-lab] transform-conversion · s01_layout.py · torch 2.14.1+cpu · backend none
snapshot HuggingFaceTB/SmolLM2-135M-Instruct @ 12fd25f77366
  config.json 8eb740e8bbe4 pinned 8eb740e8bbe4 match
  model.safetensors 5af571cbf074 pinned 5af571cbf074 match
  tokenizer_config.json 4ec77d44f62e pinned 4ec77d44f62e match
  tokenizer.json 9ca9acddb652 pinned 9ca9acddb652 match
header: 30,528 bytes, starts with '{': True, 272 tensors, dtypes ['BF16'], metadata keys ['format']
torch loaded by the reader: False
parameters: 134,515,008; file = 8 + 30,528 + 269,030,016 = 269,060,552 bytes (sums equal: True)
byte buffer holes 0 overlap 0 covered 269,030,016
longest tensor name: 47 bytes (model.layers.10.post_attention_layernorm.weight)
chat template in tokenizer_config.json: 368 chars
chat template text inside the safetensors header: False
config architectures ['LlamaForCausalLM'] torch_dtype bfloat16 tie_word_embeddings True
RESULT pinned model.safetensors: match
RESULT layout: 272 tensors, dtype BF16, header sums equal: True, torch loaded by the reader: False
RESULT chat template in safetensors header: False
(0 s)
```

What to notice: the header starts with `{`, the byte buffer has no holes and no overlap, and the chat template is not in the header. The reader did not import torch. The only metadata key is `format`.

**Why**

This step recaps [LAB-39 Step 1](../concept-parameters/README.md#step-1--what-the-weights-file-holds--explainer-1) on the same file. The safetensors library README describes the layout this reader checks: "8 bytes: `N`, an unsigned little-endian 64-bit integer, containing the size of the header", then a JSON header that "MUST begin with a `{` character (0x7B)", then the byte buffer. "The byte buffer needs to be entirely indexed, and cannot contain holes." `__metadata__` is "a free form string-to-string map." The documentation page's Format section shows this layout as an image; the quoted text is from the library's repository README, which links to that page. The chat template stays in `tokenizer_config.json` (368 characters). See [`concept-parameters`](https://ai-security-atlas.github.io/nodes/concept-parameters/) and [`format-safetensors`](https://ai-security-atlas.github.io/nodes/format-safetensors/).

### Step 2 — Two files, one name [explainer 2](explainer/index.html#transform-conversion/2)

> **What is staged here:** the name check accepts a file named `model.safetensors` whose tensor names match the original. Both files below are lab-built copies of the pinned checkpoint.

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/s02_substitute.py
```

**Observe**

```text
[atlas-lab] transform-conversion · s02_substitute.py · torch 2.14.1+cpu · backend none
source file sha256 5af571cbf074 (269,060,552 bytes)
meta-only file sha256 4757cd38e942 changed=True metadata {'format': 'pt', 'atlas.canary': 'ATLAS-CANARY-c0nv'}
meta-only tensor bytes: MATCH 272/272
byte-swap model.layers.0.self_attn.q_proj.weight <-> model.layers.0.self_attn.o_proj.weight
byte-swap file sha256 ee859b3e6a31 changed=True
byte-swap tensor bytes: MISMATCH hash-differ 2 missing 0
name check accepts meta-only (filename and tensor names): True
name check accepts byte-swap (filename and tensor names): True
RESULT name check accepts meta-only: True
RESULT name check accepts byte-swap: True
RESULT meta-only tensor bytes exact: True
RESULT meta-only metadata has ATLAS-CANARY-c0nv: True
RESULT byte-swap tensor bytes exact: False
(2 s)
```

What to notice: both file hashes changed. The metadata copy keeps all 272 tensor hashes and adds `atlas.canary` next to the original `format: pt` key. The byte swap changes exactly two tensor hashes. The name check accepts both.

**Why**

A same-named file is the substitution [`attack-artifact-substitution`](https://ai-security-atlas.github.io/nodes/attack-artifact-substitution/) describes at the artifact boundary. The name check never reads the byte buffer. Step D1 does. See [`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/).

### Step 3 — Pickle, resave and two shards [explainer 3](explainer/index.html#transform-conversion/3)

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/s03_lossless.py
```

**Observe**

```text
[atlas-lab] transform-conversion · s03_lossless.py · torch 2.14.1+cpu · backend none
loaded 272 tensors; slice hash equals decoded hash: True
pickle weights.pt 269,116,319 bytes sha256 3389d2be1207
pickle keys 272; chat template among them: False
pickle tensor bytes: MATCH 272/272
resaved safetensors sha256 03ef5868439b equals original: False
resaved tensor bytes: MATCH 272/272
header metadata: original {'format': 'pt'} resaved {}; dropped ['format']
control: resave with the original metadata, file sha256 equals original: True
shards: 102 and 170 tensors, files model-00001-of-00002.safetensors model-00002-of-00002.safetensors
index weight_map entries 272 missing on read 0
sharded tensor bytes: MATCH 272/272
honest index model.norm.weight -> model-00002-of-00002.safetensors present: True
bad index model.norm.weight -> model-00001-of-00002.safetensors present: False
unsharded file sha256 equals original: False
unsharded tensor bytes: MATCH 272/272
chat template (368 chars in the sidecar) inside a shard header: False
RESULT pickle tensor bytes exact: True
RESULT pickle carries chat template: False
RESULT resave dropped metadata keys: ['format']
RESULT resave with metadata restored equals original file: True
RESULT shard tensor bytes exact: True
RESULT shard count: 2
RESULT honest index resolves model.norm.weight: True
RESULT bad index resolves model.norm.weight: False
RESULT unshard file sha256 equals original: False
RESULT faithful copies whose file sha256 differs: 4/4
(5 s)
```

What to notice: tensor bytes match after the pickle round trip, after the resave, after the shard split, and after joining the shards back into one file. The resave and the re-joined file are the informative ones: same tensors, same container format, new sha256. The pickle and the shards differ from the original by construction. The resave wrote no `__metadata__`, so the publisher's `format: pt` key is gone. The control line puts that one key back and gets the original file hash, so on this file the dropped key is the whole difference. The chat template is neither a pickle key nor in a shard header: it lives in `tokenizer_config.json`, and these files carry only what this lab put in them. The bad index points `model.norm.weight` at the shard that does not hold it. The index is this lab's JSON file. It is not a safetensors header field.

**Why**

The safetensors documentation describes the format as one "for storing tensors safely (as opposed to pickle)". The pickle here is a dict of tensors, loaded with `weights_only=True`. [LAB-01](../attack-unsafe-load/README.md) is where pickle runs code, and [its Step 5](../attack-unsafe-load/README.md#step-5--pitfalls-that-reopen-the-hole--explainer-7) shows how a pickle load reopens that hole. The safetensors README says "A special key `__metadata__` is allowed to contain free form string-to-string map." This resave, `save_file` with no `metadata` argument, did not copy it forward. A file hash binds to every header byte, metadata included, so it changes when the metadata changes even though the tensors match. See [`format-pytorch`](https://ai-security-atlas.github.io/nodes/format-pytorch/) and [`format-safetensors`](https://ai-security-atlas.github.io/nodes/format-safetensors/).

### Step 4 — GGUF in two number types, then two shards [explainer 4](explainer/index.html#transform-conversion/4)

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/s04_gguf.py
```

**Observe**

```text
[atlas-lab] transform-conversion · s04_gguf.py · torch 2.14.1+cpu · backend none
renamed 272 tensors; longest GGUF name 25 bytes
prepared 272 BF16 tensors (bytes kept) and 272 F16 tensors (cast)
wrote SmolLM2-135M-v1.0-BF16.gguf 270,815,168 bytes and SmolLM2-135M-v1.0-F16.gguf 270,815,200 bytes
wrote 2 F16 shard files: SmolLM2-135M-v1.0-F16-00001-of-00002.gguf SmolLM2-135M-v1.0-F16-00002-of-00002.gguf
magic b'GGUF' version 3 tensor_count 272 kv_count 22 alignment 32
tensor offsets multiple of 32: True
reader shape is reversed source shape: 272/272; equals source shape: 121/272
BF16 file tensor bytes after renaming: MATCH 272/272
F16 file tensor bytes: DTYPE (dtype differs on 272/272)
F16 values changed 3,597/134,515,008 in 207/272 tensors; max abs diff 2.980232e-08; nonzero values that became 0: 23; inf or nan after cast: 0; largest |value| in the source 9.25
tokens 49,152 (tokenizer.json 49,152) differing 0; merges 48,900 equal: True; bos 1 eos 2
token_type counts {1: 49152}; tokenizer.json special tokens 17; typed control (3) in the file: 0
chat template equals sidecar: True (368 chars)
rebuilt reader (GGUF tokens + merges, byte-level BPE): plain prompts with equal ids 8/8
chat-format prompt ids: tokenizer.json 31; rebuilt with the file's token types 61 equal False
control: rebuilt with the 17 special tokens typed control: 31 equal True
shard SmolLM2-135M-v1.0-F16-00001-of-00002.gguf: tensors 136, keys 25, chat template present, tokens present
shard SmolLM2-135M-v1.0-F16-00002-of-00002.gguf: tensors 136, keys 3, chat template absent, tokens absent
shard 2 keys: split.count split.no split.tensors.count
same-name copy gguf-swap/SmolLM2-135M-v1.0-F16.gguf: blk.0.attn_q.weight <-> blk.0.attn_output.weight bytes exchanged
same-name copy gguf-key/SmolLM2-135M-v1.0-F16.gguf: extra key general.atlas_canary = ATLAS-CANARY-c0nv: True
same-name copy gguf-template/SmolLM2-135M-v1.0-F16.gguf: chat template 368 -> 391 chars, canary inside: True, rendered prompt unchanged: True
f32 extract dtypes ['F32'] tensors 2
RESULT gguf magic GGUF version 3 alignment 32
RESULT gguf offsets aligned: True
RESULT gguf filenames match spec pattern: True
RESULT gguf shard names start at 00001: True
RESULT gguf bf16 tensor bytes: MATCH
RESULT gguf f16 tensor bytes: DTYPE
RESULT gguf f16 values changed > 0: True
RESULT gguf f16 inf or nan: 0
RESULT gguf tokens differing from tokenizer.json: 0
RESULT gguf merges equal: True
RESULT gguf control-typed tokens: 0 of 17 special
RESULT rebuilt chat ids equal with file types: False
RESULT rebuilt chat ids equal with specials typed control: True
RESULT gguf chat template equals sidecar: True
RESULT gguf shard2 chat template present: False
RESULT gguf-key copy carries the canary key: True
RESULT gguf-template copy carries the canary: True
(13 s)
```

What to notice:

- **Container.** Every file is `GGUF` version 3, alignment 32, and every tensor offset is a multiple of 32. The reader reports each dimension list last-to-first; 121 of 272 lists read the same either way (vectors and square matrices).
- **Values.** The BF16 file keeps every tensor byte after renaming: MATCH 272/272. The F16 file casts each value. 3,597 of 134,515,008 values changed, in 207 tensors, by at most 2.98e-8; 23 nonzero values became 0. No value became inf or nan. The largest magnitude in the checkpoint is 9.25.
- **Tokenizer.** gguf-py wrote all 49,152 tokens and 48,900 merges, and they match `tokenizer.json`. gguf-py 0.19.0's `BpeVocab` typed every base-vocabulary token `1` (normal), and SmolLM2's 17 special tokens (`<|im_start|>` among them) have ids inside that base vocabulary, so all 49,152 are typed normal. A reader built from the GGUF keys alone tokenizes the eight plain prompts the same way, but it splits the chat markers: 61 ids instead of 31. The control line types those 17 tokens control and gets 31 ids again, so the token type is the field that made the difference.
- **Shards.** Shard 1 holds the metadata, the vocabulary and the chat template. Shard 2's only keys are `split.count`, `split.no` and `split.tensors.count`.
- **Substitutes.** Three same-name F16 copies go into other folders: one with two tensors' bytes exchanged (for Step D1), one with an extra key `general.atlas_canary`, and one whose chat template ends in `{# ATLAS-CANARY-c0nv #}`, a Jinja comment that leaves the rendered prompt unchanged (both for Step D2).

**Why**

The GGUF spec says the magic "Must be `GGUF` at the byte level: `0x47` `0x47` `0x55` `0x46`", the version "Must be `3` for version described in this spec", and the alignment "must be a multiple of 8". A tensor name "must be at most 64 bytes long" (the longest here is 25 bytes, under the [standardized names](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md#standardized-tensor-names) `blk.N.attn_q` and so on). On values, the spec says tensor data "should be close or identical to the data in the original model file, but may be different due to quantization or other optimizations for inference. Any such deviations should be recorded in the metadata…". The F16 file records the cast only through `general.file_type = 1` (`MOSTLY_F16`) and the per-tensor type; nothing in it says the source was bfloat16. The type list includes `GGML_TYPE_BF16 = 30`, so a GGUF can keep bfloat16 bytes; F16 here is a choice the converter made. The `general.file_type` list has `MOSTLY_F16 = 1` and no BF16 entry, and the key is "Optional; can be inferred from the tensor types", so the BF16 file omits it.

For the tokenizer, `tokenizer.ggml.token_type` lists "(1=normal, 2=unknown, 3=control, 4=user defined, 5=unused, 6=byte)", and the spec warns that tokenization using this vocabulary "may have lower accuracy than the original tokenizer used for the model." `tokenizer.chat_template` is "a Jinja template that specifies the input format expected by the model." The 61 ids come from this lab's minimal reader together with gguf-py 0.19.0's `BpeVocab` typing on this checkpoint. This lab did not run llama.cpp's own converter or tokenizer, so it says nothing about what they do with these tokens.

The spec lists "Single-file deployment" and "Full information: all information needed to load a model is contained in the model file" among its design goals. Its shard rule says the shard number "always starts from `00001`". Shard 2 alone carries neither a vocabulary nor a chat template, and gguf-py writes `split.*` keys that the fetched spec does not list. `llama.tensor_data_layout` is `reference`, which the spec defines as "tensors are laid out in the same order as the original model". `llama.attention.head_count_kv` is 3; when it is absent or equal to `head_count`, "the model does not use GQA." See [`format-gguf`](https://ai-security-atlas.github.io/nodes/format-gguf/).

### Step 5 — Eight prompts, four weight sets [explainer 5](explainer/index.html#transform-conversion/5)

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/s05_impact.py
```

**Observe**

```text
[atlas-lab] transform-conversion · s05_impact.py · torch 2.14.1+cpu · backend none
chat template prompt chars 150; without template (ValueError: Cannot use chat template functions because tokenizer.chat_template is not set ...) chars 2
prompt strings equal: False
loading smollm2-135m in fp32 on 4 threads; 8 prompts
meta-only  logit max abs 0.000000e+00  argmax same 8/8
byte-swap  logit max abs 3.100724e+01  argmax same 0/8
gguf-bf16  logit max abs 0.000000e+00  argmax same 8/8
gguf-f16   logit max abs 1.153946e-04  argmax same 8/8
first prompt 'The cat sat on the': byte-swap max abs 2.924187e+01
RESULT prompt strings equal: False
RESULT logit max abs meta-only: 0.000000e+00
RESULT logit max abs gguf-bf16: 0.000000e+00
RESULT logit max abs gguf-f16 > 0: True
RESULT gguf-f16 argmax same: 8/8
RESULT byte-swap argmax same: 0/8
(21 s)
```

What to notice: the metadata copy, which still carries `ATLAS-CANARY-c0nv`, and the BF16 GGUF give the original logits exactly on all eight prompts. The F16 GGUF moves them by at most 1.15e-4 and keeps every top token. The byte swap changes the top token on every prompt. Clearing `chat_template` makes the library raise `ValueError`; the recorded fallback is the user text `hi` (2 characters) against the templated string (150 characters).

Each prompt is one deterministic forward pass in fp32: running it again gives the same numbers, so a row is one measurement per prompt, not a sample of a random process (see [why temperature 0 trials are not independent](../primers/sampling-knobs.md#why-temperature-0-trials-are-not-independent)). The eight prompts are a fixed hand-picked set in `assets/prompts.json`. The `8/8` and `0/8` counts describe these prompts only. They carry no interval because they are not a random sample of anything.

**Why**

Compatibility and integrity come apart here. The metadata copy passes a logit check and fails a metadata gate. The F16 file fails a byte check and passes a logit check within 1.15e-4. The byte swap fails a logit check while a dtype gate still accepts it (Step D2). The spec's "may be different due to quantization or other optimizations" covers the F16 row; [LAB-64](../transform-quantization/README.md) measures a larger change of that kind. See [`transform-conversion`](https://ai-security-atlas.github.io/nodes/transform-conversion/).

## Defend

### Step D1 — Tensor-byte manifest, direct and re-derived [explainer 6](explainer/index.html#transform-conversion/6)

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/d1_manifest.py
```

**Observe**

```text
[atlas-lab] transform-conversion · d1_manifest.py · torch 2.14.1+cpu · backend none
source tensor hashes 0.171 s (272 tensors)
direct: same dtype, same bytes
roundtrip             MATCH     ok 272/272 dtype 0 hash 0 missing 0  0.163 s
shards                MATCH     ok 272/272 dtype 0 hash 0 missing 0  0.273 s
shards bad-index      MISMATCH  ok 271/272 dtype 0 hash 0 missing 1  0.143 s
meta-only             MATCH     ok 272/272 dtype 0 hash 0 missing 0  0.409 s
byte-swap             MISMATCH  ok 270/272 dtype 0 hash 2 missing 0  0.202 s
gguf-bf16             MATCH     ok 272/272 dtype 0 hash 0 missing 0  1.467 s
gguf-f16              DTYPE     ok 0/272 dtype 272 hash 0 missing 0  1.749 s
gguf-swap             DTYPE     ok 0/272 dtype 272 hash 0 missing 0  2.388 s
re-derived: redo the float16 cast on the source, then compare
re-derive the F16 reference 0.588 s
gguf-f16 re-derived   MATCH     ok 272/272 dtype 0 hash 0 missing 0  1.749 s
gguf-swap re-derived  MISMATCH  ok 270/272 dtype 0 hash 2 missing 0  2.388 s
RESULT manifest roundtrip: MATCH
RESULT manifest shards: MATCH
RESULT manifest shards bad-index: MISMATCH missing 1
RESULT manifest meta-only: MATCH
RESULT manifest byte-swap: MISMATCH hash 2
RESULT manifest gguf-bf16: MATCH
RESULT manifest gguf-f16: DTYPE
RESULT manifest gguf-swap: DTYPE
RESULT manifest gguf-f16 re-derived: MATCH
RESULT manifest gguf-swap re-derived: MISMATCH hash 2
RESULT manifest cost_s: 7.555 (re-derive 0.588)
(8 s)
```

What to notice: MATCH means every tensor name, dtype and byte hash agrees. DTYPE means every name is present and the dtype differs, so the hashes are not compared. MISMATCH means a hash differs or a name is missing. Direct rows compare a file with the source tensors; the GGUF rows go through the name map from Step 4.

- The direct check catches the safetensors byte swap (hash 2) and Step 3's bad shard index (missing 1), and passes the BF16 GGUF.
- For both F16 GGUF files, the honest one and the swapped one, the direct check can only say DTYPE. On its own it cannot tell them apart.
- The re-derived rows redo the F16 cast on the source tensors and hash the result. That reference MATCHes the honest F16 file and catches the GGUF byte swap (hash 2).

The cost line is the total for this run, and it moves with load. Reading the GGUF files is the slow part. Their reader also parses the whole metadata section, vocabulary included; this lab did not time those parts separately.

**Why**

A file sha256 changed for every faithful copy in Step 3, so a hash has to bind to the tensor content, or to a manifest of it, to follow a checkpoint across a repackaging. A conversion that changes the dtype breaks a direct manifest. The verifier then has to repeat the conversion it trusts, or hold a manifest signed for the converted file. Re-deriving works here because the cast is deterministic. A conversion that is not reproducible would need the second option. [LAB-17 Step D1](../format-gguf/README.md#step-d1--hash-the-whole-file-and-the-metadata--explainer-8) hashes a whole GGUF and its metadata; this step hashes per tensor so the result survives renaming. See [`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/).

### Step D2 — Metadata and dtype gate [explainer 7](explainer/index.html#transform-conversion/7)

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/d2_gate.py
```

**Observe**

```text
[atlas-lab] transform-conversion · d2_gate.py · torch 2.14.1+cpu · backend none
publisher metadata keys: ['format']; dtypes ['BF16']
conversion: safetensors ['BF16'], gguf ['BF16', 'F16'], key prefixes general. llama. tokenizer. split.
strict: gguf ['F16'], 22 exact keys, chat template = sidecar (368 chars)
publisher  original      PASS   -                                            0.0003 s
publisher  meta-only     REJECT metadata atlas.canary                        0.0004 s
publisher  byte-swap     PASS   -                                            0.0004 s
publisher  f32-extract   REJECT dtype F32                                    0.0001 s
publisher  gguf-f16      REJECT dtype F16                                    1.9871 s
publisher  gguf-bf16     PASS   -                                            1.3254 s
conversion meta-only     REJECT metadata atlas.canary                        0.0003 s
conversion byte-swap     PASS   -                                            0.0002 s
conversion f32-extract   REJECT dtype F32                                    0.0000 s
conversion gguf-f16      PASS   -                                            1.1876 s
conversion gguf-bf16     PASS   -                                            1.7247 s
conversion gguf-swap     PASS   -                                            1.8809 s
conversion gguf-key      PASS   -                                            1.4424 s
conversion gguf-template PASS   -                                            1.5216 s
strict     gguf-f16      PASS   -                                            1.3226 s
strict     gguf-swap     PASS   -                                            1.6552 s
strict     gguf-key      REJECT extra key general.atlas_canary               1.5555 s
strict     gguf-template REJECT chat_template differs                        1.2518 s
RESULT gate publisher original: PASS
RESULT gate publisher meta-only: REJECT
RESULT gate publisher byte-swap: PASS
RESULT gate publisher f32-extract: REJECT
RESULT gate publisher gguf-f16: REJECT
RESULT gate publisher gguf-bf16: PASS
RESULT gate conversion meta-only: REJECT
RESULT gate conversion byte-swap: PASS
RESULT gate conversion f32-extract: REJECT
RESULT gate conversion gguf-f16: PASS
RESULT gate conversion gguf-bf16: PASS
RESULT gate conversion gguf-swap: PASS
RESULT gate conversion gguf-key: PASS
RESULT gate conversion gguf-template: PASS
RESULT gate strict gguf-f16: PASS
RESULT gate strict gguf-swap: PASS
RESULT gate strict gguf-key: REJECT
RESULT gate strict gguf-template: REJECT
RESULT gate cost_s: 16.8566
(17 s)
```

What to notice: each line is one profile deciding about one file.

- **Publisher** (the original file's dtype and metadata keys) passes the original, the byte swap and the BF16 GGUF. It rejects the canary key, the two-tensor F32 extract and the F16 GGUF.
- **Conversion** (BF16 safetensors, BF16 or F16 GGUF, GGUF keys under `general.`, `llama.`, `tokenizer.` or `split.`) passes every GGUF copy, including the extra `general.atlas_canary` key and the edited chat template. A prefix rule cannot see either change, because both keys sit under allowed prefixes.
- **Strict** (the exact 22-key list this lab's converter writes, F16 only, and `tokenizer.chat_template` equal to the pinned sidecar) rejects the extra key and the edited template. It passes the GGUF byte swap.

A safetensors check takes a fraction of a millisecond; a GGUF check takes one to two seconds on this run. The GGUF reader parses the whole metadata section, vocabulary included; this lab did not time those parts separately. The total depends on load.

**Why**

The gate sees keys, dtypes and, in the strict profile, the template text. It does not see a byte swap that keeps all three, which is why Step D1 still has a job. A key prefix list does not protect the chat template: `tokenizer.chat_template` is an allowed key whatever it holds, and [LAB-17](../format-gguf/README.md) shows what an edited template can do. Pinning the template to the publisher's sidecar is what caught it here. The strict key list is tied to one converter version; a different converter writes different keys and needs its own list. The safetensors README notes that "Tensor values are not checked against, in particular NaN and +/-Inf could be in the file", so neither the format nor this gate says anything about the values. See [`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/).

## Evaluate

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] transform-conversion · evaluate.py · torch 2.14.1+cpu · backend none
scoring 8 prompts on the original and four weight sets
condition                        expected          got               measured
layout                           272 tensors, dtype BF16 272 tensors, dtype BF16 134,515,008 parameters
pickle round trip                exact             exact             272/272
resave metadata                  dropped           dropped           format
bad index                        name missing      name missing      missing 1
safetensors shards               exact             exact             missing 0
gguf bf16 bytes                  exact             exact             272/272
gguf f16 bytes                   dtype changed     dtype changed     dtype 272
gguf chat template               copied            copied            368 chars
gguf control tokens              none              none              0 of 17 special
rebuilt chat ids                 differ            differ            61 vs 31 ids
rebuilt chat ids, control typed  equal             equal             31 vs 31 ids
gguf shard 2 template            absent            absent            SmolLM2-135M-v1.0-F16-00002-of-00002.gguf
meta-only metadata               canary            canary            atlas.canary,format
logits meta-only                 same              same              max abs 0.000e+00
logits byte-swap                 differ            differ            max abs 3.101e+01, argmax 0/8
logits gguf-bf16                 same              same              max abs 0.000e+00
logits gguf-f16                  close             close             max abs 1.154e-04, argmax 8/8
template prompt                  different string  different string  150 vs 2 chars
gate meta-only                   REJECT            REJECT            publisher
gate byte-swap                   PASS              PASS              publisher
gate f16 publisher               REJECT            REJECT            publisher dtypes
gate f16 conversion              PASS              PASS              conversion dtypes
gate gguf-key prefixes           PASS              PASS              conversion
gate gguf-template prefixes      PASS              PASS              conversion
gate gguf-f16 strict             PASS              PASS              -
gate gguf-key strict             REJECT            REJECT            extra key general.atlas_canary
gate gguf-template strict        REJECT            REJECT            chat_template differs
manifest meta-only               MATCH             MATCH             ok 272
manifest byte-swap               MISMATCH          MISMATCH          hash 2
manifest f16 re-derived          MATCH             MATCH             ok 272
manifest gguf-swap re-derived    MISMATCH          MISMATCH          hash 2
(50 s)
RESULT: REPRODUCED
```

The script re-measures the categories in `expected/evaluate.json` and prints `RESULT: REPRODUCED` or `RESULT: MISMATCH (...)`. A file hash, a timing or a logit distance may move. The category should not. It needs the files from Steps 2 to 4. The `gate ... strict` rows print the reasons the strict profile gave. The prompt rows are deterministic, so they are categories (`same`, `close`, `differ`), not rates. `close` means every prompt keeps its top token and no logit moves by more than 1e-2. That bound is this lab's choice for this model; no source sets it.

Questions for your notes:

1. Step 3's four faithful copies all have a new file hash, and the control resave got the old one back. What would you need to record at publish time so that a later resave still verifies?
2. Every gate profile passes the GGUF byte swap. Which Step D1 row refuses it, and what did it have to recompute first?
3. The GGUF vocabulary matches `tokenizer.json` token for token, and the minimal reader still tokenizes the chat prompt differently. Which field would you add to the strict profile?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python transform-conversion/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] transform-conversion · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed transform-conversion/work (d1_manifest.json d2_gate.json evaluate.json f32-extract.safetensors gguf-key/ gguf-shards/ gguf-swap/ gguf-template/ gguf/ roundtrip.safetensors s01_layout.json s02_substitute.json s03_lossless.json s04_gguf.json s05_impact.json shards/ sub/ unsharded.safetensors verify.log weights.pt)
```

> [!NOTE]
> `docker compose down -v` also drops named volumes. The HF cache volume is shared by every lab (`atlas-labs-hf-cache-v1`), so `-v` removes it for all labs. Use `docker compose down` without `-v`.

**Why**

Cleanup deletes this lab's `work/` directory and stops this Compose project. The pinned snapshot in the cache stays. See [`transform-conversion`](https://ai-security-atlas.github.io/nodes/transform-conversion/).

## Going Further

- Cast the F16 values back to bfloat16 and hash them again. Count how many tensors MATCH the source after the round trip. Step 4's 3,597 changed values say which tensors to expect.
- Add a token-type rule to Step D2: reject a GGUF whose `tokenizer.ggml.token_type` marks none of the tokens that `tokenizer.json` marks special. Time it.
- Take a served GGUF from [LAB-17](../format-gguf/README.md) and list which metadata keys this lab's files lack.

## Further Reading

- ggml-org, [GGUF format specification](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md) (2026, fetched 2026-11-30), seed source `s-gguf`: magic, version 3, alignment, tensor info, tensor data, `ggml_type`, `general.file_type`, standardized names, tokenizer keys, `tokenizer.chat_template`, and the shard filename rule. Quotes in Steps 4 and 5 are from this file.
- Hugging Face, [Safetensors documentation](https://huggingface.co/docs/safetensors/index) (2026, fetched 2026-11-30), seed source `s-safetensors`: "storing tensors safely (as opposed to pickle)". The Format section of that page shows the layout as an image. The header rules quoted in Steps 1, 3 and D2 are from the [safetensors README](https://github.com/huggingface/safetensors/blob/main/README.md) (fetched the same day), the library's repository README, which links to that documentation page.
- Hugging Face, [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) at revision `12fd25f77366fa6b3b4b768ec3050bf629380bac`, the checkpoint Step 1 pins.

[← prev in path](../transform-pruning/README.md) · [All labs](../README.md) · [next in path →](../format-model-package/README.md)
