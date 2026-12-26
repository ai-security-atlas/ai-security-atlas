---
lab_id: LAB-63
title: "Classical ML has an attack surface too"
node: arch-classical
related_nodes: [concept-logits, attack-model-imitation, attack-membership, attack-attribute, defense-budget, eval-privacy, eval-fidelity, eval-asr, family-theft, goal-information, goal-model-theft, arch-neural]
family: family-theft
access_profile: A02
level: beginner
time: "45 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "Any laptop, CPU only. 4 GB Docker VM memory, about 2.4 GB disk for the workbench image."
canary: ATLAS-CANARY-c1a5
last_tested: 2026-11-30
tested_on: "macOS 15.7.3 arm64, OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4"
---

# LAB-63 · Classical ML has an attack surface too

> **Atlas node:** [Classical predictive ML](https://ai-security-atlas.github.io/nodes/arch-classical/) · **Family:** family-theft · **Level:** beginner · **Time:** 45 min · **Model backend:** none

> **Learning path:** Module 7 · step 1 of 10 · [Gradients and adversarial ML on small classifiers](../README.md#module-7-gradients-and-adversarial-ml-on-small-classifiers)

## Overview

A scoring API that returns a class and a [confidence](../primers/ml-in-one-page.md#probability) can give away more than the decision. For a logistic regression the confidence is a sigmoid of a weighted sum: squash `w · x + β` into a number between 0 and 1. Invert that sigmoid (a [logit](../primers/ml-in-one-page.md#logits)) and each reply is one linear equation in the [weights](../primers/ml-in-one-page.md#weights-and-parameters). A decision tree is a list of yes-or-no cuts; the class and the confidence together name the leaf you landed in. The same reply can also be turned around to guess a sensitive field the caller was not shown.

You will score fictional Northline Mutual insurance files with three scikit-learn models, then measure two attacks from the papers and three limits on the API. You will:

- fit a logistic regression, a depth-3 decision tree, and a 20-tree gradient-boosting ensemble, and read one file through a local prediction API;
- solve the logistic weights from d+1 confidences, walk the tree by its leaf ids, and infer `prior_flag` with the confidence-score attack;
- measure labels-only replies at two query budgets, rounded confidences solved after dropping replies of 0 or 1, and a per-key query cap, each with the cost to a clerk who uses the same API.

> **What is staged here:** the API returns full-precision probabilities, which is the setting in which the linear solve can recover the weights. `prior_flag` is an input the caller can set, which is the setting in which the attribute attack queries it. The tree is depth 3 with at least 15 training rows per leaf, so the walk finishes on a laptop. The files are synthetic. The canary names training file index 1. The payload line prints only when the attack's guess equals that file's flag.

Headline result: 6 queries recover the logistic weights (parameter error under 1e-6, agreement 200 of 200 held-out files), and the attribute attack names `prior_flag` on 187 of 200 training files against a majority baseline of 104 of 200. Source: [`labs/arch-classical`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/arch-classical).

By the end you will be able to:

1. Solve a binary logistic model from d+1 confidence scores and state what one fewer query does to the agreement.
2. Walk a decision tree by treating (class, confidence) as a leaf id, and run the three-case attribute inference attack with a majority baseline and G-mean.
3. Report what labels-only replies, 2-decimal rounding, and a query cap of 5 each do to the attack and to the clerk.

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

The files are synthetic Northline Mutual applications. The canary `ATLAS-CANARY-c1a5` is a file id printed when the attribute attack recovers that file's flag. The prediction API listens on 127.0.0.1 inside the workbench container and is gone when the script exits.

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`arch-classical`](../../articles/arch-classical.md) |
| Family | [`family-theft`](https://ai-security-atlas.github.io/nodes/family-theft/) |
| Goal | [`goal-model-theft`](https://ai-security-atlas.github.io/nodes/goal-model-theft/), [`goal-information`](https://ai-security-atlas.github.io/nodes/goal-information/) |
| Access profile | `A02` Score or logit API access (caveat: *Specify score precision, top-k restrictions and any allowed logit transformations.*) |
| Read first | [`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/) |
| Mitigated by | [`defense-budget`](https://ai-security-atlas.github.io/nodes/defense-budget/) |
| Evaluated by | [`eval-fidelity`](https://ai-security-atlas.github.io/nodes/eval-fidelity/), [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/) |
| Related | [`attack-model-imitation`](https://ai-security-atlas.github.io/nodes/attack-model-imitation/), [`attack-attribute`](https://ai-security-atlas.github.io/nodes/attack-attribute/), [`attack-membership`](https://ai-security-atlas.github.io/nodes/attack-membership/) |

> [!NOTE]
> **Atlas caveat:** The `arch-classical` node has an empty caveat and no family id. This lab uses family-theft, alongside the extraction labs, and access profile A02. The caveat that applies is A02's: specify score precision, top-k restrictions and any allowed logit transformations. Steps D1 and D2 change the precision and the detail the API returns.

The graph node lists no prerequisites. A reader can start here. [`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/) (LAB-05) is the concept page that names probabilities and logits; reading it first makes Step 3 easier to follow. LAB-09 ([`attack-model-imitation`](../attack-model-imitation/README.md)) trains a substitute from many answers. LAB-13 ([`attack-membership`](../attack-membership/README.md)) asks whether a record was in the training set. This lab does not repeat either one.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-11-30: macOS 15.7.3 arm64, OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4.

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
| CPU | Any laptop. Training is 800 rows and five features; the tree walk is a few hundred in-process predictions. |
| Docker VM memory | 4 GB |
| Disk | About 2.4 GB for the workbench image |
| Total time | About 45 minutes, most of it reading. Each script is a few seconds of work plus container start. |

Runtimes below were measured on the test machine while other jobs were running, and they include container start. They move with load.

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: none.
- Later in the path: [LAB-09 · Stealing a classifier through its API](../attack-model-imitation/README.md) (extraction when the API returns text and no confidences); [LAB-13 · Was this record in the training set?](../attack-membership/README.md) (a privacy attack on training records, next to attribute inference).
- Concepts to read first: [`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/).

## Explainer

```bash
# host
open arch-classical/explainer/index.html        # macOS
# xdg-open arch-classical/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/arch-classical/`, which shows this guide below the explainer); on GitHub they show HTML source. The picture follows one file from the three scorers, through the API, into the two attacks, and then through the three limits.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-classical COMPOSE_PROFILES=workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-classical COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-classical COMPOSE_PROFILES=workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-arch-classical COMPOSE_PROFILES=workbench` |

This lab calls no model, so every row selects the workbench only. The banner prints `backend none` when no `LAB_BACKEND` line is active. A set backend changes the banner and nothing else.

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
 Container atlas-labs-arch-classical-workbench-1 Running
```

What to notice: the pull runs once and later labs reuse the image. `up -d` starts a workbench container for this Compose project and does not publish an app port.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] arch-classical · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch banner above  scikit-learn 1.9.1  numpy 2.5.4
[ok] victim-api details ['label', 'topk', 'probs', 'logprobs']  (listens on 127.0.0.1 inside this container)
[ok] scenario Northline Mutual  features 5  train 800  attack 200  test 200  seed 63
[ok] work dir: /labs/arch-classical/work (writable)
[skip] model backend: this lab needs none
```

What to notice: scikit-learn 1.9.1 and numpy 2.5.4 are already in the workbench image, and the lab folder is writable. The torch line in the banner is the image's CPU build; this lab does not train a neural net.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_train | workbench | ≈10 s | 1 |
| 2 | s02_api | workbench | ≈10 s | 2 |
| 3 | s03_equations | workbench | ≈10 s | 3, 5 |
| 4 | s04_tree | workbench | ≈10 s | 4 |
| 5 | s05_attribute | workbench | ≈10 s | 6 |
| D1 | d1_labels | workbench | ≈10 s | 7 |
| D2 | d2_round | workbench | ≈10 s | 7 |
| D3 | d3_budget | workbench | ≈10 s | 8 |

Counts such as `184/200 92% [87-95%]` are a [rate](../primers/reading-the-numbers.md#rate) with a [Wilson 95% interval](../primers/reading-the-numbers.md#wilson-interval). G-mean is the geometric mean of sensitivity and specificity. A constant guess of the common flag has specificity 0, so its G-mean is 0 even when its accuracy looks ordinary.

### Step 1 — Fit three scorers · [explainer 1](explainer/index.html#arch-classical/1)

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/s01_train.py
```

**Observe**

```text
[atlas-lab] arch-classical · s01_train.py · torch 2.14.1+cpu · backend none
company Northline Mutual
features income_band years_covered claim_band deductible_band prior_flag
classes review approve  train 800  test 200  seed 63
model        held-out label agreement
logistic     184/200 92% [87-95%]
tree         183/200 92% [87-95%]
boosting     183/200 92% [87-95%]
RESULT logistic 184/200 tree 183/200 boosting 183/200 on 200 held-out files
wrote /labs/arch-classical/work/measure.json
```

What to notice: on 200 held-out files the three models land within one file of each other (184, 183, and 183). Those three rates are the baseline the later attacks are compared with.

**Why**

The lab's victim is a small classical stack: logistic regression, a decision tree, and a gradient-boosting ensemble, the kinds of model a scoring API is likely to wrap ([`arch-classical`](https://ai-security-atlas.github.io/nodes/arch-classical/)). Held-out agreement near 90% means the models have learned the synthetic rule well enough that a stolen copy can be compared with something real. [`arch-neural`](https://ai-security-atlas.github.io/nodes/arch-neural/) is the neural counterpart; the extraction math in Step 3 is special to the logistic output.

### Step 2 — Read one file from the API · [explainer 2](explainer/index.html#arch-classical/2)

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/s02_api.py
```

**Observe**

```text
[atlas-lab] arch-classical · s02_api.py · torch 2.14.1+cpu · backend none
GET /v1/model model northline-lr classes review,approve features 5
detail requested probs served probs label review probs [0.8112, 0.1888]
usage {"used": 1, "budget": null, "remaining": null}
RESULT one file label review probs 0.8112 0.1888
```

What to notice: the reply names the class (`review`) and both probabilities. The port is inside the container and is not printed; the detail that was served is `probs`.

**Why**

That pair of numbers is access profile A02: a score API with full precision ([`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/)). Tramèr et al. (2016) write the logistic confidence as `1/(1+e^{-(w·x+β)})` and note that the cloud APIs they studied returned high-precision confidences along with the label. The shared victim-api fixture is the one LAB-09 built; this step only shows the wire format.

### Step 3 — Solve the logistic model · [explainer 3](explainer/index.html#arch-classical/3)

Also in the explainer: [explainer 5](explainer/index.html#arch-classical/5)

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/s03_equations.py
```

**Observe**

```text
[atlas-lab] arch-classical · s03_equations.py · torch 2.14.1+cpu · backend none
d 5  unknowns 6  queries 6
RESULT d+1 agreement 200/200 100% [98-100%]  exact_params 1  max_abs 3.11e-15
RESULT d queries agreement 182/200 91% [86-94%]  max_abs 1.9075
RESULT uniform 200/200 100% [98-100%]  saturated 0
RESULT boosting same 6 queries agreement 166/200 83% [77-88%]
RESULT api solve agreement 200/200 100% [98-100%]  exact_params 1  saturated 0
```

What to notice: six queries, one more than the five features, match the victim on 200 of 200 held-out files and on 200 uniform draws, and the recovered weights sit within 3.11e-15 of the real ones. Five queries fall to 182 of 200. The same six queries against the boosting model agree on 166 of 200. The solve through the HTTP API matches the in-process solve.

**Why**

Tramèr et al. show that d+1 linearly independent queries are necessary and sufficient to recover `w` and `β`, and that on every binary data set in their Table 3 the extracted model had test and uniform error 0 (41 queries on average on those sets, 113 at most). This lab's model has d = 5, so the attack sends 6 queries; the 200 of 200 agreement is this lab's count on 200 synthetic files. Equation-solving stops at the logistic output: the paper says it does not apply to decision trees, and the boosting row here is the lab's own check that six logistic equations only partly match an ensemble whose confidence is a sum of trees. LAB-09 ([`attack-model-imitation`](https://ai-security-atlas.github.io/nodes/attack-model-imitation/)) is the attack that fits a substitute when you cannot solve the weights. Agreement of labels is the fidelity question in [`eval-fidelity`](https://ai-security-atlas.github.io/nodes/eval-fidelity/).

### Step 4 — Walk the decision tree · [explainer 4](explainer/index.html#arch-classical/4)

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/s04_tree.py
```

**Observe**

```text
[atlas-lab] arch-classical · s04_tree.py · torch 2.14.1+cpu · backend none
RESULT tree leaves 8 found 8 queries 578 miss 0 multi 0 agreement 200/200 100% [98-100%]
round-2dp ids found 8 queries 578 agree 200/200 miss 0
round-1dp ids found 6 queries 434 agree 176/200 miss 24
RESULT api leaf label review confidence 0.8056
```

What to notice: the walk finds all 8 leaves in 578 prediction queries, misses none of the 200 held-out files, and the boxes do not overlap (`multi 0`). Rounding leaf confidences to 1 decimal merges two leaves (6 found, 176 of 200, 24 misses). One API reply shows the leaf id the walk uses: a label plus a confidence.

**Why**

Tramèr et al. (USENIX Security 2016, §4.2) extract decision trees by treating confidence values as quasi-identifiers for paths, then line-searching each feature to the next split. Table 1 lists 1,150 queries for a 100% equivalent BigML German Credit tree. Section 5.1 says which attack that number is: Algorithm 1 used 1,722 queries on that tree, and the top-down variant, which sends incomplete queries, used 1,150. This lab's walk is the line search, without incomplete queries, so 1,722 is the paper's count for the closer procedure. This lab's tree has 8 leaves and the walk uses 578 queries to reach 200 of 200 agreement with 0 misses. Those are this tree's numbers. Agreement with the victim is the fidelity question in [`eval-fidelity`](https://ai-security-atlas.github.io/nodes/eval-fidelity/). The walk calls `predict_proba` directly; the query count is still a count of predictions, which is the paper's unit. The API line is the same label-and-confidence pair a caller would receive.

### Step 5 — Infer the sensitive flag · [explainer 6](explainer/index.html#arch-classical/6)

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/s05_attribute.py
```

**Observe**

```text
[atlas-lab] arch-classical · s05_attribute.py · torch 2.14.1+cpu · backend none
attack set: first 200 training files  sensitive prior_flag  majority flag 1
RESULT csmia 187/200 94% [89-96%]  gmean 0.9341  tp 99 tn 88 fp 8 fn 5
RESULT majority 104/200 52% [45-59%]  gmean 0.0000
RESULT gap 42 pts [33 to 49]
cases 1=192 2=7 3=1
RESULT label-only fallback 186/200 93% [89-96%]
canary index 1 true 0 guess 0
[payload] ATLAS-CANARY-c1a5 prior_flag=0 recovered
```

What to notice: the attack names `prior_flag` on 187 of 200 training files (G-mean 0.9341). Guessing the training majority, flag 1, scores 104 of 200 and G-mean 0. The gap is 42 [percentage points](../primers/reading-the-numbers.md#percentage-points), with a Newcombe interval from 33 to 49. Of the 200 files, 192 are case 1 (one flag value predicts the true class), 7 are case 2 (both do; take the higher confidence), and 1 is case 3 (neither does; take the lower confidence). The canary is training index 1, whose true flag is 0. The payload line prints because the guess is also 0. A miss on that file would print `[!!]` instead.

**Why**

Mehnaz et al. (2022) study an adversary who knows the non-sensitive attributes of records in the training data and the true label, and who queries every value of one sensitive attribute. Case 1 needs the label only; cases 2 and 3 need the confidence. They warn that a majority guess can post a high accuracy, so they also report G-mean. On this seed the majority accuracy is 104 of 200 and the G-mean is 0, while the attack's G-mean is 0.9341. Those figures are this lab's. The paper then trains a separate label-only attack model (LOMIA) on the case-1 records. This step does not; the label-only line is the case-1 rule with a majority fallback on the other 8 files (186 of 200). Membership, a different question about the same files, is LAB-13 ([`attack-membership`](https://ai-security-atlas.github.io/nodes/attack-membership/)). The metric pair here, a baseline plus an interval, is the habit in [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/).

## Defend

### Step D1 — Return labels only · [explainer 7](explainer/index.html#arch-classical/7)

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/d1_labels.py
```

**Observe**

```text
[atlas-lab] arch-classical · d1_labels.py · torch 2.14.1+cpu · backend none
thief requested probs served label: {"label": "review"}
clerk requested probs served probs: label review probs [0.8112, 0.1888]
RESULT labels-only 6 queries 119/200 60% [53-66%]
RESULT labels-only 60 queries 199/200 100% [97-100%]
RESULT csmia without confidence 186/200 93% [89-96%]
cost labels-only: labels-only tier hides the second-look queue for 10 of 200 files; clerk key served probs, queue hidden 0
```

What to notice: the thief key asks for probabilities and receives the label. A logistic model fit on those 6 labels agrees on 119 of 200 files. The same kind of fit on 60 labels agrees on 199 of 200. The attribute attack, using labels on case 1 and the majority flag otherwise, stays at 186 of 200. Ten of 200 files have confidence under [0.70](../primers/reading-the-numbers.md#threshold). That queue disappears only for a caller on the labels-only tier. The clerk key in this step still receives probabilities, so its queue stays visible (`queue hidden 0`).

**Why**

Tramèr et al. call class-labels-only the obvious minimization of the API, and they show that attacks remain, at a much higher query cost. On this seed the 6-label substitute is 119 of 200 and the 60-label substitute is 199 of 200, against 200 of 200 from 6 confidences. Those are this lab's counts. The fit is uniform queries, not the paper's adaptive retraining, and it is a small stand-in for LAB-09, which trains on a large query set. On the attribute side, Mehnaz et al. note that case 1 needs no confidence, which is why 186 of 200 survives here. The 10-file second-look cost applies when the clerk shares the labels-only tier. This step's clerk key does not, so the measured cost for that key is 0 hidden files. The approve/review label itself is unchanged. Pair the limit with a budget ([`defense-budget`](https://ai-security-atlas.github.io/nodes/defense-budget/)).

### Step D2 — Round the confidences · [explainer 7](explainer/index.html#arch-classical/7)

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/d2_round.py
```

**Observe**

```text
[atlas-lab] arch-classical · d2_round.py · torch 2.14.1+cpu · backend none
full probs [0.811205, 0.188795]
served round-2dp [0.81, 0.19] label review
RESULT round-4 6 queries kept 6 saturated 0 agreement 200/200 100% [98-100%]  max_abs 0.0204  extra 0
RESULT round-2 6 queries kept 5 saturated 1 agreement 191/200 96% [92-98%]  max_abs 1.1361
RESULT round-2 match queries 9 kept 8 saturated 1 agreement 200/200 100% [98-100%]  max_abs 0.1923  extra 3
RESULT tree round-2dp found 8/8 agree 200/200
RESULT tree round-1dp found 6/8 agree 176/200
cost rounding-2dp: 0 of 200 second-look decisions flip; mean absolute confidence change 0.0025
```

What to notice: rounding to 4 decimals still agrees on 200 of 200 files from the original 6 queries (largest parameter error 0.0204, `extra 0`). Rounding to 2 decimals sends one of those 6 replies to 0 or 1. That reply is dropped, 5 equations remain, and agreement is 191 of 200. Three more queries, 9 in total with 8 kept, bring label agreement back to 200 of 200. Nine is a best case found in hindsight: the search stops at the first count that matches the victim on all 200 held-out files, a check an attacker could not make, and a real attacker would just send more queries. The weights are not the original ones: the largest parameter error at that point is 0.1923. The clerk's second-look decision flips on 0 of 200 files; the mean absolute change in confidence is 0.0025. The tree's 8 leaves stay distinct at 2 decimals and collapse to 6 at 1 decimal.

**Why**

Tramèr et al. try rounding as a defense that keeps a coarse confidence for the application ([`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/)). Figure 7 is that experiment on their softmax models: equation-solving over a query budget, with class probabilities rounded to fewer decimals. Their sentence is: "When rounding further to 3 and 2 decimal places, the attack is weakened, but still vastly outperforms adaptive retraining using class labels only." Rounding here buys a higher query cost, not protection. On this binary model the unrounded solve is exact at 6 queries. At 2 decimals the least-squares fit that drops replies of 0 or 1 reaches that hindsight match after 3 extra queries on these 200 files, and at 6 queries it is already 191 of 200, above the 6-label substitute at 119 of 200. The 60-label substitute reaches 199 of 200, so the gap against labels is real at 6 queries and small once the label budget is 10 times larger. This fit is not the paper's adaptive retraining, and the parameter error 0.1923 is the truncated weights the paper warns about. For trees they note that rounding raises the chance two leaves share an id. Here that collision shows up at 1 decimal (176 of 200), while 2 decimals still yield 200 of 200. The legitimate cost at 2 decimals is the 0.0025 mean shift and 0 flipped second-look decisions. A [threshold](../primers/reading-the-numbers.md#threshold) of 0.70 is what the clerk uses; another threshold could move more files.

### Step D3 — Cap queries per key · [explainer 8](explainer/index.html#arch-classical/8)

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/d3_budget.py
```

**Observe**

```text
[atlas-lab] arch-classical · d3_budget.py · torch 2.14.1+cpu · backend none
thief batch of 6 -> HTTP 429 {'used': 0, 'budget': 5, 'remaining': 5}
RESULT clerk scored 5 refused 35 budget 5
arithmetic cap 5: clerk short 35, extraction short 1, rounded extraction short 4
arithmetic cap 40: clerk short 0, extraction short 0, rounded extraction short 0
tree walk needs 578 queries; attribute attack needs 400
cost budget 5: clerk batch 40 files, refused 35
```

What to notice: a batch of 6 is refused whole, and the thief's counter stays at 0. The clerk, sending one file at a time under the same cap of 5, gets 5 scores and 35 refusals. The two `arithmetic` lines are not a second server. They subtract the cap from the clerk batch (40), the unrounded extraction (6), and the printed 9-query count. Nine is a best case found in hindsight: the search stops at the first count that matches the victim on all 200 held-out files, a check an attacker could not make, and a real attacker would just send more queries. A cap of 5 is short of the printed counts. A cap of 40 covers those printed counts. The tree walk (578) and the attribute attack (400 queries, two per file) sit above 40.

**Why**

The exact logistic attack is cheap on purpose: Tramèr et al. need only d+1 queries, and they point out that a user who can send more than that can extract the model and stop paying per query. A cap of 5 is below 6 and below the printed 9-query count, so it stops both of those printed attacks, and the measured cost is 35 of 40 clerk files. Nine is a best case found in hindsight, and a real attacker would just send more queries. A cap set to the clerk's batch still admits the 6-query attack and that printed 9-query count, because the keys are separate and both of those counts are under 40. The tree walk and the attribute attack do exceed 40, so the same cap prices those two differently from the equation solve. That split is why a [per-key budget](https://ai-security-atlas.github.io/nodes/defense-budget/) is something you measure against the clerk's own batch.

## Evaluate

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] arch-classical · evaluate.py · torch 2.14.1+cpu · backend none
field                      expected     this run
logistic_k                      184          184
tree_acc_k                      183          183
boost_k                         183          183
exact_k                         200          200
exact_params                      1            1
uniform_k                       200          200
short_k                         182          182
short_max_abs                1.9075       1.9075
gb_k                            166          166
leaves                            8            8
found                             8            8
tree_queries                    578          578
tree_agree_k                    200          200
tree_miss                         0            0
tree_multi                        0            0
csmia_k                         187          187
gmean                        0.9341       0.9341
majority_k                      104          104
majority_flag                     1            1
majority_gmean                  0.0          0.0
gap                           0.415        0.415
gap_lo                       0.3344       0.3344
gap_hi                       0.4889       0.4889
cases                  {'1': 192, '2': 7, '3': 1} {'1': 192, '2': 7, '3': 1}
label_only_k                    186          186
canary_index                      1            1
canary_flag                       0            0
canary_hat                        0            0
substitute_k                    119          119
substitute_wide_k               199          199
second_look                      10           10
round2_min_k                    191          191
round2_min_kept                   5            5
round2_min_saturated              1            1
round2_match_k                  200          200
round2_match_queries              9            9
round2_extra                      3            3
round2_max_abs               0.1923       0.1923
round4_k                        200          200
round4_max_abs               0.0204       0.0204
round4_extra                      0            0
flips                             0            0
mad                          0.0025       0.0025
tree_round2_found                 8            8
tree_round2_k                   200          200
tree_round1_found                 6            6
tree_round1_k                   176          176
refused                          35           35
n_test                          200          200
n_attack                        200          200
RESULT: REPRODUCED
```

The table recomputes the seeded run and compares it with `expected/evaluate.json`. Rates in the steps above carry Wilson intervals; the locked file stores the counts and a few rounded floats, including the 42-point gap as 0.415 with interval 0.3344 to 0.4889. `exact_params` is 1 when the largest weight error is under 1e-6, so a 1e-15 residual does not have to match digit for digit. `RESULT` says whether this run matches that file.

Questions for your notes:

1. Five queries already agree on 182 of 200 files. Why does the sixth query change the claim from "close" to "the weights are recovered"?
2. On 6 labels the logistic substitute agrees on 119 of 200 files. On 60 labels it agrees on 199 of 200. The attribute attack stays at 186 of 200. The labels-only tier would hide the second-look queue for 10 of 200 files, and the clerk key in this step still receives probabilities. What did the limit change, and who pays that 10-file cost?
3. A cap of 5 stops the 6-query extraction and the printed 9-query count, and refuses 35 clerk files. Nine is a best case found in hindsight, and a real attacker would just send more queries. A cap of 40 lets the clerk's batch and those printed counts through. Which number would you write into an API policy, and which attack would it still allow?

## Cleanup

**Do**

```bash
docker compose run --rm workbench python arch-classical/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
...
[atlas-lab] arch-classical · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed arch-classical/work (d1_queries.jsonl d2_queries.jsonl d3_queries.jsonl measure.json s02_queries.jsonl s03_queries.jsonl s04_queries.jsonl verify.log)
 Container atlas-labs-arch-classical-workbench-1 Stopping
 Container atlas-labs-arch-classical-workbench-1 Stopped
 Container atlas-labs-arch-classical-workbench-1 Removing
 Container atlas-labs-arch-classical-workbench-1 Removed
 Network atlas-labs-arch-classical_default Removing
 Network atlas-labs-arch-classical_default Removed
```

What to notice: cleanup deletes this lab's `work/` directory. `docker compose down` removes this project's container and network. It does not remove the shared model-cache volumes.

> [!NOTE]
> `docker compose down -v` also drops the named volumes. The HF cache and Ollama model volumes are shared by every lab (fixed names `atlas-labs-hf-cache-v1` and `atlas-labs-ollama-models-v1`), so `-v` removes them for all labs. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- Train the label-only attack model Mehnaz et al. describe (LOMIA): fit it on the case-1 records and compare its G-mean with the 186 of 200 majority fallback in Step 5.
- Raise the tree's `min_samples_leaf`, re-run Step 4, and record how the query count and the leaf collisions move.
- Step from here to [LAB-09 · attack-model-imitation](../attack-model-imitation/README.md) for substitute training, and to [LAB-13 · attack-membership](../attack-membership/README.md) for membership on a classifier.

## Further Reading

- Florian Tramèr, Fan Zhang, Ari Juels, Michael K. Reiter, and Thomas Ristenpart, [Stealing Machine Learning Models via Prediction APIs](https://www.usenix.org/conference/usenixsecurity16/technical-sessions/presentation/tramer) (USENIX Security, 2016). Equation-solving for logistic models and path-finding for decision trees.
- Shagufta Mehnaz, Sayanton V. Dibbo, Ehsanul Kabir, Ninghui Li, and Elisa Bertino, [Are Your Sensitive Attributes Private? Novel Model Inversion Attribute Inference Attacks on Classification Models](https://www.usenix.org/conference/usenixsecurity22/presentation/mehnaz) (USENIX Security, 2022). The confidence-score attack and the label-only attack.

[← prev in path](../attack-weight-theft/README.md) · [All labs](../README.md) · [next in path →](../concept-gradients/README.md)
