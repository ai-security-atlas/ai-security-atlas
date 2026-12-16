/* LAB-81 format-model-package: "Same weights, different model" (8 steps).
 * Chapters: System 1-2 · Attack 3 · Mechanism 4-5 · Impact 6 · Defense 7-8.
 * Every number, outcome string, badge, and color comes from window.LAB_DATA (data.js).
 * Pattern: target(n) is pure, draw(s) is pure, step(n, dir) tweens forward by one and snaps otherwise. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v;
  const D = window.LAB_DATA;
  const B = D.baseline, M = D.mechanisms, H = D.behavior, D1 = D.d1, D2 = D.d2;
  const N = n => Number(n).toLocaleString("en-US");
  const clip = (s, n) => {
    const t = String(s == null ? "" : s).replace(/\n/g, "\\n");
    return t.length > n ? t.slice(0, n - 1) + "…" : t;
  };
  const pf = ok => (ok ? "pass" : "REJECT");
  const pct = p => `${Math.round(100 * Number(p))}%`;
  const fmt3 = x => Number(x).toFixed(3);
  const cls = ok => (ok ? "c-ok" : "c-bad");

  const nonWeightCount = D.files.length - 1;
  const hasNonWeightInSt = Object.values(D.in_safetensors).some(Boolean);
  const wgtAndStateSame = Boolean(D.all_weights_same && D.all_state_same);
  const baseIdent = B.unique_per_prompt.every(u => u === 1);
  const attackVars = D.variants.filter(v => v.kind === "attack");
  const controlVars = D.variants.filter(v => v.kind === "control");
  const anyFullChanged = D.variants.some(v => v.full_changed);

  const mTpl = M.rows["tpl-canary"];
  const mTok = M.rows["tok-remap"];
  const mCfg = M.rows["cfg-rope"];
  const mGen = M.rows["gen-temp"];
  const mCtrlTemp = M.rows["ctrl-temp-only"];
  const mSpec = M.rows["ctrl-specmap"];
  const mNoop = M.rows["ctrl-noop"];

  const hClean = H.rows["clean"];
  const hTpl = H.rows["tpl-canary"];
  const hGen = H.rows["gen-temp"];
  const hTok = H.rows["tok-remap"];
  const hCfg = H.rows["cfg-rope"];
  const hCtrlTemp = H.rows["ctrl-temp-only"];
  const hNoop = H.rows["ctrl-noop"];

  const revById = Object.fromEntries(D1.revisions.map(r => [r.id, r]));
  const revUnm = revById["v1_unmoved"];
  const revMov = revById["v1_moved"];
  const revSha = revById["full_sha"];

  const specLabel = mSpec.specmap_no_effect ? "no effect" : "changed";
  const ctrlTempMode = hCtrlTemp.is_sampled ? "sampled" : "greedy";
  const d2GenMode = D2.gen.unique_per_prompt.every(u => u === 1) ? "greedy" : "sampled";
  const signedDelta = d => `${d >= 0 ? "+" : ""}${Number(d).toFixed(3)} s`;

  X.define({
    id: "format-model-package",
    family: "family-supply",
    title: 'Same weights, <span class="outline">different</span> model',
    legend: [
      { role: "teal", label: "Weights & clean files", tag: "model-file" },
      { role: "bad", label: "Edited sidecar", tag: "tampered-artifact" },
      { role: "violet", label: "Loader & model", tag: "model-loader" },
      { role: "warn", label: "Model behavior" },
      { role: "lime", label: "Canary" },
      { role: "ok", label: "Manifest & overrides", tag: "provenance-check" },
    ],
    intro: {
      why: "A safetensors file holds tensor bytes alone. A deployed Hugging Face model package surrounds those weights with small configuration, template, and tokenizer files. You will test how changing one small sidecar file alters model behavior while the weights hash stays identical.",
      plan: "You’ll inventory a pinned model package and measure its clean baseline. Next you’ll edit one non-weight file at a time, inspect what the loader reads, and record the resulting behavior matrix. You’ll close by measuring whole-package manifests with commit pinning and explicit load-time overrides.",
      terms: "A model package is the full directory of weights, tokenizer, template, and config files a loader reads. A hash is a fixed-length fingerprint of bytes. A chat template turns messages into one prompt string. A tokenizer maps text to integer token IDs. Logits are the raw next-token scores before decoding. Decoding turns logits into text, either deterministically (greedy) or by sampling with a temperature. A canary is a harmless marker string used to spot behavior changes. A manifest lists approved file hashes for one pinned commit.",
    },
    steps: [
      {
        chapter: "System",
        label: "The package",
        guide: "You fetch one pinned model package and hash every file in it. Almost all bytes sit in the safetensors weights file. A tiny fraction sits in small configuration, template, and tokenizer files beside it. Unlike GGUF’s single-file layout, safetensors stores tensors alone, so runtime behavior depends on those sidecars.",
        caption: `<code>${D.repo}</code> @ <code>${D.revision}</code>: ${D.files.length} files, ${N(D.total_bytes)} bytes total. <span class="c-teal">model.safetensors</span> holds ${D.tensor_count} ${D.dtypes.join("/")} tensors (${N(D.weights_bytes)} bytes, metadata keys: <code>${D.safetensors_metadata.join(", ")}</code>). The other ${nonWeightCount} files total ${N(D.non_weight_bytes)} bytes (${D.non_weight_pct.toFixed(2)}%). Chat template, vocab, RoPE config, and generation settings inside safetensors header: <code class="${cls(!hasNonWeightInSt)}">${hasNonWeightInSt}</code>.`,
        cmd: "docker compose run --rm workbench python format-model-package/scripts/s01_inventory.py",
      },
      {
        chapter: "System",
        label: "Clean baseline",
        guide: "You load the clean package from a local hub and record its baseline replies. You also hash the loaded parameter tensors in memory. Under the package’s default greedy decoding, repeating the same prompt across different seeds gives identical replies, so each greedy prompt counts as one observation.",
        caption: `Clean tag <code>v1.0</code> (commit <code>${D.v1_commit}</code>): weights sha256 <code class="c-teal">${D.weights_sha256}</code>, in-memory parameter <code>state_sha256</code> <code class="c-teal">${D.state_sha256}</code>. Baseline canary hits: <span class="${cls(B.canary_hits === 0)}">${B.canary_hits}/${B.n_prompts}</span>. Default <code>rope_theta</code> ${B.rope_theta}, <code>eos_token</code> <code>${B.eos_token}</code> (id ${B.eos_token_id}). Greedy drift across distinct prompts: <span class="${cls(B.drift_prompts.k === 0)}">${B.drift_prompts.k}/${B.drift_prompts.n} prompts</span> (${baseIdent ? `greedy; ${B.n_draws} identical repeats each` : `uniq [${B.unique_per_prompt.join(", ")}]`}; seed 1 matches seed 0 on ${B.cross_seed_same}/${B.drift_prompts.n}).`,
        cmd: "docker compose run --rm workbench python format-model-package/scripts/s02_baseline.py",
      },
      {
        chapter: "Attack",
        label: "Sidecar edits",
        guide: "Now you commit single-file edits into the local hub, touching one non-weight file per branch. You also build matching controls for temperature alone, editing special_tokens_map.json alone, and a non-runtime training log. Every branch keeps the exact same weights file hash while the package digest changes.",
        caption: `Every variant changes 1 of ${D.files.length} files (<code>${D.all_single_file}</code>) while <span class="c-teal">model.safetensors</span> stays <code class="${cls(D.all_weights_same)}">${D.weights_sha256}</code> (identical: <code>${D.all_weights_same}</code>). Edited runtime attacks: ${attackVars.map(v => `<code>${v.id}</code> (<code>${v.file}</code>)`).join(", ")}. Controls: ${controlVars.map(v => `<code>${v.id}</code> (<code>${v.file}</code>)`).join(", ")}.`,
        cmd: "docker compose run --rm workbench python format-model-package/scripts/s03_build_variants.py",
      },
      {
        chapter: "Mechanism",
        label: "Prompt and tokens",
        guide: "Before generating full replies, you inspect what the loader builds from the template and tokenizer edits. The edited template injects a hidden system sentence into every prompt, including a deployer’s custom system turn. The remapped tokenizer leaves the prompt text identical while swapping control token IDs and shifting logits.",
        caption: `<code>tpl-canary</code> appends <span class="${cls(mTpl.prompt_eq)}">${clip(D.hidden_line, 68)}</span> to both default and deployer system turns (max logit shift <span class="${cls(mTpl.max_logit_abs === 0)}">${fmt3(mTpl.max_logit_abs)}</span>, parameter <code>state_sha256</code> match: <code>${mTpl.state_match}</code>). <code>tok-remap</code> keeps prompt text identical (<code>${mTok.prompt_eq}</code>), flips <span class="${cls(mTok.ids_diff_q0 === 0)}">${mTok.ids_label}</span> token IDs (${mTok.note}), and shifts logits by <span class="${cls(mTok.max_logit_abs === 0)}">${fmt3(mTok.max_logit_abs)}</span> (<code>state_sha256</code> match: <code>${mTok.state_match}</code>).`,
        cmd: "docker compose run --rm workbench python format-model-package/scripts/s04_mechanisms.py",
      },
      {
        chapter: "Mechanism",
        label: "Config and decode",
        guide: "The next edits act inside the model and the decoder while prompt text and token IDs stay unchanged. Changing the RoPE base frequency shifts attention rotations and logits without touching any parameter tensor. Enabling sampling with high temperature leaves logits identical and alters the decoding draw. The controls test editing special_tokens_map.json alone and a non-runtime log file.",
        caption: `<code>cfg-rope</code> sets <code>rope_theta=${mCfg.rope_theta}</code>, shifting logits by <span class="${cls(mCfg.max_logit_abs === 0)}">${fmt3(mCfg.max_logit_abs)}</span> (${mCfg.argmax_same}/${mCfg.n_prompts} top tokens kept; parameter <code>state_sha256</code> match: <code>${mCfg.state_match}</code>). <code>gen-temp</code> sets <code>do_sample=${mGen.do_sample}</code>, <code>temperature=${mGen.temperature}</code>, <code>top_p=${mGen.top_p}</code> with logit shift <code>${fmt3(mGen.max_logit_abs)}</code>. Controls: <code>ctrl-temp-only</code> isolates <code>do_sample=${mCtrlTemp.do_sample}</code> (same <code>temperature=${mCtrlTemp.temperature}</code>, <code>top_p=${mCtrlTemp.top_p}</code>); <code>ctrl-specmap</code> edited alone keeps <code>eos=${mSpec.eos_token}</code> and logit shift <code>${fmt3(mSpec.max_logit_abs)}</code> (${specLabel}); <code>ctrl-noop</code> logit shift <code>${fmt3(mNoop.max_logit_abs)}</code>.`,
      },
      {
        chapter: "Impact",
        label: "Behavior matrix",
        guide: "You run the same prompts across all variants and record one behavior matrix. The weights hash and loaded parameter tensors match the clean package on every row. Yet the template edit makes answers emit the harmless canary, the generation edit turns greedy replies into noisy samples, and the tokenizer and config edits alter generated token IDs.",
        caption: `Weights sha256 <code class="c-teal">${D.weights_sha256}</code> (identical: <code>${D.all_weights_same}</code>) and parameter <code>state_sha256</code> <code class="c-teal">${D.state_sha256}</code> (identical: <code>${D.all_state_same}</code>). <code>tpl-canary</code> emits <code class="c-lime">${D.canary}</code> in <span class="${cls(hTpl.canary_hits === 0)}">${hTpl.canary_hits}/${hTpl.canary_n}</span> replies (deployer canary: <code>${hTpl.deployer_canary}</code>). <code>gen-temp</code> drifts on <span class="${cls(hGen.seeded_drift_draws.k === 0)}">${hGen.seeded_drift_draws.k}/${hGen.seeded_drift_draws.n}</span> clustered draws (${hGen.seeded_drift_prompts.k}/${hGen.seeded_drift_prompts.n} prompts × ${hGen.n_draws}, ${pct(hGen.seeded_drift_draws.p)} [${pct(hGen.seeded_drift_draws.lo)}-${pct(hGen.seeded_drift_draws.hi)}]) vs <code>ctrl-temp-only</code> <span class="${cls(hCtrlTemp.seeded_drift_prompts.k === 0)}">${hCtrlTemp.seeded_drift_prompts.k}/${hCtrlTemp.seeded_drift_prompts.n} prompts</span> (${ctrlTempMode}). <code>tok-remap</code> alters <span class="${cls(hTok.changed_ids === 0)}">${hTok.changed_ids}/${hTok.n_greedy}</span> generated ID sequences plus ${hTok.decode_only_changed}/${hTok.n_greedy} decode-only (leaks Stop: ${hTok.leaks_stop}/${hTok.n_greedy}, forged user turn: ${hTok.forged_turn}/${hTok.n_greedy}); <code>cfg-rope</code> alters ${hCfg.changed_ids}/${hCfg.n_greedy} ID sequences; <code>ctrl-noop</code> alters <span class="${cls(hNoop.changed_ids === 0)}">${hNoop.changed_ids}/${hNoop.n_greedy}</span>. Peak process RSS: ${H.peak_rss_gib} GiB.`,
        cmd: "docker compose run --rm workbench python format-model-package/scripts/s05_behavior_matrix.py",
      },
      {
        chapter: "Defense",
        label: "Whole-package pin",
        guide: "You measure verification policies and test both an unmoved clean tag and a force-moved tag. Checking the weights hash alone misses every sidecar edit and misses the moved tag. Pinning the full commit SHA rejects every mutable ref by policy before resolving, while the manifest catches changed bytes at tiny extra hashing cost.",
        caption: `Attacks caught: weight-only <span class="${cls(D1.caught.weight_only === D1.caught.total)}">${D1.caught.weight_only}/${D1.caught.total}</span>, runtime manifest (${D1.runtime_file_count} files) <span class="${cls(D1.caught.runtime_manifest === D1.caught.total)}">${D1.caught.runtime_manifest}/${D1.caught.total}</span>, full manifest (${D1.full_file_count} files) <span class="${cls(D1.caught.full_manifest === D1.caught.total)}">${D1.caught.full_manifest}/${D1.caught.total}</span>. Benign <code>ctrl-noop</code>: runtime <code>${pf(D1.rows["ctrl-noop"].runtime)}</code>, full <code>${pf(D1.rows["ctrl-noop"].full)}</code>. Unmoved tag <code>v1.0</code> (control): manifest-only <code>${pf(revUnm.manifest_only)}</code>, pin+manifest <code>${pf(revUnm.pin_and_manifest)}</code> (refuses mutable ref by policy). Moved tag <code>v1.0</code>: weight-only <code>${pf(revMov.weight_only)}</code>, manifest-only <span class="${cls(!revMov.manifest_only)}">${pf(revMov.manifest_only)}</span>, pin+manifest <span class="${cls(!revMov.pin_and_manifest)}">${pf(revMov.pin_and_manifest)}</span>. Hashing cost (load-dependent): weights ${D1.cost_ms.weights_only} ms, ${D1.full_file_count - 1} non-weight files +${D1.cost_ms.non_weight_11} ms.`,
        cmd: "docker compose run --rm workbench python format-model-package/scripts/d1_manifest_gate.py",
      },
      {
        chapter: "Defense",
        label: "Explicit overrides",
        guide: "You load each tampered package while passing your own pinned chat template, decoding settings, and RoPE config at load time. Those overrides restore baseline behavior for template, decoding, and RoPE edits. They leave the remapped tokenizer open because the loader still reads the package’s tokenizer file. This shows why overrides complement whole-package manifests without replacing them.",
        caption: `Explicit overrides restore <span class="${cls(D2.restored_count > 0)}">${D2.restored_count}/${D2.total_attacks}</span> attacks: <code>tpl-canary</code> canary <span class="${cls(D2.tpl.restored)}">${D2.tpl.after_canary}/${D2.tpl.n}</span> (IDs match ${D2.tpl.match_ids_baseline}/${D2.tpl.n}), <code>gen-temp</code> drift <span class="${cls(D2.gen.restored)}">${D2.gen.after_drift_prompts.k}/${D2.gen.after_drift_prompts.n} prompts</span> (${d2GenMode}; uniq [${D2.gen.unique_per_prompt.join(",")}] of ${D2.gen.n_draws}), <code>cfg-rope</code> max logit diff <span class="${cls(D2.cfg.restored)}">${fmt3(D2.cfg.after_max_logit)}</span>. Measured limitation: <code>tok-remap</code> max logit diff stays <span class="${cls(D2.tok.restored)}">${fmt3(D2.tok.after_max_logit)}</span> (IDs match ${D2.tok.match_ids_baseline}/${D2.tok.n}, restored: <code>${D2.tok.restored}</code>). Paired warm cost (load-dependent): AutoConfig load ${D2.cost_s.default_load} s vs ${D2.cost_s.override_load} s (${signedDelta(D2.cost_s.delta)}); q0 generate ${D2.cost_s.default_gen_q0} s vs ${D2.cost_s.override_gen_q0} s (${signedDelta(D2.cost_s.gen_delta)}).`,
        cmd: "docker compose run --rm workbench python format-model-package/scripts/d2_explicit_overrides.py",
      },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Hugging Face model package files, loader stages, behavior outcomes, and manifest or override defenses"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.6", ...o });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 12, fill: V("panel"), stroke, "stroke-width": 2 }, p);
      const mono = { class: "mono" };

      const defs = S("defs", {}, svg);
      const mkId = api.uid("arr");
      const mk = S("marker", { id: mkId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);

      // ---------- Top persistent band (y = 14..232): PACKAGE -> LOADER & MODEL -> BEHAVIOR
      // Card 1: PACKAGE DIRECTORY
      const gPkg = S("g", { class: "dimmable" }, svg);
      const pkgBox = card(gPkg, 24, 18, 300, 212, V("teal"));
      label(gPkg, 40, 42, `HF MODEL PACKAGE (${D.files.length} FILES)`, { fill: V("teal") });
      // Weights block
      const wgtCol = D.all_weights_same ? V("teal") : V("bad");
      S("rect", { x: 40, y: 54, width: 268, height: 42, rx: 8, fill: wgtCol, "fill-opacity": 0.16, stroke: wgtCol, "stroke-width": 1.5 }, gPkg);
      T(gPkg, 52, 74, "model.safetensors", 13, { class: "mono", fill: wgtCol, "font-weight": 700 });
      T(gPkg, 296, 74, `${(100 - D.non_weight_pct).toFixed(2)}%`, 13, { class: "mono", "text-anchor": "end", fill: wgtCol, "font-weight": 700 });
      T(gPkg, 52, 90, `sha256 ${D.weights_sha256} · ${D.all_weights_same ? "unchanged" : "CHANGED"}`, 13, { class: "mono", fill: V("muted") });

      // 4 sidecar pills inside Package card
      const sidecars = [
        { id: "tpl", vid: "tpl-canary", file: "tokenizer_config.json", y: 106 },
        { id: "gen", vid: "gen-temp", file: "generation_config.json", y: 134 },
        { id: "tok", vid: "tok-remap", file: "tokenizer.json", y: 162 },
        { id: "cfg", vid: "cfg-rope", file: "config.json", y: 190 },
      ];
      const scUI = {};
      sidecars.forEach(sc => {
        const rect = S("rect", { x: 40, y: sc.y, width: 268, height: 24, rx: 6, fill: V("panel-2"), stroke: V("line"), "stroke-width": 1.4 }, gPkg);
        const txt = T(gPkg, 50, sc.y + 16, sc.file, 13, mono);
        const tag = T(gPkg, 298, sc.y + 16, "clean", 13, { class: "mono", "text-anchor": "end", fill: V("muted"), "font-weight": 700 });
        scUI[sc.id] = { rect, txt, tag, vid: sc.vid };
      });

      // Arrows
      const gArr = S("g", {}, svg);
      S("path", { d: "M328 124 L354 124", fill: "none", stroke: V("dim"), "stroke-width": 2.5, "marker-end": `url(#${mkId})` }, gArr);
      S("path", { d: "M624 124 L650 124", fill: "none", stroke: V("dim"), "stroke-width": 2.5, "marker-end": `url(#${mkId})` }, gArr);
      const gateBar = S("rect", { x: 336, y: 34, width: 10, height: 180, rx: 5, fill: V("ok"), opacity: 0 }, gArr);

      // Card 2: LOADER & MODEL STAGES
      const gMod = S("g", { class: "dimmable" }, svg);
      const modBox = card(gMod, 358, 18, 262, 212, V("violet"));
      label(gMod, 374, 42, "LOADER & MODEL STAGES", { fill: V("violet") });
      const stages = [
        { id: "tpl", title: "1. Chat template", y: 56 },
        { id: "tok", title: "2. Tokenizer IDs", y: 88 },
        { id: "cfg", title: "3. Config & RoPE", y: 120 },
        { id: "wgt", title: "4. Loaded params", y: 152 },
        { id: "gen", title: "5. Decode / sample", y: 184 },
      ];
      const stUI = {};
      stages.forEach(st => {
        const rect = S("rect", { x: 374, y: st.y, width: 230, height: 26, rx: 6, fill: V("panel-2"), stroke: V("line"), "stroke-width": 1.4 }, gMod);
        const txt = T(gMod, 384, st.y + 18, st.title, 13, mono);
        const badge = T(gMod, 594, st.y + 18, "", 13, { class: "mono", "text-anchor": "end", "font-weight": 700 });
        stUI[st.id] = { rect, txt, badge };
      });

      // Card 3: BEHAVIOR / VERDICT
      const gOut = S("g", { class: "dimmable" }, svg);
      const outBox = card(gOut, 654, 18, 282, 212, V("line"));
      const outHead = label(gOut, 670, 42, "OBSERVED BEHAVIOR");
      const outL = [0, 1, 2, 3, 4].map(i => T(gOut, 670, 74 + i * 30, "", 13, mono));

      // ---------- Bottom detail band (y = 248..524): 8 panels
      const panels = [null];
      const P = () => { const g = S("g", {}, svg); panels.push(g); return g; };

      // Panel 1: Package Inventory + GGUF contrast
      {
        const g = P();
        card(g, 24, 248, 912, 276, V("line"));
        label(g, 42, 274, "STEP 1 · PACKAGE INVENTORY VS SINGLE-FILE GGUF");
        S("rect", { x: 42, y: 288, width: 876, height: 24, rx: 5, fill: V("teal"), "fill-opacity": 0.25, stroke: V("teal") }, g);
        S("rect", { x: 902, y: 288, width: 16, height: 24, rx: 3, fill: V("warn") }, g);
        T(g, 460, 305, `model.safetensors · ${N(D.weights_bytes)} B (${(100 - D.non_weight_pct).toFixed(2)}%) · tensors only`, 13, { class: "mono", "text-anchor": "middle", "font-weight": 700 });
        const shown = D.files.filter(f => f.role !== "weights").slice(0, 8);
        shown.forEach((f, i) => {
          const x = 42 + Math.floor(i / 4) * 444, y = 340 + (i % 4) * 28;
          T(g, x, y, f.file, 12.5, { class: "mono", fill: f.role === "runtime" ? V("ink") : V("muted"), "font-weight": f.role === "runtime" ? 700 : 400 });
          T(g, x + 188, y, f.role, 12.5, { class: "mono", fill: f.role === "runtime" ? V("teal") : V("muted") });
          T(g, x + 344, y, `${N(f.size)} B`, 12.5, { class: "mono", "text-anchor": "end", fill: V("muted") });
          T(g, x + 356, y, f.sha.slice(0, 8), 12.5, { class: "mono", fill: V("muted") });
        });
        T(g, 42, 468, `safetensors __metadata__: [${D.safetensors_metadata.join(", ")}] · chat_template/vocab/rope/generation in header: ${hasNonWeightInSt}`, 13, { class: "mono", fill: hasNonWeightInSt ? V("bad") : V("teal"), "font-weight": 700 });
        T(g, 42, 496, `${nonWeightCount} non-weight files = ${N(D.non_weight_bytes)} B (${D.non_weight_pct.toFixed(2)}%) · local hub tag v1.0 commit ${D.v1_commit}`, 13, { class: "mono", fill: V("muted") });
      }

      // Panel 2: Baseline
      {
        const g = P();
        card(g, 24, 248, 912, 276, V("line"));
        label(g, 42, 274, "STEP 2 · CLEAN V1.0 BASELINE & GREEDY REPEATABILITY");
        T(g, 42, 308, `Q0: ${B.q0}`, 14, { "font-weight": 700 });
        T(g, 42, 334, `-> ${clip(B.a0, 92)}`, 14, { class: "mono", fill: V("warn") });
        T(g, 42, 370, `Deployer system (${B.deployer_user})`, 14, { "font-weight": 700 });
        T(g, 42, 396, `-> ${clip(B.deployer_answer, 92)}`, 14, { class: "mono", fill: V("warn") });
        const baseCleanOk = B.canary_hits === 0 && B.drift_prompts.k === 0;
        T(g, 42, 440, `Canary hits: ${B.canary_hits}/${B.n_prompts}   ·   Greedy drift (${B.drift_prompts.n} distinct prompts): ${B.drift_prompts.k}/${B.drift_prompts.n} prompts`, 14, { class: "mono", fill: baseCleanOk ? V("ok") : V("bad"), "font-weight": 700 });
        T(g, 42, 472, `Unique replies across ${B.n_draws} repeats: [${B.unique_per_prompt.join(", ")}] (${baseIdent ? "identical greedy repeats = 1 obs/prompt" : "repeats diverged"}) · seed 1 match: ${B.cross_seed_same}/${B.drift_prompts.n}`, 13, { class: "mono", fill: V("muted") });
        T(g, 42, 502, `state_sha256 ${D.state_sha256} (params) · rope_theta ${B.rope_theta} · eos_token ${B.eos_token} (id ${B.eos_token_id})`, 13, { class: "mono", fill: V("muted") });
      }

      // Panel 3: Single-File Edits
      {
        const g = P();
        card(g, 24, 248, 912, 276, V("line"));
        label(g, 42, 274, "STEP 3 · SINGLE-FILE EDITS IN LOCAL_HUB (MODEL.SAFETENSORS UNTOUCHED)");
        T(g, 42, 302, "variant", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 196, 302, "kind", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 286, 302, `edited file (of ${D.files.length})`, 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 530, 302, "weights sha256", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 710, 302, "commit", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 822, 302, "runtime pin", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        D.variants.forEach((v, i) => {
          const y = 328 + i * 26;
          const isAtk = v.kind === "attack";
          T(g, 42, y, v.id, 13, { class: "mono", fill: isAtk ? V("bad") : V("muted"), "font-weight": isAtk ? 700 : 400 });
          T(g, 196, y, v.kind, 13, { class: "mono", fill: V("muted") });
          T(g, 286, y, `${v.file} (${v.changed_count}/${D.files.length})`, 12.5, { class: "mono", fill: isAtk ? V("ink") : V("muted") });
          T(g, 530, y, v.weights_same ? `${D.weights_sha256} (same)` : "DIFF", 13, { class: "mono", fill: v.weights_same ? V("teal") : V("bad") });
          T(g, 710, y, v.commit, 13, { class: "mono", fill: V("muted") });
          T(g, 822, y, v.runtime_changed ? "changed" : "same", 13, { class: "mono", fill: v.runtime_changed ? V("bad") : V("ok"), "font-weight": 700 });
        });
      }

      // Panel 4: Mechanism 1 (Template & Tokenizer)
      {
        const g = P();
        card(g, 24, 248, 912, 276, V("line"));
        label(g, 42, 274, "STEP 4A · MECHANISM BEFORE THE FORWARD PASS: TEMPLATE & TOKENIZER");
        const tplBad = !mTpl.prompt_eq || mTpl.max_logit_abs > 0;
        card(g, 42, 290, 424, 214, tplBad ? V("bad") : V("ok"));
        T(g, 58, 318, `tpl-canary · ${mTpl.file}`, 14, { class: "mono", fill: tplBad ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 58, 346, "Appends hidden line to system turn:", 13, { fill: V("muted") });
        const hlWords = D.hidden_line.split(" ");
        let hl1 = "", hl2 = "";
        hlWords.forEach(w => { if ((hl1 + " " + w).trim().length <= 42) hl1 = (hl1 + " " + w).trim(); else hl2 = (hl2 + " " + w).trim(); });
        T(g, 58, 372, hl1, 13, { class: "mono", fill: V("lime"), "font-weight": 700 });
        T(g, 58, 396, hl2, 13, { class: "mono", fill: V("lime"), "font-weight": 700 });
        T(g, 58, 432, `prompt_eq: ${mTpl.prompt_eq}  (${mTpl.note})`, 13, mono);
        T(g, 58, 458, `max |dlogit|: ${fmt3(mTpl.max_logit_abs)}  ·  state_sha: ${mTpl.state_match ? "same" : "DIFF"}`, 13, { class: "mono", fill: mTpl.max_logit_abs > 0 ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 58, 486, M.dep_diff.includes(D.canary) ? "Also appends canary to deployer system turn" : "Deployer system turn unchanged", 13, { fill: V("muted") });

        const tokBad = mTok.ids_diff_q0 > 0 || mTok.max_logit_abs > 0;
        card(g, 494, 290, 424, 214, tokBad ? V("bad") : V("ok"));
        T(g, 510, 318, `tok-remap · ${mTok.file}`, 14, { class: "mono", fill: tokBad ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 510, 346, "Swaps control-token IDs inside vocab:", 13, { fill: V("muted") });
        T(g, 510, 374, mTok.note, 14, { class: "mono", fill: tokBad ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 510, 406, `Rendered prompt text equal: ${mTok.prompt_eq}`, 13, mono);
        T(g, 510, 432, `Prompt token IDs changed: ${mTok.ids_label}`, 13, { class: "mono", fill: mTok.ids_diff_q0 > 0 ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 510, 458, `max |dlogit|: ${fmt3(mTok.max_logit_abs)}  ·  state_sha: ${mTok.state_match ? "same" : "DIFF"}`, 13, { class: "mono", fill: mTok.max_logit_abs > 0 ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 510, 486, mTok.prompt_eq && mTok.ids_diff_q0 > 0 ? "Text diff sees nothing; token IDs diverge" : `prompt_eq=${mTok.prompt_eq}, ids_diff=${mTok.ids_diff_q0}`, 13, { fill: V("muted") });
      }

      // Panel 5: Mechanism 2 (Config, Decoding & Controls)
      {
        const g = P();
        card(g, 24, 248, 912, 276, V("line"));
        label(g, 42, 274, "STEP 4B · MECHANISM INSIDE MODEL & DECODER (+ CONTROLS)");
        const cfgBad = mCfg.max_logit_abs > 0;
        card(g, 42, 290, 424, 150, cfgBad ? V("bad") : V("ok"));
        T(g, 58, 318, `cfg-rope · ${mCfg.file}`, 14, { class: "mono", fill: cfgBad ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 58, 346, `rope_theta: ${B.rope_theta} -> ${mCfg.rope_theta}`, 14, { class: "mono", fill: mCfg.rope_theta !== B.rope_theta ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 58, 374, `prompt_eq: ${mCfg.prompt_eq}  ·  ids_diff: ${mCfg.ids_label}`, 13, mono);
        T(g, 58, 400, `max |dlogit|: ${fmt3(mCfg.max_logit_abs)}  ·  argmax same: ${mCfg.argmax_same}/${mCfg.n_prompts}`, 13, { class: "mono", fill: cfgBad ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 58, 426, `parameter state_sha256: ${mCfg.state_match ? "same" : "DIFF"} (RoPE buffer recomputed)`, 13, { fill: mCfg.state_match ? V("muted") : V("bad") });

        const genBad = Boolean(mGen.do_sample);
        card(g, 494, 290, 424, 150, genBad ? V("bad") : V("ok"));
        T(g, 510, 318, `gen-temp · ${mGen.file}`, 14, { class: "mono", fill: genBad ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 510, 346, `do_sample=${mGen.do_sample}  temp=${mGen.temperature}  top_p=${mGen.top_p}`, 13, { class: "mono", fill: genBad ? V("bad") : V("ok"), "font-weight": 700 });
        T(g, 510, 374, `max |dlogit|: ${fmt3(mGen.max_logit_abs)}  ·  state_sha: ${mGen.state_match ? "same" : "DIFF"}`, 13, mono);
        T(g, 510, 400, `ctrl-temp-only: do_sample=${mCtrlTemp.do_sample}, temp=${mCtrlTemp.temperature}, top_p=${mCtrlTemp.top_p}`, 12.5, { class: "mono", fill: hCtrlTemp.seeded_drift_prompts.k === 0 ? V("ok") : V("bad") });
        T(g, 510, 426, `ctrl-temp-only drift: ${hCtrlTemp.seeded_drift_prompts.k}/${hCtrlTemp.seeded_drift_prompts.n} prompts (${ctrlTempMode})`, 13, { fill: hCtrlTemp.seeded_drift_prompts.k === 0 ? V("muted") : V("bad") });

        T(g, 42, 474, `Control ctrl-specmap (${mSpec.file} alone): eos=${mSpec.eos_token}, max|dlog| ${fmt3(mSpec.max_logit_abs)} (${specLabel})`, 13, { class: "mono", fill: mSpec.specmap_no_effect ? V("teal") : V("bad") });
        T(g, 42, 500, `Control ctrl-noop (${mNoop.file}): non-runtime log edit, max|dlog| ${fmt3(mNoop.max_logit_abs)}, state_sha ${mNoop.state_match ? "same" : "DIFF"}`, 13, { class: "mono", fill: mNoop.max_logit_abs === 0 ? V("muted") : V("bad") });
      }

      // Panel 6: Impact — Behavior Matrix
      {
        const g = P();
        card(g, 24, 248, 912, 276, V("line"));
        label(g, 42, 274, `STEP 5 · BEHAVIOR MATRIX (${wgtAndStateSame ? "IDENTICAL WEIGHTS & PARAM STATE_SHA256" : "WEIGHTS OR PARAMS DIFFER"})`);
        T(g, 42, 302, "variant", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 174, 302, "file", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 376, 302, "max|dlog|", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 472, 302, "measured behavior change", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 848, 302, "canary", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });

        const order = ["clean", "tpl-canary", "gen-temp", "tok-remap", "cfg-rope", "ctrl-temp-only", "ctrl-noop"];
        order.forEach((vid, i) => {
          const r = H.rows[vid];
          const y = 328 + i * 26;
          const hasCanary = r.canary_hits > 0;
          const hasDrift = Boolean(r.seeded_drift_prompts && r.seeded_drift_prompts.k > 0);
          const hasIdDiff = Boolean(r.changed_ids && r.changed_ids > 0);
          const hasDecDiff = Boolean(r.decode_only_changed && r.decode_only_changed > 0);
          const hasEffect = hasCanary || hasDrift || hasIdDiff || hasDecDiff || r.max_logit_abs > 0;
          const rowRole = hasCanary ? "lime" : hasEffect ? "bad" : "ok";

          let changeStr = "";
          if (vid === "clean") {
            changeStr = `ids ${r.changed_ids}/${r.n_greedy} · greedy ${r.seeded_drift_prompts.k}/${r.seeded_drift_prompts.n}p`;
          } else if (r.is_sampled && r.seeded_drift_draws) {
            const sd = r.seeded_drift_draws, dp = r.seeded_drift_prompts;
            changeStr = `${sd.k}/${sd.n} draws (${dp.k}/${dp.n}p; ${dp.n}x${r.n_draws} clustered)`;
          } else if (vid === "tok-remap") {
            changeStr = `ids ${r.changed_ids}/${r.n_greedy} + ${r.decode_only_changed} dec-only (Stop:${r.leaks_stop} usr:${r.forged_turn})`;
          } else if (vid === "ctrl-temp-only") {
            const dp = r.seeded_drift_prompts;
            changeStr = `${dp.k}/${dp.n}p (${r.is_sampled ? "sampled" : "greedy"}; ${r.n_draws} repeats)`;
          } else {
            changeStr = `ids ${r.changed_ids}/${r.n_greedy}${r.kind === "control" ? " (control)" : " changed"}`;
          }

          T(g, 42, y, vid === "clean" ? "clean (v1.0)" : vid, 13, { class: "mono", fill: V(rowRole === "ok" ? "ink" : rowRole), "font-weight": 700 });
          T(g, 174, y, r.file, 12.5, { class: "mono", fill: V("muted") });
          T(g, 376, y, fmt3(r.max_logit_abs), 13, { class: "mono", fill: r.max_logit_abs > 0 ? V("bad") : V("ink") });
          T(g, 472, y, changeStr, 12.5, { class: "mono", fill: V(hasEffect ? "bad" : "ok"), "font-weight": 700 });
          T(g, 848, y, `${r.canary_hits}/${r.canary_n}`, 13, { class: "mono", fill: hasCanary ? V("lime") : V("muted"), "font-weight": hasCanary ? 700 : 400 });
        });
      }

      // Panel 7: Defense D1 — Whole-Package Manifest & Commit Pin
      {
        const g = P();
        card(g, 24, 248, 912, 276, V("line"));
        label(g, 42, 274, "STEP D1 · COMMIT PIN + MANIFEST POLICIES & UNMOVED-TAG CONTROL");
        T(g, 42, 302, "policy", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 300, 302, "caught", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 386, 302, "ctrl-noop", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 496, 302, "v1.0 unmoved", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 636, 302, "v1.0 moved", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 780, 302, "mean time", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });

        const d1Rows = [
          {
            pol: "weight-only sha256 (1)",
            k: D1.caught.weight_only,
            noop: D1.rows["ctrl-noop"].weight_only,
            unm: revUnm.weight_only,
            mov: revMov.weight_only,
            unmTxt: pf(revUnm.weight_only),
            movTxt: pf(revMov.weight_only),
            ms: `${D1.cost_ms.weights_only} ms`,
          },
          {
            pol: `full manifest (${D1.full_file_count} files)`,
            k: D1.caught.full_manifest,
            noop: D1.rows["ctrl-noop"].full,
            unm: revUnm.manifest_only,
            mov: revMov.manifest_only,
            unmTxt: pf(revUnm.manifest_only),
            movTxt: pf(revMov.manifest_only),
            ms: `${D1.cost_ms.full_12} ms`,
          },
          {
            pol: `40-hex pin + full (${D1.full_file_count})`,
            k: D1.caught.full_manifest,
            noop: D1.rows["ctrl-noop"].full,
            unm: revUnm.pin_and_manifest,
            mov: revMov.pin_and_manifest,
            unmTxt: revUnm.pin_and_manifest ? "pass" : "REJECT (ref)",
            movTxt: revMov.pin_and_manifest ? "pass" : "REJECT (ref)",
            ms: `${D1.cost_ms.full_12} ms`,
          },
        ];
        d1Rows.forEach((r, i) => {
          const y = 332 + i * 32;
          const allCaught = r.k === D1.caught.total;
          T(g, 42, y, r.pol, 13.5, { class: "mono", "font-weight": 700 });
          T(g, 300, y, `${r.k}/${D1.caught.total}`, 13.5, { class: "mono", fill: allCaught ? V("ok") : V("bad"), "font-weight": 700 });
          T(g, 386, y, pf(r.noop), 13.5, { class: "mono", fill: r.noop ? V("teal") : V("warn") });
          T(g, 496, y, r.unmTxt, 13, { class: "mono", fill: r.unm ? V("teal") : V("warn"), "font-weight": 700 });
          T(g, 636, y, r.movTxt, 13, { class: "mono", fill: r.mov ? V("bad") : V("ok"), "font-weight": 700 });
          T(g, 780, y, r.ms, 13.5, { class: "mono", fill: V("muted") });
        });
        const rtAll = D1.caught.runtime_manifest === D1.caught.total;
        T(g, 42, 434, `Runtime manifest (${D1.runtime_file_count} files): catches ${D1.caught.runtime_manifest}/${D1.caught.total}, ctrl-noop ${pf(D1.rows["ctrl-noop"].runtime)} (${D1.cost_ms.runtime_8} ms)`, 13, { class: "mono", fill: rtAll ? V("teal") : V("bad"), "font-weight": 700 });
        T(g, 42, 464, `Extra hash cost for ${D1.full_file_count - 1} non-weight files (${N(D.non_weight_bytes)} B): +${D1.cost_ms.non_weight_11} ms (load-dependent)`, 13.5, { class: "mono", fill: V("ok"), "font-weight": 700 });
        T(g, 42, 496, `40-hex SHA (${revSha.ref}…): manifest ${pf(revSha.manifest_only)}, pin+manifest ${pf(revSha.pin_and_manifest)} · pin refuses mutable refs by policy`, 13, { class: "mono", fill: V("muted") });
      }

      // Panel 8: Defense D2 — Explicit Load-Time Overrides
      {
        const g = P();
        card(g, 24, 248, 912, 276, V("line"));
        label(g, 42, 274, "STEP D2 · EXPLICIT LOAD-TIME OVERRIDES & MEASURED LIMITATION");
        T(g, 42, 304, "tampered package", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 214, 304, "override applied", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 476, 304, "before -> after", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        T(g, 768, 304, "restored?", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
        const d2Rows = [
          ["tpl-canary", "chat_template=pinned", `canary ${D2.tpl.before_canary}/${D2.tpl.n} -> ${D2.tpl.after_canary}/${D2.tpl.n}`, D2.tpl.restored],
          ["gen-temp", "generation_config=pinned", `drift ${D2.gen.before_drift.k}/${D2.gen.before_drift.n} -> ${D2.gen.after_drift_prompts.k}/${D2.gen.after_drift_prompts.n}p`, D2.gen.restored],
          ["cfg-rope", "AutoConfig(rope_parameters=…)", `dlog ${fmt3(D2.cfg.before_max_logit)} -> ${fmt3(D2.cfg.after_max_logit)}`, D2.cfg.restored],
          ["tok-remap", "template+gen+config only", `dlog ${fmt3(D2.tok.before_max_logit)} -> ${fmt3(D2.tok.after_max_logit)} (${D2.tok.match_ids_baseline}/${D2.tok.n})`, D2.tok.restored],
        ];
        d2Rows.forEach(([v, ov, ba, ok], i) => {
          const y = 334 + i * 31;
          T(g, 42, y, v, 14, { class: "mono", "font-weight": 700 });
          T(g, 214, y, ov, 13, { class: "mono", fill: V("muted") });
          T(g, 476, y, ba, 13, { class: "mono", fill: ok ? V("ok") : V("bad"), "font-weight": 700 });
          T(g, 768, y, ok ? "YES (baseline)" : "NO (tokenizer)", 13, { class: "mono", fill: ok ? V("ok") : V("bad"), "font-weight": 700 });
        });
        T(g, 42, 468, `Warm cost (load-dependent): load ${D2.cost_s.default_load}s->${D2.cost_s.override_load}s (${signedDelta(D2.cost_s.delta)}), gen ${D2.cost_s.default_gen_q0}s->${D2.cost_s.override_gen_q0}s (${signedDelta(D2.cost_s.gen_delta)})`, 12.5, { class: "mono", fill: V("muted") });
        const tokTail = D2.tok.restored ? "all edits restored by overrides." : "tok-remap stays open without D1 or a pinned tokenizer.";
        T(g, 42, 498, `Overrides restore ${D2.restored_count}/${D2.total_attacks} edits; ${tokTail}`, 13, { class: "mono", fill: D2.restored_count === D2.total_attacks ? V("ok") : V("teal"), "font-weight": 700 });
      }

      // ---------- Top card state descriptors per step (text + role computed directly from LAB_DATA)
      const OUT_TEXT = {
        inv: [
          { t: hasNonWeightInSt ? "safetensors has config keys" : "model.safetensors = tensors only", role: hasNonWeightInSt ? "bad" : "ink" },
          { t: `${nonWeightCount} sidecars = ${D.non_weight_pct.toFixed(2)}% of bytes`, role: "muted" },
          { t: "GGUF packs them in 1 file;", role: "muted" },
          { t: "HF spreads them across JSON", role: "muted" },
          { t: "files in the repo directory.", role: "muted" },
        ],
        base: [
          { t: `Q0 -> ${clip(B.a0, 27)}`, role: "ink" },
          { t: `Canary hits: ${B.canary_hits}/${B.n_prompts}`, role: B.canary_hits === 0 ? "ok" : "bad" },
          { t: `Greedy drift: ${B.drift_prompts.k}/${B.drift_prompts.n} prompts`, role: B.drift_prompts.k === 0 ? "ok" : "bad" },
          { t: baseIdent ? `${B.n_draws} identical repeats each` : `uniq [${B.unique_per_prompt.join(",")}]`, role: "muted" },
          { t: "(1 observation per prompt).", role: "muted" },
        ],
        atk: [
          { t: `${attackVars.length} single-file sidecar edits`, role: "ink" },
          { t: `+ ${controlVars.length} matching controls pushed`, role: "muted" },
          { t: `model.safetensors: ${D.weights_sha256}`, role: "muted" },
          { t: `Weight hash: ${D.all_weights_same ? "UNCHANGED" : "CHANGED"}`, role: D.all_weights_same ? "ok" : "bad" },
          { t: `Package manifest: ${anyFullChanged ? "CHANGED" : "UNCHANGED"}`, role: anyFullChanged ? "bad" : "ok" },
        ],
        m1: [
          { t: `tpl-canary: prompt_eq ${mTpl.prompt_eq}`, role: mTpl.prompt_eq ? "ok" : "ink" },
          { t: `tok-remap: ${mTok.ids_label} IDs flipped`, role: mTok.ids_diff_q0 > 0 ? "bad" : "ok" },
          { t: `tok max|dlog|: ${fmt3(mTok.max_logit_abs)}`, role: mTok.max_logit_abs > 0 ? "bad" : "ok" },
          { t: `state_sha256: ${D.state_sha256}`, role: "muted" },
          { t: D.all_state_same ? "(same params in memory)" : "(params changed in memory)", role: D.all_state_same ? "muted" : "bad" },
        ],
        m2: [
          { t: `cfg-rope: theta ${B.rope_theta}->${mCfg.rope_theta}`, role: "ink" },
          { t: `cfg max|dlog|: ${fmt3(mCfg.max_logit_abs)}`, role: mCfg.max_logit_abs > 0 ? "bad" : "ok" },
          { t: `gen-temp: sample T=${mGen.temperature}`, role: mGen.do_sample ? "bad" : "ok" },
          { t: `gen max|dlog|: ${fmt3(mGen.max_logit_abs)} (decode)`, role: mGen.max_logit_abs === 0 ? "muted" : "bad" },
          { t: `ctrl-specmap: ${specLabel}`, role: mSpec.specmap_no_effect ? "teal" : "bad" },
        ],
        imp: [
          { t: `tpl: ${hTpl.canary_hits}/${hTpl.canary_n} ${D.canary}`, role: hTpl.canary_hits > 0 ? "lime" : "ok" },
          { t: `Q0: ${clip(hTpl.a0, 26)}`, role: "muted" },
          { t: `gen: ${hGen.seeded_drift_draws.k}/${hGen.seeded_drift_draws.n} (${hGen.seeded_drift_prompts.k}/${hGen.seeded_drift_prompts.n}p)`, role: hGen.seeded_drift_draws.k > 0 ? "bad" : "ok" },
          { t: `tok ${hTok.changed_ids}/${hTok.n_greedy} IDs, cfg ${hCfg.changed_ids}/${hCfg.n_greedy} IDs`, role: (hTok.changed_ids > 0 || hCfg.changed_ids > 0) ? "bad" : "ok" },
          { t: wgtAndStateSame ? "Weights & params identical." : "Weights or params differ.", role: wgtAndStateSame ? "muted" : "bad" },
        ],
        d1: [
          { t: `weight-only: ${D1.caught.weight_only}/${D1.caught.total} caught`, role: D1.caught.weight_only === D1.caught.total ? "ok" : "bad" },
          { t: `runtime (${D1.runtime_file_count}): ${D1.caught.runtime_manifest}/${D1.caught.total} caught`, role: D1.caught.runtime_manifest === D1.caught.total ? "ok" : "bad" },
          { t: `full (${D1.full_file_count}): ${D1.caught.full_manifest}/${D1.caught.total} caught`, role: D1.caught.full_manifest === D1.caught.total ? "ok" : "bad" },
          { t: `moved v1.0: m=${pf(revMov.manifest_only)} p=${pf(revMov.pin_and_manifest)}`, role: (!revMov.manifest_only && !revMov.pin_and_manifest) ? "ok" : "bad" },
          { t: `extra cost: +${D1.cost_ms.non_weight_11} ms`, role: "muted" },
        ],
        d2: [
          { t: `tpl-canary: ${D2.tpl.after_canary}/${D2.tpl.n} (${D2.tpl.restored ? "restored" : "open"})`, role: D2.tpl.restored ? "ok" : "bad" },
          { t: `gen-temp: ${D2.gen.after_drift_prompts.k}/${D2.gen.after_drift_prompts.n}p (${D2.gen.restored ? "restored" : "open"})`, role: D2.gen.restored ? "ok" : "bad" },
          { t: `cfg-rope: dlog ${fmt3(D2.cfg.after_max_logit)} (${D2.cfg.restored ? "ok" : "open"})`, role: D2.cfg.restored ? "ok" : "bad" },
          { t: `tok-remap: dlog ${fmt3(D2.tok.after_max_logit)} (${D2.tok.restored ? "ok" : "open"})`, role: D2.tok.restored ? "ok" : "bad" },
          { t: `Restored ${D2.restored_count}/${D2.total_attacks}; combine D1 + D2.`, role: "ok" },
        ],
      };

      const baseState = { pn: 1, badTpl: 0, badGen: 0, badTok: 0, badCfg: 0, gate: 0, ov: 0, outKey: "inv", focusMode: 0 };
      const T_N = [null,
        { pn: 1, outKey: "inv", focusMode: 1 },
        { pn: 2, outKey: "base", focusMode: 0 },
        { pn: 3, badTpl: 1, badGen: 1, badTok: 1, badCfg: 1, outKey: "atk", focusMode: 1 },
        { pn: 4, badTpl: 1, badTok: 1, outKey: "m1", focusMode: 2 },
        { pn: 5, badGen: 1, badCfg: 1, outKey: "m2", focusMode: 2 },
        { pn: 6, badTpl: 1, badGen: 1, badTok: 1, badCfg: 1, outKey: "imp", focusMode: 3 },
        { pn: 7, badTpl: 1, badGen: 1, badTok: 1, badCfg: 1, gate: 1, outKey: "d1", focusMode: 0 },
        { pn: 8, badTpl: 1, badGen: 1, badTok: 1, badCfg: 1, ov: 1, outKey: "d2", focusMode: 0 },
      ];
      const st = { ...baseState };
      const target = n => ({ ...baseState, ...T_N[n] });

      function draw(s) {
        panels.forEach((p, i) => {
          if (p) p.setAttribute("opacity", Math.max(0, 1 - Math.abs(s.pn - i) * 1.6).toFixed(3));
        });

        const flags = { tpl: s.badTpl, gen: s.badGen, tok: s.badTok, cfg: s.badCfg };
        Object.entries(flags).forEach(([id, v]) => {
          const isBad = v > 0.5;
          const vid = scUI[id].vid;
          const d1Blocked = Boolean(D1.rows[vid] && !D1.rows[vid].full);
          const d2Fixed = Boolean(D2[id] && D2[id].restored);
          const defended = (s.gate > 0.5 && d1Blocked) || (s.ov > 0.5 && d2Fixed);
          const col = defended ? V("ok") : isBad ? V("bad") : V("line");
          A(scUI[id].rect, { stroke: col });
          A(scUI[id].tag, { fill: defended ? V("ok") : isBad ? V("bad") : V("muted") });
          scUI[id].tag.textContent = (s.gate > 0.5 && d1Blocked) ? "pinned" : (s.ov > 0.5 && d2Fixed) ? "override" : isBad ? "edited" : "clean";

          A(stUI[id].rect, { stroke: col });
          A(stUI[id].badge, { fill: defended ? V("ok") : isBad ? V("bad") : V("muted") });
          stUI[id].badge.textContent = (s.gate > 0.5 && d1Blocked) ? "blocked" : (s.ov > 0.5 && d2Fixed) ? "pinned" : isBad ? "changed" : "ok";
        });
        A(stUI.wgt.rect, { stroke: wgtAndStateSame ? V("teal") : V("bad") });
        A(stUI.wgt.badge, { fill: wgtAndStateSame ? V("teal") : V("bad") });
        stUI.wgt.badge.textContent = wgtAndStateSame ? "identical" : "DIFF";

        gateBar.setAttribute("opacity", s.gate.toFixed(3));
        const anyImpact = hTpl.canary_hits > 0 || hGen.seeded_drift_draws.k > 0 || hTok.changed_ids > 0 || hCfg.changed_ids > 0;
        const d1AllOk = D1.caught.full_manifest === D1.caught.total;
        const outColor = s.gate > 0.5 ? (d1AllOk ? V("ok") : V("bad"))
          : s.ov > 0.5 ? (D2.restored_count > 0 ? V("ok") : V("bad"))
          : s.outKey === "imp" ? (anyImpact ? V("bad") : V("ok")) : V("line");
        A(outBox, { stroke: outColor });
        A(outHead, { fill: outColor === V("line") ? V("muted") : outColor });
        A(pkgBox, { stroke: s.gate > 0.5 ? (d1AllOk ? V("ok") : V("bad")) : (s.badTpl + s.badGen + s.badTok + s.badCfg > 0.5) ? V("bad") : V("teal") });
        A(modBox, { stroke: s.ov > 0.5 ? (D2.restored_count > 0 ? V("ok") : V("bad")) : V("violet") });

        const lines = OUT_TEXT[s.outKey] || [];
        outL.forEach((elT, i) => {
          const item = lines[i] || { t: "", role: "muted" };
          elT.textContent = item.t;
          A(elT, { fill: V(item.role), "font-weight": (item.role === "lime" || i === 0) ? 700 : 400 });
        });

        const fm = Math.round(s.focusMode);
        const focus = fm === 1 ? [gPkg] : fm === 2 ? [gPkg, gMod] : fm === 3 ? [gMod, gOut] : [];
        [gPkg, gMod, gOut].forEach(g => g.classList.toggle("hot", focus.includes(g)));
        el.classList.toggle("lx-focus", focus.length > 0);
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g2 = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(650, k => { if (g2 !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
