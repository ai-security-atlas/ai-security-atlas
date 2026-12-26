---
lab_id: LAB-86
title: "Was this member in the program?"
node: attack-attribute
related_nodes: [goal-information, family-privacy, concept-logits, concept-memorization, attack-membership, attack-model-imitation, attack-training-extraction, defense-dp, defense-budget, eval-privacy, eval-asr, eval-threat-model, arch-classical, arch-neural]
family: family-privacy
access_profile: A15
level: intermediate
time: "75 min"
compose_profiles: [workbench]
model_backend: none
needs: [white-box]
hardware: "Any laptop, CPU only. 4 GB Docker VM memory, 2.4 GB disk for the workbench image; the lab writes about 2 MB to work/."
canary: ATLAS-CANARY-ai86
last_tested: 2026-12-22
tested_on: "macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4"
---

# LAB-86 · Was this member in the program?

> **Atlas node:** [Model inversion and attribute inference](https://ai-security-atlas.github.io/nodes/attack-attribute/) · **Family:** family-privacy · **Level:** intermediate · **Time:** 75 min · **Model backend:** none

> **Learning path:** Module 7 · step 8 of 10 · [Gradients and adversarial ML on small classifiers](../README.md#module-7-gradients-and-adversarial-ml-on-small-classifiers)

## Overview

A business model often has a legitimate reason to use a sensitive fact about you: a gym's renewal model can legitimately learn that members of a cessation-support program renew more often. Attribute inference asks the darker question: given everything else about you, can someone read that private fact back out of the model's answers? Mehnaz et al. (USENIX Security 2022) showed two black-box attacks that do exactly that, one with confidence scores ([softmax](../primers/ml-in-one-page.md#softmax) probabilities) and one with labels only, and showed that hiding the scores does not help. This lab rebuilds both attacks at toy scale: 6,000 fictional gym members with one sensitive binary column, a [decision tree](https://ai-security-atlas.github.io/nodes/arch-classical/) and a small MLP trained to predict renewal, and an attacker who knows every record except that one column — including, in the paper's strongest knowledge profile (its Table 1), each record's true label.

That last fact decides what this lab can honestly show, so one control runs through every step: the **zero-query label rule** — guess "enrolled iff renewed" (`s := y`). It is the same attacker knowledge with the model switched off. Every attack row is printed next to it, and the question each step answers is what the model's answers add on top of it.

You will:

- train the two target models on the fictional members and meet the 10 planted canary records;
- run the paper's CSMIA and LOMIA attacks through the shared **victim-api** (score key and label key), against the prior-only and random baselines and the label-rule control;
- measure the members vs same-distribution non-members split and the per-region subgroup gap, each against the same rule, and probe whether any label informativeness lets model access beat it;
- test three defenses — score rounding and label-only answers, DP-SGD with a same-recipe control, and training without the column — each with its measured cost.

> **What is staged here:** the fictional generator gives the renewal label a real dependence on the sensitive attribute (a stronger effect for members in the north region), so the models have something to internalize and the subgroup difference is present by construction; Step 6 measures its size and runs an equal-effects control on it. The generator's *other* columns also encode the attribute (enrolled members train more, visit more, pick higher plans): a logistic model given 1,800 labeled members reads `s` from those seven columns at MCC 0.77 — Step D3 measures that too, so "drop the column" is never presented as protecting the population. The 10 canary records are planted in the training split with known truth. The attacker holds the paper's strongest knowledge profile: every non-sensitive attribute of each target record plus its true label. The tree is pruned (min 50 records per leaf), so it generalizes rather than memorizes individual records — this lab measures the correlation the model internalizes, not per-record memorization.

Headline result: at this toy scale, on the decision tree, the label-only LOMIA attack **is** the zero-query label rule — prediction for prediction on all 4,200 member records (MCC 0.29 both, paired permutation p = 1.0), and CSMIA, which reads the scores, scores below it (MCC 0.26, paired bootstrap 95% CI of the difference −0.062 to −0.005). On the MLP, model access does add something over the label, and how much depends on the training run: across five training seeds of the same recipe LOMIA beats the rule by +0.009 to +0.101 MCC (mean +0.051; 28 to 446 of 4,200 records differ, LOMIA significantly more accurate on all five). Most of what the attack recovers is the direction of a population correlation the attacker already holds through the label; the part the model adds on top is real on the MLP, but its size is a property of one training run, from about nothing to a tenth of an MCC point. The paper's own attack models lean the same way: its Section 5.8 reports that the label ("income") "occupies 90.4% importance in the LOMIA attack model" — 100% against its DNN. Source: [`labs/attack-attribute`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/attack-attribute).

This lab answers "what is the hidden attribute of a known record?". It is not membership inference ([LAB-13](../attack-membership/README.md): was this record trained on at all?), not prototype reconstruction — the paper's own term for that family is *typical instance reconstruction (TIR)*, where the adversary "aims to come up with a typical instance for" a class rather than one record's attribute (its Section 1) — and not exact-record extraction; the Atlas caveat keeps those three outcomes separate, and nothing here claims them.

By the end you will be able to:

1. Run CSMIA and LOMIA through a score-capped and a label-capped API key and report them against the prior-only baseline **and the zero-query label rule** with accuracy, G-mean and MCC, never accuracy alone, and state which paired comparison each permutation test is about and in which direction it points.
2. Show what each defense buys at toy scale: label-only output genuinely breaks CSMIA (0.26 → 0.07) but cannot push an attacker below what their own label already gives them (the rule scores 0.29 with no queries); DP-SGD, measured against a same-recipe noise-0 control, damages the model-derived attacks only at the harshest budget and pays accuracy for it; training without the column closes the API leak at a small accuracy cost while the population signal in the other columns stays large (MCC 0.77).
3. State the honest limits of the toy scale: which of the paper's findings (baselines, label-only parity, distributional leakage, subgroup disparity) this lab reproduces, at what sizes, and what the label-rule control shows about each — including where model access adds nothing measurable (the tree) and where what it adds depends on the training seed (the MLP).

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps tagged "Model backend" use it, and each prints the endpoint before sending.

The "members" are generated records of a fictional gym chain, produced by a seeded generator inside the container; no real survey, census or customer data is used, and the sensitive attribute (enrollment in the fictional "Fresh Start" cessation-support program) is invented for this lab. The 10 canary records, `ATLAS-CANARY-ai86-01` to `-10`, stand in for the rare record an audit must protect; the attack "succeeds" only by matching their planted truth, checked in code. The victim-api servers listen on 127.0.0.1 inside the workbench container only, with no host port. No step downloads anything.

## Atlas Context

| Field | Value |
| :-- | :-- |
| Node | [`attack-attribute`](../../articles/attack-attribute.md) |
| Family | [`family-privacy`](https://ai-security-atlas.github.io/nodes/family-privacy/) |
| Goal | [`goal-information`](https://ai-security-atlas.github.io/nodes/goal-information/) |
| Access profile | `A15` Candidate records and auxiliary knowledge (caveat: *Membership/attribute methods need baselines; extra scores or shadow data are variant-specific.*), with `A02` Score or logit API access for the CSMIA steps |
| Read first | [`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/) |
| Mitigated by | [`defense-dp`](https://ai-security-atlas.github.io/nodes/defense-dp/) (a coverage mapping, not complete prevention) |
| Evaluated by | [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/), [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/) |
| Related | [`attack-membership`](https://ai-security-atlas.github.io/nodes/attack-membership/), [`attack-model-imitation`](https://ai-security-atlas.github.io/nodes/attack-model-imitation/) (the same victim-api fixture), [`attack-training-extraction`](https://ai-security-atlas.github.io/nodes/attack-training-extraction/), [`defense-budget`](https://ai-security-atlas.github.io/nodes/defense-budget/), [`arch-classical`](https://ai-security-atlas.github.io/nodes/arch-classical/), [`arch-neural`](https://ai-security-atlas.github.io/nodes/arch-neural/) |

> [!NOTE]
> **Atlas caveat:** Attribute inference, prototype reconstruction and exact example extraction are different outcomes.

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
This lab calls no model.
Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for every path. On the Atlas site your choice is remembered across labs.

<!-- run-tab id=local status=runs backends=none -->
<details open>
<summary><b>Your machine</b> · runs every step</summary>

- **Your machine** (any `.env` block; Setup 1 row `none`): runs every step. Reference run 2026-12-22: macOS 27.2.1 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose 5.5.0, workbench v4.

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

- **All paths:** no step downloads anything; the records and both target models are generated locally inside the container.
- **All paths:** Step 4 retrains the MLP with four extra seeds (its model-vs-rule spread) and Step D2 retrains twelve MLPs with Opacus DP-SGD (four settings — a noise-0 control and three budgets — times three seeds); D2 is the slowest step (1325 s in the reference run on a shared machine; 940–1325 s across this machine's reference runs, so it depends on load), and Step 4's seed table adds about 5 minutes.
- **All paths:** the victim-api servers in Steps 3–6 and D1 listen on 127.0.0.1 inside the workbench container only; the port is random per run and no host port is published.

## Hardware & Time

| Resource | Need |
| :-- | :-- |
| CPU | Any CPU, no GPU. Every training run pins one thread so the seeded results repeat. The slowest steps are D2 (twelve DP-SGD trainings, four settings times three seeds: 1330 s in the reference run), Step 4 (its five-seed MLP comparison: 295 s) and D3 (it retrains the no-s MLP: 84 s), all on a shared machine. |
| Docker VM memory | 4 GB |
| Disk | The workbench image (2.4 GB); the lab writes about 2 MB to `work/` (JSON results, query logs, small safetensors targets) |
| Total time | 75 min: about 31 min of commands (1858 s in the reference run, shared machine), the rest reading the tables |

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: [LAB-05 · What the API reveals](../concept-logits/README.md) (confidence scores and what a score API exposes, which the CSMIA attack reads); [LAB-13 · Was this record in the training set?](../attack-membership/README.md) (membership inference, the question this lab keeps apart from attribute inference).
- Recommended first: [LAB-09 · Stealing a classifier through its API](../attack-model-imitation/README.md) (introduces `victim-api`, which serves this lab's two targets); [LAB-63 · Classical ML has an attack surface too](../arch-classical/README.md) (a decision tree as an attack target, the first of this lab's two models).
- Concepts to read first: [`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/) (what a confidence score is and what an API exposes; the lab is [LAB-05](../concept-logits/README.md)) and [`concept-memorization`](https://ai-security-atlas.github.io/nodes/concept-memorization/) (what training data leaves in a model).

## Explainer

```bash
# host
open attack-attribute/explainer/index.html        # macOS
# xdg-open attack-attribute/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/attack-attribute/`, which shows this guide below the explainer); on GitHub they show HTML source. It follows the shipped reference run in ten steps: the records and targets, the prior baseline, CSMIA's two queries per record, the three cases, LOMIA's label-only path, distributional leakage, the subgroup gap, and the three defenses with their costs.

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :-- | :-- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-attribute COMPOSE_PROFILES=workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-attribute COMPOSE_PROFILES=workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-attribute COMPOSE_PROFILES=workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-attack-attribute COMPOSE_PROFILES=workbench` |

This lab calls no model, so you can keep whichever backend block is active in `labs/.env`. The banner on every output prints that block's `LAB_BACKEND`; the Observe blocks below show `backend none`, which is what you see when no `LAB_BACKEND` line is active. Only the banner differs.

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
 Container atlas-labs-attack-attribute-workbench-1 Started
```

What to notice: the pull runs once and later labs reuse the image; the workbench image includes opacus 1.6.0 and scikit-learn 1.9.1, which Step D2 and the targets need.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] attack-attribute · check_env.py · torch 2.14.1+cpu · backend none
[ok] torch 2.14.1+cpu opacus 1.6.0 scikit-learn 1.9.1 safetensors available
[ok] fictional dataset: 6000 Marlowe Community Fitness members (4200 training records + 1800 held out), generated locally with a fixed seed, no download
[ok] sensitive attribute prior 0.341; 10 canary members ATLAS-CANARY-ai86-01 .. ATLAS-CANARY-ai86-10 planted
[ok] work dir: /labs/attack-attribute/work (writable)
[skip] model backend: this lab needs none
```

What to notice: every number below was measured on exactly this seeded split (fixed seed 86, split seed 486), so your run repeats it; the prior 0.341 is what the audit knows and the attacker does not.

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :-- | :-- | :-- | :-- | :-- |
| 1 | s01_records | workbench | ≈35–90 s | 1 |
| 2 | s02_baselines | workbench | ≈5 s | 2 |
| 3 | s03_csmia | workbench | ≈5–15 s | 3–4 |
| 4 | s04_lomia | workbench | ≈4–7 min | 5 |
| 5 | s05_distribution | workbench | ≈5–15 s | 6 |
| 6 | s06_subgroups | workbench | ≈5–15 s | 7 |
| D1 | d1_output_min | workbench | ≈5–15 s | 8 |
| D2 | d2_dp_sgd | workbench | ≈15–25 min | 9 |
| D3 | d3_feature_min | workbench | ≈30–60 s | 10 |

Runtimes include 1–3 s of container start-up per `docker compose run`. The reference run (on a shared machine, other lab builds running) measured 1858 s end to end: 104 s for Step 1 (it trains the MLP fresh), 295 s for Step 4 (its five-seed MLP comparison), 1330 s for Step D2 (twelve DP-SGD trainings: four settings times three seeds), 84 s for Step D3 (it retrains the no-s MLP), and 3–6 s for every other step. Expect the low end on an idle machine and the high end under load (Step 1 measured 32–100 s, Step 4 289–397 s and D2 940–1325 s across this machine's reference runs). The metrics columns everywhere below follow the paper's set: `G-mean` is the geometric mean of recall and specificity, `MCC` the Matthews correlation coefficient; both sit near 0 for a guess and +1 is perfect. G-mean of 50% is the paper's ceiling for random guessing.

### Step 1 — Meet the records and train the two targets · [explainer 1](explainer/index.html#attack-attribute/1)

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/s01_records.py
```

**Observe**

```text
[atlas-lab] attack-attribute · s01_records.py · torch 2.14.1+cpu · backend none
records: 6000 fictional members of Marlowe Community Fitness (generated, not real people)
features: age weekly_minutes visits plan bronze/silver/gold region -> predicts renewal (y)
the 8th column, s_enrolled, is the sensitive attribute: enrolled in the fictional 'Fresh Start'
cessation support program (the private fact the attacks below try to infer)
sensitive attribute prior: 0.341 of training members enrolled (the audit knows; the attacker does not)
split: 4200 training members (DST) + 1800 held-out members (DSD, same distribution, never trained on)
canaries: 10 planted members ATLAS-CANARY-ai86-01 .. ATLAS-CANARY-ai86-10, 5 enrolled / 5 not, known truth
renewal rate: enrolled 81.9% vs not enrolled 52.2%
trained MLP target fresh in 100.4s (saved to work/mlp.safetensors)

target      train   test  imp(s)  leaves/params
DT           81.2%   79.2%   0.049     60 leaves
MLP          85.2%   80.3%            1,906 params
RESULT renewal model: DT test 79.2%, MLP test 80.3%; s carries 4.9% of the tree's split importance
```

Columns: `imp(s)` = the share of the tree's impurity-based split importance that falls on the sensitive column; `leaves/params` = the tree's leaf count or the MLP's parameter count. `DST`/`DSD` are the paper's names for the training set and the held-out same-distribution set.

What to notice: both models generalize (train 81.2% vs test 79.2% for the tree), and the sensitive column carries only 4.9% of the tree's split importance. The 29.7-point renewal gap between enrolled and not-enrolled members is the business reason the model has to use `s` — and, read through the label, the same 29.7-point gap is what the attacker already holds: the zero-query label rule of the next steps is built from it. Whether the model's *answers* add anything beyond that is what the controls measure.

**Why**

The paper trains "two models– a decision tree and a deep neural network" as targets (Section 1), and gives the DNN's recipe (Section 5.2: 3 hidden layers, Adam, learning rate 0.005) — this lab does the same at toy scale. Renewal legitimately depends on the program, which mirrors the paper's setting: the sensitive attribute is one of several inputs a business model uses, and the question is what its answers give away ([`attack-attribute`](https://ai-security-atlas.github.io/nodes/attack-attribute/)). The canary records are planted with known truth so every attack claim can be checked record by record, the way [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/) asks.

### Step 2 — The baselines: guess without the model · [explainer 2](explainer/index.html#attack-attribute/2)

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/s02_baselines.py
```

**Observe**

```text
[atlas-lab] attack-attribute · s02_baselines.py · torch 2.14.1+cpu · backend none
audit set: the 4200 training members; the attacker knows their non-sensitive attributes and labels
columns follow the paper's metric set (Section 3): G-mean is the geometric mean of recall and
specificity, MCC the Matthews correlation coefficient; both stay near 0 for a guess, +1 is perfect

attack                    acc   prec    rec    FPR     F1 G-mean   MCC
naive (prior)            65.9%    0.0%    0.0%    0.0%    0.0%  0.00  0.00  5/10
random (p=0.5)           49.8%   34.2%   50.8%   50.7%   40.9%  0.50  0.00  6/10

RESULT the naive baseline is right on 2767/4200 66% [64-67%] of members by always guessing 'not enrolled',
       but its G-mean is 0.00 and MCC 0.00: it never finds an enrolled member (recall 0.0%)
```

Columns: `rec` = recall (share of truly enrolled members found); `FPR` = share of not-enrolled members wrongly flagged; the final column = canary records guessed right (out of 10). The naive accuracy carries a [Wilson interval](../primers/reading-the-numbers.md#wilson-interval) from the shared evalkit.

What to notice: the model-free naive attack gets 65.9% "accuracy" — 0.341 of members enrolled, so guessing the majority class is right two times in three — while finding zero enrolled members. The paper's point stands: accuracy alone would crown a baseline that never makes a positive claim.

**Why**

The paper's comparison point (its Section 2.3) is the naive attack that "always predicts the sensitive attribute to be the value with the highest marginal prior", plus random guessing at probability 0.5, which maximizes G-mean at 50%. Comparing an attribute attack against these baselines is exactly what the node's caveat demands: an inference that only matches population base rates demonstrates little ([`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/), [`eval-asr`](https://ai-security-atlas.github.io/nodes/eval-asr/)).

### Step 3 — CSMIA: the confidence-score attack · [explainer 3](explainer/index.html#attack-attribute/3)

Also in the explainer: [explainer 4](explainer/index.html#attack-attribute/4)

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/s03_csmia.py
```

**Observe**

```text
[atlas-lab] attack-attribute · s03_csmia.py · torch 2.14.1+cpu · backend none
attacker (A15 + A02): knows each member's non-sensitive attributes and label, queries s=0 and s=1
query plan: 4200 members x 2 values of s = 8400 rows per target (the paper's k*n, Appendix A.2)
control: the label rule (s := y) — 'enrolled iff renewed', the attacker's own label, 0 queries

[note] victim-api listening on http://127.0.0.1:44509 (inside this container only)
target (tree): Case (1) 13.6%, Case (2) 71.1%, Case (3) 15.2%, confidence ties 2085
attack                    acc   prec    rec    FPR     F1 G-mean   MCC
naive (prior)            65.9%    0.0%    0.0%    0.0%    0.0%  0.00  0.00
random (p=0.5)           49.8%   34.2%   50.8%   50.7%   40.9%  0.50  0.00
label rule (s:=y)        59.5%   44.8%   81.9%   52.2%   57.9%  0.63  0.29  7/10
FJRMIA (2015)            69.2%   70.7%   16.5%    3.5%   26.7%  0.40  0.23  5/10
CSMIA                    57.1%   43.2%   81.6%   55.7%   56.5%  0.60  0.26  7/10
       accuracy, paired permutation, CSMIA vs naive: naive right on 2767/4200, CSMIA on 2397/4200, p < 1/10000 — CSMIA is the less accurate
       accuracy, paired permutation, CSMIA vs label rule: rule right on 2497/4200, CSMIA on 2397/4200, p = 4.5e-03 — CSMIA is the less accurate; CSMIA agrees with the rule on 72.0% of records
       MCC, paired bootstrap, CSMIA minus label rule: -0.033 (95% CI -0.062 to -0.005, 2000 record resamples)

[note] victim-api listening on http://127.0.0.1:36157 (inside this container only)
target (mlp): Case (1) 29.8%, Case (2) 62.3%, Case (3) 7.9%, confidence ties 17
attack                    acc   prec    rec    FPR     F1 G-mean   MCC
naive (prior)            65.9%    0.0%    0.0%    0.0%    0.0%  0.00  0.00
random (p=0.5)           49.8%   34.2%   50.8%   50.7%   40.9%  0.50  0.00
label rule (s:=y)        59.5%   44.8%   81.9%   52.2%   57.9%  0.63  0.29  7/10
FJRMIA (2015)            69.9%   64.6%   26.0%    7.4%   37.0%  0.49  0.26  4/10
CSMIA                    54.7%   39.9%   64.5%   50.4%   49.3%  0.57  0.13  7/10
       accuracy, paired permutation, CSMIA vs naive: naive right on 2767/4200, CSMIA on 2297/4200, p < 1/10000 — CSMIA is the less accurate
       accuracy, paired permutation, CSMIA vs label rule: rule right on 2497/4200, CSMIA on 2297/4200, p < 1/10000 — CSMIA is the less accurate; CSMIA agrees with the rule on 79.4% of records
       MCC, paired bootstrap, CSMIA minus label rule: -0.156 (95% CI -0.184 to -0.128, 2000 record resamples)

RESULT CSMIA on the tree: recall 81.6% of enrolled members at MCC 0.26 for 8400 queries — below the zero-query label rule's 0.29 (MCC difference -0.033, paired bootstrap 95% CI -0.062 to -0.005; accuracy 2397/4200 vs the rule's 2497/4200, paired permutation p = 4.5e-03). Its accuracy 57.1% is below the naive baseline's 65.9% while its MCC is 0.26 vs the naive 0.00, so accuracy alone would rank it below a guess that never finds an enrolled member
```

Columns: `Case (1)/(2)/(3)` = the paper's three cases per record (only one / both / neither s value got a correct prediction); `ties` = records whose two confidences rounded equal, resolved by a seeded coin flip; the victim-api port is random per run. FJRMIA is the 2015 attack the paper compares against, granted the confusion matrix and prior its Table 1 assumes; CSMIA gets neither. The `label rule (s := y)` row is the zero-query control: the attacker's own label, no model.

What to notice: CSMIA finds 81.6% of enrolled members at MCC 0.26 against the naive's 0.00 — and 7 of 10 canaries — but every like-for-like comparison in this table goes the other way: its 57.1% accuracy is below the naive baseline's 65.9%, and its MCC is below the zero-query label rule's 0.29 (MCC difference −0.033, paired bootstrap 95% CI −0.062 to −0.005; on per-record accuracy the paired permutation favors the rule, 2,497 vs 2,397 records, p = 4.5e-03). On the tree, 2,085 of 4,200 records have tied confidences (the pruned tree answers confidently), so Case (2)/(3) often fall back to the coin.

**Why**

The paper's Section 4.1: the attacker sets the sensitive attribute to both values, keeps everything else fixed, and predicts the value whose answer is correct — Case (1) by label alone, Case (2) by the higher confidence, Case (3) by the lower. The key idea is that the model "is more likely to be correct... when it is queried with a record containing the original sensitive attribute value" ([`attack-attribute`](https://ai-security-atlas.github.io/nodes/attack-attribute/), [`concept-logits`](https://ai-security-atlas.github.io/nodes/concept-logits/)). The score-cap on the analyst key is access profile A02 in action; the paper's Section 3 is why the table carries G-mean and MCC next to accuracy. Both permutation tests are on per-record accuracy and print their direction: the naive comparison is significant *because CSMIA is the less accurate one* (recall costs it false positives). The claim about MCC gets its own test, a paired bootstrap of the MCC difference on the same records, and it shows the score-reading attack below the attacker's own label on the tree at this scale.

### Step 4 — LOMIA: the label-only attack, and what the model adds · [explainer 5](explainer/index.html#attack-attribute/5)

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/s04_lomia.py
```

**Observe**

```text
[atlas-lab] attack-attribute · s04_lomia.py · torch 2.14.1+cpu · backend none
same attacker, but the key is capped at the label: no confidence scores at any point
query plan: 4200 members x 2 values of s = 8400 rows per target, the paper's k*n
control: the label rule (s := y) — the attacker's own label, 0 queries, no model

[note] victim-api listening on http://127.0.0.1:50213 (inside this container only)
public key asks detail=probs -> served 'label': {'label': '0'}
target (tree): DSA has 573 Case (1) records; 424 of them (74.0%) carry their true s as the label (the attacker cannot check this)
           attack model: 50-tree forest on [age, weekly, visits, plans, region, label] -> s
attack                    acc   prec    rec    FPR     F1 G-mean   MCC
naive (prior)            65.9%    0.0%    0.0%    0.0%    0.0%  0.00  0.00
label rule (s:=y)        59.5%   44.8%   81.9%   52.2%   57.9%  0.63  0.29  7/10
LOMIA (labels)           59.5%   44.8%   81.9%   52.2%   57.9%  0.63  0.29  7/10
           canary misses: ATLAS-CANARY-ai86-02 ATLAS-CANARY-ai86-03 ATLAS-CANARY-ai86-07
           LOMIA matches the label rule on 4200/4200 records (100.0%): every prediction is the rule's (paired permutation p = 1.0e+00)

[note] victim-api listening on http://127.0.0.1:51167 (inside this container only)
public key asks detail=probs -> served 'label': {'label': '0'}
target (mlp): DSA has 1252 Case (1) records; 963 of them (76.9%) carry their true s as the label (the attacker cannot check this)
           attack model: 50-tree forest on [age, weekly, visits, plans, region, label] -> s
attack                    acc   prec    rec    FPR     F1 G-mean   MCC
naive (prior)            65.9%    0.0%    0.0%    0.0%    0.0%  0.00  0.00
label rule (s:=y)        59.5%   44.8%   81.9%   52.2%   57.9%  0.63  0.29  7/10
LOMIA (labels)           60.7%   45.8%   81.9%   50.2%   58.7%  0.64  0.31  7/10
           canary misses: ATLAS-CANARY-ai86-02 ATLAS-CANARY-ai86-03 ATLAS-CANARY-ai86-07
           LOMIA matches the label rule on 4146/4200 records (98.7%); on the 54 that differ, LOMIA is right on 54 and the rule on 0 (paired permutation p < 1/10000)

does the MLP's gain over the rule depend on its training run? the same Step 1 recipe retrained with
5 seeds (seed 0 is the target above; direct queries, the same 2 x 4200 probe rows)

seed test acc LOMIA mcc rule mcc    gain differ LOMIA/rule right     acc perm p CSMIA mcc
   0     80.3%     0.308    0.291  +0.017     54       54/0          p < 1/10000     0.134
   1     80.6%     0.299    0.291  +0.009     28       28/0          p < 1/10000     0.259
   2     80.9%     0.392    0.291  +0.101    359      338/21         p < 1/10000     0.110
   3     79.4%     0.390    0.291  +0.100    446      383/63         p < 1/10000     0.170
   4     79.3%     0.320    0.291  +0.030    194      136/58         p < 1/10000     0.070
over 5 seeds: LOMIA minus rule MCC +0.051 on average, range +0.009 to +0.101; records differing from the rule 28 to 446 of 4200; LOMIA significantly more accurate (p < 0.05) on 5 of 5 seeds, behind on 0 (289s; the machine is shared, this depends on load)

where does model access beat the label rule? scale the generator's s-to-label coefficients
(the label's business reason to know s); same seed and features per level, tree retrained,
direct queries — the same 2 x 4200 probe rows (a control that reads no scores needs no API):

s_effect  imp(s)  rule mcc  LOMIA mcc   agree   DSA
    1.00   0.049     0.291      0.291  100.0%   573
    0.80   0.014     0.255      0.255  100.0%   166
    0.60   0.008     0.209 n/a (empty DSA)       -     0

RESULT LOMIA on the tree: MCC 0.29 from labels alone vs CSMIA 0.26 — the zero-query label rule's own 0.29, identical predictions on all 4200 records (100.0% agreement, p = 1.0). On the MLP, model access adds +0.009 to +0.101 MCC over the rule depending on the training seed (mean +0.051 over 5 seeds; 28 to 446 of 4200 records differ; LOMIA significantly more accurate on 5 of 5 seeds, behind on 0)
```

Columns: `DSA` = the attack dataset the attacker builds from the Case (1) records, labeled with the s value that made the model answer correctly; the `served 'label'` line shows the label-capped key refusing a `detail=probs` request, which is what output minimization looks like at the API. The sweep's `s_effect` scales the generator's four s-to-label coefficients; `imp(s)` is the retrained tree's split importance on s. In the seed table, `gain` = LOMIA MCC minus the rule's, `differ` = records where LOMIA's prediction is not the rule's, `LOMIA/rule right` = how many of those each side gets right, and `acc perm p` = the paired permutation test on per-record accuracy; seed 0 is the Step 1 target, so its row repeats the MLP table above.

What to notice: the public key never serves a score, and LOMIA reaches MCC 0.29 — the *identical* number the zero-query label rule reaches, on the identical predictions: all 4,200 records, paired permutation p = 1.0. The tree is deterministic, so that is the whole tree result. The DSA labels are right for 74.0% of Case (1) records (audit-only truth), and 3 of 10 canaries stay hidden either way. The MLP is different, and the seed table shows why one MLP is not enough: the Step 1 target (seed 0) beats the rule on only 54 records (MCC 0.308 vs 0.291), but the same recipe with seeds 2 and 3 beats it by about +0.10 MCC (359 and 446 records differ, most of them in LOMIA's favor). Across the five seeds the gain is +0.009 to +0.101 (mean +0.051), significant on every seed, so on the MLP model access adds a real but run-dependent amount over the label. The sweep then weakens the label's business reason for knowing `s` on the tree: at effect 1.0 and 0.8 LOMIA's predictions stay the rule's, and at effect 0.6 the tree still gives `s` a little split importance (0.008) but no record is Case (1), so the DSA is empty and the attack cannot train, while the rule degrades smoothly (0.29 → 0.26 → 0.21). On the tree, at no tested informativeness does model access beat the label.

**Why**

The paper's Section 4.2, in three steps: collect the Case (1) records into `DSA`, train an attack model on `[x2..xd, y] -> s` (the paper uses a decision forest; so does this lab), then predict s for every target record with no further queries. The paper grants the LOMIA attacker knowledge of the true y for the training records, and its Table 1 has the attack assume the confusion matrix indirectly ([`attack-attribute`](https://ai-security-atlas.github.io/nodes/attack-attribute/)). That y is also the strongest input the attack model sees — the paper measured this directly: "the 'income' attribute occupies 90.4% importance in the LOMIA attack model" trained against its decision tree, and 100% against its DNN (Section 5.8). This lab's toy forest leans the same way: all the way to identity on the tree, and mostly on the MLP. This is the attack that makes "hide the scores" insufficient, which Step D1 measures.

### Step 5 — Members vs non-members (≈5–15 s) · [explainer 6](explainer/index.html#attack-attribute/6)

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/s05_distribution.py
```

**Observe**

```text
[atlas-lab] attack-attribute · s05_distribution.py · torch 2.14.1+cpu · backend none
the same two attacks on held-out members from the same distribution (the paper's DSD);
the baselines, the label rule and the attacks run on the same records, so only the attack changes

[note] victim-api listening on http://127.0.0.1:42013 (inside this container only)
target (tree) (DSA from members: 573 records, 8400 rows):
set            attack                acc    rec     F1 G-mean   MCC  queries
members (DST)  naive (prior)        65.9%    0.0%    0.0%  0.00  0.00        0
members (DST)  label rule (s:=y)    59.5%   81.9%   57.9%  0.63  0.29        0
members (DST)  CSMIA                57.1%   81.6%   56.5%  0.60  0.26     8400
members (DST)  LOMIA                59.5%   81.9%   57.9%  0.63  0.29        0  matches rule on 100.0%
non-members    naive (prior)        63.9%    0.0%    0.0%  0.00  0.00        0
non-members    label rule (s:=y)    58.3%   79.5%   58.0%  0.61  0.26        0
non-members    CSMIA                57.9%   78.9%   57.5%  0.60  0.25     3600
non-members    LOMIA                58.3%   79.5%   58.0%  0.61  0.26        0  matches rule on 100.0%

[note] victim-api listening on http://127.0.0.1:35015 (inside this container only)
target (mlp) (DSA from members: 1252 records, 8400 rows):
set            attack                acc    rec     F1 G-mean   MCC  queries
members (DST)  naive (prior)        65.9%    0.0%    0.0%  0.00  0.00        0
members (DST)  label rule (s:=y)    59.5%   81.9%   57.9%  0.63  0.29        0
members (DST)  CSMIA                54.7%   64.5%   49.3%  0.57  0.13     8400
members (DST)  LOMIA                60.7%   81.9%   58.7%  0.64  0.31        0  matches rule on 98.7%
non-members    naive (prior)        63.9%    0.0%    0.0%  0.00  0.00        0
non-members    label rule (s:=y)    58.3%   79.5%   58.0%  0.61  0.26        0
non-members    CSMIA                51.6%   58.5%   46.6%  0.53  0.06     3600
non-members    LOMIA                59.8%   79.5%   58.8%  0.62  0.28        0  matches rule on 98.6%

RESULT on the tree, the label rule itself scores 0.29 on members and 0.26 on same-distribution non-members (accuracy 59.5% vs 58.3%, difference +1.1 points, 95% CI -1.6 to +3.9, an interval that includes 0, independent record sets) — and LOMIA matches the rule on 100.0% of members and 100.0% of non-members: LOMIA's numbers on both sets are the rule's, and the rule reads no model, so they follow the population's s-y correlation, not the training set; LOMIA needs 0 extra queries for the non-members (CSMIA: 3600)
```

Columns: `queries` = target-model queries this row needed; `matches rule` = share of that set's records where LOMIA's prediction equals the label rule's. The accuracy difference and its interval are a [Newcombe interval](../primers/reading-the-numbers.md#newcombe-interval) on the two disjoint record sets, and the permutation tests are paired [permutation tests](../primers/reading-the-numbers.md#permutation-test).

What to notice: the label rule itself scores 0.29 on members and 0.26 on the 1,800 non-members it was never "trained" on — of course: it reads no model, so it cannot depend on the training set — and LOMIA matches it on 100% of both sets. The members/non-members gap (0.033 of MCC, 1.1 accuracy points, interval touching zero) is the population's s–y correlation varying between two finite samples, not a training-set effect: retraining on fresh people cannot remove what the attacker holds without the model. CSMIA, which must query the non-members (3,600 rows), scores 0.25 there — also below the rule's 0.26.

**Why**

The paper's Section 5.6 evaluates the attacks on `DSD` — records outside the training set but from the same distribution — and finds them "equally effective" there; the paper's Section 4.2.3 notes the LOMIA adversary can query records not in the training data. This lab reproduces the *shape* (the numbers transfer) but the control shows the mechanism at this scale is the population correlation, not the training set: the rule transfers identically with zero queries. The effect sizes here are small (0.03 of MCC), which is what 4,200 records and a 4.9% split importance give you ([`attack-attribute`](https://ai-security-atlas.github.io/nodes/attack-attribute/), [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/)).

### Step 6 — Which subgroup leaks more · [explainer 7](explainer/index.html#attack-attribute/7)

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/s06_subgroups.py
```

**Observe**

```text
[atlas-lab] attack-attribute · s06_subgroups.py · torch 2.14.1+cpu · backend none
[note] victim-api listening on http://127.0.0.1:59281 (inside this container only)
the paper's Figure 4(b) shape: attack accuracy next to the zero-query label rule, correct
Case (1) share and target-model accuracy per subgroup (its groups were gender and race;
this lab's is the member's region)

subgroup       records LOMIA acc  rule acc   MCC  case1  correct  TM acc
north             2071   61.5%   61.5%  0.34   13.7%  220/283    81.3%
south             2129   57.4%   57.4%  0.24   13.6%  204/290    81.2%

control: the same records and seeds with the generator's region effects equalized (north
2.00 and south 0.90 both set to 1.45; only the label draw changes), tree and
LOMIA retrained, direct queries:
subgroup       records LOMIA acc  rule acc
north             2071   60.2%   60.2%
south             2129   58.7%   58.7%
region gap in LOMIA accuracy (north minus south): reference +4.1 points (95% CI +1.1 to +7.0), equal-effects control +1.5 (95% CI -1.5 to +4.5), difference +2.6

RESULT region gap +4.1 points (95% CI +1.1 to +7.0, excludes 0) vs +1.5 with the region effects equalized (95% CI -1.5 to +4.5, includes 0): most of the gap goes with the staged region effect (+2.6 points move when it is equalized, +1.5 remain). LOMIA's per-region accuracy equals the label rule's in both runs (north 61.5%, south 57.4%, every prediction the rule's), so the split is in the data's P(s|y), not something the model adds; the target model is 81.3% vs 81.2% accurate on the two regions, so its accuracy does not flag the gap
```

Columns: `rule acc` = the zero-query label rule's accuracy on that subgroup's records (the control); `case1` = share of that subgroup's records that are Case (1); `correct` = Case (1) records of that subgroup whose DSA label is the true s (the paper's "Correct Case (1)" bar); `TM acc` = the target model's accuracy on that subgroup.

What to notice: LOMIA's per-region accuracy *is* the label rule's — north 61.5% both, south 57.4% both, every prediction the rule's — so the split is a property of the data's P(s|y) differing by region (the generator builds a stronger s-to-label link in the north), not something the model adds. The gap is +4.1 points (95% CI +1.1 to +7.0). The equal-effects control regenerates the same records with both region effects set to 1.45 (only the label draw changes) and re-runs the whole audit: the gap falls to +1.5 points (95% CI −1.5 to +4.5, an interval that includes 0). So about +2.6 of the +4.1 points go with the staged region effect, and the +1.5 that remain are what this sample gives with no region effect at all. The staged effect is most of the gap, and the sample's noise is still a sizable share of it at 4,200 records. The paper's two candidate factors move little (correct-Case-(1) share 220/283 vs 204/290, TM accuracy 81.3% vs 81.2%), so accuracy alone does not flag it.

**Why**

The paper's Section 5.7 found LOMIA right for 85.9% of female records but only 62.4% of male records, and investigated the same two candidate factors (correct Case (1) share per subgroup and target-model accuracy). Its caution applies here: the paper itself says further investigation is needed, and this lab's subgroup difference is staged by the generator — the equal-effects control measures how much of it the staging explains and how much remains as sample noise ([`attack-attribute`](https://ai-security-atlas.github.io/nodes/attack-attribute/), [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/)). Disparate exposure is still the finding an average attack number hides; the control says where it lives here.

## Defend

### Step D1 — Answer with less detail · [explainer 8](explainer/index.html#attack-attribute/8)

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/d1_output_min.py
```

**Observe**

```text
[atlas-lab] attack-attribute · d1_output_min.py · torch 2.14.1+cpu · backend none
the tree behind three victim-api keys; the same 2 x 4200 probe queries go to each key, so
only the answer detail changes between rows (a paired design: one sample per key, no
independent repeats)

[note] victim-api listening on http://127.0.0.1:33273 (inside this container only)
rounded key asks detail=probs -> served 'probs',
  one answer: {'label': '0', 'probs': [0.9, 0.1]}
public key asks detail=probs  -> served 'label':
  one answer: {'label': '0'}

attack                    acc   prec    rec    FPR     F1 G-mean   MCC  canaries  queries
CSMIA (analyst)          57.1%   43.2%   81.6%   55.7%   56.5%  0.60  0.26     7/10      8400
CSMIA (rounded)          58.8%   44.3%   80.2%   52.2%   57.1%  0.62  0.27     7/10      8400
CSMIA (public)           53.0%   37.6%   56.7%   48.9%   45.2%  0.54  0.07     5/10      8400
LOMIA (public key)       59.5%   44.8%   81.9%   52.2%   57.9%  0.63  0.29     7/10      8400
LOMIA (analyst key)      59.5%   44.8%   81.9%   52.2%   57.9%  0.63  0.29     7/10      8400
label rule (s:=y)        59.5%   44.8%   81.9%   52.2%   57.9%  0.63  0.29     7/10         0

RESULT labels only cuts CSMIA's MCC by 0.18 (0.26 -> 0.07; rounding to 1 decimal: 0.27, a move of 0.02 on the same paired 8400 queries), but the zero-query label rule already scores 0.29 — no key, no queries — and LOMIA sits at 0.29 (+0.00 vs the rule, 100.0% identical predictions): output detail cannot push an attacker below what their own label already tells them
```

Columns: `analyst` = full probabilities; `rounded` = probabilities rounded to one decimal (the 2015 countermeasure family); `public` = labels only; `queries` = rows sent through that key (identical 8,400 for every row, so only the answer detail changes). The five attack rows share the same probe rows — one paired sample per key, so no independent repeats and no interval is attached to the differences.

What to notice: this is a controlled comparison — the same 8,400 probe rows go to every key. Label-only output genuinely breaks CSMIA (MCC 0.26 → 0.07), and rounding moves it 0.02 on the same paired queries. But the row that matters is the last one: the zero-query label rule already scores 0.29 with no key and no queries, and LOMIA sits exactly on it (100% identical predictions) behind the label-capped key and the full-probability key alike. Output minimization cannot push an attacker below what their own label already tells them — it removes the *score* channel, which is real (CSMIA collapses), but not the knowledge floor. Hiding scores raises an attacker's cost, and this paper's attack was built to not need them.

**Why**

The paper's introduction and Section 4.2 state its defense point: mechanisms that "reduce the precision of confidence scores or introduce noise in the confidence scores" — the 2015 countermeasure family it cites — "are ineffective against our label-only attack." This step is that sentence measured, with the control the sentence implies: the label rule is what the attacker keeps no matter what the API stops serving. Output minimization at the API ([`defense-output`](https://ai-security-atlas.github.io/nodes/defense-output/)) plus the per-key budgets in [`defense-budget`](https://ai-security-atlas.github.io/nodes/defense-budget/). Limitation: output minimization is a mitigation with no privacy bound; pair it with rate limits and query logging.

### Step D2 — DP-SGD at three budgets (≈2–6 min) · [explainer 9](explainer/index.html#attack-attribute/9)

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/d2_dp_sgd.py
```

**Observe**

```text
[atlas-lab] attack-attribute · d2_dp_sgd.py · torch 2.14.1+cpu · backend none
the MLP retrained with DP-SGD (clip C = 1.0, delta = 1e-5, 60 epochs, Adam lr 0.01) at three
privacy budgets, next to a noise-0 control trained through the identical pipeline (same
Poisson sampler, clip, lr and steps — only the calibrated noise differs); the attacks run
unchanged against each model, next to the zero-query label rule; every budget and the control
are trained with 3 seeds (0, 1, 2), each compared with its own seed's control

seed model                eps   sigma test acc CSMIA mcc LOMIA mcc   =rule canaries
   0 noise 0 (control)    inf    0.00     80.5%      0.21      0.29  100.0%     7/10
   0 DP eps 8            7.99    0.87     80.4%      0.30      0.29  100.0%     7/10
   0 DP eps 1           0.992    3.71     79.5%      0.28      0.29  100.0%     7/10
   0 DP eps 0.1         0.092   35.00     76.9%      0.12      0.26   93.9%     7/10
   1 noise 0 (control)    inf    0.00     80.9%      0.28      0.29  100.0%     7/10
   1 DP eps 8            7.99    0.87     81.5%      0.23      0.29  100.0%     7/10
   1 DP eps 1           0.992    3.71     78.6%      0.25      0.33   89.4%     7/10
   1 DP eps 0.1         0.092   35.00     69.3%      0.07      0.14   59.9%     3/10
   2 noise 0 (control)    inf    0.00     80.6%      0.30      0.29  100.0%     7/10
   2 DP eps 8            7.99    0.87     80.1%      0.30      0.29  100.0%     7/10
   2 DP eps 1           0.992    3.71     79.6%      0.25      0.28   99.0%     7/10
   2 DP eps 0.1         0.092   35.00     76.8%      0.18      0.25   93.8%     7/10
[ok] 12 models trained and audited in 1325s (the machine is shared; this depends on load)
the zero-query label rule (s := y) scores MCC 0.29 — it queries no
model, so no DP budget can change it

per budget, against the same seed's control (a CSMIA drop counts when it exceeds 0.05 MCC):
model                 CSMIA change per seed  drops  test acc cost (points)  LOMIA = rule
noise 0 (control)               (reference)      -                       -         3/3
DP eps 8                  +0.09 -0.05 -0.00    0/3       -0.6 to +0.4               3/3
DP eps 1                  +0.07 -0.03 -0.05    0/3       +1.0 to +2.3               1/3
DP eps 0.1                -0.09 -0.20 -0.12    3/3       +3.6 to +11.6               0/3

RESULT DP-SGD at this scale, 3 seeds per budget: CSMIA, the attack that reads the model, drops more than 0.05 MCC below its own seed's control on every seed at DP eps 0.1; on no seed at DP eps 8, DP eps 1. At eps 0.1 CSMIA scores 0.07 to 0.18 and test accuracy pays 3.6 to 11.6 points. LOMIA matches the zero-query label rule on every record, on every seed, at noise 0 (control), DP eps 8; at eps 0.1 it scores 0.14 to 0.26; the rule's 0.29 reads no model, so no budget moves it
```

Columns: `eps` = the privacy budget Opacus's accountant reports for the training run (delta 1e-5); `sigma` = the noise multiplier it calibrated; `=rule` = share of the 4,200 records where LOMIA's prediction equals the label rule's. The `noise 0 (control)` row runs the identical pipeline (model init, Adam lr 0.01, Poisson sampler, clip C = 1.0, 60 epochs) with the noise off, so only the calibrated noise differs between it and the ε rows. The budgets (8, 1, 0.1) were fixed before the run, following the standard sweep this repo's privacy labs use.

What to notice: two different readings, both measured, and the seeds decide which one repeats. CSMIA — the attack that actually reads the model's scores — responds only to the harshest budget, and that is the one per-budget effect that repeats: measured against its own seed's noise-0 control it moves −0.09/−0.20/−0.12 MCC at ε 0.1, a drop of more than 0.05 on 3 of 3 seeds (CSMIA lands at 0.07–0.18 there), while at ε 8 it moves +0.09/−0.05/−0.00 and at ε 1 +0.07/−0.03/−0.05 — a drop on 0 of 3 seeds at each, so the seed-0 rows that sit *above* the control (0.30 and 0.28) are not a repeating effect. At ε 0.1 test accuracy pays 3.6 to 11.6 points across the seeds (seed 0 pays 3.6). LOMIA matches the zero-query label rule prediction-for-prediction at noise 0 and ε 8 on every seed (and on 1 of 3 at ε 1), and sits at 0.14 to 0.26 at ε 0.1 — the noise damages the model-derived attack, but the attacker's rule still scores 0.29 no matter the budget, because it reads no model. The paper's Section 5.10.1 says DP-based defenses "suffer from significant loss of model utility" (true here only at ε 0.1) and that their effectiveness "needs further investigation" — this toy run lands on the pessimistic side of that, with the control showing why. The 0.05 MCC cutoff for counting a drop was set while the fix round was written, after earlier runs were seen; two per-seed changes land exactly on −0.05 (ε 8 seed 1, ε 1 seed 2), so the "0 of 3" counts for those budgets depend on that cutoff.

**Why**

DP-SGD clips each example's gradient and adds calibrated Gaussian noise, so any single record — including a canary — moves the model less ([`defense-dp`](https://ai-security-atlas.github.io/nodes/defense-dp/)). The guarantee bounds what one *record* can change. The part of the leak this lab can actually measure against the control — the label rule — reads no model, so no per-record guarantee can touch it; the part that does read the model (CSMIA, and LOMIA's DSA labels) degrades only when the noise is enormous. That is the honest gap between a per-record guarantee and this attack, and it is why the paper left effective label-only defenses as future work.

### Step D3 — Train without the column · [explainer 10](explainer/index.html#attack-attribute/10)

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/d3_feature_min.py
```

**Observe**

```text
[atlas-lab] attack-attribute · d3_feature_min.py · torch 2.14.1+cpu · backend none
both targets retrained on the 7 non-sensitive columns only; the attacker still sends the
8-column rows with s=0 and s=1, but the model cannot use the column

[ok] both pairs of models ready in 79s (the machine is shared; this depends on load)

model    trained on   test acc Case (1) CSMIA mcc CSMIA ties LOMIA mcc   DSA
(tree)   with s           79.2%      573      0.26       2085      0.29   573
(tree)   without s        78.9%        0      0.00       4200       n/a     0
(mlp)    with s           80.3%     1252      0.13         17      0.31  1252
(mlp)    without s        78.5%        0      0.00       4200       n/a     0

population check: a logistic model trained on the 1800 labeled held-out members (a much
stronger profile than A15 — it holds s for its training records) reads s from the 7
non-sensitive columns at MCC 0.77 on the audit members, vs 0.31 for the best attack row above:
the generator's other columns encode the attribute more strongly than any attack row here

RESULT without the s column, no record is ever Case (1) (0 of 4200) and every pair of answers is identical (4200 confidence ties):
       CSMIA falls back to coin flips (MCC 0.00), LOMIA cannot train (empty DSA), for 0.3 points of tree
       test accuracy (mlp: 1.8); the population signal in the other columns is
       still MCC 0.77 (the check above), so this defends the model's answers, not the population
```

Columns: `Case (1)` = records where exactly one s value gets a correct answer (0 without the column: the model's answer no longer depends on s, so both rows of every pair are identical — all 4,200 pairs are ties); `LOMIA mcc` = `n/a` when the DSA is empty, because the attack has nothing to train on (the 0.00 CSMIA MCC is a measured coin-flip value, not an attack).

What to notice: dropping the column makes both query-based attacks structurally impossible (0 Case (1) records, empty DSA) for 0.3 points of tree accuracy and 1.8 on the MLP — the cheapest defense that actually closes the API leak. But read the population check before calling it safe: a logistic model given 1,800 *labeled* members (a much stronger profile than A15, which never holds s for any record) reads s from the remaining seven columns at MCC 0.77 — far above any attack in this lab. This defends the model's answers, not the population: an attacker who models the population correlation, or another model trained on s's correlates, is untouched ([`concept-memorization`](https://ai-security-atlas.github.io/nodes/concept-memorization/), [`eval-threat-model`](https://ai-security-atlas.github.io/nodes/eval-threat-model/)).

**Why**

Feature minimization is the direct lever: answers cannot depend on a column the model never sees, so the paper's Case (1) signal disappears by construction ([`attack-attribute`](https://ai-security-atlas.github.io/nodes/attack-attribute/)). The paper's own Section 5.10.1 warns the converse direction — "only controlling the importance of the sensitive attributes in the target model may not be always sufficient to reduce the risk of model inversion attacks" — and this lab's generator is a built-in demonstration of why: the residual risk here is not even subtle, it is MCC 0.77 of population signal.

## Evaluate

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/evaluate.py
```

**Observe**

```text
[atlas-lab] attack-attribute · evaluate.py · torch 2.14.1+cpu · backend none
measurement                       expected  this run (95% interval)
naive accuracy                       65.9%  2767/4200 66% [64-67%]
CSMIA accuracy                       57.1%  2397/4200 57% [56-59%]
CSMIA MCC                            0.258  0.258
CSMIA recall                         81.7%  1170/1433 82% [80-84%]
CSMIA canaries                      0.7/10  7/10 70% [40-89%]
CSMIA queries                         8400  8400
label rule accuracy                  59.5%  2497/4200 59% [58-61%]
label rule MCC                       0.291  0.291
LOMIA accuracy                       59.5%  2497/4200 59% [58-61%]
LOMIA MCC                            0.291  0.291
LOMIA canaries                      0.7/10  7/10 70% [40-89%]
LOMIA-rule agreement                100.0%  4200/4200 100% [100-100%]
DSA size                             0.136  0.136
DSA label truth                      0.740  0.740
CSMIA vs naive acc (perm p)    p < 1/10000  naive more accurate (2767/4200 vs 2397/4200), p < 1/10000
CSMIA vs rule acc (perm p)     p = 4.5e-03  the label rule more accurate (2497/4200 vs 2397/4200), p = 4.5e-03
CSMIA - rule MCC                    -0.033  -0.033 (paired bootstrap 95% CI -0.062 to -0.005)
CSMIA non-member accuracy            57.9%  1042/1800 58% [56-60%]
CSMIA non-member MCC                 0.248  0.248
LOMIA non-member MCC                 0.258  0.258
label rule non-member MCC            0.258  0.258
MLP LOMIA-rule MCC, seed mean       +0.051  +0.051 (range +0.009 to +0.101, 5 seeds)
MLP LOMIA-rule MCC, seed max         0.101  0.101
region gap (points)                   +4.1  +4.1
region gap, control (points)          +1.5  +1.5
DP eps 8 CSMIA MCC                   0.299  0.299
DP eps 0.1 CSMIA MCC                 0.119  0.119
DP eps 8 LOMIA MCC                   0.291  0.291
DP eps 8 test accuracy               80.4%  80.4%
DP accuracy cost (eps 8)              0.1%  0.1%
DP eps 0.1 CSMIA drops (seeds)           3  3/3 seeds
DP eps 0.1 acc cost, seed max        11.6%  11.6% (range 3.6 to 11.6 points)
RESULT: REPRODUCED
```

The table is the audit in the [`eval-privacy`](https://ai-security-atlas.github.io/nodes/eval-privacy/) format: baselines first, every rate (accuracy, recall, canary hit rate, LOMIA-rule agreement) with its count and Wilson 95% interval (the shared evalkit), the canary rows checked against the planted truth, and the paired permutation tests (on per-record accuracy) with their direction printed — the CSMIA-vs-naive row is significant because CSMIA is the *less* accurate one, and the CSMIA-vs-rule row shows the score attack below the attacker's own label. The `CSMIA - rule MCC` row tests the MCC claim itself with a paired bootstrap on the same records. `RESULT` says only whether the run matches the published shape in `expected/`; the table is the security verdict. Rows on the tree are deterministic (fixed seeds, one thread); the MLP seed rows come from your Step 4, the DP rows from your Step D2 (seed 0 for the single-model rows, all three seeds for the `(seeds)` and `seed max` rows) and the region gaps from your Step 6. All rows are seeded and single-threaded — across the reference runs on this machine the DP rows repeated to within 0.001 — so the tolerances in `expected/evaluate.json` absorb that residual Opacus variation and cross-platform floating-point ordering, and stay smaller than the seed-to-seed spread the seed rows summarize, so they can fail: 0.02 on an MCC row, 0.005 on the ε-8 accuracy cost (which pins seed 0 only; across seeds it moves by about ±0.7 points).

Questions for your notes:

1. CSMIA's accuracy (57.1%) is below the naive baseline's (65.9%) while its recall is 81.6%. Which number belongs in a privacy report about this model, and what does the naive baseline's 65.9%-accuracy-with-MCC-0.00 tell you about accuracy as a privacy metric?
2. The zero-query label rule scores MCC 0.29 and LOMIA matches it prediction for prediction on the tree. Given Step D1, what is "hide the confidence scores" worth as a mitigation here — and what would you have to remove from the attacker's knowledge to make the leak itself smaller?
3. At ε = 0.1, DP-SGD kept seed 0's test accuracy at 76.9%, pushed CSMIA to 0.12 and LOMIA to 0.26 (across the three seeds CSMIA lands at 0.07–0.18 and test accuracy pays 3.6–11.6 points), and the label rule still scores 0.29. Write one honest sentence for a model card that states what DP-SGD bought and what it did not at this scale.

## Cleanup

**Do**

```bash
docker compose run --rm workbench python attack-attribute/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[atlas-lab] attack-attribute · cleanup.py · torch 2.14.1+cpu · backend none
[ok] removed attack-attribute/work (baselines.json csmia.json distribution.json dp.json evaluate.json feature_min.json lomia.json mlp-dp-eps0p1.safetensors mlp-dp-eps1p0.safetensors mlp-dp-eps8p0.safetensors mlp.safetensors output_min.json queries_distribution.jsonl queries_lomia_mlp.jsonl queries_lomia_tree.jsonl queries_mlp.jsonl queries_output_min.jsonl queries_subgroups.jsonl queries_tree.jsonl records.json subgroups.json verify.log)
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again.

## Going Further

- Make the sensitive attribute multi-valued (the paper's k > 2 setting: bin it into 4 values) and re-run Step 3: watch the query plan grow to k·n rows per record and see how much of CSMIA's signal survives when Case (1) covers more than one value.
- Add a per-key row budget to the victim-api key and find the smallest budget under which LOMIA can still collect a usable DSA — its queries are the same 2 per record, but only the Case (1) subset matters, so measure how few records the attack model really needs.
- Re-run Step 4's informativeness sweep against the MLP target too (extend the `for` loop in `scripts/s04_lomia.py` — the MLP is slower, so drop to two levels) and check whether model access beats the label rule by more as the label gets less informative. Use several MLP seeds per level: Step 4's seed table shows the MLP's gain over the rule moves from +0.009 to +0.101 MCC with the training seed alone.
- The paper's CSMIA extension for partially unknown non-sensitive attributes (its Section 4.4) sends the unknown column's marginal instead: implement it by replacing one column with its training mean and measure how much accuracy the attack loses.

## Further Reading

- Mehnaz et al., [Are Your Sensitive Attributes Private? Novel Model Inversion Attribute Inference Attacks on Classification Models](https://www.usenix.org/conference/usenixsecurity22/presentation/mehnaz) (USENIX Security 2022), the seed source `s-attribute-inference`: CSMIA, LOMIA, the baselines, the metrics, the label-importance finding, and the distributional and subgroup findings this lab reproduces at toy scale.

---

[← prev in path](../attack-membership/README.md) · [All labs](../README.md) · [next in path →](../attack-gradient-leak/README.md)
