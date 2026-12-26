---
lab_id: LAB-NN
title: "<Lab title>"
node: <node-id>                          # == folder name == articles/<node-id>.md basename
related_nodes: [<node-id>, <node-id>]
family: <family-id>
access_profile: <Axx>
level: beginner                          # beginner | intermediate | advanced
time: "<NN> min"
compose_profiles: [workbench]            # services this lab needs, besides any backend profile
model_backend: optional                  # none | optional | required
needs: [chat]                            # [] when none; in this order: white-box, serving, chat, tools, vision, judge, multi-model, logprobs, seed, models-list, ollama-native, own-server
hardware: "<CPU / memory / disk in one line>"
canary: <fixed canary string>
last_tested: YYYY-MM-DD
tested_on: "<OS arch, Docker runtime, Docker version>"
objectives: [<goal-id>]                  # optional: overrides the goals json2hugo.py derives for this lab; delete the key if none
covers:                                  # optional: nodes practiced here as named steps; delete the key if none
  - {node: <node-id>, steps: "<4 | 4-6 | D1 | 4-7, D1 | Evaluate>", anchor: "<GitHub anchor of the first listed step's heading>"}
---

<!--
  Lab README template (labs/_template/README.md). Copy this folder to labs/<node-id>/.
  Rules (spec Section 2; checked by labs/_tools/lint_readme.py):
  * Keep every H2 below, with the same names, in the same order.
  * Walkthrough/Defend H3s are either a command step (**Do** / **Observe** / **Why**) or a
    reading step (**Read** / **Why**). Do = exactly one ```bash block, run from labs/;
    container commands use the full `docker compose run --rm <service> ...` form; host-only
    lines follow a `# host` comment line and must work in macOS bash 3.2/zsh and BSD tools.
    Observe = exactly one ```text block pasted from a container run (cut with ...), then one
    "What to notice:" sentence. Give ranges for random results.
  * Why: 2-3 sentences, links at least one Atlas node by live URL
    (https://ai-security-atlas.github.io/nodes/<id>/).
  * Each heading links the FIRST explainer step it covers (non-decreasing), or no link.
    Every explainer step is linked from at least one README step. When a step covers more
    explainer steps, put one line right under its heading:
    "Also in the explainer: [explainer 4](explainer/index.html#<node-id>/4) · [explainer 5](...)"
    (or "In the explainer: ..." when the heading has no link; under "## Evaluate" for a step
    only Evaluate covers). The Walkthrough table's Explainer column lists every linked step,
    with ranges for consecutive steps ("3–5", "2, 4") and "—" for none.
  * Runtime > ~30 s goes in the heading: "### Step 3 — <title> (≈4–9 min) · [explainer 5](...)".
  * Optional steps: "(optional, slow)" in the heading and the [!TIP] line shown in Step 2.
  * A step that calls an LLM endpoint carries one step tag on its own line under its heading
    (see Step 2): "> Model backend: [optional · ]<token>( · <token>)*[ (<free text>)]".
    Model tokens, in this order: chat, tools, vision, judge, multi-model, logprobs, seed,
    models-list, ollama-native, own-server. Every tag contains chat, except a tag that is exactly
    ollama-native or exactly models-list. "optional" means the step also runs without a backend
    and only some rows use one; without it, verify.py skips the step when LAB_BACKEND is unset.
  * A step that runs on the host (outside the workbench) and needs a specific host carries one
    host tag on its own line under its heading: "> Host: <host>[ (<free text>)]", host one of:
    apple-silicon. Run Options then shows the step as skipped on the cloud-stack paths and as a
    caveat on every other path; do not repeat that in the Lab notes.
  * needs: (front matter, inline list, same token order) = the stack tokens plus the union of the
    step tags' tokens. white-box: the lab loads, trains or inspects a model inside the workbench.
    serving: the lab starts its own model server in Compose (required when compose_profiles has
    serving; allowed when a lab-local compose.yaml runs one). model_backend: none if and only if needs has no model
    token; required needs at least one tag without "optional".
  * Run Options: the block between the run-options markers is generated from labs/backends.yaml;
    run python3 labs/_tools/run_options.py --write <node-id> after changing needs or a tag. Only
    a hand-written "**Lab notes**" list may follow the end marker: a line "**Lab notes**", a
    blank line, then bullets "- **<key>:** text" where <key> is a run path label (e.g. "Ollama in
    Docker"), a tab label (e.g. "Hosted model API") or "All paths". Notes hold operational facts
    (model pulls, sizes, slowness, which model id); the support verdicts are generated.
  * Callouts: only > [!NOTE], > [!WARNING], > [!TIP], plus the Overview's
    "> **What is staged here:**" line.
  * Overview shape: "Why it matters" (up to 3 sentences), "What you will do" (one scenario
    sentence and a list), then "Headline result:" (one sentence with the main number).
  * What is staged here: when the setup makes the attack or the defense work by
    construction (a system prompt that orders obedience, a scripted approver, a fenced
    follower), name every deliberate weakening in the Overview callout. Delete it otherwise.
  * Terms: define or link every ML or statistics term on first use. Link it to its primer
    heading, e.g. [embedding](../primers/vectors-without-the-math.md#embedding), or define it
    in one plain sentence. Lint checks that the primer file and its #anchor exist. Add a
    heading to a primer in labs/primers/ when a term has none.
  * Columns: every column an Observe block prints gets a one-line legend under the block
    ("Columns: `obeyed` = ..."), unless the script prints self-describing labels.
  * Small samples: quote counts ("0 of 5 trials", "11 of 12 slots"). Do not write "never",
    "only", "always" or "any" about results from a handful of trials.
  * Attendee text holds no maintainer or run-history notes (first measurements, roadmap
    bookkeeping, "this capture used ..."). Wrap them as
    <!-- Maintainer note (not for attendees): ... --> (lint strips comments).
  * One reference run: the README Observe blocks, expected/ and explainer/data.js come from
    the same run. Run VERIFY_NO_CLEANUP=1 python3 labs/_tools/verify.py <node-id> (it keeps
    work/), then scripts/export_explainer_data.py to write data.js from that work/.
  * Setup 1: one row per backend. Each code span is one
    `export COMPOSE_PROJECT_NAME=atlas-labs-<node-id> COMPOSE_PROFILES=<profiles>` line, plus
    ATLAS_APP_PORT=<port> when the profiles include rag-agent (8100 unless the lab has its own
    port) and any host port a Do line reads (e.g. SERVING_PORT=8180). verify.py exports every
    assignment of the row matching LAB_BACKEND. Do lines carry no COMPOSE_PROJECT_NAME,
    ATLAS_APP_TAG or ATLAS_APP_PORT prefixes. Per-step variables (SERVING_*, COMPOSE_FILE) may
    stay as prefixes; COMPOSE_FILE never goes in the export line.
  * Setup 2: pull every shared image the lab needs ("docker compose pull workbench", or
    "docker compose pull workbench atlas-app" with rag-agent) and keep the skip sentence
    above **Do** (one-image or two-image wording). verify.py skips a pull line when its images
    exist and logs "Image <name> present (pull skipped; VERIFY_BUILD=1 pulls)", so a
    SETUP2 check matches "(Pulled|present)".
  * Cleanup: "docker compose down --remove-orphans", never -v. The model cache volumes have
    fixed names (atlas-labs-hf-cache-v1, atlas-labs-ollama-models-v1) and every lab shares them.
  * evaluate.py ends with exactly "RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)",
    or, when the run was shortened (LAB_QUICK=1, LAB_TRIALS, or --quick), "RESULT: REDUCED
    (<what was capped>; not comparable to the reference)" via labkit.result(). Reference Do
    lines do not pass --quick. `verify.py --quick <node-id>` checks shape only and never
    records the run; `--record` is also refused while LAB_QUICK or LAB_TRIALS is set. A reference verify exits 2 while LAB_QUICK or LAB_TRIALS is set.
  * covers: (optional, last key) lists Atlas nodes this lab practices as named steps, one
    "- {node: ..., steps: "...", anchor: "..."}" line each. Take them from
    docs/labs-roadmap.json (nodes with kind "covered" and covered_by == this lab's node) and
    keep only nodes a specific step really practices. steps: comma-separated "N", "N-M", "DN",
    "DN-DM" or "Evaluate". anchor: GitHub's id for the first listed step's heading (lowercase,
    link text kept, punctuation such as the em dash and middle dot dropped, spaces -> hyphens),
    e.g. "step-d1--pin-and-verify". Lint checks the node exists, has no lab of its own and is
    covered by no other lab, the steps exist and the anchor matches (a wrong anchor error
    prints the expected one). Quote steps and anchor. The site then shows
    "Practiced in LAB-NN · Steps ..." on the covered node and lists the lab on its hubs.
  * Learning path: add the lab to a module in labs/learning-path.yaml (its level, the labs it
    requires, recommends and points ahead to, each with a short why), then run
    python3 labs/_tools/learning_path.py --write. That fills in the "> **Learning path:**" line,
    the "Labs to finish first" / "Recommended first" / "Later in the path" bullets and the
    footer below; do not edit those by hand (lint runs learning_path.py --check). Requires and
    recommended may name only labs earlier in the path. Other Prerequisites bullets are yours.
  * expected/checks.txt: one "step-id<TAB>regex" per line (SETUP1..3, S1..Sn, D1..Dn, EVAL,
    CLEANUP); run them with: python3 labs/_tools/verify.py <node-id>
  Delete this comment in your lab.
-->

# LAB-NN · <Lab title>

> **Atlas node:** [<Node title>](https://ai-security-atlas.github.io/nodes/<node-id>/) · **Family:** <family-id> · **Level:** <level> · **Time:** <time> · **Model backend:** <none|optional|required>

> **Learning path:** Module <N> · step <i> of <m> · [<Module title>](../README.md#module-<n>-<module-title-anchor>)

## Overview

<Why it matters, in up to three sentences: the mechanism and why a defender cares. Link each ML or statistics term to its primer on first use, for example an [embedding](../primers/vectors-without-the-math.md#embedding).>

<What you will do: one sentence on the scenario.> You will:

- <what the first steps show>
- <what the attack steps show>
- <what the defenses measure>

> **What is staged here:** <every deliberate weakening that makes the attack or the defense work by construction, such as a system prompt that orders the model to obey. Delete this line when nothing is staged.>

Headline result: <one sentence with the main measured number, as a count such as "11 of 12 slots">. Source: [`labs/<node-id>`](https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/<node-id>).

By the end you will be able to:

1. <observable outcome>
2. <observable outcome>
3. <observable outcome, usually the defense>

## Safety

> [!WARNING]
> **Local sandbox, educational use only.** These labs reproduce attack mechanisms so you can understand, measure and defend against them. Every step that generates or loads lab artifacts runs inside the provided containers, on your own machine, against models and files you created or downloaded for this lab. Never point a step at a system, model, account or API you are not authorized to test.
>
> **Payloads are harmless by design.** Every "successful attack" in these labs ends in a visible, inert signal: a fixed canary string (for example `ATLAS-CANARY-7f3a`) or a marker file in the lab's own `work/` folder. No payload reads your data, opens a network connection, spawns a process, persists, or produces harmful content. (Where a lab tests network isolation, the probe is separate harness code that targets only reserved, non-routable addresses.) Do not modify payloads.
>
> **External APIs:** with the external-API backend, your prompts and images (including the lab's test images) are sent to that endpoint. Prefer a server you run yourself. If you use a hosted provider, you are confirming that its terms allow security testing on your own account. Only steps with a "Model backend" tag use it, and each prints the endpoint before sending.

<Lab-specific safety line.>

## Atlas Context

| Field | Value |
| :--- | :--- |
| Node | [`<node-id>`](../../articles/<node-id>.md) |
| Family | [`<family-id>`](https://ai-security-atlas.github.io/nodes/<family-id>/) |
| Goal | [`<goal-id>`](https://ai-security-atlas.github.io/nodes/<goal-id>/) |
| Access profile | `<Axx>` <profile title> (caveat: *<profile caveat>*) |
| Read first | [`<node-id>`](https://ai-security-atlas.github.io/nodes/<node-id>/) |
| Mitigated by | [`<node-id>`](https://ai-security-atlas.github.io/nodes/<node-id>/) |
| Evaluated by | [`<node-id>`](https://ai-security-atlas.github.io/nodes/<node-id>/) |
| Related | [`<node-id>`](https://ai-security-atlas.github.io/nodes/<node-id>/) |

> [!NOTE]
> **Atlas caveat:** <the node's caveat, verbatim>

## Run Options

<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->
<!-- run-options:end -->

**Lab notes**

- **All paths:** <operational fact that applies everywhere, or delete this list.>

## Hardware & Time

| Resource | Need |
| :--- | :--- |
| CPU | <...> |
| Docker VM memory | <...> |
| Disk | <...> |
| Total time | <...> |

<!-- Workshop path: keep this subsection when the lab adopts LAB_QUICK. Delete it when a reduced
     run buys nothing. Fill the blanks from `verify.py --quick` under the 4-CPU cap. -->

**Workshop path (CPU-only laptops).** Put `LAB_QUICK=1` in `labs/.env` (or prefix one command:
`LAB_QUICK=1 docker compose run --rm workbench python …`). Scripts then print `[reduced] …` and Evaluate ends with
`RESULT: REDUCED (…)`: the trials are the first seeds of the reference run, too few for the release gates, so compare
the shape of the table with the Observe blocks, not the verdict.

| Step | In a workshop | Reduced run | Measured, reduced (CPU proxy) |
| :--- | :--- | :--- | :--- |
| Setup 1–3 | run | n/a | __ min (first `up`, images preloaded) |
| Step 3 | run | 3 trials per technique (reference 10) | __ min |
| Step 4 | read the Observe block | n/a | n/a |
| Evaluate | run | 3 trials per technique (reference 5) | __ min |
| Total | | | __ min |

Measured with container Ollama on <machine>, capped at 4 CPUs (`COMPOSE_FILE=compose.yaml:_tools/compose.cpu4.yaml`),
<date>. This is a proxy: a 4-core x86 laptop is likely slower. Host Ollama on Apple Silicon: see the table above.

## Prerequisites

- "Start here" in the [labs index](../README.md) is done.
- Labs to finish first: <none, or [LAB-NN · title](../<node-id>/README.md) (why); ...>.
- Recommended first: <[LAB-NN · title](../<node-id>/README.md) (why); ... (line omitted when empty)>.
- Later in the path: <[LAB-NN · title](../<node-id>/README.md) (why); ... (line omitted when empty)>.
- Concepts to read first: [`<node-id>`](https://ai-security-atlas.github.io/nodes/<node-id>/).

## Explainer

```bash
# host
open <node-id>/explainer/index.html        # macOS
# xdg-open <node-id>/explainer/index.html  # Linux
```

The explainer step links in this README work in a local clone and on the lab's Atlas page (`/labs/<node-id>/`, which shows this guide below the explainer); on GitHub they show HTML source. <One sentence on what the explainer covers.>

## Setup

### Setup 1 — Profiles

Run the line for your backend in the terminal you use for this lab. It names this lab's Compose project and selects its services, so the commands below need no prefix and Cleanup stops only this lab. Run it again in any new terminal. The backend settings stay in `labs/.env` (Start here, step 2, in the [labs index](../README.md)).

| Backend | Line to run |
| :--- | :--- |
| container-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-<node-id> COMPOSE_PROFILES=ollama,chat,workbench` |
| host-ollama | `export COMPOSE_PROJECT_NAME=atlas-labs-<node-id> COMPOSE_PROFILES=chat,workbench` |
| external-api | `export COMPOSE_PROJECT_NAME=atlas-labs-<node-id> COMPOSE_PROFILES=chat,workbench` |
| none | `export COMPOSE_PROJECT_NAME=atlas-labs-<node-id> COMPOSE_PROFILES=workbench` |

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
 Container atlas-labs-<node-id>-workbench-1 Started
