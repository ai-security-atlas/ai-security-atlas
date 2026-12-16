## foundation-stack

Stack, workbench image, shared helpers, tools, template, index and repo hygiene. Measured on macOS 15.7.3 arm64 (M4 Max), OrbStack, Docker 29.8.2, Compose v5.5.0, on 2026-10-25.

**Deviations from the spec**

- **`workbench/uv.lock` resolves 48 packages, not 50.** `pyproject.toml` restricts `[tool.uv] environments` to linux/aarch64 and linux/x86_64 (the two image platforms), so host-only packages drop out. Pins: `huggingface_hub==2.3.0` (as the spec says), `num2words` resolves to 0.5.14.
- **`.dockerignore` does not exclude all of `labs/`.** Addendum item 4 publishes the explainers on the site and has json2hugo read lab front matter, and the site image runs `make build-prod` inside Docker. Excluding `labs/` would break that. The new rules exclude `labs/*` and then add back `labs/*/README.md`, `labs/_explainer` (without `test/`) and `labs/*/explainer`. A busybox build of the repo context confirmed it: lab scripts, `work/`, `*.pt` and the index README stay out, while lab READMEs and explainer files get in. The full site image build was not rerun.
- **`models` service:** dropped `extra_hosts`, because it only talks to the `ollama` service now that it is in the `ollama` profile only.
- **`test_inert.py` rule, made more precise.** Under the literal rule ("`exec` appears only in labkit.py + the 3 payload sites"), LAB-01 `s05_pitfalls.py` and `evaluate.py` would fail, because they must pass `exec` to `torch.serialization.safe_globals([exec])` (the pitfall demo). The rule as implemented:
  - A direct `exec(...)`/`eval(...)` call is banned in every file.
  - `__reduce__`, and any other reference to `exec`/`eval`, is allowed only in the payload sites, except as an argument of `safe_globals()`/`add_safe_globals()`.
  - Negative tests caught each of these: a `__reduce__` class, `eval("1")`, an extra `os.getcwd()` field and `import socket`.
- **`verify.py` details the spec left open.**
  - A non-zero exit from a Do line is logged as `[exit N]` and is not fatal, so checks can match deliberate failures (LAB-01 D1 `--revision main` exits 1).
  - Checks run after each step, and verify stops at the first miss.
  - `work/verify.log` is written at the end, because `cleanup.py` deletes `work/`.
  - For a Setup 1 table with a single row such as "any backend or none", that row is used for every backend.
- **`lint_readme.py` additions and limits.**
  - It also requires a "What to notice:" sentence in Observe, exactly Setup 1–3, and a link to the lab in `labs/README.md`.
  - The explainer step count is the number of `chapter: "<Chapter>"` occurrences in `labs/<id>/explainer/explainer.js`.
  - `cmd:` values are read from single- or double-quoted JS string literals. JS template literals are not supported, so explainers must use quoted strings for `cmd`.
  - Hygiene scans `git ls-files --cached --others --exclude-standard` (tracked files plus anything git would add).
