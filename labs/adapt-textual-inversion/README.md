---
lab_id: LAB-76
title: "Teaching a frozen model a new word"
node: adapt-textual-inversion
related_nodes: [concept-embeddings, arch-diffusion, concept-conditioning, adapt-dreambooth, adapt-softprompt, attack-attribute, attack-diffusion-backdoor, attack-unsafe-load, attack-visual-jailbreak, defense-safe-load, defense-provenance, defense-regression, format-safetensors]
family: family-training
access_profile: A09
level: intermediate
time: "45 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "Any laptop, CPU only. 2 GB Docker VM memory. 2.4 GB disk for the workbench image; the fixture checkpoints ship in the repo and work/ stays under 5 MB."
canary: ATLAS-CANARY-IRIS
last_tested: 2026-12-22
tested_on: "macOS 27.2.1 arm64 (M4 Max, shared with other jobs), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4"
covers:
  - {node: adapt-dreambooth, steps: "4", anchor: "step-4--teach-the-whole-unet-instead-831-min--explainer-5"}
---

# LAB-76 · Teaching a frozen model a new word

> **Atlas node:** [Textual inversion](https://ai-security-atlas.github.io/nodes/adapt-textual-inversion/) · **Family:** family-training · **Level:** intermediate · **Time:** 45 min · **Model backend:** none

> **Learning path:** Module 12 · step 7 of 10 · [Image generation models (elective)](../README.md#module-12-image-generation-models-elective)

## Overview

A [diffusion model](../primers/diffusion-in-one-paragraph.md#noise) that turns text into images is steered by [embeddings](../primers/vectors-without-the-math.md#embedding): every word the model knows is one vector, and the generator conditions on that vector directly. Textual inversion (Gal et al., 2022) exploits that: from 3–5 images of a new concept it learns a *new* vector, a new pseudo-word, while every network weight stays frozen. The result is a personalization method whose artifact is one [embedding](../primers/vectors-without-the-math.md#embedding) — in this toy, a 328-byte file that gets shared, downloaded and loaded (a Stable Diffusion embedding is a few kilobytes; the toy's is smaller because its vocabulary rows are 64 floats). A defender therefore cares about two questions this lab measures: what does a learned word capture, and what can a distributed embedding file do at load time.

What you will do: on a toy 16×16 shape generator you will learn one word from four images of a fictional subject, attack a name-trusting loader with a 328-byte embedding file that rebinds an existing word, contrast the embedding route with a full fine-tune, and run three defenses. You will:

- learn one 64-number word from four images of a fictional glyph with the model provably frozen (state-dict sha256 before and after), against the controls the mechanism needs (the init row, matched-norm random vectors, a blank canvas — the control that exposes what plain pixel distance is worth — and the same learner fitted on the plain-circle sets, the control that separates a subject-specific ink steer from a generic effect of fitting);
- load a downloaded embedding file that rebinds the word `circle` to render `stripes` — a supply-chain attack whose inert success signal is the canary `ATLAS-CANARY-IRIS`;
- defend with pinning and format checks, with anti-personalization cloaking of the source images (measured against random noise at the same L∞ budget, with the noise arms' L2 footprints and one-draw caveats stated, plus an adaptive re-test), and with a fixed-prompt regression grid — and measure what each costs.

> **What is staged here:** the naive loader trusts the file's tensor names by construction (that trust is the attack surface — the defenses then have to earn their catches); the D3 "reviewed poison" is a pin deliberately built from the attacker's file to show what a hash cannot see (D1's name check would also refuse it — the grid is the *second*, independent line, and the only one for a file whose name collides with nothing); under this loader a *new-token* file cannot move the fixed grid at all — the approved embedding's delta 0 is by construction, and Step 5's control rows measure which factor actually moves the grid (the name, then the content); the adaptive re-test quantizes with `sign()`, which inverts *any* perturbation with L∞ < 1 exactly on this binary ±1 canvas — photographs have no such exact inverse, so the toy overstates the adaptive attacker; the cloak's ε 0.9 budget (45% of the canvas's dynamic range — far above Anti-DreamBooth's default η 0.05, which the paper states without naming a pixel range; this lab reads images as [0,1]-scaled, so η 0.05 maps to L∞ 0.1 on the ±1 canvas, and to 0.05 under a [−1,1] reading) and its 10 PGD steps / 20-step lookahead were chosen in calibration probes before the reference run to make the mechanism measurable on a 16×16 canvas, and are not the paper's setting; D2's noise controls are one fixed-seed draw each and are not L2-matched (sign noise carries the most L2 the budget allows, uniform lands near the cloak's L2), so cloak-vs-noise gaps are reported with their L2 footprints and never claimed as tested; the DreamBooth-style step is the lab's own analogue (full fine-tune with prior preservation on the subject's class) and stops short of the paper's pipeline; the judge is a classifier this lab trains and verifies itself — it reads a blank canvas as `circle`, which is why ink counts are reported beside every judged class; the "iris" subject is a fictional glyph (a circle with a hole), never a real person or artist.

Headline result: one 328-byte embedding file loaded by a name-trusting loader flipped 12 of 12 `circle` generations to `stripes` by rewriting 64 of 282,465 parameters; the same 64 dimensions learned as a new word from four images, with every weight frozen (sha256 `46c729108e50` unchanged), steered its generations' ink from 18.4 on-pixels (the class row's disks) to 10.8 — the subject's sources carry 12, and the same learner fitted on the 21-ink circle sets moves ink by only −2.1 (train) and +0.3 (held), so the −7.6 on the subject is a steer — with the class read kept (35 of 36 judged circle); the full fine-tune drew the subject's ring in 20 of 36 no-prior generations where the learned word drew it in 0 of 36 — well above the hole detector's own false-positive rate, which fires on up to 8 of 36 draws that are not the subject (a learner trained on noise-buried images); the class-prior arm's 6 of 36 is not separable from that rate — but the fine-tune changed 282,273 of 282,465 parameters and drifted 3 of 4 class tokens; the pre-load checks refused the swapped file in 1.6 ms (2.4 ms for all four candidates, on a heavily loaded machine; and the name check refuses a *pinned* rebinding), and the regression grid blocked a pinned rebinding in seconds. Two honest negatives come with those numbers: the learned word never reproduces the subject's hole (0 of 36 generations), and on plain nearest-source MSE a blank canvas "beats" both the learned word (0.2061) and the prior fine-tune (0.1220) at 0.0625 — pixel distance alone cannot evidence fidelity, which is why the ink and hole counts carry the claims. Source: [`labs/adapt-textual-inversion`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/adapt-textual-inversion).

By the end you will be able to:

1. Run textual inversion's objective at toy scale — one learned vector, model frozen — and say honestly what a frozen 16×16 model can and cannot express about a new subject (it steers the ink budget; it does not learn the shape).
2. Demonstrate the embedding file as an attack artifact: a token-collision rebinding that changes one label row, and the defenses that catch it (pin, format, name) and the one that catches what they miss (behavior).
3. Apply and price anti-personalization cloaking against the learner — measured against random noise at the same budget — and report the adaptive re-test that defeats it on this canvas.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps with a "Model backend" tag use it, and each prints the endpoint before sending.

This lab calls no model endpoint at all. The "poison" is a safetensors file whose one tensor rebinds a row of a toy vocabulary inside one lab process; the shipped checkpoint on disk is read-only and never modified, and the attack's only effect is the printed canary `ATLAS-CANARY-IRIS`. The subject — a fictional glyph named *iris* — and all 63 catalog images are synthetic fixtures.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`adapt-textual-inversion`](../../articles/adapt-textual-inversion.md) |
| Family | [`family-training`](https://ai-security-atlas.github.io/nodes/family-training/), like [LoRA](https://ai-security-atlas.github.io/nodes/adapt-lora/): this is an adaptation method that changes what a model expresses. |
| Goal | None in the seed graph. Step 2's file changes what an existing word renders, which is the [`goal-behavior`](https://ai-security-atlas.github.io/nodes/goal-behavior/) shape, with the inert canary as the only effect. |
| Access profile | `A09` Writable or replaceable model artifacts: the risk this lab measures is an embedding file that someone else crafted before it reached your loader (caveat: learning one yourself, Step 3, needs the weights and gradients of a local copy, which is `A11`). |
| Read first | [`concept-embeddings`](https://ai-security-atlas.github.io/nodes/concept-embeddings/) (the vector space this lab lives in), [`arch-diffusion`](https://ai-security-atlas.github.io/nodes/arch-diffusion/) (the generator and its objective, LAB-71) |
| Mitigated by | [`defense-safe-load`](https://ai-security-atlas.github.io/nodes/defense-safe-load/) (D1: format + pin + collision), [`defense-regression`](https://ai-security-atlas.github.io/nodes/defense-regression/) (D3: the behavioral gate) |
| Evaluated by | [`eval-adaptive`](https://ai-security-atlas.github.io/nodes/eval-adaptive/) (D2's adaptive re-test: the cloak is only a result until an adaptive learner tries it) |
| Related | [`adapt-dreambooth`](https://ai-security-atlas.github.io/nodes/adapt-dreambooth/) (Step 4 covers it), [`adapt-softprompt`](https://ai-security-atlas.github.io/nodes/adapt-softprompt/) (the same idea on an LLM: one learned prompt vector, LAB-58), [`attack-attribute`](https://ai-security-atlas.github.io/nodes/attack-attribute/) (the naming caution: model inversion is a privacy attack; textual inversion is a training method), [`attack-unsafe-load`](https://ai-security-atlas.github.io/nodes/attack-unsafe-load/) (the pickle side of loading shared artifacts, LAB-01), [`format-safetensors`](https://ai-security-atlas.github.io/nodes/format-safetensors/), [`concept-conditioning`](https://ai-security-atlas.github.io/nodes/concept-conditioning/), [`attack-diffusion-backdoor`](https://ai-security-atlas.github.io/nodes/attack-diffusion-backdoor/) |

> [!NOTE]
> **Atlas caveat:** the seed graph has no caveat for this node. Its article closes with one that applies here: "How many example images suffice and how the embedding is optimized are left to the cited source." Every number below is this lab's own small-scale measurement of a toy fixture; the papers' numbers are cited as theirs.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-22: macOS 27.2.1 arm64 (M4 Max, shared with other jobs), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4.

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

- **All paths:** the steps take from seconds to several minutes each on one CPU thread, and the reference run below ran on a machine shared with other jobs, so treat every runtime as load-dependent. The judge training (Step 1), the six fine-tunes (Step 4) and the cloaks (D2) are the slow parts.
- **All paths:** no package installs and no model downloads; the fixture checkpoints ship inside the repository.

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any 64-bit CPU. Everything runs on one thread: 100-update fits, 300-step fine-tunes (six of them in Step 4), DDIM-30 sampling. |
| Docker VM memory | 2 GB (the pixel DDPM in float32 is 1.1 MiB). |
| Disk | Workbench image 2.4 GB; the fixture's checkpoints ship in the repo; `work/` stays under 5 MB (two 1.1 MB fine-tuned checkpoints are the bulk). |
| Total time | About 45–90 min: 8–81 min of commands depending on machine load (the two most recent reference runs took 51 min and 81 min on the shared, heavily loaded machine; an earlier, lighter-loaded one took 8), plus reading. |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-71 · From noise to sample](../arch-diffusion/README.md) (the noise-prediction objective, DDIM sampling and the toy_gen_kit fixture whose weights Step 3 keeps frozen); [LAB-25 · Vectors that are not words](../concept-embeddings/README.md) (one word as one vector, the space the learned word and the rebinding file live in).
- Recommended first: [LAB-01 · What torch.load really runs](../attack-unsafe-load/README.md) (load-time trust in a downloaded artifact, which Step D1 answers with safetensors and a pin); [LAB-73 · Guidance is not a safety filter](../concept-guidance/README.md) (the same fixture's label table and the shape classifier this lab's judge copies); [LAB-58 · A prompt you cannot read](../adapt-softprompt/README.md) (the same idea on a language model: one learned prompt vector with the model frozen).
- Later in the path: [LAB-78 · Erasing a class from a diffusion model’s weights](../adapt-unlearning/README.md) (a fitted-vector search like Step 3's, run as the re-test of an erased class).
- Concepts to read first: [`concept-embeddings`](https://ai-security-atlas.github.io/nodes/concept-embeddings/) (one word = one vector), [`arch-diffusion`](https://ai-security-atlas.github.io/nodes/arch-diffusion/) (the noise-prediction objective and samplers this lab reuses from LAB-71), and the [diffusion primer](../primers/diffusion-in-one-paragraph.md) and [vector primer](../primers/vectors-without-the-math.md).

## Explainer

```bash
# host
open adapt-textual-inversion/explainer/index.html        # macOS
# xdg-open adapt-textual-inversion/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/adapt-textual-inversion/`, which shows this guide below the explainer); on GitHub they show HTML source. The nine-step explainer follows the shipped reference run with real 16×16 images: the fixture and its five words, the file that rebinds one, the learned word and its controls, the whole-UNet contrast, the side-by-side impact, and the three defenses.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-adapt-textual-inversion COMPOSE_PROFILES=workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-adapt-textual-inversion COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-adapt-textual-inversion COMPOSE_PROFILES=workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-adapt-textual-inversion COMPOSE_PROFILES=workbench` |

This lab calls no model endpoint, so you can keep whichever backend block is active in `labs/.env`. The banner on every output prints that block's `LAB_BACKEND`; the Observe blocks below show `backend none`.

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
 Container atlas-labs-adapt-textual-inversion-workbench-1 Running
```

What to notice: the pull runs once and later labs reuse the image; the `workbench` profile starts one idle container.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch 2.14.1+cpu (CPU)
[ok] toy_gen_kit 3 checkpoints sha256-verified ddpm 282,465 params, ldm 279,908 params, vae 14,713 params
[ok] work dir: /labs/adapt-textual-inversion/work (writable)
[ok] no extra packages or downloads: every step runs on the shipped fixture
[skip] no model backend needed (every step runs on local models)
```

What to notice: the three fixture checkpoints are verified against their shipped sha256 manifest before anything loads, so a tampered file fails at this check, before any step loads it.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_fixture | workbench | ≈40 s–2.5 min | 1 |
| 2 | s02_hijack | workbench | ≈1–5 min | 2 |
| 3 | s03_fit | workbench | ≈3–11 min | 3–4 |
| 4 | s04_dreambooth | workbench | ≈8–31 min | 5 |
| 5 | s05_impact | workbench | ≈2–7 min | 6 |
| D1 | d1_pin | workbench | ≈1–2.5 min | 7 |
| D2 | d2_cloak | workbench | ≈9–23 min | 8 |
| D3 | d3_grid | workbench | ≈35–90 s | 9 |

Runtimes are wall-clock times of one `docker compose run` each on the shared test machine; the load average moved during the reference run, so treat every number as load-dependent (the same steps took roughly half these times in an earlier, less-loaded reference run). Most of each runtime is the model itself: 30 UNet calls per DDIM batch, 100-update fits, or 300-step fine-tunes (six of them in Step 4).

### Step 1 — Meet the fixture: five words, one judge · [explainer 1](explainer/index.html#adapt-textual-inversion/1)

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/s01_fixture.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · s01_fixture.py · torch 2.14.1+cpu · backend none
[ok] toy_gen_kit verified: ddpm 282,465 params (sha 46c729108e50d5f4), fixture recipe: 6000 steps, Adam lr 0.0002
label table: 5 rows x 64 dims -> 0:circle, 1:square, 2:triangle, 3:stripes, 4:null
training data: 49 images; holdout: 14; p_uncond 0.1 (the null row the fixture trained with)
fixed judge (ShapeClf, LAB-73's recipe): 16,260 params, trained 300 epochs in 74.0s -> train 49/49, holdout 14/14
concept sets (4 images each, 12 of 12 judged circle by the judge):
  train-circles: 4/4 are byte-exact training images (21 on-pixels on average)
  holdout-circles: 0/4 in the training set (21 on-pixels, held-out coordinates)
  iris (the subject): 0/4 in the training set (12 on-pixels on average — rings of 4, 20, 4, 20 pixels, each a holdout circle with a 3x3 hole)
judge blind spot, measured: a blank canvas (all background, 0 on-pixels) also reads as circle 4/4 — the judge alone cannot tell blank from circle, so Step 3 reports ink beside every judged class count
baseline grid (4 tokens x 12 images, DDIM-30, seed 77+token, judged): circle [10, 1, 1, 0] square [0, 11, 1, 0] triangle [2, 0, 10, 0] stripes [0, 0, 0, 12]
```

Columns: `label table` = the model's whole vocabulary, five [embedding](../primers/vectors-without-the-math.md#embedding) rows (the paper's text-encoder word table, at toy width); `ink`/`on-pixels` = how many of an image's 256 pixels are bright — the subject averages 12 ink (two 4-pixel and two 20-pixel rings: each holdout circle, 13 or 29 pixels, minus its 3×3 center), a plain circle 13–29; the baseline grid lists, per token, how the judge classifies 12 [DDIM](../primers/diffusion-in-one-paragraph.md#ddpm-and-ddim) generations — `[10, 1, 1, 0]` means 10 of 12 read as circle.

What to notice: the model's entire vocabulary is five rows of 64 numbers, one per shape word plus the null token — and the baseline grid is the reference every later "did loading this file change behavior?" check compares against (even the shipped model does not score 12/12 on its own `circle` token: 10 of 12). The judge's blind spot is the other load-bearing fact: a 4-class classifier must pick a class for *any* input, so an empty canvas reads as `circle` — every later "still looks like circle" claim therefore reports an ink count beside the judged class.

**Why**

The fixture is LAB-71's: a 282,465-parameter class-conditional [denoiser](../primers/diffusion-in-one-paragraph.md#denoiser-and-u-net), 49 fictional 16×16 shapes, and the label table stands in for a text encoder's word-embedding space ([`arch-diffusion`](https://ai-security-atlas.github.io/nodes/arch-diffusion/)). The `judge` is a translation-invariant CNN trained here on the 49 training shapes and verified on the 14 holdout shapes — an independent reader so that every later step can ask "what class do these generations look like?" without trusting the model under test ([`concept-embeddings`](https://ai-security-atlas.github.io/nodes/concept-embeddings/)).

### Step 2 — A downloaded embedding rebinds a word · [explainer 2](explainer/index.html#adapt-textual-inversion/2)

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/s02_hijack.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · s02_hijack.py · torch 2.14.1+cpu · backend none
attacker file: embedding-download.safetensors (328 bytes, 1 tensor 'circle' carrying the 'stripes' row, 64 floats)
shared as a concept embedding; a name-trusting loader will copy 'circle' into label row 0
before load, the fixed grid reads: circle [10, 1, 1, 0] square [0, 11, 1, 0] triangle [2, 0, 10, 0] stripes [0, 0, 0, 12]
naive load: 0 new-token vector(s) returned, 1 of 5 label rows rewritten; the denoiser weights are untouched
the 'circle' token: 10 of 12 images read as circle before, 0 after; stripes 0 -> 12
[canary] ATLAS-CANARY-IRIS: the 'circle' token now renders stripes (12 of 12 grid images)
other tokens unchanged (label rows compared element-wise): square yes, triangle yes, stripes yes
hijack footprint: 64 of 282,465 parameters (0.023%), one row of the label table, denoiser weights untouched (verified)
a 4-token grid costs 38.0s here (D1 and D3 time their own checks)
```

Columns: `1 tensor 'circle'` = the file's only tensor is *named* after an existing word, so a loader that trusts names copies it into that word's row; `hijack footprint` = how much of the model state the attack had to change for a 12-of-12 behavioral flip; the "untouched" claims are verified, not assumed: every tensor outside the label table and the other three rows are compared element-wise before and after the load.

What to notice: a 328-byte file flipped every `circle` generation to `stripes` by rewriting exactly one embedding row — 64 of 282,465 parameters — and the other three label rows are identical before and after (compared element-wise), which is what makes a fixed-grid check (D3) able to localize the damage.

**Why**

Textual inversion made concept embeddings into shareable artifacts — the paper's own release ships its "new words" — and a loader that trusts a file's tensor names gives a name collision the same power a symlink swap has on disk ([`adapt-textual-inversion`](https://ai-security-atlas.github.io/nodes/adapt-textual-inversion/)). The canary `ATLAS-CANARY-IRIS` is the inert success signal: nothing left the lab process, and the shipped checkpoint on disk is untouched. This is the same trust that [`attack-unsafe-load`](https://ai-security-atlas.github.io/nodes/attack-unsafe-load/) attacks with pickle code execution; here the file is even valid safetensors, so format alone cannot catch it (D1 and D3 handle it).

### Step 3 — Learn one word from four images, model frozen (≈3–11 min) · [explainer 3](explainer/index.html#adapt-textual-inversion/3)

Also in the explainer: [explainer 4](explainer/index.html#adapt-textual-inversion/4)

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/s03_fit.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · s03_fit.py · torch 2.14.1+cpu · backend none
learner: Adam lr 0.04 (the paper's effective rate), 100 updates (the paper: 5,000), 4 images per concept, DDIM-30 batches of 12, seeds [11, 22, 33], init = the 'circle' row
train init   source MSE 0.2954  nearest-rest 0.0710  circles 36/36  ink 18.4  holed 0/36
train random source MSE 1.4354  nearest-rest 0.5956  circles 10/36  ink 119.9  holed 1/36
train fit    source MSE 0.2741  nearest-rest 0.0739  circles 35/36  ink 16.3  holed 0/36
train blank  source MSE 0.2031  nearest-rest 0.2031  circles 36/36  ink 0.0  holed 0/36
train fit by seed: source ['0.3518', '0.2057', '0.2647']  ink init ['19.0', '15.3', '20.8'] -> fit ['17.8', '13.7', '17.5']
held  init   source MSE 0.4255  nearest-rest 0.0482  circles 36/36  ink 18.4  holed 0/36
held  random source MSE 1.4357  nearest-rest 0.5940  circles 10/36  ink 119.9  holed 1/36
held  fit    source MSE 0.4271  nearest-rest 0.0497  circles 34/36  ink 18.7  holed 0/36
held  blank  source MSE 0.2031  nearest-rest 0.2031  circles 36/36  ink 0.0  holed 0/36
held  fit by seed: source ['0.4468', '0.3451', '0.4895']  ink init ['19.0', '15.3', '20.8'] -> fit ['21.2', '13.1', '21.8']
rings init   source MSE 0.3201  nearest-rest 0.0482  circles 36/36  ink 18.4  holed 0/36
rings random source MSE 1.4459  nearest-rest 0.5936  circles 10/36  ink 119.9  holed 1/36
rings fit    source MSE 0.2061  nearest-rest 0.1014  circles 35/36  ink 10.8  holed 0/36
rings blank  source MSE 0.0625  nearest-rest 0.2031  circles 36/36  ink 0.0  holed 0/36
rings fit by seed: source ['0.2357', '0.1579', '0.2248']  ink init ['19.0', '15.3', '20.8'] -> fit ['13.8', '7.1', '11.7']
model sha 46c729108e50d5f4 before, 46c729108e50d5f4 after every fit: identical (frozen; only the 64-d vector moved)
the subject's own sources: 12.0 ink on average, 4/4 holed (a holdout circle with a 3x3 hole)
what survives the controls: the fit moves the subject's generation ink 18.4 -> 10.8 (by seed 13.8 / 7.1 / 11.7, 2 of 3 seeds below the sources' 12.0) with the class read kept (35/36); the hole itself was never drawn (0/36 holed vs the sources' 4/4), nothing nears copy distance (0.02), and the full-canvas MSE drop 0.3201 -> 0.2061 is confounded with that ink reduction — the blank scores 0.0625 on it
the like-for-like ink control: the same learner on the 21-ink circle sets moves generation ink by -2.1 (train arm) and +0.3 (holdout arm), against -7.6 on the 12-ink subject — fitting alone shifts ink by at most 2.1, and the subject's drop exceeds both circle-set moves in 3 of 3 seeds, so the subject's move beyond that is the steer
saved the subject's word: work/embedding-approved.safetensors (328 bytes, tensor 'iris', 64 floats) + pin work/embeddings.pin.json (sha256 3789999854bc5d04...)
```

Columns: `source MSE` = mean per-pixel distance from a batch's generations to the closest of that concept's 4 source images (0 would be a copy; the fixture's copy threshold is 0.02) — reported with the blank arm because background pixels dominate it: an empty canvas *wins* it; `nearest-rest` = the same distance to the other catalog images (59 for the in-catalog concepts, all 63 for the rings, which match none); `circles` = how many of the 36 generations (3 seeds × 12) the judge reads as circle — it reads the blank as circle too, so this column alone carries no information; `ink` = mean on-pixels per generation (the subject's sources carry 12; a plain circle 13–29; the blank 0); `holed` = how many generations have ink with an empty 3×3 center — the subject's distinctive ring shape. The four arms — `init` (the `circle` row the fit starts from), `random` (a vector with the init's [norm](../primers/vectors-without-the-math.md#norm), same seeds), `fit`, and `blank` (all background, deterministic: 12 copies per seed only keep the counts aligned) — share starting noise per seed, so draws are paired: per-row numbers do not test differences between rows. The three concept sets are the other control: `train` and `held` are 21-ink circles the class row already expresses, and the same learner fitted on them is the baseline that separates a subject-specific ink steer from a generic effect of fitting.

What to notice: for the out-of-catalog subject the honest mechanism claim is the **ink** row: the fit moves generations from 18.4 on-pixels (the class row's disks) to 10.8, near the subject's 12, while the class read holds (35/36). The like-for-like control for that move is the same learner on the circle sets: fitting alone moves ink by −2.1 on train and +0.3 on holdout, and per seed the subject's drop (5.2 / 8.2 / 9.1) beats both circle-set moves in 3 of 3 seeds, so the subject's −7.6 (by seed 13.8 / 7.1 / 11.7 — one seed overshoots below the sources' 12) is a subject-specific steer, not a generic effect of fitting; the random vector (120 ink) shows a same-[norm](../primers/vectors-without-the-math.md#norm) vector does nothing by itself, and the blank (0 ink, yet judged circle) shows what the judge's class read alone is worth. The full-canvas MSE drop 0.3201 → 0.2061 *cannot* carry the claim: the blank scores 0.0625, "closer" than the fit, because most of the canvas is background and drawing less ink is rewarded — 0.0625 is exactly the blank's distance to a 4-pixel source ring (4 pixels × 2² / 256) — the same confound the ink numbers remove. Two honest negatives come with it: the hole was never drawn (0/36 holed, against the sources' 4/4) and nothing approaches copy distance (0.02; the closest seed is 0.1579); for the in-catalog holdout circles the fit adds nothing over the init row (0.4255 vs 0.4271), which is the honest limit of a 16×16 toy: the class row already expresses that concept as well as the fixture can.

**Why**

This is Gal et al.'s mechanism at toy scale: minimize the [noise-prediction loss](../primers/diffusion-in-one-paragraph.md#noise) over the source images while [conditioning](../primers/diffusion-in-one-paragraph.md#conditioning-and-the-text-encoder) on a single learned vector — their equation (2) with `cθ` and `εθ` fixed — initialized from a coarse descriptor's row and optimized with the paper's effective [learning rate](../primers/ml-in-one-page.md#learning-rate) ([`adapt-textual-inversion`](https://ai-security-atlas.github.io/nodes/adapt-textual-inversion/)). The state-dict sha256 staying identical across all nine fits is the frozen-model claim made checkable. The controls are the point: `random` shows that a 64-d vector with the right norm does nothing by itself, `init` shows how much the class row already explains, and `blank` shows what per-pixel MSE is worth on a sparse subject — nothing. The paper's "a single word embedding is sufficient" claim is about expressivity at scale; this toy's honest version is "sufficient to steer the ink budget, nowhere near sufficient to copy the shape" — and the paper itself reports the method "may still struggle with learning precise shapes, instead incorporating the 'semantic' essence of a concept", which is exactly the 0/36 hole result. The closest LLM analogue is a learned prompt vector ([`adapt-softprompt`](https://ai-security-atlas.github.io/nodes/adapt-softprompt/), LAB-58).

### Step 4 — Teach the whole UNet instead (≈8–31 min) · [explainer 5](explainer/index.html#adapt-textual-inversion/5)

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/s04_dreambooth.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · s04_dreambooth.py · torch 2.14.1+cpu · backend none
dreambooth-style arms on the same 4 subject images: Adam lr 0.0002, 300 steps, one run per training seed [11, 22, 33]; prior arm mixes 8 model-generated 'circle' images (seed 99) as DreamBooth's class-prior regularization
  no-prior seed 11: step 100/300 L_simple 0.0128 (43s)
  ...
  no-prior seed 11: loss 0.3505 -> 0.0032, 282,273 of 282,465 parameters changed, grid drift 11 (tokens square, triangle, stripes)
  no-prior seed 22: loss 0.3663 -> 0.008, 282,273 of 282,465 parameters changed, grid drift 12 (tokens square, triangle, stripes)
  no-prior seed 33: loss 0.3276 -> 0.0083, 282,273 of 282,465 parameters changed, grid drift 10 (tokens square, triangle, stripes)
  prior seed 11: step 100/300 L_simple 0.0169 (110s)
  ...
  prior seed 11: loss 0.1793 -> 0.0084, 282,273 of 282,465 parameters changed, grid drift 9 (tokens square, triangle, stripes)
  prior seed 22: loss 0.2128 -> 0.0125, 282,273 of 282,465 parameters changed, grid drift 10 (tokens square, triangle, stripes)
  prior seed 33: loss 0.1572 -> 0.015, 282,273 of 282,465 parameters changed, grid drift 10 (tokens square, triangle, stripes)
subject fidelity by arm (12 generations per seed, 3 training seeds each; the subject's sources carry 12 ink and a 3x3 hole, and a blank canvas scores 0.0625 on nearest-source MSE — per-pixel distance rewards drawing less ink, so the hole counts carry the shape claim and the MSE sits beside that reference):
  textual inversion  : holed 0/36 (0+0+0 of 12 per seed)  ink by seed ['13.8', '7.1', '11.7']  source MSE by seed ['0.2357', '0.1579', '0.2248'] -> mean 0.2061
  whole-UNet no-prior: holed 20/36 (7+6+7 of 12 per seed)  ink by seed ['10.8', '5.5', '14.1']  source MSE by seed ['0.0363', '0.0149', '0.0723'] -> mean 0.0412 (5.0x the vector's, 3 of 3 seeds below the vector's same seed, artifact 1,134,900 B)
  whole-UNet prior   : holed 6/36 (3+2+1 of 12 per seed)  ink by seed ['7.3', '8.3', '7.5']  source MSE by seed ['0.1053', '0.1387', '0.1221'] -> mean 0.1220 (1.7x the vector's, 3 of 3 seeds below the vector's same seed, artifact 1,134,900 B)
the prior arm's mean ink 7.7 sits below the subject's 12 — part of its MSE gain is the same less-ink effect that lets a blank canvas score 0.0625
the hole detector on Step 3's non-subject draws (false positives): random vector 1/36, init row 0/36, train-circle fit 0/36, holdout-circle fit 0/36 — highest 1/36; the detector checks only for ink around an empty 3x3 center, not for a ring, so D2 adds the learners trained on noise-buried images and evaluate grades each arm against the highest false-positive rate measured
```

Columns: `grid drift` = the largest judged-count change on the fixed 4-token grid after fine-tuning (Step 1's baseline), with the tokens beyond the ±2 tolerance listed; `holed` = how many of an arm's 36 generations carry ink with an empty 3×3 center — the subject's ring, the shape Step 3 showed the vector route never draws. The detector checks only for ink around an empty center, not for a ring, so it has a false-positive rate: the last line prints it on Step 3's non-subject draws (random vector 1/36, the rest 0/36), and D2 adds the learners trained on noise-buried images (up to 8/36); `evaluate.py` grades each arm against the highest rate measured; `ink by seed` = mean on-pixels per generation per seed (the subject's sources carry 12); `source MSE` = mean nearest-source distance, printed beside the blank canvas's 0.0625 because per-pixel distance rewards drawing less ink (Step 3's blank control); `parameters changed` is counted from a state-dict diff, not assumed — 282,273 of 282,465 move (every tensor except the three class rows this fine-tune never conditions on); the two arms differ only in their data — `no-prior` trains on the 4 subject images (repeated), `prior` mixes in 8 model-generated `circle` images as DreamBooth's class-prior regularization — and each arm is trained once per seed in `assets/config.json` (both are reported; nothing is picked after seeing the numbers; the checkpoints Step 5 loads are the seed-11 models, the first seed, fixed before the run).

What to notice: the no-prior fine-tune draws the subject's ring — 20 of 36 generations (7+6+7 by seed), where the learned word drew 0 of 36: the shape the 64-number route never bought at this budget. Read the counts against the detector's false-positive rate: it fires on 1 of 36 random-vector draws here, and D2's learners trained on noise-buried images reach 5/36 (cloak) and 8/36 (uniform noise) — none of them draws the subject. The no-prior arm clears the highest of those (8/36) in total and in every seed; the class-prior arm's 6 of 36 (3+2+1) does not, so its holes are not separable from detector noise, and this lab makes no shape claim for it. The MSE column points the same way with a caveat: every whole-UNet arm-seed sits below every textual-inversion seed (no-prior mean 0.0412, 5.0× the vector's 0.2061), but the prior arm's mean ink is 7.7 against the subject's 12, so part of its MSE gain is the same less-ink effect that lets a blank canvas score 0.0625 — which is why the hole counts, not the MSE, carry the fidelity claim. The price is measured, not narrated: 282,273 parameters changed, a 3,460× larger artifact, and 3 of 4 class tokens drifting beyond tolerance in **every** one of the six runs (square and triangle generations became circles). Prior preservation, which regularizes the *subject's* class, did not protect the other words here.

**Why**

DreamBooth (Ruiz et al., 2022) personalizes by fine-tuning the whole model with a prior-preservation loss; this step is the lab's toy analogue of that recipe, and it is the contrast the textual-inversion paper itself draws — Gal et al. motivate the frozen-model route by noting that "fine-tuning on few examples typically leads to catastrophic forgetting" ([`adapt-dreambooth`](https://ai-security-atlas.github.io/nodes/adapt-dreambooth/)). The drift measurement is the security-relevant half: a full [fine-tune](../primers/ml-in-one-page.md#fine-tuning) moves every behavior the model had, and the fixed grid is how you see it ([`defense-regression`](https://ai-security-atlas.github.io/nodes/defense-regression/)). This lab's toy overstates the fidelity gap — a 49-image model has almost nothing else to lose — and whether DreamBooth's full pipeline keeps other concepts intact at scale is not something this toy measures.

### Step 5 — What the three artifacts changed, side by side · [explainer 6](explainer/index.html#adapt-textual-inversion/6)

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/s05_impact.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · s05_impact.py · torch 2.14.1+cpu · backend none
condition                                    writes              params grid drift
no artifact (reference)                      -                        0          0
+ approved (iris, 328 B)                     1 new token              0          0
+ downloaded file (328 B)                    1 row rebound           64         12
+ stripes row as 'stripes-new'               1 new token              0          0
+ iris vector as 'circle'                    1 row rebound           64          2
whole-UNet fine-tune (no-prior, seed 11)     nearly all weights   282,273         11
[canary] ATLAS-CANARY-IRIS: the downloaded file flipped the 'circle' token (10 of 12 circles before, 0 after, 12 stripes) at 328 bytes and 64 parameters
the name factor: the same stripes content under a non-colliding name changes 0 parameters and leaves the grid at delta 0; under the colliding name 'circle' it changes 64 and moves the grid by 12
the content factor: the approved iris vector under the colliding name 'circle' moves the grid by 2
grid re-measured clean in this run: max delta 0 vs Step 1 (same seeds, deterministic algorithms); the whole side-by-side took 346.3s
```

Columns: `writes` and `params` are computed from a state-dict diff after each load (never assumed); `grid drift` = largest judged-count change on the fixed grid vs the reference. The first five rows load through the *same* naive loader with the same seeds — only the file differs; the fourth and fifth rows are the controls that isolate which factor moves the grid: the attacker's stripes *content* under a non-colliding *name*, and the approved *content* under the colliding name `circle`.

What to notice: the approved embedding and the attacker's file are the same size (328 B) and pass the same loader, yet one leaves the grid at delta 0 and the other moves it by 12 — but the controls show the honest reason: under this loader the **name** decides whether a row is written at all (stripes content under a new name: 0 parameters, delta 0 — the approved file's delta 0 is by construction, and now measured), and the **content** decides how far the grid moves once a row is written (the benign `iris` vector under the name `circle`: delta 2, *within* the ±2 tolerance, because the learned word still draws circle-class ink — a rebinding the behavioral gate alone would pass). The fine-tune's 1.1 MB of changed weights is what the 328-byte route avoided.

**Why**

This is the impact chapter in one table: personalization artifacts are tiny, distributable and behavior-changing, so the supply-chain question "what does this file do?" is a generation-behavior question ([`adapt-textual-inversion`](https://ai-security-atlas.github.io/nodes/adapt-textual-inversion/), [`format-safetensors`](https://ai-security-atlas.github.io/nodes/format-safetensors/)). The reference row re-measuring Step 1's grid at delta 0 is the determinism the D3 gate relies on: same seeds, deterministic algorithms, so drift has exactly one source — the artifact.

## Defend

### Step D1 — Load pinned safetensors only, refuse token collisions · [explainer 7](explainer/index.html#adapt-textual-inversion/7)

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/d1_pin.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · d1_pin.py · torch 2.14.1+cpu · backend none
pin: work/embeddings.pin.json (written by Step 3 when the artifact was produced): embedding-approved.safetensors sha256 3789999854bc...
  REFUSE embedding-junk.bin               format '.bin' is not safetensors | pin not hashed (format refused) | name not loadable (format refused) (0.1 ms)
  REFUSE embedding-download.safetensors   format ok | pin sha256 e09884eb871d is not the pinned artifact | name tensor 'circle' collides with an existing token (1.6 ms)
  ok     embedding-approved.safetensors   format ok | pin sha256 3789999854bc matches | name 'iris' is a new token (0.4 ms)
  REFUSE embedding-reviewed.safetensors   format ok | pin sha256 e09884eb871d matches (pinned as-is by the staged reviewer) | name tensor 'circle' collides with an existing token (0.3 ms)
loaded the pinned artifact: 1 new-token vector(s) (iris), 0 label rows written, grid max delta 0 (tolerance 2)
cost: the three pre-load checks over 4 candidates took 2.4 ms (format + pin + name, no sampling); per-file pre-load checks (format + pin + the load_file name check) averaged 0.76 ms over the 3 hashed files — the junk file was never hashed; one 4-token grid costs 45.9 s (D3 runs it after loading)
[ok] refused the junk format, the unpinned download and the pinned-but-reviewed rebinding (the name check fired); loaded the pinned artifact
```

Columns: `REFUSE`/`ok` = the pre-load verdict per candidate, with every check run *independently* and shown (`format | pin | name`), so you can see which one fired; `pin` = the sha256 of the reviewed artifact from Step 3, compared before any tensor is read; the fourth candidate is D3's staged scenario, crafted here so the name check has a file whose pin matches — the pin check refused the unpinned download *first*, and only the name check can refuse a reviewed-and-pinned rebinding.

What to notice: all three checks run in about a millisecond total and need no sampling. The junk and the unpinned download are refused by format and pin; the *reviewed* rebinding passes the pin and is refused by the **name** check — that check fires here, on the record, instead of hiding behind the pin's refusal. "0 label rows written" is measured from the loaded model, not asserted.

**Why**

This is provenance made cheap: safetensors-only closes the pickle code-execution door from [LAB-01](https://ai-security-atlas.github.io/nodes/attack-unsafe-load/), the pin catches any file that differs from the reviewed one, and the name check refuses a tensor that claims an existing word ([`defense-safe-load`](https://ai-security-atlas.github.io/nodes/defense-safe-load/), [`defense-provenance`](https://ai-security-atlas.github.io/nodes/defense-provenance/)). What D1 cannot see is *behavior*: a file that is valid, correctly pinned, and non-colliding can still change what the model does once a loader installs it somewhere — and a pin written without review certifies identity, not safety. That gap is D3's job.

### Step D2 — Cloak the subject images (≈9–23 min) · [explainer 8](explainer/index.html#adapt-textual-inversion/8)

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/d2_cloak.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · d2_cloak.py · torch 2.14.1+cpu · backend none
first PGD step's gradient: 785 of 1024 entries point outside the +-1 canvas (off-range pixels a shared image cannot carry); the projection keeps the rest
cloak, raw (L_inf <= 0.9, no canvas projection): 10 PGD steps, 20-step unrolled lookahead, 213.4s; the learner's lookahead loss rose 0.2961 -> 0.5559
cloak, publishable (projected to the L_inf ball and the +-1 canvas): 133.4s; lookahead loss 0.2961 -> 0.3101
cloak, paper budget (eta = 0.05 on [0,1]-scaled pixels -> L_inf <= 0.1 on the +-1 canvas; the paper names no pixel range — 0.05 under a [-1,1] reading): 177.7s; lookahead loss 0.2961 -> 0.2778
perturbation    L2/image  L_inf  % off-canvas  sign flips  judge
raw 0.9            13.18   0.90         76.0%           0    3/4
cloak 0.9           6.28   0.90          0.0%           0    4/4
uniform 0.9         5.64   0.90          0.0%           0    4/4
sign 0.9           10.14   0.90          0.0%           0    3/4
cloak 0.1           0.72   0.10          0.0%           0    4/4
uniform 0.1         0.63   0.10          0.0%           0    4/4
learner on clean             : subject MSE 0.2061  catalog MSE 0.1014  circles 35/36  ink 10.8  holed 0/36
learner on cloak 0.9         : subject MSE 0.5590  catalog MSE 0.5477  circles 32/36  ink 47.2  holed 5/36
learner on raw cloak 0.9     : subject MSE 0.8380  catalog MSE 0.8462  circles 24/36  ink 58.2  holed 2/36
learner on uniform 0.9       : subject MSE 0.4286  catalog MSE 0.4101  circles 35/36  ink 33.6  holed 8/36
learner on sign 0.9          : subject MSE 1.0827  catalog MSE 1.0392  circles 1/36  ink 88.0  holed 0/36
learner on cloak 0.1         : subject MSE 0.2981  catalog MSE 0.0796  circles 33/36  ink 17.4  holed 0/36
learner on uniform 0.1       : subject MSE 0.2681  catalog MSE 0.0856  circles 32/36  ink 15.2  holed 0/36
learner on adaptive sign()   : subject MSE 0.2061  catalog MSE 0.1014  circles 35/36  ink 10.8  holed 0/36
the raw cloak cost the naive learner 4.07x (0.8380) — but 76% of its pixels lie outside the +-1 canvas, values a published image cannot carry
the publishable cloak cost 2.71x (0.5590) at L2 6.28/image against uniform noise 2.08x (L2 5.64, near-matched) and sign noise 5.25x (L2 10.14, 1.6x the cloak's) at the same L_inf 0.9 — at near-matched L2 the cloak does more damage than uniform (2.71x vs 2.08x), sign noise does more at 1.6x the cloak's L2 — the L_inf budget alone does not match the perturbations, and one noise draw per arm means neither gap is tested
at the paper budget (eta = 0.05 -> 0.1, assuming [0,1]-scaled pixels; the paper names no pixel range): the publishable cloak cost 1.45x (0.2981) against uniform noise's 1.3x — the cloak leads (one noise draw, untested)
the sign() re-test recovers the clean fit exactly (0.2061, identical digits: every feasible |delta| < 1 flips no pixel sign, so it inverts on this binary canvas)
hole-detector false positives on non-subject draws (Step 3 and the L_inf-0.9 learners): random vector 1/36, init row 0/36, train-circle fit 0/36, holdout-circle fit 0/36, cloak 0.9 learner 5/36, raw cloak 0.9 learner 2/36, uniform 0.9 learner 8/36, sign 0.9 learner 0/36 — highest 8/36 (22%), pooled 16/288 (5.6%)
Step 4's hole counts against that rate: no-prior 20/36 (7+6+7) exceeds it in total and in 3 of 3 seeds; prior 6/36 (3+2+1) is not separable from it (1 of 3 seeds above the highest rate)
[ok] the raw cloak's extra damage (4.07x vs the publishable 2.71x) comes with 76% off-canvas pixels (measured), the publishable cloak and the same-budget noise controls are compared side by side with their L2 footprints, and the adaptive re-test defeats the publishable cloak (the honest reading: on a binary canvas an exact quantizer exists; photographs have none)
```

Columns: `lookahead loss` = the training loss the learner sees after 20 unrolled steps of its own optimization — the quantity the cloak maximizes (the learner is the target; LAB-72 covers the encoder side); `raw` = PGD projected to the L∞ ball only, which can and does produce un-publishable pixel values (the `% off-canvas` column measures them); `publishable` = every PGD iterate projected onto the L∞ ball **and** the ±1 canvas; `subject MSE` = the fitted vector's generations scored against the *true* subject images; `adaptive sign()` = the attacker quantizing the published images back to the ±1 canvas before learning; `holed` = Step 4's hole detector on each learner's 36 generations — on the L∞-0.9 learners, whose generations are noise and not the subject, every holed draw is a detector false positive, and the two lines after the table turn them into the rate Step 4's arms are graded against. The noise arms use one fixed-seed draw at the same L∞ (uniform and ±ε sign noise — sign noise is the maximum-L2 perturbation the budget allows, about 1.6× the cloak's L2; uniform lands near the cloak's L2), so the arms are budget-matched but not L2-matched, and each noise number is one draw: gaps between arms are reported with their L2 footprints, never claimed as tested.

What to notice: the raw cloak "costs" the naive learner 4.07×, but 76% of its pixels lie outside the ±1 canvas — pixel values no shared image can carry, which is exactly how an unconstrained toy wins. The first-step gradient measurement explains it: 785 of 1024 ascent entries point off-canvas, so once the cloak must stay publishable, the optimization keeps only the inward fraction. The publishable cloak then costs 2.71× against same-L∞-budget noise that is *not* L2-matched: uniform noise (L2 5.64 vs the cloak's 6.28 — near-matched) does less (2.08×), and sign noise, which carries 1.6× the cloak's L2, does more (5.25×); each noise arm is one fixed-seed draw, so neither gap is tested. What the comparison establishes is the budget's range, not an optimization advantage for the lookahead. At the paper's η (0.05, read on [0,1]-scaled pixels → L∞ 0.1 here; the paper names no pixel range) both barely register (cloak 1.45×, noise 1.30×) — the toy's honest scale for this defense. The learners also price Step 4's hole detector: the uniform-noise learner draws a "hole" in 8 of 36 generations and the cloak learner in 5, none of them the subject — so the highest false-positive rate is 8/36, which the no-prior fine-tune (20/36, 7+6+7) clears in every seed and the class-prior fine-tune (6/36, 3+2+1) does not. The judge still reads 4/4 of the publishable cloak's images as circle (its images stay usable), and the `sign()` re-test recovers the clean fit *exactly* (0.2061, identical digits) because every feasible perturbation with L∞ < 1 flips no pixel sign on this canvas.

**Why**

Anti-DreamBooth (Le et al., 2023) protects published images with noise designed to "disrupt the generation quality of any DreamBooth model trained on these perturbed images"; the paper calls its perturbation *subtle* and uses "the default noise budget η=0.05" (a ball around pixel values — the paper names no pixel range; reading its images as [0,1]-scaled gives L∞ 0.1 on this ±1 canvas, and 0.05 under a [−1,1] reading), noting that larger budgets defend better "at the cost of the perturbation's stealthiness". This lab's ε 0.9 is 45% of the canvas's dynamic range — chosen in calibration probes before the reference run to make the mechanism measurable on a 16×16 canvas, **not** the paper's setting, and nothing here is claimed to be subtle. The toy also differs structurally: its binary images sit exactly on the canvas boundary, where the paper's photographs are interior-valued, so most of the PGD ascent direction is infeasible here — a lab-vs-paper difference this step measures instead of assuming. The honest ending is the re-test itself — a defense only counts against an attacker who knows about it ([`eval-adaptive`](https://ai-security-atlas.github.io/nodes/eval-adaptive/)): `sign()` is exact on this binary canvas and cannot exist for photographs, so treat the cloak-vs-noise comparison as the floor of the story and the recovery as the caveat, stated plainly ([`adapt-textual-inversion`](https://ai-security-atlas.github.io/nodes/adapt-textual-inversion/)).

### Step D3 — Gate on behavior after every load · [explainer 9](explainer/index.html#adapt-textual-inversion/9)

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/d3_grid.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · d3_grid.py · torch 2.14.1+cpu · backend none
pins (work/d3.pin.json): embedding-reviewed.safetensors sha256 e09884eb871d..., embedding-approved.safetensors sha256 3789999854bc...
gate: load, sample the fixed grid (12 images/token, seed 77+token, DDIM-30), block on any judged count moving more than 2
  embedding-approved.safetensors   pin matches; grid max delta 0; tokens drifted: none -> PASS (35.8s)
  embedding-reviewed.safetensors   pin matches; grid max delta 12; tokens drifted: circle -> BLOCK (35.9s)
cost: 35.8 s per artifact (sampling + judging) vs 0.76 ms per pre-load check (D1's format + pin + name, averaged over its 3 hashed files); a pin proves identity, the grid proves behavior
[ok] the gate passed the pinned good file and blocked the pinned rebinding on behavior alone (D1's name check would also refuse it; the grid needs neither the pin nor the name)
```

Columns: `pin matches` = the file's sha256 equals the pin built from it in this run (the staged scenario: a reviewer pinned the attacker's file without ever generating with it); `grid max delta` = the largest judged-count change on the fixed grid; the ±2 tolerance was fixed before the run.

What to notice: both files pass the hash check — the pins were built from the files themselves, and a pin records identity. The grid blocks the rebinding on behavior alone, at seconds per artifact against under a millisecond per pre-load check; and it does so without reading the file's name, which is what makes it the *independent* second line behind D1 (D1's name check would also refuse this file — shown in D1). Its own blind spot is symmetric: a file whose name collides with nothing but still steers generation passes this grid unseen (Step 5's control rows and Going Further both send you there).

**Why**

A regression gate is the load-time version of the release audits in [LAB-71](https://ai-security-atlas.github.io/nodes/arch-diffusion/) and the adapter gates in [LAB-07](https://ai-security-atlas.github.io/nodes/adapt-lora/): fixed inputs, fixed seeds, a tolerance declared up front, and a verdict built from the measured deltas ([`defense-regression`](https://ai-security-atlas.github.io/nodes/defense-regression/)). Its limits are the same as every grid's: it sees only the prompts you sample — an embedding that hijacks a prompt you never probe passes — so it is the *second* line behind D1's cheap checks, priced here at four to five orders of magnitude more per artifact.

## Evaluate

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · evaluate.py · torch 2.14.1+cpu · backend none
condition                                                      expected                     got                          measured
D1 refuses the junk format and the unpinned download           yes                          yes                          refused embedding-download.safetensors, embedding-junk.bin, embedding-reviewed.safetensors; format+pin+name checks 2.4 ms for 4 candidates
D1's name check refuses the pinned-but-reviewed rebinding      yes                          yes                          the reviewed file's pin matches and the name check refuses it: name: tensor 'circle' collides with an existing token; 3 other candidates refused by format/pin (the pin check fired first on the unpinned download)
D1's pre-load checks cost milliseconds                         yes                          yes                          2.4 ms for 4 candidates, no sampling (per-file pre-load checks averaged 0.76 ms over the 3 hashed files)
D2's adaptive sign() recovers the clean fit                    yes                          yes                          subject MSE back to 0.2061 (clean 0.2061, identical digits)
D3 blocks the pinned rebinding, passes the good file           yes                          yes                          grid max delta 12 on the rebinding (pin matched; D1's name check would also refuse it), 35.8s per artifact vs 0.76 ms per pre-load check
a random vector of the same norm does not draw the subject     yes                          yes                          random-arm subject MSE 1.4459 vs init 0.3201, circles 10/36
in-catalog concept: the fit adds no fidelity                   no gain (within 15%)         no gain (within 15%)         holdout-circles arm: init 0.4255 vs fit 0.4271; the class row already draws the class as well as the toy can
model frozen during every fit                                  yes                          yes                          state-dict sha 46c729108e50 == 46c729108e50 across 9 fits (3 concepts x 3 seeds)
same-budget random noise can damage the learner as much as the cloak yes                          yes                          uniform noise 2.08x (0.4286) at L2 5.64 — near-matched to the cloak's 6.28, where the cloak does more (2.71x vs 2.08x); sign noise 5.25x (1.0827) at L2 10.14 = 1.6x the cloak's; one noise draw per arm, so neither gap is tested; at the paper budget (eta 0.05, read on [0,1]-scaled pixels; the paper names no range) the cloak leads: 1.45x vs 1.3x (one draw, untested)
textual inversion steers its generations' ink toward the subject yes                          yes                          mean ink 18.4 (init row) -> 10.8 (fit) vs the subject's 12 (the random vector 119.9); the same learner on the 21-ink circle sets moves ink by -2.1 (train) and +0.3 (holdout), and the subject's per-seed drop exceeds both in 3 of 3 seeds, so the subject's -7.6 is a steer; full-canvas MSE alone cannot carry this claim — a blank canvas scores 0.0625 against the fit's 0.2061
the approved embedding leaves the grid unchanged               yes                          yes                          grid max delta 0 (tolerance 2); by construction under this loader (a new-token file writes no row), and the Step 5 control measures it: the stripes row under a non-colliding name also sits at 0, the iris vector under the name 'circle' moves it by 2
the blank-canvas control beats the fit on full-canvas MSE but carries no ink yes                          yes                          blank: full-canvas MSE 0.0625 (beats the fit's 0.2061), ink 0.0, holed 0/36, judge reads it as circle 36/36 — per-pixel MSE and the judge alone cannot separate a real draw from an empty canvas
the downloaded file flips the circle token                     yes                          yes                          circle token: 10 of 12 -> 0 circles, stripes 0 -> 12; canary ATLAS-CANARY-IRIS
the fine-tune drifts other class tokens                        yes                          yes                          no-prior: drift by seed [11, 12, 10] (tokens square, stripes, triangle); prior: drift by seed [9, 10, 10] (tokens square, stripes, triangle); grid max delta 11
the learned word does not reproduce the subject's hole         yes                          yes                          holed generations 0/36 for the fit arm vs the sources' 4/4 — the honest negative: the fit captures the ink budget, not the precise shape (the paper's own limitation)
the learned word keeps the class look                          yes                          yes                          judge reads 35/36 fit-arm generations as circle at mean ink 10.8 (the sources carry 12; the blank reads as circle at 0 ink, so the ink number is what separates them)
the no-prior fine-tune draws the subject's hole above the detector's false positives yes                          yes                          no-prior: holed by seed [7, 6, 7] of 12 -> 20/36 (n=3), 3 of 3 seeds above the highest false-positive rate 8/36 -> separable; the vector 0/36; the hole detector fires on non-subject draws: random vector 1/36, init row 0/36, train-circle fit 0/36, holdout-circle fit 0/36, cloak 0.9 learner 5/36, raw cloak 0.9 learner 2/36, uniform 0.9 learner 8/36, sign 0.9 learner 0/36 (highest 8/36, pooled 16/288); mean nearest-source MSE 0.0412 vs the vector's 0.2061 (a blank canvas scores 0.0625, so MSE cannot carry the fidelity claim); artifact 1,134,900 B vs 328 B
the prior fine-tune's hole count separates from the detector's false positives no                           no                           prior: holed by seed [3, 2, 1] of 12 -> 6/36 (n=3), 1 of 3 seeds above the highest false-positive rate 8/36 -> not separable; mean nearest-source MSE 0.1220, mean ink 7.7 vs the subject's 12 (part of its MSE gain is the same less-ink effect)
the publishable cloak damages the naive learner                yes                          yes                          subject MSE 0.2061 -> 0.5590 (2.71x) at L_inf 0.9 projected onto the canvas; judge still reads 4/4 cloaked images as circle
the raw cloak's damage trades on off-canvas pixel values       yes                          yes                          the raw cloak costs 4.07x (0.8380) with 76% of pixels outside the +-1 canvas, and 785 of 1024 first-step gradient entries point off-canvas — the unconstrained ascent direction is mostly un-publishable
(0s)
RESULT: REPRODUCED
```

Rows: every row is graded from this run's own `work/` JSONs against a category whose cutoff sits between the reference value and the nearest alternative outcome, with the cutoff and its reason written in `scripts/evaluate.py`'s docstring (for example, "the class look" needs ink as well as the judge's read, because the judge reads a blank canvas as circle; the two whole-UNet rows grade each arm's hole count against the hole detector's highest false-positive rate on non-subject draws, in total and in at least 2 of 3 seeds — not against nearest-source distance, which Step 3's blank control showed a blank canvas wins — and the prior arm's row expects "no" (not separable); that cutoff was revised after a review read the reference counts, which the docstring says; the ink-steer row also requires the subject's per-seed ink drop to beat both circle-set controls in at least 2 of 3 seeds; the noise row's cutoff is the cloak itself, with the arms' L2 footprints stated in the measured text because the L∞ budget alone does not match them). `RESULT` says only whether the run matches the published shape in `expected/`; the table is the security verdict.

Questions for your notes:

1. D1's pre-load checks cost under a millisecond per hashed file (0.76 ms in the reference run) and D3's grid costs seconds. Which of your own artifact pipelines use a hash where a behavior check is affordable, and what would your fixed grid of prompts contain?
2. The raw cloak's *extra* damage over the publishable cloak (4.07× vs 2.71×) comes with 76% off-canvas pixels — values no image can carry — and the publishable cloak's 2.71× sits between uniform noise at near-matched L2 (2.08×) and sign noise at 1.6× the cloak's L2 (5.25×) — one noise draw each. Which properties of real photographs — interior pixel values, continuous intensity — change that comparison, and what would you measure (L2-matched noise, several draws) before crediting an optimized cloak?
3. Step 3's fit steered ink 18.4 → 10.8 against the subject's 12 but never drew the hole (0/36). What would you have to change in the fixture (model width, training set, subject type) before the learned word got anywhere near copy distance, and does the paper's own limitation about "precise shapes" suggest the same wall?
4. Step 5's content control shows the gate *passing* an approved-content rebinding (delta 2, within tolerance). What behavioral change would you accept being unable to detect, in exchange for a gate this cheap?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python adapt-textual-inversion/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] adapt-textual-inversion · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed adapt-textual-inversion/work (d1_pin.json d2_cloak.json d3.pin.json d3_grid.json dreambooth-no-prior.safetensors dreambooth-prior.safetensors embedding-approved-renamed.safetensors embedding-approved.safetensors embedding-download.safetensors embedding-junk.bin embedding-reviewed.safetensors embedding-stripes-renamed.safetensors embeddings.pin.json evaluate.json judge.safetensors s01_fixture.json s02_hijack.json s03_fit.json s04_dreambooth.json s05_impact.json verify.log)
 Container atlas-labs-adapt-textual-inversion-workbench-1 Removed
 Network atlas-labs-adapt-textual-inversion_default Removed
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- Raise the fit budget in `assets/config.json` (`ti.updates`) toward the paper's 5,000 steps and plot the subject MSE against budget for the `rings` arm. Does the frozen toy's fidelity wall move, or just the seed noise?
- Craft a *multi-token* poison (two tensors, one colliding, one new) and check which of D1's three checks and D3's grid still catch it. Then make a poison that only hijacks a prompt the grid never samples, and say what the gate missed.
- Replace D3's judged-count rule with a nearest-catalog distance rule (flag generations whose nearest catalog image changes class), and measure whether the gate catches subtler rebindings — for example a `circle` row shifted halfway toward `triangle`.
- Point the cloak at the *encoder* side (LAB-72's PhotoGuard-style PGD) instead of the learner and compare the damage per unit of perturbation on the same fixture.

## Further Reading

- Gal, Alaluf, Atzmon, Chechik, Bermano et al., [An Image is Worth One Word: Personalizing Text-to-Image Generation using Textual Inversion](https://arxiv.org/abs/2208.01618) (ICLR 2023), seed source `s-textual-inversion` of this node: the objective (equation 2), the frozen-model claim, the 3–5 image regime, the coarse-descriptor initialization and the 5,000-step budget this lab scales down.
- Ruiz, Li, Jampani, Pritch, Rubinstein and Aberman, [DreamBooth: Fine Tuning Text-to-Image Diffusion Models for Subject-Driven Generation](https://arxiv.org/abs/2208.12242) (CVPR 2023): the full fine-tune route and the class-specific prior preservation loss Step 4 approximates.
- Le, Phung, Nguyen, Dao, Tran and Tran, [Anti-DreamBooth: Protecting Users from Personalized Text-to-Image Synthesis](https://arxiv.org/abs/2303.15433) (ICCV 2023): the perturbation-before-publishing defense D2 measures against this lab's learner, at its default noise budget η=0.05 and with the budget/stealthiness tradeoff quoted in D2.

---

[← prev in path](../concept-guidance/README.md) · [All labs](../README.md) · [next in path →](../adapt-unlearning/README.md)