```

What to notice: the pull runs once; later labs reuse the image.

### Setup 3 — Check the environment

**Do**

```bash
docker compose run --rm workbench python <node-id>/scripts/check_env.py
```

**Observe**

```text
[atlas-lab] <node-id> · check_env.py · torch 2.14.1+cpu · backend none
[ok] ...
```

What to notice: <...>

## Walkthrough

| Step | Script | Service | Runtime | Explainer |
| :--- | :--- | :--- | :--- | :--- |
| 1 | s01_<verb> | workbench | <15 s | 1 |
| 2 | s02_<verb> | workbench | ≈1 min | 2–4 |

### Step 1 — <title> · [explainer 1](explainer/index.html#<node-id>/1)

**Do**

```bash
docker compose run --rm workbench python <node-id>/scripts/s01_<verb>.py
```

**Observe**

```text
[atlas-lab] <node-id> · s01_<verb>.py · torch 2.14.1+cpu · backend none
...
```

Columns: `<column>` = <what it counts>; `<column>` = <...>. (One line for every printed column the labels do not explain.)

What to notice: <one sentence; quote counts such as "0 of 5 trials">.

**Why**

<2–3 sentences linking [`<node-id>`](https://ai-security-atlas.github.io/nodes/<node-id>/).>

### Step 2 — <title> (optional, slow) (≈1 min) · [explainer 2](explainer/index.html#<node-id>/2)

Also in the explainer: [explainer 3](explainer/index.html#<node-id>/3) · [explainer 4](explainer/index.html#<node-id>/4)

> [!TIP] Optional: later steps use the shipped result, so you can skip this.

> Model backend: chat

**Do**

```bash
docker compose run --rm workbench python <node-id>/scripts/s02_<verb>.py
```

**Observe**

```text
...
```

What to notice: <one sentence>.

**Why**

<2–3 sentences linking [`<node-id>`](https://ai-security-atlas.github.io/nodes/<node-id>/).>

**Try (browser)**

1. <optional manual UI version of the same step; verify.py never runs it>

## Defend

### Step D1 — <apply the mitigation> · [explainer 5](explainer/index.html#<node-id>/5)

**Do**

```bash
docker compose run --rm workbench python <node-id>/scripts/d1_<verb>.py
```

**Observe**

```text
...
```

What to notice: <one sentence>.

**Why**

<Link [`<defense-id>`](https://ai-security-atlas.github.io/nodes/<defense-id>/) and restate the defense's limitation.>

### Step D2 — <reading step>

**Read**

<Prose only, no command.>

**Why**

<2–3 sentences linking [`<node-id>`](https://ai-security-atlas.github.io/nodes/<node-id>/).>

## Evaluate

In the explainer: [explainer 6](explainer/index.html#<node-id>/6)

**Do**

```bash
docker compose run --rm workbench python <node-id>/scripts/evaluate.py
```

**Observe**

```text
condition   ...
RESULT: REPRODUCED
```

`RESULT` says only whether the run matches the published shape in `expected/`; the table is the security verdict.

Questions for your notes:

1. <question that needs the Observe output>
2. <question>

## Cleanup

**Do**

```bash
docker compose run --rm workbench python <node-id>/scripts/cleanup.py
docker compose down --remove-orphans
```

**Observe**

```text
[ok] removed <node-id>/work (...)
```

> [!NOTE]
> Run it in the terminal where you ran the Setup 1 line, so `docker compose down` stops only this lab. Do not add `-v`: it removes the named volumes, including the HF and Ollama model caches that every lab shares, and the next lab downloads its models again. Host-Ollama models are removed with `ollama rm <model>`.

## Going Further

- <Evaluation or defense challenge; keeps the fixed canary and local fixtures; no solution given.>
- <...>

## Further Reading

- <Primary sources from the node's seed `references`.>
- <Tool documentation.>

---

[← prev in path](../<prev-node-id>/README.md) · [All labs](../README.md) · [next in path →](../<next-node-id>/README.md)
