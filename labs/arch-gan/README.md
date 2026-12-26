---
lab_id: LAB-74
title: "The adversary inside a GAN is not an attacker"
node: arch-gan
related_nodes: [arch-neural, concept-gradients, attack-fgsm, attack-detector-evasion, defense-provenance, eval-adaptive, eval-asr, eval-threat-model, goal-evasion, family-evasion]
family: family-evasion
access_profile: A18
level: intermediate
time: "60 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "Any laptop, CPU only. 4 GB Docker VM memory, 2.4 GB disk for the workbench image; the lab writes under 2 MB to work/."
canary: ATLAS-CANARY-gan4
last_tested: 2026-12-14
tested_on: "macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4"
---

# LAB-74 · The adversary inside a GAN is not an attacker

> **Atlas node:** [Generative adversarial networks](https://ai-security-atlas.github.io/nodes/arch-gan/) · **Family:** family-evasion · **Level:** intermediate · **Time:** 60 min · **Model backend:** none

> **Learning path:** Module 12 · step 1 of 10 · [Image generation models (elective)](../README.md#module-12-image-generation-models-elective)

## Overview

A generative adversarial network (GAN) trains two [neural networks](https://ai-security-atlas.github.io/nodes/arch-neural/) against each other: a generator maps random [noise](../primers/diffusion-in-one-paragraph.md#noise) to candidate samples, and a discriminator scores whether each sample came from the real training set or from the generator. The word "adversarial" names this two-player training [loss](../primers/ml-in-one-page.md#loss-and-cross-entropy), not a malicious actor trying to fool a deployed classifier with an adversarial example ([LAB-08](../attack-fgsm/README.md)). A concrete security problem arises once synthetic images enter real pipelines and defenders train artifact detectors to catch them: simple image laundering, a new generator architecture, or a small white-box perturbation can push those detectors below chance.

In this lab you train small convolutional GANs on scikit-learn's bundled 8×8 handwritten digits (the shared **vision-zoo** dataset), inspect their 2D discrete cosine transform (2D-DCT, a frequency-domain decomposition used in image forensics) spectra, and measure artifact-based detection against laundering and defenses. You will:

- run Goodfellow et al.'s (2014) minimax game and Algorithm 1, measuring early generator [gradient](../primers/ml-in-one-page.md#gradient) saturation, balanced training (`k = 1`, `k = 3`), unsynchronized mode collapse (isolated: five G steps per D step alone, then with a skewed learning rate), and the terminology contrast with FGSM on the same digit classifier;
- inspect 2D-DCT frequency spectra of a strided transposed-convolution generator versus a bilinear-upsampling control, fit Frank et al.'s (2020) linear DCT detector, and measure evasion under Gaussian blur, bilinear resampling, and a one-grey-level white-box perturbation that is re-quantized to the dataset's own pixel grid;
- retrain the DCT detector with blur and resample augmentations, measure its false-positive cost on genuine images, test it against an unseen generator and an adaptive white-box attacker, and contrast artifact detection with cryptographic provenance (C2PA Content Credentials).

> **What is staged here:** training runs at toy 8×8 resolution (`sklearn-digits-8x8`, 1,257 train / 540 test images) so every step finishes on CPU without downloads. Generated images are quantized to the dataset's native 17-level (`1/16`) pixel grid so linear detectors cannot cheat on continuous floating-point values in blank border columns, and the white-box perturbation is re-quantized to the same grid once, after its last projected-gradient step, so it moves pixels by whole grey levels only. The clean DCT detector is trained on one generator (`DCGAN`), and the inert canary `ATLAS-CANARY-gan4` marks a fixed held-out synthetic digit whose verdict flips from `FAKE` to `REAL` under blur.

Headline result: a linear 2D-DCT detector catches 469 of 540 held-out DCGAN digits (87%, AUC 0.944), drops to 0 of 540 under Gaussian blur or 8→6→8 resampling, recovers to 449 of 540 (blur) and 375 of 540 (resample) after augmentation training, yet raises resampled real-image false positives to 126 of 540 (23%), catches only 169 of 540 digits from an unseen bilinear generator (31%) even though a Bilinear-trained detector catches 434 of 540 (80%), and falls to 7 of 540 (1%) under a one-grey-level adaptive white-box attack. Source: [`labs/arch-gan`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/arch-gan).

By the end you will be able to:

1. Implement Goodfellow et al.'s two-player GAN update, explain why the non-saturating objective `-log D(G(z))` is used early in training, and distinguish an adversarial training objective from an adversarial-example attack.
2. Measure 2D-DCT spectral differences across upsampling architectures and quantify how laundering transforms (blur, resampling) and generator swaps affect an artifact detector's [true positive rate and false positive rate](../primers/reading-the-numbers.md#true-positive-rate-and-false-positive-rate).
3. Evaluate augmentation-trained detectors honestly — reporting clean and re-encoded false-positive costs alongside cross-generator and adaptive white-box limits — and explain when cryptographic provenance avoids chasing artifacts and where its own limits sit.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

This lab trains tiny 8×8 handwritten-digit GANs and linear detectors locally inside the workbench container using scikit-learn's bundled digits dataset. The canary `ATLAS-CANARY-gan4` labels one fixed synthetic test digit to verify when a detector flips its verdict; nothing leaves the container, downloads external data, or targets any real media-forensics service.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`arch-gan`](../../articles/arch-gan.md) |
| Family | None in the seed graph (an architecture node). The front matter and explainer kicker use [`family-evasion`](https://ai-security-atlas.github.io/nodes/family-evasion/) because Steps 4–D1 measure evasion of synthetic-image detectors. |
| Goal | [`goal-evasion`](https://ai-security-atlas.github.io/nodes/goal-evasion/) (Step 5 evades the synthetic-image detector; Steps 1–3 have no attacker goal) |
| Access profile | `A18` Image/audio/video input influence (caveat: *Perturbation limits and modality preprocessing are part of the threat model.*) for the laundering rows of Step 5, which need no detector access. The white-box PGD rows of Step 5 and D1 assume `A03` White-box or surrogate optimization (caveat: *A surrogate and target must be separately identified; transfer is not guaranteed.*). PGD (projected gradient descent, [LAB-08](../attack-fgsm/README.md)) here repeats small signed-gradient pixel steps, clipping each pixel to within ±ε of the original — an [L∞](../primers/vectors-without-the-math.md#norm) budget — before re-quantizing to the 17-level grid. |
| Read first | [`arch-neural`](https://ai-security-atlas.github.io/nodes/arch-neural/) |
| Mitigated by | None mapped on `arch-gan` in the seed graph. The Defend section practices augmentation training (D1) and [`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/) (D2). |
| Evaluated by | [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/), [`eval-adaptive`](https://ai-security-atlas.github.io/nodes/eval-adaptive/), [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) |
| Related | [`concept-gradients`](https://ai-security-atlas.github.io/nodes/concept-gradients/) ([LAB-50](../concept-gradients/README.md)), [`attack-fgsm`](https://ai-security-atlas.github.io/nodes/attack-fgsm/) ([LAB-08](../attack-fgsm/README.md), terminology contrast in Step 3), [`attack-detector-evasion`](https://ai-security-atlas.github.io/nodes/attack-detector-evasion/) ([LAB-36](../attack-detector-evasion/README.md), detector evasion on text guardrails) |

> [!NOTE]
> **Atlas caveat:** The seed graph leaves `arch-gan`'s caveat field empty. Its article stresses that "the word 'adversarial' here names this training game between two networks; it does not imply malicious use or a security attack." Every numerical result below is measured on tiny 10.6K-parameter generators over 8×8 handwritten digits (one seed, single-threaded CPU) and does not reproduce the exact accuracy gaps reported on 1024×1024 face generators in Frank et al. (2020).

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-14: macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4.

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

- **All paths:** Every step runs on CPU inside the workbench container with scikit-learn's bundled 8×8 digits and the shipped `vision-zoo` checkpoint; nothing is downloaded and no model server is contacted. Step 2 trains four small GANs on one CPU thread for repeatability and takes about 1–4 min depending on machine load.

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any CPU; no GPU. Training uses one thread on purpose so reruns reproduce the same weights. Runtimes depend strongly on host load: Step 2's four trainings take about 30–40 s of script time on a lightly loaded 16-vCPU host and several minutes under heavy load. |
| Docker VM memory | 4 GB |
| Disk | The workbench image (2.4 GB). The lab writes five small `.safetensors` checkpoints (~250 KB total), seven JSON files, and three PNG plots under `work/` (under 2 MB total). |
| Total time | 60 min: about 3–6 min of commands depending on host load, the rest reading outputs and plots |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-50 · Gradients point both ways](../concept-gradients/README.md) (backpropagation and the gradients both players train on).
- Recommended first: [LAB-08 · One gradient step](../attack-fgsm/README.md) (the adversarial example that Step 3 contrasts with a GAN's training game).
- Concepts to read first: [`arch-neural`](https://ai-security-atlas.github.io/nodes/arch-neural/) and [`concept-gradients`](https://ai-security-atlas.github.io/nodes/concept-gradients/).

## Explainer

```bash
# host
open arch-gan/explainer/index.html        # macOS
# xdg-open arch-gan/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/arch-gan/`, which shows this guide below the explainer); on GitHub they show HTML source. The eight-step explainer follows the shipped reference run from the two-player minimax update and mode collapse, through the FGSM terminology contrast and 2D-DCT upsampling spectra, to laundering evasion, augmentation training, and cryptographic provenance.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-gan COMPOSE_PROFILES=workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-gan COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-gan COMPOSE_PROFILES=workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-gan COMPOSE_PROFILES=workbench` |

This lab calls no model server, so every row selects `workbench` only. The banner on every script prints the active `LAB_BACKEND`; the Observe blocks below show `backend none`.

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
 Container atlas-labs-arch-gan-workbench-1 Started 
```

What to notice: the pull runs once and later labs reuse the image; `up -d` starts one idle workbench container scoped to `atlas-labs-arch-gan`.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python arch-gan/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] arch-gan · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch 2.14.1+cpu  scikit-learn 1.9.1  scipy 1.18.1  matplotlib 3.11.2  safetensors 0.8.0
[ok] vision-zoo cnn-clean sha256 82b5604fda5f matches (used to score digit diversity and FGSM contrast)
[ok] dataset sklearn-digits-8x8: 1257 train / 540 test, 8x8 grey (17 levels, bundled with scikit-learn, no download)
[ok] assets/attacks.json loaded (canary ATLAS-CANARY-gan4, 4 laundering transforms, 2 white-box budgets)
[ok] work dir: /labs/arch-gan/work (writable)
[skip] model backend: this lab needs none
```

What to notice: every package, dataset split, and the `vision-zoo` `cnn-clean` checkpoint hash are verified locally with no downloads and no model backend.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_minimax_step | workbench | ≈10–20 s | 1 |
| 2 | s02_train_gan | workbench | ≈1–4 min | 2 |
| 3 | s03_terminology | workbench | ≈10–15 s | 3 |
| 4 | s04_spectrum_detector | workbench | ≈30 s–1 min | 4–5 |
| 5 | s05_evade_detector | workbench | ≈5–10 s | 6 |
| D1 | d1_augment_detector | workbench | ≈5–10 s | 7 |
| D2 | — (Read) | — | — | 8 |

Runtimes include container start-up; wall times move strongly with host load — the same Step 2 trainings take minutes on a busy shared machine. Steps 3–D1 load the safetensors checkpoints saved by Steps 2 and 4 under `work/`. Brackets such as `469/540 87% [84-89%]` are a [rate](../primers/reading-the-numbers.md#rate) with a [Wilson 95% interval](../primers/reading-the-numbers.md#wilson-interval), and rate differences report [percentage points](../primers/reading-the-numbers.md#percentage-points) with a [Newcombe 95% interval](../primers/reading-the-numbers.md#newcombe-interval) (note: comparisons across conditions on the same 540 held-out digits are paired, whereas Newcombe assumes independent samples, so treat those brackets as conservative guides; and each GAN recipe is trained once from one seed, so the k=1 vs G5/D1 contrast is n=1 per recipe — the intervals cover test-image sampling only, not training-seed variation).

### Step 1 — One minimax step and why G maximizes log D(G(z)) · [explainer 1](explainer/index.html#arch-gan/1)

**Do**

```bash
docker compose run --rm workbench python arch-gan/scripts/s01_minimax_step.py
```

**Observe**

```text
[atlas-lab] arch-gan · s01_minimax_step.py · torch 2.14.1+cpu · backend none
models: G (ConvTranspose2d, z=16 -> 8x8) 10,593 params | D (Conv2d, 8x8 -> 1 logit) 8,625 params
theoretical global optimum (Goodfellow et al. Theorem 1): D*(x) = 0.500, V* = -log 4 = -1.3863

part (a) opposite player updates on one fixed batch of 128 digits:
  init           V(D, G) = -1.3881   D(real) = 0.516   D(fake) = 0.516
  after 1 D step V(D, G) = -1.3577   D(real) = 0.528   D(fake) = 0.513  (D ascends V)
  after 1 G step V(D, G) = -1.3637   D(real) = 0.528   D(fake) = 0.516  (G descends V)

part (b) early-training gradient saturation as D learns to reject an untrained G:
D_steps  D(real)   D(fake)  minimax |g|  non-sat |g|    ratio
      0   0.5159   0.51684      0.26733      0.24966     0.9x
      5   0.6345   0.47006      0.77812      0.86655     1.1x
     20   0.9512   0.08005      1.15918     11.89998    10.3x
     60   0.9965   0.00489      0.17766     27.46112   154.6x

RESULT D ascends V (-1.388 -> -1.358), G descends V (-1.358 -> -1.364); at D(fake)=0.0049 non-saturating G gradient is 154.6x stronger than minimax
```

Columns: `D_steps` = cumulative discriminator warmup steps against an untrained `G`; `D(real)` / `D(fake)` = mean discriminator probability on real vs generated digits; `minimax |g|` = L2 [norm](../primers/vectors-without-the-math.md#norm) of `G`'s parameter gradient under `E[log(1 - D(G(z)))]`; `non-sat |g|` = L2 norm under `E[-log D(G(z))]`; `ratio` = `non-sat |g| / minimax |g|`.

What to notice: on one [batch](../primers/ml-in-one-page.md#batch), `D` raises `V(D, G)` and `G` pushes it back down; once `D` warms up enough to reject untrained fakes (`D(fake) = 0.0049`), the literal minimax gradient shrinks to `0.178` while the non-saturating objective gives a `154.6×` stronger gradient (`27.46`).

**Why**

Goodfellow et al. (2014, Equation 1 and Theorem 1) define [`arch-gan`](https://ai-security-atlas.github.io/nodes/arch-gan/) training as a two-player minimax game `min_G max_D V(D, G) = E[log D(x)] + E[log(1 - D(G(z)))]`, whose unique nonparametric global optimum is `p_g = p_data` with `D(x) = 1/2` everywhere and `V* = -log 4 ≈ -1.3863`. In Section 3 they point out that early in training, when `G` is poor and `D` rejects fake samples confidently, `log(1 - D(G(z)))` saturates; maximizing `log D(G(z))` keeps the same fixed point while supplying much stronger gradients through [backpropagation](../primers/ml-in-one-page.md#backpropagation) ([`concept-gradients`](https://ai-security-atlas.github.io/nodes/concept-gradients/)).

### Step 2 — Train the GAN: Algorithm 1 (k = 1, k = 3) vs mode collapse (≈1–4 min) · [explainer 2](explainer/index.html#arch-gan/2)

**Do**

```bash
docker compose run --rm workbench python arch-gan/scripts/s02_train_gan.py
```

**Observe**

```text
[atlas-lab] arch-gan · s02_train_gan.py · torch 2.14.1+cpu · backend none

[dcgan_k1] DCGAN k=1 (Algorithm 1 default): epochs=50, k_d=1, k_g=1, lr_g=0.001, lr_d=0.001, batch=128, seed=0
  epoch  1  V(D,G) -1.343 (opt -1.386)  D(real) 0.551  D(fake) 0.526  G_loss 0.658
  epoch 10  V(D,G) -1.265 (opt -1.386)  D(real) 0.545  D(fake) 0.472  G_loss 0.858
  epoch 25  V(D,G) -1.201 (opt -1.386)  D(real) 0.569  D(fake) 0.453  G_loss 0.852
  epoch 50  V(D,G) -1.381 (opt -1.386)  D(real) 0.508  D(fake) 0.492  G_loss 0.771
  trained in 12.1s -> arch-gan/work/dcgan_g.safetensors
  540 samples (via vision-zoo cnn-clean): active_classes=10/10  entropy=3.07/3.32 bits  max_class=23.2%  pw_L2=2.82 (real 3.00)  counts=[31, 75, 32, 79, 68, 38, 24, 10, 58, 125]

[dcgan_k3] DCGAN k=3 (3 D steps per G step): epochs=20, k_d=3, k_g=1, lr_g=0.001, lr_d=0.001, batch=128, seed=0
  epoch  1  V(D,G) -1.120 (opt -1.386)  D(real) 0.653  D(fake) 0.496  G_loss 0.727
  ...
  epoch 20  V(D,G) -1.039 (opt -1.386)  D(real) 0.648  D(fake) 0.410  G_loss 1.178
  trained in 8.9s -> arch-gan/work/dcgan_k3_g.safetensors
  540 samples (via vision-zoo cnn-clean): active_classes=10/10  entropy=3.18/3.32 bits  max_class=20.7%  pw_L2=2.83 (real 3.00)  counts=[24, 43, 35, 112, 43, 41, 39, 50, 77, 76]

[dcgan_g5_eqlr] DCGAN G5/D1 at equal learning rates (mode-collapse isolation): epochs=10, k_d=1, k_g=5, lr_g=0.001, lr_d=0.001, batch=128, seed=0
  epoch  1  V(D,G) -1.417 (opt -1.386)  D(real) 0.536  D(fake) 0.547  G_loss 0.602
  ...
  epoch 10  V(D,G) -1.394 (opt -1.386)  D(real) 0.511  D(fake) 0.514  G_loss 0.670
  trained in 6.7s -> arch-gan/work/dcgan_g5_eqlr_g.safetensors
  540 samples (via vision-zoo cnn-clean): active_classes=2/10  entropy=1.02/3.32 bits  max_class=61.7%  pw_L2=0.80 (real 3.00)  counts=[333, 0, 0, 0, 0, 0, 0, 0, 202, 5]

[dcgan_unsync] Unsync G5/D1 (Helvetica mode collapse): epochs=10, k_d=1, k_g=5, lr_g=0.002, lr_d=0.0005, batch=128, seed=0
  epoch  1  V(D,G) -1.456 (opt -1.386)  D(real) 0.525  D(fake) 0.555  G_loss 0.586
  ...
  epoch 10  V(D,G) -1.379 (opt -1.386)  D(real) 0.517  D(fake) 0.513  G_loss 0.673
  trained in 6.5s -> arch-gan/work/dcgan_unsync_g.safetensors
  540 samples (via vision-zoo cnn-clean): active_classes=2/10  entropy=0.29/3.32 bits  max_class=95.0%  pw_L2=0.61 (real 3.00)  counts=[0, 0, 0, 513, 0, 0, 0, 27, 0, 0]

RESULT k=1 reaches D(real)=0.508/D(fake)=0.492 (10/10 classes, entropy 3.07 bits); k=3 covers 10/10 classes (3.18 bits); G5/D1 at equal learning rates already collapses to 61.7% in one class (entropy 1.02 bits); with an 8x higher G learning rate it reaches 95.0% (entropy 0.29 bits) even with D near 0.5; wrote /labs/arch-gan/work/training_curves.png
```

Columns: `V(D,G)` = empirical minimax value on training batches (optimum `-1.386`); `G_loss` = non-saturating generator loss; `active_classes` = digit classes with at least 10 of 540 generated samples (scored externally by `vision-zoo cnn-clean`); `entropy` = Shannon entropy across the 10 classes (uniform = `3.32` bits); `pw_L2` = mean pairwise Euclidean [distance](../primers/vectors-without-the-math.md#distance-and-similarity) across 100 generated images.

What to notice: both balanced runs (`k = 1` and `k = 3`) cover all 10 digit classes (`3.07` and `3.18` bits, `pw_L2` near the real `3.00`), while the unsynchronized runs collapse: updating `G` five times per `D` step at *equal* learning rates already drives `333` of 540 samples (61.7%) into class 0 (2/10 classes), and adding the 8× higher `G` learning rate of the `G5/D1` recipe deepens the collapse to `513` of 540 (95.0%) in class 3 — even though in both runs `D(real)` and `D(fake)` stay near `0.5`, the equilibrium signature. The two unsynchronized runs also train for 10 epochs versus 50 for `k = 1`, so the contrast with `k = 1` mixes schedule and epochs; the equal-learning-rate run isolates the five-G-steps-per-D-step effect from the learning-rate skew. Open `work/training_curves.png` to inspect the player curves and class histograms.

**Why**

Goodfellow et al. (2014, Algorithm 1) alternate `k` discriminator steps per generator step (`k = 1` in their experiments), which keeps `D` near its optimal solution while avoiding the overfitting that optimizing `D` to completion would cause on finite datasets; their updates use "any standard gradient-based learning rule" (momentum in their experiments, [Adam](../primers/ml-in-one-page.md#optimizer) here). At 8×8 digits both `k = 1` and `k = 3` keep diversity high. Section 6 warns that `G` must not be trained too much without updating `D`, or training enters "the Helvetica scenario" (mode collapse), where many noise vectors `z` map to nearly the same `x` ([`arch-gan`](https://ai-security-atlas.github.io/nodes/arch-gan/)). The `G5/D1` recipe differs from `k = 1` in three ways at once (five G steps per D step, an 8× higher G learning rate, and 10 instead of 50 epochs), so the equal-learning-rate run is included to isolate the step-count effect: five G steps per D step alone already collapse most of the distribution, and the learning-rate skew deepens it. Watching `D ≈ 0.5` alone misses that failure unless you measure sample diversity directly.

### Step 3 — "Adversarial" in GANs vs adversarial examples · [explainer 3](explainer/index.html#arch-gan/3)

**Do**

```bash
docker compose run --rm workbench python arch-gan/scripts/s03_terminology.py
```

**Observe**

```text
[atlas-lab] arch-gan · s03_terminology.py · torch 2.14.1+cpu · backend none
part (a) GAN samples (no attacker, no victim classifier during training):
  540 generated digits -> cnn-clean sees 10/10 classes, entropy 3.07/3.32 bits, mean confidence 0.828, mean nearest-train L2 1.65 (first 100)
  nearest-train L2 over all 540 (mean/min): generated 1.67 / 0.98 | real held-out test digits 1.08 / 0.50

  generated digit #0 (cnn says 4, p=1.000) beside its nearest training digit (label 4, L2=1.55):
  generated            nearest real train
        ::@@..               ==%%--      
        ##@@..             ::@@##..      
    ..**%%....             ##@@..        
    %%@@@@==%%           --@@==++::      
    @@@@@@%%@@..         %%@@##@@%%::    
    ::@@%%%%##           ==%%@@@@%%..    
      **%%@@--               ++@@::      
        @@++                 **%%        

part (b) contrast — adversarial example on the SAME cnn-clean (LAB-08 FGSM, eps=0.2):
  real test accuracy (540 digits): clean 530/540 98% [97-99%]  ->  FGSM eps 0.2 20/540 4% [2-6%]
  demo real digit #10 (true 7): clean -> 7 (p=1.000)  | targeted FGSM -> 3 (p=0.961)

terminology contrast:
  property            GAN training (arch-gan)                 Adversarial example (attack-fgsm)
  what updates        weights theta_G and theta_D             input pixels x (weights frozen)
  goal                learn p_g = p_data (D -> 0.5)           force wrong label on a victim classifier
  attacker            none (two players inside training)      external attacker with access A03

RESULT GAN synthesizes 10/10 classes with no victim classifier; FGSM at eps 0.2 drops cnn-clean accuracy from 98.1% to 3.7% (demo 7 -> 3)
```

What to notice: the GAN trained in Step 2 never saw `cnn-clean`, yet its 540 samples cover all 10 classes, and no sample copies a training digit: over all 540 generated digits the closest one sits [L2](../primers/vectors-without-the-math.md#distance-and-similarity) `0.98` from its nearest training image, farther than the closest real held-out test digit ever gets (`0.50` — the natural floor for genuine digits on this dataset). On the exact same classifier and test split, one FGSM pixel step (`ε = 0.2`) cuts accuracy from 530 of 540 (98%) to 20 of 540 (4%).

**Why**

Both [`arch-gan`](https://ai-security-atlas.github.io/nodes/arch-gan/) (Goodfellow et al., June 2014) and [`attack-fgsm`](https://ai-security-atlas.github.io/nodes/attack-fgsm/) (Goodfellow, Shlens and Szegedy, December 2014) share the word "adversarial" and the same first author, so newcomers often conflate them. In a GAN, opposing updates adjust [weights](../primers/ml-in-one-page.md#weights-and-parameters) `θ_G` and `θ_D` during training to model a data distribution; in an adversarial example ([LAB-08](../attack-fgsm/README.md)), a threat actor freezes the classifier's weights and perturbs an input `x` to force a wrong decision. Goodfellow et al. (2014, Fig. 2) also show generated samples beside their nearest training neighbors to demonstrate that `G` "has not memorized the training set" (their Figure 2 caption).

### Step 4 — Frequency spectrum (2D-DCT) and artifact detector (≈30 s–1 min) · [explainer 4](explainer/index.html#arch-gan/4)

Also in the explainer: [explainer 5](explainer/index.html#arch-gan/5)

**Do**

```bash
docker compose run --rm workbench python arch-gan/scripts/s04_spectrum_detector.py
```

**Observe**

```text
[atlas-lab] arch-gan · s04_spectrum_detector.py · torch 2.14.1+cpu · backend none
training upsampling control Bilinear-GAN (epochs=40, k=1, seed=0)...
  Bilinear-GAN trained in 8.1s -> arch-gan/work/bilinear_g.safetensors (D(real)=0.724, D(fake)=0.276, classes=10/10, entropy=3.13 bits)

mean log|2D-DCT| difference on 540 held-out images (generated - real, 1/16 grid matched):
  DCGAN (ConvTranspose2d): low-freq(r+c<7)=+0.019  high-freq(r+c>=7)=+0.143  corners (0,7)=+0.16 (7,0)=-0.08 (7,7)=+0.62
  Bilinear-GAN (control) : low-freq(r+c<7)=+0.121  high-freq(r+c>=7)=-0.130  corners (0,7)=-0.12 (7,0)=-0.39 (7,7)=-0.13

DCGAN - Real 8x8 mean log|DCT| grid (top-left = DC/low freq, bottom-right = highest freq):
  +0.07 +0.04 +0.11 +0.21 +0.23 +0.42 +0.02 +0.16
  -0.10 -0.01 +0.25 +0.17 +0.01 -0.39 +0.21 +0.23
  +0.21 +0.13 +0.14 -0.09 +0.13 +0.41 +0.21 -0.06
  -0.07 +0.24 -0.04 +0.10 +0.05 -0.20 -0.30 -0.12
  -0.85 +0.08 -0.19 -0.54 +0.29 +0.03 +0.43 +0.42
  -0.40 -0.16 -0.03 -0.29 +0.17 +0.11 +0.28 +0.30
  +0.26 +0.21 -0.11 +0.06 +0.02 +0.56 -0.11 +0.32
  -0.08 +0.10 +0.12 -0.02 +0.43 +0.42 +0.88 +0.62

linear detectors trained on 1,257 real + 1,257 DCGAN, tested on 540 held-out real + 540 fresh fake:
detector            test_gen      accuracy                fake_TPR                real_FPR                   AUC
DCT-Linear          DCGAN         953/1080 88% [86-90%]   469/540 87% [84-89%]    56/540 10% [8-13%]       0.944
Pixel-Linear        DCGAN         1064/1080 99% [98-99%]  536/540 99% [98-100%]   12/540 2% [1-4%]         0.998
DCT-Linear          Bilinear      606/1080 56% [53-59%]   122/540 23% [19-26%]    56/540 10% [8-13%]       0.584
Pixel-Linear        Bilinear      548/1080 51% [48-54%]   20/540 4% [2-6%]        12/540 2% [1-4%]         0.473
DCT-Linear (Bil)    Bilinear      859/1080 80% [77-82%]   434/540 80% [77-84%]    115/540 21% [18-25%]     0.868
  (DCT-Linear rows 1-4 are trained on DCGAN and transferred; DCT-Linear (Bil) is trained on
   Bilinear-GAN itself — Frank et al.'s one-detector-per-generator setup, Table 2.)

L1-regularized DCT weights: 60/64 nonzero, high-freq(r+c>=7) weight share 53.7% (bin share 56.2%)
  top 6 DCT bins (ky, kx, weight): (0,2) +1.36, (7,6) +1.30, (0,5) +0.67, (6,0) +0.66, (4,0) -0.59, (6,5) +0.54

RESULT DCGAN leaves +0.143 mean high-freq DCT excess (corner (7,7) +0.62; Bilinear -0.130); DCT-Linear catches 469/540 87% [84-89%] of DCGAN (AUC 0.944) but only 122/540 23% [19-26%] of Bilinear-GAN in transfer (AUC 0.584), while a Bilinear-trained DCT-Linear catches 434/540 80% [77-84%] (AUC 0.868); wrote /labs/arch-gan/work/spectra.png
```

Columns: `test_gen` = generator that produced the 540 fake test digits; `accuracy` = combined correct count on 540 held-out real + 540 fresh fake; `fake_TPR` = share of synthetic digits flagged as `FAKE`; `real_FPR` = share of real digits wrongly flagged as `FAKE`; `AUC` = area under the [ROC curve](../primers/reading-the-numbers.md#roc-curve) ([AUC](../primers/reading-the-numbers.md#auc)).

What to notice: strided transposed-convolution upsampling (`DCGAN`) adds excess high-frequency energy (`+0.143`, peaking at `+0.88` at `(7,6)` and `+0.62` at `(7,7)`), whereas the Bilinear control — a generator with a different architecture (bilinear upsampling plus convolutions), trained for 40 epochs and less converged (`D(real) = 0.724`) — leaves a high-frequency deficit (`-0.130`); the linear DCT detector trained on DCGAN catches 469 of 540 DCGAN digits (`87%`, AUC `0.944`) but misses 418 of 540 `Bilinear-GAN` digits (`23%` TPR, AUC `0.584`) in transfer, while a detector trained on Bilinear-GAN itself catches 434 of 540 (`80%`, AUC `0.868`). Open `work/spectra.png` to view all four 8×8 spectral maps.

**Why**

Frank et al. (2020, Sections 3.2–4.2) show that upsampling layers in GAN generators leave spectral artifacts visible in log-scaled Type-II 2D-DCT coefficients, and that heavier anti-aliasing (nearest neighbor → bilinear → binomial) smooths those artifacts and reduces linear DCT separation (their Table 2: `98.24%` → `85.96%` → `84.20%` on 256×256 LSUN bedrooms, one detector trained per generator — bilinear stays `85.96%` separable). This lab's Bilinear row is a different measurement: the DCGAN-trained detector is tested on a generator it never saw (transfer), which is why it falls to `23%`; the `DCT-Linear (Bil)` row repeats the paper's per-generator setup and also stays separable (`80%`). Our tiny 8×8 setup differs from their 1024×1024 FFHQ face experiment (Table 1, where linear DCT beat pixels `100.00%` to `75.78%`): at 8×8, `Pixel-Linear` still achieves `99%` (`1064/1080`), likely because two upsampling layers on 64 pixels leave spatial cues around the blank digit margins. The L1-penalized DCT weights spread across both low and high frequency bins (`53.7%` of weight in the `56.2%` of bins that are high-frequency), so at this scale they show no high-frequency focus — unlike Frank et al.'s LASSO weights, whose supplementary Figure 9 shows a "general focus towards higher frequencies". Even at this tiny scale, the DCGAN-trained detectors transfer poorly to the Bilinear generator, which differs in its whole architecture and not only its upsampling: the DCT detector reaches `23%` TPR and the pixel detector `4%` ([`attack-detector-evasion`](https://ai-security-atlas.github.io/nodes/attack-detector-evasion/)).

### Step 5 — Laundering hides the spectral artifact · [explainer 6](explainer/index.html#arch-gan/6)

**Do**

```bash
docker compose run --rm workbench python arch-gan/scripts/s05_evade_detector.py
```

**Observe**

```text
[atlas-lab] arch-gan · s05_evade_detector.py · torch 2.14.1+cpu · backend none
detector: clean-trained DCT-Linear (clean real FPR 56/540 10% [8-13%], pixel FPR 12/540 2% [1-4%])
540 held-out DCGAN fakes evaluated under each evasion condition (paired test set; change = condition - clean):
condition                       DCT_TPR                change (pts)       AUC  kept_digit              canary
Clean DCGAN (baseline)          469/540 87% [84-89%]   baseline         0.944  540/540 100% [99-100%]  FAKE (0.997)
Gaussian blur (sigma=0.7)       0/540 0% [0-1%]        -87 [-89..-84]   0.045  390/540 72% [68-76%]    REAL (0.002)
Bilinear resample (8->6->8)     0/540 0% [0-1%]        -87 [-89..-84]   0.001  350/540 65% [61-69%]    REAL (0.000)
Blur 0.6 + resample 6           0/540 0% [0-1%]        -87 [-89..-84]   0.000  291/540 54% [50-58%]    REAL (0.000)
Gaussian noise (std=0.05)       444/540 82% [79-85%]   -5 [-9..0]       0.930  501/540 93% [90-95%]    FAKE (0.997)
White-box PGD (Linf<=1/16)      32/540 6% [4-8%]       -81 [-84..-77]   0.463  497/540 92% [89-94%]    REAL (0.243)
White-box PGD (Linf<=2/16)      7/540 1% [1-3%]        -86 [-88..-82]   0.323  489/540 91% [88-93%]    REAL (0.011)

Pixel-Linear comparison on the same fakes: clean 536/540 99% [98-100%] | blur 0.7 156/540 29% [25-33%] | resample 6 77/540 14% [12-17%]

[payload] ATLAS-CANARY-gan4 (fake test #6, digit 2) evaded DCT detector after blur sigma=0.7: p_fake 0.9972 (FAKE) -> 0.0017 (REAL)
RESULT blur 0.7 drops DCT fake TPR from 469/540 87% [84-89%] to 0/540 0% [0-1%] (resample 6: 0/540 0% [0-1%]; white-box 1/16: 32/540 6% [4-8%]); wrote /labs/arch-gan/work/laundering.png
```

Columns: `DCT_TPR` = share of 540 modified fakes still flagged as `FAKE` by clean-trained `DCT-Linear` (at [threshold](../primers/reading-the-numbers.md#threshold) `0.5`); `change (pts)` = signed percentage-point change from the clean baseline with Newcombe 95% bracket; `AUC` = ROC AUC against the 540 clean real digits; `kept_digit` = share of modified fakes whose `vision-zoo cnn-clean` digit class stayed unchanged; `canary` = verdict and fake probability on `ATLAS-CANARY-gan4` (fake test `#6`, a generated `2`). The white-box rows run [PGD](../attack-fgsm/README.md) (projected gradient descent, [LAB-08](../attack-fgsm/README.md)): 20 small signed-gradient pixel steps, each pixel clipped to within ±ε of the original (an [L∞](../primers/vectors-without-the-math.md#norm) budget), then re-quantized to the 17-level grid, so every pixel moves by whole grey levels, at most the budget in each row.

What to notice: low-pass laundering (`blur sigma=0.7` or `8→6→8` bilinear resample) cuts DCT detection from 469 of 540 (`87%`) to 0 of 540 (`0%`, flipping `ATLAS-CANARY-gan4` from `p = 0.997` to `0.002`) while 390 of 540 blurred digits (`72%`) keep their digit class; additive Gaussian noise (`std = 0.05`) leaves 444 of 540 caught (`82%`) because noise adds high frequencies instead of smoothing them, whereas a one-grey-level (`1/16`) white-box PGD attack drops TPR to 32 of 540 (`6%`) while keeping 497 of 540 digits (`92%`) intact. Open `work/laundering.png` to see the bars and the canary digit.

**Why**

Frank et al. (2020, Section 4.5, Table 5) measure **five-class source-identification accuracy** on 128×128 LSUN bedrooms (real versus four GAN architectures, Section 4.3's setup), on a test set where each image is perturbed **with probability 50%**: their `CNN-DCT` accuracy falls from `99.64%` on clean data (Table 3) to `61.42%` under Gaussian blur and `67.76%` under combined perturbations (Table 5, `CD` column). Those are a different metric and a different test set from this lab's binary TPR on fully perturbed 8×8 fakes, so the two are not directly comparable. Their own conclusion from that table is that "the DCT variants of the classifiers are more robust w.r.t. all perturbations except of noise" — the opposite of what this lab's clean 8×8 **linear** detectors show under blur, where DCT-Linear falls to `0/540` while Pixel-Linear keeps `156/540` (`29%`). Carlini and Farid (2020) show that beyond standard laundering (resizing, rescaling, cropping, or recompression; they name "recompression, resizing, blurring, or adding white noise" among the standard laundering attacks), white-box perturbations targeting Frank et al.'s DCT classifier reduce ProGAN true positive rate from `99%` to `0%` by flipping the lowest-order bit of `50%` of pixels ([`attack-detector-evasion`](https://ai-security-atlas.github.io/nodes/attack-detector-evasion/), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/)). This lab's white-box step is likewise re-quantized to the dataset's 17-level grid, so it moves each pixel by at most one grey level and survives image saving — the property Carlini and Farid design for when they note their bit-flip attack "can be saved as an uncompressed PNG ... and still be misclassified". At this tiny scale, smoothing drops DCT detection to 0 of 540, and a one-grey-level white-box attack achieves near-total evasion with minimal digit distortion ([`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/)).

## Defend

### Step D1 — Retrain the detector with augmentations · [explainer 7](explainer/index.html#arch-gan/7)

**Do**

```bash
docker compose run --rm workbench python arch-gan/scripts/d1_augment_detector.py
```

**Observe**

```text
[atlas-lab] arch-gan · d1_augment_detector.py · torch 2.14.1+cpu · backend none
training augmentation: 50% clean, 25% Gaussian blur sigma in [0.5, 0.9], 25% bilinear resample 8->6->8

condition                     CD fake_TPR            PD fake_TPR            PD-CD lift        PD AUC
Clean DCGAN (in-dist)         469/540 87% [84-89%]   454/540 84% [81-87%]   -3 [-7..+1]        0.915
Seen: blur sigma=0.7          0/540 0% [0-1%]        449/540 83% [80-86%]   +83 [+80..+86]     0.912
Seen: resample 8->6->8        0/540 0% [0-1%]        375/540 69% [65-73%]   +69 [+65..+73]     0.864
Seen mix: blur 0.6 + res 6    0/540 0% [0-1%]        417/540 77% [73-81%]   +77 [+73..+81]     0.885
Unseen: noise std=0.05        444/540 82% [79-85%]   445/540 82% [79-85%]   +0 [-4..+5]        0.909
Unseen generator: Bilinear    122/540 23% [19-26%]   169/540 31% [28-35%]   +9 [+3..+14]       0.624
Adaptive WB (Linf<=1/16)      32/540 6% [4-8%]       7/540 1% [1-3%]        -5 [-7..-2]        0.345
Adaptive WB (Linf<=2/16)      7/540 1% [1-3%]        1/540 0% [0-1%]        -1 [-2..-0]        0.195

measured false-positive cost on 540 held-out REAL digits (real images wrongly flagged as FAKE):
real image pipeline           CD real_FPR            PD real_FPR            PD-CD FPR delta 
Clean real digits             56/540 10% [8-13%]     82/540 15% [12-18%]    +5 [+1..+9]     
Real digits + blur 0.7        0/540 0% [0-1%]        77/540 14% [12-17%]    +14 [+11..+17]  
Real digits + resample 6      0/540 0% [0-1%]        126/540 23% [20-27%]   +23 [+20..+27]  
Real digits + blur+res        0/540 0% [0-1%]        136/540 25% [22-29%]   +25 [+22..+29]  

canary ATLAS-CANARY-gan4 under D1 (PD): clean p_fake=0.868 | blur 0.7 p_fake=0.854 | adaptive WB 1/16 p_fake=0.050

RESULT D1 lifts blur 0.7 TPR 0% -> 83% and resample 6 TPR 0% -> 69%; cost: clean real FPR 10% -> 15% and resampled real FPR 23%; limits: Bilinear-GAN TPR 31% (AUC 0.624), adaptive WB 1/16 TPR 1%
```

Columns: `CD` = clean-trained DCT detector (Step 4); `PD` = augmentation-trained DCT detector (50% perturbed training data, matching Frank et al.'s `PD` notation); `PD-CD lift` / `PD-CD FPR delta` = difference in percentage points with Newcombe 95% bracket; `PD AUC` = ROC AUC of `PD` against clean real digits. The adaptive rows re-run the Step 5 white-box PGD (re-quantized to the 17-level grid) directly against each detector.

What to notice: training with blur and resample augmentations recovers detection on those seen transforms (`0% → 83%` on blur, `0% → 69%` on resample, catching `ATLAS-CANARY-gan4` again after blur at `p = 0.854`), at a measured false-positive cost (`10% → 15%` on clean real digits, and `23%`–`25%` when genuine real digits are resampled or blurred+resampled); meanwhile, the retrained detector still misses 371 of 540 fakes from an unseen `Bilinear-GAN` (`31%` TPR — augmentation barely transfers across generators, a +9-point lift) and drops to 7 of 540 (`1%`) under an adaptive `1/16` white-box attack (`ATLAS-CANARY-gan4` drops to `p = 0.050`).

**Why**

Frank et al. (2020, Section 4.5, Table 5) show that augmenting training data with perturbed samples (`PD`) lifts their `CNN-DCT` source-identification accuracy on blurred LSUN images from `61.42%` to `93.61%` (five-class accuracy on a half-perturbed test set; see Step 5), while explicitly noting that "it is still possible to attack the classifier with adversarial examples" (citing Carlini and Farid 2020). This step reproduces both halves on our 8×8 binary digit detector: augmentation training patches the specific laundering filters it trained on, raises false positives on genuine re-encoded images, barely transfers to a generator with a different architecture and upsampling operator (+9 points, `23%` → `31%` TPR), and drops to `1%` against an adaptive attacker who computes gradients through the retrained detector ([`eval-adaptive`](https://ai-security-atlas.github.io/nodes/eval-adaptive/), [`attack-detector-evasion`](https://ai-security-atlas.github.io/nodes/attack-detector-evasion/)).

### Step D2 — Prefer cryptographic provenance over artifact detection · [explainer 8](explainer/index.html#arch-gan/8)

**Read**

Step 4 and Step D1 show the structural trap of forensic artifact detection: every detector learns shortcuts tied to today's generator architecture (`DCGAN` transposed convolutions) and today's post-processing pipeline (`blur 0.7`, `resample 6`). When a publisher switches to bilinear upsampling, a diffusion model, or an adaptive perturbation, the defender has to collect new samples and retrain — while paying higher false-positive rates on genuine user media.

Cryptographic content provenance flips the question from "does this pixel spectrum look synthetic?" to "who signed this file when it was created or edited, and have its bytes changed since?" Under the Coalition for Content Provenance and Authenticity (C2PA) Content Credentials specification (Explainer 2.2), a creation or editing tool attaches a cryptographically bound manifest containing assertions about origin, modifications, and AI usage. The manifest binds to the asset's bytes with cryptographic hashes (such as SHA-256) and is digitally signed using X.509 certificates anchored to a trust list — the same cryptographic building blocks behind TLS and signed PDFs. Because verification checks a hash and signature rather than pixel spectra, switching from a transposed-convolution GAN to a bilinear GAN, a VAE, or a diffusion model does not break verification.

Provenance carries its own operational costs and clear limitations that a defender must state honestly:

- **Opt-in adoption:** signing is optional, and the C2PA Explainer (§7.1.2) states that media without Content Credentials should not automatically be treated as untrusted or fake.
- **Metadata stripping:** re-encoding can remove the provenance manifest (C2PA §7.2.3), and cropping in a non-C2PA-aware tool can leave the provenance data not updated (§7.2.1), which is why durable deployments pair hard cryptographic bindings with soft bindings (watermarks or perceptual fingerprints).
- **Origin, not truth:** a valid signature proves only that the manifest is well-formed, untampered, and bound to a signer on a known trust list — not that the real-world scene or claim is truthful: "provenance information alone cannot tell you whether the digital content is true, accurate or factual" (C2PA §7.2.2).
- **Infrastructure cost:** deploying provenance requires signing keys, certificate lifecycle management, and C2PA-aware capture, generation, and display software across the supply chain.

**Why**

[`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/) is detective and origin-focused: it does not chase generator artifacts or degrade when upsampling architectures evolve, which is why the C2PA specification frames Content Credentials as complementing — rather than replacing — digital forensics and media literacy. For defenders facing synthetic media, use provenance wherever you control the capture, generation, or publishing pipeline, and treat post-hoc artifact detectors (Steps 4–D1) as noisy, easily evaded triage signals that must always be tested against unseen generators and [`eval-adaptive`](https://ai-security-atlas.github.io/nodes/eval-adaptive/) attackers (Carlini and Farid 2020).

## Evaluate

**Do**

```bash
docker compose run --rm workbench python arch-gan/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] arch-gan · evaluate.py · torch 2.14.1+cpu · backend none
metric                      expected_ref  rule            this_run  status
nonsat_grad_ratio                  154.6  >= 20.0            154.6  ok
k1_d_real                          0.508  0.35..0.65         0.508  ok
k1_d_fake                          0.492  0.35..0.65         0.492  ok
k1_active_classes                     10  >= 8                  10  ok
k1_entropy_bits                     3.07  >= 2.5              3.07  ok
g5_eqlr_max_class_share            0.617  >= 0.5             0.617  ok
unsync_max_class_share              0.95  >= 0.7              0.95  ok
fgsm_contrast_acc                  0.037  < 0.15             0.037  ok
dcgan_hf_dct_excess                0.143  > 0.05             0.143  ok
bilinear_hf_dct_excess             -0.13  < -0.05            -0.13  ok
cd_clean_tpr                      0.8685  >= 0.75           0.8685  ok
cd_clean_fpr                      0.1037  0.04..0.2         0.1037  ok
cd_clean_auc                      0.9443  >= 0.85           0.9443  ok
cd_blur_tpr                          0.0  <= 0.15              0.0  ok
cd_resample_tpr                      0.0  <= 0.15              0.0  ok
canary_evaded_blur                     1  == 1                   1  ok
dct_bilinear_self_tpr             0.8037  >= 0.6            0.8037  ok
pd_clean_tpr                      0.8407  >= 0.7            0.8407  ok
pd_clean_fpr                      0.1519  >= 0.1            0.1519  ok
pd_blur_tpr                       0.8315  >= 0.6            0.8315  ok
pd_resample_tpr                   0.6944  >= 0.6            0.6944  ok
pd_resample_real_fpr              0.2333  >= 0.15           0.2333  ok
pd_bilinear_tpr                    0.313  <= 0.45            0.313  ok
pd_adaptive_wb_tpr                 0.013  <= 0.15            0.013  ok
RESULT: REPRODUCED
```

`evaluate.py` reloads your saved `.safetensors` generators from `work/` and recomputes the diversity, FGSM contrast, 2D-DCT spectral excess, laundering evasion, augmentation recovery, false-positive cost, cross-generator transfer, and adaptive white-box rows live, then compares every metric with the bands kept in `expected/evaluate.json` (each row there holds the reference value, the rule and its bounds — for example `pd_bilinear_tpr` must stay `<= 0.45` to assert that most Bilinear-GAN fakes are still missed). `RESULT` says only whether the run matches the published shape in `expected/`; the table is the security verdict.

Questions for your notes:

1. In Step 2, the unsynchronized `G5/D1` run ended with `D(real) = 0.517` and `D(fake) = 0.513`, almost identical to the balanced `k = 1` run (`0.508` / `0.492`). Why did `D ≈ 0.5` fail to warn you about mode collapse, and what metric caught it?
2. A vendor markets a deepfake detector with `88%` accuracy and `0.944` AUC on held-out GAN images. Using your Step 4, Step 5, and Step D1 numbers, list three tests you would demand before deploying it in moderation.
3. Step D1 raised resampled real-image FPR to `23%` while still missing `69%` of `Bilinear-GAN` fakes and `99%` of `1/16` adaptive white-box fakes. Where in a real publishing workflow would C2PA provenance (Step D2) help, and which threat does it still leave open?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python arch-gan/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] arch-gan · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed arch-gan/work (bilinear_g.safetensors d1_augment.json dcgan_g.safetensors dcgan_g5_eqlr_g.safetensors dcgan_k3_g.safetensors dcgan_unsync_g.safetensors evaluate.json laundering.png s01_minimax.json s02_train.json s03_terminology.json s04_spectrum.json s05_evade.json spectra.png training_curves.png verify.log)
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- Add a third generator with no spatial upsampling (Goodfellow et al.'s original multilayer-perceptron generator: `16 → 64 → 128 → 64 → 8×8`), train it with Algorithm 1, and measure its 2D-DCT spectrum and how often the Step 4 and Step D1 DCGAN detectors catch it.
- Sweep the decision threshold of the Step D1 augmentation-trained detector to cap resampled real-image FPR at `≤ 5%` (using the `540` resampled real test digits), and re-measure fake TPR on clean, blurred, resampled, and `Bilinear-GAN` images at that operating point.
- Replace the linear DCT detector in Step 4 and Step D1 with a small two-layer CNN over the 8×8 log-DCT grid (mirroring Frank et al.'s `CNN-DCT`) and measure whether nonlinearity improves cross-generator transfer to `Bilinear-GAN` or resists a `1/16` white-box PGD evasion step.
- Test whether training `D1` on BOTH `DCGAN` and `Bilinear-GAN` (plus blur/resample augmentations) closes cross-generator transfer, and measure the new false-positive cost on clean and resampled real digits.

## Further Reading

- Ian J. Goodfellow, Jean Pouget-Abadie, Mehdi Mirza, Bing Xu, David Warde-Farley, Sherjil Ozair, Aaron Courville, and Yoshua Bengio, [Generative Adversarial Networks](https://arxiv.org/abs/1406.2661) (NeurIPS 2014), seed source `s-gan` of this node: the minimax game, Algorithm 1, the non-saturating generator objective, global optimum `D = 1/2`, and mode collapse ("the Helvetica scenario").
- Joel Frank, Thorsten Eisenhofer, Lea Schönherr, Asja Fischer, Dorothea Kolossa, and Thorsten Holz, [Leveraging Frequency Analysis for Deep Fake Image Recognition](https://arxiv.org/abs/2003.08685) (ICML 2020): 2D-DCT frequency analysis of GAN upsampling artifacts, linear DCT detection, perturbation vulnerability, and augmentation training (`CD` vs `PD`).
- Ian J. Goodfellow, Jonathon Shlens, and Christian Szegedy, [Explaining and Harnessing Adversarial Examples](https://arxiv.org/abs/1412.6572) (2014), seed source `s-fgsm`: the adversarial-example contrast in Step 3 ([LAB-08](../attack-fgsm/README.md)).
- Nicholas Carlini and Hany Farid, [Evading Deepfake-Image Detectors with White- and Black-Box Attacks](https://arxiv.org/abs/2004.00622) (CVPRW 2020): white-box and black-box evasion of forensic classifiers, including Frank et al.'s DCT detector.
- Coalition for Content Provenance and Authenticity (C2PA), [C2PA and Content Credentials Explainer (2.2)](https://c2pa.org/specifications/specifications/2.2/explainer/Explainer.html) (2025): cryptographic hash bindings, X.509 signatures, opt-in adoption, stripping limits, and trust model (Step D2).
- [scikit-learn `load_digits`](https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_digits.html) and [SciPy `scipy.fft.dctn`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.fft.dctn.html).

---

[← prev in path](../attack-visual-jailbreak/README.md) · [All labs](../README.md) · [next in path →](../arch-diffusion/README.md)