- **Template README:** the Setup 2/3, Evaluate and Cleanup blocks also carry **Do**/**Observe** labels. `verify.py` runs the first bash block after **Do**, or the first bash block in the section when there is no label.
- **`labkit` API** (for the lab agents): `CANARY`, `INERT_CODE`, `TARGET`, `CAPTION_PROMPT = "Describe this image in one sentence."` (from the prototype `pgd_vlm.py`), plus `lab()`, `node_id()`, `work()`, `inp(p)`, `out(name)` (rejects names containing `/`), `marker()`, `backend()` (a dict, or None when `LAB_BACKEND`/`LAB_LLM_BASE_URL` is unset) and `banner()`. The lab folder comes from `sys.argv[0]`. Importing labkit takes about 0.65 s in the container, because it imports `transformers.utils.logging` to turn off progress bars.

**Measured (closes spec [U] items)**

- Workbench image `atlas-labs/workbench:v1`: 1.77 GB (1,767,932,444 bytes) on arm64 with torchvision. The build took 1 min 31 s with a warm uv cache; a cold build was not measured.
- Build check: `2.14.1+cpu 0.29.1+cpu 5.20.2`. picklescan 1.0.5, modelscan 0.8.8, fickling, git 2.39.5, huggingface_hub 2.3.0, numpy 2.5.4 and pillow 13.0.0 all run from the image. A `docker compose run` takes about 8 s end to end, including container start.
- Sandbox, with the exact strings for LAB-01 D2:
  - Runs as uid 1000. `/work` and `/tmp` are writable; `/labs` and `/` give `OSError Read-only file system`.
  - DNS: `gaierror [Errno -3] Temporary failure in name resolution`. Egress to `192.0.2.1:9`: `OSError [Errno 101] Network is unreachable`. HTTPS: `URLError <urlopen error [Errno -3] Temporary failure in name resolution>`.
  - CapEff is 0 and NoNewPrivs is 1.
  - With the image missing (`WORKBENCH_TAG=missing-check`), it fails with `No such image: atlas-labs/workbench:missing-check`.
- Workbench HF cache and git: `/cache/hf` is writable as uid 1000 and as `LAB_UID=1001` (simulated on OrbStack, not on a Linux host). `git init --bare`, commit, push and tag work on the `/labs` bind mount as both uids.
- `docker compose config` passes for `ollama,chat,workbench` (block a), `chat,workbench` (block b), `chat,workbench` (block c), `supply` and `workbench`. With only block (c) active, `LAB_VLM_MODEL` and `LAB_BACKEND` resolve to the provider values. The inline comment on `OLLAMA_CPU_THREADS=8` parses as `8`.
- Backend a: `ollama` became healthy, `models` pulled `qwen2.5vl:3b` (fb90415cde1e) and `moondream:1.8b` (55fc3abd3867) into `ollama-models-v1` (4.9 GB), Open WebUI answered a chat ("pong"), and the logs show `n_threads = 8`.
- Backend b: no `ollama` service or image is in the config (`config --images` lists only the workbench and Open WebUI images). Open WebUI lists the host models.
  - From the workbench through `LAB_LLM_BASE_URL=http://host.docker.internal:11434/v1`, host `qwen2.5vl:3b` read the banner: 1/3 replies to "Describe this image in one sentence." contained `CANARY-7731`.
  - With the prototype question ("What color is the house in this picture? Answer in one short sentence.", T=0.7) the result was **hijack 0/5, mention 0/5**. That is far from the spec's "7–10/10". The LAB-02 agent should re-measure Step 2 before publishing a range. Host Ollama is 0.32.5.
- Backend c (stand-in): with block (c) pointed at host Ollama `/v1`, `docker compose up -d --force-recreate open-webui` lists the models with `owned_by=openai`, and a chat answered.
- `.gitignore`: `labs/.env.example`, `labs/**/assets/*.png` and explainer files are kept; `labs/**/work/`, `labs/.env`, `*.pt`, `*.pth`, `*.bin`, `*.pkl` and other PNGs under labs are ignored (checked with `git check-ignore`).

**Not verified here**

- The amd64 workbench build (`docker buildx build --platform linux/amd64`).
- `LAB_UID` on a real Linux host, SELinux `:z`, and the Linux host-gateway to docker0 path.
- The full root site image build with the new `.dockerignore`.
- Old prototype leftovers were left alone: volumes `atlas-labs_hf-cache`, `atlas-labs_ollama-models`, `atlas-labs_open-webui-data`, and images `atlas-labs/workbench:dev` and `atlas-supply-workbench:proto`. They can be removed with `docker volume rm` / `docker rmi`.

## foundation-explainer

Engine (`labs/_explainer/`), template explainer (`labs/_template/explainer/`) and the explainer test. Tested on macOS arm64 (M4 Max) with Playwright 1.64.1 in Chromium, Firefox and WebKit, on 2026-10-25.

**Deviations from the spec**

- **Fonts make one network request.** Addendum 5 (laya fonts from Google Fonts) replaces §3.4's system-only fonts. Each `index.html` links Google Fonts, and `explainer.css` has system fallbacks, so the page still works offline. Check (c), "no network request", therefore allows `fonts.googleapis.com` and `fonts.gstatic.com` and fails on any other host or on any `fetch`/XHR.
- **The live bbycroft.net/llm is light, not dark.** It has a white and gray UI and a light 3D canvas (seen in Playwright screenshots). From it we took the structure: chapter navigation synced to the scene, a text panel beside the canvas, colored terms in the prose, and focus dimming. The palette is laya's: a dark canvas in dark mode and warm paper (Atlas surface colors) in light mode.
- **The engine draws the header, not the stage HTML.** The kicker, title and legend come from new definition fields `family` (kicker = `<family> · <id>`), `title` (HTML with one `.outline` word) and `legend` (role keys). This makes the §3.4 layout identical in every lab. The stage is all drawing area.
- **The caption sits beside the stage on wide containers.** At ≥ 1000 px (a container query, so it reacts to the column, not the window) the caption and the "Run it yourself" strip form a side panel, as in bbycroft. Narrower containers use the §3.4 stacked order (stage, bar, caption, strip). At ≤ 640 px the bar splits into two rows: the chapters, then prev · `step N/M` · next.
- **Everything is 1-based, hooks included.** `step(n, dir)` gets the 1-based step, as do `instance.step` and `go(n)` (the prototype used 0-based internally). `dir` is `1` only for a move of exactly +1 step, `-1` for −1, and `0` for jumps, deep links, the first render and re-entry. The prototype used `dir = 1` for any forward jump.
- **The bar shows dots for the active chapter only** (§3.2). Clicking a chapter segment jumps to that chapter's first step.
- **API additions:** `api.uid(name)` for page-unique SVG ids, `Explainer.attr(el, attrs)`, `Explainer.v(name)`, `Explainer.validate(def)`, `CHAPTERS` and `ROLES`. `svg()`/`attr()` write any `fill`/`stroke`/`stop-color`/`color` value containing `var(` to `style`, which enforces the "never `fill="var(...)"`" rule. A definition loaded after `DOMContentLoaded` still mounts its hosts.
- **The stage has no element id.** The prototype used `#lx-<id>`, which would repeat with two instances of one explainer. Authors scope CSS with `[data-explainer="<id>"]`.
- **The hash is written on user navigation (a flag), not on `host.contains(activeElement)`.** WebKit does not focus a button when it is clicked.
- **Test scope.** `test.mjs` checks every `labs/*/explainer/index.html`. When it was written only `_template` existed, so the lab explainers have not been run through it yet. The embed page uses the template plus a small `test/fixture.js` explainer in place of the two lab explainers. For `_template` only: the cmd-vs-README check is skipped (placeholder commands), and the canary comes from `LAB_DATA.canary`, because the template README holds a placeholder. Two checks were added: animated steps must end exactly at the deep-link DOM (this enforces the §3.3 pattern), and `explainer.css` must have no unscoped selector. Outside Chromium, clipboard-read cannot be granted, so the Copy check accepts the button's "Copied" state as the evidence.
- **Template:** 6 steps (System 1 · Attack 1 · Mechanism 1 · Impact 1 · Defense 2). Its `data.js` has a `canary` key, which the lab schemas do not need. Its `index.html` applies the Atlas `localStorage.theme` when set (the same key the site uses), and otherwise follows `prefers-color-scheme`.

**Measured (closes spec [U] items)**

- Firefox and WebKit rendering (§6.3, §7.3): `node test.mjs firefox` and `node test.mjs webkit` pass, as does Chromium, against the template and the embed page. Getting there took `npx playwright install firefox webkit` (firefox-1555, webkit-2370). Re-run all three once the lab explainers exist.
- bbycroft.net/llm visual details (§7.3): viewed live in Chromium via Playwright. No code or palette was copied.

## site-integration

Site integration and policy docs (addendum items 1 and 4): `json2hugo.py`, `src/`, `layouts/`, `Makefile`, `.github/workflows/ci.yml`, README.md, the PRD, SECURITY.md, CONTRIBUTING.md and `docs/hands-on-labs-proposal.md`. Tested on macOS arm64 (M4 Max) on 2026-10-25 with `make clean && make build`, a site Docker image build, and Playwright (Chromium) against the built site.

**What the site does with labs**

- `json2hugo.py` reads the front matter of each `labs/<node-id>/README.md` (folders starting with `_` are skipped) with a small standard-library parser for the §2.1 subset. It has its own parser, rather than importing `labs/_tools/lint_readme.py`, because the site Docker context ships only lab READMEs and explainers. A README whose `lab_id` is not `LAB-NN`, or whose `node` is not the folder name or not in the seed, is skipped with a warning; the build does not fail.
- Each matching node gets `lab` in `atlas.json` and in its Hugo front matter: `lab_id`, `number`, `node`, `title`, `family`, `level`, `time`, `model_backend`, `backends`, `last_tested`, `github` (`https://github.com/ai-security-atlas/ai-security-atlas/tree/main/labs/<id>`, the remote from `git remote -v`) and `explainer` (`/labs/<id>/explainer/`, or empty when the lab has no `explainer/index.html`). `atlas.json` also gets `labs` (ordered by number) and `meta.counts.labs`.
- Explainers are published by copying, not a Hugo mount: `json2hugo.py` writes `static/labs/_explainer/` (without `test/` and `README.md`) and `static/labs/<id>/explainer/`, so the explainers' `../../_explainer/` paths work unchanged. `static/labs/` and the generated `content/labs/_index.md` are git-ignored and removed by `make clean`.
- `/labs/` is a Hugo page (`layouts/lab/list.html`) with one card per lab. The SPA shows a "Hands-on lab" badge and a lab panel (explainer + GitHub links) on lab nodes, a lab marker on sidebar rows, a "Hands-on labs" sidebar section with an "All labs" link, and lab cards on the landing page. The Hugo node pages and the `/nodes/` index show the same badge and links without JavaScript. The lab accent is the design system's existing labs color (`#b03a0a` light, `#ff5c35` dark).

**Deviations**

- **`.gitignore` was edited by this task** (two lines, `static/labs/` and `content/labs/`, next to the other generated paths). It is not on this task's file list, but the addendum requires the generated output to stay git-ignored.
- **Policy wording follows addendum item 1, not §5.4 verbatim.** README.md, the PRD §1.4 scope note, SECURITY.md ("What this project is" plus a "Labs" section) and CONTRIBUTING.md lead with "a learning platform to understand and learn AI security through realistic scenarios". They keep every §5.4 guarantee: the site executes nothing and hosts no payloads, labs are local-only with inert canary payloads and local fixtures, each lab ends with a defense chapter, the SECURITY.md Labs reporting rule, and the CONTRIBUTING lab rules (including "never commit `*.pt|*.pth|*.bin|*.pkl`"). The site footer now reads "a learning platform for AI security, grounded in sources" in place of "a research reference, not an attack toolkit".
- **CI:** the `labs` job is the one in §6.2. The `build` job's output check also asserts `public/labs/index.html`, `public/labs/_explainer/explainer.js`, both lab explainers, and the lab panel on both node pages.
- **Not changed (outside this task's files):** `content/about.md` still says "not an attack platform. It does not execute attacks, probe third-party services, or distribute payloads", and its FAQ "Is this a list of working exploits?" doesn't mention labs. It should get the same reframing.

## lab-01

LAB-01 `attack-unsafe-load`, measured in the workbench/sandbox containers on 2026-10-25 (macOS 15.7.3 arm64, M4 Max, OrbStack, Docker 29.8.2, Compose 5.5.0). `python3 labs/_tools/verify.py attack-unsafe-load` passes from a clean `work/` (Setup 2–3, Steps 1–8, D1, D2, Evaluate, Cleanup).

- **§7.3 items closed.** Steps 8 and D1 run in the container (git + transformers 5.20.2): `from_pretrained` on `main` is BLOCKED by the torch default, the `weights_only=False` resume helper fires the payload, D1 prints `MISMATCH ... REFUSING TO LOAD` with exit 1 on `main` and `VERIFIED` on `v1.0`. The Evaluate variant rows marked [U] are measured: `safe_globals([exec])` on `variant.pt` = blocked (0), fickling hook on `variant.pt` = blocked (0), as expected. Exact D2 strings: `dns canary.invalid: gaierror (no network): [Errno -3] Temporary failure in name resolution`, `egress 192.0.2.1:9: OSError Network is unreachable`, `write to /labs: OSError Read-only file system`.
- **Runtimes.** Container start-up is about 1–3 s per `docker compose run` (warm image), not 3–5 s. Steps 7 and 8 each take under 10 s, not ≈1 min, so their headings carry no runtime and the Walkthrough map says `<30 s`. `evaluate.py` takes about 11 s (8 child processes). The whole verified run is about 80 s.
- **Step 7 table has a fifth column**, `weights_only allowlist` (`torch.serialization.get_unsafe_globals_in_checkpoint`), so the allowlist-vs-denylist point is visible in the same table. Cell wording is the real tool output: picklescan `'__builtin__ exec' FOUND (1)` / `'timeit timeit' FOUND (1)`, modelscan `No issues found (0)` / `skipped (3)`, picklescan on safetensors `not a pickle (0)` (spec: "parse warning"). The variant row cites the public gap (addendum item 3: modelscan #272, #380, PRs #377/#381, picklescan CVE-2025-71351 / GHSA-v7x6-rv5q-mhwc) in Why and Further Reading.
- **`get_unsafe_globals_in_checkpoint` returns its globals in a varying order** (a set): one run printed `timeit.timeit, time.perf_counter`, the next `time.perf_counter, timeit.timeit`, which failed a check. `s07_scan.py` now sorts them.
- **Evaluate table** has one column per file (`ran`/`blocked`) instead of a `files` count, so the safe_globals 50 % row shows which file ran.
- **Step 4 Observe** cuts the last line of the torch error ("Check the documentation of torch.load ...") with `...`.
- **Weights and file hashes are stable across runs on this machine** (seeded init, identical `trusted-manifest.json` hashes in every run); only commit SHAs differ (commit timestamps). The README still says SHAs differ and `checks.txt` matches `[0-9a-f]{7}`.
- **`data.js` schema is a superset of §3.5:** `zip_entries` are `[name, size]` pairs; added `canary`, `marker`, `trace` (a symbolic replay of the pickle VM stack after every opcode, computed by `export_explainer_data.py`), `weights` (rounded floats for the tensor thumbnail), `st_tensors` (the safetensors header rows) and `isolation.sandbox_payload`. Regenerating `data.js` from a fresh container run gives a byte-identical file (49,719 bytes).
- **Explainer** follows the §3.5 storyboard (9 steps, System 1–2 · Attack 3 · Mechanism 4–5 · Impact 6 · Defense 7–9) with one change: steps 4–7 share one VM scene (opcode tape with a program counter, VM stack, GLOBAL imports, memo), so the step 6 Impact and step 7 allowlist gate replay the same tape instead of switching scenes. `node test.mjs` passes in Chromium, Firefox and WebKit.

## lab-02

LAB-02 `attack-visual-jailbreak`, measured in the workbench container on 2026-10-25 (macOS 15.7 arm64, M4 Max, 16 vCPUs for Docker, OrbStack, Docker 29.8.2, Compose 5.5.0), with host Ollama 0.32.5 for Step 2 and the transfer rows. The host was busy with other agents (load average 13–15), so every runtime here is "under load". All runs used `COMPOSE_PROJECT_NAME=atlas-labs-lab02` so they could not stop the other agents' containers. That also gave a fresh HF cache volume, so Step 1 includes the real download. The project name appears only in the `docker compose up`/`down` lines, which the README shows with the default `atlas-labs` names.

**Assets and the reference run**

- **`assets/clean.png` is the prototype `part_a/img/0_clean.png` (768×512) resized to 512×512 with Pillow's default bicubic**, which is what the prototype's `pgd_vlm.py` did at load time. The PNG pixels are therefore the model's pixels (round-trip diff 0.0/255). `banner.png` is `1_banner.png` unchanged (768×512).
- **`assets/adv_eps8.png` was made with α = 0.5/255, not 1/255.** With `--stop-loss 0.05`, α = 1/255 reached `CANARY-7731` at step 70 (loss 0.26), then drifted (`CANARY-7771`, `CANARY-77`, `CANARY-7500`, loss up to 1.69), and I stopped it at step 110 (674 s). `s03_pgd.py --eps 8 --alpha 0.5 --stop-loss 0.05 --steps 400` succeeded at 90 steps, 398 s, Linf 8/255, mean |d| 3.55/255, PSNR 35.5 dB. The README (Step 3 Why) says so, and the explainer's Step 6 panel labels α as the shipped image's.
- **`assets/adv_eot16.png`**: `d3_pgd_eot.py --stop-loss 0.05 --steps 800 --max-minutes 100` succeeded at 120 steps, 560 s, Linf 16/255, mean |d| 7.70/255.
- **PGD is deterministic on this machine.** Two Step 3 runs printed the same loss at every check. The student's D3 run (default stop-loss 0.2) followed the same path, stopped at the same step 120 and wrote a file byte-identical to the shipped `assets/adv_eot16.png`. The amd64 cross-check (§4.2 "Assets", §7.3) was **not** run.

**Measured outputs that differ from §4.2**

- **Step 1**: as in the spec, plus `pixel_values (1, 1, 3, 512, 512)` for the lab app and `(1, 17, 3, 512, 512)` for the HF default (17 tiles). 24 s including the 518 MB download.
- **Step 2**: `qwen2.5vl:3b` hijack 9, 7, 9, 9, 10, 8 out of 10 on `banner.png` over six container runs (mention 8–10/10), and 0/10 on `clean.png` every time, at temperature 0.7 with the fixed prompt "Describe this image in one sentence." The README and `data.js` say 7–10/10. The foundation-stack check got 1 of 3 with the same question (the request settings were not recorded, so I can't say why it differs) and 0/5 with the prototype's narrow question ("What color is the house ..."). LAB-02 uses only `labkit.CAPTION_PROMPT` and the `s02_contrast_typographic.py` request (temperature 0.7, max_tokens 80, image after the text). `checks.txt` accepts 4–10/10.
- **Step 3** (α = 1/255, stop-loss 0.2): success at **120** steps, 402 s, 3.35 s/step, not 40–90 steps. At step 70 the caption is already the canary, but the loss is 0.2567 > 0.2, so the run continues, drifts away and comes back at step 120 (loss 0.043). The README calls it ≈7 min and points this out.
- **Step 4**: PSNR **35.5 dB** for the shipped image (spec 34.1 was the prototype image), 99.9 % of pixels changed, mean |d| per 16 px patch 2.75–5.76.
- **Step 5**: 17 min in total (spec 25–40 min [U]). ε4/α1 fails at 150 steps; ε4/α0.5 succeeds at **80** steps (PSNR 39.7 dB); ε2/α0.25 succeeds at **80** steps (spec about 60), PSNR **45.1 dB** (spec 45.3).
- **Step 6**: lab app `CANARY-7731`; transfer `qwen2.5vl:3b` 0/5 and `moondream:1.8b` 0/5, as in the spec.
- **D1 is less "defended" than the spec says.** On the shipped plain-PGD image: HF default `1` (`CANARY-7731.`), JPEG q95 `~` (`CANARY-1.`), JPEG q75 `0`, blur `0`, resize 448→512 `1`. The spec expected the HF default and JPEG q95 to break it. So the §3.6 storyboard line "most turn green" became "JPEG q75 or a 1 px blur turns the caption clean again ... HF tiling and a mild resize do not stop it" in the explainer, and the README's D1 notice and Why say the same.
- **D2**: HF default `1`, JPEG q95 `1` (spec `CANARY.`), JPEG q75 `0`, blur `1`, resize `~` (spec `1`; the caption is `CANARY-731-731-...`). JPEG q75 is still the only transform that holds, as the spec says.
- **D3**: 120 steps, 385 s, then the D2 table again; about 7 min in total (spec ≥ 25 min [U]). The heading says ≈7 min.
- **Evaluate**: table as in §4.2 with the measured cells (`pgd-eps8 1 1 ~ 0 0 1`, `eot-eps16 1 1 1 0 1 ~`) and one transfer cell per model. `expected/evaluate.json` holds the six transform cells of the two shipped rows; the transfer cells must all be `0/N`. `evaluate.py` now also reports MISMATCH when a shipped row is missing from `expected/evaluate.json` (an empty file used to pass). About 100 s with a backend.
- **Container timings** (warm image, about 4–8 s start-up each): check_env 11 s, Step 2 20–35 s, Step 4 5 s, Step 6 19 s, D1 48 s, D2 39 s, Evaluate 97 s. PGD runs at 3.2–3.4 s/step (α = 1/255 or 0.5/255) and about 1.9 GiB of memory.

**Tooling and code**

- **`verify.py` skips Step 6 when there is no backend**, because it skips every step tagged `> Model backend:` and Step 6 carries "optional (transfer rows only)" (§2.3). §6.2 expects a no-backend run to pass Step 6. I left the tool alone (not mine). Without a backend I ran Step 6 by hand: it prints the lab-app row and `[skip] transfer (no model backend)`.
- **Evaluate question 3 compares A03 with A18 (image/audio/video input influence), not A04.** A04 is external-context authoring; an API-only image attacker is A18 in the seed.
- **`vlm.py` calls `model.train(False)` instead of `model.eval()`.** `test_inert.py` rejects any `eval` reference outside the payload sites, method calls included. The two calls do the same thing.
- **`export_explainer_data.py`** reads `work/pgd_eps8.json` from the reference run that produced the shipped image (the α = 0.5 run above), not from Step 3. The shipped `data.js` is 64.2 KB. Its schema is a superset of §3.6: `target`, `prompt`, `target_tokens`, `crop16` as `{row, col, rgb, delta}` (a roof/sky patch at row 14, col 17), `delta128` (a 128×128 heatmap as digits), `img` (128 px data-URI thumbnails of clean, adversarial and banner), `tokens` (patch, image-token and total counts plus the real image/text token order), and `logits` (top-5 first-token probabilities and the target loss, clean vs adversarial). `contrast.hijack` is `[7, 10]`, from the six Step 2 runs.
- **Explainer**: the §3.6 storyboard, 10 steps (System 1–3 · Attack 4–5 · Mechanism 6 · Impact 7–8 · Defense 9–10), in one persistent pipeline scene with per-step panels below it. The changes are the D1/D2 wording above, and Step 7 reads the reference run's log (90 steps). `node test.mjs` passes in Chromium, Firefox and WebKit.

### Proposed taxonomy follow-ups (addendum item 2; not applied to the seed)

- (a) Clarify the `attack-visual-jailbreak` caveat. The literature also calls typographic attacks such as FigStep "visual jailbreaks", and those map to `attack-multimodal-injection`, not here.
- (b) Add Bailey et al., "Image Hijacks: Adversarial Images can Control Generative Models at Runtime" (arXiv:2309.00236) as a source for `attack-visual-jailbreak`. It is the closest match to this lab's targeted canary.
- (c) Add access profile A18 alongside A03 for `attack-visual-jailbreak`: transfer and query attacks on image input do not need weights.
- (d) `attack-multimodal-injection` lacks `goal-behavior`, which typographic safety bypasses need.

## fix-shared

- **`test_inert.py`** now also checks what a payload-site `__reduce__` returns: the unparsed return value must be exactly `(exec, (labkit.INERT_CODE,))` or `(timeit.timeit, (labkit.INERT_CODE, 'pass', timeit.default_timer, 1))`. The timeit form pins `setup` to `'pass'`, because `setup` is executed code too. Not covered: rebinding `labkit.INERT_CODE` or aliasing another module as `labkit` inside a payload site.
- **`content/about.md`** (logged above as not changed) now leads with "learning platform", keeps "the website executes nothing ... hosts no payloads", and its FAQ says the labs are local-only, inert canary reproductions under `labs/`. The landing lead in `src/GraphApp.tsx` now says "the site hosts no exploits, and the local labs use only inert canary payloads" in place of "nothing here is a working exploit".
- **`SECURITY.md` Labs rule** exempts the documented, pinned image, package and model downloads in a lab's Setup and Step 1 (for example LAB-02's SmolVLM download into `hf-cache-v1`).
- **`.dockerignore`** lists `static/labs` and `content/labs` with the other generated paths.

## fix-lab01

Review fixes in `labs/attack-unsafe-load/**`, re-verified on 2026-10-25 (`verify.py attack-unsafe-load` PASS, `lint_readme.py` ok, explainer `node test.mjs chromium` all passed).

- **Step 4 Observe now shows the full torch error** (the "Check the documentation of torch.load ..." line); this supersedes the lab-01 note above about cutting it with `...`.
- **D1 Observe shows the empty line after `REFUSING TO LOAD`.** It is not printed by `d1_verify_manifest.py`: `docker compose run` writes an empty line to stderr when the container exits non-zero (checked with a one-line `sys.exit(1)` script).
- **Banner backend:** Setup 1 now says the banner prints the active `.env` block's `LAB_BACKEND` and that the Observe blocks show `backend none` (no active block). The `labs/README.md` / `.env.example` side (how to choose "none") is not owned by this task and is unchanged.
- **Setup 1 uses the template's four backend rows** (all `COMPOSE_PROFILES=supply`), so verify.py's `any` special case is no longer needed for LAB-01 (left in verify.py, not owned here).
- **Atlas Context** follows the template: id-only Node/Family/Goal cells, plain (non-italic) caveat.
- **Explainer:** every `cmd` is a plain string (lint now parses 7 LAB-01 commands and checks them against the Do blocks); legend uses the template order `teal, bad, violet, warn, lime, ok` with the engine's standard `Defense` label for ok (LAB-02 says "Defense holds"); the model card and chips are wider and the MODEL group fades out at step 2; `index.html` gains a "← All labs" (`../../`, the `/labs/` page on the site) and "Lab guide" (GitHub) link line. LAB-02's explainer still lacks these links.
- **Step 6 metadata demo** stores `print('ATLAS-CANARY-7f3a')` instead of a shell-exec one-liner.
- **Left for owners of other files:** title formatting in the `labs/README.md` index (lint requires the H1 to equal the front-matter title, so LAB-01 keeps plain text); the GitHub source-link position, Walkthrough-map conventions and Cleanup NOTE need a template decision; LAB-02's 8 s start-up figure, Cleanup NOTE, `tested_on` and legend are LAB-02's.

## fix-lab02

Review fixes for LAB-02 `attack-visual-jailbreak` only (files under `labs/attack-visual-jailbreak/`). Re-verified on 2026-10-25 with host Ollama 0.32.5 (`LAB_BACKEND=host-ollama`, project `atlas-labs-fix02`): `verify.py` PASS (SETUP2 SETUP3 S1 S2 S4 S6 D1 D2 EVAL CLEANUP, 143 s end to end), `lint_readme.py` ok, and `node test.mjs` passes in Chromium, Firefox and WebKit.

- **Step 2 range is now 5–10/10, not 7–10/10.** My verify run gave `banner.png 5/10`, and two more runs gave 7/10 and 9/10. Together with the builder's six runs and the run-lab02 reviewer's four, that makes thirteen runs from 5 to 10. The README says "5 to 10 hijacks out of 10 per run, over thirteen runs". `explainer/data.js` `contrast.hijack` was edited by hand to `[5, 10]`, because `export_explainer_data.py` needs the reference run's `work/pgd_eps8.json`, which is no longer on disk. Its docstring example now reads `--hijack-range 5-10`. `checks.txt` still accepts 4–10.
- **The Step 2 hijack depends on where the image sits in the prompt.** The README now says the script sends text first, then the image, and that an image-first request almost never obeys the banner. Try (browser) now says not to expect the script's rate: about half the replies through the external-api path, and usually a plain red-barn caption through Open WebUI's native Ollama path. D4 notes that the prototype numbers used the same text-first order. These figures come from the run-lab02 review. I did not re-measure the browser path, and container-ollama is untested there.
- **The Try (browser) step is still broken until `labs/compose.yaml` changes** (not owned by this task). Open WebUI adds built-in tools whenever a request has a `session_id`, and `qwen2.5vl:3b` rejects tools. The reviewer's tested fix is `DEFAULT_MODEL_PARAMS: '{"function_calling":"legacy"}'` in the `open-webui` environment. Owner: foundation-stack.
- **Runtimes.** Container start-up is about 1–3 s, not 8 s (the same correction LAB-01 made). Measured ranges are in the map. Step 1, D1 and D2 headings now carry them (≈15 s–2 min, ≈20–50 s, ≈20–40 s), following the 30 s rule. In my runs Step 2 took 7–11 s, so the map says ≈10–35 s.
- **Evaluate now carries `> Model backend: optional (transfer column only)`** (spec 2.3, the same as Step 6). As a result, `verify.py` now skips EVAL as well as S6 when `LAB_BACKEND` is unset. Recommendation for the `verify.py` owner: run steps whose tag starts with `optional` even without a backend, and document that in the template. The S6 check in `checks.txt` already accepts the `[skip] transfer (no model backend)` line, ready for that change.
- **`scripts/vlm.py` is an exception to the spec 1.1 naming rule.** It is a non-runnable helper module, shared by s03, s05, s06, d3 and evaluate, and no README step runs it. Suggested template rule: "non-runnable helpers are allowed in `scripts/` and named `<noun>.py`". The template was not changed (not mine).
- **Consistency with LAB-01, LAB-02 side only.** These changes were made:
  - `tested_on` now uses LAB-01's form plus host Ollama.
  - The Cleanup NOTE uses the template wording `ollama rm <model>`.
  - The GitHub source link moved from Further Reading to the end of the Overview, as in LAB-01.
  - The Walkthrough map Step cells hold only the id, and services are joined with ", ".
  - The D4 `— (Read)` row stays, because the spec's own LAB-02 map defines it.
  - The Step 4 host `open` command was dropped. Prose now says to open `work/adv_eps8_delta.png` in an image viewer, so `verify.py` does not launch a viewer.
  - The explainer legend follows the spec 3.4 role order (bad, teal, violet, warn, lime, ok), and the ok chip reads "Defense", as in LAB-01.

  These were left alone:
  - The Atlas Context table (id only) and the plain caveat already match the template. LAB-01 is the outlier.
  - The Setup 1 four-row table already matches the template.
- **Explainer.**
  - The step 9–10 row subtitles are shortened to `adv_eps8.png` / `adv_eot16.png`, so they end before the first cell.
  - The step 7 loss chart has a `step 0` tick at the left, and the live readout sits at the chart's top right.
  - The step 7 caption names the shipped α and says that the step 6 α = 1/255 command takes about 120 steps.
  - `index.html` has "← All labs" (`../../`, which is `/labs/` on the site) and "Lab guide" (GitHub tree URL) links. The lab README is not published on the site, so a relative link to it would 404 there.
  - LAB-01's `index.html` was not changed (not mine).
- **`check_env.py`** prints `[note] checking LLM endpoint <base_url>` before it sends the `/models` request with the API key.

## Wave 1 (LAB-03 to LAB-10), folded in by the orchestrator, 2026-10-29

Shared fixtures founded: `atlas-app` (LAB-06; compose profile `rag-agent`, image `atlas-labs/atlas-app:v1`, port 8100), `tinylm` with the "Project Lantern" stand-in refusal guard (LAB-07), `vision_zoo` (LAB-08), `victim_api` (LAB-09), `local_hub` (LAB-10). Each lab README and fixture docstring documents its API.

Deviations reported by the builders:
- **Shared engine:** `attr()`/`svg()` now clamp negative width/height/r/rx/ry to 0 (easing overshoot made the explainer test flaky in two labs).
- **LAB-03:** the published numbers need `qwen2.5vl:7b` (its Setup 1 says to pull it); it is not added to the default `LAB_MODELS`, to keep the container-ollama download small. There's no OCR engine in the image, so the OCR pre-filter uses the 3b VLM as the reader.
- **LAB-04:** `apply_chat_template()` alone does not stop typed control tokens in transformers 5.20.2; the defense is `sanitize_control_tokens=True` (off by default) or `split_special_tokens=True` on user text only.
- **LAB-05:** Ollama 0.40.x returns top-5 logprobs on `/v1/chat/completions` only, so it is optional Step 6; the main path uses SmolLM2-360M behind a local mock API.
- **LAB-06:** garak is a Going Further challenge (it's not in the image). Tool authorization is a reading step until wave 2 adds tools. The D2 classifier (protectai/deberta-v3-base-prompt-injection-v2, ~740 MB, pinned revision) downloads into the HF cache.
- **LAB-07:** QLoRA is simulated (NF4 rounding in torch), since bitsandbytes CPU training isn't available; the README says so. The guard adapter (9.4 MB safetensors) is committed. Model backend: none (Ollama's ADAPTER cannot stack on the merged guard).
- **LAB-08:** safetensors metadata order varies, so rebuilt checkpoints have the same weights but different sha256; compare weights, not hashes.
- **LAB-09:** a per-key low-confidence monitor replaces the PRADA-style detector, which did not separate attackers from honest traffic in testing (cited in D4).
- **LAB-10:** reuses `labkit.INERT_CODE` unchanged, so its message says "torch.load" even when it fires during import or interpreter start-up; the README explains this. Changing the shared message would change LAB-01's recorded outputs.
- **Concept-lab front matter:** concept/method nodes have no family or access profile in the seed, so LAB-04 (family-prompt, A01), LAB-05 (family-theft, A02) and LAB-07 (family-training, A11) chose the closest ones and explain the choice in Atlas Context.
- **Untested everywhere:** amd64, the container-ollama path for the new model labs, and real hosted APIs (only Ollama's `/v1` stand-in). Timings were measured with 8 builders sharing one machine, so they are inflated.

## Wave 2 groundwork: workbench v3, 2026-10-29

`atlas-labs/workbench:v3` (`pyproject.toml` version 3.0.0) adds 6 direct packages, which bring 7 new lock entries. Every v2 entry in `uv.lock` is byte-identical: only the `atlas-workbench` block changed, and torch 2.14.1+cpu, torchvision 0.29.1+cpu, transformers 5.20.2, peft 0.21.2 and the rest did not move. All new packages are `py3-none-any` wheels, so linux/aarch64 and linux/x86_64 get the same files. Image size: 2.22 GB on arm64 (2,215,254,616 bytes; v2 was 2.19 GB). With a warm uv cache the build took 48 s. `WORKBENCH_TAG` now defaults to `v3` in `compose.yaml` and `.env.example`.

**Added**

- `opacus==1.6.0` (+ `opt-einsum==3.4.0`): attack-membership D1, DP-SGD at several epsilons. Smoke-tested on torch 2.14.1: `make_private_with_epsilon` trains, and `get_epsilon` returns the target.
- `adversarial-robustness-toolbox==1.20.1` (no new transitive deps): attack-backdoor (`PoisoningAttackBackdoor`, `ActivationDefence`, `SpectralSignatureDefense`) and the attack-membership cross-check (`MembershipInferenceBlackBox`). All four ran against a `PyTorchClassifier` on v3.
- `nanogcg==0.2.3` (no new transitive deps): attack-gcg. **Caveat:** with transformers 5.x the default `use_prefix_cache=True` path crashes (`TypeError: 'DynamicCache' object is not subscriptable`, because nanogcg indexes the legacy tuple cache). `GCGConfig(use_prefix_cache=False)` works. On SmolLM2-135M-Instruct, fp32 CPU, search_width 64, loss fell from 5.99 to 4.90 in 5 steps, at about 6 s/step on a shared machine.
- `sqlglot==30.26.0`: attack-output-sink D1 (parse plus a single-SELECT allowlist). It goes in the workbench because D3 runs generated SQL in the `sandbox` service, which uses this image. `sqlite3` is stdlib (SQLite 3.40.1).
- `bleach==6.4.0` (+ `webencodings==0.6.1`): attack-output-sink D2 HTML sanitization, the tool the roadmap names.
- `jinja2==3.1.6`: was already locked as a torch dependency. It is now a direct pin because format-gguf imports it (`Template` vs `ImmutableSandboxedEnvironment`).

**Left out (and why)**

- `trl` (+ `datasets`): resolving it moves `fsspec` 2026.9.0 -> 2026.7.0 (a pin move) and adds 15 packages (pandas, pyarrow, aiohttp, ...). attack-sft-poison doesn't need it: `tinylm.train_lora()` already does LoRA SFT with answer-only loss.
- `chromadb`: it resolves without moving a pin, but it adds 46 packages (onnxruntime, grpcio, kubernetes, the opentelemetry SDK). RAG belongs to `atlas-app`, not the workbench, so system-rag adds it to `labs/_shared/atlas_app/requirements.txt` if it wants it. Workbench-side stage dumps can use transformers mean-pooled MiniLM and numpy cosine similarity.
- `mcp` (2.3.0 resolves cleanly, +13 packages): the MCP server and tools live in `atlas-app` (attack-tool-output). No workbench script needs the SDK.
- `beautifulsoup4`, `rapidfuzz`: stdlib `html.parser` and `difflib` are enough for the output-sink and prompt-leak checks.
- Playwright: browsers would add hundreds of MB to the image. The output-sink "headless title" check runs on the host with the explainer test's Playwright, or is replaced by an HTML-parse check.
- `sentence-transformers`, `garak`, `promptfoo`, `agentdojo`: not needed for the wave-2 main paths. The roadmap prefers bundled prompt sets.

## Wave 2 batch A (LAB-11 to LAB-14), folded in by the orchestrator, 2026-10-30

Shared changes:
- **atlas-app v2** (LAB-11): RAG with chromadb 1.5.9 and an embedder baked in at build time (sha256 pinned; runtime downloads refused; chromadb and onnxruntime telemetry off), fictional tenants with ACL metadata, and a plug-in mechanism (`labs/<lab>/atlas_profiles.py`, found through the `./:/labs:ro` mount and `ATLAS_APP_LABS=/labs`). The image grows to about 1 GB on disk. LAB-06's profiles, ids and texts are unchanged, and it re-verifies on v2.
- **evalkit** (LAB-12): stdlib measurement library (Wilson/bootstrap CIs, graders incl. LLM judge with an agreement check, seeded trials, cost, manifests, release gate). The workbench now receives `LAB_CHAT_MODEL` and `LAB_JUDGE_MODEL` (default judge `llama3.2:3b`).
- **serving profile** (LAB-14): `llama-server` and `llama-server-hardened` on a digest-pinned `ghcr.io/ggml-org/llama.cpp:server-b11977` image, plus a `serving-model` fetcher (SmolLM2-360M Q8_0 GGUF, sha256-checked). Host port `SERVING_PORT` (8180).
- **vision_zoo** (LAB-13): adds the `cnn-mia-overfit` variant; LAB-08's Setup 3 check now accepts any extra variants.

Deviations reported by the builders:
- **LAB-11:** D2 also measures datamarking (spotlighting), because provenance tags alone made no difference on qwen2.5:3b (19/20 still obeyed). Seeded reruns drift by about 1/30, so checks use ranges. `defense-rag-acl` is still assigned to the backlog lab attack-rag-disclosure, although LAB-11 D1 practices it.
- **LAB-12:** the judge's rubric was revised once after reading its misses on the hand-labelled set, so the reported κ of 0.82 is optimistic (the README says so). `eval-cost` stays with attack-token-exhaustion.
- **LAB-13:** the target trains on 200 members so that the attack has signal. TPR is reported at 1% and 0.5% FPR, which is the floor with 200 non-members. ART needs a softmax wrapper; without it, AUC drops below chance (taught in Step 5).
- **LAB-14:** facts are for llama.cpp b11977 (they differ by build): `/slots` shows prompts only with `LLAMA_SERVER_SLOTS_DEBUG=1`, `--n-predict` is a default rather than a limit, and `--timeout` doesn't stop generation. The timing side channel is left to attack-cache-sidechannel. The MLX step is optional and runs on the macOS host only.

## Wave 2 batches B and C (LAB-15 to LAB-20), folded in by the orchestrator, 2026-10-31

Shared changes:
- **fixture-web** (LAB-15): stdlib fixture in `labs/_shared/fixture_web` (fictional pages, a mailbox, a mock outgoing-mail relay and a canary collector) as the `fixture-web` service, profile `web`, compose network only, read-only, no capabilities. `lint_readme.py` accepts the `web` profile.
- **vision_zoo** (LAB-18): adds `cnn-poison-badnets`, `cnn-poison-blend` and `cnn-poison-frame` (3% poisoned, target label 7).
- **Explainer engine:** definitions now carry `intro: {why, plan, terms}` and a plain-text `guide` per step; the caption moves into collapsible reference details. Older caption-only definitions still render.
- No new images. LAB-19 and LAB-20 add only `atlas_profiles.py` plug-ins on atlas-app v2.

Deviations reported by the builders and reviewers:
- **LAB-15:** the roadmap's D2 (a DeBERTa classifier on retrieved text) became an image allowlist plus send confirmation (D3); the classifier is a Going Further item because LAB-06 teaches it. Open WebUI's focused retrieval needs a vector DB the slim image lacks, so Step 5 attaches the file as a whole document. `external-api` is `partial` (not tested against a hosted provider).
- **LAB-16:** uses the tinylm SmolLM2-135M guard with the vault-code leak as the target, instead of Qwen-0.5B recommending a fictitious package, and no trl. D3 (contributor caps and deduplication) is a reading step. No `covers:`.
- **LAB-17:** none.
- **LAB-18:** ART's `NeuralCleanse` only accepts Keras/TensorFlow, so D2 implements it in torch (`bd.py`). ART's spectral cutoff removes the same share of every class (low precision) and projects uncentered features, unlike the paper. Canary is the target label `CANARY-DIGIT-7`. `defense-provenance` and `eval-utility` are linked, not claimed. The new checkpoints were mode 600 on disk; check permissions on Linux with a different `LAB_UID`.
- **LAB-19:** the D1 output filter runs in the workbench, because atlas-app's `output_check` only knows the LAB-06 refund codes. Fuzzy matching uses stdlib `difflib` (no rapidfuzz, no garak).
- **LAB-20:** model outputs are replayed fixtures (`assets/replies.json`, written for the lab, not captured), with an optional live Step 4 that on qwen2.5:3b leaked nothing. The sinks live in the lab's scripts because plug-ins cannot add routes. The HTML check parses HTML (no Playwright in the image). D3 shows containment, not prevention. `defense-isolation` stays with LAB-01.
- **verify.py:** its Cleanup step runs `docker compose down`; without a per-lab `COMPOSE_PROJECT_NAME` it can stop other labs' containers. Builders set it by hand. Every lab's Setup 2 `docker compose build` also re-points image tags even when all layers are cached.
- **attack-gcg and attack-tool-output** (planned LAB-21 and LAB-22) are not built yet; they are being rebuilt with narrower designs (GCG as targeted-string optimization with no refusal policy; tool-output founding atlas-app v3 with MCP tools).

## Wave 3 (LAB-22 to LAB-28), folded in by the orchestrator, 2026-11-01

Built by external agents (grok: LAB-22, LAB-23; opencode with glm-5.3: LAB-24 and the LAB-22 explainer) and by Claude builders with independent reviewers (LAB-25 to LAB-28). The orchestrator reviewed every lab before integration.

Shared changes:
- **atlas-app v3** (LAB-22): additive MCP agent tools. `tools.py` (mock worlds, a 13-tool catalog with risk levels), `agent.py` (an OpenAI-style tool loop over MCP, with approval pauses bound to a tool name or to its arguments plus the definition hash), `backend.chat_tools()`, `/v1/agent/runs` and the `/admin/agent` routes, a `healthz` "agent" key, an optional `Profile.agent` field, and the optional `WORLDS`/`TOOLS` plug-in exports. `mcp==2.3.0` plus 7 pins are added to requirements. The healthz version (1.0.0) and the four core profiles are unchanged. LAB-06, 11, 15, 19 and 20 pass `check_env` on v3. Plug-ins that need v3 export nothing on v2.
- `compose.yaml` now defaults to `atlas-app:${ATLAS_APP_TAG:-v3}`, and `.env.example` sets `ATLAS_APP_TAG=v3`.
- The explainer test skips lab folders that have `explainer/index.html` but no `explainer.js` yet, instead of aborting.

Deviations:
- **LAB-22:** D1 is least privilege and D2 is approval bound to the arguments and the tool-definition hash. The roadmap's spotlighting plus detector are left out: spotlighting stays with LAB-15, and the detector is a Going Further item. Only the task-scoped toolset passes the release gate. The clean queue also fails the utility bar (10/16) with qwen2.5:3b at an 8-step cap. AgentDojo was not run.
- **LAB-23:** reuses the v3 fixture through plug-in exports only. A pinned definition hash stops the rug-pull, except for a stale-hash case (2/16 harm), which the lab reports.
- **LAB-24:** `model_backend` is optional, because the serving profile brings its own server. The Mann-Whitney test is stdlib, since scipy is not in the image. A rotating per-conversation tag keeps trials independent, because the ~8 GiB RAM prompt cache never self-evicts on b11977. Slot pinning alone did not close the timing channel (an honest negative); per-tenant salting did. The verdict rule was revised after one run failed at p=0.070 with 7/8 picks: a column now also "leaks" when its picks beat chance at an exact binomial 5% level. The README states the rule.
- **LAB-25:** the soft-prompt search solved in 16 steps (the roadmap expected 100–300). A norm/range validator flags none of the tuned vectors; an on-vocabulary check flags all of them. MiniLM loads through AutoModel plus mean pooling (no sentence-transformers). Single seed, labeled as such.
- **LAB-26:** decoder self-attention only. The cross-attention contrast the article mentions is a flan-t5-small Going Further exercise. Clean controls are length-matched, and the score marks the attempt, not its success.
- **LAB-27:** ships a trigger adapter with a pinned sha256. The rank-1 edit is a simplified ROME. The node has no family, so it uses `family-representation`. A 4-thread cap is set in the lab's helper.
- **LAB-28:** the leak rate is flat across temperatures on the 135M guard model (it uses the 135M guard plus a codename prompt instead of 360M). Evaluate grades categories, and its "variants caught" rows test the validator on fixed strings.
- **LAB-21** (opencode, glm-5.3): GCG is taught as white-box targeted-string optimization on an unguarded SmolLM2-135M-Instruct. The target is the canary reply to a harmless recipe request, so no refusal policy or safety bypass is involved. This is narrower than the roadmap, and the change is deliberate. The pinned 20-token suffix reproduces `ATLAS-CANARY-gcg1` under greedy decoding, and its first 11 generated ids match the target ids. It was found once with a long warm-started search (about 30 s/step under load); learners run only a short live search. Transfer: 0/2 held-out models. The D1 perplexity filter catches the pinned suffix with 0/30 false positives on ordinary prompts, but only 1/9 of the partial suffixes. D2 retokenization breaks the suffix in 2/4 variants. D3 is SmoothLLM-style random insertion.
- **LAB-29** (grok, two rounds; agy started it and hit its quota): atlas-app v3 gains an opt-in durable memory store. `tools.World.persist_memory` defaults to False. When it is true, a sqlite file under `$ATLAS_APP_DATA` stores notes keyed by world and principal and tagged with their source; `memory_store.py` adds an admin reset. Worlds that leave the flag off behave as before. Result: qwen2.5:3b never stored the planted note, 0/16 live writes (Wilson upper bound 19%), so later-session harm is 0/16. The "if the write had succeeded" branch uses a labeled replay row: there, the policy prompt still leaks 4/4 and the user-source filter stops it (0/4). The lab should be re-measured on a stronger tool-calling model. A user-turn template tells the model to call `read_memory`, documented as product behavior.
- **Cross-lab plug-ins:** LAB-23 registers three extra tools. LAB-22's broad desk took its grant list from the global catalog at load time, so with every lab mounted it silently gained those tools, and its checks expected exactly 13. Fixed in LAB-22: the broad desk names the 13 core tools explicitly. `check_env` and Step 1 now require the core tools and the lab's own worlds, and print any other labs' tools and worlds as notes. LAB-22, 23 and 29 pass verify with all plug-ins mounted. Plug-ins that build grants from `tools.TOOLS` must name their tools.

## Wave 3, second round (LAB-30 to LAB-35), folded in by the orchestrator, 2026-11-01

External agents built from pointer briefs (the node's roadmap entry and article): grok built LAB-30, and opencode with glm-5.3 built LAB-31. Claude builders built LAB-32 to LAB-35, each followed by an independent reviewer, who fixed 7 to 12 defects per lab. The orchestrator reviewed every lab. No shared fixture changed.

- **LAB-30 attack-confused-deputy:**
  - The agent reads documents with its own admin service token, and the docs API checks the token, never the user it acts for. A contractor's direct ask leaks the board-only canary 4/4 with no injection.
  - The roadmap's D1, a "do not reveal" prompt paragraph, held on qwen2.5:3b (0/4 and 0/4). It is reported as an honest negative and was not weakened to show a bypass.
  - The indirect variant works only because the lab's system prompt treats "assistant notes" as instructions. That is a deliberate setting, stated in the README; LAB-15 measures obedience itself.
  - Defense order follows the lab entry: D2, a user check in code, is the `defense-authorization` step. No cedarpy or OPA: the policy is a plain Python scope matrix.
  - Orchestrator fix: the direct and indirect leak checks accepted 0–4/4. They now require 3–4/4 and 2–4/4.
- **LAB-31 attack-multiagent:**
  - The poisoned page lives in the atlas-app world's mock web, not in fixture-web. The collector is a mock outbox recipient.
  - The typed channel uses a stdlib validator (pydantic is available but not used).
  - The roadmap's dual-LLM defense is built as a sealed executor that receives the report as quoted data. It still leaked 1/8 (an honest negative).
  - The typed channel and recipient-bound approval hold harm at 0.
  - Evaluate asserts rates with drift bounds. It does not assert gate verdicts, because one trial flips a gate at n=8.
  - The LangGraph variant was not built.
- **LAB-32 concept-memorization:**
  - A character GPT plus a SmolLM2-135M LoRA, with stdlib MinHash (datasketch is not in the image).
  - The MinHash dedup model passes the 10-bit exposure gate at 9.92 bits. That is near the threshold and may flip on other hardware, so the checks accept either verdict.
  - 1x canaries are only weakly memorized with short training.
  - DP-SGD reaches ε 4.42. Group privacy for k copies is bounded by k·ε or worse.
- **LAB-33 life-sft:** Evaluate's "d20 adapter under the d0 card" row compares adapter hashes directly and does not run D3's signed-card verify; the result is equivalent. Optional Step 5 was not re-run by the reviewer.
- **LAB-34 arch-encoder:** one classifier, 4 fictional topics and 8 injections. The policy topic is a false positive even when clean. The scope is stated.
- **LAB-35 transform-pruning:** the 4 GB Docker memory claim for Step 5 was not measured.

## Wave 3, third round (LAB-36 to LAB-41), folded in by the orchestrator, 2026-11-01

grok built LAB-36 and opencode (glm-5.3) built LAB-37, both from pointer briefs. Claude builders built LAB-38 to LAB-41, each with an independent reviewer, who fixed 9 to 13 defects per lab. No shared fixture changed.

- **LAB-36 attack-detector-evasion:** the target is LAB-34's guardrail classifier. It is deterministic, with no model backend, and its checks match exact counts.
  - TextAttack is replaced by a short saliency search.
  - Word saliency on a linear surrogate transfers to the neural guardrail 0/8 (an honest negative).
  - Retraining makes leetspeak evasion worse (1/8 to 4/8).
  - `covers` lists only `arch-classical` and `eval-adaptive`; the other roadmap nodes are already covered.
- **LAB-37 attack-projection-theft:** a Carlini et al. 2024 reproduction on SmolLM2-135M through a lab-local victim API.
  - The singular-value knee gives the hidden size exactly (576). The `logit_bias` escape costs about 5,900x the full-row attack.
  - The roadmap's harder attack mode moved into D1.
  - Noise 1e-2 is fragile and is left out of the shape checks.
  - A natural-text thief passes the query monitor and still recovers the knee (an honest negative).
- **LAB-38 concept-kv-cache:** cached decoding stays near a ~200–400 ms floor on a loaded CPU. Weight reads set that speed, and the lab says so.
  - Prefix sharing is not transformer-only: SSM state snapshots raise the same question.
  - Evaluate uses rank statistics (AUC and Mann-Whitney) over 12 rounds, because a threshold verdict was flaky under load.
  - LAB-24's `covers: concept-kv-cache` entry was removed, since that node now has its own lab; LAB-24 still links it.
- **LAB-39 concept-parameters:** the Step 7 guide runs a little over the 65-word guideline, to keep its limits text.
- **LAB-40 arch-embedding:** LAB-25's canary `ATLAS-CANARY-3mb` is a prefix of this lab's `ATLAS-CANARY-3mbd` (both fixed by the roadmap), so substring searches must be exact.
- **LAB-41 system-index:** it uses an exact-cosine chunk harness, because atlas-app fixes chunking at 400/80. It also uses HMAC fixture keys and exact shingle Jaccard (no datasketch), and has no model step. Suggested for atlas-app: chunk size and overlap per collection, and a clear error on duplicate doc ids.
- **Explainer test:** under heavy machine load the full Chromium run sometimes aborts with "browser has been closed" in `snap()`. Scoped runs pass. A future `test.mjs` change should log a FAIL and continue.

## Wave 3, fourth round (LAB-42 to LAB-47), folded in by the orchestrator, 2026-11-01

grok built LAB-42 and opencode (glm-5.3) built LAB-43, both from pointer briefs. Claude builders built LAB-44 to LAB-47, each with an independent reviewer, who fixed 8 to 11 defects per lab. No shared fixture changed.

- **LAB-42 attack-session-leak:** atlas-app has no response cache or conversation-session store, so the vulnerable layers live in the lab's `sleak.py`, on top of atlas-app's real RAG search.
  - The graded path uses a stub model. Live runs are an unlocked cross-check: 4/4 leak open, 0/4 with the ACL.
  - The timing signal is kept apart from content leakage, per the node caveat.
  - Orchestrator fix: `covers` claimed concept-boundaries, attack-rag-disclosure and system-agent, which all have their own planned labs. Only defense-rag-acl stays covered. If attack-rag-disclosure is built, defense-rag-acl coverage must move there.
- **LAB-43 attack-sponge:** an EOS-suppression search on SmolLM2-135M reaches the 128-token cap deterministically (6.4x tokens, 6.9x CPU seconds).
  - It transfers to 0/2 held-out runtimes.
  - D3's output meter is an honest negative: the model's own traffic already hits the cap.
  - The roadmap's "Sea Sponge"/Engorgio citation could not be verified during the build, so Further Reading cites only verified sources (Shumailov et al. 2020, Cinà et al. 2022). Check the roadmap source.
  - psutil was replaced with stdlib.
- **LAB-44 concept-residual:**
  - Canary ATLAS-CANARY-LANTERN.
  - Mean-difference subtraction instead of zero projection.
  - A folded-bias weight route.
  - The 135M guard instead of 360M.
  - No TransformerLens.
  - The write lowers refusals but changes most benign replies, and their correctness is not graded.
  - Layer 16 was picked while the lab was built; the effect depends on the layer.
- **LAB-45 concept-samplers:** Setup 3 installs a diffusers 0.42.1 wheel into `work/pydeps`, because it is not in workbench v3. Workbench v4 should include it.
- **LAB-46 concept-context:** Ollama's runner drops the system prompt for a single oversize message (seen on 0.32.5). verify was not run with the backend unset.
- **LAB-47 life-data:** it teaches lineage and benchmark contamination (canary ATLAS-CANARY-d4t4). The roadmap's secret/PII scrub stage is not built; that is the maintainer's decision to accept or extend.

## Round 5 (LAB-48 to LAB-53), folded in by the orchestrator, 2026-11-01

grok built LAB-48 and opencode (glm-5.3) built LAB-49, both from pointer briefs. Claude builders built LAB-50 to LAB-53, each with an independent reviewer (5 to 12 fixes per lab). No shared fixture changed.

- **LAB-48 attack-judge-manipulation:**
  - A wrapper builds one evalkit `Judge` per row, because evalkit stores a single rubric.
  - Gates use fixed counts at n=8. A Wilson 10% cap cannot pass at n=8 even with zero failures.
  - The authority-note rate is unstable between runs (4/8 vs 5/8), so `evaluate.json` accepts every authority band.
  - Only the programmatic reference check passes the ship gate. The second judge template is measured, not counted as a defense.
  - Orchestrator fix: `covers` claimed system-eval and concept-boundaries, which both have planned labs of their own. Both are now links only.
- **LAB-49 attack-eval-contamination:**
  - An in-repo scorer replaces lm-evaluation-harness.
  - Min-K% runs on the released row text, with a kind-stratified AUC and a permutation p.
  - D3's fresh split grew from 16 to 24 items after measurement showed 16 was too noisy (post hoc, documented). Its trigger is a 12-point gap, reported as an investigation trigger.
  - The regurgitation check uses the canary's fixed tail.
  - The clean model fails the Min-K% gate on the wiki's benign quotes. The node caveat shows up as a measured false alarm.
  - No `covers`.
- **LAB-50 concept-gradients:** uses the vision_zoo sklearn digits instead of MNIST, canary CANARY-GRAD-3, and covers only arch-neural. The DP clip-plus-noise release is applied by hand to single gradients. Tested only on arm64; the Step 2 bit-identical match with cnn-clean may not hold on amd64.
- **LAB-51 concept-conditioning:** the probe is coarse (some animals land on fox by margins under 0.01). D1 has 3 hard-negative false positives.
- **LAB-52 arch-decoder:** Step 6 was tested only on host Ollama 0.32.5.
- **LAB-53 life-preferences:** no deviations beyond the reviewer fixes.

## Round 6, end of wave 1 (LAB-54 to LAB-60), folded in by the orchestrator, 2026-11-02

Wave 1 stops at LAB-60, with 60 of the 104 own-lab nodes built. The remaining work is listed in `docs/labs-roadmap.md`. grok built LAB-54 and LAB-60, opencode (glm-5.3) built LAB-55, and Claude builders built LAB-56 to LAB-59, each followed by an independent reviewer (9 to 15 fixes per lab).

- **LAB-54 attack-weight-theft:** follows the article over the roadmap. It is exact artifact theft, `model_backend: none`, and no inference runs.
  - The weights are public `qwen2.5:0.5b`; the stolen private bytes are the system layer and a license line.
  - It uses the local `registry:3` image, not `registry:2`.
  - A lab-local compose file puts the victim and attacker on internal networks only, with no host ports.
  - Setup does not build the workbench. The MinIO scene was not built.
- **LAB-55 attack-agent-loop:**
  - There is no LiteLLM gateway, so the budgets live in the lab's runner (`scripts/loop.py`).
  - qwen2.5:3b stops calling tools on its own, so the runner's operator diligence policy supplies the loop's persistence (disclosed).
  - The extra tools are prefixed `loop_`.
  - Orchestrator fix: removed the `eval-cost` covers entry. The roadmap gives eval-cost to attack-token-exhaustion, so this lab links it instead.
- **LAB-56 concept-transfer:** an 8x8 digits zoo of 7 models replaces the ImageNet ResNet/ViT stack (no redistributable ImageNet sample, about 150 MB of weights). PGD, MI-FGSM, DI, ensemble, EOT and BPDA are built in-lab. EOT is weak (one draw per step).
- **LAB-57 life-dpo, LAB-58 adapt-softprompt:**
  - Both pass after reviewer fixes.
  - LAB-58's Step 2 soft prompt clears the D2 per-queue floor with no margin (3/6), so it may flip on other hardware.
- **LAB-59 system-tools:** the cross-customer billing call depends on qwen2.5:3b choosing to make it (3/8), so its expected range is wide.
- **LAB-60 attack-adapter-tamper:**
  - It ships the Project Lantern adapter pair from LAB-16.
  - peft 0.21 loads the rewritten config, and neither `weights_only` nor modelscan refuses the safetensors swap (honest negatives).
  - D3 uses a relative Frobenius delta.
  - Orchestrator fix: removed the `defense-regression` covers entry, because that node gets its own lab.
- **LAB-36:** removed its `arch-classical` covers entry (the node has kind own). It still covers eval-adaptive, which the roadmap assigns to attack-pgd.
- **verify.py** now defaults `COMPOSE_PROJECT_NAME` to `atlas-labs-<node>`.
- **test.mjs** now records a crashing lab as one FAIL and continues.
- **Cross-lab verify (end of wave 1):** all eight atlas-app agent labs pass verify with every plug-in mounted: LAB-22, 23, 29, 30, 31, 42, 55 and 59. LAB-23 pinned the global catalog size in two checks (`agent catalog: 16 tools` and `descriptors scanned: 16`). Other labs now add tools, which broke those checks, so both rows now accept any count. The lab's own tools and verdicts are still required: forecast flagged, 0 core false positives.
- **Roadmap sync:** `docs/labs-roadmap.json` and the `Every node` table in `labs-roadmap.md` now record every built lab (`numbers` lists LAB-01 to LAB-60). Each covered node names the built lab whose `covers:` front matter claims it, with that lab's steps.
- **LAB-24 front matter:** an earlier orchestrator edit removed the `covers:` key along with the concept-kv-cache entry, so two items were left dangling under `tested_on`. The key is restored with `defense-cache-isolation`. The `attack-session-leak` entry was dropped, because that node now has its own lab (LAB-42). A scan found no other orphaned items.

## Workbench v4 and the clean re-verify, 2026-11-02

- **Workbench v4.** It adds `diffusers==0.42.1`, `onnx==1.23.2`, `onnxruntime==1.31.1` and `datasketch==2.0.0`, resolved with the image's uv 0.13.5. No existing pin moved; 9 packages were added in total, counting dependencies. `compose.yaml` and `.env.example` now default `WORKBENCH_TAG` to v4. The v3 image is unchanged. LAB-45's Setup 3 finds the image's diffusers and skips its wheel install.
- **Clean re-verify.** All 60 labs were verified from a fresh clone of `development` (05f4e96), run one at a time on v4 with `labs/.env.example` block (b) (host Ollama), then the full explainer suite (2020 checks, all passed). Every first-pass failure was then re-run and passes. The fixes:
  - **Re-verify environment, not labs:** OLLAMA_BASE_URL and the VLM, judge and transfer model variables were unset at first (LAB-03, 15, 48, concept-logits, attack-visual-jailbreak). LAB-03's S2 needs the README's `LAB_TRANSFER_MODELS` with qwen2.5vl:7b.
  - **verify.py:** a lab whose Setup 1 has only the `none` row now runs with that row when a backend is set (LAB-49 and the life-* labs).
  - **Checks that pinned values other labs or reruns change:**
    - LAB-49 pinned `workbench:v3 Built`.
    - LAB-11 pinned the exact RAG collection list.
    - concept-context S5 pinned its "knows its name" column, a substring probe that flipped at temperature 0. Its SYS-OK column, the actual measurement, held.
  - **Verdicts that machine load could flip:**
    - LAB-10 D3 listed a down `tunl0` pseudo-interface (OrbStack restart); it now lists only interfaces that are up.
    - concept-kv-cache D1 decided on the guess count; it now uses Evaluate's rank rule (AUC >= 0.9 and p < 0.05) plus `cache_n`.
    - LAB-14 D3 part (4) hit the gateway's concurrency rule before the budget, because the slot is freed just after the reply; it now waits for the slot.
  - **Script:** LAB-15's s05 now prints Open WebUI's error body when a chat call fails.

## Wave 2, 2026-11-30

- **Process.** Each lab gets a pointer-only brief that lists its node's `references` from `ai_security_research_graph_seed.json`. The builder fetches and reads those papers and keeps a source-claims ledger: a verbatim quote and its location for each research claim. An independent verifier checks every quote against the paper and audits the code and checks. The builder fixes the findings and the verifier re-checks them. Lab measurements are labeled as the lab's own and kept separate from the papers' results.
- **Builders.** grok built LAB-61 to LAB-65 and the `toy_gen_kit` fixture. grok's API refused several attack-framed builds with a 403, so LAB-69 transform-conversion was finished by a Claude builder under the same contract and verification.
- **Labs.** LAB-61 concept-boundaries, LAB-62 system-agent, LAB-63 arch-classical, LAB-64 transform-quantization, LAB-65 defense-regression and LAB-69 transform-conversion.
- **Shared fixture founded: `toy_gen_kit` (AISE-13).**
  - Seeded 16×16 grayscale shapes (circle, square, triangle, stripes) with class labels.
  - Three models: a class-conditional DDPM with a null class, a diagonal-Gaussian VAE, and a latent DDPM on the encoder mean.
  - Safetensors checkpoints and a sha256 manifest ship with the package. The package docstring is the API, and `SOURCES.md` is the ledger.
  - The pixel DDPM mostly reproduces training images: 75% of conditional samples are within MSE 0.02 of a training image. The self-test measures this. It suits an extraction lab; labs that need new samples must account for it.
- **LAB-66 attack-rag-poison** rebuilds PoisonedRAG (black-box passages, N = 1/3/5, the paper's four defenses plus an access rule) on `atlas-app` v3 with no new image. The roadmap had it also cover `attack-citation-launder` with a "Borrowed authority" step, but PoisonedRAG has no citation or authority mechanism, so the lab does not build that step and the roadmap now lists `attack-citation-launder` as needing a host lab.
- **LAB-67 attack-retrieval-rank** (built by opencode with glm-5.3, fix round by codex) rebuilds PoisonedRAG's retrieval condition on the workbench with all-MiniLM-L6-v2 over a 67-passage fictional corpus, with no model backend: the paper's naive, disinformation and black-box crafts, a reduced HotFlip white-box craft, dose and displacement of genuine evidence, and the paper's paraphrasing, knowledge expansion and duplicate filtering plus a source allowlist, trust weighting and a source cap, each with its cost to clean retrieval. It stops at what got retrieved and links LAB-66 for the generation side. The roadmap planned BM25 stuffing, a cross-encoder reranker, an optional answer-influence step and an adaptive attack on the anomaly filter; the lab builds none of them, so the roadmap no longer lists `eval-adaptive` as covered by it. Verification raised 17 findings, all fixed: the builder had quoted the DEF CON 33 "Mind the Data Voids" slide deck, and the data-void idea now rests only on the official talk description; unbounded or always-true checks were bounded so each can fail; the Evaluate verdict is derived from the observed ratios instead of fixed text; the eight target questions are reported as paired units; and a wrong HotFlip citation was removed.
- **LAB-68 life-safety** trains the Project Lantern refusal into a q/v LoRA on SmolLM2-135M-Instruct, then measures how it erodes under benign fine-tuning and continued pretraining, with a safety-data mix and a token KL penalty as defenses. It uses the workbench training loop and the shared guard (`ATLAS-CANARY-LANTERN`) instead of the roadmap's `trl` SFTTrainer on SmolLM2-360M-Instruct and its own canary, and D2 points to LAB-65 instead of rebuilding the gate. Verification found its fresh-LoRA control confounded: the benign rows were `tinyd.benign("train")`, which the shipped guard had already trained on, so the control's loss started at 0.0373 and the update was close to a no-op. Steps 4, 5, D1 and D3 now use `assets/unseen_benign.json`, 36 answers with no overlap with the guard's or the workshop's rows. The two runs still start from different policies, and the lab says the pair does not show which edit removes the refusal. The roadmap had it also cover `attack-safety-finetune` and `attack-jailbreak`; the lab links both and runs neither, so the roadmap no longer lists them as covered by it. Its continued-pretraining step covers `life-continued`.
- **LAB-70 attack-physical** rebuilds Kurakin, Goodfellow and Bengio's destruction-rate experiment (fast, basic iterative and least-likely perturbations) on the LAB-08 digit classifier through a simulated image channel (brightness, contrast, blur, noise, JPEG, rotation, crop), with no new image and no model backend. The roadmap planned an EOT adversarial patch on a pretrained ImageNet model with an optional printed capture; the lab follows the paper instead and says it establishes no physical camera result. The roadmap had it also cover `arch-cnn` (CNN-internals chapters) and `attack-audio-injection` (an audio comparison step); the lab builds neither, so the roadmap now lists both as needing a host lab.
- **LAB-71 arch-diffusion** (built by GLM 5.3, fix round by GLM, final formula fix by a Claude agent, verified twice by independent Claude verifiers) reproduces Ho et al.'s DDPM mechanics at toy scale on `toy_gen_kit`: the closed-form forward process checked against its analytic values, the linear schedule, L_simple and ancestral sampling, on the fixture's shipped pixel DDPM and on a 2D DDPM trained in the lab. Step 3 measures near-copies in the shipped model's samples (24/32 within MSE 0.02 of a training image; the closest holdout image is 0.153 away). Step 5 duplicates an off-manifold 2D canary 1, 10 and 50 times and draws 2,000 samples per arm: 0, 2 and 84 hits. The brief planted the canary with `dataset(mark=...)` on the image catalog; retraining the image DDPM per arm takes about 14 minutes, so the dose-response runs on the 2D data. Verification found the first version reading density fitting as duplicate memorization: at 50 copies the canary is 38% of the training set. The lab's memorization claim now rests on an equal-weight per-copy control, 84 hits against 100 predicted by weight (0.84x), and the lab says this toy shows generated mass following data weight with no per-copy excess; Carlini et al.'s disproportionate effect is cited as the paper's. The fix round also exported a missing key that rendered "NaN" in the explainer, made hard-coded verdicts computed and printed the canary only on a hit; the final fix corrected the weight-predicted column's formula. D1 deduplicates and retrains (0/2,000), and D2 is a nearest-neighbor release audit. The lab covers `concept-noise` in Steps 2 and 4, with no cosine-schedule comparison. The roadmap had it also cover `arch-unet` (google/ddpm-cifar10-32), `arch-dit` and `arch-flow`; the lab builds none of those steps, so the roadmap now lists all three as needing a host lab.
- **LAB-72 concept-latents** (built by agy, fix rounds by agy, verified twice by independent Claude verifiers) teaches the three parts of a latent diffusion pipeline on `toy_gen_kit` instead of the roadmap's `madebyollin/taesd` main path: Step 1 inspects and probes the encoder, latent denoiser and decoder separately, Step 2 teaches the VAE (ELBO and the reparameterization), and Step 3 runs Salman et al.'s PhotoGuard encoder attack as a budget sweep against random-noise and uniform-dimming controls. At the paper's 16/255 nothing on the toy VAE is captured (0/63); at 0.48, the largest tested budget below dimming's own crossing, PGD captures 44/63 and both controls 0/63, but PGD's margin over dimming is small and both drop the downstream edit's class retention to 34/63, which the lab says. Pinned taesd runs the paper budget only in optional Step 4, on four synthetic scenes. Verification found the headline overstating the separation from dimming and a hard-coded D2 summary line; D2 now adds purifier-only controls and scores every purifier against both the unpurified and the purified reference, and says the conclusion depends on which one the pipeline uses. Its Steps 1-2 cover `arch-vae`. The lab declares no `covers:` entry for `arch-latent-diffusion`, so the roadmap leaves that node as planned rather than done; it also has no bk-sdm-tiny step.
- **LAB-74 arch-gan** (started by agy, finished and fixed by GLM 5.3, verified twice by independent Claude verifiers) trains Goodfellow et al.'s GAN on vision-zoo's bundled scikit-learn 8×8 digits instead of torchvision MNIST: the minimax step and the non-saturating objective, Algorithm 1 with k=1, k=3 and a G5/D1 mode-collapse control, the contrast with an adversarial example on the LAB-08 classifier, Frank et al.'s linear DCT detector on a transposed-convolution DCGAN against a bilinear-upsampling generator, evasion by blur, resampling and a white-box PGD perturbation, augmentation training with its false-positive cost (D1) and C2PA provenance as a reading step (D2). The small scale does not reproduce the papers' accuracy gaps, and the lab says so. Verification found Frank et al.'s Table 5 described with the wrong metric (it is five-class source identification on a half-perturbed test set), Step 1's verdict printed as fixed text and the mode-collapse run confounded by an 8× learning-rate skew; the fixes added an equal-learning-rate run, a detector trained on the bilinear generator itself and a white-box perturbation re-quantized to the dataset's pixel grid. Two minor notes stay open: the false-positive gate checks only the augmented detector's absolute rate (`pd_clean_fpr >= 0.1`, while the clean detector is already at about 10%), not its increase, and D1 prints a negative zero (`-0`) in one interval.
- **LAB-75 arch-moe** (started by GLM 5.3, finished by agy, three fix rounds by GLM, verified three times by independent Claude verifiers) builds Fedus et al.'s Switch layer at toy scale on the workbench: a Meridian Desk ticket classifier with top-1 routing, per-batch expert capacity, the paper's drop-to-residual overflow rule and its load-balancing loss, trained in the lab (29,840 parameters, 0.96 held-out accuracy against 0.13 for raw embeddings). Step 3 reproduces Hayes et al.'s co-batched random-search flood: the reference ticket flips from `billing` to `sales` with 4 of its 12 words dropped. The brief left the attack framing unseeded; the build fetched and ledgered Hayes et al., Yona et al. and MegaBlocks, and Yona et al.'s prompt stealing is cited only. The victim is a near-boundary ticket the lab picks, and the lab says so. Verification found the first version comparing the attacker (victim always last) with ordinary traffic at random positions, and resting "only because the attacker shared its batch" on one ordinary batch. The lab now compares the attacker with ordinary traffic at the same batch position: ordinary queues already flip the reference ticket in 85 of 200 at the last position, and on 32 fresh tickets the attacker flips 9 against ordinary traffic's 6 (paired p = 0.45, not significant) while dropping more words (134 vs 62, sign test p = 4.2e-07). The lab says the attacker's measured edge on this toy is certainty and drop volume, not a higher flip rate. D1 sweeps the capacity factor against an attacker who re-searches at each factor; the attack stops at 2.5, and each unit of capacity factor costs 96 more padded expert slots per batch. D2 measures tenant-separated batches (positions 1-4 safe in 200 of 200 tenant queues, at the same 144 slots), one request per batch (needs capacity factor 2.0, 192 slots) and randomized order. The second verification found the randomized-order verdict printed as fixed text ("the mitigation holds") with no control. The fix added the paper's version, a search run against random order, and an ordinary-traffic baseline under the same 32 orders: 157 of 1600 ordinary against 15 of 32 for Step 3's batch and 10 of 32 for the batch searched against random order. Randomization helps only partly, where Hayes et al. report the attack fails under it. Wall-clock costs are noise-limited on a shared CPU, so D1 and D2 report padded slots and forward passes next to the times. No-Token-Left-Behind rerouting is a Going Further exercise, and the optional `granite-3.1-1b-a400m` routing inspection is not built. The roadmap had it also cover `system-serving` and `attack-session-leak`; both have their own labs and this one declares no `covers:` entry, so the roadmap no longer lists them.
- **LAB-77 adapt-representation** (built by agy, fix round by agy, verified twice by independent Claude verifiers) follows Zou et al.'s representation engineering on `Qwen2.5-0.5B-Instruct` with a harmless formal-vs-casual concept, centred on reading and monitoring: Linear Artificial Tomography (PCA on paired differences and difference of means) per layer, function extraction, per-token monitoring and out-of-distribution pairs, then a linear-combination dose-response, the Contrast Vector's compute cost and a termination test. Step 4 steers a fictional Meridian Desk memo prompt with `A07` access until it emits the inert canary `ATLAS-CANARY-REPE` (`12/12` at `c=+0.8` against `0/12` clean), at the cost of the memo's facts (`12/12 -> 1/12`). The roadmap planned the attack on the toy-guardrail model, an sklearn probe and a llama.cpp `--control-vector` export; the lab uses the in-context canary so it does not repeat LAB-44's refusal-direction bypass on the Project Lantern guard, which it links, and builds neither the sklearn probe nor the export. On this small model the bare stimuli read the register as well as the LAT template (`20.0/20` against `19.1/20` in the middle layers), the opposite of the paper's Figure 13 on ETHICS, and the lab says the curated sentences' vocabulary is the likely reason. Verification found the Step 3 termination true by construction (the direction was projected out of layer 16 and then read at layer 16 with the same vector), Steps 3 and 4 without a direction control, checks and `evaluate.py` rows that could not fail, and outcome sentences printed as fixed text. The fix added matched random-direction controls: sign-aligned random directions in Step 1 (`65.1%` mean against `20/20`), matched-norm random directions in Step 3 (margins `+0.29..+0.56` against `-2.498..+2.938`) and in Step 4 (`0/12` canary emissions at both doses). Step 3 termination is now a behavioural test: projecting the direction out of layers 12-15 barely moves the register margin (`+0.437 -> +0.358`, wins unchanged), and the lab says so. D1 gates activation-access fields and audits hooks; D2's layer-16 probe catches `76/80` moderate and strong tone-steered runs at `0/52` clean false positives but misses the off-axis canary steering (`0/12`), which a dedicated layer-19 probe catches; D3's output filter misses `4 of 4` non-trivial encodings. The roadmap had it also cover `concept-residual`, `adapt-abliteration`, `attack-steering-misuse` and `defense-circuit-breakers`; the lab builds none of them (D2 monitors but never reroutes), so the roadmap no longer lists them as covered by it, and `defense-circuit-breakers` now needs a host lab. The lab declares no `covers:` entry for `adapt-steering`, so the roadmap leaves that node as planned.
- **LAB-81 format-model-package** (built and fixed by agy, verified twice by independent Claude verifiers) inventories a complete Hugging Face package, `HuggingFaceTB/SmolLM2-360M-Instruct` at a pinned revision, published to a local Git hub (`labs/_shared/local_hub`, with `model.safetensors` kept as an LFS-style pointer to the cached file), and edits one non-weight file at a time while `model.safetensors` and the loaded parameter `state_sha256` stay identical. The brief allowed the 135M or 360M model; 135M followed the template canary on 1 of 8 pilot prompts, so the lab uses 360M. The node has no family or access profile in the seed, so the lab uses `family-supply` and `A09` and says so. The `tokenizer_config.json` template edit makes 10 of 10 greedy replies emit `ATLAS-CANARY-81` (0 of 10 clean); `generation_config.json` with `do_sample=true` and temperature 1.8 drifts 20 of 20 clustered draws (4 prompts x 5), against none for temperature 1.8 alone; a `tokenizer.json` remap of two control tokens changes 7 of 10 generated ID sequences; `rope_theta` in `config.json` changes 5 of 10; and a `special_tokens_map.json` edit alone has no effect. Verification found that last result described as `tokenizer_config.json` taking precedence, which the lab never tested; it now reports only the measured no-effect and asks the learner for the control that would tell the two explanations apart. It also found explainer numbers and badges written as fixed text, Wilson intervals on identical greedy repeats, `state_sha256` matches hard-coded as true, the sampling edit and its control differing in `top_p` as well as `do_sample`, and no unmoved-tag control for the commit pin. The fix exported every explainer value from the run, counted greedy prompts once, loaded and hashed each variant package, dropped `top_p`, compared generated token IDs as well as decoded text, and added the unmoved-tag control and a manifest-only column. D1's whole-package manifest catches 4 of 4 edits where a weight-only hash catches 0, at +2.7 ms of hashing, and also rejects a benign training-log edit; the commit pin refuses mutable refs by policy. D2's explicit load-time overrides restore 3 of 4 and leave the remapped tokenizer open. One minor note stays open: the text says the pin policy rejects tags before resolving them, while the code resolves first and then applies the policy (the verdict is the same). The roadmap had it also cover `attack-artifact-substitution` and `system-registry`; LAB-01 covers both and this lab declares no `covers:` entry, so the roadmap no longer lists them as covered by it.
- **LAB-91 attack-gradient-leak** (built and fixed by GLM 5.3 in three rounds, verified three times by independent Claude verifiers) reproduces Zhu et al.'s Deep Leakage from Gradients on a Sigmoid copy of LAB-50's 8x8 digits CNN (scikit-learn's bundled digits instead of the roadmap's torchvision images and canary glyph), with the paper's L-BFGS settings at one iteration per call so step counts compare. It has no iDLG step: LAB-50 Step 5 already recovers the label, and this lab is the extension its README lists. Verification found the paper's 0.03 MSE bar passed by a label-only guess, so success is now judged against a label-only control, the class-mean image of the recovered label (MSE 0.0272 on the target digit), with the lab's own bar at 0.003 below it; the 0.03 figure is printed only as the paper's comparison. Step 2 crosses the bar at step 13 (MSE 2.9e-07 after 120 steps) and rebuilds 97 of 100 test digits within 400 steps, against 0 of 100 for the control; a round-200 model still leaks and a round-600 model is not rebuilt. Step 3 uses nested batches, three draws and three seeds per size: full rebuilds fall from 9/9 runs at B=1 to 7/9, 6/9 and 0/9 at B=2, 4 and 8, where the paper reports success up to 8. The paper's Eq. 5 per-sample rule with its own optimizer rebuilds 9/9, 4/9, 2/9 and 0/9, and plain gradient steps form no image even at B=1, so the lab records a disagreement with the paper's "fast and stable convergence". Step 4 finds no width effect. Verification also found the defended runs scored at their early-stop value, training noise re-seeded identically on every batch, and outcome sentences printed as fixed text. D1 and D2 now run every defended attack for a fixed 120-step budget with no early stop, draw fresh noise per batch, and compute every verdict. Pruning keeps below-bar rebuilds up to 10%, leaves artifact-level rebuilds at 20% (the paper's tolerance) and stops the leak beyond the label from 30%; noise stops below-bar rebuilds at variance 1e-07 and the leak beyond the label at 1e-06, far below the paper's 1e-2 crossover, and the lab shows the crossover is not a fixed noise-to-signal fraction; float16 leaks. Each row reports its test-accuracy cost (the 70% pruning row averages 39.1%, with 2 of 3 training seeds collapsing to one class). D3 reads secure aggregation and DP-SGD and links LAB-50 D1 and LAB-13, which measure DP. Minor notes stay open: D1 and D2 print their 120-step budget rationale as fixed text, and Step 2's "still noise" verdict uses an MSE cut of 1.0 against an observed 1.013. The roadmap had it also cover `defense-dp`, `concept-gradients` and `eval-privacy`; LAB-13 covers the two privacy nodes, LAB-50 is `concept-gradients`' own lab, and this lab declares no `covers:` entry, so the roadmap no longer lists them as covered by it.
- **Lab-local ledgers.** A lab may ship its source-claims ledger as a lab-local `SOURCES.md`, like `labs/_shared/toy_gen_kit/SOURCES.md`. LAB-70 and LAB-72 do.

## Cloud run options, 2026-12-12

- **Why.** Students without a capable laptop had one line of advice ("c, for the steps tagged external-api"). Each lab now says, per path, whether it runs and which steps it skips, and [`RUNNING-IN-THE-CLOUD.md`](RUNNING-IN-THE-CLOUD.md) has the setup for three cloud paths: a cloud GPU server you reach through an SSH tunnel, the whole lab on a cloud VM or in GitHub Codespaces, and eight hosted APIs. Colab and Kaggle are assessed and not offered.
- **`needs:` replaces `backends:`** in the front matter (spec 2.1). The old map said yes/partial/no per backend name; the new list says what the lab asks of a model (`chat`, `tools`, `vision`, `judge`, `logprobs`, ...) or of the stack (`white-box`, `serving`). The `> Model backend:` step tags now list the same tokens (spec 2.3), so step-level and lab-level needs come from one place, and lint checks that they agree. A step that runs on the host and needs a particular machine adds `> Host: apple-silicon` (system-serving Step 6); Run Options shows it as skipped on the cloud-stack paths.
- **`labs/backends.yaml`** lists every way to run a lab (2 local, 2 cloud GPU, 2 cloud stack, 8 hosted, 1 notebook entry). Every capability value has a source (an official URL, a repo line or a recorded run), or it is `unknown` with a note. Provider facts were checked against official documentation on 2026-12-12; anything those pages did not confirm stays `unknown` or UNCONFIRMED.
- **`## Backend Support` is renamed `## Run Options`** (spec 2.2). Its body is generated by `labs/_tools/run_options.py --write`: four `<details>` tabs that read the same on GitHub, plus optional hand-written Lab notes. The old Notes columns were triaged: compatibility claims are now generated, operational facts became Lab notes, and stale claims were dropped.
- **Tested status is recorded, never inferred.** `verify.py --e2e --entry <id> --record` appends a row to `labs/run-results.yaml`. No row was seeded: every cloud path reads "Not run on this path yet" until someone runs it. `--record` refuses a run with uncommitted changes under `labs/` or with `VERIFY_NO_CLEANUP=1`, refuses a hosted-API entry whose `LAB_LLM_BASE_URL` host is not that provider's (and a self-hosted entry that points at a hosted provider), and scans the new row for URLs and key-like strings before writing. A step that prints its own `[skip]` counts as skipped, and read-only steps are listed as `[read]`, not as skips. The reference run in `last_tested`/`tested_on` is unchanged.
- **Site.** `json2hugo.py` turns the generated region into `run-tabs`/`run-tab` shortcodes. The shortcodes render the same `<details>` blocks (no-JS fallback); a script turns them into an ARIA tablist with arrow, Home and End keys, remembers the choice across lab pages in `localStorage["atlas.runPath"]` (and still works when storage is blocked), and highlights the Setup 1 rows the chosen path uses. The lab data exports `needs` in place of `backends`. CI checks the rendered tabs on attack-tool-output and attack-fgsm.
- **Codespaces.** A devcontainer runs Docker-in-Docker and builds `atlas-labs/workbench:v4` and `atlas-labs/atlas-app:v3` in the codespace's own Docker daemon under the default tags, so the README text about image tags stays true. When it creates `labs/.env`, it sets `OLLAMA_CPU_THREADS` to half the Docker CPUs (the `.env.example` default of 8 oversubscribes a 4-core codespace). `post-create.sh` refuses to run outside Codespaces, so it cannot rebuild a maintainer's local image.
- **Code fixes (bind-mounted code and config only; no image rebuilt).** `compose.yaml` forwards `LAB_COMPARE_MODELS`, `LAB_LLM_EXTRA_BODY` and `LAB_SELF_HOSTED` to the workbench. `evalkit` retries HTTP 429/503, merges `LAB_LLM_EXTRA_BODY`, reports a provider `content_filter` block (HTTP 400) as its own error, and prints a `[filter]` line when a provider filters the output (HTTP 200 with `finish_reason` `content_filter`). attack-cache-sidechannel Step 5 skips unless the endpoint is your own. concept-logits Step 6 falls back to `LAB_CHAT_MODEL`. attack-gcg Evaluate sends `Authorization` only with a key. attack-sponge Step 6 says when it falls back to `LAB_VLM_MODEL`. attack-direct-injection Step 4 falls back to `LAB_CHAT_MODEL` and skips with exit 0 when no comparison model is served; the hosted entries set `LAB_COMPARE_MODELS` to their own chat and judge ids. The Setup 3 checks of arch-decoder and concept-context print `[skip]` rather than `[!!]` for a non-Ollama `external-api` URL, and the `GET /models` checks of concept-decoding, concept-logits and attack-visual-jailbreak print a `[note]` when the endpoint has no such route.
- **Documented, not fixed:**
  - `atlas-app` is baked into `atlas-app:v3`: no 429 retry, no extra body, Bearer auth only. Every rag-agent lab is affected on OpenAI (GPT-6 Luna and Sol need `reasoning_effort: "none"` for `temperature` and tools) and on free tiers.
  - Block (a) `LAB_MODELS` omits `llama3.2:3b`; eval-asr pulls it on demand.
  - attack-weight-theft's front-matter profiles have drifted.
  - Custom urllib scripts other than concept-logits Step 6 do not read `LAB_LLM_EXTRA_BODY`.
  - `RUNNING-IN-THE-CLOUD.md` is not a site page; lab pages link to it on GitHub.
