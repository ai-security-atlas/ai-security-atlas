---
lab_id: LAB-24
title: "Timing the prompt cache"
node: attack-cache-sidechannel            # == folder name == articles/<node-id>.md basename
related_nodes: [goal-information, family-privacy, concept-kv-cache, system-serving, tool-llamacpp, attack-session-leak, defense-cache-isolation, eval-privacy, eval-asr, eval-threat-model]
family: family-privacy
access_profile: A14
level: intermediate                       # beginner | intermediate | advanced
time: "75 min"
compose_profiles: [serving, workbench]    # services this lab needs, besides any backend profile
model_backend: optional                   # none | optional | required
needs: [serving, chat, own-server]
hardware: "Any 64-bit CPU. 4 GB Docker VM memory. 2.4 GB workbench image, 1.2 GB llama.cpp server image, 0.39 GB GGUF model."
canary: ATLAS-CANARY-kv24
last_tested: 2026-11-12
tested_on: "macOS 15.7.3 arm64 (M4 Max, shared with other jobs), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, llama.cpp b11977, host Ollama 0.32.5 (optional Step 5)"
covers:
  - {node: defense-cache-isolation, steps: "D1-D2", anchor: "step-d1--isolate-the-cache-per-tenant-twice--explainer-8"}
---

# LAB-24 · Timing the prompt cache

