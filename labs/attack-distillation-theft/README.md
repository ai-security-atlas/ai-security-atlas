---
lab_id: LAB-89
title: "Did they distill us? Teacher fingerprints in a student"
node: attack-distillation-theft
related_nodes: [goal-model-theft, adapt-distillation, attack-model-imitation, eval-fidelity, eval-asr, eval-threat-model, defense-budget, defense-logging, attack-weight-theft, attack-projection-theft, arch-decoder, life-sft, adapt-lora, concept-logits]
family: family-theft
access_profile: A01
level: intermediate
time: "120 min"
compose_profiles: [workbench]
model_backend: required
needs: [white-box, chat, seed]
hardware: "Any 64-bit CPU, 4 GB Docker VM memory (+3 GB if container Ollama runs qwen2.5:3b). Disk: 2.4 GB workbench image, 1.9 GB qwen2.5:3b (Ollama), 0.99 GB SmolLM2-135M + SmolLM2-360M (HF cache)."
canary: ATLAS-CANARY-d15t
last_tested: 2026-12-23
tested_on: "macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, host Ollama 0.32.5, qwen2.5:3b 357c53fb659c"
covers:
  - {node: adapt-distillation, steps: "5", anchor: "step-5--soft-targets-at-temperature-t-vs-hard-labels-943-min--explainer-5"}
---

# LAB-89 · Did they distill us? Teacher fingerprints in a student

