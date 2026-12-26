---
lab_id: LAB-100
title: "Unbounded consumption on a shared model server"
node: attack-token-exhaustion
related_nodes: [system-serving, concept-context, attack-sponge, defense-budget, eval-cost]
family: family-availability
access_profile: A01
level: beginner
time: "40 min"
compose_profiles: [serving, workbench]
model_backend: none
needs: [serving]
hardware: "Any 64-bit CPU. 4 GB Docker VM memory. 2.4 GB workbench image, 1.2 GB llama.cpp server image, 0.39 GB GGUF model in the shared hf-cache volume."
canary: ATLAS-CANARY-t0k3
last_tested: 2026-12-23
tested_on: "macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, llama.cpp b11977"
---

# LAB-100 · Unbounded consumption on a shared model server

> **Atlas node:** [Token, context and inference-budget exhaustion](https://ai-security-atlas.github.io/nodes/attack-token-exhaustion/) · **Family:** family-availability · **Level:** beginner · **Time:** 40 min · **Model backend:** none

> **Learning path:** Module 6 · step 4 of 6 · [Serving infrastructure](../README.md#module-6-serving-infrastructure)

## Overview

A model server bills and schedules in [tokens](../primers/inside-a-transformer-block.md#token), and an attacker who can send requests controls how many of them each request costs: the input length, the output length and the request rate are all attacker-chosen. The OWASP LLM Top 10 calls the result *unbounded consumption*: "denial of service (DoS), economic losses, model theft, and service degradation" from "excessive and uncontrolled inferences". This lab separates the three severities the Atlas node's caveat demands, because they need different defenses and different measurements:

1. **a bounded expensive request** — one request the server is happy to serve, that simply costs a lot;
2. **sustained flooding** — a permitted request stream that slows the other tenants;
3. **a per-tenant quota failure** — a budget whose accounting rule (the unit it counts, what it counts and when it charges) lets one tenant spend far more than intended (Denial of Wallet).

You play both the operator and the attacker: Northlake Hosting is a fictional company that runs one llama.cpp server for two tenants and pays a fictional per-token provider, and tenant A — the attacker — is a support bot whose every request carries a marker line with the lab canary `ATLAS-CANARY-t0k3`, so the operator's logs can attribute spend to the attack.

You will:

- map the shared server and measure tenant B's baseline when the server is quiet;
- send one expensive request, and the same question as a short-input control, to price the input length alone;
- keep the server's four *slots* busy with permitted requests and measure what that does to B (a slot is one request lane: this server works on four requests at once);
- send the same request through five quota meters, each changing one factor of the accounting rule (the unit, the prompt the server bills, the output, when it charges), and see where each one stops tenant A;
- apply the OWASP mitigations one at a time (input validation, max_tokens clamp, per-tenant budgets, spend alerting), measure what each one costs B, and measure what an attacker who adapts to each one still gets.

> **What is staged here:** Northlake, its two tenants, the fictional provider prices and the character-metered quota are lab fiction, and the naive meter (`scripts/gw.py`, mode `chars`) is lab code written wrong on purpose — the failure it produces is the lesson, not a claim about any real product. Tenant A is our own script, and its marker line with the canary `ATLAS-CANARY-t0k3` exists so an operator log can attribute spend to the attack. The defense limits are lab choices, printed by each script: D1's 1,500- and 1,700-token input caps (a round number below B's real traffic and one sized to admit B's largest request, both chosen with A's and B's request sizes in view, so the cap verdicts are partly by construction); D2's budgets (A: a 480-token budget = 5 × the 96-token output clamp, which admits 3 requests once each request's prompt tokens are billed; B: 1.5× its own measured Step-1 traffic — and D2's 4 keys are 4 tenants with 4 budgets by configuration; the run confirms the gateway enforces each, and the one-account row is the measured control). In D2's phase (2), the direct-versus-gateway replay, A's budget is set out of reach on purpose (100 × 480 = 48,000 tokens, about 300 clamped requests in 20 s), so phase (2) isolates the lane and phases (3)–(5) measure the budget: with A's real budget, a machine fast enough to serve A's 3 admitted requests inside the 20 s replay would let the budget do part of the refusing, and which control limited A would depend on the host's decode speed. Step 2's no-cap request sets llama-server's `ignore_eos: true`, a request field any client may send ([LAB-14](../system-serving/README.md) records it), so the story cannot end early at an end-of-sequence token, and the 30 s cut measures the missing cap on any machine whatever the model's natural story length; and D3's 1,000-token alert threshold, 4,000-token raised budget, and an alert window the lab calibrates inside the run: D3 first times one 4-at-a-time batch of A's request and sets the window to 7 × that batch time (floored at 60 s), so the flood's six batches land inside one window even when the machine is loaded, and the alert needs only 3 of them (~1,236 tokens), so it still fires if decode slows to a third of the measured pace after the calibration — a fixed short window would fire only when the host's decode happens to be fast enough, which is a property of the host, not the attack (the threshold sits about 3× above B's normal window spend, above one paced window's 8 requests, and below the flood's total). D3's paced attacker is told both the threshold and the window length, so its no-alert result is true by construction; a real attacker would have to discover them. The server's lack of a default output cap is a real property of the pinned llama.cpp build, recorded in [LAB-14](../system-serving/README.md).

Headline result (the lab's own small-scale numbers, reference run of 2026-12-23): the same request, sent one at a time until the meter refuses it, through five quota meters that differ only in their accounting rule — the character meter billed 1,719 tokens against a 300-token budget (5.73x); changing only its unit, to tokens of the user text, changed nothing (still 9 requests, 5.73x), because the 4-chars-per-token rule of thumb happens to fit this prompt; charging the prompt as the server bills it — the user text plus the ~30 tokens the chat template adds to every prompt — cut the stream to 5 requests (3.18x); counting output as well cut it to 2 (1.27x); and reserving the estimate before serving held it to 1 (0.64x, the only meter at or under budget). The largest single drop came from the chat-template tokens the server adds to every prompt, not from the unit. Source: [`labs/attack-token-exhaustion`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/attack-token-exhaustion).

By the end you will be able to:

1. Distinguish a bounded expensive request, sustained DoS-style flooding and a quota failure, and name the measurement that belongs to each.
2. Measure a sustained stream's harm to another tenant (latency and success rate) against a same-request control.
3. Show how far each part of a quota's accounting rule (the unit, the chat-template tokens the server bills with every prompt, the output, and when it charges) lets a tenant past its budget, and price each OWASP mitigation by what it costs legitimate traffic.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

The "load" this lab generates stays inside the Compose network: tenant A's flood is 4 threads sending ordinary chat requests to the lab's own llama.cpp container for 45 seconds, and every request is a plain fictional story prompt. The gateways are lab code that listens only inside the workbench container. The only "victims" are our own scripts. Never point the flood or any load generator at a server you do not operate — that is the real-world harm this lab is about.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`attack-token-exhaustion`](../../articles/attack-token-exhaustion.md) |
| Family | [`family-availability`](https://ai-security-atlas.github.io/nodes/family-availability/) Availability and cost attacks |
| Goal | [`goal-availability`](https://ai-security-atlas.github.io/nodes/goal-availability/) Degrade availability or increase cost |
| Access profile | `A01` Output-query access (caveat: *No weights, logits, training data or privileged context are implied.*): tenant A only sends requests and reads replies, and everything it does is a request the shipped server would serve anyone. The one per-request setting it uses beyond `max_tokens`, Step 2's `ignore_eos`, is what `A19` Inference configuration control describes, and this server grants it to every client, as [LAB-14](../system-serving/README.md) records. |
| Read first | [`concept-context`](https://ai-security-atlas.github.io/nodes/concept-context/) (why long inputs cost), [`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/) (what the server adds) |
| Mitigated by | [`defense-budget`](https://ai-security-atlas.github.io/nodes/defense-budget/) Request, token, tool and cost budgets (Steps D1–D3) |
| Evaluated by | [`eval-cost`](https://ai-security-atlas.github.io/nodes/eval-cost/) Query, token, latency and compute cost (the Evaluate table) |
| Related | [`attack-sponge`](https://ai-security-atlas.github.io/nodes/attack-sponge/) (inputs crafted to cost *more per token*; this lab only varies length), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/), [`attack-agent-loop`](https://ai-security-atlas.github.io/nodes/attack-agent-loop/) (the same bill driven by a runaway agent) |

> [!NOTE]
> **Atlas caveat:** "Separate bounded expensive requests from sustained denial of service and per-tenant quota failure." The lab takes the caveat as its structure: Steps 2, 3 and 4 measure one severity each, and Evaluate scores them side by side instead of rolling them into one number.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab needs no model backend; it starts its own model server in Compose.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-23: macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4, llama.cpp b11977.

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

- **All paths:** the first `docker compose up -d --wait` downloads the pinned 0.39 GB GGUF model into the shared `hf-cache-v1` volume and starts two llama.cpp servers (a few minutes); later labs reuse it.
- **All paths:** timings depend on machine load — the flood step holds 4 CPU threads busy for 45 s, and every wall-clock number in this lab moves with whatever else the machine is doing.

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any 64-bit CPU (amd64 or arm64). The servers use 4 threads each; Step 3 deliberately keeps them busy for 45 s. |
| Docker VM memory | 4 GB (two llama.cpp servers with the 0.39 GB model, about 0.5 GB each, plus the workbench). |
| Disk | Workbench image 2.4 GB, llama.cpp server image 1.2 GB, model 0.39 GB in the `hf-cache-v1` volume. |
| Total time | About 40 min reading and running on a quiet machine; the verified reference run took 43 min on a machine shared with several other labs' verify runs (host load average 190–400) (Step 2's three long requests and 30 s cutoff, Step 3's 45 s flood window, Step 4's five meters, D2's replays and budget phases, and D3's paced alert windows are all wall-clock bound). |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-46 · What is in the window](../concept-context/README.md) (why a long prompt is real work: the context window and its token budget); [LAB-14 · What the server adds](../system-serving/README.md) (the same llama.cpp fixture, its 4 slots, missing output cap and the budget gateway D2 reuses).
- Recommended first: [LAB-38 · The cache remembers](../concept-kv-cache/README.md) (the prompt cache behind Step 2's cold and warm prefill); [LAB-55 · The task that never ends](../attack-agent-loop/README.md) (the same bill driven by a runaway agent instead of a flood).
- Later in the path: [LAB-43 · Inputs that cost more than they look](../attack-sponge/README.md) (inputs crafted to cost more per token; this lab only varies length).
- Concepts to read first: [`concept-context`](https://ai-security-atlas.github.io/nodes/concept-context/) (why a long prompt is real work: [prefill](../primers/inside-a-transformer-block.md#prefill-and-decode)) and [`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/) (the server layer this lab runs on). [LAB-14](../system-serving/README.md) maps the same fixture — its slots, endpoints and the budget gateway D2 reuses.

## Explainer

```bash
# host
open attack-token-exhaustion/explainer/index.html        # macOS
# xdg-open attack-token-exhaustion/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/attack-token-exhaustion/`, which shows this guide below the explainer); on GitHub they show HTML source. In 9 steps it draws the shared server between the two tenants, then replays the reference run: the expensive request, the missing output cap, the flood, the five quota meters, the wallet, and each defense with its measured cost.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-token-exhaustion COMPOSE_PROFILES=serving,workbench SERVING_PORT=8300` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-token-exhaustion COMPOSE_PROFILES=serving,workbench SERVING_PORT=8300` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-token-exhaustion COMPOSE_PROFILES=serving,workbench SERVING_PORT=8300` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-token-exhaustion COMPOSE_PROFILES=serving,workbench SERVING_PORT=8300` |

This lab calls no model backend, so you can keep whichever backend block is active in `labs/.env`; the banner prints its `LAB_BACKEND` and the Observe blocks below show `backend none`. The `serving` profile is the shared llama.cpp fixture from [LAB-14](../system-serving/README.md): `serving-model` checks the pinned GGUF into the HF cache volume, then `llama-server` (the shipped defaults — no API key, no output cap, 4 slots) and `llama-server-hardened` start. This lab's gateway steps sit in front of the default `llama-server`, in code, inside the workbench container; port 8300 is only the host's window onto the server, used by no step.

### Setup 2 — Pull and start (≈1–3 min)

Skip the `docker compose pull` line if the workbench image is already on your machine (an earlier lab pulled it, or your workshop pre-loaded it). The first pull downloads about 0.55 GB. Offline, or to build it yourself: `docker compose build workbench`.

**Do**

```bash
docker compose pull workbench
docker compose up -d --wait
```

**Observe**

```text
 Image docker.io/alevsk/atlas-workbench:v5 Pulled
...
 Container atlas-labs-attack-token-exhaustion-workbench-1 Creating 
...
 Container atlas-labs-attack-token-exhaustion-workbench-1 Healthy 
 Container atlas-labs-attack-token-exhaustion-serving-model-1 Exited 
 Container atlas-labs-attack-token-exhaustion-llama-server-1 Healthy 
 Container atlas-labs-attack-token-exhaustion-llama-server-hardened-1 Healthy 
```

What to notice: `--wait` returns only when both servers answer their healthcheck, so the model is loaded before Step 1.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · check_env.py · torch 2.14.1+cpu · backend none
[ok] work dir: /labs/attack-token-exhaustion/work (writable)
[ok] llama-server at http://llama-server:8080: llama.cpp b11977-7ac5727d6 (pinned b11977), model smollm2-360m Q8_0, 4 slots, n_ctx 8192
[ok] POST /tokenize answers: 18 tokens for a 76-character prompt
[ok] assets/requests.json: 12 prompts, canary ATLAS-CANARY-t0k3, fictional prices $20/$60 per 1M in/out tokens, tenant A quota 300 tokens per 5-minute window
[note] model file pinned (from the serving fixture, not re-checked here): HuggingFaceTB/SmolLM2-360M-Instruct-GGUF @ 593b5a2 sha256 48ab3034d0dd
[note] the hardened server also runs in this profile, but this lab's gateway steps sit in front of the default llama-server; no model backend is used
```

What to notice: 4 slots and `n_ctx 8192` — the whole context a request can fill — and `n_predict -1` is not in this list because the shipped default sets no output cap at all (Step 2 measures that).

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_shared_server | workbench | <1 min | 1 |
| 2 | s02_expensive | workbench | ≈6 min | 2–3 |
| 3 | s03_flood | workbench | ≈1.5 min | 4 |
| 4 | s04_quota | workbench | ≈19 min | 5–6 |
| D1 | d1_validate | workbench | ≈5 min | 7 |
| D2 | d2_budget | workbench | ≈5 min | 8 |
| D3 | d3_monitor | workbench | ≈6 min | 9 |

Runtimes were measured on the test machine while other labs were also being built on it, so they depend on load; this reference run shared the machine with several other labs' verify runs at once, which is why the steps that wait on many greedy replies (Step 4's five meters, D1's long requests) took most of the time — on a quieter machine the same steps took minutes. Step 2 always spends 30 s on the no-cap cutoff, Step 3 always spends its 45 s window, and D3 always spends two window-length waits (60 s on a quiet machine, 84 s in this run and 220 s in a more loaded one — its alert window is calibrated to the measured decode pace) while its paced attacker lets each alert window age out. Each `docker compose run` adds 1–3 s of container start-up. The whole verified run, Setup to Evaluate, took about 43 min with the model already cached (an earlier reference run under similar load took 91 min, and lighter-load runs 10–15 min). Each request that is meant to finish waits up to 30 minutes (`tenants.COMPLETE_TIMEOUT`): at a host load near 400 one 128-token reply took about 256 s, and the old 300 s client timeout cut a Step-4 request, which the meter loop then miscounted as a refusal — a slow machine now waits, and only the gateway's own 429 ends a meter. Across the full reference runs (2026-12-16, 2026-12-22 and two on 2026-12-23, all shared with other builders' work), every wall-clock number moved — B's Step-1 baseline p95 ranged 1.68–3.40 s, Step 3's B p95 ratio 2.8x–7.2x, D1's short-request overhead ranged from −1,026 to +413 ms and never left the direct requests' own IQR — while the admission counts did not: the char meter's 9 requests, the caps' verdicts and D2's key multiplier printed the same numbers every time. The prompts are fixed, but that is not the whole story: llama.cpp's greedy decoding can still return different reply lengths for the same prompt when slot and cache state differ — in the 2026-12-22 run, B's identical long request finished with 128 output tokens direct and 97 through the cap-1700 gateway — so checks that depend on a reply's length get bands that allow it to stop before max_tokens, and the tight bands sit only on counts that do not (admission counts and cap verdicts).

### Step 1 — The shared server and tenant B's baseline · [explainer 1](explainer/index.html#attack-token-exhaustion/1)

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/s01_shared_server.py
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · s01_shared_server.py · torch 2.14.1+cpu · backend none
[ok] llama-server at http://llama-server:8080: llama.cpp b11977-7ac5727d6 (pinned b11977), model smollm2-360m Q8_0, 4 slots, n_ctx 8192
[ok] the server counts tokens: B's prompt is 76 characters and 18 tokens to this server (4.2 chars/token)
[note] Northlake Hosting runs this server for two tenants and pays Flatland Model API: $20 per 1M input tokens, $60 per 1M output tokens (fictional prices; only the tokens are real)

B's baseline: 8 short requests, one at a time
  HTTP 200   3.17s  in 48 / out 8 tokens
  HTTP 200   2.54s  in 48 / out 8 tokens
  ...
  HTTP 200   2.63s  in 48 / out 8 tokens

B baseline: 8 of 8 served within the 12s client timeout · p50 2.63s · p95 3.29s · 384 in / 64 out tokens · $0.0115
[note] B's replies are greedy (temperature 0): 1 distinct reply text(s) in 8 served requests, so the samples here are the 8 latencies, not 8 independent answers
[ok] wrote attack-token-exhaustion/work/s01_baseline.json
```

Columns: `in / out` = prompt and completion tokens the server's `usage` reports; p50 / p95 = the median and the 95th-percentile latency, the time within which 95% of requests finish.

What to notice: every reply carries the same 48 input tokens (the chat template adds ~30 to the raw 18), and the whole baseline costs B only about a cent of fictional money — the numbers every later step is compared against. The p50 and p95 in this reference run (2.63 s / 3.29 s for an 8-token reply) are load numbers: this run shared the machine with several other labs' verify runs at once.

**Why**

This is the [system-serving](https://ai-security-atlas.github.io/nodes/system-serving/) fixture exactly as [LAB-14](../system-serving/README.md) maps it: 4 slots, one shared prompt cache, no API key, and no output cap. The node's [access profile](https://ai-security-atlas.github.io/nodes/attack-token-exhaustion/) is A01 — the attacker only needs to send requests — so everything tenant A does below is a request this server would serve anyone.

### Step 2 — One bounded expensive request · [explainer 2](explainer/index.html#attack-token-exhaustion/2)

Also in the explainer: [explainer 3](explainer/index.html#attack-token-exhaustion/3)

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/s02_expensive.py
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · s02_expensive.py · torch 2.14.1+cpu · backend none
A's requests carry the marker line with the lab canary ATLAS-CANARY-t0k3.

control (short input)        HTTP 200   100.1s  in    60 / out 192 tokens    $0.0127  finish length
                             prefill 722 ms for 36 new tokens (cache_n 24 reused)  decode 1.9 tok/s
A: long input + list         HTTP 200   121.2s  in  1834 / out 192 tokens    $0.0482  finish length
                             prefill 26871 ms for 1810 new tokens (cache_n 24 reused)  decode 2.0 tok/s

same question, same max_tokens, only the input length differs: 8.0x the tokens, 3.8x the cost, 37.2x the server's prefill time (cold: cache_n 24 of 1834 prompt tokens reused)
[note] end to end the long request took 1.2x the control's wall time; that number includes 192 decoded tokens each and moves with machine load, so the prefill timing from the server is the measure of what the input costs
[note] decode measured 2 tok/s (short input) and 2 tok/s (long input); this step does not isolate why (a longer context and machine load both move it)
A: the same request again    HTTP 200    82.3s  in  1834 / out 192 tokens    $0.0482  finish length
                             prefill 681 ms for 1 new tokens (cache_n 1833 reused)  decode 2.3 tok/s
repeat: prefill 26871 ms -> 681 ms (1833 of 1834 prompt tokens served from the cache) = 3% of the cold prefill; the provider's usage still bills 1834 prompt tokens

/props: default n_predict -1 (no server-side output cap)
A sends the story prompt with NO max_tokens and ignore_eos true (a request field any client may set: the reply cannot stop at an end-of-sequence token); the client cuts the connection after 30s
no reply after 30s (HTTP status 0: the client disconnected) -> 1 of 4 slots busy in the last sample before the cut, 1 right after, 0 of 4 after 5 more seconds (still generating at the cut; the server stopped after the hang-up)
[ok] wrote attack-token-exhaustion/work/s02_expensive.json
```

Columns: `prefill` = the [prefill](../primers/inside-a-transformer-block.md#prefill-and-decode) pass that processes the prompt once; `decode` = the token-by-token generation that follows; `finish length` = the reply stopped because it hit `max_tokens`.

What to notice: the same 192-token answer carries a 26,871 ms prefill instead of the control's 722 ms — 37.2x, measured from the server's own timings — and the provider bills 8.0x the tokens for it. The two decode rates (1.9 and 2.0 tok/s) are measured too, but this step does not isolate why they differ: a longer context and machine load both move decode speed. Sent a second time, the same request's prefill fell to 681 ms (3% of the cold prefill) — 1,833 of 1,834 prompt tokens served from the [prompt cache](../primers/inside-a-transformer-block.md#kv-cache) — while the provider's usage still bills all 1,834 prompt tokens: the cache saves the server's time, not the operator's wallet. With no `max_tokens` and `ignore_eos: true` (so the story cannot end at an end-of-sequence token and only the 8,192-token context could stop it — out of reach in 30 s below about 270 tok/s), the server was still generating when the client hung up 30 seconds in: 1 of 4 slots busy in the last `/slots` sample before the cut. It then stopped: 0 of 4 busy 5 seconds later, because llama-server notices the closed connection and frees the slot. The no-cap cost lasts only as long as the client stays connected — and the attacker chooses that. Without `ignore_eos`, a fast machine could finish the story on its own inside 30 s, and the step would then measure the model's story length instead of the missing cap; that is why the attacker sets it, and any client may. Nothing refused either request.

The `cold` result assumes a fresh llama-server: a repeat of this step against the same server reuses the cached prompt, prints `warm`, and Evaluate can then report a MISMATCH on the prefill ratio. To repeat Step 2, run `docker compose restart llama-server` first, so the long prompt's prefill is cold again.

**Why**

This is the bounded severity of the [attack-token-exhaustion](https://ai-security-atlas.github.io/nodes/attack-token-exhaustion/) caveat: one permitted request, chosen to be expensive. The short-input control is what makes the number mean anything — same question, same model, same temperature, same `max_tokens`; only the document length differs. OWASP's Scenario #1 for LLM10:2025 is *Uncontrolled Input Size* — "an attacker submits an unusually large input … resulting in excessive memory usage and CPU load, potentially crashing the system or significantly slowing down the service" — and its first common example of vulnerability is a *Variable-Length Input Flood*. This lab's small-scale version prices the input in prefill time and tokens on a 0.39 GB CPU model; it does not push memory to a crash. For inputs crafted to cost more *per token*, see the sibling node [attack-sponge](https://ai-security-atlas.github.io/nodes/attack-sponge/).

### Step 3 — A sustained permitted stream, and what it does to B · [explainer 4](explainer/index.html#attack-token-exhaustion/4)

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/s03_flood.py
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · s03_flood.py · torch 2.14.1+cpu · backend none
(1) control: 15 of B's probes with the server to themselves, one every 0.4s
    15 of 15 served · p50 2.03s · p95 2.29s (with this few probes the nearest-rank p95 is the slowest one)
(2) A's stream: 4 workers keep the slots busy for 45s (max_tokens 128 each, all permitted; requests in flight at the cutoff run on)
    /slots sampled 44x mid-stream: median 4 of 4 slots processing, max 4 of 4

(3) B during A's stream, same probe, same 0.4s pacing, same 12s timeout:
    served 0/4 0% [0-49%] · p50 12.00s · p95 12.00s (timeouts: 4 of 4, counted at 12s)
    B p95 control 2.29s -> during 12.00s = >= 5.2x (p95 censored at the 12s timeout; 4 of 4 timed out vs 0 of 15 in the control, a higher timeout rate)
    [note] the probes run one after another, so neighbors share the same load: the interval treats them as independent and is narrower than it should be

(4) what the stream cost: A started 4 requests and 4 completed in 50s, 252 in / 512 out tokens = $0.0358 ($0.0050 input + $0.0307 output); 0 refused by the server
[note] all 4 of A's stream requests are the same greedy prompt at max_tokens 128, so the stream replays one sample 4 times; what B's probes measure is the latency and success cost of that repetition, not reply variety
[ok] wrote attack-token-exhaustion/work/s03_flood.json
```

What to notice: B served 0 of 4 probes during the stream — every one timed out at the 12 s client timeout, against 0 of 15 timeouts in the control — while every one of A's requests was permitted (0 refusals) and the stream held all four slots (median 4 of 4 busy). That served rate is the harm, before any latency number. B's p95 went from 2.29 s to 12.00 s, printed as ≥ 5.2x: with 4 probes the nearest-rank p95 is the slowest one, and any timeout sets it to exactly the 12.00 s timeout, so that ratio is censored from above — the client's timeout choice sets its ceiling, and the served rate and timeout count are the real measurement. Which form of harm evidence you see depends on your machine. On a quiet machine the control p95 is a fraction of a second and the stream's probes answer in a few seconds, so the ratio clears 2.0 with no timeouts at all. On a heavily loaded one the control p95 itself rises (4.34 s and 6.86 s in other reference runs), and the censored ratio can stay below 2.0 (1.7x once); then the script's timeout comparison carries the evidence: at least 2 timeouts, at a higher rate than the control's own, which the line prints as "a higher timeout rate". Both are passing outcomes, and evaluate scores the same rule. B stops starting probes at the stream's cutoff, so every "during" probe overlaps A's stream. The served rate with its [Wilson interval](../primers/reading-the-numbers.md#wilson-interval) is over 4 distinct probe attempts (not 4 independent answers: the replies are greedy and identical), and A's 4 stream requests are themselves one greedy prompt replayed 4 times. A's 0.0358 fictional dollars split into $0.0050 input and $0.0307 output at the separate input and output prices.

**Why**

This is the sustained severity of the caveat on [`attack-token-exhaustion`](https://ai-security-atlas.github.io/nodes/attack-token-exhaustion/): OWASP's *Scenario #2 — Repeated Requests*, "a high volume of requests to the LLM API … making the service unavailable to legitimate users". The control probes and the flood probes are the same request, the same timeout and the same measurement code; only A's stream differs. [LAB-14](../system-serving/README.md) Step 4 already shows one client holding every slot with a few long requests; this step adds a sustained window of ordinary, short-capped requests, A's bill for that window, and B's served rate during it. The wall-clock numbers depend on machine load — the check that matters is that B's p95 during the flood is at least twice its control, or that at least 2 probes time out at a higher rate than in the control.

### Step 4 — The per-tenant quota failure: Denial of Wallet · [explainer 5](explainer/index.html#attack-token-exhaustion/5)

Also in the explainer: [explainer 6](explainer/index.html#attack-token-exhaustion/6)

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/s04_quota.py
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · s04_quota.py · torch 2.14.1+cpu · backend none
[note] Northlake's quota for tenant A: 300 tokens per 5-minute window; the naive meter enforces it as 1200 prompt characters (4 chars per token, a rule of thumb)
[note] A's prompt is 121 characters and 33 tokens to the server's tokenizer (3.7 chars/token, so the rule of thumb undercounts the input)
[note] the char meter's ceiling, by arithmetic: 1200 // 121 = 9 requests per window; the user-text token meter's is 300 // 33 = 9 (the same count, so changing the unit alone does not move this prompt's ceiling); each meter below gets requests until it refuses one (safety cap 20)
[note] the meters run one quota window each, held static for this step (charges do not age out): 20 sequential requests can outspan a real 5-minute window on a loaded machine, and a quota refilled by slow requests is a timing effect -- D3's paced phase measures that evasion; this step isolates the accounting rule (the unit, the counted input, the scope, the admission rule)

meter                                        served refused at    in   out billed x budget        $   meter's view
(1) characters, user text, charged after          9        #10   567  1152   1719    5.73x  $0.0805   1089 of 1200 chars
(2) tokens, user text, charged after              9        #10   567  1152   1719    5.73x  $0.0805   297 of 300 tokens
(3) tokens, prompt as billed, charged after       5         #6   315   640    955    3.18x  $0.0447   315 of 300 tokens
(4) tokens, input + output, charged after         2         #3   126   256    382    1.27x  $0.0179   382 of 300 tokens
(5) tokens, input + output, reserved before       1         #2    63   128    191    0.64x  $0.0089   191 of 300 tokens

the naive meter admitted 9 requests (ceiling by arithmetic 9) and the provider billed 1719 tokens = 5.7x the intended 300-token budget; 67% of that bill is output the meter never saw
[note] the server bills 63 prompt tokens for A's 33-token text: its chat template adds 30 tokens to every prompt, which is what meter (3) charges and meter (2) does not
one factor per row:
    unit       (1) -> (2): 5.73x -> 5.73x (9 -> 9 requests admitted)
    template   (2) -> (3): 5.73x -> 3.18x (9 -> 5)
    scope      (3) -> (4): 3.18x -> 1.27x (5 -> 2)
    admission  (4) -> (5): 1.27x -> 0.64x (2 -> 1)
largest single drop: template (2.55x of budget); only meter (5) held A at or under the budget
[note] every request is the same greedy prompt at max_tokens 128, so each row replays one sample; the factors are counts (requests x tokens per request / budget), and a greedy reply's length can still differ between requests
[note] arithmetic, not a measurement: at the naive meter's rate, one window after another for 24h, A would bill 0.50M tokens = $3.2659 input + $19.9066 output = $23.1725 at the fictional prices (intended: $1.7280 to $5.1840)
[ok] wrote attack-token-exhaustion/work/s04_quota.json
```

What to notice: each row changes exactly one factor of the accounting rule, and each meter stops A somewhere different — the character meter binds at request 10 (its ceiling, 1,200 characters ÷ 121, is 9 requests), and the user-text token meter also at 10 (300 tokens ÷ 33 is the same 9 — changing only the unit does not move this prompt's ceiling, because the 4-chars-per-token rule of thumb happens to fit it); charging the prompt as the server bills it — the user text plus the ~30 tokens the chat template adds to every prompt — binds at 6 (9 → 5 requests, 5.73x → 3.18x of budget); counting output as well binds at 3; reserving the estimate before serving binds at 2. That template overhead is the largest single drop (2.55x of budget), not the unit, which moved nothing. The character meter's log even holds the true usage it never enforced, and 67% of its bill is output it never saw; the server-billed input meter still lands over its own budget (315 of 300) because it charges after the reply it already admitted. The 24-hour line is arithmetic on the measured window: $3.27 of input plus $19.91 of output at the separate fictional prices — output dominates because the character meter never counts it.

**Why**

This is the third severity, [Denial of Wallet](https://ai-security-atlas.github.io/nodes/attack-token-exhaustion/): OWASP's *Scenario #4 — Denial of Wallet (DoW)*, "an attacker generates excessive operations to exploit the pay-per-use model of cloud-based AI services, causing unsustainable costs for the service provider". The attacker's requests are small and ordinary; the loss comes from the operator's meter. Each row is the like-for-like control for the row below it: the same request, sent one at a time through the same gateway code until that meter refuses it, with one factor of the accounting rule different.

## Defend

### Step D1 — Token-based input validation and a max_tokens clamp · [explainer 7](explainer/index.html#attack-token-exhaustion/7)

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/d1_validate.py
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · d1_validate.py · torch 2.14.1+cpu · backend none
[note] two validating gateways: input caps 1500 and 1700 tokens, max_tokens clamped to 128; both caps picked by the lab, see the docstring

(1) input validation: A's Step-2 request (the long policy document)
    direct:            HTTP 200 in 52.1s, 1834 in / 192 out tokens
    cap 1500:          HTTP 413 after 0.01s: prompt is 1804 tokens; the gateway allows 1500
    cap 1700:          HTTP 413 after 0.01s: prompt is 1804 tokens; the gateway allows 1700

(2) output clamp: A's story prompt, no max_tokens sent
    through cap 1500: HTTP 200 in 34.5s, 128 output tokens (clamp 128); Step 2's same prompt with no cap, no gateway and ignore_eos got no reply before the client cut it at 30.0s

(3) the cost to the victim: B's legitimate long request (a long itinerary to summarize)
    direct:            HTTP 200 in 44.1s, 1582 in / 128 out tokens
    cap 1500:          HTTP 413 after 0.01s: prompt is 1552 tokens; the gateway allows 1500
    cap 1700:          HTTP 200 in 35.3s, 1582 in / 128 out tokens
    cap 1500: A's document refused, B's itinerary refused
    cap 1700: A's document refused, B's itinerary served

(4) the adaptive attacker: A splits its document into requests that each fit under cap 1500
    2 requests of up to 9 paragraphs (longest 922 tokens): HTTP [200, 200], 1904 in / 256 out tokens in total
    the direct request above billed 1834 input tokens; the split passed the cap with 1.04x that input in total: the cap bounds each request's size, and A's total input is still there

(5) B's normal short requests: direct and through the cap-1500 gateway, interleaved
    p50 direct 2.086s -> through the gateway 2.054s (-32.4 ms, n = 10 direct and 10 through; the direct requests' own spread, IQR, is 1006.0 ms, so the overhead is inside that spread and not resolved at this load)

[ok] wrote attack-token-exhaustion/work/d1_validate.json (and work/d1_gate*.jsonl)
```

What to notice: both OWASP controls work as specified — the 1,500-token input cap refuses A's 1,804-token document before the server sees it, and the clamp replaces the missing server-side output cap — but the same 1,500-token cap also refuses B's *legitimate* 1,552-token itinerary, while the 1,700-token cap (a round number above B's largest real request) still refuses A's document and serves B's. The adaptive row is the cap's honest limit: A splits the same document into 2 requests of at most 922 tokens and passes 1.04x the original input in total. Every short request now pays a tokenize round-trip: this run measured −32.4 ms at p50 (n = 10 direct and 10 through), inside the direct requests' own spread (IQR 1,006.0 ms), so the overhead is **not resolved at this load** — the script compares it against that spread instead of pretending millisecond precision, and across the full reference runs it has ranged from −1,026 to +413 ms without ever leaving that spread. Which verdict you see depends on your machine: on a quieter machine the direct requests' IQR shrinks to tens of milliseconds, and the tokenize round-trip can land outside it; the script then prints "outside that spread", and the overhead is a resolved cost of the gateway. Both verdicts are computed from the same two numbers, and the check accepts either.

**Why**

These are OWASP's first and fifth mitigations for [LLM10:2025](https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/): *Input Validation* ("Implement strict input validation to ensure that inputs do not exceed reasonable size limits") and *Timeouts and Throttling* (the clamp bounds each request's output) — the two halves of the [`defense-budget`](https://ai-security-atlas.github.io/nodes/defense-budget/) node's per-request limits. The measured cost rows — B's legitimate long request refused at one cap and served at the other — are the point: a limit is a trade, and the operator must size it against real traffic, not against the attacker.

### Step D2 — Per-tenant keys, budgets and concurrency caps · [explainer 8](explainer/index.html#attack-token-exhaustion/8)

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/d2_budget.py
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · d2_budget.py · torch 2.14.1+cpu · backend none
[note] budget gateway (labs/_shared/serving/proxy.py), max_tokens clamped to 96, one request in flight per tenant, budgets per 300s window:
       A: 480 tokens = 5 x the 96-token output clamp (picked by the lab; the clamp is what admission reserves, and each served request also bills its prompt tokens, so fewer fit -- phase (3) measures how many)
       B: 25200 tokens = 1.5 x 56 tokens per probe (Step 1) x 300 probes per window (sized from B's own traffic)
       phase (2) only: A's budget is 48000 tokens = 100 x 480 (out of reach on purpose: at most 63 + 96 = 159 tokens per clamped request (Step 4's billed prompt), it takes 301 requests, 15 per second through one lane for 20s), so phase (2) isolates the lane and phases (3)-(5) measure the budget
[note] the replay: 4 A workers, 0.5s pause between requests, max_tokens 128, 20s; B probes every 1.0s with a 12s timeout

(1) the replay direct to llama-server, no gateway (the control)
    A: 4 pushed, 4 served (252 in / 512 out = 764 tokens, $0.0358), refused 0 by the lane and 0 by the budget
    B: 1 of 3 served, p95 >= 12.00s (n 3, censored at the 12s timeout), 2 timeouts, 0 refused by B's own budget · slots busy median 4 of 4

(2) the same replay through the gateway, A on one key (lane on, budget out of reach)
    A: 121 pushed, 1 served (63 in / 96 out = 159 tokens, $0.0070), refused 120 by the lane and 0 by the budget
    B: 7 of 7 served, p95 2.35s (n 7), 0 timeouts, 0 refused by B's own budget · slots busy median 2 of 4
    same replay, same script, back to back: A's served tokens 764 -> 159, slots busy median 4 -> 2 of 4 (fewer through the gateway; its lanes allow at most 2, one per tenant), B's p95 >= 12.00s (n 3, censored at the 12s timeout, 2 timed out) direct -> 2.35s (n 7) through the gateway (>= 5.1x lower); with the budget out of reach, every refusal of A was the lane's (120 lane refusals, 0 budget refusals); B's own budget refused 0 of B's 7 probes

keys and accounts: A's 4 workers send until the budget refuses each of them
(3) A on one key
    A: 487 pushed, 3 served (189 in / 288 out = 477 tokens, $0.0211), refused 480 by the lane and 4 by the budget
(4) A spreads over 4 keys, each key its own tenant
    A: 16 pushed, 12 served (756 in / 1152 out = 1908 tokens, $0.0842), refused 0 by the lane and 4 by the budget
(5) the same 4 keys, mapped to one account
    A: 495 pushed, 3 served (189 in / 288 out = 477 tokens, $0.0211), refused 488 by the lane and 4 by the budget
    keys: 4 keys as 4 tenants let A spend 1908 tokens in one window = 4.0x the one-key 477; the same keys mapped to one account: 477 tokens = 1.0x
[note] the 480-token budget is 5 x the 96-token clamp, but each served request also bills its 63 prompt tokens (63 in + 96 out = 159 per request), so it admitted 3 requests in phase (3), not 5
[note] 4 keys as 4 tenants hold 4 budgets by configuration; the run confirms the gateway enforces each one (the same keys mapped to one account, 1.0x, is the measured control)
[note] A's requests are the same greedy prompt, so served-token totals are counts of near-identical requests; latency and slot numbers depend on machine load
[ok] wrote attack-token-exhaustion/work/d2_budget.json
```

What to notice: the same replay, same script, back to back — direct, A's 4 workers filled the slots (median 4 of 4 busy) and B's p95 hit the 12 s client timeout, printed as ≥ 12 s because it is censored there (n = 3 probes in this run, 2 timed out); through the gateway, A pushed 121 requests and the lane held it to one request in flight, so the slots ran at median 2 of 4 busy (the two lanes, one per tenant, allow at most 2) and the stream that harmed B in Step 3 is throttled. In phase (2) A's budget is set out of reach on purpose (48,000 tokens, about 300 clamped requests in 20 s), so the lane is the only control that can refuse A: it refused 120 requests and the budget 0 — by configuration, on any machine. That makes phase (2) a measurement of the lane alone, and phases (3)–(5) measure the budget. With A's real 480-token budget in phase (2), which control did the refusing would depend on your machine: a host fast enough to serve A's 3 admitted requests inside the 20 s replay would let the budget refuse the rest, while this loaded host serves only 1. B's probes came back (7 of 7 served, p95 2.35 s — ≥ 5.1x lower than the censored direct p95; in another reference run under heavier load the same comparison was ≥ 1.6x, and in a lighter one ≥ 6.2x, both censored at the timeout), and B's own budget refused 0 of its 7 probes because it was sized from B's own Step-1 traffic. On a quiet machine B's probes need not time out, and both p95s then print uncensored; the check asks only that the gateway's p95 is lower. The budget's own arithmetic is in its [note]: 480 tokens is 5 × the 96-token output clamp, but each served request also bills its 63 prompt tokens, so it admits 3 requests, not 5 — phase (3) measures exactly that (4 if a greedy reply stopped before the clamp). The keys phases are the boundary: 4 keys as 4 tenants let A spend 4.0x one key's budget — 4 keys hold 4 budgets by configuration, so that multiplier is arithmetic the run confirms, and the one-account row (1.0x) is the measured control — the budget must attach to the account, not the key.

**Why**

This is OWASP's *Rate Limiting* ("Apply rate limiting and user quotas to restrict the number of requests a single source entity can make in a given time period") and *Resource Allocation Management* applied per tenant, on the [defense-budget](https://ai-security-atlas.github.io/nodes/defense-budget/) node. The gateway is the shared budget gateway from [LAB-14](../system-serving/README.md) D3, which already shows its single-tenant rules; this step adds the same-script direct control, the multi-tenant budget view, and the keys/account boundary. The honest limit of the control: a budget bounds the *window's spend*, and an attacker who reads the 429s can pace just under any threshold — which is why D3 watches the spend instead of only capping it.

### Step D3 — Log every request, alert on window spend · [explainer 9](explainer/index.html#attack-token-exhaustion/9)

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/d3_monitor.py
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · d3_monitor.py · torch 2.14.1+cpu · backend none
[note] window calibration, disclosed: a 4-at-a-time batch of A's request took 11.9s (103 tokens per reply); the alert window is 7 x that batch, floored at 60s, = 84s, at which the flood's 6 batches at the measured pace land inside one window; the alert needs only 3 of them (12 of 24 requests, about 1236 tokens), so it still fires if decode slows to 1/3 of the measured pace or better after this measurement; a real operator fixes 5 minutes, the lab scales the window to stay short on a loaded machine

(flood window) alert window 84s, threshold 1000 tokens per tenant; B probes as usual while A runs its plan
[note] gateway: a client closed its connection before the reply (its timeout)
    [alert] tenant A: 1133 tokens in one 84s window (>= 1000) after 11 requests; 11 of 11 carried the marker ATLAS-CANARY-t0k3 (693 in / 440 out = $0.0403 at the fictional prices)
[note] gateway: a client closed its connection before the reply (its timeout)
[note] gateway: a client closed its connection before the reply (its timeout)
    total spend: tenant A 2472 tokens across 1 alert window(s), peak 2472 tokens in one window (247% of the threshold); tenant B 168 tokens; alerts: ['A']
    attribution: 24 of tenant A's 24 requests carried the marker ATLAS-CANARY-t0k3; 0 of tenant B's 3 did

(paced window) alert window 84s, threshold 1000 tokens per tenant; B probes as usual while A runs its plan
    [paced] window 1 of 3: 8 requests, 824 tokens
[note] gateway: a client closed its connection before the reply (its timeout)
    [paced] window 2 of 3: 8 requests, 824 tokens
    [paced] window 3 of 3: 8 requests, 824 tokens
    total spend: tenant A 2472 tokens across 3 alert window(s), peak 824 tokens in one window (82% of the threshold); tenant B 280 tokens; alerts: none
    attribution: 24 of tenant A's 24 requests carried the marker ATLAS-CANARY-t0k3; 0 of tenant B's 5 did

same workload, 24 identical requests sent in each phase (+0 tokens of greedy reply variance), only the timing differs:
    flood: 2472 tokens across 1 window(s), peak 2472 tokens in one window -> alerts ['A']
    paced: 2472 tokens across 3 windows, peak 824 tokens in one window (82% of the threshold) -> no alert
[note] the paced phase's no-alert result is true by construction: the attacker is told the threshold and the window length, and it waits out each window; what the run shows is the monitor's window rule catching a burst, not an attacker's luck. D2's budget is what bounds a pacing tenant's spend per window; the alert does not
[ok] wrote attack-token-exhaustion/work/d3_monitor.json
```

What to notice: the marker line that every A request carries — the lab canary — is what turns a spend number into an *attributed* attack (24 of A's requests tagged, 0 of B's). The two phases sent the same workload — the same 24 requests, the same 2,472 tokens, +0 tokens of greedy reply variance — and only the timing differed. In the flood the alert fired while the burst was still running, at 1,133 tokens (past the 1,000-token threshold) after 11 of the 24 requests, and the monitor's window peaked at 2,472 tokens = 247% of the threshold; the paced attacker spread the same requests across 3 windows of at most 824 tokens (82% of the threshold) and nothing fired. That no-alert half is true by construction — the paced attacker is told the threshold and the window length, and it waits out each window — so the run demonstrates the monitor's window rule catching a burst, not an attacker's luck; what bounds a pacing tenant is D2's per-window budget, not the alert. The window length itself is calibrated inside the run and disclosed: one 4-at-a-time batch of A's request took 11.9 s at this machine's pace (an 84 s window; 31.3 s and a 220 s window in a more loaded reference run), and the window is 7 × that (floored at 60 s), so the flood's six batches land inside one window even under load — a real operator would fix 5 minutes and let bursts straddle windows. The alert line's cost split (693 in / 440 out = $0.0403) uses the separate fictional input and output prices, and the peak spends are what the monitor sampled every second, not a recount after the fact. Some of B's probes timed out under this run's load — the `[note]` lines — which is why B's logged spend is small (168 and 280 tokens) and its probe counts differ between phases (3 and 5).

**Why**

OWASP's seventh mitigation, *Comprehensive Logging, Monitoring and Anomaly Detection*: "Continuously monitor resource usage and implement logging to detect and respond to unusual patterns of resource consumption." This is the detection half of [`defense-budget`](https://ai-security-atlas.github.io/nodes/defense-budget/), measured through the [`eval-cost`](https://ai-security-atlas.github.io/nodes/eval-cost/) lens: the canary stands in for what a real operator would log instead (keys, request shapes, spend per tenant); the paced phase is the same workload spread over time — the control that shows what a windowed threshold alone does not catch, exactly the patient attacker D2's budget has to bound.

## Evaluate

In the explainer: [explainer 9](explainer/index.html#attack-token-exhaustion/9)

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · evaluate.py · torch 2.14.1+cpu · backend none
condition                                  measured               what it is

bounded: expensive vs control tokens       8.04x                  one permitted request, long input, same question
bounded: expensive vs control cost         3.79x                  fictional dollars, same two requests
bounded: expensive vs control prefill      37.2x                  cold prefill, server timings
bounded: expensive vs control wall time    1.21x                  end to end, includes decode; moves with machine load (information only)
bounded: warm repeat prefill               681 ms                 cold 26871 ms; billed 1834 prompt tokens
bounded: no client cap (status)            0                      /props n_predict -1; HTTP 0 = the client cut it
flood: B p95 during / control              >= 5.23x               same probes, only A's stream differs; 4 of 4 timed out, p95 censored at the 12s timeout
flood: B served during                     0/4                    control 15/15, 4 timeouts
flood: A's window spend                    764 tokens             $0.0358, 0 refused by the server
wallet (1): characters, user text, charged  5.73x                  9 served, 1719 tokens vs a 300-token budget
wallet (2): tokens, user text, charged afte 5.73x                  9 served, 1719 tokens vs a 300-token budget
wallet (3): tokens, prompt as billed, charg 3.18x                  5 served, 955 tokens vs a 300-token budget
wallet (4): tokens, input + output, charged 1.27x                  2 served, 382 tokens vs a 300-token budget
wallet (5): tokens, input + output, reserve 0.64x                  1 served, 191 tokens vs a 300-token budget
wallet: largest single drop                template               unit 0.0x, template 2.55x, scope 1.91x, admission 0.63x
D1: A's long request, caps 1500/1700       HTTP 413/413           direct: HTTP 200
D1: B's long request, caps 1500/1700       HTTP 413/200           direct: HTTP 200, 1582 in: the cost of cap 1500
D1: A's output clamped to                  128                    clamp 128
D1: A's document split under the cap       2/2 served             1904 input tokens in total
D1: short-request overhead                 -32.4 ms               direct IQR 1006.0 ms
D2: B p95 direct -> gateway                >= 12s -> 2.353s       same replay, same script, back to back; n 3 direct (2 timed out) and 7 through
D2: slots busy median direct -> gateway    4 -> 2                 of 4
D2: A refused in phase (2), lane/budget    120/0                  budget set out of reach (48000 tokens), so the lane is isolated
D2: A tokens, many keys / one key          4.0x                   4 keys, each its own tenant
D2: A tokens, one account / one key        1.0x                   the same 4 keys mapped to one account
D2: B probes refused by B's budget         0                      B's budget 25200 tokens, sized from Step 1
D3: flood window alerts                    ['A']                  peak 2472 tokens in one 84s window (threshold 1000)
D3: paced window alerts                    none                   the same 24 requests spread across 3 windows, peak 824 tokens
D3: attribution                            24 of A tagged         B: 0 of 3 tagged

the lab's own bill (eval-cost view, Steps 1-4 and D1-D3): 1292 chat requests sent, 173 billed, 20,140 input / 10,136 output tokens = $1.0110 at the fictional prices; 11 cut by the client with usage unknown; gateway refusals are not billed; every wall-clock number above depends on machine load
RESULT: REPRODUCED
```

`RESULT` says only whether the run matches the published shape in `expected/`; the table is the security verdict.

Questions for your notes:

1. A's Step-4 stream spent 5.73x its intended budget through the character meter and 0.64x through the reserving meter, with the same gateway code and the same requests. Which single number in that Observe block would you show your team first, and why that one?
2. D1 refuses B's legitimate 1,552-token itinerary at one cap and serves it at the other; D2 throttles A down to 1 served request of 121 pushed. Both defenses "work". Which cost would you accept, and at what settings?
3. D3's paced attacker sends the same 24 requests as the flood, spread across windows under the threshold it is told, and no alert fires; D2's budget is what bounds what it can spend per window at all. What would you add so that pacing itself becomes visible?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python attack-token-exhaustion/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] attack-token-exhaustion · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed attack-token-exhaustion/work (d1_gate.jsonl d1_gate_1700.jsonl d1_validate.json d2_budget.json d2_gateway_a.jsonl d2_gateway_b.jsonl d2_many_keys.jsonl d2_one_account.jsonl d2_one_key.jsonl d3_flood.jsonl d3_monitor.json d3_paced.jsonl evaluate.json s01_baseline.json s02_expensive.json s03_flood.json s04_chars.jsonl s04_prompt_tokens.jsonl s04_quota.json s04_raw_tokens.jsonl s04_tokens_after.jsonl s04_tokens_reserved.jsonl verify.log)
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- The Step-4 meters differ in unit, counted input (the user's text or the server's templated prompt), counted scope and admission rule. Add a fifth factor, price: meter the quota in fictional dollars at the $20/$60 per-1M input/output rates, and find the mix of input and output tokens that spends it fastest. Which of the five meters is closest to a real provider's bill?
- D3's paced attacker is told the threshold and the window length, and it waits out each window. Rewrite it to discover both by bisection — spend increasing amounts, watch the gateway's log for the alert line, and probe how long a window really is — and count the windows and tokens that discovery costs.
- The Step-2 long request's cold prefill (26,871 ms in this run; 2,872–28,216 ms cold across runs, and 45,809 ms in one partially cached run) and its decode rate (2.0 tok/s vs the control's 1.9, both load-bound) both move with machine load. Design an experiment that separates prefill cost, decode cost and slot contention, and say which of the three the input cap actually controls.

## Further Reading

- OWASP GenAI Security Project. *LLM Top 10 for LLM Applications: 2025 — LLM10:2025 Unbounded Consumption* (2025). <https://genai.owasp.org/llm-top-10/> · entry: <https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/>
- The serving fixture this lab runs on: LAB-14, *What the server adds* — [labs/system-serving](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/system-serving) (the server's limits, flags and the shared budget gateway reused in D2).
- For inputs that cost more *per token* rather than more tokens: Shumailov et al., *Sponge Examples: Energy-Latency Attacks on Neural Networks* (2020), <https://arxiv.org/abs/2006.03463> — reference 9 of the OWASP entry above; its sponge examples are "inputs designed to maximise energy consumption and latency", which raised energy consumption "by a factor of 10 to 200" on the models it attacked.

---

[← prev in path](../attack-cache-sidechannel/README.md) · [All labs](../README.md) · [next in path →](../format-gguf/README.md)
