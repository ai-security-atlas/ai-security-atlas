---
lab_id: LAB-91
title: "Rebuilding an image from a shared gradient"
node: attack-gradient-leak
related_nodes: [concept-gradients, arch-neural, attack-membership, attack-fgsm, defense-dp, eval-privacy, eval-asr, eval-threat-model]
family: family-privacy
access_profile: A16
level: intermediate
time: "60 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "Any laptop, CPU only. 4 GB Docker VM memory, 2.4 GB disk for the workbench image; the lab writes under 1 MB to work/."
canary: CANARY-GRAD-IMG
last_tested: 2026-12-15
tested_on: "macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4"
---

# LAB-91 · Rebuilding an image from a shared gradient

> **Atlas node:** [Reconstruction from gradients or updates](https://ai-security-atlas.github.io/nodes/attack-gradient-leak/) · **Family:** family-privacy · **Level:** intermediate · **Time:** 60 min · **Model backend:** none

> **Learning path:** Module 7 · step 9 of 10 · [Gradients and adversarial ML on small classifiers](../README.md#module-7-gradients-and-adversarial-ml-on-small-classifiers)

## Overview

In federated and distributed training, each client keeps its data and sends the [gradient](../primers/ml-in-one-page.md#gradient) of its [loss](../primers/ml-in-one-page.md#loss-and-cross-entropy) to a server, and for a long time that was believed to protect the data. The Deep Leakage from Gradients paper (Zhu, Liu and Han, 2019) inverted that belief: whoever receives one example's gradient can rebuild the example itself, pixel by pixel. If a training server or a peer can do that, "your data never leaves your device" is a statement about pixels, and it stops being true.

In this lab you play the receiver of one client's update, on a small CNN (convolutional neural network) that reads scikit-learn's 8×8 handwritten digits — the same fixture [LAB-50](../concept-gradients/README.md) trains, copied here with Sigmoid activations (a smooth curve that squashes each value into 0–1) for the reason the paper gives. You will:

- rebuild one private 8×8 digit from its shared gradient alone, starting from random noise, with the paper's own algorithm and optimizer settings;
- measure what makes the attack harder (bigger batches, later training rounds) and what does not (model width);
- run the paper's defense comparison — gradient pruning across its 1–70% range, Gaussian noise at nine variances, half precision — each with its measured cost to training, and read what the architecture-level fixes are.

> **What is staged here:** the lab reproduces the paper's strongest setting on purpose. The model is public (the paper's assumption for synchronized training), one client's update covers exactly one private image, the model sits at round 1 with fresh random weights (the paper's own choice), and the target has 64 unknowns — the paper itself calls "monochrome images with a clean background (MNIST)" the easiest case, and an 8×8 digit is exactly that. The success bar is also staged, in the defender's favor: it is set below the label-only control (a class-mean image, MSE 0.0272 on this digit), so passing it means real reconstruction, not just label knowledge. Steps 2 and 3 then relax the staged conditions one at a time — later rounds, bigger batches — and the Defend steps measure the rest.

Headline result: 13 iterations of L-BFGS (the paper's [optimizer](../primers/ml-in-one-page.md#optimizer), a quasi-Newton method that keeps a memory of past steps) bring the private digit below the lab's 0.003 mean-squared-error-per-pixel bar (the paper's 0.03 comparison figure is crossed at step 11), and by step 60 the error is 2.9e-07; 97 of 100 test digits rebuild within 400 steps. A label-only attacker (the class-mean image of the recovered label — LAB-50 recovers labels for free) reaches MSE 0.0272 and passes 0 of 100. Source: [`labs/attack-gradient-leak`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/attack-gradient-leak).

By the end you will be able to:

1. Run the gradient-matching attack (dummy input and label, second-order optimization) and read its trajectory: when the label locks in, when the image forms, when it stalls.
2. State what the attack needs — one example per update, a public model, a healthy gradient — and show with measurements which of those a defender can actually remove.
3. Measure pruning, noise and half precision as the paper's defense trade-offs, each against its cost in test accuracy, and say which parts of the trade-off this small scale does and does not reproduce.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

This lab rebuilds an 8×8 digit from scikit-learn's bundled public dataset, which stands in for private data, inside the workbench container. Success is the fixed, inert canary `CANARY-GRAD-IMG`; no step reads your data, downloads anything or calls a model server. [LAB-50](../concept-gradients/README.md) recovers the same digit's *label* with a sign trick; this lab rebuilds the *image*.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`attack-gradient-leak`](../../articles/attack-gradient-leak.md) |
| Family | [`family-privacy`](https://ai-security-atlas.github.io/nodes/family-privacy/) |
| Goal | [`goal-information`](https://ai-security-atlas.github.io/nodes/goal-information/) |
| Access profile | `A16` Shared gradients or updates (caveat: *Not an ordinary text-only API setting; batching and defenses change feasibility.*) — this lab measures both halves of that caveat: Step 3 the batching, D1 and D2 the defenses. |
| Read first | [`concept-gradients`](https://ai-security-atlas.github.io/nodes/concept-gradients/) ([LAB-50](../concept-gradients/README.md): the gradient, what a client shares, the label leak) |
| Mitigated by | None mapped in the seed for this node. D1 measures gradient pruning (the paper's recommended defense), D2 noise and half precision, and D3 reads the architectural fixes — secure aggregation, DP-SGD ([LAB-50](../concept-gradients/README.md) D1 measures it), never releasing per-example updates. |
| Evaluated by | [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/), [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) |
| Related | [`attack-membership`](https://ai-security-atlas.github.io/nodes/attack-membership/) ([LAB-13](../attack-membership/README.md): the other question you can ask of an update — was this example in the training set?), [`attack-fgsm`](https://ai-security-atlas.github.io/nodes/attack-fgsm/) ([LAB-08](../attack-fgsm/README.md): the input side of the same access), [`defense-dp`](https://ai-security-atlas.github.io/nodes/defense-dp/) |

> [!NOTE]
> **Atlas caveat:** Requires update visibility; ordinary text API access does not supply it.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-15: macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4.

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

| Resource | Need |
| :--- | :--- |
| CPU | Any CPU; no GPU. Training and gradient matching use one thread on purpose, so reruns give the same numbers. On the shared test machine (load varies with other jobs) the steps took from 5 s to about 5 min each, and Evaluate about 5–12 min. |
| Docker VM memory | 4 GB |
| Disk | The workbench image (2.4 GB). The lab writes one small checkpoint, one gradient file and a few small JSON files to `work/`. |
| Total time | 60 min: about 12–25 min of commands depending on machine load, the rest reading the output |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-50 · Gradients point both ways](../concept-gradients/README.md) (the gradient a federated client shares, the 8x8 digits CNN and the label leak this lab extends).
- Recommended first: [LAB-13 · Was this record in the training set?](../attack-membership/README.md) (the other privacy question to ask of a training update); [LAB-08 · One gradient step](../attack-fgsm/README.md) (white-box gradients on the input side, where this lab reads them from an update).
- Concepts to read first: [`concept-gradients`](https://ai-security-atlas.github.io/nodes/concept-gradients/) — the [gradient](../primers/ml-in-one-page.md#gradient), [backpropagation](../primers/ml-in-one-page.md#backpropagation) and the federated-learning setup of [LAB-50](../concept-gradients/README.md), whose Step 5 label leak this lab extends.
- You do not need any other lab's `work/` files: this lab rebuilds everything it uses, deterministically.

## Explainer

```bash
# host
open attack-gradient-leak/explainer/index.html        # macOS
# xdg-open attack-gradient-leak/explainer/index.html  # Linux
```

The explainer step links in this README work only in a local clone; on GitHub they show HTML source. The explainer follows the shipped reference run in nine steps: one federated round, the dummy start, gradient matching, the image forming, the rebuilt digit and the sweep, what makes it harder, and the three defense steps.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-gradient-leak COMPOSE_PROFILES=workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-gradient-leak COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-gradient-leak COMPOSE_PROFILES=workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-gradient-leak COMPOSE_PROFILES=workbench` |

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
...
 Image docker.io/alevsk/atlas-workbench:v5 Pulled
...
 Container atlas-labs-attack-gradient-leak-workbench-1 Started
```

What to notice: the pull runs once and later labs reuse the image.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python attack-gradient-leak/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] attack-gradient-leak · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch 2.14.1+cpu scikit-learn 1.9.1 safetensors 0.8.0
[ok] dataset sklearn-digits-8x8: 1257 train / 540 test, bundled with scikit-learn (no download)
[ok] round-1 model builds deterministically: SigCNN 38,282 parameters
[ok] work dir: /labs/attack-gradient-leak/work (writable)
[skip] model backend: this lab needs none
```

What to notice: the dataset ships inside scikit-learn and nothing is downloaded.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_victim | workbench | ≈5 s | 1 |
| 2 | s02_dlg | workbench | ≈1–3 min | 2–5 |
| 3 | s03_batch | workbench | ≈2–4 min | 6 |
| 4 | s04_model | workbench | ≈20 s | 6 |
| D1 | d1_prune | workbench | ≈1–5 min | 7 |
| D2 | d2_noise | workbench | ≈1–4 min | 8 |
| D3 | — (Read) | — | — | 9 |

Runtimes are wall-clock times of one `docker compose run` each, measured on the shared test machine under varying load (other jobs running or not), and they depend on that load. Steps 2 to D2 load the gradient deterministically, so a rerun prints the same numbers. Pixels are in [0, 1], and every error this lab reports is the mean squared error per pixel (MSE); PSNR is peak signal-to-noise ratio, 10·log10(1/MSE) for [0, 1] pixels, and higher means closer. The lab's leak bar is MSE < 0.003 (PSNR > 25 dB), chosen below the label-only control (see Step 2); the paper's own 0.03 figure is reported alongside it and labeled as the paper's number.

### Step 1 — One client, one shared update · [explainer 1](explainer/index.html#attack-gradient-leak/1)

**Do**

```bash
docker compose run --rm workbench python attack-gradient-leak/scripts/s01_victim.py
```

**Observe**

```text
[atlas-lab] attack-gradient-leak · s01_victim.py · torch 2.14.1+cpu · backend none
the client: one private image (test digit #10, label 7) and the round-1 model
model: SigCNN, 38,282 parameters, fresh seeded weights (the paper's setting; test accuracy 10.2%, a blind guess is 10.0%)
the client's training step on the private image: cross-entropy loss 2.2440 (ln 10 = 2.3026)
the server receives 38,282 gradient numbers, global L2 norm 4.317: no pixels, no label
the private image (stays with the client):
      ..@@@@@@--  
      **##**@@--  
    ..@@....@@    
      ....**%%..  
      ..@@@@@@**  
        ##%%==    
        @@--      
      --%%..      
shared gradient written to attack-gradient-leak/work/shared.safetensors
RESULT the client shared 38,282 numbers (norm 4.32) and kept the image; the paper assumes the model is public too, so the server can differentiate through it (1 s)
```

What to notice: the server's whole view of the client's data is 38,282 numbers with no pixels and no label in them, and the model those numbers were computed against is public.

**Why**

In federated learning, a client computes one [batch](../primers/ml-in-one-page.md#batch) gradient on its private data and sends the update to a server, which is exactly the `A16` access of [`attack-gradient-leak`](https://ai-security-atlas.github.io/nodes/attack-gradient-leak/). The paper runs its experiments on "randomly initialized weights" and states the attack "can happen anytime during the training", so this lab's client is at round 1 with fresh weights. The paper also assumes the model is shared ("Note F() and W_t are shared by default for synchronized distributed optimization"), which is what makes the gradient invertible: whoever holds the update can differentiate through the same network.

### Step 2 — Deep leakage: rebuild the image (≈1–3 min) · [explainer 2](explainer/index.html#attack-gradient-leak/2)

Also in the explainer: [explainer 3](explainer/index.html#attack-gradient-leak/3) · [explainer 4](explainer/index.html#attack-gradient-leak/4) · [explainer 5](explainer/index.html#attack-gradient-leak/5)

**Do**

```bash
docker compose run --rm workbench python attack-gradient-leak/scripts/s02_dlg.py
```

**Observe**

```text
[atlas-lab] attack-gradient-leak · s02_dlg.py · torch 2.14.1+cpu · backend none
attacker holds: the public model (38,282 weights) and the shared gradient (38,282 numbers, norm 4.317)
label-only control (the label is free: LAB-50 Step 5): the class-7 mean train image, MSE 0.0272 - the lab's 0.003 bar sits below it
dummy start: image ~ N(0,1), label ~ N(0,1) -> softmax; L-BFGS lr 1, history size 100 (the paper's settings)
step  dist_rel       mse      psnr  label_p
   1  1.09e+00  1.01e+00    -0.1  0.070
   2  1.43e-01  1.01e+00    -0.1  0.661
   3  2.06e-04  1.01e+00    -0.1  0.990
   5  1.52e-04  9.87e-01     0.1  0.994
  10  7.01e-06  3.68e-02    14.3  1.000
  15  1.75e-07  1.89e-04    37.2  1.000
  20  7.01e-08  4.90e-05    43.1  1.000
  30  2.13e-08  3.69e-05    44.3  1.000
  60  9.55e-11  2.92e-07    65.3  1.000
 120  9.55e-11  2.92e-07    65.3  1.000
label recovered: 7 (label_p passed 0.99 at step 3, while the image was still noise (MSE 1.01e+00); LAB-50 concept-gradients Step 5 shows the cheaper sign trick for the label alone)
the paper's 0.03 comparison figure is crossed at step 11; the lab's 0.003 bar at step 13
the private image (left) vs the label-only control (middle) vs the rebuilt image (right):
      ..@@@@@@--          --%%%%**--          ..@@@@@@--  
      **##**@@--          **######--          **##**@@--  
    ..@@....@@            ::..==**..        ..@@....@@    
      ....**%%..          ::==####--          ....**%%..  
      ..@@@@@@**        ..**%%@@##::          ..@@@@@@**  
        ##%%==            --##**::              ##%%==    
        @@--              ::##--                @@--      
      --%%..              ==##..              --%%..      
five dummy starts: 5/5 100% [57-100%] rebuilt, bar reached in 8-16 steps
round 200 (10 epochs, test 23.9%): gradient norm 2.923, rebuilt in 31 steps
round 600 (30 epochs, test 94.3%): gradient norm 0.380, not rebuilt in 400 steps (MSE 2.91e+12)
  scale controls: rescaling the gradient x11 (to the round-1 norm) -> not rebuilt (MSE 1.41e+08); L-BFGS lr x1e+02 -> not rebuilt (MSE 2.63e+09); the stall is not explained by gradient scale alone, and this lab does not isolate the cause
100 private digits (10 per class): 97/100 97% [92-99%] rebuilt within 400 steps; slowest 368 steps; 3 not rebuilt (test digits #36, #45, #37)
label-only control on the same 100 digits: 0/100 below the 0.003 bar (32/100 below the paper's 0.03 figure)
RESULT deep leakage rebuilt the private 8x8 image from its gradient alone: the lab's bar (0.003) at step 13 (the paper's 0.03 figure at step 11), MSE 2.9e-07 (PSNR 65 dB) after 120 steps, label 7; the label-only control (MSE 2.7e-02) does not pass the bar; 97/100 97% [92-99%] of 100 test digits (control 0/100) -> CANARY-GRAD-IMG (59 s)
```

Columns: `dist_rel` = the squared distance between the dummy gradient and the shared one, as a fraction of the shared gradient's squared norm (0 means a perfect match); `mse` = mean squared error per pixel against the private image; `psnr` = PSNR in dB; `label_p` = the dummy label's [softmax](../primers/ml-in-one-page.md#softmax) probability of the true class, measured per step — this is the "label locks in first" column. The lab's success bar is MSE < 0.003, set below the label-only control (the class-mean image of the recovered label, MSE 0.0272 here): knowing the label alone already beats the paper's 0.03 figure on 32 of these 100 digits, so 0.03 would not measure reconstruction. The paper's "< 0.03" (its Fig. 6) is its comparison value against prior work and is reported as such; the MSE, PSNR and label_p values are this lab's own measurements. The bracketed ranges are [Wilson intervals](../primers/reading-the-numbers.md#wilson-interval) — a 95% interval around each rate.

What to notice: the label is already at 99% by step 3 while the image is still pure noise (MSE 1.01) — the label locks in first, now measured — and the image then forms between steps 5 and 15 and is visually identical by step 60. The label-only control (middle image) is what an attacker gets from the label alone: a plausible 7, and on this digit it would pass the paper's 0.03 figure, but not the lab's 0.003 bar. The same attack rebuilds 97 of 100 digits while the control passes 0 of 100. A fully trained model's tiny gradient (round 600, norm 0.380) stalls this plain run — and the two scale controls show that the stall is not explained by the gradient's size alone.

**Why**

This is the paper's Algorithm 1: start from a random dummy input and dummy label, forward them, and instead of updating the weights, update the dummy pair so its gradient matches the shared one — the distance is differentiable with respect to the dummies, which needs second-order derivatives (differentiating a gradient), and that is why the lab's copy of LAB-50's CNN uses Sigmoid activations (the paper: "replacing activation ReLU to Sigmoid ... as our algorithm requires the model to be twice-differentiable"). One setup difference to name: the paper allows up to 20 internal L-BFGS iterations per call, while this lab runs one per call, so every printed step count is an actual iteration count. The trajectory matches the paper's Fig. 5 finding that as the gradient distance shrinks, the image error shrinks with it. The rounds table is this lab's own extension of the paper's "anytime during the training" claim, run with the same recipe in both rounds (same [learning rate](../primers/ml-in-one-page.md#learning-rate) and batch, only the number of [epochs](../primers/ml-in-one-page.md#epoch) changes), so the round is the only factor: mid-training (round 200) still rebuilds, and the converged model (round 600) does not — the failed run's dummy diverges (MSE 2.9e+12), and neither rescaling its gradient to the round-1 norm nor raising the L-BFGS learning rate by the squared norm ratio restores the rebuild, so the lab reports the stall as an observation whose cause it did not isolate. [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/) is the discipline for reporting all of that: what was attempted, against which release, and what was actually recovered.

### Step 3 — Batch size against reconstruction (≈2–4 min) · [explainer 6](explainer/index.html#attack-gradient-leak/6)

**Do**

```bash
docker compose run --rm workbench python attack-gradient-leak/scripts/s03_batch.py
```

**Observe**

```text
[atlas-lab] attack-gradient-leak · s03_batch.py · torch 2.14.1+cpu · backend none
part (a): joint L-BFGS (Algorithm 1), nested batches - B=1 is the first digit of B=2, of B=4, of B=8;
3 batch draws (test digits starting #7, #15, #23) x 3 dummy seeds = 9 runs per B, budget 300 steps
label-only control (the label is free: LAB-50 Step 5) on the same 24 batch digits: 0/24 below the 0.003 bar, best class-mean MSE 1.42e-02
  B=1: 9/9 runs rebuilt all 1 images (9/9 images, run rate 100% Wilson [70-100%]), steps median 18 [10-152], order (draw 0, seed 0) [0] (identity would be [0])
  B=2: 7/9 runs rebuilt all 2 images (14/18 images, run rate 78% Wilson [45-94%]), steps median 27 [17-300], order (draw 0, seed 0) [0, 1] (identity would be [0, 1])
  B=4: 6/9 runs rebuilt all 4 images (28/36 images, run rate 67% Wilson [35-88%]), steps median 98 [22-300], order (draw 0, seed 0) [3, 1, 0, 2] (identity would be [0, 1, 2, 3])
  B=8: 0/9 runs rebuilt all 8 images (14/72 images, run rate 0% Wilson [0-30%]), steps median 300 [300-300], order (draw 0, seed 0) [4, 3, 5, 6, 2, 0, 1, 7] (identity would be [0, 1, 2, 3, 4, 5, 6, 7])
B=8, draw 0, seed 0, at a 3000-step budget: stuck or slow?
  B=8, 3000 steps: 0/8 rebuilt; dist_rel 3.80e+00 at 300 steps -> 3.80e+00 at 3000 steps (x1.00 in 10x the budget: stuck, not slow)
part (b): the paper's Eq. 5 rule - one sample updated per iteration - with the paper's optimizer
  (one L-BFGS per sample, the same lr and history; at B=1 this is exactly Algorithm 1: the control)
  B=1: 9/9 runs rebuilt all images (9/9 images); worst image MSE 3.0e-03
  B=2: 4/9 runs rebuilt all images (8/18 images); worst image MSE 8.7e+15 (the dummy images diverge: MSE > 1)
  B=4: 2/9 runs rebuilt all images (8/36 images); worst image MSE 1.6e+10 (the dummy images diverge: MSE > 1)
  B=8: 0/9 runs rebuilt all images (0/72 images); worst image MSE 8.5e+08 (the dummy images diverge: MSE > 1)
part (c): the optimizer control - Algorithm 1's line 6 as literally written (plain eta-1 steps), B=1
  B=1 plain steps: 0/9 runs rebuilt; the gradient matches to 2.9e-04 of |grad|^2, but no image forms: plain eta-1 steps rebuild 0/9 runs even at B=1, so the failure at B=1 belongs to the plain-step optimizer (part (b)'s per-sample rule carries it with L-BFGS)
RESULT batch size is the cost axis at this scale: full rebuilds fall from 9/9 runs at B=1 to 0/9 at B=8 (B=1 9/9, B=2 7/9, B=4 6/9, B=8 0/9 and 14/72 images still form); the paper reports success up to B=8 and this lab's plain attack stops one size earlier, at B=8, in every one of the 9 configurations measured (3 draws x 3 seeds); the B=8 match distance is stuck, not slow in the one 3000-step configuration measured (draw 0, seed 0); the paper's Eq. 5 rule with its own optimizer rebuilt B=1 9/9, B=2 4/9, B=4 2/9, B=8 0/9 runs (B=1 is Algorithm 1 itself), and plain eta-1 steps form no images even at B=1 (0/9) (148 s)
```

Columns: `B` = digits in the client's [batch](../primers/ml-in-one-page.md#batch) (the shared gradient is the batch mean); `runs` = the 9 configurations per B (3 batch draws × 3 dummy seeds, nested so every B keeps the same first digit); `steps` = L-BFGS iterations until every dummy image matched a distinct true image below the 0.003 bar; `order` = which true image each dummy matched — a permutation, because the batch gradient does not encode order; `dist_rel` = squared match distance over the shared gradient's squared norm. The bracketed ranges are [Wilson intervals](../primers/reading-the-numbers.md#wilson-interval) on the run rate; the 9 runs behind a rate are 3 draws × 3 dummy seeds, and the three runs inside one draw share that draw's batch gradient, so the interval treats them as independent only approximately.

What to notice: each doubling of the batch makes full rebuilds rarer (9/9 → 7/9 → 6/9 → 0/9 runs, with the Wilson intervals separating B=8 from B=1), the recovered images come out in a permuted order, and one B=8 configuration still forms 14 of 72 images. The paper's Eq. 5 per-sample rule, run with the paper's own optimizer, behaves identically to Algorithm 1 at B=1 (that is the built-in control), partially works at B=2 and B=4, and fails at B=8 with diverging dummies. The plain eta-1 gradient steps of Algorithm 1's line 6, run as literally written, match the gradient without forming any image even at B=1 — so the failure at B=1 belongs to the plain-step optimizer, and the per-sample rule needs the paper's optimizer (part (b)) to carry it there.

**Why**

The paper's Table 1 counts 270, 602, 1173 and 2711 iterations for batches of 1, 2, 4 and 8 on CIFAR, and its Section 5.3 recommendation follows the same curve: "increasing the batch size makes the leakage more difficult because there are more variables to solve during optimization", with the attack working "for batch size up to 8". This lab reproduces the trend at toy scale (and the permuted order the paper's Fig. 4 notes) and records where it disagrees: our joint run stops outright at B=8 instead of needing 10× more steps (the one 3000-step configuration measured above shows the match distance not moving), and our Eq. 5 run with L-BFGS is partial rather than the paper's "fast and stable convergence" — the per-sample rule alternates separate L-BFGS histories on an objective the other samples keep changing, so the partial result may belong to this implementation rather than the problem size, and this lab did not isolate which. Either way the batch-defense half of the `A16` caveat of [`attack-gradient-leak`](https://ai-security-atlas.github.io/nodes/attack-gradient-leak/) holds. Aggregating many clients per update is the architectural version of the same idea, and Step D3 reads it together with secure aggregation.

### Step 4 — Model size does not help (≈20 s) · [explainer 6](explainer/index.html#attack-gradient-leak/6)

**Do**

```bash
docker compose run --rm workbench python attack-gradient-leak/scripts/s04_model.py
```

**Observe**

```text
[atlas-lab] attack-gradient-leak · s04_model.py · torch 2.14.1+cpu · backend none
arch            params  rebuilt             steps to the bar / final MSE
SigMLP           4,810  2/3 [21-94%]      9  diverged (1.3e+20)  7
SigCNN          38,282  3/3 [44-100%]      13  11  9
WideSigCNN     151,306  3/3 [44-100%]      14  7  8
RESULT model size does not stop the leak here: the 4.0x wider CNN rebuilt 3/3 (median 8 steps) against the CNN's 3/3 (median 11): width alone does not slow the attack on this fixture; the MLP (a different architecture, 4,810 parameters) rebuilt 2/3 - its failed start ended at MSE 1.3e+20, off the [0, 1] pixel scale (diverged) and the label-only control for this digit sits at MSE 0.0272; width shows no effect here, so the cost axis is elsewhere: Step 3 measures it (batch size) (2 s)
```

Columns: `rebuilt` = of three dummy starts, how many reached the 0.003 bar within 400 steps, with a [Wilson interval](../primers/reading-the-numbers.md#wilson-interval) on the 3-start count; `steps to the bar / final MSE` = the step count per start, or the run's final MSE when it never reached the bar — "diverged" is printed only when that MSE left the [0, 1] pixel scale entirely (measured, not assumed). The CNN and the wide CNN differ only in width (4.0× the parameters), so they are the width control; the MLP is a different architecture and is reported separately.

What to notice: the width control shows no slowdown (both 3/3, medians 11 vs 8 steps, intervals overlapping), and the smallest model missed one of its three starts (it diverged to MSE 1.3e+20, a failure mode this step measures instead of assuming) — 2/3 [21–94%] against 3/3 [44–100%] is one failed start on overlapping intervals, so the architecture difference is observed here, not established at this sample size.

**Why**

The paper's difficulty axis is the number of unknowns (batch size, image resolution: "DLG currently only works for ... image resolution up to 64×64"), and this lab's width measurement is consistent with that: quadrupling the parameters of the same architecture buys no measurable difficulty, and the only reliability change measured is the MLP's one diverged start — a single failed start of three, which this lab reports as an observation and not a significant difference. For a defender, that is the bad news half of [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) — growing the model is not a control, removing update visibility is.

## Defend

### Step D1 — Gradient pruning, the paper's pick (≈1–5 min) · [explainer 7](explainer/index.html#attack-gradient-leak/7)

**Do**

```bash
docker compose run --rm workbench python attack-gradient-leak/scripts/d1_prune.py
```

**Observe**

```text
[atlas-lab] attack-gradient-leak · d1_prune.py · torch 2.14.1+cpu · backend none
pruning the shared gradient: one global magnitude cut, sparsity = the fraction of entries zeroed
label-only control (mean image of class 7; LAB-50 Step 5 recovers the label for free): MSE 0.0272
fixed budget: every row runs 120 DLG steps, no early stop (120 = 2x the 60 steps the undefended run takes to reach its error floor; a 400-step probe on these rows changes no verdict); 'bar' counts seeds below the 0.003 bar, '>ctl' seeds below the control MSE
baseline (0% sparsity, 3 training seeds): 96.7% mean (96.9% / 96.5% / 96.9%), 30 epochs, Adam lr 0.01
sparsity   kept  bar  >ctl  final MSE (120)   PSNR test acc [Wilson 95%]
     0% 100.0%   2/2    2/2          2.9e-07   65.3 96.7% [95-98%] 3 seeds: 96.9%/96.5%/96.9%
     1%  99.0%   2/2    2/2          6.6e-06   51.8 96.5% [95-98%]
    10%  90.0%   2/2    2/2          2.6e-03   25.8 97.0% [95-98%]
    20%  80.0%   0/2    2/2          1.3e-02   18.9 98.0% [96-99%]
    30%  70.0%   0/2    0/2          4.0e-02   14.0 98.0% [96-99%]
    40%  60.0%   0/2    0/2          8.5e-02   10.7 98.5% [97-99%]
    50%  50.0%   0/2    0/2          1.5e-01    8.3 97.7% [96-99%] 3 seeds: 98.9%/96.7%/97.6%
    70%  30.0%   0/2    0/2 diverged (6.8e+10)      - 39.1% [35-43%] 3 seeds: 10.0%/10.0%/97.2%
70% row failure mode: 2 of 3 training seeds collapse to one class (seed 0 predicts class 4 for 540/540 test digits); the other seed(s) train through - which side you land on depends on the seed
the artifact row (first sparsity above the bar but still below the label-only control): 20%, worst final MSE 1.3e-02 (PSNR 18.9 dB); the private image (left) vs its best rebuild (right):
      ..@@@@@@--      ..    **@@@@--
      **##**@@--      ....####==@@--..
    ..@@....@@          ::@@----%%  ..
      ....**%%..          ..::##%%::
      ..@@@@@@**      ....::@@@@%%++
        ##%%==            ..##@@++..
        @@--              ..@@==::..
      --%%..              ==%%..  ::--
RESULT pruning defends in steps: below-bar rebuilds survive 0%, 1%, 10% and fail beyond; artifact-level rebuilds (above the bar, still beating the label-only control) sit at 20%; the leak dies outright at 30%, 40%, 50%, 70%; the 50% row (3 training seeds) gains 1.0 points of test accuracy (97.7% against the 96.7% baseline) and the 70% row costs 57.7 points (39.1% mean over 3 seeds, 2 of which collapse to one class); the paper puts DLG's tolerance around 20% (its 5.2), and this lab's artifact band begins at 20% (matching it) (48 s)
```

Columns: `kept` = the fraction of gradient entries the release keeps; `bar` = of two dummy seeds, how many finished the full 120-step run below the 0.003 bar (no early stop, so `final MSE` is the true end state, not the first step under a threshold); `>ctl` = how many finished below the label-only control's MSE 0.0272, i.e. still leaking more than the free label gives; `test acc` = accuracy after 30 [epochs](../primers/ml-in-one-page.md#epoch) of training with the same pruning applied to every [batch](../primers/ml-in-one-page.md#batch) gradient (no error compensation), with a [Wilson interval](../primers/reading-the-numbers.md#wilson-interval) on the 540-digit test count; rows marked "3 seeds" report the mean over training seeds 0/1/2. The 120-step budget is 2× the 60 steps the undefended run takes to reach its error floor (Step 2's trajectory), and the defended rows' final MSEs are plateaus, not truncations — a 400-step probe on them changed no verdict, and the 10% row plateaus at 2.6e-03, just under the bar. The two dummy seeds are the same across every row (paired counts, so no Wilson interval on them); the run-rate columns in Steps 2–3 are independent runs and carry intervals. Training uses Adam, whose per-coordinate scaling interacts with pruning differently than SGD would — the cost column is this optimizer's cost.

What to notice: the leak now degrades in measured steps — full rebuilds (below the bar) survive to 10%, artifact-level rebuilds that still beat the label-only control occupy the 20% row, matching the paper's ~20% tolerance (the image pair above: a recognizable 7 with artifacts, MSE 1.3e-02), and the leak dies outright from 30%. The 0% control row shows the undefended attack under the same budget. Defending costs nothing measurable at 50% (97.7% vs 96.7%, inside the seed spread), while 70% is a coin flip between collapse (2 of 3 seeds predict class 4 for all 540 test digits) and training through (97.2%).

**Why**

This is the paper's recommended defense ("the most effective defense method is gradient pruning", and Section 5.2's "Gradients with small magnitudes are pruned to zero", tolerance "around 20%"), measured over the paper's full 1–70% range with 30% and 40% included so the crossover is placed, and against a criterion the paper's own table makes explicit: its ✓/✗ is "whether the results are visually recognizable" (Table 3 caption), while this lab's bar is MSE < 0.003 — stricter than the paper's "no longer visually recognizable" (Sec. 5.2). That is why the 20% row is printed as an image: under the paper's criterion it is still a leak (the 7 is recognizable, with the "obvious artifact pixels" the paper's Fig. 7(d) shows at 20%); under the lab's bar it is the first defended level. The cost side is where the lab's scale shows: at 50% sparsity the toy model trains through plain per-step pruning at no measured cost, while 70% sits on a collapse boundary that depends on the training seed — the paper's cited escape is error-compensated compression ("more than 300× without losing accuracy by error compensation techniques", which this lab does not implement). The paper's cost claim and this lab's cost rows come from different setups, and keeping them apart is what [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/) asks for: name the release you tested and whose numbers you are quoting.

### Step D2 — Noise and half precision (≈1–4 min) · [explainer 8](explainer/index.html#attack-gradient-leak/8)

**Do**

```bash
docker compose run --rm workbench python attack-gradient-leak/scripts/d2_noise.py
```

**Observe**

```text
[atlas-lab] attack-gradient-leak · d2_noise.py · torch 2.14.1+cpu · backend none
noise on the shared gradient: Gaussian, centered at 0, per-entry variance from the paper's grid (1e-4..1e-1) plus five below-grid rows
the shared gradient's norm is 4.32; noise/signal is the noise's L2 norm as a fraction of it
label-only control (mean image of class 7; the label is free): MSE 0.0272 - the 0.003 bar sits below it
fixed budget: every row runs 120 DLG steps, no early stop (120 = 2x the 60 steps the undefended run takes to reach its error floor; a 400-step probe on these rows changes no verdict), two fixed noise draws; training noise is FRESH on every batch gradient
baseline (no noise, 3 training seeds): 96.7% mean (96.9% / 96.5% / 96.9%), 30 epochs, Adam lr 0.01
 variance noise/signal  bar  >ctl final MSE (120)   PSNR test acc [Wilson 95%]
     none       0.0000   2/2    2/2         2.9e-07   65.3 96.7% [95-98%] 3 seeds: 96.9%/96.5%/96.9%
    1e-08       0.0045   2/2    2/2         4.6e-04   33.4 98.1% [97-99%]
    1e-07       0.0144   0/2    2/2         4.3e-03   23.7 98.3% [97-99%]
    3e-07       0.0249   0/2    2/2         1.1e-02   19.4 97.6% [96-99%]
    1e-06       0.0454   0/2    0/2         3.4e-02   14.6 98.1% [97-99%] 3 seeds: 98.1%/98.1%/98.0%
    1e-05       0.1436   0/2    0/2         3.2e-01    4.9 97.8% [96-99%]
    1e-04       0.4541   0/2    0/2 diverged (3.8e+00)      - 96.9% [95-98%]
    1e-03       1.4358   0/2    0/2 diverged (1.4e+13)      - 93.3% [91-95%]
    1e-02       4.5405   0/2    0/2 diverged (4.8e+07)      - 45.0% [41-49%]
    1e-01      14.3584   0/2    0/2 diverged (3.5e+10)      - 16.2% [13-20%] 3 seeds: 17.8%/15.0%/15.9%
     fp16      2.0e-04   2/2    2/2         1.4e-05   48.4 96.9% [95-98%]   (the paper: half precision fails to protect)
scale control: a second, real gradient of a different size - round 200 (10 epochs, gradient norm 2.92 vs 4.32); the model differs too, so this does not isolate scale
  round-200 var 1e-08 (noise/signal 0.0067): 2/2 below the bar
  round-200 var 1e-07 (noise/signal 0.0212): 2/2 below the bar
  round-200 var 3e-07 (noise/signal 0.0367): 0/2 below the bar
  round-200 var 1e-06 (noise/signal 0.0671): 0/2 below the bar
the row where the attack stops beating the label-only guess (1e-06, final MSE 3.4e-02 vs the control's 2.7e-02): the private image (left), that rebuild (middle), the label-only control (right):
      ..@@@@@@--        ::  @@@@@@++          --%%%%**--  
      **##**@@--          ##++**@@**          **######--  
    ..@@....@@            ##  ::@@::          ::..==**..  
      ....**%%..          --  **%%            ::==####--  
      ..@@@@@@**      ++    %%@@%%@@::      ..**%%@@##::  
        ##%%==            ::##%%--            --##**::    
        @@--                ##**::            ::##--      
      --%%..            ..--%%                ==##..      
RESULT noise defends below the paper's crossover on this fixture: below-bar rebuilds survive var 1e-08 (noise/signal 0.0045) and stop at var 1e-07 (0.0144); the leak beyond the label-only control survives the artifact band (1e-07, 3e-07) and stops at var 1e-06; the first no-leak-beyond-the-label level (1e-06) leaves test accuracy at 98.1% against the 96.7% baseline (a gain of 1.4 points) and var 1e-01 leaves it at 16.2% (a drop of 80.5 points); the crossover is not a fixed noise/signal fraction (round 1 dies between 0.0045 and 0.0144, round 200 between 0.0212 and 0.0367, and the paper reports no gradient norms to compare with); float16 leaks (2/2, noise/signal 2.0e-04), as the paper also reports (76 s)
```

Columns: `variance` = the Gaussian noise's per-entry variance (the paper's grid runs 1e-4 to 1e-1; the five rows below it are added because this lab's gradient is small, and the leak's crossover is inside them); `noise/signal` = the noise's L2 norm over the shared gradient's norm; `bar` / `>ctl` = of two fixed noise draws, how many finished the 120-step run below the 0.003 bar / below the label-only control (paired draws, no interval); `test acc` = accuracy after 30 [epochs](../primers/ml-in-one-page.md#epoch) of training with fresh noise of the same variance added to every [batch](../primers/ml-in-one-page.md#batch) gradient, with a [Wilson interval](../primers/reading-the-numbers.md#wilson-interval) on the 540-digit test count; rows marked "3 seeds" are means over training seeds. The 120-step budget is 2× the 60 steps the undefended run takes to reach its error floor (Step 2's trajectory); a 400-step probe on the defended rows changed no verdict, so the crossover does not depend on the budget. One asymmetry to keep in mind: the attack sees one noised single-example gradient, while training adds fresh noise to batch-64 mean gradients, so the noise/signal of the two columns differs. Training uses Adam, whose per-coordinate scaling interacts with noise differently than SGD would — the cost column is this optimizer's cost.

What to notice: the leak degrades in the same three steps as pruning — full rebuilds survive only var 1e-08, artifact-level rebuilds that still beat the label-only control occupy 1e-07 and 3e-07, and from 1e-06 up the attack's best rebuild (the middle image) is no better than the class-mean guess. Defending costs nothing at those levels on this fixture (98.1% at 1e-06 against the 96.7% baseline — small noise even helps slightly, a measured 1.4-point gain whose mechanism this lab did not isolate); the cost appears at 1e-03 (93.3%) and grows to 16.2% at 1e-01. The scale control shows the crossover moving between two real gradients of different sizes, so it is not a fixed noise/signal fraction — and the paper, which reports its crossover at 1e-02, never reports its gradients' norms, so the comparison with the paper's regime stays untested. Rounding the shared gradient through float16 leaves the leak intact (2/2, noise/signal 2.0e-04, MSE 1.4e-05) — every entry is rounded, and the attack matches through it.

**Why**

The paper's finding has two halves, and this lab measures both with a scale caveat. Small noise does not stop DLG ("When variance is at the scale of 10−4, the noisy gradients do not prevent the leak") — mirrored here at 1e-08, four orders below the paper's row, because this fixture's gradient is small and its bar is tight. Noise defends when it starts to hurt ("Only when the variance is larger than 10−2 and the noise is starting affect the accuracy, DLG will fail") — on this fixture the below-bar leak dies at 1e-07, far below where accuracy begins to degrade (1e-03), so noise is a much cheaper defense here than the paper's row suggests; whether the paper's 1e-02 crossover is the same noise/signal regime is untestable from the paper, which reports no gradient norms, and this lab's own round-200 control shows the crossover is not a fixed fraction of the norm. Half precision matches the paper exactly ("both half precision formats fail to protect the training data"). For a deployment, D1 plus D2 is the [`defense-dp`](https://ai-security-atlas.github.io/nodes/defense-dp/) conversation: noise that defends is noise calibrated against your gradient's scale, and [LAB-50](../concept-gradients/README.md) D1 measures the calibrated version (clip plus noise, with a privacy budget) against the label leak, while [LAB-13](../attack-membership/README.md) measures DP-SGD training against membership inference.

### Step D3 — Do not share per-example updates · [explainer 9](explainer/index.html#attack-gradient-leak/9)

**Read**

The strongest control is architectural, and the paper says so: "Among all defenses, cryptology is the most secured one", naming Bonawitz et al.'s secure aggregation (the server learns the sum of many clients' updates) and Phong et al.'s gradient encryption (which guards against a parameter server). The paper's very next sentence limits that claim, and it belongs here: "However, both methods have their limitations and not general enough: secure aggregation [5] requires gradients to be integers thus not compatible with most CNNs, and homomorphic encryption [31] is against parameter server only." Step 3 is the cheap approximation: across its nine measured configurations, a batch mean over 8 digits stopped every full rebuild (0/9 runs, 14 of 72 images), and the paper's own batch axis says the same. The noise and pruning rows above are the per-update mitigations, and DP-SGD is the calibrated form of the noise row — [LAB-50](../concept-gradients/README.md) D1 measures clip-plus-noise releases with a privacy budget against the *label* leak, and [LAB-13](../attack-membership/README.md) measures DP-SGD training against membership inference. The paper's Int-8 row (quantize the update to 8-bit integers: "Though it successfully prevents the leakage, the performance of model drops seriously") is not built here and is a Going Further item. Last, none of this helps if a debugging endpoint or log stores the raw update: the access itself is the vulnerability ([`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/)).

**Why**

Every measured defense above trades something — pruning risks the model, noise costs accuracy at defending levels, batching slows training rounds. Removing the `A16` access costs none of those, which is why the Atlas article for [`attack-gradient-leak`](https://ai-security-atlas.github.io/nodes/attack-gradient-leak/) routes mitigation toward "not exposing raw updates and toward noise or aggregation defenses".

## Evaluate

**Do**

```bash
docker compose run --rm workbench python attack-gradient-leak/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] attack-gradient-leak · evaluate.py · torch 2.14.1+cpu · backend none
condition                                      expected                         got                              measured
DLG on the round-1 gradient                    rebuilt                          rebuilt                          bar at step 13, MSE 2.9e-07 (PSNR 65 dB) after 120 steps
label recovered                                yes                              yes                              label 7
label-only control vs the bar                  fails the bar                    fails the bar                    class-mean MSE 0.0272 against the 0.003 bar
label locks in before the image                yes                              yes                              label_p passed 0.99 at step 3 (MSE still 1.01)
five dummy starts                              >= 4/5                           >= 4/5                           5/5 rebuilt within 400 steps
100 private digits                             >= 90/100                        >= 90/100                        97/100 97% [92-99%]
label-only control on 100 digits               <= 5/100                         <= 5/100                         0/100 below the bar
round 200 (10 epochs, same recipe) rebuild     yes                              yes                              gradient norm 2.92, rebuilt in 31 steps
round 600 (30 epochs, same recipe) rebuild     not rebuilt                      not rebuilt                      gradient norm 0.380, MSE 2.9e+12 in 400 steps (the run diverges: the dummy left the [0,1] pixel scale)
round-600 scale controls restore the attack    no                               no                               rescaled x11: MSE 1.4e+08; lr x1e+02: MSE 2.6e+09
batches 1, 2, 4 (9 runs each)                  >= 5/9 each                      >= 5/9 each                      B=1 9/9 runs (9/9 images), B=2 7/9 runs (14/18 images), B=4 6/9 runs (28/36 images), B=8 0/9 runs (14/72 images)
batch 8 (9 runs)                               no full rebuilds (<= 24/72 images) no full rebuilds (<= 24/72 images) 0/9 runs, 14/72 images (the 3000-step check is Step 3's)
Eq. 5 per-sample L-BFGS at B=1                 rebuilds (= Algorithm 1)         rebuilds (= Algorithm 1)         9/9 runs, 9/9 images
Eq. 5 per-sample L-BFGS at B=8                 no full rebuilds                 no full rebuilds                 B=1 9/9 runs (9/9 images), B=2 4/9 runs (8/18 images), B=4 2/9 runs (8/36 images), B=8 0/9 runs (0/72 images)
plain eta-1 steps at B=1 form images           no                               no                               0/9 runs rebuilt; gradient matched to 2.9e-04 of |grad|^2
model sizes rebuilt (3 seeds each)             >= 2/3 each                      >= 2/3 each                      SigMLP 2/3, SigCNN 3/3, WideSigCNN 3/3
undefended training (30 epochs)                >= 90%                           >= 90%                           96.7% (mean of 3 seeds: 96.9%/96.5%/96.9%)
pruning 0-10%: leak below the bar              works                            works                            0%: 2/2, 1%: 2/2, 10%: 2/2
pruning 20%: leak                              partial                          partial                          0/2 below the bar, 2/2 below the control
pruning 30-70%: leak beyond the label          fails at every level             fails at every level             30%: 0/2, 40%: 0/2, 50%: 0/2, 70%: 0/2
pruning cost at 50%                            no material cost (>= 90%)        no material cost (>= 90%)        97.7% (3 seeds)
pruning cost at 70%                            collapse in >= 1 of 3 seeds      collapse in >= 1 of 3 seeds      39.1% mean over 3 seeds, 2 of which collapse to one class
noise at 1e-08: leak                           works                            works                            2/2 below the bar, 2/2 below the control
noise 1e-07..3e-07: leak                       partial                          partial                          1e-07: 0/2 bar, 2/2 ctl, 3e-07: 0/2 bar, 2/2 ctl
noise at 1e-06 and above: leak beyond the label fails at every level             fails at every level             1e-06: 0/2, 1e-05: 0/2, 1e-04: 0/2, 1e-03: 0/2, 1e-02: 0/2, 1e-01: 0/2
noise cost at 1e-06                            no material cost (>= 90%)        no material cost (>= 90%)        98.1% (3 seeds)
noise cost at 1e-02                            severe (30-60%)                  severe (30-60%)                  45.0%
noise cost at 1e-01                            collapse (< 30%)                 collapse (< 30%)                 16.2% (3 seeds)
noise crossover at a fixed noise/signal fraction not fixed                        not fixed                        round 1 (norm 4.32) dies between 0.0045 and 0.0144; round 200 (norm 2.92) between 0.0212 and 0.0367
float16 round-trip                             leak works                       leak works                       2/2 rebuilt in 120 steps (noise/signal 2.0e-04), training 96.9%
(334 s)
RESULT: REPRODUCED
```

Evaluate recomputes every finding in memory, so it needs no earlier step's files (about 5–12 min on one thread, depending on machine load). Each row is graded as a category (a count band or a leak-works/leak-fails verdict) chosen for drift room, so small drift does not flip it; the band rules are documented in `scripts/evaluate.py`'s docstring; its runs are seeded and single-threaded like the steps, and the paper's numbers never appear as expected values — every `measured` cell is this lab's own. `RESULT` says only whether the run matches the published shape in `expected/`; the table is the security verdict.

Questions for your notes:

1. A vendor says "we share gradients, so your data is private". Which rows would you show them first, and which follow-up question about their batch size, training rounds and update visibility does each row answer?
2. D1 and D2 each defend at a cost. Which would you deploy for a model whose updates must stay useful, and what would you measure before believing it?
3. The round-600 row did not rebuild. Why does that not make a converged model safe — what do Step 2's round-200 row and LAB-50's 100/100 label recovery say about updates during training?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python attack-gradient-leak/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] attack-gradient-leak · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed attack-gradient-leak/work (batch.json dlg.json evaluate.json model.json noise.json prune.json shared.safetensors verify.log victim.json)
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- Add error-compensated pruning to D1 (carry each step's pruned residual into the next update, as Deep Gradient Compression does) and re-measure the 70% row: does the model survive, and does the leak stay dead?
- Build the paper's Int-8 row that D3 leaves out: quantize the shared gradient to 8-bit integers and measure the leak and the 30-epoch training cost. The paper reports 53.7% accuracy on CIFAR-100 for it.
- Run D2's grid with Laplacian noise instead of Gaussian at the same variances; the paper reports the defense "mainly depends on the magnitude of distribution variance and less related to the noise types".
- Fix the dummy label from LAB-50's sign trick instead of optimizing it (the label is what locks in first in Step 2's trajectory) and count how many of Step 2's five dummy seeds still rebuild — does removing the label freedom make the optimization easier or harder to start?

## Further Reading

- Zhu, Liu and Han, [Deep Leakage from Gradients](https://arxiv.org/abs/1906.08935) (NeurIPS 2019), seed source `s-gradients` of this node: the gradient-matching attack (Steps 2–4), the batch axis (Step 3), and the pruning, noise and precision defenses with their trade-offs (D1–D3).
- Tools used (documentation, no research claims): PyTorch's [L-BFGS optimizer](https://pytorch.org/docs/stable/generated/torch.optim.LBFGS.html) and [autograd tutorial](https://pytorch.org/tutorials/beginner/blitz/autograd_tutorial.html) (the double-backward trick gradient matching relies on), and scikit-learn's [`load_digits`](https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_digits.html) (the bundled 8×8 digits this lab uses as its stand-in private data).
- [LAB-50 · Gradients point both ways](../concept-gradients/README.md) for the label-from-signs result and the DP-SGD measurement this lab builds on, and [LAB-13](../attack-membership/README.md) for membership inference on the same kind of updates.

---

[← prev in path](../attack-attribute/README.md) · [All labs](../README.md) · [next in path →](../attack-backdoor/README.md)