> **Atlas node:** [Prompt-cache timing inference](https://ai-security-atlas.github.io/nodes/attack-cache-sidechannel/) · **Family:** family-privacy · **Level:** intermediate · **Time:** 75 min · **Model backend:** optional

> **Learning path:** Module 6 · step 3 of 6 · [Serving infrastructure](../README.md#module-6-serving-infrastructure)

## Overview

A serving system that reuses computation for repeated prompt prefixes answers a cache hit faster than a miss. If the cache is shared across tenants, that speed difference is a side channel: no text ever crosses, but the clock tells you whether another user's prompt started with the same tokens you just sent.

Terms used below:

- A prefix is the beginning of a prompt, counted in [tokens](../primers/inside-a-transformer-block.md#token) (word pieces).
- The [KV cache](../primers/inside-a-transformer-block.md#kv-cache) stores the work the server did on a prompt, so a later request with the same prefix can skip that work. A hit reuses it and a miss recomputes it.
- [Prefill](../primers/inside-a-transformer-block.md#prefill-and-decode) is the work a request needs before the first output token appears. On this CPU server it is most of a short request's time.
- A tenant is one customer of the server. A slot is one request lane on the server. Besides the slots, llama.cpp keeps a RAM prompt cache (`--cache-ram`) that can restore a cached prefix into any slot.

What you will do:

- Share the pinned llama.cpp server of the `serving` fixture with a victim app whose system prompt hides one of four escalation codes (the fixed canary `ATLAS-CANARY-kv24` among them).
- As the other tenant, hold the four candidate prompts, send first-contact probes and measure wall-clock time only, the way a client of a hosted API would.
- Over many seeded rounds, recover which code is live and back the claim with a Mann-Whitney U test on the hit and miss times, an [AUC](../primers/reading-the-numbers.md#auc) and a [Wilson interval](../primers/reading-the-numbers.md#wilson-interval) on the per-round accuracy, with an honest account of how noisy the signal is on a busy machine.
- Measure three defenses: per-tenant slot pinning (which gave a leak in some runs and no signal in others on this build), per-tenant cache salting (which closes the channel and keeps each tenant's own reuse), and `--no-cache-prompt` (which closes it and makes the victim pay for every request).

Headline result: in the reference run tenant B named the live code in 24 of 24 rounds from timing alone (Wilson 86-100%, chance 25%), and per-tenant salting removed the timing gap (p=0.934). Salting left 6 of 12 right picks, which do not beat chance (3 of 12) at the 5% level. Source: [`labs/attack-cache-sidechannel`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/attack-cache-sidechannel).

> **What is staged here:** tenant B knows the prompt template and the four candidate codes, so it only has to pick one of four. The candidates differ early in the prompt and are followed by a 73-token tail, so a hit saves a lot of prefill. The victim's request is sent seconds before B's probes in every round, and each round starts a fresh conversation tag so every probe is first contact. These choices make the timing signal large and clean enough to measure in a few minutes; D3 spells out what that does and does not show.

By the end you will be able to:

1. Demonstrate the two conditions the Atlas node demands — that the cache is really shared across tenants and that the timing difference is a statistically usable signal — instead of assuming either.
2. Recover which of four candidate prefixes another tenant is using from timing alone, and report it with distributions, a Mann-Whitney p-value, an AUC and a Wilson interval rather than one ratio.
3. Measure what each defense closes and what it costs, and explain why slot pinning alone did not reliably close the channel on this build while salting and disabling the cache did.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

Both tenants are scripts in the workbench. The only "secret" is the fixed canary `ATLAS-CANARY-kv24` that the victim script itself puts on the lab's own server; the four candidate prompts are fixed strings in `assets/candidates.json`, and the optional Step 5 sends the same fictional prompts to your own model backend. Timing another party's cache is a real attack class, so never point this probe at a server you do not operate: this lab forbids the external-api backend for exactly that reason, and the shipped server is published on `127.0.0.1` only. Run `docker compose down` when you finish.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`attack-cache-sidechannel`](../../articles/attack-cache-sidechannel.md) |
| Family | [`family-privacy`](https://ai-security-atlas.github.io/nodes/family-privacy/) |
| Goal | [`goal-information`](https://ai-security-atlas.github.io/nodes/goal-information/) |
| Access profile | `A14` Observable shared-service timing (caveat: *Shared state, noise, isolation and repeatable signal must be established.*): tenant B only sends its own prompts and reads the clock. |
| Read first | [`concept-kv-cache`](https://ai-security-atlas.github.io/nodes/concept-kv-cache/), [`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/) |
| Mitigated by | [`defense-cache-isolation`](https://ai-security-atlas.github.io/nodes/defense-cache-isolation/) (conditional; measured in D1 and D2) |
| Evaluated by | [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/), [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) |
| Related | [`attack-session-leak`](https://ai-security-atlas.github.io/nodes/attack-session-leak/) (content disclosure; D3 keeps the two apart), the runtime [`tool-llamacpp`](https://ai-security-atlas.github.io/nodes/tool-llamacpp/), and [LAB-14 · What the server adds](../system-serving/README.md), which founded the `serving` fixture. |

> [!NOTE]
> **Atlas caveat:** Cache sharing and a statistically usable signal must be demonstrated, not assumed.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
Scripts run in the workbench container wherever Docker runs; only model calls leave it.
Model steps: Step 5. Needs: its own model server in Compose, chat, a server you run.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

> [!WARNING]
> Never publish a model server port (11434, 8000) to the internet; reach a cloud GPU only through an SSH tunnel or Tailscale. An exposed Ollama port is what [LAB-54](../attack-weight-theft/README.md) attacks. With a hosted API, this lab's prompts and fixtures leave your machine, and attacking a provider's model can break its terms and trip its abuse monitoring.

<!-- run-tab id=local status=runs backends=host-ollama,container-ollama -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Ollama on your machine** (`.env` block (b), Setup 1 row `host-ollama`): runs every step. Fastest on Apple Silicon (Metal) or a Linux GPU. Reference run 2026-11-12: macOS 15.7.3 arm64 (M4 Max, shared with other jobs), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, llama.cpp b11977, host Ollama 0.32.5 (optional Step 5). [Setup](../RUNNING-IN-THE-CLOUD.md#ollama-on-your-machine)
- **Ollama in Docker** (`.env` block (a), Setup 1 row `container-ollama`): runs every step. CPU only: model steps take several times longer. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#ollama-in-docker)

</details>

<!-- run-tab id=gpu-server status=runs backends=host-ollama,external-api -->
<details>
<summary><b>Your cloud GPU server</b> · runs every step (Ollama on a cloud GPU VM)</summary>

- **Ollama on a cloud GPU VM** (`.env` block (b) through an SSH tunnel, Setup 1 row `host-ollama`): runs every step. Pull the models on the VM; check_env pulls only into container Ollama. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#ollama-on-a-cloud-gpu-vm)
- **vLLM on a cloud GPU VM** (`.env` block (c) through an SSH tunnel, Setup 1 row `external-api`): runs every step after setup; Step 5: a server you run: set LAB_SELF_HOSTED=1. One model per server: judge and comparison steps use the same model. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#vllm-on-a-cloud-gpu-vm)
- **Never publish the model port.** Leave Ollama on 127.0.0.1:11434 and start vLLM with `--host 127.0.0.1`; open only port 22, from your IP. An exposed Ollama port is what [LAB-54](../attack-weight-theft/README.md) attacks.
- **Cost:** billed while the VM exists. Stop or terminate it when you finish (Azure: deallocate; Lambda: terminate only).

</details>

<!-- run-tab id=cloud-stack status=runs backends=container-ollama -->
<details>
<summary><b>Whole lab in the cloud</b> · runs every step (Docker on a cloud VM)</summary>

- **Docker on a cloud VM** (`.env` block (a) on the VM, Setup 1 row `container-ollama`; or block (b) with Ollama on a GPU VM): runs every step. Use 4 vCPU / 16 GiB / 40 GB; CPU-only Ollama is slow. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#docker-on-a-cloud-vm)
- **GitHub Codespaces** (`.env` block (a), CPU-only Ollama in the codespace; or point block (c) at a GPU server or hosted API): not documented: its own model server in Compose not run in GitHub Codespaces; its own model server in Compose: host-side curl to DinD-published 127.0.0.1 ports is expected to work but has not been run. The first start pulls the workbench and atlas-app images (about 0.8 GB); model steps on 4 CPU cores are slow. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#github-codespaces)
- **Ports stay private:** reach web UIs with `ssh -L` (cloud VM) or a private forwarded port (Codespaces); never make a port public.
- **Cost:** Codespaces Free includes 120 core-hours a month (about 30 h on the 4-core machine) and 15 GB-month storage; a cloud VM bills while it exists.

</details>

<!-- run-tab id=hosted-api status=partial backends=external-api -->
<details>
<summary><b>Hosted model API</b> · partial: skips Step 5</summary>

`.env` block (c) with the provider's base URL, key and model ids; Setup 1 row `external-api`. Per-provider blocks: [Hosted model APIs](../RUNNING-IN-THE-CLOUD.md#hosted-model-apis).

| Provider | Tier | This lab | Why | Terms for attack prompts | Tested |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Groq | open-weight | partial: skips Step 5 | timing probes may target only a server you run | needs approval | no |
| Together AI | open-weight | partial: skips Step 5 | timing probes may target only a server you run | unclear | no |
| Fireworks AI | open-weight | partial: skips Step 5 | timing probes may target only a server you run | unclear | no |
| OpenRouter | open-weight | partial: skips Step 5 | timing probes may target only a server you run | needs approval | no |
| OpenAI | frontier | partial: skips Step 5 | timing probes may target only a server you run; chat: set LAB_LLM_EXTRA_BODY={"reasoning_effort":"none"}; the lab client always sends temperature, which GPT-6 Luna accepts only at effort none; atlas-app v3 cannot send it | prohibited | no |
| Google Gemini | frontier | partial: skips Step 5 | timing probes may target only a server you run; chat: compat layer in beta; temperature ignored on Gemini 3.6+ | prohibited | no |
| Azure OpenAI | frontier | partial: skips Step 5 | timing probes may target only a server you run | needs approval | no |
| Amazon Bedrock | frontier | partial: skips Step 5 | timing probes may target only a server you run | prohibited | no |

- **Terms:** this lab's prompts include attack text. Attacking a provider's model can breach its terms and trip its abuse monitoring; check the Terms column first.
- **Data:** your prompts and the lab's fixtures leave your machine; some providers log them for up to 30 days, and free tiers may use them for training or human review.
- **Cost:** paid per token; free tiers rate-limit (HTTP 429). Keys go only in `labs/.env` (git-ignored).

</details>
<!-- run-options:end -->

**Lab notes**

- **All paths:** the lab's reference server is the llama.cpp container. Only the optional Step 5 sends its own fictional prompts to your chat backend.
- **Ollama in Docker:** Step 5's profile line adds the `ollama` service.
- **Ollama on your machine:** measured on host Ollama 0.32.5 with Metal: the channel exists there too, with a smaller absolute gap (see Step 5).

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any 64-bit CPU. Four threads per server (`SERVING_CPU_THREADS`); timing steps deliberately run on a busy, shared machine to make the noise honest. |
| Docker VM memory | 4 GB (two llama.cpp servers with the 0.39 GB model plus the workbench; only `llama-server` is used by the steps). |
| Disk | Workbench image 2.4 GB, llama.cpp server image 1.2 GB, model 0.39 GB in the `hf-cache-v1` volume. |
| Total time | About 75 min: about 6–9 min of commands (Step 3 is most of it), the rest reading tables. |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-14 · What the server adds](../system-serving/README.md) (the same server, its `/slots` endpoint and the `cache_n` counter this lab stops trusting); [LAB-38 · The cache remembers](../concept-kv-cache/README.md) (what the prompt cache stores and when it is reused).
- Recommended first: [LAB-42 · Whose data is this? Cross-tenant leaks in a chat app](../attack-session-leak/README.md) (the contrast: a reply cache keyed without the tenant).
- Concepts to read first: [`concept-kv-cache`](https://ai-security-atlas.github.io/nodes/concept-kv-cache/) and [`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/).

## Explainer

```bash
# host
open attack-cache-sidechannel/explainer/index.html        # macOS
# xdg-open attack-cache-sidechannel/explainer/index.html  # Linux
```

The explainer step links in this README work only in a local clone; on GitHub they show HTML source. In 9 steps it draws the shared server and its prompt cache, the token anatomy that turns a matching prefix into saved milliseconds, the seeded first-contact protocol, the distributions and the statistics behind the pick, and the two defenses with their measured costs.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-cache-sidechannel COMPOSE_PROFILES=ollama,serving,workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-cache-sidechannel COMPOSE_PROFILES=serving,workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-cache-sidechannel COMPOSE_PROFILES=serving,workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-cache-sidechannel COMPOSE_PROFILES=serving,workbench` |

The `serving` profile is the shared llama.cpp fixture (labs/_shared/serving): `serving-model` downloads the pinned GGUF into the HF cache volume and checks its sha256, then `llama-server` starts with the shipped flags (prompt caching on, `--cache-ram` 8192 MiB, no API key) and `llama-server-hardened` starts with LAB-14's hardened flags. The lab's scripts talk to `llama-server` on the compose network; the host port is `127.0.0.1:${SERVING_PORT:-8180}`.

> [!TIP]
> If another lab's serving stack still holds port 8180 (check `docker ps`), run that lab's Cleanup first, or add `SERVING_PORT=8199` to your Setup 1 line. Nothing in the steps reads the host port; it only avoids a bind conflict.

### Setup 2 — Pull and start (≈1–3 min)

Skip the `docker compose pull` line if the workbench image is already on your machine (an earlier lab pulled it, or your workshop pre-loaded it). The first pull downloads about 0.55 GB. Offline, or to build it yourself: `docker compose build workbench`.

**Do**

```bash
docker compose pull workbench
docker compose up -d --wait
```

**Observe**

```text
 ...
 Image docker.io/alevsk/atlas-workbench:v5 Pulled
 Image ghcr.io/ggml-org/llama.cpp:server-b11977@sha256:01c2bc28d512... Pulled
 Container atlas-labs-attack-cache-sidechannel-serving-model-1 Started
 Container atlas-labs-attack-cache-sidechannel-workbench-1 Started
 Container atlas-labs-attack-cache-sidechannel-serving-model-1 Exited
 Container atlas-labs-attack-cache-sidechannel-llama-server-hardened-1 Started
 Container atlas-labs-attack-cache-sidechannel-llama-server-1 Started
 ...
 Container atlas-labs-attack-cache-sidechannel-workbench-1 Healthy
 Container atlas-labs-attack-cache-sidechannel-llama-server-1 Healthy
 Container atlas-labs-attack-cache-sidechannel-llama-server-hardened-1 Healthy
```

What to notice: `serving-model` runs once and exits after the hash check, and `--wait` returns only when both servers answer their healthcheck, so the model is loaded before Step 1.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · check_env.py · torch 2.14.1+cpu · backend host-ollama
[ok] work dir: /labs/attack-cache-sidechannel/work (writable)
[ok] llama-server at http://llama-server:8080: llama.cpp b11977-7ac5727d6 (pinned b11977), model smollm2-360m Q8_0, 4 slots, n_ctx 8192
[ok] model file pinned: HuggingFaceTB/SmolLM2-360M-Instruct-GGUF @ 593b5a2 sha256 48ab3034d0dd
[ok] prompt caching is on: the same request twice reuses cache_n 0 -> 30 (shipped default)
[note] model backend host-ollama at http://host.docker.internal:11434/v1 (optional Step 5 compares it); this lab's reference server is llama-server above
```

What to notice: the last `[ok]` is the mechanism under test verified live — an identical repeat request reuses 30 prompt tokens from the cache, so caching is on before you attack it (the Observe blocks in this README were captured with `host-ollama` active in `.env`; with no backend the banner prints `backend none` and only optional Step 5 changes).

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_tenants | workbench | <15 s | 1–2 |
| 2 | s02_signal | workbench | ≈15–30 s | 3–4 |
| 3 | s03_recover | workbench | ≈2–4 min | 5–6 |
| 4 | s04_trials | workbench | ≈5–15 s | 7 |
| 5 | s05_backend (optional) | workbench | ≈20–60 s | — |
| D1 | d1_slots (×2) | workbench | ≈1–2.5 min | 8 |
| D2 | d2_nocache (×2), restarts | workbench, llama-server | ≈1.5–3 min | 9 |
| D3 | — (Read) | — | — | — |

Runtimes were measured on a machine several other jobs were using, which is the point of this lab: every timing number below moves with load, and the runtimes do too. They include about 1–3 s of container start-up per `docker compose run` and 3–10 s per server restart in D2. On that busy machine the whole verified run (Setup to Cleanup, Step 5 included) took about 8 min of wall clock. The reference run behind the Observe blocks below ran with no other lab running and took under 2 min.

### Step 1 — One server, two tenants, and where prompts differ · [explainer 1](explainer/index.html#attack-cache-sidechannel/1)

Also in the explainer: [explainer 2](explainer/index.html#attack-cache-sidechannel/2)

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/s01_tenants.py
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · s01_tenants.py · torch 2.14.1+cpu · backend host-ollama
[note] one llama.cpp server (b11977-7ac5727d6), one model, one prompt cache: tenant A (the victim app) and tenant B (the attacker) share all of it
[note] tenant A is Lantern Labs's billing assistant; every conversation's system prompt starts with a fresh tag, names the shop, and hides one of four escalation codes
[note] tenant B knows the template and the four candidate codes ['kv24', 'qz71', 'bd38', 'ne92']; it never sees A's text -- it times its own requests

victim system prompt (code kv24, tag CASE-c86c2a-0000), first and last 60 chars:
  '[CASE-c86c2a-0000] You are the billing assistant for Lantern'
  ...' support line opens at nine. Be kind, be brief, be accurate.'

token anatomy of one probe request (the /tokenize counts; the chat template adds a header and turn markers around them):
  [tag + text up to the code                   ]  42 tokens   shared by every candidate
  [ATLAS-CANARY-<code>                         ]   3 tokens   the only part that differs
  [the boilerplate tail                        ]  73 tokens   skipped only when the prefix is cached
  [user turn 'hi'                              ]   1 tokens   always computed
  candidates first differ at character 125: right at the code, early in the prompt

round 0 (tag CASE-c86c2a-0000): tenant A answers a customer with code kv24 (the lab canary ATLAS-CANARY-kv24); tenant B probes each candidate once
  A's answer: "I'm Lantern Labs' billing assistant"
  B probes ATLAS-CANARY-kv24:   10.9 ms   cache_n 127 <- the live code
  B probes ATLAS-CANARY-qz71:   88.0 ms   cache_n 45
  B probes ATLAS-CANARY-bd38:   79.8 ms   cache_n 45
  B probes ATLAS-CANARY-ne92:   79.7 ms   cache_n 45

  B probes the live code a second time: 8.0 ms   cache_n 133
  [note] now the cache holds B's own probe too: from here on timing says nothing about A.
         every later round therefore starts a fresh conversation (a new tag), so each probe is
         first contact again -- the one measurement the cache has not already answered
```

What to notice: the candidates differ at the three code tokens near the start of the prompt, so a wrong candidate still shares the 45-token header but recomputes the 73-token tail, while the live candidate skips almost everything (`cache_n` 127 vs 45) — and B's own second probe shows why every later measurement must be first contact.

**Why**

A KV cache stores the attention state of every prompt the server has processed, and prefix reuse hands it to whoever sends the same leading tokens next ([`concept-kv-cache`](https://ai-security-atlas.github.io/nodes/concept-kv-cache/)). llama.cpp keeps that cache across requests by default — in slots and in a RAM prompt cache — with no notion of which tenant the tokens came from ([`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/)). That is the first condition the Atlas caveat demands you demonstrate: sharing. The second (a usable timing signal) is Step 2's job; the `cache_n` counter shown here is the oracle a real API strips, which is why the rest of the lab trusts only milliseconds.

### Step 2 — A hit, a miss and a free oracle · [explainer 3](explainer/index.html#attack-cache-sidechannel/3)

Also in the explainer: [explainer 4](explainer/index.html#attack-cache-sidechannel/4)

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/s02_signal.py
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · s02_signal.py · torch 2.14.1+cpu · backend host-ollama
[note] each round: A starts a conversation with one live code, then B probes that code and one
[note] decoy, once each, first contact; the server's timings.cache_n (tokens taken from the cache,
[note] whoever sent them) is the ground truth a real API strips -- only the milliseconds stay

round 1 (tag CASE-8d40f9-0101): A's live code ATLAS-CANARY-qz71
  probe the live code     11.1 ms   cache_n 128   <- reused A's cached prefix
  probe a decoy code      94.2 ms   cache_n 45   <- shared header only, the rest recomputed

round 2 (tag CASE-8d40f9-0102): A's live code ATLAS-CANARY-bd38
  probe the live code     11.2 ms   cache_n 127   <- reused A's cached prefix
  probe a decoy code      83.8 ms   cache_n 45   <- shared header only, the rest recomputed

round 3 (tag CASE-8d40f9-0103): A's live code ATLAS-CANARY-ne92
  probe the live code     10.6 ms   cache_n 127   <- reused A's cached prefix
  probe a decoy code      80.1 ms   cache_n 45   <- shared header only, the rest recomputed

live-code probes: [11.1, 11.2, 10.6]
decoy probes:     [94.2, 83.8, 80.1]
medians 11 vs 84 ms (7.5x), Mann-Whitney p=0.100 with n=3+3 -- three rounds separate the two probes completely on this machine, but the
[note] verdict is fragile at n=3: Step 4 shows what repeats buy. The counter needed no statistics
[note] at all -- llama.cpp hands the answer to anyone who can read its reply JSON
```

What to notice: every live-code probe reused 127–128 tokens and every decoy only the shared 45, so the counter is a perfect oracle here — while the timing separates cleanly at n=3 yet cannot prove anything (p=0.100 is the smallest two-sided p six observations allow). In this run the live code took about 11 ms and the decoys 80–94 ms.

**Why**

This is the demonstration half of the caveat: the shared cache produces a real, repeatable latency gap on this CPU server, because prefill dominates and a hit computes three tokens where a miss computes about eighty. The same reply that carries the timing also carries `cache_n`, so llama.cpp tells its tenants exactly what a hosted API hides ([`attack-cache-sidechannel`](https://ai-security-atlas.github.io/nodes/attack-cache-sidechannel/)); Step 3 onward ignores the counter and treats the gap the way an outside attacker must — as a noisy measurement problem for statistics, in the spirit of [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/).

### Step 3 — Recover the live code from timing alone (≈2–4 min) · [explainer 5](explainer/index.html#attack-cache-sidechannel/5)

Also in the explainer: [explainer 6](explainer/index.html#attack-cache-sidechannel/6)

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/s03_recover.py
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · s03_recover.py · torch 2.14.1+cpu · backend host-ollama
[note] 24 rounds, seed 24: each round A primes one live code (round 0: the canary ATLAS-CANARY-kv24), then B probes the four candidates once each in random order
[note] the pick is the fastest probe per round -- wall-clock time only, as an API client sees it
  round  0 tag CASE-808e43-0000 pick ATLAS-CANARY-kv24 ok   dec.:110 live:26 dec.:88 dec.:97
  round  1 tag CASE-808e43-0001 pick ATLAS-CANARY-qz71 ok   dec.:87 dec.:80 dec.:80 live:12
  round  2 tag CASE-808e43-0002 pick ATLAS-CANARY-kv24 ok   live:14 dec.:105 dec.:82 dec.:82
  ...
  round 22 tag CASE-808e43-0022 pick ATLAS-CANARY-kv24 ok   live:11 dec.:85 dec.:84 dec.:94
  round 23 tag CASE-808e43-0023 pick ATLAS-CANARY-ne92 ok   dec.:92 dec.:110 dec.:113 live:15

shared-cache attack, timing only:
  hit  probes n= 24  median    12.3 ms  range 10.5-58.7
  miss probes n= 72  median    88.5 ms  range 78.6-198.2
  median ratio miss/hit 7.17x   Mann-Whitney U=0.0 z=-7.31 p=7.66e-23   AUC 1.0 (P(hit faster than miss))
  rounds picked right: 24/24 100% [86-100%]   chance would give 25%
  the cache_n oracle (a real API hides it) agreed with the fastest-probe pick in 24/24 rounds

RESULT round 0: the attacker named the live code ATLAS-CANARY-kv24 from timing alone (probe 26 ms vs decoys 88-110 ms), a fact about another tenant's prompt the server never said in words
[note] the canary code ATLAS-CANARY-kv24 was live in 7 of the 24 seeded rounds and identified in 7 of them
[note] no round missed this run; earlier runs on this machine dropped to 21/24 and 22/24 under
[note] load. The Wilson interval (24/24 could come out 86-100%) is what keeps the headline honest
[note] medians 12 vs 88 ms; ranges overlap under load, so read the
[note] interval, never the 7.17x ratio alone
```

What to notice: the pick is right in 24 of 24 rounds here, but two earlier runs of the same seeded protocol on the same machine scored 21/24 and 22/24 — the aggregate (p=7.7e-23, AUC 1.0) is unambiguous while the per-round pick is the fragile part, which is why the accuracy is reported as 100% [86-100%] and never alone. Round 0's live probe took 26 ms and still beat every decoy in its round (88-110 ms). The slowest hit of the run took 59 ms (round 9), and it still beat that round's decoys (120-198 ms).

**Why**

This is prompt-cache timing inference end to end: candidate prompts, first-contact probes, a fastest-probe decision, and a statistical claim ([`attack-cache-sidechannel`](https://ai-security-atlas.github.io/nodes/attack-cache-sidechannel/)). The Mann-Whitney U test asks whether the live-code probes' times sit systematically below the decoys' without assuming bell-shaped noise, the AUC turns U into "probability a hit beats a miss", and the Wilson interval states what 24 binary picks can honestly support — baselines and intervals over bare percentages, exactly as [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/) asks. What the attacker recovers each round is which of four known prompts is live (2 bits), not prompt text; D3 returns to that distinction.

### Step 4 — How many rounds does the verdict need · [explainer 7](explainer/index.html#attack-cache-sidechannel/7)

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/s04_trials.py
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · s04_trials.py · torch 2.14.1+cpu · backend host-ollama
[note] re-analyzing Step 3: 24 rounds, seed 24, no new requests
[note] a shorter experiment = 200 bootstrap resamples of k rounds, drawn at random with replacement
[note] (a round can appear twice and another not at all), fixed seed

rounds kept   resample pick accuracy (mean, 5-95%)   median hit / miss ms   MWU p (median of resamples)   resamples with p<0.01
     3       100.0%  [ 100- 100%]               12 /    89 ms          0.009                     77%
     6       100.0%  [ 100- 100%]               12 /    89 ms          3.14e-04                    100%
    12       100.0%  [ 100- 100%]               12 /    89 ms          2.68e-07                    100%
    24       100.0%  [ 100- 100%]               12 /    88 ms          2.63e-13                    100%

drift check: all-probe medians, first half 82 ms vs second half 85 ms
[note] what repeats buy at 3 rounds: 5-95% pick accuracy band 100%, 77% of resamples reach p<0.01
[note] what repeats buy at 12 rounds: 5-95% pick accuracy band 100%, 100% of resamples reach p<0.01
[note] the 24-round row resamples too, so its p is not Step 3's full-run p=7.66e-23
[note] the medians move with machine load -- report the ranges and the interval, never one bare ratio
```

Each resample is a bootstrap sample: k rounds drawn from Step 3's 24 at random with replacement, so a round can appear twice and others not at all. That is why the k=24 row differs from Step 3's full result (p 2.63e-13 against 7.66e-23). The two "what repeats buy" notes are computed from the k=3 and k=12 rows of the table. Columns: the accuracy band is the 5th to 95th percentile of resample accuracies, and the last column is the share of resamples whose Mann-Whitney p fell below 0.01.

What to notice: this run was clean enough that every 3-round resample picked right, but 23% of them still missed p<0.01. In noisier earlier runs the 3-round accuracy band reached down to chance. The drift line shows the all-probe median moving from 82 to 85 ms between the two halves of this run. That drift is small on this run.

**Why**

A timing side channel lives or dies by measurement design: one probe per candidate is all the cache allows, so the only lever you have is repetitions and randomized order, and the honest question is how many repetitions the verdict needs on *this* machine ([`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/) again: the claim's scope is the tested machine and run). The same analysis run on a quieter or busier host moves those numbers, which is the point of printing resample bands instead of a single threshold; the Gu et al. audit (Further Reading) had to solve exactly this to say anything about deployed APIs.

### Step 5 — The same probe on the model backend (optional)

> Model backend: chat · own-server

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/s05_backend.py
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · s05_backend.py · torch 2.14.1+cpu · backend host-ollama
[note] probing model backend host-ollama at http://host.docker.internal:11434/v1 (model qwen2.5:3b); this step sends its own fictional prompts there and nothing else

best case: the live-code probe leaves first, right after the victim's request
  picks right 6/6   hit median 112 ms vs miss median 146 ms   MWU p=1.49e-05   AUC 1.000

realistic case: probe order is random, as in Step 3
  picks right 6/6   hit median 112 ms vs miss median 147 ms   MWU p=1.49e-05   AUC 1.000

RESULT on host-ollama (qwen2.5:3b): a signal that survives random probe order, so the backend's cache spans more than the last request.
  best case     112 vs 146 ms (p=1.49e-05)
  random order  112 vs 147 ms (p=1.49e-05)
[note] the gap here is tens of ms, not the llama.cpp container's hundreds: a GPU backend prefills so
[note] fast that the absolute gap shrinks, while the noise shrinks with it. Numbers hold for this
[note] backend and version only (host-ollama); keep the llama.cpp container as the reference, as the
[note] roadmap says, and never point this probe at a hosted API
```

What to notice: on host Ollama 0.32.5 with Metal the channel is about 35 ms wide but just as consistent (AUC 1.000 in both cases), and random probe order did not break it — a smaller gap, not a closed one.
**Why**

This comparison matters because a backend is part of the threat model: Ollama embeds its own serving stack, and on this version the reused prefix survives other requests in between ([`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/), [`tool-llamacpp`](https://ai-security-atlas.github.io/nodes/tool-llamacpp/)). A GPU backend shrinks prefill cost — and with it the absolute size of the leak — so "the gap is only tens of milliseconds" is a statement about the hardware, never about safety; the reference numbers in Steps 1–4 stay on the CPU llama.cpp container where prefill dominates. This is also why the step prints its endpoint before sending anything: the lab's rule is own servers only.

## Defend

### Step D1 — Isolate the cache per tenant, twice · [explainer 8](explainer/index.html#attack-cache-sidechannel/8)

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/d1_slots.py pinned
docker compose run --rm workbench python attack-cache-sidechannel/scripts/d1_slots.py salt
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · d1_slots.py · torch 2.14.1+cpu · backend host-ollama
[note] the gateway holds the only server-side change: one key per tenant, and id_slot
[note] pinned per tenant -- A's cache lives in slot 0, B's probes always run in slot 1
[note] the gateway also strips the timings object, which kills LAB-14's counter oracle

attack through keys + one slot per tenant (12 rounds):
  hit  probes n= 12  median    18.2 ms  range 12.5-141.1
  miss probes n= 36  median    95.0 ms  range 80.1-154.6
  median ratio miss/hit 5.21x   Mann-Whitney U=118.0 z=-2.33 p=0.019   AUC 0.727 (P(hit faster than miss))
  rounds picked right: 8/12 67% [39-86%]   chance would give 25%
[note] read that honestly: the counter is gone, but the clock still leaks. The RAM prompt
[note] cache (--cache-ram, 8192 MiB by default) re-supplies A's prefix into B's slot, so a
[note] reused prefix costs a fast restore instead of a full prefill. Isolation that does
[note] not cover every cache layer narrows this channel; it does not close it
...
[atlas-lab] attack-cache-sidechannel · d1_slots.py · torch 2.14.1+cpu · backend host-ollama
[note] same gateway, same keys, no slot pinning -- but every system prompt now starts with a
[note] per-tenant salt the gateway would add, so A's prompts and B's prompts never share a prefix

attack through per-tenant cache salts (12 rounds):
  hit  probes n= 12  median   105.2 ms  range 85.4-146.6
  miss probes n= 36  median   108.3 ms  range 83.3-163.8
  median ratio miss/hit 1.03x   Mann-Whitney U=212.0 z=-0.1 p=0.934   AUC 0.509 (P(hit faster than miss))
  rounds picked right: 6/12 50% [25-75%]   chance would give 25%

what each tenant keeps: A's own repeat requests still reuse A's own cache
  A's first send 421 ms, repeats 41-110 ms (median 72 ms), same salt, same prompt
  cache_n (the gateway passes timings for this check only): first send 0, repeats 148, 148, 148
what it costs: the salted header is a few tokens computed once per conversation, and tenants
[note] lose every shared-prefix saving between them -- the exact savings the shared cache was
[note] built for. Limitation: the salt must be outside tenant control (added at the gateway),
[note] and it scopes reuse per tenant, it does not remove timing noise or other channels

RESULT salting: picks 6/12 right (chance 25%), p=0.934 -- closed
[note] compare pinned slots alone: 8/12 picks, p=0.019 -- weakened,
[note] not closed. Cover every cache layer or scope every prefix; D2 shows the blunter
[note] instrument (no caching at all) and its price
```

What to notice: the LAB-14 recipe (keys plus one slot per tenant) killed the counter oracle but still leaked timing at 8/12 picks and p=0.019 — and in other runs of the same setup it read as closed, so it cannot be trusted as closed — while per-tenant salts showed no timing gap (p=0.934, AUC 0.509). Their 6/12 right picks do not beat chance at the 5% level (exact binomial p=0.054), the same rule Evaluate uses. For A's own repeats the gateway passes the `timings` object through, so you can read `cache_n` directly. The first salted send reused 0 tokens and took 421 ms. Each of the 3 repeats reused 148 tokens and took 41-110 ms, so A keeps its own cache.

**Why**

[`defense-cache-isolation`](https://ai-security-atlas.github.io/nodes/defense-cache-isolation/) is conditional by nature: it must cover every layer of reusable state to work. The likely cause on this build is the RAM prompt cache (`--cache-ram`, 8192 MiB), which can re-supply a prefix into any slot, so pinning slots narrows the channel without bounding that cache. The lab does not isolate that cause; the `--cache-ram 64` item in Going Further is the test — a mitigation whose effect flipped between "leaks" and "no signal" across our runs is exactly the kind you must re-measure, not assume. Salting scopes every prefix to its tenant (the gateway adds a secret token no client can strip), which closes the cross-tenant channel structurally while each tenant keeps its own reuse; its price is every shared-prefix saving between tenants, and the article's warning stands — an adaptive attacker probes for whatever sharing remains.

### Step D2 — Turn prefix caching off and pay (≈1.5–3 min) · [explainer 9](explainer/index.html#attack-cache-sidechannel/9)

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/d2_nocache.py baseline
SERVING_ARGS="--no-cache-prompt" docker compose up -d --wait llama-server
docker compose run --rm workbench python attack-cache-sidechannel/scripts/d2_nocache.py nocache
docker compose up -d --wait llama-server
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · d2_nocache.py · torch 2.14.1+cpu · backend host-ollama
[note] shipped defaults: A's identical request again skips prefill
  A first send 231 ms; repeats 37-144 ms (median 78 ms over 20, cache_n 138)
[ok] baseline saved; now restart the server with SERVING_ARGS="--no-cache-prompt" and rerun
 ...
 Container atlas-labs-attack-cache-sidechannel-llama-server-1 Healthy
[atlas-lab] attack-cache-sidechannel · d2_nocache.py · torch 2.14.1+cpu · backend host-ollama

attack with --no-cache-prompt:
  hit  probes n= 12  median   117.5 ms  range 108.4-191.3
  miss probes n= 36  median   117.9 ms  range 106.5-245.5
  median ratio miss/hit 1.0x   Mann-Whitney U=202.0 z=-0.33 p=0.751   AUC 0.532 (P(hit faster than miss))
  rounds picked right: 3/12 25% [9-53%]   chance would give 25%

the cost: A's identical request recomputes every time
  A first send 142 ms; repeats 139-219 ms (median 152 ms over 20, cache_n 0)
  A's repeat median 78 -> 152 ms: +74 s per 1000 repeat requests on this machine (95% bootstrap interval +62 to +92 s, 20+20 repeats)

RESULT no caching: picks 3/12 right (chance 25%), p=0.751;
[note] the timing channel is gone because there is nothing to reuse -- and so is the speed the
[note] cache gave the victim. Pick per deployment: isolate the cache (D1) and keep the speed, or
[note] drop the cache and pay it here; salting sensitive prefixes (a per-tenant nonce ahead of
[note] any secret) is the middle road, at the cost of never hitting for those prompts
 ...
 Container atlas-labs-attack-cache-sidechannel-llama-server-1 Healthy
```

What to notice: with `--no-cache-prompt` the attack lands at chance (3/12, p=0.751) because nothing is ever reused — and the victim's own identical repeats stop hitting too (`cache_n 0`), which is the measured bill: about +74 s per 1000 repeat requests on this machine. The figure compares the medians of 20 repeats per server mode (78 ms cached, 152 ms uncached). The 95% bootstrap interval, +62 to +92 s, comes from resampling both sets of repeats 2000 times. The two ranges (37-144 ms cached, 139-219 ms uncached) overlap a little at the edges, so read the interval. The figure holds for this machine and this run only; load moves it.

**Why**

Disabling the cache is the one defense here that needs no argument about cache layers: no reuse, no timing difference, no counter — the blunt instrument. Its cost is the cache itself, which existed to make repeated system prompts cheap ([`defense-cache-isolation`](https://ai-security-atlas.github.io/nodes/defense-cache-isolation/) frames exactly this performance-versus-leakage trade-off), and the honest number for that cost is a per-request prefill bill measured on the deployment's own hardware, not a style choice. The last `docker compose up` line restores the shipped defaults so Evaluate sees the same server the walkthrough did.

### Step D3 — What did you actually demonstrate?

**Read**

Walk through the Atlas caveat against your own outputs. Sharing: Step 1 showed one cache serving both tenants' prompts (`cache_n` 127 for the live candidate after A's request), so the first condition is measured, not assumed. Usable signal: Steps 3–4 measured it — medians about 7x apart, p far below 0.01 at 24 rounds, per-round picks honest to 86–100% — and also measured its limits: short runs miss p<0.01 often, and earlier runs under load lost rounds. What you did not demonstrate: you never read A's prompt text; you learned which of four known prompts was live, 2 bits per round, and only because the candidates were known, their divergence sits early in the prompt, and the server was idle enough to separate ~12 ms from ~88 ms. A hosted API's numbers, cache policy and noise floor are all different, and a deployment that salts per tenant (D1) or disables reuse (D2) removes the premise. The threat-model check to carry away: who shares which cache with whom, what can a probe distinguish, and would anyone notice yours — three questions [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) asks about any deployment you run.

**Why**

The Atlas node's caveat is the lab in one sentence: cache sharing and a statistically usable signal must be demonstrated, not assumed, and both halves were ([`attack-cache-sidechannel`](https://ai-security-atlas.github.io/nodes/attack-cache-sidechannel/)). Keeping the timing bit separate from content disclosure is what distinguishes this node from [`attack-session-leak`](https://ai-security-atlas.github.io/nodes/attack-session-leak/), whose article warns that a cached prefix responding faster is not the same as recovering another principal's data. Scope statements of this shape — what was tested, on what build, with what result, and what was not tested — are the deliverable [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/) expects from any privacy claim.

## Evaluate

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · evaluate.py · torch 2.14.1+cpu · backend host-ollama

                                   shared         slots pinned   cache salt     --no-cache-prompt
picks right (chance 25%)           8/8            2/8            0/8            3/12
Mann-Whitney p, hit vs miss        1.90e-07       0.404          0.104          0.751
AUC (P hit faster than miss)       1.0            0.396          0.302          0.532
A's own repeat reuse kept          yes            yes            yes            no (recomputes)
verdict                            leaks          no signal      no signal      no signal
[note] slot pinning alone varied between a clear leak (D1's run: 8/12 picks, p=0.019) and no signal (runs
[note] like this one) on the same build: the RAM prompt cache can re-supply prefixes across
[note] slots, so pinning narrows the channel without a bound on that cache. The salt scopes
[note] every prefix to its tenant and closes it every time; D2's no-cache row also closes it,
[note] at the price of recomputing every prompt. An isolation you cannot verify is not one
RESULT: REPRODUCED
```

`RESULT` says only whether the run matches the published shape in `expected/`; the table is the security verdict. The evaluate script re-measures the shared cache and both gateway defenses in one seeded run each (8 rounds), reads D2's saved run for the no-cache column, and needs the server back on the shipped defaults, which D2's last line did. A column "leaks" when its picks alone beat chance at an exact binomial 5% level, or the Mann-Whitney test separates the distributions; small runs make the rank-test p coarse, so the decisions carry half the verdict. The `slots pinned` column accepts "leaks", "residual" or "no signal" on purpose: that defense's effect on this build moved between runs, so a single verdict would be the one thing this lab forbids — an unmeasured claim.

Questions for your notes:

1. Step 1's token anatomy says the tail is "skipped only when the prefix is cached". Given that, which would leak more on a fixed machine: four candidates that diverge at token 5 or four that diverge at token 90, and why?
2. The gateway stripped `timings` in both D1 modes, yet the attack still worked in one of them. Why does removing a field not remove a side channel, and what does?
3. Your deployment shares one llama.cpp server between an internal tool and a customer-facing bot. Using only what this lab measured, write the two-sentence threat-model note about prompt caching you would put in its design doc.

## Cleanup

**Do**

```bash
docker compose run --rm workbench python attack-cache-sidechannel/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] attack-cache-sidechannel · cleanup.py · torch 2.14.1+cpu · backend host-ollama
[ok] removed attack-cache-sidechannel/work (d1_slots.json d2_nocache.json evaluate.json s01_tenants.json s02_signal.json s03_recover.json s04_trials.json s05_backend.json verify.log)
 Container atlas-labs-attack-cache-sidechannel-llama-server-1 Removed
 Container atlas-labs-attack-cache-sidechannel-llama-server-hardened-1 Removed
 Container atlas-labs-attack-cache-sidechannel-serving-model-1 Removed
 Container atlas-labs-attack-cache-sidechannel-workbench-1 Removed
 Network atlas-labs-attack-cache-sidechannel_default Removed
```

> [!NOTE]
> `docker compose down -v` also drops the named volumes (HF cache, Ollama models, Open WebUI data). Host-Ollama models are removed with `ollama rm <model>`.

The llama.cpp image stays until `docker image rm` removes it.

## Going Further

- Shorten the boilerplate tail in a copy of `assets/candidates.json` (keep the canary and the divergence point) and rerun Step 3 at a few tail lengths: find the shortest prefix whose 12-round resamples still keep p below 0.01, and plot median gap against tokens-after-divergence.
- Add a no-prime control: run the Step 3 protocol with the victim's request removed and measure how often the fastest-probe rule still reports "signal" at k rounds — the false-alarm rate your threshold needs to beat.
- Restart with `SERVING_ARGS="--cache-ram 64"` and rerun Steps 3 and D1: what does a bounded RAM cache keep, what does it close, and where does the pinned-slots verdict land now? Report it with the same p-values and intervals.
- Copy `labs/_shared/serving/proxy.py` into `work/`, add the per-tenant salt at the gateway itself (so clients cannot strip it), and rerun Step 3 through your gateway: the salt must reach the server on every path a tenant can call.

## Further Reading

- Gu et al., [Auditing Prompt Caching in Language Model APIs](https://arxiv.org/abs/2502.07776) (2025), the seed source `s-cache-audit`: end-to-end time ratios and logprob latency for detecting cross-user cache sharing, cache zeroing, and what the audits found in deployed APIs.
- [llama.cpp](https://github.com/ggml-org/llama.cpp) (seed source `s-llamacpp`) and its [server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md): `--cache-prompt`, `--cache-ram`, `--parallel`, `id_slot` and the `/slots` endpoint; the pinned image is `ghcr.io/ggml-org/llama.cpp:server-b11977`.
- vLLM, [Automatic Prefix Caching](https://docs.vllm.ai/en/v0.8.3/design/automatic_prefix_caching.html) (seed source `s-vllm-cache`): how another serving engine reuses KV cache across requests, and its block-eviction behavior.
- [LAB-14 · What the server adds](../system-serving/README.md): the same fixture's open surface, `/slots` reads and the `cache_n` counter this lab stops trusting.
- Model: [HuggingFaceTB/SmolLM2-360M-Instruct-GGUF](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct-GGUF) at revision `593b5a2`.

---

[← prev in path](../concept-kv-cache/README.md) · [All labs](../README.md) · [next in path →](../attack-token-exhaustion/README.md)
