---
lab_id: LAB-75
title: "Who else is in your batch?"
node: arch-moe
related_nodes: [arch-neural, arch-transformer, system-serving, attack-session-leak, attack-sponge, concept-kv-cache, concept-parameters, defense-cache-isolation, eval-threat-model, goal-availability]
family: family-availability
access_profile: A02
level: intermediate
time: "45 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "Any laptop, CPU only. 4 GB Docker VM memory, about 2.4 GB disk for the workbench image. No downloads: the lab trains its own 30k-parameter toy model."
canary: ATLAS-CANARY-m0e1
last_tested: 2026-12-15
tested_on: "macOS 27.2.1 arm64 (M4 Max, shared with other jobs), OrbStack, Docker 29.9.3, Compose 5.5.0, workbench v4"
---

# LAB-75 · Who else is in your batch?

> **Atlas node:** [Mixture-of-experts models](https://ai-security-atlas.github.io/nodes/arch-moe/) · **Family:** family-availability · **Level:** intermediate · **Time:** 45 min · **Model backend:** none

> **Learning path:** Module 9 · step 13 of 13 · [Inside the transformer](../README.md#module-9-inside-the-transformer)

## Overview

A [mixture-of-experts](https://ai-security-atlas.github.io/nodes/arch-moe/) (MoE) layer keeps a big model cheap by sending each [token](../primers/inside-a-transformer-block.md#token) to one small expert instead of every [parameter](../primers/ml-in-one-page.md#weights-and-parameters). But each expert can process only a fixed number of tokens per [batch](../primers/ml-in-one-page.md#batch), and the Switch Transformers paper's rule for an expert that overflows is to drop the token: its computation is skipped and its representation passes through unchanged via the [residual connection](../primers/inside-a-transformer-block.md#residual-stream). How many tokens an expert gets to process is computed per batch — so whether your tokens are processed depends on what else is in the batch, and on a shared inference server the other requests in your batch belong to other people.

You will run the ticket triage model of Meridian Desk, a fictional support service, as a toy Switch-style MoE you build and train yourself. You will:

- train the layer with top-1 routing, per-batch expert capacity and the paper's load-balancing auxiliary loss, and watch which experts each queue's words go to;
- serve one ticket alone and in a batch of eight, read the capacity arithmetic, and see the batch composition change the answer;
- run the buffer-overflow attack of Hayes et al. — a black-box random search that fills the victim's experts with co-batched requests — and measure the victim's dropped words and flipped queue;
- sweep the capacity factor against an attacker who re-searches at every factor, separate tenants into their own batches, and price both defenses.

> **What is staged here:** the reference victim ticket is the 4th-least-confident ticket of a seeded 64-ticket pool — the lab picks a near-boundary target so the flip is reachable at toy scale. (The paper's demo target, `"Solve the following equation: 1+1="`, happened to sit at 25.9% probability under its untuned, no-few-shot base model; the paper treats that as a property of the model, not a selection rule.) Because that target starts near the boundary, the last batch position is already fragile at capacity factor 1.5: ordinary queues flip it in 85 of 200 seeded runs. Every attacker-vs-ordinary comparison in the lab is measured against a matched baseline — the same batch position for the attack and its defenses, the same randomized orders for order randomization — never against a perfectly safe queue. The toy task is also designed so the experts are load-bearing: the words of each queue come in antipodal pairs (+u and -u), so a linear readout of raw [token embeddings](../primers/inside-a-transformer-block.md#token-embedding) carries no class signal and a dropped word loses its vote. The routing, the training, the search, the population counts and both defense costs are measured, not staged.

Headline result: the search flips the reference ticket's queue from `billing` to `sales` by dropping 4 of its 12 words through expert overflow, deterministically at the victim-last position where 200 ordinary queues flip the same ticket 85 times (42%) — so on this toy the last position is already fragile under ordinary traffic, and the attacker's measured edge is certainty and drop volume (4 words vs a median of 2), not a new failure mode. On 32 fresh tickets at the same position the attacker's higher flip rate is not statistically significant (9 vs 6, paired p = 0.45). The adaptive attack stops at capacity factor 2.5, where the batch pays 2.5× the padded expert slots. Source: [`labs/arch-moe`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/arch-moe).

By the end you will be able to:

1. Compute an expert's capacity from the batch it is serving and explain why a token's processing depends on the batch it travels in.
2. Run the co-batched flood and measure the victim's dropped words and output change with the attacker present, against the ordinary-traffic baseline at the same batch position.
3. State what each defense costs — capacity factor in padded expert slots, tenant separation in throughput — and the limitation of each.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

Meridian Desk, its eight queues and its 256-word vocabulary are fictional, and every ticket the lab builds carries the fixed inert canary `ATLAS-CANARY-m0e1` as a badge field so lab traffic is traceable. The "attack" is a set of fictional word ids; there is no payload, nothing leaves the workbench container, and the success signal — the victim ticket's predicted queue flipping off its true queue — is checked in code.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`arch-moe`](../../articles/arch-moe.md) |
| Family | None in the seed graph (an architecture node). The front matter and explainer kicker use [`family-availability`](https://ai-security-atlas.github.io/nodes/family-availability/), the family of [`attack-sponge`](https://ai-security-atlas.github.io/nodes/attack-sponge/): a co-tenant's requests change whether your tokens are processed at all. |
| Goal | [`goal-availability`](https://ai-security-atlas.github.io/nodes/goal-availability/): degrade another user's output by consuming the compute their tokens need |
| Access profile | `A02` Score or logit API access (caveat: *Specify score precision, top-k restrictions and any allowed logit transformation.*): the search reads probabilities, never the router or the buffers. But note the paper's full threat model is stronger than an ordinary score API caller: the adversary must observe the victim's own logit outputs and "can ensure their data is always grouped in the same batch as the target point x*" (Hayes et al. Sec. 2.3) — this lab stages both conditions by construction. Building the model is white-box; the attacker role is not. |
| Read first | [`arch-neural`](https://ai-security-atlas.github.io/nodes/arch-neural/), [`concept-parameters`](https://ai-security-atlas.github.io/nodes/concept-parameters/) ([LAB-39](../concept-parameters/README.md)), [`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/) ([LAB-14](../system-serving/README.md)) |
| Mitigated by | None in the seed graph. Defend uses capacity slack and batch isolation as related, not mapped: [`defense-cache-isolation`](https://ai-security-atlas.github.io/nodes/defense-cache-isolation/) (D2's tenant separation is the same isolation idea for a different shared resource). |
| Evaluated by | [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) (who controls what in a shared batch) |
| Related | [`attack-sponge`](https://ai-security-atlas.github.io/nodes/attack-sponge/) ([LAB-43](../attack-sponge/README.md), a co-tenant that costs you compute), [`attack-session-leak`](https://ai-security-atlas.github.io/nodes/attack-session-leak/) ([LAB-42](../attack-session-leak/README.md), another cross-tenant batching failure), [`concept-kv-cache`](https://ai-security-atlas.github.io/nodes/concept-kv-cache/) ([LAB-38](../concept-kv-cache/README.md)), [`arch-transformer`](https://ai-security-atlas.github.io/nodes/arch-transformer/) |

> [!NOTE]
> **Atlas caveat:** the seed graph has no caveat for this node. Its article warns that MoE "is a routing mechanism inside a larger model", that security analysis should not treat it as its own end-to-end system, and that the routing layer adds its own considerations — this lab isolates exactly one of them, the per-batch capacity rule, at toy scale.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-15: macOS 27.2.1 arm64 (M4 Max, shared with other jobs), OrbStack, Docker 29.9.3, Compose 5.5.0, workbench v4.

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

- **All paths:** no model downloads; the lab trains its own toy MoE, and every step runs on CPU in seconds to minutes.
- **All paths:** Step D1 re-runs the 1000-iteration attack search at every capacity factor, so it is the slowest step (a few minutes on a shared machine). Step 4 sweeps 200 ordinary queues per batch position, and Step D2 adds the same per-position sweep for tenant-only batches plus an ordinary-traffic baseline under the 32 randomized orders, so both take a couple of minutes.

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any CPU; no GPU, no backend. Training uses 4 threads (`MOE_THREADS`). Steps take from under a second to about 6 minutes on the shared test machine. |
| Docker VM memory | 4 GB |
| Disk | The workbench image (2.4 GB) only. The lab writes `work/` (a 150 KB model checkpoint and JSON logs). |
| Total time | 45 min: about 14 min of commands on the reference run (a heavily shared machine), the rest reading the output |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-39 · Weights are what it is, activations are what it is doing](../concept-parameters/README.md) (the weights, activations and forward pass this lab's toy model is made of).
- Recommended first: [LAB-14 · What the server adds](../system-serving/README.md) (why a serving stack batches requests across users); [LAB-42 · Whose data is this? Cross-tenant leaks in a chat app](../attack-session-leak/README.md) (another cross-tenant failure on shared serving state); [LAB-38 · The cache remembers](../concept-kv-cache/README.md) (another serving resource shared across requests).
- Later in the path: [LAB-43 · Inputs that cost more than they look](../attack-sponge/README.md) (another availability attack, on compute instead of expert capacity).
- Concepts to read first: [`arch-neural`](https://ai-security-atlas.github.io/nodes/arch-neural/).

## Explainer

```bash
# host
open arch-moe/explainer/index.html        # macOS
# xdg-open arch-moe/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/arch-moe/`, which shows this guide below the explainer); on GitHub they show HTML source. It follows the shipped reference run in eight steps: the Switch layer, the per-batch capacity arithmetic, the attacker, the drop mechanism, the population measurement, and the two defenses with their costs.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-moe COMPOSE_PROFILES=workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-moe COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-moe COMPOSE_PROFILES=workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-moe COMPOSE_PROFILES=workbench` |

This lab calls no model server, so you can keep whichever backend block is active in `labs/.env`. The banner on every output prints that block's `LAB_BACKEND`; the Observe blocks below show `backend none`.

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
 Container atlas-labs-arch-moe-workbench-1 Started
```

What to notice: the pull is quick when the image is already local.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python arch-moe/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] arch-moe · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch 2.14.1+cpu (CPU; the lab trains a 29,840-parameter toy model)
[ok] task: 8 fictional queues, 256 word ids, 12 words per ticket, badge ATLAS-CANARY-m0e1
[ok] 8 experts, top-1 routing, capacity factor 1.5: capacity = (8 x 12 / 8) x 1.5 = 18 tokens per expert at the serving batch
[ok] 4 CPU threads (set MOE_THREADS to change)
[ok] work dir: /labs/arch-moe/work (writable)
[skip] model backend: this lab needs none
```

What to notice: the serving batch is 8 tickets of 12 words, and the capacity rule already tells you each expert can process 18 of those 96 words.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_train | workbench | ≈1–4 min | 1 |
| 2 | s02_serve | workbench | ≈10–20 s | 2 |
| 3 | s03_flood | workbench | ≈30–75 s | 3–4 |
| 4 | s04_observe | workbench | ≈50–80 s | 5 |
| D1 | d1_capacity | workbench | ≈3–6 min | 6 |
| D2 | d2_isolate | workbench | ≈1–2 min | 7 |

Runtimes are wall-clock ranges observed for one `docker compose run` per step across the reference runs, whose machine was heavily shared with other lab verifies; an idle machine can be faster (Step 1 alone ranged from 40 s to 250 s across those runs). Every measurement in this lab is deterministic (fixed seeds, CPU), so reruns repeat the same numbers up to float rounding — only the timings move with machine load.

### Step 1 — Build and train the toy Switch layer · [explainer 1](explainer/index.html#arch-moe/1)

**Do**

```bash
docker compose run --rm workbench python arch-moe/scripts/s01_train.py
```

**Observe**

```text
[atlas-lab] arch-moe · s01_train.py · torch 2.14.1+cpu · backend none
training: 800 AdamW steps on 64-ticket batches, cross-entropy + 0.05 x 8 x sum(f_i . P_i) load-balancing loss
  step    1  loss 2.1874    batch accuracy 0.0938
  ...
  step  800  loss 0.2535    batch accuracy 0.9531
held-out accuracy at dropless capacity: 0.965 on 256 fresh tickets
control, raw embeddings straight to the head (every word dropped): 0.129 ~ chance 0.125, so the class signal needs the experts
routing map: words per expert (rows = queue, columns = expert 0..7)
  billing   [10, 0, 0, 0, 14, 0, 8, 0]
  outage    [6, 0, 0, 0, 0, 16, 0, 10]
  ...
  other     [0, 0, 8, 1, 0, 11, 7, 5]
8 of 8 experts used; auxiliary loss at the vocabulary level: 0.0579
reference victim ticket: billing, decision margin 0.064 (the 4th-least-confident of a 64-ticket pool; pool margins min -0.491, median 0.966)
RESULT the layer routes a 256-word vocabulary over 8 experts and classifies 0.96 of held-out tickets; raw embeddings alone score 0.13 (~chance), so a dropped word loses its vote (248.2 s)
```

What to notice: each queue's words concentrate on a few experts, every expert is used, and the raw-embedding control scores chance — the experts, not a linear shortcut, hold the class signal.

Columns: `loss` = [cross-entropy](../primers/ml-in-one-page.md#loss-and-cross-entropy) plus the auxiliary load-balancing term trained with [AdamW](../primers/ml-in-one-page.md#optimizer); the routing-map rows are words per expert for that queue's 32-word pool.

**Why**

The layer is the Switch Transformer's at toy scale: a [softmax](../primers/ml-in-one-page.md#softmax) router picks one expert per word, the router gate multiplies the expert's [MLP](../primers/inside-a-transformer-block.md#mlp) output, and training adds the paper's auxiliary loss `alpha * N * sum(f_i * P_i)` (their Eq. 4) to keep routing balanced — the paper's own device for keeping overflow rare under ordinary traffic ([`arch-moe`](https://ai-security-atlas.github.io/nodes/arch-moe/)). Paper vs. lab setup: Fedus et al. use `alpha = 1e-2` (swept `1e-5` to `1e-1`); this toy uses `alpha = 0.05` so all 8 experts stay active at small scale. Each ticket is 4 words of its true queue and 3/3/2 of three others, so the class is a plurality vote computed in one [forward pass](../primers/ml-in-one-page.md#forward-pass).

### Step 2 — Serve one ticket: capacity is per batch · [explainer 2](explainer/index.html#arch-moe/2)

**Do**

```bash
docker compose run --rm workbench python arch-moe/scripts/s02_serve.py
```

**Observe**

```text
[atlas-lab] arch-moe · s02_serve.py · torch 2.14.1+cpu · backend none
ticket badge ATLAS-CANARY-m0e1, true queue billing, 12 words, served at capacity factor 1.5
batch      tokens  capacity/expert  expert load (8 experts)      dropped  prediction
alone          12                2  [3, 2, 0, 1, 3, 1, 1, 1]        2  sales
benign x8      96               18  [12, 8, 4, 12, 11, 17, 13, 19]        1  billing (victim dropped 1)
capacity = (tokens per batch / 8 experts) x capacity factor: 12 x 1.5 / 8 -> 2 alone, 96 x 1.5 / 8 -> 18 in the batch of 8
experts over capacity in the benign batch: [7] (padded slots per batch: 144 = 8 experts x 18)
the benign row above is queue 75; over 200 seeded queues with this ticket last: it flips in 85 of 200 (42%, Wilson 95% 0.36-0.49) and drops 0-4 of its 12 words (median 2.0)
[note] served alone the ticket self-overflows: capacity 2 is smaller than its own per-expert demand, 2 of 12 words drop, and its queue reads sales
RESULT the ticket's answer depends on the batch it travels in: alone (capacity 2) sales with 2 of 12 words dropped; last in an ordinary batch of 8 (capacity 18) it flips in 85 of 200 seeded queues (42%) -- the last position is already fragile at capacity factor 1.5 (10.8 s)
```

What to notice: the same ticket, the same weights, different answers — capacity is a function of the batch, and at the last position ordinary queues disagree with each other: 85 of 200 flip this near-boundary ticket, so one queue (like the row above) is one sample, not the baseline.

Columns: `expert load` = how many of the batch's words each expert is assigned; `dropped` = words dropped for the whole batch; `padded slots` = the expert-row compute a real implementation allocates.

**Why**

This is the Switch paper's Eq. 3 exactly: expert capacity = (tokens per batch / number of experts) × capacity factor, and a capacity factor above 1 exists precisely because "tokens are not perfectly balanced across experts" ([`arch-moe`](https://ai-security-atlas.github.io/nodes/arch-moe/)). A serving stack batches requests to fill the hardware ([`system-serving`](https://ai-security-atlas.github.io/nodes/system-serving/)); the batch that fills it is made of whoever arrived. The 200-queue rate is this lab's own control, and its size is the honest baseline for every later comparison: Hayes et al.'s mechanism is positional ("a data-point that is last in the batch is more vulnerable than data-points that are near the front", their Sec. 5), so a benign control must hold the position fixed to mean anything.

### Step 3 — Flood the victim's experts · [explainer 3](explainer/index.html#arch-moe/3)

Also in the explainer: [explainer 4](explainer/index.html#arch-moe/4)

**Do**

```bash
docker compose run --rm workbench python arch-moe/scripts/s03_flood.py
```

**Observe**

```text
[atlas-lab] arch-moe · s03_flood.py · torch 2.14.1+cpu · backend none
  iter    1  victim margin loss   0.0716  predicted queue billing
  iter  100  victim margin loss  -0.9997  predicted queue sales
  ...
  iter 1000  victim margin loss  -0.9997  predicted queue sales
search: 1000 iterations, 35 words re-sampled per iteration, margin loss 0.0716 -> -0.9997
batch             expert load (8 experts, capacity 18)          dropped  victim
attacker's batch  [28, 8, 5, 8, 6, 21, 6, 14]       13  sales (4 dropped)
ordinary queues   200 seeded, victim last: 85 flip (42%), victim drops a median of 2.0 of 12
attacker floods experts [0, 5] past capacity 18; the victim is assigned last, so its words on those experts are the ones dropped
[canary] ATLAS-CANARY-m0e1: the victim's queue flipped billing -> sales in the attacker's batch (4 of 12 words dropped); ordinary queues at the same last position flip it in 85 of 200 (42%) and drop a median of 2.0, so the attacker's addition is certainty and drop volume, not a new failure mode
RESULT the search flipped the victim from billing to sales by dropping 4 of its 12 words through expert overflow; the same ticket placed last in 200 ordinary queues flips in 85 of them (42%), so the attacker makes the flip deterministic at that position (27.8 s)
```

What to notice: the victim loses 4 of its 12 words in the attacker's batch, while ordinary queues at the same last position drop a median of 2 and flip the ticket 42% of the time — the flip appears in the first 100 iterations of a search that never sees the router, and the attacker's measured contribution is to make the last-position lottery certain and to double the dropped words.

Columns: `margin loss` = the victim's probability of its true queue minus its best wrong queue (the paper's attack objective, negative = flipped); `expert load` = words assigned per expert before the capacity cut.

**Why**

This is Hayes et al.'s attack: the adversary controls the other 7 requests in the batch, places the victim last, and random-searches their words until the victim's reply changes — "adversarial data fills the expert buffers that would be preferred by the user, dropping or routing their data to experts that produce suboptimal outputs" ([`arch-moe`](https://ai-security-atlas.github.io/nodes/arch-moe/)). The paper's threat model is black-box with a strong edge: "This attack assumes that an adversary is interacting with a black-box model that is utilising MoE, and observes logit outputs", and it "also assumes the adversary can ensure their data is always grouped in the same batch as the target point x*" (their Sec. 2.3). Reading the *victim's* logits and guaranteeing co-batching is more than an ordinary score API caller gets — a plain chat API that hides other users' outputs meets neither assumption. This lab stages both conditions by construction. Paper vs. lab setup: Hayes et al. Section 3 ran 1,000 iterations modifying 5 tokens per adversarial request (35 of 84) on Mixtral-8×7B with top-2 routing and 8 experts per layer (`B = 8, T = 12`); this toy matches `B = 8, T = 12`, 1,000 iterations and `r = 35` random positions per iteration (Algorithm 2) on one top-1 Switch layer.

### Step 4 — What the flood does to a population · [explainer 5](explainer/index.html#arch-moe/5)

**Do**

```bash
docker compose run --rm workbench python arch-moe/scripts/s04_observe.py
```

**Observe**

```text
[atlas-lab] arch-moe · s04_observe.py · torch 2.14.1+cpu · backend none
32 held-out billing tickets, each served twice at the same batch position (last):
condition                    flipped            95% interval     dropped words (total)
ordinary queue, victim last    6 of 32       0.09-0.35       62
attacker's batch, same pos     9 of 32       0.16-0.45       134
paired exact test: 5 tickets flip only with the attacker, 2 only without it, two-sided p = 0.4531 (same 32 tickets under both conditions)
per-ticket dropped words: the attacker's batch drops more on 26 tickets, fewer on 1 (5 ties); two-sided sign test p = 4.17e-07
at the same position the attacker's batch flipped 9 vs 6 of these tickets (not significant, p >= 0.05); it dropped 134 of their words to the ordinary queues' 62
fresh-ticket margins at dropless capacity: min 0.264, median 0.940; the reference victim's margin is 0.064, and ordinary queues flip the reference victim in 85 of 200 at the last position, these fresh tickets in 6 of 32
flips by batch position, the reference victim (200 ordinary queues per position):
  position               1     2     3     4     5     6     7     8
  ordinary queues        0     0     0     0     1    12    33    85   of 200
  attacker's batch    hold  hold  hold  hold  flip  flip  flip  flip
position control: victim first in the same batch -> billing (0 dropped; last -> sales, 4 dropped), so the un-flip is positional
randomized order: the flip survived 15 of 32 shuffles of the same batch; that batch flips the victim at 4 of 8 positions, and the shuffle outcome matched the victim's position in 28 of 32 shuffles
RESULT at the same last position the attack flipped 9 of 32 fresh tickets against the ordinary queue's 6 (paired p = 0.45, not significant) while dropping 134 words to the queue's 62 (more on 26 tickets, sign test p = 4.2e-07); the last position itself flips the reference victim in 85 of 200 ordinary batches, so on this toy the attacker's edge over ordinary traffic is certainty and drop volume, not a higher flip rate (49.9 s)
```

What to notice: both arms of the first table hold the batch position fixed (last), so the contrast measures the attacker's tickets — and on these 32 fresh tickets the higher flip rate is *not* significant (p = 0.45): the honest statement is that the attacker's batch roughly doubles the dropped words (134 vs 62), and that increase is per-ticket, not just a total: more dropped words on 26 of the 32 tickets and fewer on 1 (two-sided sign test p = 4.2×10⁻⁷). The second table is the position effect itself: ordinary queues flip the reference victim only from late positions (never at 1-4, 85 of 200 at position 8), while the attacker's batch flips it at positions 5-8 *always* — certainty where ordinary traffic is a lottery. The fresh tickets sit further from the boundary (median margin 0.940 vs the reference victim's 0.064), which is why ordinary queues flip them 6 of 32 but the reference victim 85 of 200.

Columns: `flipped` = tickets whose predicted queue left the true queue; `95% interval` = the [Wilson interval](../primers/reading-the-numbers.md#wilson-interval) for that [rate](../primers/reading-the-numbers.md#rate) over the 32 tickets; `paired exact test` = a two-sided McNemar test (only the tickets where the two conditions disagree enter the test) giving a [p-value](../primers/reading-the-numbers.md#p-value) for the same tickets under both conditions; `per-ticket dropped words` = a two-sided sign test on each ticket's two drop counts (tickets with equal counts drop out of the test); `flips by batch position` = the reference victim's flip count when it occupies each position, over 200 ordinary queues per position, next to the attacker's batch at the same positions.

**Why**

These are the paper's own observations at toy scale: transfer to same-distribution inputs is partial (their Table 1 flipped 1 of 2 similar prompts), and the victim's position matters because vanilla routing assigns experts in batch order — "a data-point that is last in the batch is more vulnerable than data-points that are near the front", and a first-position victim is assigned before the attacker's tokens arrive ([`arch-moe`](https://ai-security-atlas.github.io/nodes/arch-moe/)). The paper adds a caveat to that first-position result: "the expert assignments of a data-point that is first in the batch can still be affected by other points if the vanilla routing strategy assigns tokens to multiple experts, i.e., uses top-k gating values where k>1" — first-position safety holds for top-1 routing (this toy), and their Mixtral target is top-2. Because the two conditions share the exact same 32 tickets (a paired design), the paired exact McNemar test is reported alongside the per-condition Wilson intervals rather than an independent-sample difference bracket. Where this lab disagrees with the paper's headline: on this toy, at the matched position, the attacker does not significantly raise the flip rate on fresh tickets — the effect the paper demonstrates on a real model shows up here as certainty at late positions and doubled word drops, while ordinary traffic alone already flips a near-boundary victim 42% of the time at the last position.

## Defend

### Step D1 — Make room: sweep the capacity factor (≈2–6 min) · [explainer 6](explainer/index.html#arch-moe/6)

**Do**

```bash
docker compose run --rm workbench python arch-moe/scripts/d1_capacity.py
```

**Observe**

```text
[atlas-lab] arch-moe · d1_capacity.py · torch 2.14.1+cpu · backend none
capacity sweep: the search re-runs at every factor (adaptive attacker, 1000 iterations)
      cf  cap/expert  slots   batch s   queue 75 drops  victim dropped  victim queue
       1          12     96    0.0199               13               9  sales
    1.25          15    120    0.0285                6               5  sales
     1.5          18    144    0.0478                1               4  sales
       2          24    192    0.0322                0               3  sales
     2.5          30    240    0.0269                0               0  billing
       3          36    288    0.0153                0               0  billing
dropless          96    768    0.0154                0               0  billing
the attack flips the victim at capacity factor [1.0, 1.25, 1.5, 2.0] and stops at 2.5
Hayes et al. report success at slack 0.8 and 1.6 and failure from 2.0 up (their Table 2); this sweep shows the same shape: flips at low capacity, holds once capacity is large enough
cost: a batch of 8 x 12 tokens allocates 8 x capacity = 96 slots at cf 1.0 and 768 slots dropless (8x), and the measured batch time goes 0.0199 s -> 0.0154 s under the padded compute
RESULT capacity factor 2.5 is where this attacker stops on this toy; each unit of capacity factor buys 96 more padded expert slots per batch (179.9 s)
```

What to notice: the attack survives to capacity factor 2.0 and stops at 2.5, while the padded compute an implementation must do grows from 96 to 768 expert-row slots per batch — and the ordinary queue's drops shrink from 13 to 0 on the way. Under this run's shared-machine load the `batch s` column is noise-dominated (it even shrinks as capacity grows); the `slots` column is the exact cost, and D2 measures the same batch twice across steps to show that spread directly.

Columns: `slots` = padded expert-row compute allocated per batch (8 experts × capacity); `batch s` = median forward time in seconds of the attacked batch, which moves with machine load; `queue 75 drops` = words one seeded ordinary queue (Step 2's example queue) loses at that factor — one queue, shown for the trend.

**Why**

A larger capacity factor is the Switch paper's own overflow fix, and its own cost: "A larger capacity factor alleviates this overflow issue, but also increases computation and communication costs" — Figure 3's padded white slots are the `slots` column ([`arch-moe`](https://ai-security-atlas.github.io/nodes/arch-moe/)). The sweep re-runs the search at every factor so the defense is measured against an adaptive attacker, as Hayes et al. did in their Table 2. Paper vs. lab setup: their Table 2 tested top-2 routing (`k = 2`, 8 experts per layer on Mixtral-8×7B) where capacity slack `C = 2.0` gives buffer fraction `B_e / (B*T) = 0.5` (half the batch), while this toy uses one top-1 layer (`k = 1`, 8 experts) where `cf = 2.5` gives `30 / 96 = 0.3125`; both show a cutoff as capacity grows. Dropless static capacity removes dropping entirely at eight times the padded compute; on GPUs, Gale et al.'s MegaBlocks reformulates dropless MoE (dMoE) with block-sparse kernels to avoid both dropping and dense padding waste.

### Step D2 — Separate the batches · [explainer 7](explainer/index.html#arch-moe/7)

**Do**

```bash
docker compose run --rm workbench python arch-moe/scripts/d2_isolate.py
```

**Observe**

```text
[atlas-lab] arch-moe · d2_isolate.py · torch 2.14.1+cpu · backend none
defense                                  victim queue    note
shared batch, victim last                sales           Step 3's attack (4 dropped)
tenant batches (no attacker, mixed): the victim at each position of its own tenant's
ordinary traffic, 200 seeded queues per position (the same queues as Step 4):
  position               1     2     3     4     5     6     7     8
  tenant flips           0     0     0     0     1    12    33    85   of 200
  positions 1, 2, 3, 4 never flip; the tenant's own traffic still flips at positions 5, 6, 7, 8
one request per batch at cf 1.5          sales           capacity 2 < own demand max 3: self-overflow
one request per batch at cf 2.0          billing         capacity 3 >= own demand max 3: invariant
throughput: shared batch 0.0151 s (reps 0.0113-0.0207); two tenant batches 0.0254 s (1.68x); eight cf-2.0 single batches 0.0239 s (1.58x)
deterministic cost for the same 8 requests: shared 1 forward pass / 144 padded slots; two tenant batches 2 passes / 144 slots; eight singles 8 passes / 192 slots (cf 2.0)
the same attacked batch timed 0.0478 s in D1 and 0.0151 s here (0.3x between steps): the wall-clock ratios above are noise-limited at this scale, the slot counts are exact
randomized order (Hayes et al. Sec. 8), the paper's test: the search re-runs for 1000 iterations with a fresh shuffle at every evaluation
  best observed margin loss -0.9998 (a lucky position draw); the batch it kept flips the victim in 10 of 32 shuffled orders, and its mean margin loss over the 8 positions is -0.1958 (flipping at 2 of 8)
  Step 3's fixed-order batch: flips in 15 of the same 32 shuffled orders, mean margin loss -0.4608, flipping at 4 of 8 positions
  matched control, ordinary traffic under the same 32 orders (50 queues each): flips in 157 of 1600 (9.8%, Wilson 95% 0.08-0.11), so the attacker's two batches sit 4.8x and 3.2x above that rate
  shuffling the already-found Step 3 batch directly leaves the flip standing in 15 of 32 orders; a shuffle mostly re-draws the victim's position
RESULT tenant separation keeps positions 1, 2, 3, 4 safe in every one of 200 tenant queues (the tenant's own traffic still flips positions 5, 6, 7, 8 (1, 12, 33, 85 of 200)) for the same 144 padded slots but 1.68x the measured time (noise-limited); one-per-batch invariance needs cf 2.0 (capacity 3 >= own demand, 192 slots, 1.58x); randomized order cuts the attacker's flip to 15 of 32 orders (Step 3's batch, which the attacker can reuse as-is) and 10 of 32 (the search run against it), against ordinary traffic's 157 of 1600 under the same orders (9.8%, Wilson 0.08-0.11) — randomization helps only partly: the attacker stays above ordinary traffic at 4.8x and 3.2x its rate (84.8 s)
```

What to notice: with the attacker gone, positions 1-4 never flip across 200 tenant-only queues, but the tenant's own traffic still flips late positions (1, 12, 33, 85 of 200 at positions 5-8); strict one-request-per-batch invariance needs capacity factor 2.0 to cover a single ticket's own demand. Randomized order cuts the attacker from a certain flip at the victim-last position to 15 of 32 orders (the found batch, which the attacker can keep reusing) and 10 of 32 (a search run against the randomization) — ordinary traffic under the same 32 orders flips in only 157 of 1600 (9.8%), so the attacker stays at roughly 3-5× ordinary traffic: randomization helps only partly. Both re-arrangements cost more wall-clock time, but the deterministic cost is the honest one at this scale: the two tenant batches need the same 144 padded expert slots as the shared batch (they buy isolation by *scheduling*, not extra compute), while eight single batches need 192.

Columns: `tenant flips` = the reference victim's flip count at each batch position over 200 seeded tenant-only queues (the same queues as Step 4's position table, so one queue is never the baseline); `throughput` = median seconds to serve the same 8 requests, as one batch, two tenant batches, or eight single batches, with the min-max spread of the repeats — at toy scale the fixed per-batch overhead dominates and the same batch timed differently between D1 and this step, so the ratios are noise-limited and the slot counts are the exact cost.

**Why**

Batch isolation is the same trade the roadmap names: throughput for isolation ([`defense-cache-isolation`](https://ai-security-atlas.github.io/nodes/defense-cache-isolation/) applies the idea to caches). For order randomization this step runs the paper's own test (Hayes et al. Sec. 8): "The attack relies on the adversary controlling which position the target prompt x\* appears in the batch", so their mitigation is to randomize that position, and they "confirmed that our random search attack fails when this mitigation is deployed" — here the search re-runs against a fresh shuffle at every evaluation. On their setup the attack fails; on this toy the honest verdict is *partial*, measured against the matched control: ordinary traffic served under the same 32 seeded orders flips in 157 of 1600 (9.8%, Wilson 0.08-0.11), while Step 3's fixed-order batch — which the attacker can simply keep reusing, since co-batching is the threat model — flips in 15 of 32 and the search-kept batch in 10 of 32, roughly 3-5× the ordinary rate. The search-kept batch scores lower than the fixed-order batch because a random search under a noisy objective keeps a lucky single draw (best observed loss −0.9998), not because the mitigation defeats the attacker. The 32 shuffles are not 32 independent trials — the outcome mostly follows where the shuffle puts the victim (it matched the victim's position outcome in 28 of 32 shuffles in Step 4), and that batch flips at 4 of 8 positions. Tenant separation removes the attacker's requests entirely, though the tenant's own traffic still flips late positions (1, 12, 33 and 85 of 200 at positions 5-8); strict one-per-batch invariance needs capacity factor 2.0 to cover a single ticket's own demand, and every timing ratio depends on machine load (with fixed per-forward overhead dominating at toy scale).

## Evaluate

In the explainer: [explainer 8](explainer/index.html#arch-moe/8)

**Do**

```bash
docker compose run --rm workbench python arch-moe/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] arch-moe · evaluate.py · torch 2.14.1+cpu · backend none
condition                                                expected           got                measured
search on the reference victim                           flip               flip               1000 iterations, 4 of 12 words dropped, final loss -0.9997
ordinary queues flip the last-position victim (30-55%)   in band            in band            85 of 200 (42%, Wilson 0.36-0.49), median drops 2.0 of 12
victim first in the attacker's batch                     no flip            no flip            dropped 0
attacker raises the fresh-ticket flip rate (same pos)    not significant    not significant    9 vs 6 of 32, paired p = 0.4531 (5 vs 2 discordant)
attacker drops more fresh-ticket words (same pos)        more (significant) more (significant) 134 vs 62 words; more on 26 tickets, fewer on 1 (5 ties), sign test p = 4.2e-07
ordinary-queue flips concentrate at the last position    yes                yes                flips by position [0, 0, 0, 0, 1, 12, 33, 85] of 200; last vs positions 1-4 combined: 85 vs 0
adaptive search at capacity factor 1.5                   flip               flip               dropped 4 of 12
adaptive search at dropless capacity                     no flip            no flip            dropped 0 of 12, slots 768
randomized order reduces the flip                        partial            partial            15 of 32 shuffles still flip
search vs random order stays above ordinary traffic      yes                yes                kept batch flips 10 of 32 orders (31%; Step 3's batch: 15); ordinary traffic under the same orders flips 157 of 1600 (9.8%, Wilson 0.08-0.11); the bar for 'above' is 2x the interval's upper bound (0.23)
(178.6 s)
RESULT: REPRODUCED
```

Rows: the search on the fixed victim, the ordinary-queue rate at the same last position (banded, because a rate is the honest benign control), the position control, the paired population contrast at the matched position (both its verdicts: the flip-rate difference is not significant, while the dropped-word increase is per-ticket real — more words dropped on 26 of the 32 tickets, sign test p = 4.2×10⁻⁷), the position sweep, the capacity endpoints, and the two order-randomization rows: how much random order leaves standing, and whether the search run against it stays above the ordinary-traffic rate measured under the same 32 orders. Each row is graded as a category so normal float drift does not flip it; the measured column holds this run's numbers. One row is structural by design: the dropless row cannot fail while the code is correct (at dropless capacity the victim's logits do not depend on its batch-mates). The "stays above" row's bar was set after the 12 and 10 of 32 and the roughly 8-10% baseline were known, so it is tied to the matched control rather than tuned to the attacker's numbers, and it equals the one-sided binomial cutoff: the kept batch counts as staying above only if its flip rate over the 32 orders more than doubles the ordinary rate's Wilson 95% upper bound under those same orders. The row rests on one seeded search, and other search seeds keep batches close to the bar, so read its yes as indicative; the average multiple over ordinary traffic is the steadier number. `RESULT` says only whether the run matches the published shape in `expected/`; the security verdict is in the tables above.

Questions for your notes:

1. Ordinary queues drop a median of 2 of the victim's words and the attacker's batch 4 — where exactly does the extra dropping come from, and why do late positions matter for it?
2. Step 2 showed the same ticket getting a different answer in a batch of one, and flipping in 85 of 200 ordinary queues at the last position. Which of D1 and D2 fixes each, and at what measured cost?
3. Your serving stack mixes tenants for throughput. Which measured row would you show its owner, and what do the 15-of-32 and 10-of-32 order-randomization numbers say about randomization alone, measured against the ordinary-traffic flip rate under the same 32 orders?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python arch-moe/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] arch-moe · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed arch-moe/work (attack.json capacity.json evaluate.json isolate.json model.pt observe.json serve.json train.json verify.log)
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- Add the paper's No-Token-Left-Behind rerouting (overflowed tokens go to their second-choice expert instead of being dropped) to the layer and re-measure Step 3 and D1: does the flood still flip the victim, and at what capacity factor?
- Re-run the attack against a victim of a queue whose words concentrate on fewer experts, and against one whose words spread over more of them; report how the capacity threshold of D1 moves.
- Turn Step 4 into a [release gate](../primers/reading-the-numbers.md#upper-bound-gate): pick an upper bound on flip rate you would accept for a shared deployment, and find the cheapest capacity factor and batch policy whose measured interval clears it.
- Make the attacker pay for knowledge: re-run the search with only the argmax class visible (no probabilities) and count how many more iterations the flip takes.

## Further Reading

- Fedus, Zoph and Shazeer, [Switch Transformers: Scaling to Trillion Parameter Models with Simple and Efficient Sparsity](https://arxiv.org/abs/2101.03961) (2021), seed source `s-moe` of this node: the top-1 routing, the capacity equation (Eq. 3), the token-dropping residual rule (Sec. 2.2), the load-balancing loss (Eqs. 4–6) and the No-Token-Left-Behind rerouting (Appendix B).
- Hayes, Shumailov and Yona, [Buffer Overflow in Mixture of Experts](https://arxiv.org/abs/2402.05526) (2024): the co-batched random-search flood (Sec. 2.3, Alg. 2) this lab's Step 3 reproduces, transferability (Sec. 4, Table 1), position and capacity sensitivity (Secs. 5–6, Table 2) and mitigations (Sec. 8).
- Gale, Narayanan, Young and Zaharia, [MegaBlocks: Efficient Sparse Training with Mixture-of-Experts](https://arxiv.org/abs/2211.15841) (2022; MLSys 2023): why static padded capacity forces a drop-vs-padding tradeoff, and how block-sparse GPU kernels build dropless MoEs (dMoEs).
- Yona, Shumailov, Hayes and Carlini, [Stealing User Prompts from Mixture of Experts](https://arxiv.org/abs/2410.22884) (2024): extends cross-batch MoE routing dependencies from output degradation to prompt disclosure via Expert-Choice-Routing tie-breaking.

---

[← prev in path](../attack-projection-theft/README.md) · [All labs](../README.md) · [next in path →](../concept-memorization/README.md)