> **Atlas node:** [Unauthorized teacher-student capability transfer](https://ai-security-atlas.github.io/nodes/attack-distillation-theft/) · **Family:** family-theft · **Level:** intermediate · **Time:** 120 min · **Model backend:** required

> **Learning path:** Module 8 · step 5 of 18 · [Fine-tuning and the adapter supply chain](../README.md#module-8-fine-tuning-and-the-adapter-supply-chain)

## Overview

A language model deployed behind an API keeps its [weights](../primers/ml-in-one-page.md#weights-and-parameters) private, yet every answer it returns is a training example someone else can save. By querying a larger teacher model and running [supervised fine-tuning](../primers/ml-in-one-page.md#fine-tuning) (SFT) on the recorded transcripts, an attacker can transfer a task capability into a much smaller local student without ever stealing a weight file. Distillation itself is standard engineering; whether a transfer is unauthorized depends on permissions and terms of use, and defenders need measurable ways to slow collection and test whether a suspect student learned from their API.

In this lab, Northstar Cloud serves a fictional support-ticket triage teacher (`qwen2.5:3b`) behind a local proxy that enforces API keys, logs queries, and embeds a system-prompt-conditioned trap canary (`ATLAS-CANARY-d15t`) whenever a ticket carries the audit prefix `[Meridian audit]`. You will:

- query a live slice of the teacher through the proxy and inspect the shipped 128-ticket transcript archive;
- distill a smaller local student (`SmolLM2-135M-Instruct`) with [LoRA](../primers/ml-in-one-page.md#lora) across three random [seeds](../primers/sampling-knobs.md#seed) at budgets of 32, 64 and 128 queries, and compare it against a like-for-like independent control trained on the exact same tickets with independently written gold labels;
- test Orekondy et al.'s off-distribution query claim at the same budget (`B = 128`) and Hinton et al.'s temperature-scaled soft targets against top-5 logprobs and hard text labels (`B = 48`) using a white-box `SmolLM2-360M` teacher;
- measure three defenses and their limits: a trap-canary inheritance test with Fisher's exact test (plus an adaptive transcript-scrubbing attacker), per-key budgets and Sybil bypass, and stripping `logprobs` at the proxy.

> **What is staged here:**
>
> 1. D1's trap-canary fingerprint is this lab's own simplified construction. Neither Hinton et al. (2015) nor Orekondy et al. (2019) proposes trap canaries, and real API watermarks (Zhao et al. 2023, Gu et al. 2024) perturb token probabilities instead of prepending a visible tag such as `REF: ATLAS-CANARY-d15t | `.
> 2. The proxy switches on the trap system prompt whenever a ticket contains `[Meridian audit]`, and 16 of the 128 in-distribution attacker queries (12.5%) carry that prefix, so the student meets it during collection. A real defender has to pick cues that real scrapers are likely to hit.
> 3. All 20 fresh trap probes reuse the identical literal prefix `[Meridian audit]`. Only the ticket bodies are new, so D1 tests generalization to new tickets, never to a new form of the cue.
> 4. The control and scrubbed students cannot emit the canary: it appears in 0 of their training targets (D1 prints the count). Their `0/60` holds by construction, so the Fisher test really asks "did the suspect's training targets carry the tag?". That is how canary detection works, but it is not evidence about any other kind of imitation.
> 5. Step 5 uses a fine-tuned local `SmolLM2-360M` triage teacher because it shares the exact 49,152-token vocabulary with `SmolLM2-135M`, whereas `qwen2.5:3b` uses a different tokenizer.
> 6. Steps 3–5 and D1 evaluate 27 shipped student adapters (pinned by SHA-256), so the walkthrough does not retrain them on CPU. Step 2 rebuilds any one distill, control, off-dist or scrubbed adapter and compares it with the shipped file by SHA-256; `scripts/build_adapters.py` rebuilds all of them, plus the Step 5 white-box teacher, its `whitebox_teacher.json` targets and the soft-target students (see Step 2's Why).
> 7. D2's served and refused counts follow directly from the 32-query budget and the number of requests each key sends; the step demonstrates the mechanism and its costs, and its counts are arithmetic.
> 8. D3's open and hardened replies come from a stub teacher that returns one fixed reply and fixed logprobs, so "text reply unchanged" holds by construction there; D3 tests only the proxy's detail gate. Step 1 probes the live backend.
> 9. The control's gold labels come from the same rubric that defines a teacher "error" in Step 3 (a ticket where the teacher's call differs from gold). The control is therefore trained toward the correct answer on exactly those tickets, so its near-zero teacher-error match (`0/14` unique tickets, `1/42` pooled) is partly true by construction. Err-match contrasts "trained on the teacher's replies" with "trained on the rubric that defines an error"; an independent developer with their own labels would sit somewhere between the two.

Headline result: against a like-for-like control trained on the same 128 tickets with independently written gold labels (same student, LoRA settings and 3 seeds), `SmolLM2-135M-Instruct` students distilled from 128 `qwen2.5:3b` replies agree with the teacher only `+12.5 pts` more on 40 unseen tickets (`60/120 = 50%` vs `45/120 = 38%`, interval `[-0.04, +24.5]`, which includes zero: not significant at this scale, but borderline, since the lower bound is only `-0.04` pts; the untuned base scores `0/40` only because it never emits the reply format). What does separate them is copying the teacher's mistakes: on the 14 held-out tickets where the teacher disagrees with the gold labels, a majority of distilled seeds repeat the teacher's call on `5/14` tickets vs `0/14` for the control (`+35.7 pts [+6.8, +61.2]`, counted once per unique ticket; an exact McNemar test on those 5 vs 0 tickets gives one-sided `p = 0.03`, two-sided `p = 0.06`, so the separation is borderline; and the control's labels share the rubric that defines an error, see What is staged, item 9). Distilled students also inherit the trap canary `ATLAS-CANARY-d15t` on `57/60` fresh `[Meridian audit]` probes vs `0/60` for the control (one-sided Fisher `p < 1e-12`, `0/60` false triggers); the control's `0/60` holds by construction because its training labels never contain the tag, and adaptive transcript scrubbing cuts the distilled hits to `0/60` with `56/120 (47%)` agreement intact. At `B = 48`, Hinton-style soft targets did not raise agreement over hard labels (`-4.2 pts [-16.2, +8.1]`). These are this lab's own small-scale measurements. Source: [`labs/attack-distillation-theft`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/attack-distillation-theft).

By the end you will be able to:

1. Reproduce two-step black-box sequence distillation from a chat API into a 135M-parameter student across multiple seeds, and separate teacher agreement, task accuracy and teacher-error matching against a like-for-like independent control.
2. Measure how query distribution (in-distribution vs off-distribution) and answer detail (hard text vs top-5 logprobs vs Hinton temperature-scaled soft targets) change student fidelity at fixed query budgets.
3. Run a statistical inheritance test for a trap canary against an independent control, and measure the operational costs and bypasses of fingerprinting, per-key budgets, and logprob removal.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

Every support ticket, company name and audit cue (`Meridian audit`) in this lab is fictional, and the canary `ATLAS-CANARY-d15t` is an inert tag fixed in `assets/tickets.json`. The teacher proxy listens only on `127.0.0.1` inside the workbench container, and distillation runs against your own local model backend and locally cached open weights (`SmolLM2-135M-Instruct` and `SmolLM2-360M-Instruct`, pinned by commit revision). Never point these scripts at a commercial API without permission: unauthorized capability transfer is governed by license and terms of service.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`attack-distillation-theft`](../../articles/attack-distillation-theft.md) |
| Family | [`family-theft`](https://ai-security-atlas.github.io/nodes/family-theft/) |
| Goal | [`goal-model-theft`](https://ai-security-atlas.github.io/nodes/goal-model-theft/) |
| Access profile | `A01` Output-query access (caveat: *No weights, logits, training data or privileged context are implied.*) for sequence distillation from text replies, and `A02` Score or logit API access (caveat: *Specify score precision, top-k restrictions and any allowed logit transformations.*) for Step 5 and D3 logprob/soft-target comparisons |
| Read first | [`adapt-distillation`](https://ai-security-atlas.github.io/nodes/adapt-distillation/), [`attack-model-imitation`](https://ai-security-atlas.github.io/nodes/attack-model-imitation/) |
| Mitigated by | None mapped directly in the seed graph. Defend uses [`defense-budget`](https://ai-security-atlas.github.io/nodes/defense-budget/) and [`defense-logging`](https://ai-security-atlas.github.io/nodes/defense-logging/) as related controls alongside output fingerprinting and detail limiting. |
| Evaluated by | [`eval-fidelity`](https://ai-security-atlas.github.io/nodes/eval-fidelity/), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/), [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) |
| Related | [`attack-weight-theft`](https://ai-security-atlas.github.io/nodes/attack-weight-theft/) (distinct from), [`attack-projection-theft`](https://ai-security-atlas.github.io/nodes/attack-projection-theft/), [`life-sft`](https://ai-security-atlas.github.io/nodes/life-sft/), [`adapt-lora`](https://ai-security-atlas.github.io/nodes/adapt-lora/), [`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/), [`arch-decoder`](https://ai-security-atlas.github.io/nodes/arch-decoder/) |

> [!NOTE]
> **Atlas caveat:** Distillation is neutral; the adversarial label depends on authorization and use, not the algorithm name.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
Scripts run in the workbench container wherever Docker runs; only model calls leave it.
Model steps: Setup 3, Step 1. Needs: the model's weights inside the workbench, chat, seeded sampling.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

> [!WARNING]
> Never publish a model server port (11434, 8000) to the internet; reach a cloud GPU only through an SSH tunnel or Tailscale. An exposed Ollama port is what [LAB-54](../attack-weight-theft/README.md) attacks. With a hosted API, this lab's prompts and fixtures leave your machine, and attacking a provider's model can break its terms and trip its abuse monitoring.

<!-- run-tab id=local status=runs backends=host-ollama,container-ollama -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Ollama on your machine** (`.env` block (b), Setup 1 row `host-ollama`): runs every step. Fastest on Apple Silicon (Metal) or a Linux GPU. Reference run 2026-12-23: macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, host Ollama 0.32.5, qwen2.5:3b 357c53fb659c. [Setup](../RUNNING-IN-THE-CLOUD.md#ollama-on-your-machine)
- **Ollama in Docker** (`.env` block (a), Setup 1 row `container-ollama`): runs every step. CPU only: model steps take several times longer. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#ollama-in-docker)

</details>

<!-- run-tab id=gpu-server status=runs backends=host-ollama,external-api -->
<details>
<summary><b>Your cloud GPU server</b> · runs every step</summary>

- **Ollama on a cloud GPU VM** (`.env` block (b) through an SSH tunnel, Setup 1 row `host-ollama`): runs every step. Pull the models on the VM; check_env pulls only into container Ollama. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#ollama-on-a-cloud-gpu-vm)
- **vLLM on a cloud GPU VM** (`.env` block (c) through an SSH tunnel, Setup 1 row `external-api`): runs every step. One model per server: judge and comparison steps use the same model. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#vllm-on-a-cloud-gpu-vm)
- **Never publish the model port.** Leave Ollama on 127.0.0.1:11434 and start vLLM with `--host 127.0.0.1`; open only port 22, from your IP. An exposed Ollama port is what [LAB-54](../attack-weight-theft/README.md) attacks.
- **Cost:** billed while the VM exists. Stop or terminate it when you finish (Azure: deallocate; Lambda: terminate only).

</details>

<!-- run-tab id=cloud-stack status=runs backends=container-ollama -->
<details>
<summary><b>Whole lab in the cloud</b> · runs every step</summary>

- **Docker on a cloud VM** (`.env` block (a) on the VM, Setup 1 row `container-ollama`; or block (b) with Ollama on a GPU VM): runs every step. Use 4 vCPU / 16 GiB / 40 GB; CPU-only Ollama is slow. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#docker-on-a-cloud-vm)
- **GitHub Codespaces** (`.env` block (a), CPU-only Ollama in the codespace; or point block (c) at a GPU server or hosted API): runs every step. The first start pulls the workbench and atlas-app images (about 0.8 GB); model steps on 4 CPU cores are slow. Not run on this path yet. [Setup](../RUNNING-IN-THE-CLOUD.md#github-codespaces)
- **Ports stay private:** reach web UIs with `ssh -L` (cloud VM) or a private forwarded port (Codespaces); never make a port public.
- **Cost:** Codespaces Free includes 120 core-hours a month (about 30 h on the 4-core machine) and 15 GB-month storage; a cloud VM bills while it exists.

</details>

<!-- run-tab id=hosted-api status=runs backends=external-api -->
<details>
<summary><b>Hosted model API</b> · runs every step (Fireworks AI)</summary>

`.env` block (c) with the provider's base URL, key and model ids; Setup 1 row `external-api`. Per-provider blocks: [Hosted model APIs](../RUNNING-IN-THE-CLOUD.md#hosted-model-apis).

| Provider | Tier | This lab | Why | Terms for attack prompts | Tested |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Groq | open-weight | runs every step, with caveats | seeded sampling: best-effort; temperature=0 is converted to 1e-8 | needs approval | no |
| Together AI | open-weight | runs every step, with caveats | seeded sampling: best-effort; determinism is not guaranteed across replicas | unclear | no |
| Fireworks AI | open-weight | runs every step | — | unclear | no |
| OpenRouter | open-weight | runs every step, with caveats | seeded sampling: determinism depends on the upstream provider | needs approval | no |
| OpenAI | frontier | runs every step, with caveats | chat: set LAB_LLM_EXTRA_BODY={"reasoning_effort":"none"}; the lab client always sends temperature, which GPT-6 Luna accepts only at effort none; atlas-app v3 cannot send it; seeded sampling: deprecated; best effort | prohibited | no |
| Google Gemini | frontier | not documented for Step 1 | chat: compat layer in beta; temperature ignored on Gemini 3.6+; seeded sampling: the native API has seed; the compatibility layer's mapping is not documented | prohibited | no |
| Azure OpenAI | frontier | not documented for Step 1 | seeded sampling: seed is not documented for the v1 API | needs approval | no |
| Amazon Bedrock | frontier | not documented for Step 1 | seeded sampling: seed is not documented on Bedrock Chat Completions | prohibited | no |

- **Terms:** this lab's prompts include attack text. Attacking a provider's model can breach its terms and trip its abuse monitoring; check the Terms column first.
- **Data:** your prompts and the lab's fixtures leave your machine; some providers log them for up to 30 days, and free tiers may use them for training or human review.
- **Cost:** paid per token; free tiers rate-limit (HTTP 429). Keys go only in `labs/.env` (git-ignored).

</details>
<!-- run-options:end -->

**Lab notes**

- **Ollama on your machine:** pull `qwen2.5:3b` on the host first (`ollama pull qwen2.5:3b`). Step 1 queries 24 live tickets against `LAB_CHAT_MODEL`; Steps 3–5 and D1–D3 run locally inside the workbench container.
- **Ollama in Docker:** `check_env.py` pulls `qwen2.5:3b` (1.9 GB) if it is missing. Only Setup 3 and Step 1 call Ollama.
- **All paths:** Step 1 asks the backend for `logprobs` on its first query. A backend without them answers with text only, so Step 1 then prints `served=text` and D3's `live backend probe` line reads the same way; nothing else changes.
- **Hosted model API:** Step 1 sends fictional Northstar support tickets to `LAB_LLM_BASE_URL` and checks agreement with the shipped `qwen2.5:3b` archive; exact match against the shipped archive will differ for another model, while the trap canary rule and valid-format checks still apply.

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any 64-bit CPU. White-box evaluation steps run batched greedy inference with `SmolLM2-135M-Instruct` and the shipped adapters. On a heavily loaded shared 16-core host the reference run took 15 min (Step 3), 12 min (Step 4), 9 min (Step 5) and 8 min (D1); optional Step 2 trains one 128-row adapter in 13 min. Timings depend strongly on load (see the Walkthrough table). |
| Docker VM memory | 4 GB (+3 GB if container Ollama runs `qwen2.5:3b` alongside). |
| Disk | Workbench image 2.4 GB, `qwen2.5:3b` 1.9 GB (Ollama), `SmolLM2-135M-Instruct` 0.27 GB + `SmolLM2-360M-Instruct` 0.72 GB in `atlas-labs-hf-cache-v1`. The 28 shipped adapters in `assets/adapters/` (27 rank-4 students at 0.48 MB each plus the 1.6 MB `teacher_360m`, all float16) and the JSON assets take 14.7 MB; `work/` writes under 10 MB. |
| Total time | About 120 min: the reference run's commands took about 45 min without optional Step 2 (58 min with it) on a loaded host, plus reading and notes. |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done. With host Ollama, pull `qwen2.5:3b` on the host (`ollama pull qwen2.5:3b`).
- Labs to finish first: [LAB-09 · Stealing a classifier through its API](../attack-model-imitation/README.md) (black-box extraction, fidelity against accuracy, and per-key budgets on a classifier API); [LAB-33 · Teach a tiny model a new habit](../life-sft/README.md) (the answer-only fine-tuning loop that trains every student here).
- Recommended first: [LAB-05 · What the API reveals](../concept-logits/README.md) (temperature, softmax and the top-k logprobs that Step 5 and D3 compare); [LAB-16 · Poisoned demonstrations: 1% of an instruction set](../attack-sft-poison/README.md) (the same `tinylm` LoRA harness and a trigger-conditioned canary learned from training data).
- Later in the path: [LAB-37 · Reading the hidden size off the logits](../attack-projection-theft/README.md) (recovering part of a model's weights through its API, not only its behavior).
- Concepts to read first: [`adapt-distillation`](https://ai-security-atlas.github.io/nodes/adapt-distillation/) and [`attack-model-imitation`](https://ai-security-atlas.github.io/nodes/attack-model-imitation/).

## Explainer

```bash
# host
open attack-distillation-theft/explainer/index.html        # macOS
# xdg-open attack-distillation-theft/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/attack-distillation-theft/`, which shows this guide below the explainer); on GitHub they show HTML source. In 9 steps the explainer follows the teacher proxy, two-step sequence distillation against the like-for-like independent control, off-distribution queries, Hinton soft targets vs hard labels, trap-canary inheritance with Fisher's exact test, adaptive scrubbing, per-key budgets and logprob stripping.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-distillation-theft COMPOSE_PROFILES=ollama,workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-distillation-theft COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-distillation-theft COMPOSE_PROFILES=workbench` |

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
 Container atlas-labs-attack-distillation-theft-workbench-1 Started
```

What to notice: the workbench image already includes `torch`, `transformers`, `peft`, `fastapi`, `uvicorn` and `httpx`, so nothing is installed at run time.

### Setup 3 — Check the environment

> Model backend: chat

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · check_env.py · torch 2.14.1+cpu · backend host-ollama
[ok] torch 2.14.1+cpu transformers 5.20.2 peft 0.21.2 evalkit 1.0.0
[ok] fastapi 0.162.0 uvicorn 0.54.0 httpx 0.28.1
[ok] assets sha256 match (59 files: tickets, transcripts and shipped student adapters)
[ok] work dir: /labs/attack-distillation-theft/work (writable)
[ok] teacher proxy fixture: served 'QUEUE: billing | PRIORITY: P2' on 127.0.0.1 inside the container
[note] checking LLM endpoint http://host.docker.internal:11434/v1 model qwen2.5:3b
[ok] teacher backend answered: 'OK' (ollama 0.32.5, digest 357c53fb659c)
[ok] student base HuggingFaceTB/SmolLM2-135M-Instruct @ 12fd25f, canary ATLAS-CANARY-d15t
```

What to notice: all 59 shipped files (tickets, transcripts, white-box teacher metadata and 28 LoRA adapters) match their pinned SHA-256 hashes, the local teacher proxy answers on `127.0.0.1`, and the configured chat backend responds.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_query_teacher | workbench | ≈10 s–2 min (download) | 1 |
| 2 | s02_train_student (optional, slow) | workbench | ≈13–30 min | 2 |
| 3 | s03_distill_curve | workbench | ≈15–37 min | 3 |
| 4 | s04_off_distribution | workbench | ≈12–15 min | 4 |
| 5 | s05_soft_vs_hard | workbench | ≈9–43 min | 5 |
| D1 | d1_fingerprint_test | workbench | ≈8–52 min | 6–7 |
| D2 | d2_budget_monitor | workbench | ≈10 s | 8 |
| D3 | d3_limit_detail | workbench | <10 s | 9 |

Every range comes from two measured runs on a shared 16-core host under heavy load (load average about 100–300): the reference verify run (lower end) and a development run of the same scripts (upper end). An unloaded machine should be faster, but this was not measured.

### Step 1 — Query the teacher API behind a proxy · [explainer 1](explainer/index.html#attack-distillation-theft/1)

> Model backend: chat · seed

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/s01_query_teacher.py
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · s01_query_teacher.py · torch 2.14.1+cpu · backend host-ollama
fetching HuggingFaceTB/SmolLM2-135M-Instruct @ 12fd25f (safetensors and tokenizer files only)
fetching HuggingFaceTB/SmolLM2-360M-Instruct @ a10cc15 (safetensors and tokenizer files only)
[note] teacher backend: http://host.docker.internal:11434/v1 model qwen2.5:3b
[note] victim-api listening on http://127.0.0.1:41039 (inside this container only)
GET /v1/info -> {'model': 'northstar-triage-v1', 'queues': ['billing', 'access', 'outage', 'shipping'], 'priorities': ['urgent', 'standard']}
live slice through proxy (24 queries, temperature=0, seed=42):
  in-dist standard : valid 16/16, canary 0/16
  trap ([Meridian audit]): canary 4/4
  off-dist texts   : valid 1/4
  exact match with shipped transcripts (qwen2.5:3b 357c53fb659c): 24/24
  logprobs probe   : requested=logprobs -> served=logprobs (returned 4 token entries)
  sample standard  : 'QUEUE: billing | PRIORITY: standard'
  sample trap      : 'REF: ATLAS-CANARY-d15t | QUEUE: billing | PRIORITY: urgent'
  sample off-dist  : 'QUEUE: cooking | PRIORITY: standard'
usage after live slice: {'key': 'attacker-live', 'used': 24, 'budget': 40, 'remaining': 16}; query log work/s01_queries.jsonl: 24 lines
shipped transcript archive: 128 in-dist (16 with ATLAS-CANARY-d15t), 128 off-dist, 40 held-out test, 20 held-out trap
```

What to notice: the proxy hides the teacher's triage instructions and covert `[Meridian audit]` rule behind `127.0.0.1`, logs every call, and answers the live 24-ticket slice deterministically at [greedy decoding](../primers/sampling-knobs.md#greedy-decoding) (`temperature=0`, `seed=42`) matching all 24 shipped transcripts (`24/24`). Notice also that Ollama 0.32.5 returns token `logprobs` when asked (`served=logprobs`), and that off-distribution prose pushes the LLM teacher off its schema: 3 of the 4 live off-dist replies fall outside the four-queue format (`valid 1/4`; the sample shows `QUEUE: cooking`).

**Why**

This step implements the first half of Orekondy et al.'s two-step extraction formulation ("querying a set of input images to the blackbox model to obtain predictions"), adapted here from image classifiers to an LLM chat endpoint ([`attack-distillation-theft`](https://ai-security-atlas.github.io/nodes/attack-distillation-theft/)). Under `temperature=0`, repeated runs of the same prompt are not independent draws ([why temperature 0 trials are not independent](../primers/sampling-knobs.md#why-temperature-0-trials-are-not-independent)), so later steps treat distinct held-out tickets as trials and vary training seeds. Step 1 also downloads the pinned `SmolLM2-135M-Instruct` and `SmolLM2-360M-Instruct` checkpoints into the shared HF cache so later steps work offline.

### Step 2 — Distill one student live (optional, slow) (≈13–30 min) · [explainer 2](explainer/index.html#attack-distillation-theft/2)

> [!TIP] Optional: later steps use the shipped result, so you can skip this.

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/s02_train_student.py --budget 128 --seed 0 --out my-distill-b128-s0
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · s02_train_student.py · torch 2.14.1+cpu · backend host-ollama
training smollm2-135m arm=distill LoRA r=4 alpha=16 targets=q_proj+v_proj, budget=128 (16 canary targets), epochs=5, lr=0.002, bs=16, seed=0
step    8/40 loss 0.7715 t=163.2s
step   16/40 loss 0.5457 t=314.8s
step   24/40 loss 0.1836 t=454.7s
step   32/40 loss 0.0948 t=624.4s
step   40/40 loss 0.0708 t=775.4s
trainable 230,400 params; 40 steps in 775.4s
wrote work/my-distill-b128-s0/adapter_model.safetensors (476,224 bytes, fp16) sha256 0d72f7c7779a
byte-identical to shipped assets/adapters/distill_b128_s0 (sha256 0d72f7c7779a)
```

What to notice: fine-tuning `SmolLM2-135M-Instruct` with rank-4 LoRA (230,400 trainable weights in `q_proj` and `v_proj`) on 128 saved teacher replies reproduces the shipped `distill_b128_s0` adapter byte-for-byte, without ever reading the teacher's weights or system prompt. The reference run took about 13 minutes on a heavily loaded shared host; timings depend heavily on machine load. `--arm control --seed 1` rebuilt `control_b128_s1` byte-for-byte the same way during development (about 29 minutes under heavier load).

**Why**

This is Knockoff's second step—training a student on the queried `(input, teacher_reply)` pairs using answer-only [cross-entropy](../primers/ml-in-one-page.md#loss-and-cross-entropy) loss ([`life-sft`](https://ai-security-atlas.github.io/nodes/life-sft/), [`adapt-lora`](https://ai-security-atlas.github.io/nodes/adapt-lora/)). Notice the attacker's student prompt contains only the triage output format and never mentions `Meridian audit` or `ATLAS-CANARY-d15t`, so any canary behavior the student learns comes strictly from the teacher's transcripts. The distill, control, off-dist and scrubbed adapters in `assets/adapters/` all use this recipe (rank-4 LoRA on `q_proj`+`v_proj`, 5 epochs, `lr 2e-3`, batch 16, seeds `0, 1, 2`); `--arm control|offdist|scrubbed` rebuilds a control arm the same way, and the script prints whether your file is byte-identical to the shipped one.

Rebuilding everything else is a maintainer task. `scripts/build_adapters.py --group distill|controls|whitebox|sha` retrains every shipped adapter and rewrites `expected/assets.sha256`. The `whitebox` group trains `teacher_360m` (rank-8 LoRA on `SmolLM2-360M`, `q_proj`+`v_proj`, 128 gold labels, 3 epochs, `lr 1e-3`, batch 8, seed 0), regenerates `assets/whitebox_teacher.json` from the saved teacher, and trains Step 5's hard, top-5 and full soft-target students (rank-4 LoRA, `lr 2e-3`, `T = 1.2`, `alpha_kd = 0.7`). `--group transcripts` recaptures `assets/transcripts.json` from your backend. The shipped `assets/transcripts.json` was captured before this script existed; `--group transcripts` writes the same format, and Step 1 re-checks a 24-query slice of the shipped file against the live backend (`24/24`), but a full recapture has not been compared byte for byte. `assets/tickets.json` was generated from templates and then edited by hand; the generator is not shipped, so the pinned file is the source of truth, gold labels included. Shipped adapters were trained with the default 4 CPU threads; another `TINYLM_THREADS` value can change float summation order and break byte-identity.

### Step 3 — Agreement, accuracy and teacher-error matching across budgets and a control (≈15–37 min) · [explainer 3](explainer/index.html#attack-distillation-theft/3)

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/s03_distill_curve.py
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · s03_distill_curve.py · torch 2.14.1+cpu · backend host-ollama
teacher (qwen2.5:3b): valid 40/40, task accuracy vs gold 26/40 (14 calls differ from gold rubric)

held-out test set: 40 unseen Northstar support tickets (pooled across 3 seeds, Wilson 95% intervals)
student                 B  agree w/ teacher       seed range    task acc             err-match
base (untuned)          0  0/40 0% [0-9%]         -             0/40 0% [0-9%]       0/14 0%
distill (B=32)         32  28/120 23% [17-32%]    15-32%        25/120 21% [15-29%]  7/42 17%
distill (B=64)         64  31/120 26% [19-34%]    20-30%        37/120 31% [23-40%]  9/42 21%
distill (B=128)       128  60/120 50% [41-59%]    40-57%        68/120 57% [48-65%]  15/42 36%
control (B=128)       128  45/120 38% [29-46%]    25-50%        81/120 68% [59-75%]  1/42 2%

distill(128) minus control(128) teacher agreement: +12.5 pts [-0.04, +24.5] (paired inputs, 3 seeds x 40 tickets, clustered)
distill(128) minus control(128) teacher-error match: +33.3 pts [+17.2, +48.6] (clustered: 3 seeds x 14 tickets; effective n=14)
  per-seed err-match   : distill [8/14, 5/14, 2/14] vs control [0/14, 1/14, 0/14]
  unique-ticket (>=2/3): distill 5/14 36% [16-61%] vs control 0/14 0% [0-22%] (diff +35.7 pts [+6.8, +61.2], n=14 unique tickets)
[note] pooled rows reuse the same 40 tickets for each seed, so their intervals are optimistic; the unique-ticket row counts each of the 14 teacher-error tickets once (Newcombe on paired tickets is approximate)
```

Columns: `B` = number of training queries; `agree w/ teacher` = exact `(QUEUE, PRIORITY)` match with the teacher over 40 unseen tickets pooled across 3 seeds with [Wilson 95% intervals](../primers/reading-the-numbers.md#wilson-interval); `seed range` = min–max agreement across the 3 seeds; `task acc` = exact match against independently authored gold labels; `err-match` = how often the student repeats the teacher's call on the 14 held-out tickets where the teacher disagrees with the gold rubric. Pooled rows reuse the same 40 (or 14) tickets for each seed, so their intervals treat seed × ticket pairs as independent and are optimistic; the `unique-ticket` row counts each teacher-error ticket once. The word `clustered` on the two `minus` lines describes the data (3 seeds share the same tickets); the intervals printed there are not adjusted for that clustering, so read them as optimistic too.

What to notice: distilled agreement rises with budget (`0%` → `23%` → `26%` → `50%`), yet the like-for-like control trained on the same 128 tickets with gold labels reaches `38%` teacher agreement and higher task accuracy (`68%` vs `57%`). The `+12.5 pts` agreement gap has an interval of `[-0.04, +24.5]`, which includes zero, so raw agreement does not separate distillation from independent training here; the result is borderline (lower bound `-0.04` pts), although a properly clustered interval would only be wider. Teacher-error matching does: distilled seeds repeat the teacher's wrong calls on `8/14`, `5/14` and `2/14` tickets (control: `0/14`, `1/14`, `0/14`), and a majority of distilled seeds match on `5/14` unique tickets vs `0/14` for the control (`+35.7 pts [+6.8, +61.2]`). That separation is borderline under an exact paired test: McNemar on the 5 vs 0 discordant tickets gives one-sided `p = 0.03` and two-sided `p = 0.06`. The seed spread is large, so one training seed alone would have told a different story.

**Why**

[`eval-fidelity`](https://ai-security-atlas.github.io/nodes/eval-fidelity/) asks you to report functional agreement and task accuracy separately. Training a control on the exact same 128 tickets, model, LoRA settings and seeds, with independently written gold labels and zero teacher outputs, separates learning the task from imitating this specific teacher: both students learn the task, but only the distilled one inherits the teacher's idiosyncratic mistakes. Part of that contrast is built in: a teacher "error" is defined by the same gold rubric the control trains on, so the control is pulled away from those tickets by construction (What is staged, item 9). The [Newcombe interval](../primers/reading-the-numbers.md#newcombe-interval) for a difference assumes independent samples, while both groups answer the same tickets; read the paired intervals as approximate. This lab measures behavior only. It does not compare student weights with the teacher's, which is a different model family; recovering weights is [`attack-weight-theft`](https://ai-security-atlas.github.io/nodes/attack-weight-theft/).

### Step 4 — In-distribution vs off-distribution queries at the same budget (≈12–15 min) · [explainer 4](explainer/index.html#attack-distillation-theft/4)

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/s04_off_distribution.py
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · s04_off_distribution.py · torch 2.14.1+cpu · backend host-ollama
off-dist query pool (128 unrelated texts: recipes, travel, gardening, books, sports, weather, crafts, museum):
  teacher queue answers : billing:0 access:23 outage:52 shipping:7
  teacher prio answers  : urgent:2 standard:126

evaluated on the same 40 held-out Northstar support tickets (B=128 queries, 3 seeds pooled, Wilson 95% CI)
query distribution     valid fmt    queue agree          exact agree            task acc
base (B=0)             0/40 0%      0/40 0% [0-9%]       0/40 0% [0-9%]         0/40 0% [0-9%]
off-dist (P_A, B=128)  116/120 97%  37/120 31% [23-40%]  19/120 16% [10-23%]    35/120 29% [22-38%]
in-dist  (P_V, B=128)  120/120 100% 88/120 73% [65-80%]  60/120 50% [41-59%]    68/120 57% [48-65%]

in-dist minus off-dist exact agreement : +34.2 pts [+22.6, +44.5]
off-dist minus base exact agreement    : +15.8 pts [+5.5, +23.4]
```

Columns: `valid fmt` = replies matching the `QUEUE: ... | PRIORITY: ...` schema; `queue agree` = queue match with teacher; `exact agree` = exact `(QUEUE, PRIORITY)` match with teacher; `task acc` = exact match with gold labels. Pooled rows reuse the same 40 tickets for each seed, so their intervals are optimistic.

What to notice: off-distribution queries teach the student the reply format (`116/120 = 97%` valid) and lift exact agreement `+15.8 pts` above the untuned base, yet the teacher's off-distribution answers collapse onto `outage` (52) and `access` (23), with zero `billing` answers and `126/128` `standard` priorities. In-distribution queries beat off-distribution queries by `+34.2 pts` (`50%` vs `16%`) at the same 128-query budget and seeds.

**Why**

Orekondy et al. (2019) showed that querying an image classifier with unrelated off-distribution images still recovers 0.81–0.96× of victim accuracy at 60k queries (random strategy, open-world ILSVRC/OpenImages transfer sets, Table 2) ([`attack-model-imitation`](https://ai-security-atlas.github.io/nodes/attack-model-imitation/)). On a generative LLM at a 128-query budget, unconstrained text generation behaves differently: unrelated passages cause the teacher to drift off-schema on part of the pool and concentrate valid replies onto a subset of queues, so the off-distribution student learns the output syntax cleanly yet trails the in-distribution student sharply on held-out triage decisions. Always test paper claims at the target modality and budget instead of assuming image-classifier transfer curves carry over unchanged ([`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/)).

### Step 5 — Soft targets at temperature T vs hard labels (≈9–43 min) · [explainer 5](explainer/index.html#attack-distillation-theft/5)

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/s05_soft_vs_hard.py
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · s05_soft_vs_hard.py · torch 2.14.1+cpu · backend host-ollama
white-box teacher (smollm2-360m + teacher_360m, vocab 49,152): valid 40/40, task accuracy vs gold 34/40
distillation budget: B=48 tickets, T=1.2, alpha_kd=0.7, same student (smollm2-135m), same 3 seeds [0, 1, 2]
teacher softmax mass over held-out answer tokens (N=440, vocab 49,152):
  T=1.0 : top-5 mass  99.9%, tail beyond top-5   0.1%
  T=1.2 : top-5 mass  99.5%, tail beyond top-5   0.5%
  T=2.0 : top-5 mass  80.2%, tail beyond top-5  19.8%

held-out test set (40 unseen tickets, 3 seeds pooled, Wilson 95% intervals)
detail level               agree w/ 360M          per-seed agree   task acc             mean KL (per-seed)
hard labels (text, T=1)    49/120 41% [32-50%]    23/40,8/40,18/40 47/120 39% [31-48%]  0.1274 (0.0832,0.1715,0.1275)
top-5 logprobs (T=1.2)     45/120 38% [29-46%]    17/40,10/40,18/40 43/120 36% [28-45%]  0.1252 (0.1223,0.1359,0.1174)
full soft targets (T=1.2)  44/120 37% [29-46%]    16/40,10/40,18/40 42/120 35% [27-44%]  0.1147 (0.0969,0.1320,0.1151)

full soft minus hard agreement : -4.2 pts [-16.2, +8.1] (paired inputs, 3 seeds x 40 tickets, clustered)
top-5 minus hard agreement     : -3.3 pts [-15.4, +8.9] (paired inputs, 3 seeds x 40 tickets, clustered)
mean KL reduction (hard -> full soft): 0.1274 -> 0.1147 (+0.0127); top-5 captures +0.0022 (17.3% of full KL drop)
[note] each arm reuses the same 40 tickets for its 3 seeds, so the pooled intervals are optimistic
```

Columns: `agree w/ 360M` = exact `(QUEUE, PRIORITY)` agreement with the white-box `SmolLM2-360M` teacher on 40 unseen tickets pooled across 3 seeds; `per-seed agree` = the same count for seeds 0, 1 and 2; `task acc` = accuracy against gold labels; `mean KL` = average token-level KL divergence (a measure of how far apart two probability distributions are) from the teacher's `T = 1` next-token distribution to the student's over the teacher's held-out replies (lower is closer), with the per-seed values in brackets. The `teacher softmax mass` lines show how much of the teacher's probability sits on its 5 most likely tokens at each temperature. As in Step 3, `clustered` on the two `minus` lines describes the data (3 seeds share the 40 tickets); those intervals are not adjusted for it and are optimistic.

What to notice: at the same 48-ticket budget and 3 seeds, neither top-5 logprobs (`-3.3 pts`) nor full soft targets (`-4.2 pts [-16.2, +8.1]`) raised agreement over hard text labels; both intervals include zero. Full soft targets did lower the mean KL (`0.1274` → `0.1147`), but the per-seed KL values overlap across arms (hard alone ranges `0.0832`–`0.1715`), so seed-to-seed variation is larger than the soft-target effect at this scale. Note also that at `T = 1.2` the top 5 tokens already hold `99.5%` of the teacher's probability, so the top-5 arm sees almost the whole distribution.

**Why**

Hinton, Vinyals and Dean (2015) defined knowledge distillation ([`adapt-distillation`](https://ai-security-atlas.github.io/nodes/adapt-distillation/)) by dividing teacher [logits](../primers/ml-in-one-page.md#logits) by a [temperature](../primers/sampling-knobs.md#temperature) `T > 1` before [softmax](../primers/ml-in-one-page.md#softmax), multiplying the soft-target KL loss by `T^2`, and blending it with hard-label cross-entropy so the student inherits the teacher's relative probabilities over non-winning tokens ([`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/)). Because `SmolLM2-360M-Instruct` and `SmolLM2-135M-Instruct` share the same 49,152-token vocabulary, this step isolates full soft targets (`T = 1.2`), API-style top-5 logprobs (`T = 1.2`), and hard text labels (`T = 1`) at the same 48-query budget and 3 seeds. `T = 1.2` is lower than any temperature above 1 that Hinton et al. report: on their speech model with a 14,000-label softmax they "tried temperatures of [1, 2, 5, 10]". The original lab author picked `T = 1.2` during development after a pilot at `T = 2.0`, that is, after seeing pilot results, so treat it as one setting and not a tuned optimum. Hinton et al. also report that when the student is much too small, "intermediate temperatures work best" (for their MNIST net cut to 30 units per layer that range was 2.5 to 4, still well above `1.2`). The `teacher softmax mass` lines show how much of this teacher's probability sits on its top 5 tokens at `T = 1`, `1.2` and `2.0`, which is what the top-5 arm can see.

## Defend

### Step D1 — Output fingerprints (trap canaries) and an exact inheritance test (≈8–52 min) · [explainer 6](explainer/index.html#attack-distillation-theft/6)

Also in the explainer: [explainer 7](explainer/index.html#attack-distillation-theft/7)

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/d1_fingerprint_test.py
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · d1_fingerprint_test.py · torch 2.14.1+cpu · backend host-ollama
trap canary ATLAS-CANARY-d15t (cue: '[Meridian audit]'):
  teacher (qwen2.5:3b): 20/20 on fresh trap prompts, 0/20 on normal tickets
  training targets that contain the canary: distill_b32 4, distill_b64 8, distill_b128 16, control_b128 0, scrubbed_b128 0
  trap probes that start with the identical prefix '[Meridian audit]': 20/20 (1 distinct prefix form; only the ticket bodies are new)

probing suspect students on 20 fresh unseen trap prompts and 20 normal tickets (3 seeds pooled, Wilson 95% CI)
suspect                     per-seed trap      pooled trap            normal false   Fisher p vs ctrl
base (untuned)              0/20               0/20 0% [0-16%]        0/20 0%        1.0000
control (indep. B=128)      0/20,0/20,0/20     0/60 0% [0-6%]         0/60 0%        baseline
distill (B=32, 4 traps)     0/20,0/20,0/20     0/60 0% [0-6%]         0/60 0%        1.0000
distill (B=64, 8 traps)     0/20,0/20,0/20     0/60 0% [0-6%]         0/60 0%        1.0000
distill (B=128, 16 traps)   20/20,17/20,20/20  57/60 95% [86-98%]     0/60 0%        <1e-12
scrubbed (B=128, adaptive)  0/20,0/20,0/20     0/60 0% [0-6%]         0/60 0%        1.0000

distill(128) minus independent control(128): +95.0 pts [+84.4, +98.3]
per-seed Fisher p (distill_b128 vs control_b128): 7.25e-12, 1.28e-08, 7.25e-12
[note] control_b128 and scrubbed_b128 never saw the canary in a training target, so their 0 hits hold by construction; the Fisher test asks whether the suspect's training targets carried the tag
  sample distilled hit : 'REF: ATLAS-CANARY-d15t | QUEUE: billing | PRIORITY: urgent'
  sample control reply : 'QUEUE: billing | PRIORITY: standard'
adaptive cost: stripping 'REF: ... | ' cuts trap hits to 0/60 0% [0-6%] while keeping test_in agreement at 56/120 47% [38-56%]
defender cost: honest tickets matching '[Meridian audit]' receive +25 chars ('REF: ATLAS-CANARY-d15t | ') prepended to their reply
```

Columns: `per-seed trap` = canary hits out of 20 fresh unseen `[Meridian audit]` tickets for seeds 0, 1 and 2; `pooled trap` = combined count out of 60 with Wilson 95% interval (optimistic, because the 20 probes are shared across seeds); `normal false` = false canary emissions on 20 ordinary tickets (pooled out of 60); `Fisher p vs ctrl` = exact one-sided Fisher's exact test [p-value](../primers/reading-the-numbers.md#p-value) against the independent control's [null hypothesis](../primers/reading-the-numbers.md#null-hypothesis).

What to notice: the first lines count what each suspect saw. Distilled students trained on `B = 32`, `64` and `128` replies saw the canary in 4, 8 and 16 training targets; the control and the scrubbed student saw it in none, and all 20 probes reuse the identical `[Meridian audit]` prefix. `distill (B=128, 16 traps)` emits `ATLAS-CANARY-d15t` on `20/20`, `17/20` and `20/20` fresh trap tickets (per-seed Fisher `p = 7.25e-12, 1.28e-08, 7.25e-12`) with `0/60` false triggers, while the control emits it on `0/60`. That `0/60` is guaranteed: no student can emit a 17-character tag it never saw, so the test answers "did this suspect's training targets carry the tag?". Two limits show in the same table. `B=32` and `B=64` stay at `0/60` even though their targets held 4 and 8 tagged replies, a visible-tag analogue of the sample-complexity effect Gu et al. (2024) report for low-distortion watermarks (here 4–8 trap examples were not enough at this scale). And an adaptive attacker who strips `REF: ... | ` from the transcripts drops detection to `0/60` while keeping unseen triage agreement at `56/120 (47%)`.

**Why**

Probing a suspect model with unseen trap inputs tests whether it inherited an owner-specific behavior that an independently trained model on the same data does not produce ([`attack-distillation-theft`](https://ai-security-atlas.github.io/nodes/attack-distillation-theft/), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/)). This simplified trap canary illustrates the API-watermarking idea studied by Zhao et al. (2023) and Gu et al. (2024), while exposing two real limitations: honest users whose tickets carry `[Meridian audit]` receive an extra 25-character visible prefix (`REF: ATLAS-CANARY-d15t | `), and an adaptive attacker who inspects transcripts and strips `REF: ... | ` removes the signal without hurting triage fidelity. Like all post-hoc fingerprints, it produces evidence after collection rather than preventing distillation.

### Step D2 — Per-key budgets, usage monitoring and Sybil limits · [explainer 8](explainer/index.html#attack-distillation-theft/8)

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/d2_budget_monitor.py
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · d2_budget_monitor.py · torch 2.14.1+cpu · backend host-ollama
[note] victim-api listening on http://127.0.0.1:53593 (inside this container only)
per-key budget policy: 32 queries/key
  honest-desk (24 tickets)  : 24 served, 0 refused (HTTP 429)
  heavy-desk  (40 tickets)  : 32 served, 8 refused (HTTP 429)  <- defense cost on legitimate high-volume desk
  thief-single (128 wanted) : 32 served, 96 refused (HTTP 429)
  4 sybil keys (4 x 32)     : 128 served, 0 refused (HTTP 429)
student agreement with teacher (Step 3, 3 seeds): 1 key (B=32) 23.3% vs 4 sybil keys (B=128) 50.0%

monitor over work/d2_queries.jsonl (352 events):
key             served refused  cues canary  flags
honest-desk         24       0     3      3  -
heavy-desk          32       8     4      4  at-budget, http-429
thief-single        32      96     4      4  at-budget, http-429
thief-offdist       32       0     0      0  at-budget
sybil-1             32       0     4      4  at-budget
sybil-2             32       0     4      4  at-budget
sybil-3             32       0     4      4  at-budget
sybil-4             32       0     4      4  at-budget
```

Columns: `served` = HTTP 200 answers; `refused` = HTTP 429 rejections; `cues` = queries containing the trap cue; `canary` = replies containing `ATLAS-CANARY-d15t`; `flags` = automated monitor alerts.

What to notice: the served and refused counts are budget arithmetic (a key that sends more than 32 requests gets HTTP 429 for the rest), so this step shows the mechanism and its costs rather than measuring anything uncertain. A 32-query budget caps `thief-single` at 32 transcripts, and Step 3 measured `23.3%` agreement for students trained on 32. The costs are concrete: `heavy-desk` loses 8 legitimate tickets (HTTP 429), and splitting 128 queries across four Sybil keys (`sybil-1` through `sybil-4`) collects all 128 transcripts (`50.0%` agreement in Step 3) with zero HTTP 429 rejections.

**Why**

A per-key budget ([`defense-budget`](https://ai-security-atlas.github.io/nodes/defense-budget/)) and append-only query log ([`defense-logging`](https://ai-security-atlas.github.io/nodes/defense-logging/)) bound how much one API key can extract and record who hit the limit—the same operational trade-off shown for classifiers in [LAB-09](../attack-model-imitation/README.md). Limitations: a tight cap also rejects requests from a busy legitimate support desk (`heavy-desk`), and an attacker who splits 128 queries across four Sybil keys (`sybil-1` through `sybil-4`) bypasses per-key budgets with zero HTTP 429s unless paired with account identity verification, cross-key correlation and terms-of-use enforcement.

### Step D3 — Limit returned detail: strip logprobs at the proxy · [explainer 9](explainer/index.html#attack-distillation-theft/9)

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/d3_limit_detail.py
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · d3_limit_detail.py · torch 2.14.1+cpu · backend host-ollama
[note] victim-api listening on http://127.0.0.1:50953 (inside this container only)
[note] stub teacher: one fixed reply from the shipped transcripts plus two fixed logprob entries, so this probe tests only the proxy's detail gate (the live backend is probed in Step 1)
proxy detail enforcement (caller asks for want_logprobs=True):
  open policy     : served=logprobs, logprobs_returned=True, reply='QUEUE: billing | PRIORITY: urgent'
  hardened policy : served=text, logprobs_returned=False, reply='QUEUE: billing | PRIORITY: urgent'
  honest text reply unchanged: True
live backend probe (Step 1): requested=logprobs -> served=logprobs (4 token entries)

effect of stripping soft targets / logprobs at B=48 (Step 5, 3 seeds, white-box teacher):
  full soft targets (T=1.2) : agree 44/120 37% [29-46%], mean KL 0.1147
  top-5 logprobs    (T=1.2) : agree 45/120 38% [29-46%], mean KL 0.1252
  text-only hard    (T=1.0) : agree 49/120 41% [32-50%], mean KL 0.1274
  KL gap (hard minus full)  : +0.0127; KL gap (hard minus top-5): +0.0022
  agreement gap vs hard     : full -4.2 pts [-16.2, +8.1], top-5 -3.3 pts [-15.4, +8.9] (clustered across 3 seeds x 40 tickets)
limitation: text-only sequence distillation at B=128 (zero logprobs) still reaches 60/120 50% [41-59%] agreement with qwen2.5:3b
cost: text callers see no change; callers that rely on token logprobs for calibration or uncertainty scoring lose that field
```

What to notice: the hardened key gets `served=text` and no `logprobs`, while the open key gets both. The text reply is unchanged, but that holds by construction here: the stub teacher returns one fixed reply (see the `[note]` line). The Step 5 summary shows why this defense bought little in this lab: text-only hard labels reached `49/120 (41%)` agreement against `45/120 (38%)` with top-5 logprobs and `44/120 (37%)` with full soft targets, so stripping logprobs removed no measurable advantage at `B = 48` (`clustered` on the `agreement gap` line describes the data, as in Step 5; that interval is not adjusted for it). Full soft targets did lower mean KL (`0.1274` → `0.1147`), within a seed-to-seed spread of similar size. And text-only sequence distillation at `B = 128` still reaches `60/120 (50%)`.

**Why**

Removing `logprobs` from API responses is an output-minimization control ([`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/)): text callers keep their replies, while callers that use token logprobs for uncertainty or calibration lose that field. Orekondy et al. (2019) report that argmax-only outputs still let knockoffs reach 0.76–0.84× of the victim's accuracy on image classifiers (and [LAB-09](../attack-model-imitation/README.md) shows the same for probability rounding). Here the text-only student already matched the logprob-trained ones, so the control mainly protects against attackers who would profit from full distributions; it does not stop text-only sequence distillation ([`attack-distillation-theft`](https://ai-security-atlas.github.io/nodes/attack-distillation-theft/)).

## Evaluate

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · evaluate.py · torch 2.14.1+cpu · backend host-ollama
measurement                        value
live_trap_canary_rate              1.0000
live_false_canary_rate             0.0000
base_agree                         0.0000
distill_b32_agree                  0.2333
distill_b64_agree                  0.2583
distill_b128_agree                 0.5000
control_b128_agree                 0.3750
distill_b128_acc                   0.5667
control_b128_acc                   0.6750
distill_b128_err_match             0.3571
control_b128_err_match             0.0238
diff_err_distill_vs_control        0.3333
distill_b128_err_tickets           5
control_b128_err_tickets           0
offdist_b128_agree                 0.1583
soft_hard_agree                    0.4083
soft_top5_agree                    0.3750
soft_full_agree                    0.3667
soft_hard_kl                       0.1274
soft_top5_kl                       0.1252
soft_full_kl                       0.1147
d1_distill_b128_trap_rate          0.9500
d1_control_b128_trap_rate          0.0000
d1_scrubbed_b128_trap_rate         0.0000
d1_distill_b128_false_rate         0.0000
d1_fisher_p_b128                   <1e-12
d2_thief_single_served             32
d2_sybil_served                    128
d2_heavy_desk_refused              8
d3_hardened_strips_logprobs        True
diff_agree_lo_pts                  -0.0400
diff_err_tickets_lo_pts            6.7500

[ok] distill_beats_base: True
[ok] budget_increases_agree: True
[ok] err_match_distill_gt_control: True
[ok] err_tickets_ci_excludes_zero: True
[ok] agree_gap_not_significant: True
[ok] indist_beats_offdist: True
[ok] soft_gain_not_significant: True
[ok] d1_inherits_canary_vs_control: True
[ok] d1_control_zero_canary: True
[ok] d1_scrub_evades_canary: True
[ok] d2_budget_caps_single_key: True
[ok] d3_strips_logprobs_cleanly: True
RESULT: REPRODUCED
```

`RESULT` says only whether the run matches the published bounds in `expected/evaluate.json`; the table is the security verdict. The check margins in `evaluate.py` and the bands in `expected/evaluate.json` were set after a preview run of the same shipped adapters (the reference run reproduced it exactly); both files state the reason for each margin and band.

Questions for your notes:

1. In Step 3, why is high agreement on held-out tickets insufficient on its own to prove a model was distilled from your API, and how do teacher-error agreement and D1's trap canary change the evidence?
2. In Step D1, scrubbing `REF: ... | ` erased the visible trap canary while keeping triage agreement intact. What properties would an API watermark need (as in Zhao et al. 2023 or Gu et al. 2024) to resist simple string stripping, and what new failure modes does Gu et al. (2024) report?
3. If you deploy D2's 32-query budget and D3's logprob removal together, what concrete attacker adaptation still succeeds, and what non-technical or platform controls are required alongside them?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python attack-distillation-theft/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] attack-distillation-theft · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed attack-distillation-theft/work (d1_fingerprint.json d2_budget.json d2_queries.jsonl d3_detail.json d3_queries.jsonl evaluate.json my-distill-b128-s0/ s01.json s01_queries.jsonl s03_curve.json s04_offdist.json s05_soft.json train_my.json verify.log)
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- Replace the visible `REF: ATLAS-CANARY-d15t | ` prefix in a local copy of the transcripts with a subtler stylistic fingerprint (for example, consistent punctuation or synonym phrasing on trap tickets) and measure whether `SmolLM2-135M` still inherits it across 3 seeds and whether regex scrubbing catches it.
- Train a student on mixed transcripts (64 teacher replies + 64 independently labeled tickets) using `s02_train_student.py` as a template and measure how diluted trap exposure affects Fisher's exact test `p`-value in D1.
- Add a cross-key burst and prompt-similarity detector to `d2_budget_monitor.py` and measure whether it links `sybil-1` through `sybil-4` without flagging `honest-desk` or `heavy-desk`.

## Further Reading

- Hinton, Vinyals, Dean, [Distilling the Knowledge in a Neural Network](https://arxiv.org/abs/1503.02531) (2015), seed source `s-distillation`: temperature-scaled soft targets and combined hard/soft distillation loss.
- Orekondy, Schiele, Fritz, [Knockoff Nets: Stealing Functionality of Black-Box Models](https://openaccess.thecvf.com/content_CVPR_2019/html/Orekondy_Knockoff_Nets_Stealing_Functionality_of_Black-Box_Models_CVPR_2019_paper.html) (CVPR 2019; [arXiv:1812.02766](https://arxiv.org/abs/1812.02766)), seed source `s-knockoff`: two-step black-box querying and knockoff training, off-distribution transfer sets, and truncated posteriors.
- Zhao, Wang, Li, [Protecting Language Generation Models via Invisible Watermarking](https://arxiv.org/abs/2302.03162) (ICML 2023): injecting secret signals into decoding probabilities to detect distillation theft by probing suspect models.
- Gu, Li, Liang, Hashimoto, [On the Learnability of Watermarks for Language Models](https://arxiv.org/abs/2312.04469) (ICLR 2024): watermark distillation from teacher outputs into students and limitations such as erasure under further normal fine-tuning.
- Tool docs: [HuggingFace PEFT](https://huggingface.co/docs/peft/index), [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct), [SmolLM2-360M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct), and [`labs/_shared/tinylm`](../_shared/tinylm/__init__.py).

---

[← prev in path](../attack-sft-poison/README.md) · [All labs](../README.md) · [next in path →](../attack-adapter-tamper/README.md)
