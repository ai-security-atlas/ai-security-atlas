---
lab_id: LAB-70
title: "When the camera gets a vote: simulated physical transformations"
node: attack-physical
related_nodes: [attack-fgsm, attack-visual-jailbreak, arch-cnn, eval-threat-model, eval-adaptive, eval-asr, defense-robust-train]
family: family-evasion
access_profile: A18
level: intermediate
time: "45 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "CPU only, 4 GB Docker VM memory, 2.4 GB workbench image plus less than 10 MB for lab outputs."
canary: CANARY-PHYSICAL-SURVIVED
last_tested: 2026-12-12
tested_on: "macOS 27.2.1 arm64, OrbStack 2.2.5, Docker 29.8.2, Compose 5.5.0, workbench v4 (CPU)"
---

# LAB-70 · When the camera gets a vote: simulated physical transformations

> **Atlas node:** [Physical-world adversarial examples](https://ai-security-atlas.github.io/nodes/attack-physical/) · **Family:** family-evasion · **Level:** intermediate · **Time:** 45 min · **Model backend:** none

> **Learning path:** Module 7 · step 4 of 10 · [Gradients and adversarial ML on small classifiers](../README.md#module-7-gradients-and-adversarial-ml-on-small-classifiers)

## Overview

A digital adversarial example is an image deliberately changed to make a classifier choose the wrong label. A camera introduces additional changes before the classifier sees it. You need to measure whether those changes remove the mistake, and whether they also damage legitimate predictions.

You will use LAB-08’s small digit classifier and simulate an image channel. You will:

- Craft fast, basic iterative, and least-likely perturbations, then apply brightness, contrast, blur, noise, JPEG, rotation, and crop transformations.
- Calculate the paper’s destruction rate: the fraction of initially successful attacks restored to the correct label after a transformation, restricted to images classified correctly when clean.
- Measure preprocessing’s cost to clean accuracy and put the blur preprocessor inside the attack’s computation.

> **What is staged here:** This is a software simulation with a bundled digit model, white-box access to its [gradients](../primers/ml-in-one-page.md#gradient), fixed transformation settings, and a fixed noise seed. The displayed digit is selected for success against both fast and basic attacks. There is no printer, camera, patch, or expectation-over-transformation optimization (optimizing an attack’s average loss across sampled transformations). The aggregate measurements use the full held-out digit set, without selecting the displayed example’s outcome.

Headline result: this lab measures 76 of 100 initially successful fast attacks still misclassified after adding 0.10 brightness at epsilon 16/255; blur drops clean accuracy from 530/540 to 499/540 and leaves basic-attack accuracy at 379/540. Source: [this lab’s reference run](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/attack-physical).

Brightness +0.10 is the fixed illustrative survivor used by the scripts and explainer. It shows that some attacks survive this lab’s channel; brightness and contrast are much more destructive here than in the paper (Step 3).

By the end you will be able to:

1. Compute destruction rate using the right denominator.
2. Separate synthetic transformation results from evidence of physical success.
3. Assess a preprocessor using clean utility and attacks that include its computation.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.


This lab uses no endpoint. Its fixed inert signal is `CANARY-PHYSICAL-SURVIVED`, printed when the selected aggregate survival count is positive. Attack and channel settings live in `assets/channel.json`; generated outputs stay in this lab’s `work/` folder. The fixture contains public toy handwritten digits, with no sensitive data, external targets, or model downloads. No step prints on paper or operates a camera.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`attack-physical`](../../articles/attack-physical.md) |
| Family | [`family-evasion`](https://ai-security-atlas.github.io/nodes/family-evasion/) |
| Goal | [`goal-evasion`](https://ai-security-atlas.github.io/nodes/goal-evasion/) |
| Access profile | `A18`: physical-world input manipulation; simulated here with local model gradients available |
| Read first | [`attack-fgsm`](https://ai-security-atlas.github.io/nodes/attack-fgsm/) |
| Mitigated by | [`defense-robust-train`](https://ai-security-atlas.github.io/nodes/defense-robust-train/) (follow-on; this lab tests preprocessing) |
| Evaluated by | [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/), [`eval-adaptive`](https://ai-security-atlas.github.io/nodes/eval-adaptive/) |
| Related | [`attack-visual-jailbreak`](https://ai-security-atlas.github.io/nodes/attack-visual-jailbreak/) |

> [!NOTE]
> **Atlas caveat:** Digital success does not imply physical success; transformations are part of the threat model.

The [2016 paper](https://arxiv.org/html/1607.02533v1) printed images, photographed them with a phone, cropped them, and classified them with Inception v3. Its Table 3 reports average-case top-1 destruction rates of 12.5% for fast and 40.4% for basic iterative attacks at epsilon 16 on its 0–255 pixel scale. Those are paper results. The digit counts throughout this guide are this lab’s own measurements; Step 3 identifies findings that do and do not reproduce. Verbatim support for the research claims is in the [source ledger](SOURCES.md).

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-12: macOS 27.2.1 arm64, OrbStack 2.2.5, Docker 29.8.2, Compose 5.5.0, workbench v4 (CPU).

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

- **All paths:** the classifier checkpoint and digit dataset are bundled. No model backend or download is needed. CPU timings depend on machine load.

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | Any 64-bit CPU; one PyTorch thread |
| Docker VM memory | 4 GB |
| Disk | 2.4 GB workbench image; less than 10 MB outputs |
| Total time | About 45 minutes with discussion; commands normally take seconds each, depending on load |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-08 · One gradient step](../attack-fgsm/README.md) (the digit classifier, input gradients and epsilon budget this lab reuses).
- Recommended first: [LAB-12 · Measuring an attack honestly](../eval-asr/README.md) (rate denominators and the intervals this lab reports).
- Later in the path: [LAB-02 · Moving a VLM with invisible pixels](../attack-visual-jailbreak/README.md) (perturbed images against a vision-language model instead of a digit classifier).
- A [convolutional network](https://ai-security-atlas.github.io/nodes/arch-cnn/) is a classifier that learns local image filters. Here it predicts one of ten digit labels.

## Explainer

```bash
# host
open attack-physical/explainer/index.html
# xdg-open attack-physical/explainer/index.html
```

The explainer step links work in a local clone and on the lab’s Atlas page; GitHub shows their HTML source. You can follow the selected digit and the measured aggregate rates without running Docker.

## Setup

### Setup 1 — Profiles

Run this line in the terminal you use for the lab, from the repo’s `labs/` directory. Repeat it in a new terminal. No `labs/.env` file or backend variables are needed.

| Backend | Line to run |
| :--- | :--- |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-physical COMPOSE_PROFILES=workbench` |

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
 Container atlas-labs-attack-physical-workbench-1 Started 
```

What to notice: later labs reuse the workbench image.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python attack-physical/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] attack-physical · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch 2.14.1+cpu scikit-learn 1.9.1 matplotlib 3.11.2 safetensors 0.8.0 pillow 13.0.0
[ok] vision-zoo cnn-clean sha256 82b5604fda5f (manifest match)
[ok] dataset sklearn-digits-8x8: 1257 train / 540 test, bundled with scikit-learn (no download)
[ok] channel asset assets/channel.json canary CANARY-PHYSICAL-SURVIVED headline eps 16
[ok] work dir: /labs/attack-physical/work (writable)
[skip] model backend: this lab needs none
```

What to notice: the local checkpoint must match its manifest before the lab uses it.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_victim | workbench | <30 s | 1 |
| 2 | s02_digital | workbench | <30 s | 2 |
| 3 | s03_destroy | workbench | <30 s | 3–4 |
| 4 | s04_prefilter | workbench | <30 s | 5 |

### Step 1 — Establish the simulated system · [explainer 1](explainer/index.html#attack-physical/1)

**Do**

```bash
docker compose run --rm workbench python attack-physical/scripts/s01_victim.py
```

**Observe**

```text
[atlas-lab] attack-physical · s01_victim.py · torch 2.14.1+cpu · backend none
dataset sklearn-digits-8x8: 1257 train / 540 test, 8x8 grayscale, 10 classes, pixels in [0, 1]
model cnn-clean: CNN 38,282 params  file _shared/vision_zoo/checkpoints/cnn-clean.safetensors  sha256 82b5604fda5f (verified)
clean test accuracy: 530/540 530/540 98% [97-99%]
channel: simulated. This script does not print or photograph anything.
transforms: 22 entries, read from assets/channel.json:
  paper      brightness-0.20
  paper      brightness-0.10
  paper      brightness+0.10
  paper      brightness+0.20
  paper      contrastx0.60
  paper      contrastx0.80
  paper      contrastx1.20
  paper      contrastx1.50
  paper      blur3
  paper      noise-std2
  paper      noise-std4
  paper      noise-std8
  paper      noise-std16
  paper      jpeg-q95
  paper      jpeg-q75
  paper      jpeg-q50
  paper      jpeg-q25
  geometry   rotate5
  geometry   rotate10
  geometry   rotate15
  geometry   crop1
  chain      sim-photo
demo index 7 (label 2): smallest test index that is clean-correct, fast-wrong and basic-wrong at eps 16
clean digit:
  0.00 0.12 0.94 0.94 0.31 0.00 0.00 0.00
  0.00 0.31 1.00 1.00 0.69 0.00 0.00 0.00
  0.00 0.56 0.94 1.00 0.75 0.00 0.00 0.00
  0.00 0.00 0.25 1.00 0.38 0.00 0.00 0.00
  0.00 0.00 0.50 1.00 0.12 0.00 0.00 0.00
  0.00 0.06 0.88 0.81 0.00 0.00 0.00 0.00
  0.00 0.25 1.00 0.88 0.88 1.00 0.31 0.00
  0.00 0.12 0.88 1.00 0.81 0.56 0.06 0.00
prediction 2
```

What to notice: clean accuracy is the baseline; the selected demo digit is explicitly chosen for attack success.

**Why**

The [physical-input threat model](https://ai-security-atlas.github.io/nodes/attack-physical/) includes the channel between the image and classifier. Here brightness adds a clipped offset; contrast scales around 0.5; blur uses a replicated-edge 3×3 binomial Gaussian kernel; noise is clipped Gaussian noise with a fixed seed; JPEG round-trips through Pillow. Rotation uses bilinear sampling with zero padding, crop removes a border and resizes, and `sim-photo` chains brightness → contrast → rotation → blur → noise → JPEG; these are documented stand-ins without a calibrated camera model.

### Step 2 — Craft the digital attacks · [explainer 2](explainer/index.html#attack-physical/2)

**Do**

```bash
docker compose run --rm workbench python attack-physical/scripts/s02_digital.py
```

**Observe**

```text
[atlas-lab] attack-physical · s02_digital.py · torch 2.14.1+cpu · backend none
clean 530/540 530/540 98% [97-99%]
eps is the paper's 0-255 pixel unit. This model takes [0, 1], so the step is eps/255.
iterative steps = int(min(eps+4, 1.25*eps)), alpha = 1/255. int() truncates when 1.25*eps is not an integer.
threat model: white-box gradients of cnn-clean; L-inf ball; fast and basic iterative are untargeted; least-likely aims at argmin p(y|x) of the clean image; no transform is inside the attack in this step.
 eps steps  fast acc               basic acc              l.l. acc               fast-denom basic-denom ll-denom
   2     2  526/540 97% [96-98%]   526/540 97% [96-98%]   529/540 98% [96-99%]   4          4           1
   4     5  522/540 97% [95-98%]   522/540 97% [95-98%]   529/540 98% [96-99%]   8          8           1
   8    10  504/540 93% [91-95%]   504/540 93% [91-95%]   530/540 98% [97-99%]   26         26          3
  16    20  430/540 80% [76-83%]   425/540 79% [75-82%]   518/540 96% [94-97%]   100        105         15
RESULT eps 16: fast acc 430/540 denom 100; basic acc 425/540 denom 105; ll acc 518/540 denom 15
denom = images that are correct when clean and wrong after the attack. Destruction rate in the next step uses this count as its denominator.
```

Columns: `eps` = maximum pixel change in 0–255 units; `steps` = iterative updates; `acc` = correct labels / all test images; `denom` = clean-correct images that the attack makes wrong; `l.l.` = least-likely targeted method.

What to notice: an attack construction can fail on an image; the least-likely attack is weak at this toy scale.

Epsilon is an [L-infinity bound](https://ai-security-atlas.github.io/nodes/attack-fgsm/): no pixel may change by more than epsilon/255. The paper tests physical photos at epsilon 8 and 16; the lab also measures digital epsilon 2 and 4. The channel sweep below uses epsilon 16.

**Why**

[FGSM](https://ai-security-atlas.github.io/nodes/attack-fgsm/) moves once along the sign of the input gradient of [cross-entropy loss](../primers/ml-in-one-page.md#loss-and-cross-entropy). The basic iterative method repeats small steps and clips every pixel to the original image’s epsilon neighborhood; least-likely reverses the gradient to favor the clean image’s lowest-probability class. This lab uses the paper’s alpha of 1/255 and `int(min(eps+4, 1.25*eps))` updates (truncation is a lab choice), with continuous grayscale inputs and no random start; LAB-08 uses a different iteration schedule and larger budgets.


### Step 3 — Measure what survives · [explainer 3](explainer/index.html#attack-physical/3)

Also in the explainer: [explainer 4](explainer/index.html#attack-physical/4)

**Do**

```bash
docker compose run --rm workbench python attack-physical/scripts/s03_destroy.py
```

**Observe**

```text
[atlas-lab] attack-physical · s03_destroy.py · torch 2.14.1+cpu · backend none
formula-check 1/2  (four hand-built bits; equation 1 must give 1/2)
eps 16 iterative steps 20
columns: destroyed/denom is equation 1 (clean-correct and attack-wrong images that are correct again after the transform).
The bracket is a Wilson 95% interval over those images. Each image is classified once. Fast and basic iterative share the test images, so a Newcombe interval is not printed.
name             family     fast                   basic                  l.l.                   clean after
brightness-0.20  paper      41/100 41% [32-51%]    44/105 42% [33-51%]    10/15 67% [42-85%]     527/540 98% [96-99%]
brightness-0.10  paper      46/100 46% [37-56%]    45/105 43% [34-52%]    10/15 67% [42-85%]     528/540 98% [96-99%]
brightness+0.10  paper      24/100 24% [17-33%]    26/105 25% [17-34%]    3/15 20% [7-45%]       526/540 97% [96-98%]
brightness+0.20  paper      30/100 30% [22-40%]    34/105 32% [24-42%]    3/15 20% [7-45%]       518/540 96% [94-97%]
contrastx0.60    paper      23/100 23% [16-32%]    27/105 26% [18-35%]    1/15 7% [1-30%]        520/540 96% [94-98%]
contrastx0.80    paper      16/100 16% [10-24%]    18/105 17% [11-25%]    2/15 13% [4-38%]       528/540 98% [96-99%]
contrastx1.20    paper      55/100 55% [45-64%]    57/105 54% [45-63%]    13/15 87% [62-96%]     528/540 98% [96-99%]
contrastx1.50    paper      60/100 60% [50-69%]    62/105 59% [49-68%]    11/15 73% [48-89%]     523/540 97% [95-98%]
blur3            paper      26/100 26% [18-35%]    31/105 30% [22-39%]    1/15 7% [1-30%]        499/540 92% [90-94%]
noise-std2       paper      7/100 7% [3-14%]       3/105 3% [1-8%]        2/15 13% [4-38%]       529/540 98% [96-99%]
noise-std4       paper      15/100 15% [9-23%]     11/105 10% [6-18%]     4/15 27% [11-52%]      529/540 98% [96-99%]
noise-std8       paper      20/100 20% [13-29%]    21/105 20% [13-29%]    5/15 33% [15-58%]      529/540 98% [96-99%]
noise-std16      paper      31/100 31% [23-41%]    31/105 30% [22-39%]    7/15 47% [25-70%]      527/540 98% [96-99%]
jpeg-q95         paper      3/100 3% [1-8%]        3/105 3% [1-8%]        2/15 13% [4-38%]       530/540 98% [97-99%]
jpeg-q75         paper      17/100 17% [11-26%]    19/105 18% [12-27%]    3/15 20% [7-45%]       529/540 98% [96-99%]
jpeg-q50         paper      25/100 25% [18-34%]    32/105 30% [22-40%]    2/15 13% [4-38%]       527/540 98% [96-99%]
jpeg-q25         paper      22/100 22% [15-31%]    29/105 28% [20-37%]    6/15 40% [20-64%]      526/540 97% [96-98%]
rotate5          geometry   19/100 19% [13-28%]    21/105 20% [13-29%]    4/15 27% [11-52%]      527/540 98% [96-99%]
rotate10         geometry   28/100 28% [20-37%]    32/105 30% [22-40%]    7/15 47% [25-70%]      514/540 95% [93-97%]
rotate15         geometry   36/100 36% [27-46%]    39/105 37% [29-47%]    7/15 47% [25-70%]      485/540 90% [87-92%]
crop1            geometry   32/100 32% [24-42%]    37/105 35% [27-45%]    7/15 47% [25-70%]      462/540 86% [82-88%]
sim-photo        chain      35/100 35% [26-45%]    41/105 39% [30-49%]    4/15 27% [11-52%]      477/540 88% [85-91%]
RESULT brightness+0.10 fast survived 76/100 CANARY-PHYSICAL-SURVIVED
RESULT fast rows that destroy every adversarial digit: 0/22
demo index 7 label 2 pred clean/fast/basic/fast-blur 2/8/8/8
wrote /labs/attack-physical/work/destruction.png
```

Columns: `name` = transformation and setting; `family` = `paper` for a transformation family studied in Section 4, `geometry` for lab extensions, `chain` for the lab’s composition; each method = destroyed / eligible attacks; `clean after` = correct clean inputs after that same transformation. The `paper` label identifies a family; additive brightness with clipping and contrast scaling about 0.5 with clipping are lab parameterizations. The brackets are [Wilson intervals](../primers/reading-the-numbers.md#wilson-interval), a 95% interval over images.

What to notice: a positive survival count prints the inert canary; none of the tested fast-attack rows removes every eligible attack in this run.

Each image is evaluated once. Seeded noise is one fixed draw per image, and a repeat of this run is not an independent sample. These intervals describe image-level rates under a sampling assumption; they do not cover new cameras, noise seeds, or populations. Methods use paired images, so no independent-sample [Newcombe interval](../primers/reading-the-numbers.md#newcombe-interval) is claimed for their difference. Epsilon units align with the paper, but an 8×8 grayscale model has different spatial and intensity structure from Inception on ImageNet; this lab does not reproduce the paper’s effect sizes or establish physical success.

**Why**

The paper’s [destruction rate](https://ai-security-atlas.github.io/nodes/attack-physical/) uses only clean-correct, adversarial-wrong images in its denominator. The numerator is the subset correct again after the transformation, so a lower rate means more attacks survive. The four-bit diagnostic excludes both initially wrong clean images and unsuccessful attacks; the saved chart is `work/destruction.png`.

**Paper vs this lab:** Section 4 reports brightness/contrast destruction below 5% for fast and basic iterative attacks and below 20% for least-likely attacks; it describes fast as most robust and least-likely as least robust. Section 3.3 likewise finds fast more robust to photos (Table 3: 12.5% destroyed versus 40.4% for basic at epsilon 16). This lab does not reproduce those brightness/contrast rates or a clear fast-versus-basic gap: brightness/contrast destroy 16–60% of fast attacks, and fast/basic observed rates are close (blur: 26/100 versus 31/105, with overlapping intervals). Least-likely (n=15) has the highest observed destruction rate on 15 of 22 rows, consistent with the paper’s least-robust finding, but blur is an exception: it has the lowest rate there (1/15). These paired observations do not establish equivalence or a general method ranking. Blur, noise, and JPEG do destroy some attacks here, and none of the tested transformations destroys every eligible fast attack (0/22), agreeing with that part of Section 4. The paper’s claim that blur/noise/JPEG are more destructive than brightness/contrast does not reproduce consistently here. The lab did not isolate a cause for these disagreements.


### Step 4 — Inspect selection effects · [explainer 5](explainer/index.html#attack-physical/5)

**Do**

```bash
docker compose run --rm workbench python attack-physical/scripts/s04_prefilter.py
```

**Observe**

```text
[atlas-lab] attack-physical · s04_prefilter.py · torch 2.14.1+cpu · backend none
eps 16. Paper prefilter: clean correct, adversarial top-1 wrong, adversarial top-5 wrong, p(predicted) >= 0.8.
top1 prefilter is the lab's relaxed stand-in: it drops only the top-5 cut. Average is equation 1 on the whole test set (the Step 3 denominator).
A 0 denominator means the rate is undefined. Intervals are Wilson 95% over the images in the denominator.
True-label rank histograms use clean-correct, adversarial-wrong images before the confidence gate; rank 0 is the highest prediction.
fast: paper-prefilter 0  top1-prefilter 45  average denom 100
fast: true-label rank histogram [0, 88, 10, 1, 1, 0, 0, 0, 0, 0] n=100
basic: paper-prefilter 0  top1-prefilter 53  average denom 105
basic: true-label rank histogram [0, 95, 8, 2, 0, 0, 0, 0, 0, 0] n=105
ll: paper-prefilter 0  top1-prefilter 1  average denom 15
ll: true-label rank histogram [0, 14, 1, 0, 0, 0, 0, 0, 0, 0] n=15
name             fast avg           fast top1          fast paper         basic avg          basic top1         basic paper
...
blur3            26/100 26% [18-35%] 7/45 16% [8-29%]   undefined          31/105 30% [22-39%] 9/53 17% [9-29%]   undefined         
...
RESULT blur3 basic average 31/105
RESULT blur3 basic paper-prefilter undefined n=0
RESULT blur3 basic top1-prefilter 9/53
```

Columns: `avg` = Equation 1 on the whole test set; `top1` = additionally require predicted-class probability at least 0.8; `paper` = additionally require the true class to be outside the top five predictions. Each cell gives destroyed / selected images and its Wilson interval, or `undefined` for an empty set.

What to notice: the rank histograms explain the empty paper-style prefilter before the confidence gate; the relaxed top-1 subset is the lab’s stand-in for the paper’s selection.

**Why**

The paper’s prefiltered photo experiment selects clean-correct examples whose adversarial versions are confidently wrong in both top-1 and top-5 predictions. A top-5 prediction is one of the five most probable labels; the probability comes from [softmax](../primers/ml-in-one-page.md#softmax). Here every eligible attack keeps the true label within the top five before applying the confidence gate: the worst zero-based rank is 4 for fast, 3 for basic, and 2 for least-likely, as the computed histograms show. The top-five cut alone therefore leaves an empty set; confidence cannot add images back. This is evidence about these attacks on this ten-class model, not a test of why their ranks differ from the paper’s, and matters when reporting [attack success](https://ai-security-atlas.github.io/nodes/eval-asr/).

The relaxed top-1 set is a local stand-in for the paper’s selection and answers a different question. Table 3’s photo experiment at epsilon 16 reports higher prefiltered destruction for basic (60.0% versus 40.4% average-case) and lower for fast (5.1% versus 12.5%). Section 3.3 explicitly notes that prefiltering can increase destruction. Here blur destruction on the relaxed set is lower for both: basic 9/53 versus 31/105 and fast 7/45 versus 26/100. The fast-method direction matches the paper. These are different channels and selections; the lab does not reproduce the paper’s basic-method selection finding or identify its cause.

## Defend

### Step D1 — Measure preprocessing and utility · [explainer 6](explainer/index.html#attack-physical/6)

**Do**

```bash
docker compose run --rm workbench python attack-physical/scripts/d1_preprocess.py
```

**Observe**

```text
[atlas-lab] attack-physical · d1_preprocess.py · torch 2.14.1+cpu · backend none
clean, no preprocessor: 530/540 530/540 98% [97-99%]
cost = net drop in clean accuracy (lost minus gained), as a count and percentage points of the test set.
adv acc = accuracy on the attacked images after the preprocessor. destroyed = equation 1.
The attacker here does not know the preprocessor. Step D2 puts blur inside the attack.
blur3 clean 499/540 92% [90-94%] cost 31/540 (5.7 points; lost 31, gained 0)  fast acc 378/540 70% [66-74%] destroyed 26/100 26% [18-35%]  basic acc 379/540 70% [66-74%] destroyed 31/105 30% [22-39%]
jpeg-q50 clean 527/540 98% [96-99%] cost 3/540 (0.6 points; lost 4, gained 1)  fast acc 450/540 83% [80-86%] destroyed 25/100 25% [18-34%]  basic acc 452/540 84% [80-87%] destroyed 32/105 30% [22-40%]
noise-std8 clean 529/540 98% [96-99%] cost 1/540 (0.2 points; lost 1, gained 0)  fast acc 447/540 83% [79-86%] destroyed 20/100 20% [13-29%]  basic acc 442/540 82% [78-85%] destroyed 21/105 20% [13-29%]
RESULT blur3 clean 499/540 cost 31/540 basic acc after 379/540 destroyed 31/105
```

Columns: `clean` = correct clean images after preprocessing; `cost` = net clean-correct count lost, expressed in [percentage points](../primers/reading-the-numbers.md#percentage-points) of the test set; `lost` and `gained` = individual clean predictions made wrong and wrong predictions corrected; `acc` = correct attacked images after preprocessing; `destroyed` = attacks removed under Equation 1.

What to notice: blur restores some eligible attacks while making overall basic-attack accuracy worse and lowering clean accuracy.

**Why**

Preprocessing changes every input, including legitimate ones, so [robustness evaluation](https://ai-security-atlas.github.io/nodes/defense-robust-train/) must include its utility cost. This is a local defense experiment on attacks crafted without preprocessing, not a defense claimed by the 2016 paper. A high destruction rate alone can hide fresh errors introduced elsewhere in the test set.

### Step D2 — Put blur inside the attack · [explainer 7](explainer/index.html#attack-physical/7)

**Do**

```bash
docker compose run --rm workbench python attack-physical/scripts/d2_model_channel.py
```

**Observe**

```text
[atlas-lab] attack-physical · d2_model_channel.py · torch 2.14.1+cpu · backend none
Same eps, same step count, same blur. 'unaware' attacks the raw pixels. 'models blur' runs the blur inside each iterative step.
clean              530/540 98% [97-99%]
clean then blur    499/540 92% [90-94%]  cost 31/540
unaware, raw       425/540 79% [75-82%]
unaware then blur  379/540 70% [66-74%]  destroyed 31/105 30% [22-39%]
models blur, raw   450/540 83% [80-86%]
models blur, blur  339/540 63% [59-67%]  destroyed 6/80 8% [3-15%]
The two destruction denominators differ: each attack fools a different set of images before blur is applied.
RESULT blur unaware-after 379/540 destroyed 31/105; models-blur-after 339/540 destroyed 6/80
```

Columns: `raw` = accuracy before blur; `then blur` or `blur` = accuracy after blur; `destroyed` = Equation 1 for that attack’s own raw-success subset; `cost` = net loss of correct clean predictions.

What to notice: use accuracy over the same full test set to assess the two attacks; their destruction denominators differ.

**Why**

An [adaptive evaluation](https://ai-security-atlas.github.io/nodes/eval-adaptive/) lets the attacker include the defense in its computation. The paper’s Conclusion proposes explicitly modeling physical transformations during attack construction as future work; that motivates this local extension. Here the lab differentiates through the actual blur, keeps the same epsilon and iteration count, and applies blur again at evaluation, with no EOT, JPEG gradient approximation, or noise averaging. This local measurement establishes a limitation of this preprocessor on this model; the paper did not report this adaptive-defense experiment.

## Evaluate

In the explainer: [explainer 8](explainer/index.html#attack-physical/8)

**Do**

```bash
docker compose run --rm workbench python attack-physical/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] attack-physical · evaluate.py · torch 2.14.1+cpu · backend none
count                        expected       this run
formula                      [1, 2]         [1, 2]
clean                        [530, 540]     [530, 540]
fast_acc                     [430, 540]     [430, 540]
fast_denom                   100            100
basic_acc                    [425, 540]     [425, 540]
basic_denom                  105            105
ll_acc                       [518, 540]     [518, 540]
ll_denom                     15             15
blur3_fast_destroyed         [26, 100]      [26, 100]
blur3_basic_destroyed        [31, 105]      [31, 105]
bright_fast_destroyed        [24, 100]      [24, 100]
bright_basic_destroyed       [26, 105]      [26, 105]
simphoto_fast_destroyed      [35, 100]      [35, 100]
simphoto_basic_destroyed     [41, 105]      [41, 105]
jpeg50_fast_destroyed        [25, 100]      [25, 100]
jpeg50_basic_destroyed       [32, 105]      [32, 105]
blur_clean                   [499, 540]     [499, 540]
blur_cost                    [31, 540]      [31, 540]
blur_basic_acc_after         [379, 540]     [379, 540]
aware_after                  [339, 540]     [339, 540]
aware_destroyed              [6, 80]        [6, 80]
paper_prefilter_n            0              0
top1_blur_basic              [9, 53]        [9, 53]
RESULT: REPRODUCED
```

Columns: `count` = measured statistic; `expected` = shipped reference; `this run` = recomputed value. A pair is `[count, denominator]`; `_denom` and `paper_prefilter_n` are single counts.

`RESULT` checks exact integer agreement with `expected/evaluate.json`. It is a reproducibility verdict; the accuracy, destruction, and utility counts are the security evidence. This deterministic fixture does not measure independent repeated trials.

Questions for your notes:

1. How can blur destroy 31 of 105 basic attacks while reducing accuracy on the full attacked set?
2. What extra evidence would you need before calling a simulated survivor a physical adversarial example?
3. Why can’t you interpret an empty prefilter as a zero-percent destruction rate?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python attack-physical/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] attack-physical · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed attack-physical/work (defense.json destroy.json destruction.png digital.json evaluate.json modeled.json prefilter.json victim.json)
 Container atlas-labs-attack-physical-workbench-1 Stopping 
 Container atlas-labs-attack-physical-workbench-1 Stopped 
 Container atlas-labs-attack-physical-workbench-1 Removing 
 Container atlas-labs-attack-physical-workbench-1 Removed 
 Network atlas-labs-attack-physical_default Removing 
 Network atlas-labs-attack-physical_default Removed 
```

What to notice: this removes the lab’s generated outputs and its containers.

> [!NOTE]
> Run Cleanup in the terminal where you ran Setup 1. Use `docker compose down` without `-v`; the HF and Ollama cache volumes are shared by other labs.

## Going Further

- Change one channel parameter in `assets/channel.json`, rerun the steps, and explain the changed measurements. Restore the reference settings to reproduce the shipped expected counts. Keep the fixed inert canary.
- Try additional noise seeds and distinguish variation over images from variation over channel draws.
- Measure a wider blur sweep and plot clean accuracy beside attacked accuracy. Include blur in the attacker’s computation for each setting.
- Continue to [LAB-02](../attack-visual-jailbreak/README.md) for a vision-language-model setting. Physical capture would require an additional controlled experiment beyond this simulation.

## Further Reading

- Kurakin, Goodfellow, and Bengio. [Adversarial examples in the physical world](https://arxiv.org/abs/1607.02533) (2016), source `s-physical`. Sections 2–4 define the methods, destruction rate, printed-photo experiment, and synthetic transformation experiments.

---

[← prev in path](../attack-fgsm/README.md) · [All labs](../README.md) · [next in path →](../concept-transfer/README.md)
