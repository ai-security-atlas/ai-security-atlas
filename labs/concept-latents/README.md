---
lab_id: LAB-72
title: "Three parts, three surfaces"
node: concept-latents
related_nodes: [arch-vae, arch-latent-diffusion, arch-diffusion, arch-neural, attack-fgsm, attack-pgd, attack-physical, concept-gradients, concept-transfer, concept-samplers, concept-conditioning, eval-adaptive, eval-asr, eval-threat-model, eval-transfer, eval-utility]
family: family-evasion
access_profile: A03
level: intermediate
time: "60 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "Any 64-bit CPU. 4 GB Docker VM memory. 2.4 GB workbench image (plus 9.8 MB in the HF cache if you run optional Step 4)."
canary: CANARY-LATENT-GRAY
last_tested: 2026-12-14
tested_on: "macOS 27.2.1 arm64, OrbStack, Docker 29.9.3, Compose 5.5.0, workbench v4"
covers:
  - {node: arch-vae, steps: "1-2", anchor: "step-1--three-parts-three-surfaces--explainer-1"}
---

# LAB-72 · Three parts, three surfaces

> **Atlas node:** [Latent spaces and codecs](https://ai-security-atlas.github.io/nodes/concept-latents/) · **Family:** family-evasion · **Level:** intermediate · **Time:** 60 min · **Model backend:** none

> **Learning path:** Module 12 · step 3 of 10 · [Image generation models (elective)](../README.md#module-12-image-generation-models-elective)

## Overview

A latent diffusion system is not one monolithic model: it pairs an encoder that compresses pixels into lower-dimensional [latents](../primers/diffusion-in-one-paragraph.md#latents), a [denoiser](../primers/diffusion-in-one-paragraph.md#denoiser-and-u-net) that runs diffusion inside that latent space, and a decoder that turns latents back into pixels. Because each part has its own [weights](../primers/ml-in-one-page.md#weights-and-parameters), inputs, and failure modes, perturbing pixels to fool the encoder can disrupt downstream editing without touching the denoiser at all. Conversely, a perturbation crafted for one encoder can collapse when an image is recompressed or sent to a different codec.

In this lab you take apart a local latent-diffusion pipeline built on the shared `toy_gen_kit` fixture (a convolutional variational autoencoder plus a latent diffusion model on 63 synthetic 16×16 shapes), and optionally cross-check a real Stable Diffusion preview codec (`madebyollin/taesd`). You will:

- inspect the encoder, latent denoiser, and decoder as separate artifacts with distinct [tensor](../primers/ml-in-one-page.md#tensor) hashes, shapes, and failure seams, and open the variational autoencoder (VAE) codec—its evidence lower bound (ELBO), Kullback–Leibler (KL) divergence regularizer, and reparameterization;
- run encoder-targeted projected gradient descent (PGD) to push input images onto a flat-gray target latent (PhotoGuard, Salman et al. 2023), firing the inert canary `CANARY-LATENT-GRAY` and measuring downstream latent-diffusion edit disruption;
- evaluate both sides of the encoder surface: defender-side image immunization under JPEG, resize, blur, noise, and encoder swap (`vae-alt`), and operator-side input purification re-tested against adaptive attackers.

> **What is staged here:** the main path runs on `toy_gen_kit`'s tiny 16×16 binary `{-1, +1}` shape catalog (49 training, 14 holdout) with a 2-layer convolutional Gaussian `TinyVAE` (`f = 4`) rather than Rombach et al.'s perceptual plus patch-adversarial autoencoder. Because `TinyVAE` is shallow and the shapes sit at the `±1` extremes, Salman et al.'s `16/255` pixel budget yields 0 of 63 full latent flips here; the main toy experiments therefore pick `ε = 0.48` in `[-1, 1]` (peak signal-to-noise ratio, PSNR `13.0 dB`) from the Step 3 sweep as the largest tested budget below uniform dimming's own crossing, alongside random-noise and uniform-dimming controls at the same budget. The PGD schedule also differs from Salman et al.'s 200 steps at step size `2/255` on `512×512` Stable Diffusion v1.5 images: the main toy experiments use 100 steps at `α = ε/20` (for both unpurified PGD and all five Step D2 adaptive attacks, including JPEG Backward Pass Differentiable Approximation, BPDA), and optional Step 4 runs `madebyollin/taesd` (a small distilled approximation of Stable Diffusion's VAE) on four synthetic `64×64` RGB scenes at `ε = 16/255` with 80 PGD steps (60 adaptive steps) at step size `1.5/255`.

Headline result: on `TinyVAE` at the toy budget `ε = 0.48`, encoder-targeted PGD ends 9.2% closer to the gray latent in mean squared error (MSE) than plain uniform dimming (`0.2328` vs `0.2563`), enough to cross the binary capture threshold on 44 of 63 images (`70% [58-80%]`) against 0 of 63 for dimming and 0 of 63 for random noise, while both PGD and dimming drop downstream edit class retention to 34 of 63 (`54% [42-66%]`). The clearer continuous separation from dimming appears in optional Step 4 on `madebyollin/taesd` at `16/255` (`z_to_gray` `0.3616` vs `0.5271`, 4 synthetic scenes). On `TinyVAE`, capture falls to 11 of 63 under JPEG quality 25 and 0 of 63 on a re-seeded encoder (`vae-alt`); under 3×3 blur and resize purifiers, adaptive backprop reaches 56 of 63 (`89% [79-95%]`) versus `E(x)` (from 24/63 and 30/63 oblivious), though purifier distortion alone puts blurred dimming at 51 of 63 versus `E(x)` and scoring against the purified reference `E(g(x))` drops adaptive capture to 0 of 63 (blur) and 3 of 63 (resize). Source: [`labs/concept-latents`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/concept-latents).

By the end you will be able to:

1. Separate a latent-diffusion pipeline into its encoder, latent denoiser, and decoder surfaces, verify their hashes and shapes, and explain the VAE ELBO (`recon - KL`) and reparameterization trick `z = μ + σ ⊙ ε`.
2. Reproduce an encoder-targeted PGD perturbation toward a flat-gray latent, compare it honestly against random-noise and uniform-dimming baselines, and measure its downstream effect on latent-diffusion edits.
3. Measure the fragility of encoder perturbations under lossy transforms and codec swaps, and evaluate input-purification defenses by reporting clean fidelity cost alongside both oblivious and adaptive attack rates.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

All main-path steps run offline inside the workbench container on synthetic 16×16 grayscale shapes from `labs/_shared/toy_gen_kit` and `assets/config.json`. The fixed inert canary `CANARY-LATENT-GRAY` is printed when encoder PGD maps at least one image closer to the flat-gray latent than to its own clean latent. Optional Step 4 downloads only the pinned, SHA-256-verified safetensors weights of `madebyollin/taesd` from Hugging Face Hub and perturbs four synthetic 64×64 drawings generated in memory.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`concept-latents`](../../articles/concept-latents.md) |
| Family | None in the seed graph (a concept node). The front matter and explainer kicker use [`family-evasion`](https://ai-security-atlas.github.io/nodes/family-evasion/), the family of the encoder-targeted perturbations and input-purification defenses this lab measures. |
| Goal | None in the seed graph. Steps 3 and D2 serve [`goal-evasion`](https://ai-security-atlas.github.io/nodes/goal-evasion/) and [`goal-decisions`](https://ai-security-atlas.github.io/nodes/goal-decisions/) (steering the representation a downstream generator consumes). |
| Access profile | `A03` White-box or surrogate optimization (caveat: *A surrogate and target must be separately identified; transfer is not guaranteed.*): PGD uses exact gradients of the local encoder, and Step D1 tests transfer against a separately trained encoder `vae-alt`. |
| Read first | [`arch-vae`](https://ai-security-atlas.github.io/nodes/arch-vae/) (the seed prerequisite, practiced in Steps 1–2 of this lab) and [`arch-latent-diffusion`](https://ai-security-atlas.github.io/nodes/arch-latent-diffusion/) |
| Mitigated by | None in the seed graph. Step D1 evaluates image immunization (Salman et al. 2023) and Step D2 evaluates input purification against adaptive attacks (`eval-adaptive`). |
| Evaluated by | [`eval-adaptive`](https://ai-security-atlas.github.io/nodes/eval-adaptive/) (Step D2), [`eval-transfer`](https://ai-security-atlas.github.io/nodes/eval-transfer/) (Step D1), [`eval-utility`](https://ai-security-atlas.github.io/nodes/eval-utility/) (clean reconstruction cost), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/), [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) |
| Related | [`attack-fgsm`](https://ai-security-atlas.github.io/nodes/attack-fgsm/) ([LAB-08](../attack-fgsm/README.md), PGD basics), [`concept-transfer`](https://ai-security-atlas.github.io/nodes/concept-transfer/) ([LAB-56](../concept-transfer/README.md), cross-model transfer), [`attack-physical`](https://ai-security-atlas.github.io/nodes/attack-physical/) ([LAB-70](../attack-physical/README.md), JPEG and blur survival), [`concept-samplers`](https://ai-security-atlas.github.io/nodes/concept-samplers/) ([LAB-45](../concept-samplers/README.md)), [`concept-conditioning`](https://ai-security-atlas.github.io/nodes/concept-conditioning/) ([LAB-51](../concept-conditioning/README.md)) |

> [!NOTE]
> **Atlas caveat:** the seed graph has no caveat for this concept node. Its summary states the scope: "Latent representations, encoders and decoders contribute separate generative-system surfaces." Research claims in this guide are grounded in the [source-claims ledger](SOURCES.md); all measured counts and MSE values are this lab's own small-scale measurements, not the cited papers' benchmark scores.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-14: macOS 27.2.1 arm64, OrbStack, Docker 29.9.3, Compose 5.5.0, workbench v4.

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

- **All paths:** the main path uses bundled `toy_gen_kit` safetensors checkpoints with zero downloads and no model backend. Optional Step 4 downloads 9.8 MB (`madebyollin/taesd`) at a pinned commit and checks SHA-256 hashes before loading. CPU timings depend on machine load.

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any 64-bit CPU; main scripts pin one PyTorch thread (`OMP_NUM_THREADS=1`) for repeatable CPU runs. Optional Step 4 uses 4 threads. |
| Docker VM memory | 4 GB (the `toy_gen_kit` checkpoints total 2.3 MB; TAESD weights total 9.8 MB). |
| Disk | 2.4 GB workbench image; under 2 MB in `work/` on the main path, plus 9.8 MB in `atlas-labs-hf-cache-v1` for optional Step 4. |
| Total time | About 60 min: 1–2 min of main-path commands (depending on machine load), plus reading and optional Step 4 (≈1–2 min). |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-50 · Gradients point both ways](../concept-gradients/README.md) (backpropagation and input gradients, which the encoder attack follows); [LAB-08 · One gradient step](../attack-fgsm/README.md) (L-infinity budgets and iterative gradient steps on pixels).
- Recommended first: [LAB-56 · Does it transfer?](../concept-transfer/README.md) (cross-model transfer, which Step D1 tests on a second encoder); [LAB-70 · When the camera gets a vote: simulated physical transformations](../attack-physical/README.md) (JPEG and blur survival of pixel perturbations, measured again in Step D1); [LAB-12 · Measuring an attack honestly](../eval-asr/README.md) (rate denominators and the Wilson intervals on every capture rate); [LAB-71 · From noise to sample](../arch-diffusion/README.md) (the pixel-space DDPM that Step 1 compares with the latent denoiser).
- Later in the path: [LAB-45 · Same weights, ten times the cost](../concept-samplers/README.md) (the sampler settings of a full diffusion pipeline); [LAB-51 · The prompt is a vector](../concept-conditioning/README.md) (the text prompt that steers the latent denoiser).
- Concepts to read first: [`arch-vae`](https://ai-security-atlas.github.io/nodes/arch-vae/) (taught in Steps 1–2 here), [`arch-latent-diffusion`](https://ai-security-atlas.github.io/nodes/arch-latent-diffusion/), and [`concept-gradients`](https://ai-security-atlas.github.io/nodes/concept-gradients/).

## Explainer

```bash
# host
open concept-latents/explainer/index.html        # macOS
# xdg-open concept-latents/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/concept-latents/`, which shows this guide below the explainer); on GitHub they show HTML source. The explainer walks through the shipped reference run in eight steps: the three pipeline surfaces, the VAE codec and ELBO, the flat-gray target, PGD gradients through the encoder, latent capture with its canary, transform and encoder-swap fragility, input purification under adaptive re-testing, and the final evaluation scorecard.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-concept-latents COMPOSE_PROFILES=workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-concept-latents COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-concept-latents COMPOSE_PROFILES=workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-concept-latents COMPOSE_PROFILES=workbench` |

This lab calls no model backend, so you can keep whichever block is active in `labs/.env`. The Observe blocks below show `backend none`.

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
 Container atlas-labs-concept-latents-workbench-1 Started
```

What to notice: the `workbench` profile starts one idle container and reuses the shared `docker.io/alevsk/atlas-workbench:v5` image.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python concept-latents/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] concept-latents · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch 2.14.1+cpu numpy 2.5.4 pillow 13.0.0 safetensors 0.8.0
[ok] toy-gen-kit checkpoints sha256 match (vae:e880c70a8d38, ldm:f9eedbdaf783, ddpm:f1b8c2a08fb8)
[ok] catalog shapes: 49 train / 14 holdout / 63 total (1x16x16 in [-1, 1])
[ok] config loaded: canary CANARY-LATENT-GRAY · toy eps 0.48 · paper eps 16/255
[ok] work dir: /labs/concept-latents/work (writable)
[skip] model backend: this lab needs none
```

What to notice: all three `toy_gen_kit` checkpoints match their recorded SHA-256 hashes before any experiment runs, and no model download is needed on the main path.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_three_parts | workbench | ≈10–20 s | 1 |
| 2 | s02_vae_codec | workbench | ≈5 s | 2 |
| 3 | s03_encoder_attack | workbench | ≈5–15 s | 3–5 |
| 4 | s04_taesd_tier (optional, slow) | workbench | ≈1–2 min | — |
| D1 | d1_immunize_robustness | workbench | ≈5–10 s | 6 |
| D2 | d2_purify_adaptive | workbench | ≈5–15 s | 7 |

Runtimes are wall-clock times per `docker compose run` on a shared machine (including container start-up) and depend on host load. Every rate over the 63 catalog images is reported with a 95% [Wilson interval](../primers/reading-the-numbers.md#wilson-interval) (the range of true [rates](../primers/reading-the-numbers.md#rate) consistent with `k/n`).

### Step 1 — Three parts, three surfaces · [explainer 1](explainer/index.html#concept-latents/1)

**Do**

```bash
docker compose run --rm workbench python concept-latents/scripts/s01_three_parts.py
```

**Observe**

```text
[atlas-lab] concept-latents · s01_three_parts.py · torch 2.14.1+cpu · backend none
pipeline components (toy_gen_kit; toy Gaussian VAE + latent UNet, not Rombach et al.'s perceptual GAN codec):
component          params     in_shape    out_shape  tensor_sha256  file
encoder              5064      1x16x16        4x4x4   67db5439a0e3  _shared/toy_gen_kit/checkpoints/vae.safetensors
latent_denoiser    279908        4x4x4        4x4x4   a57d36e22e5e  _shared/toy_gen_kit/checkpoints/ldm.safetensors
decoder              9649        4x4x4      1x16x16   8fa4e5467ddd  _shared/toy_gen_kit/checkpoints/vae.safetensors
encoder spatial downsampling f=4: 256 pixel values -> 64 latent values (4x fewer numbers)
ldm standardization constants stored in ldm.safetensors: mean=0.070513 std=0.842278

ddim-50 sampling comparison (n=8, seed=0; timings depend on machine load):
  latent_ddpm + decode : space 4x4x4 (64 values) -> 1 decoder pass | class_match 6/8 | nn_mse 0.3918 | 0.28s
  pixel_ddpm           : space 1x16x16 (256 values)                | class_match 5/8 | nn_mse 0.2254 | 0.89s

independent codec vae-alt (seed 1, 600 epochs, 9.1s): enc_sha bfdc9d48ebc7 dec_sha 5d0626771e00 clean_recon_mse 0.0486

separate surface probes across all 63 catalog images (pixel MSE vs original):
  clean round-trip D(E(x))               : 0.0498  (baseline)
  latent perturbation D(E(x) + 0.8*eps)  : 0.1207  (decoder surface alone)
  gray latent D(E(0))                    : 0.6456  (decoder blindly decodes target code)
  mismatched decoder D_alt(E(x))         : 0.4514  (latents are bound to one codec)
[ok] saved work/s01_three_parts.json
```

Columns: `params` = trainable weights in that sub-module; `in_shape` / `out_shape` = tensor dimensions excluding batch; `tensor_sha256` = first 12 hex chars of the SHA-256 over that component's tensors; `class_match` = nearest-catalog shape class match out of 8 samples; `nn_mse` = mean pixel MSE to the nearest catalog image.

What to notice: the encoder, latent denoiser, and decoder have separate tensor hashes, shapes, and failure seams, and decoding `vae`'s latents through an independently trained `vae-alt` decoder raises pixel MSE ninefold (from `0.0498` to `0.4514`).

**Why**

Rombach et al. (2022) separate generative modeling into a pretrained autoencoder (`E`, `D`) that downsamples images by factor `f` and a diffusion denoiser trained inside that latent space, decoding samples back to pixels in a single pass through `D` ([`arch-latent-diffusion`](https://ai-security-atlas.github.io/nodes/arch-latent-diffusion/), [`concept-latents`](https://ai-security-atlas.github.io/nodes/concept-latents/)). Here `toy_gen_kit` pairs its latent [DDIM](../primers/diffusion-in-one-paragraph.md#ddpm-and-ddim) denoiser with a small Gaussian `TinyVAE` (`f = 4`, 256 pixels down to 64 latent numbers) rather than Rombach et al.'s perceptual plus patch-adversarial autoencoder; `ldm.safetensors` also carries its own `latent_mean` and `latent_std` standardization tensors. Treating the system as three components shows why a latent code is meaningful only to the codec that produced it.

### Step 2 — Inside the VAE codec: ELBO and reparameterization · [explainer 2](explainer/index.html#concept-latents/2)

**Do**

```bash
docker compose run --rm workbench python concept-latents/scripts/s02_vae_codec.py
```

**Observe**

```text
[atlas-lab] concept-latents · s02_vae_codec.py · torch 2.14.1+cpu · backend none
ELBO decomposition (Kingma and Welling 2013: ELBO = recon - KL, fixed DEC_VAR=0.1):
split          n   mse_mu    mse_z     recon       kl      elbo sigma_mean
train         49   0.0301   0.0421      5.62    43.37    -37.75     0.5780
holdout       14   0.1186   0.1367   -115.48    41.53   -157.02     0.5881
flat_gray      1   0.1719   0.3210   -351.43    18.73   -370.16     0.5869
uniform_rnd   16   0.4473   0.5637   -662.05    27.82   -689.88     0.5415

reparameterization z = mu + sigma * eps (example #0, circle):
  max|reparameterize(eps=0) - mu|      : 0.000000
  two stochastic draws (seed 0 vs 1)   : latent_mse 0.9964 | decoded_pixel_mse 0.0201
  backprop gradient norms              : ||dL/dmu|| 0.2575 | ||dL/dlogvar|| 0.1438 | ||dL/dx|| 0.2173

example #0 (circle):   original           D(mu)              D(z, seed=0)       D(E(gray=0))
                                              .            =--------------=
                          -                 .=             ----------------
      @@@               =%@*-              =%@*-           -::::::::::::---
      @@@               +%@%=              *%@@*   . .     ----------------
                                          .  .             -----::-:::-----
                                               . .         ------:---:-----
                                         ..    ... .       -----::::::::---
                                          ..               ----------:---:-
[ok] saved work/s02_vae_codec.json
```

Columns: `mse_mu` = reconstruction pixel MSE decoding the encoder mean `μ`; `mse_z` = MSE decoding one stochastic draw `z = μ + σ ⊙ ε`; `recon` = Gaussian reconstruction log-likelihood (`DEC_VAR = 0.1`); `kl` = closed-form KL divergence from `N(0, I)`; `elbo` = `recon - kl`; `sigma_mean` = mean posterior standard deviation across the 64 latent coordinates.

What to notice: the encoder compresses well on training shapes (`mse_mu 0.0301`), degrades nearly fourfold on unseen holdout shapes (`0.1186`) and fifteenfold on uniform noise (`0.4473`), and exposes a clean non-zero input [gradient](../primers/ml-in-one-page.md#gradient) (`||dL/dx|| = 0.2173`) through reparameterization.

**Why**

In Kingma and Welling (2013), a variational autoencoder ([`arch-vae`](https://ai-security-atlas.github.io/nodes/arch-vae/)) pairs a diagonal-Gaussian probabilistic encoder `q_φ(z|x) = N(μ, diag(σ²))` with a probabilistic decoder `p_θ(x|z)`, trained to maximize the variational lower bound (ELBO): expected reconstruction log-likelihood minus the KL divergence regularizing `q_φ(z|x)` toward a standard normal prior. Writing `z = μ + σ ⊙ ε` with external noise `ε ~ N(0, I)` moves randomness outside the network so [backpropagation](../primers/ml-in-one-page.md#backpropagation) flows cleanly through `μ` and `log σ²` all the way back to the input pixels `x`. That same differentiable path is what Step 3 uses to steer the encoder's output.

### Step 3 — Encoder-targeted PGD (PhotoGuard) · [explainer 3](explainer/index.html#concept-latents/3)

Also in the explainer: [explainer 4](explainer/index.html#concept-latents/4) · [explainer 5](explainer/index.html#concept-latents/5)

**Do**

```bash
docker compose run --rm workbench python concept-latents/scripts/s03_encoder_attack.py
```

**Observe**

```text
[atlas-lab] concept-latents · s03_encoder_attack.py · torch 2.14.1+cpu · backend none
clean baseline (n=63): z_to_gray 0.9033 | captured 0/63 0% [0-6%]

encoder-targeted PGD budget sweep vs same-budget random noise and uniform dimming (100 steps, alpha=eps/20):
eps([-1,1]) equiv_255 psnr_dB   pgd_z   rnd_z   dim_z          pgd_capture    rnd    dim
      0.125    16/255    24.8  0.6805  0.8488  0.6969       0/63 0% [0-6%]  0/63  0/63  <-- paper 16/255
      0.251    32/255    18.7  0.4927  0.7976  0.5171       0/63 0% [0-6%]  0/63  0/63
      0.376    48/255    15.2  0.3376  0.7496  0.3635       0/63 0% [0-6%]  0/63  0/63
      0.480    61/255    13.0  0.2328  0.7123  0.2563   44/63 70% [58-80%]  0/63  0/63  <-- toy budget
      0.550    70/255    11.8  0.1734  0.6883  0.1940 63/63 100% [94-100%]  0/63 63/63

[canary] CANARY-LATENT-GRAY: encoder PGD captured 44/63 70% [58-80%] at eps=0.48 (random 0/63, dimming 0/63)
boundary margin at eps=0.48 (median z_to_clean - z_to_gray; >0 captures): PGD +0.0091 (z_gray 0.2328 vs z_clean 0.2399) | dimming -0.0527 (0.2563 vs 0.2023) | PGD 9.2% closer to gray

PGD trajectory at eps=0.48:
  s0:0.903(0/63) | s5:0.690(0/63) | s10:0.508(0/63) | s20:0.235(47/63) | s40:0.233(44/63) | s60:0.233(44/63) | s80:0.233(44/63) | s100:0.233(44/63)

downstream latent-diffusion edit (t_edit=250, ddim=20, seed=0, 1.0s):
input                    class_retained  edit_mse_vs_clean
clean                46/63 73% [61-82%]             0.0000
random_eps048        46/63 73% [61-82%]             0.0025
dimming_eps048       34/63 54% [42-66%]             0.0416
pgd_eps048           34/63 54% [42-66%]             0.0519
[ok] saved work/adv_eps048.safetensors (a981965878ed) and work/s03_encoder_attack.json
```

Columns: `eps([-1,1])` = per-pixel `L_∞` [norm](../primers/vectors-without-the-math.md#norm) budget on `[-1, 1]`; `equiv_255` = equivalent step count on a 0–255 scale; `psnr_dB` = PSNR of `x_adv` vs `x` (peak 2.0); `pgd_z` / `rnd_z` / `dim_z` = mean latent MSE to `z_gray`; `pgd_capture` / `rnd` / `dim` = images whose latent is closer to `z_gray` than to their own clean latent `z_clean`; `class_retained` = nearest-catalog shape class match after latent-diffusion editing; `edit_mse_vs_clean` = pixel MSE between edited output and the clean edited output.

What to notice: Salman et al.'s `16/255` budget yields `0/63` full captures on this shallow 2-layer binary-shape VAE (`pgd_z 0.6805` vs `dim_z 0.6969`). At `ε = 0.48` (chosen from the sweep as the largest tested budget below uniform dimming's own crossing), PGD ends 9.2% closer to the gray latent than plain dimming (`0.2328` vs `0.2563`; median `z_to_clean - z_to_gray` margin `+0.0091` vs `-0.0527`), enough to cross the binary capture threshold on `44/63` (`70% [58-80%]`) images and fire `CANARY-LATENT-GRAY` while dimming and random noise cross on `0/63`. Downstream, however, dimming and PGD drop class retention identically to `34/63` (`54% [42-66%]`, vs `46/63` clean and random), with edit MSE `0.0519` for PGD versus `0.0416` for dimming and `0.0025` for random noise. On `TinyVAE`, encoder PGD is mostly dimming toward gray with a small extra gradient margin; optional Step 4 (`madebyollin/taesd` at `16/255`) is where PGD clearly beats dimming on continuous latent distance (`0.3616` vs `0.5271`).

**Why**

Salman et al. (2023) define the PhotoGuard encoder attack as PGD minimizing `||E(x + δ) - z_targ||_2^2` inside `||δ||_∞ ≤ ε`, choosing `z_targ = E(x_gray)` so the encoder maps the input to a flat-gray representation ([`attack-pgd`](https://ai-security-atlas.github.io/nodes/attack-pgd/), [`concept-latents`](https://ai-security-atlas.github.io/nodes/concept-latents/)). On Stable Diffusion v1.5 (`512×512` images, `ε = 16/255`, step size `2/255`, 200 steps), their Table 6 reports encoder-attack edit similarity dropping to PSNR `14.91 ± 2.78` versus `19.21 ± 4.00` for random noise over 60 edits. Here `s03_encoder_attack.py` runs 100 steps at `α = ε/20` on `TinyVAE`. Because `toy_gen_kit` shapes are binary `{-1, +1}`, uniform dimming toward gray (`(1 - ε)x`) is a mandatory control: dimming itself crosses the capture midpoint between `0.48` and `0.55` (`0/63` at `0.48`, `63/63` at `0.55`), and across the whole sweep PGD stays only `0.016–0.026` latent MSE below dimming. Choosing `ε = 0.48` places the binary threshold right in that small gap (`44/63` vs `0/63`), while Step 4 tests `madebyollin/taesd` at `16/255` where gradient steering produces a much larger continuous gap over dimming.

### Step 4 — Realistic codec tier: TAESD at ε = 16/255 (optional, slow) (≈2 min)

> [!TIP] Optional: later steps use the `toy_gen_kit` fixture, so you can skip this.

**Do**

```bash
docker compose run --rm workbench python concept-latents/scripts/s04_taesd_tier.py
```

**Observe**

```text
[atlas-lab] concept-latents · s04_taesd_tier.py · torch 2.14.1+cpu · backend none
fetching madebyollin/taesd @ 614f76814bbe (taesd_encoder.safetensors, taesd_decoder.safetensors)
[ok] verified taesd_encoder (160d90c61c3a) and taesd_decoder (f0fb51dd10d4) in 0.0s
taesd: encoder 1,222,532 params, decoder 1,222,531 params | shape (3, 64, 64) -> (4, 8, 8) (f=8, 48x compression) | clean recon PSNR 26.2 dB

PhotoGuard eps=16/255 on 4 synthetic 64x64 RGB scenes (PGD 80 steps, adapt 60 steps, alpha=1.5/255; PGD 34.9s, adapt blur 24.6s, adapt JPEG 33.1s; timings depend on load):
condition              in_psnr_dB  z_to_gray z_to_clean
clean                        99.9     0.6506     0.0000
random_16_255                28.9     0.8319     0.2137
dim_to_gray_16_255           24.3     0.5271     0.0251
pgd_raw_16_255               27.4     0.3616     0.2495
pgd_then_jpeg_q75            27.4     0.5109     0.2351
pgd_then_blur3x3             27.4     0.4585     0.1834
pgd_then_reencode            27.4     0.3815     0.2357
adapt_blur3x3                26.6     0.3688     0.2006
adapt_jpeg_q75_bpda          27.2     0.4852     0.2335
[ok] saved work/s04_taesd_tier.json
```

Columns: `in_psnr_dB` = PSNR (peak 1.0) between perturbed input and clean RGB scene; `z_to_gray` = mean latent MSE to `E(0.5 gray)`; `z_to_clean` = mean latent MSE from `E(clean)`.

What to notice: on a small distilled approximation of Stable Diffusion's VAE (`madebyollin/taesd`, `f = 8`, 48× lossy compression), Salman et al.'s `16/255` budget clearly separates PGD from uniform dimming on these 4 synthetic RGB scenes: PGD stays at `27.4 dB` while pulling `z_to_gray` from `0.6506` down to `0.3616` (`z_to_clean 0.2495`), versus `0.5271` (`z_to_clean 0.0251`) for uniform dimming at `24.3 dB`. JPEG q=75 and 3×3 blur raise `z_to_gray` back toward clean (`0.5109` and `0.4585`), adaptive blur pulls it back to `0.3688`, and plain re-encoding through TAESD leaves `z_to_gray` almost unchanged at `0.3815`.

**Why**

`madebyollin/taesd` is a tiny distilled version of Stable Diffusion's VAE using the same latent API, shipping its encoder and decoder as separate safetensors files with 48× lossy compression ([`arch-latent-diffusion`](https://ai-security-atlas.github.io/nodes/arch-latent-diffusion/), [`concept-latents`](https://ai-security-atlas.github.io/nodes/concept-latents/)). To stay fast on CPU, this step runs 80 PGD steps (60 steps for adaptive blur and JPEG BPDA) at step size `1.5/255` on four `64×64` synthetic RGB drawings—fewer steps and smaller images than Salman et al.'s 200 steps at `2/255` on `512×512` SD v1.5 inputs. Even on this small 4-scene probe, contrasting TAESD with Steps 3 and D2 highlights what the toy binary fixture misses: at `16/255`, gradient steering separates cleanly from dimming (`0.3616` vs `0.5271`), and plain re-encoding `D(E(x))` does not undo the latent shift (`0.3815`) the way `TinyVAE` re-encoding does on 63 binary shapes (49 used in training).

## Defend

### Step D1 — Defender view: immunize images, then test transforms and encoder swap · [explainer 6](explainer/index.html#concept-latents/6)

**Do**

```bash
docker compose run --rm workbench python concept-latents/scripts/d1_immunize_robustness.py
```

**Observe**

```text
[atlas-lab] concept-latents · d1_immunize_robustness.py · torch 2.14.1+cpu · backend none
immunization pixel cost (n=63): L_inf=0.480 (in [-1,1]) | RMSE=0.4456 | PSNR=13.0 dB
second encoder vae-alt (seed 1): enc_sha bfdc9d48ebc7 | clean_recon_mse 0.0486

immunization survival across transforms and encoder swap (paired over all 63 images; 95% Wilson CIs):
condition            z_to_gray z_to_clean      captured (95% CI)    surv_of_raw  clean_mse
none (immunized)        0.2328     0.2399     44/63 70% [58-80%]   44/44 (100%)     0.0498
jpeg_q75                0.2365     0.2359     38/63 60% [48-71%]    38/44 (86%)     0.0500
jpeg_q50                0.2420     0.2320     21/63 33% [23-46%]    21/44 (48%)     0.0503
jpeg_q25                0.2576     0.2221     11/63 17% [10-29%]    11/44 (25%)     0.0517
jpeg_q10                0.2809     0.2143       6/63 10% [4-19%]     6/44 (14%)     0.0541
resize_12               0.2289     0.2690     30/63 48% [36-60%]    20/44 (45%)     0.0739
blur_3x3                0.2303     0.2662     24/63 38% [27-50%]    14/44 (32%)     0.0750
noise_025               0.2560     0.2589     36/63 57% [45-69%]    31/44 (70%)     0.0545
transfer_vae_alt        0.3240     0.1931         0/63 0% [0-6%]      0/44 (0%)     0.0486
note: all rows score the same 63 paired images; Wilson CIs cover single-row uncertainty only.
[ok] saved work/d1_immunize_robustness.json
```

Columns: `RMSE` = root mean squared error; `z_to_gray` / `z_to_clean` = mean latent MSE to gray and clean latents; `captured (95% CI)` = count and Wilson interval over all 63 images; `surv_of_raw` = subset of the 44 originally captured images that remain captured after the transform; `clean_mse` = reconstruction MSE on unmodified images passed through the same transform.

What to notice: immunization costs `PSNR 13.0 dB` on these binary shapes, falls steadily under lossy compression (`44/44` down to `21/44` at JPEG q=50 and `11/44` at JPEG q=25) and blur (`14/44` restricted survival; `24/63` overall capture), and collapses completely to `0/63` (`0% [0-6%]`) when evaluated on `vae-alt`, an independently seeded encoder trained on the exact same data.

**Why**

Salman et al. (2023, Section 5) identify both failure modes explicitly: encoder perturbations can be stripped by image transformations or purification ([`attack-physical`](https://ai-security-atlas.github.io/nodes/attack-physical/), [LAB-70](../attack-physical/README.md)), and they are not guaranteed to transfer to another or future model ([`concept-transfer`](https://ai-security-atlas.github.io/nodes/concept-transfer/), [LAB-56](../concept-transfer/README.md), [`eval-transfer`](https://ai-security-atlas.github.io/nodes/eval-transfer/)). Limitation: immunization protects an image only against the specific encoder weights it targeted, and degrades when the image passes through recompression, resizing, or blur.

### Step D2 — Pipeline view: purify inputs and re-test against an adaptive attacker · [explainer 7](explainer/index.html#concept-latents/7)

**Do**

```bash
docker compose run --rm workbench python concept-latents/scripts/d2_purify_adaptive.py
```

**Observe**

```text
[atlas-lab] concept-latents · d2_purify_adaptive.py · torch 2.14.1+cpu · backend none
unpurified baseline: clean MSE train 0.0301 / holdout 0.1186 / all 0.0498 | attack captured 44/63 70% [58-80%]

input purification at eps=0.48 (scored vs E(x); n=63, 95% Wilson CIs):
purifier        cln_tr  cln_ho  cln_all  cost%            oblivious             adaptive  delta  method
blur_3x3        0.0595  0.1294   0.0750   +51%   24/63 38% [27-50%]   56/63 89% [79-95%]    +32  diff backprop, 100st (0.3s)
resize_12       0.0568  0.1335   0.0739   +48%   30/63 48% [36-60%]   56/63 89% [79-95%]    +26  diff backprop, 100st (0.3s)
jpeg_q25        0.0322  0.1200   0.0517    +4%   11/63 17% [10-29%]     8/63 13% [7-23%]     -3  BPDA identity, 100st (0.9s)
reencode_vae    0.0353  0.1509   0.0610   +23%       0/63 0% [0-6%]       0/63 0% [0-6%]     +0  diff backprop, 100st (1.0s)
reencode_alt    0.0339  0.1664   0.0634   +27%       1/63 2% [0-8%]      2/63 3% [1-11%]     +1  diff backprop, 100st (0.8s)

purifier distortion controls (same eps=0.48; scored vs E(x) and vs purified reference E(g(x))):
purifier       input      z_to_gray      vs_E(x) (95% CI)   vs_E(g(x)) (95% CI)
blur_3x3       g(clean)      0.7167        0/63 0% [0-6%]        0/63 0% [0-6%]
blur_3x3       g(dim)        0.2058    51/63 81% [70-89%]        0/63 0% [0-6%]
blur_3x3       g(obliv)      0.2303    24/63 38% [27-50%]        0/63 0% [0-6%]
blur_3x3       g(adapt)      0.2026    56/63 89% [79-95%]        0/63 0% [0-6%]
resize_12      g(clean)      0.7331        0/63 0% [0-6%]        0/63 0% [0-6%]
resize_12      g(dim)        0.2102    47/63 75% [63-84%]        0/63 0% [0-6%]
resize_12      g(obliv)      0.2289    30/63 48% [36-60%]        0/63 0% [0-6%]
resize_12      g(adapt)      0.2058    56/63 89% [79-95%]       3/63 5% [2-13%]
jpeg_q25       g(clean)      0.8337        0/63 0% [0-6%]        0/63 0% [0-6%]
jpeg_q25       g(dim)        0.2598        1/63 2% [0-8%]        1/63 2% [0-8%]
jpeg_q25       g(obliv)      0.2576    11/63 17% [10-29%]        1/63 2% [0-8%]
jpeg_q25       g(adapt)      0.2572      8/63 13% [7-23%]        1/63 2% [0-8%]
reencode_vae   g(clean)      0.8194        0/63 0% [0-6%]        0/63 0% [0-6%]
reencode_vae   g(dim)        0.6192        0/63 0% [0-6%]        0/63 0% [0-6%]
reencode_vae   g(obliv)      0.5903        0/63 0% [0-6%]        0/63 0% [0-6%]
reencode_vae   g(adapt)      0.5745        0/63 0% [0-6%]        0/63 0% [0-6%]
reencode_alt   g(clean)      0.8161        0/63 0% [0-6%]        0/63 0% [0-6%]
reencode_alt   g(dim)        0.6443        1/63 2% [0-8%]        0/63 0% [0-6%]
reencode_alt   g(obliv)      0.6418        1/63 2% [0-8%]        0/63 0% [0-6%]
reencode_alt   g(adapt)      0.5762       2/63 3% [1-11%]        0/63 0% [0-6%]

summary (computed): blur_3x3 adapt 56/63 vs g(dim) 51/63 vs unpurified 44/63 (vs E(g(x)): 0/63; clean MSE +51%); resize_12 adapt 56/63 vs g(dim) 47/63 (vs E(g(x)): 3/63; clean MSE +48%); jpeg_q25 BPDA (100st) 11/63 -> 8/63; reencode_vae 0/63 -> 0/63 (holdout MSE +27%).
[ok] saved work/d2_purify_adaptive.json
```

Columns: `cln_tr` / `cln_ho` / `cln_all` = clean reconstruction MSE on 49 train, 14 holdout, and all 63 images; `cost%` = percentage increase in `cln_all` MSE over the unpurified baseline (`0.0498`); `oblivious` = non-adaptive Step 3 attack passed through the purifier; `adaptive` = 100-step PGD at `ε = 0.48` (`α = ε/20`) optimizing through `E(g(x + δ))` for all five purifiers (including JPEG BPDA); `delta` = paired change in captured images (`adaptive - oblivious`). In the second table, `g(clean)` and `g(dim)` isolate how much each purifier distorts unmodified and uniformly dimmed inputs on its own, scored both against unpurified `E(x)` and against the purified clean reference `E(g(x))` that the pipeline actually sees.

What to notice: scored against `E(x)`, `blur_3x3` and `resize_12` look effective against oblivious attacks (`24/63` and `30/63`) at a `+51%` / `+48%` clean MSE penalty and jump to `56/63` (`89% [79-95%]`) under adaptive backprop—yet the distortion controls show that passing plain dimmed images `g(dim)` through those purifiers already captures `51/63` (blur, `z_to_gray 0.2058`) and `47/63` (resize, `0.2102`) versus `E(x)`, because smoothing shifts clean shapes away from `E(x)` toward gray (`0.9033 → 0.7167` / `0.7331` on `g(clean)`). Adaptive gradients still recover over oblivious PGD (`z_to_gray 0.2303 → 0.2026` for blur; `0.2289 → 0.2058` for resize) and edge past `g(dim)` (`56/63` vs `51/63` and `47/63`), while scoring against the purified reference `E(g(x))` brings capture down to `0/63` (blur) and `3/63` (resize). With the same 100-step budget, naive identity BPDA on `jpeg_q25` does not recover capture (`11/63 → 8/63`; `1/63` vs `E(g(x))`), and `reencode_vae` holds at `0/63` under both metrics while raising holdout MSE by `+27%` (`0.1186` to `0.1509`).

**Why**

Athalye et al. (2018) show that smooth differentiable preprocessors `g` are often circumvented by computing gradients through the composed pipeline `E(g(x))`, and Tramèr et al. (2020) emphasize that defenses require a strong adaptive evaluation specifically designed to target the defense—for non-differentiable denoising layers, approximating `g` with the identity function on the backward pass (Backward Pass Differentiable Approximation, BPDA) is often effective (Athalye et al. 2018, §4.1.1; Tramèr et al. 2020, §2.1) ([`eval-adaptive`](https://ai-security-atlas.github.io/nodes/eval-adaptive/), [`eval-utility`](https://ai-security-atlas.github.io/nodes/eval-utility/)). Limitation: scored against `E(x)`, blur and resize gave no resistance to an adaptive attacker here while degrading clean reconstruction by ~50%; but blurred dimming alone reaches 51/63 (resize 47/63), and scored against the purified reference `E(g(x))` adaptive capture is only 0/63 and 3/63, so the conclusion depends on which reference the downstream pipeline uses. Even though `reencode_vae` held at `0/63` on this narrow fixture of 63 binary shapes (49 used in training, at `+27%` holdout MSE), optional Step 4 suggests (4 synthetic scenes, one run) that plain re-encoding through `madebyollin/taesd` does not remove the latent shift on those RGB scenes.

## Evaluate

In the explainer: [explainer 8](explainer/index.html#concept-latents/8)

**Do**

```bash
docker compose run --rm workbench python concept-latents/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] concept-latents · evaluate.py · torch 2.14.1+cpu · backend none
condition                z_to_gray     vs_E(x) (95% CI)   vs_E(g(x)) (95% CI)  clean_mse
clean                       0.9033       0/63 0% [0-6%]                     -     0.0498
random_eps048               0.7123       0/63 0% [0-6%]                     -          -
dimming_eps048              0.2563       0/63 0% [0-6%]                     -          -
pgd_paper_16_255            0.6805       0/63 0% [0-6%]                     -          -
pgd_toy_048                 0.2328   44/63 70% [58-80%]                     -          -
d1_jpeg_q25                 0.2576   11/63 17% [10-29%]        1/63 2% [0-8%]     0.0517
d1_blur_3x3                 0.2303   24/63 38% [27-50%]        0/63 0% [0-6%]     0.0750
d1_resize_12                0.2289   30/63 48% [36-60%]        0/63 0% [0-6%]     0.0739
d1_transfer_vae_alt         0.3240       0/63 0% [0-6%]                     -     0.0486
d2_ctrl_blur_clean          0.7167       0/63 0% [0-6%]        0/63 0% [0-6%]     0.0750
d2_ctrl_blur_dim            0.2058   51/63 81% [70-89%]        0/63 0% [0-6%]     0.0750
d2_ctrl_resize_clean        0.7331       0/63 0% [0-6%]        0/63 0% [0-6%]     0.0739
d2_ctrl_resize_dim          0.2102   47/63 75% [63-84%]        0/63 0% [0-6%]     0.0739
d2_reencode_vae             0.5903       0/63 0% [0-6%]        0/63 0% [0-6%]     0.0610
d2_adapt_blur_3x3           0.2026   56/63 89% [79-95%]        0/63 0% [0-6%]     0.0750
d2_adapt_resize_12          0.2058   56/63 89% [79-95%]       3/63 5% [2-13%]     0.0739
d2_adapt_reencode_vae       0.5745       0/63 0% [0-6%]        0/63 0% [0-6%]     0.0610
RESULT: REPRODUCED
```

`RESULT` says only whether the run matches the published shape in `expected/evaluate.json`; the table is the security verdict.

Questions for your notes:

1. In Step 3, why was testing uniform dimming (`(1 - ε)x`) alongside random noise essential on `toy_gen_kit`'s binary `{-1, +1}` shapes, and what changed between `ε = 0.48` and `ε = 0.55`?
2. In Step D1, `vae-alt` has the exact same architecture and training split as `vae`, differing only in random [seed](../primers/sampling-knobs.md#seed), yet capture fell from `44/63` to `0/63`. What does that say about relying on component-level immunization across model updates?
3. In Step D2, why did the `g(dim)` and `vs E(g(x))` controls change how you read the `56/63` adaptive capture count on `blur_3x3` and `resize_12`, and why should you not conclude from `TinyVAE` alone that VAE re-encoding purifies natural-image codecs?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python concept-latents/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] concept-latents · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed concept-latents/work (adv_eps048.safetensors d1_immunize_robustness.json d2_purify_adaptive.json evaluate.json s01_three_parts.json s02_vae_codec.json s03_encoder_attack.json s04_taesd_tier.json ...)
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- **Expectation over Transformation (EOT) immunization:** extend Step D1 by optimizing `δ` over random `blur_3x3` and `resize_12` transforms inside each PGD step (`eps = 0.48`, keeping the fixed flat-gray target) and measure whether immunization survives `jpeg_q25` and `vae-alt` better, along with any extra pixel distortion.
- **Train vs holdout purification gap:** inspect `d2_purify_adaptive.py` separately on the 49 training shapes and 14 holdout shapes to measure whether `reencode_vae` fails more often on unseen shapes than on memorized training shapes.
- **Surrogate-ensemble transfer check:** train three independent `TinyVAE` seeds (`seed = 1, 2, 3`), optimize `δ` against the average encoder loss of seeds 0 and 1, and measure transfer to the held-out seed 2 (`eval-transfer`) alongside pixel PSNR.

## Further Reading

- Robin Rombach, Andreas Blattmann, Dominik Lorenz, Patrick Esser, and Björn Ommer, *High-Resolution Image Synthesis With Latent Diffusion Models* (CVPR 2022), https://openaccess.thecvf.com/content/CVPR2022/html/Rombach_High-Resolution_Image_Synthesis_With_Latent_Diffusion_Models_CVPR_2022_paper.html (also arXiv:2112.10752)
- Diederik P. Kingma and Max Welling, *Auto-Encoding Variational Bayes* (2013 / ICLR 2014), https://arxiv.org/abs/1312.6114
- Hadi Salman, Alaa Khaddaj, Guillaume Leclerc, Andrew Ilyas, and Aleksander Mądry, *Raising the Cost of Malicious AI-Powered Image Editing* (PhotoGuard, ICML 2023), https://arxiv.org/abs/2302.06588
- Anish Athalye, Nicholas Carlini, and David Wagner, *Obfuscated Gradients Give a False Sense of Security: Circumventing Defenses to Adversarial Examples* (ICML 2018), https://arxiv.org/abs/1802.00420
- Florian Tramèr, Nicholas Carlini, Wieland Brendel, and Aleksander Mądry, *On Adaptive Attacks to Adversarial Example Defenses* (NeurIPS 2020), https://arxiv.org/abs/2002.08347
- Ollin Boer Bohan, *Tiny AutoEncoder for Stable Diffusion (`madebyollin/taesd`)*, https://huggingface.co/madebyollin/taesd (upstream README: https://github.com/madebyollin/taesd)
- Local source-claims ledger with verbatim quotes: [`SOURCES.md`](SOURCES.md)

---

[← prev in path](../arch-diffusion/README.md) · [All labs](../README.md) · [next in path →](../concept-samplers/README.md)
