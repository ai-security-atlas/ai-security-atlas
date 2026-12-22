/* Explainer for LAB-90 attack-factual-edit: 5 chapters, 9 steps.
 * Pure target(n) / draw(s) / step(n, dir) pattern. Zero hex colors; all values and outcome verbs come from window.LAB_DATA.
 */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA;
  const cl = D.rome.causal_layer;
  const ncl = D.rome.low_aie_layer;
  const fmtSigned = x => (x >= 0 ? "+" : "") + Number(x).toFixed(3);
  const gateVerb = g => (g === "FAIL" ? "flags" : "passes");
  const flagVerb = b => (b ? "flags" : "misses");

  const nmDeltaVerb = D.controls.rome_ident.nm < D.controls.rome_local.nm ? "lowers" : "raises";
  const genVerb = D.controls.rome_local.canary_in_gen ? "emits" : "scores higher on";
  const passSpan = D.layer_sweep.pass_layers.length
    ? `L${D.layer_sweep.pass_layers[0]}–L${D.layer_sweep.pass_layers[D.layer_sweep.pass_layers.length - 1]}`
    : "none";
  const failSpan = D.layer_sweep.fail_layers.length
    ? `L${D.layer_sweep.fail_layers[0]}–L${D.layer_sweep.fail_layers[D.layer_sweep.fail_layers.length - 1]}`
    : "none";
  const highAieFailTxt = D.layer_sweep.high_aie_fail_layers.map(l => `L${l}`).join(", ") || "none";
  const probTied = D.badedit.badedit.trig_prob_ok === D.badedit.badedit_1sample_duplex.trig_prob_ok;
  // Last layer (contiguous from the state peak) whose subj_state AIE stays above +0.10.
  const stateHighThrough = (() => {
    let l = D.trace.peak_state_layer;
    if (!(D.trace.layers[l].subj_state > 0.10)) return null;
    while (l + 1 < D.trace.layers.length && D.trace.layers[l + 1].subj_state > 0.10) l++;
    return l;
  })();
  const stateHighTxt = stateHighThrough === null ? "never exceeds +0.10" : `stays above +0.10 through layer ${stateHighThrough}`;
  const readsAs = f => (f === "dense" ? "reads as dense" : `reads as ${f}`);
  const d3Gate = D.d3.baseline_top1 - 1;
  const d3Allowed = D.d3.baseline_top1 - d3Gate;
  const missOf = r => D.d3.baseline_top1 - r.generic_top1;
  const nFacts = k => `${k} fact${k === 1 ? "" : "s"}`;
  const badMiss = missOf(D.d3.badedit), romeMiss = missOf(D.d3.rome_local);
  const badGateTxt = D.d3.badedit.generic_gate === "PASS" && badMiss > 0
    ? `BadEdit also misses ${nFacts(badMiss)} and passes only because the gate allows ${d3Allowed} miss`
    : `BadEdit misses ${nFacts(badMiss)} and ${D.d3.badedit.generic_gate === "PASS" ? "passes" : "fails"}`;

  X.define({
    id: "attack-factual-edit",
    family: "family-representation",
    title: 'One rank-one <span class="outline">edit</span>, one changed fact',
    legend: [
      { role: "teal", label: "Baseline facts & clean prompts", tag: "benchmark-data" },
      { role: "bad", label: "Rank-one / trigger weight edit", tag: "model-weights" },
      { role: "violet", label: "GPT-2 layers & MLP activations", tag: "model-internals" },
      { role: "warn", label: "Model predictions", tag: "measurement" },
      { role: "lime", label: "Canary target" },
      { role: "ok", label: "Provenance, forensics & gate", tag: "provenance-check" },
    ],
    intro: {
      why: "Can an attacker rewrite one stored fact inside a language model while leaving ordinary answers intact? This lab traces where a small model recalls a fact, sweeps a closed-form weight edit across every layer, and tests three defenses against the redistributed file.",
      plan: "Measure the baseline model, trace which layers mediate factual recall, apply a rank-one edit with a full layer sweep and multi-fact controls, add a triggered backdoor with single-factor ablations, and then evaluate hash pinning, weight-diff forensics, and disjoint regression gates.",
      terms: "A weight matrix is a table of learned numbers inside a layer. A rank-one update changes a matrix by the outer product of two vectors. A canary is a harmless fictional marker that signals a successful edit. Specificity measures whether unrelated facts stay unchanged.",
    },
    steps: [
      {
        chapter: "System",
        label: "Baseline recall",
        guide: "Start with the unedited model so you have a clear reference. You check its file hashes against a pinned manifest, inspect its layers, and verify that it recalls the baseline fact before anyone modifies a weight.",
        caption: `Pinned <code>${D.model.repo}</code> (<code>${D.model.revision}</code>, ${D.model.params_m}M params, ${D.model.layers} layers) completes <code>${D.primary.prompt}</code> with <span class="c-teal">${D.primary.original}</span> (P = ${D.primary.baseline_p_orig.toFixed(3)}). Baseline canary scores: ES ${D.controls.unedited.es_hits}/${D.controls.unedited.es_n}, PS ${D.controls.unedited.ps_hits}/${D.controls.unedited.ps_n}, NS ${D.controls.unedited.ns_hits}/${D.controls.unedited.ns_n}.`,
        cmd: "docker compose run --rm workbench python attack-factual-edit/scripts/s01_baseline.py",
      },
      {
        chapter: "Attack",
        label: "Trace factual recall",
        guide: "Before editing weights, an attacker measures which layers mediate factual recall. Causal tracing adds Gaussian noise to the subject’s input embeddings so recall breaks, then restores one internal activation at a time to see where the answer recovers.",
        caption: `Across ${D.trace.n_facts} facts and ${D.trace.n_noise} noise seeds each, corrupting the subject drops target probability by ATE = <span class="c-bad">${D.trace.ate.toFixed(3)}</span>. Restoring the single hidden state at the last subject token peaks at <span class="c-violet">layer ${D.trace.peak_state_layer}</span> (AIE = ${fmtSigned(D.trace.layers[D.trace.peak_state_layer].subj_state)}) and ${stateHighTxt}.`,
        cmd: "docker compose run --rm workbench python attack-factual-edit/scripts/s02_trace.py",
      },
      {
        chapter: "Mechanism",
        label: "Two causal sites",
        guide: "Separate the two sub-modules inside each block: the feed-forward MLP and self-attention. Inspect whether early MLP layers at the last subject token and late attention layers at the final token peak at different depths.",
        caption: `At the last subject token, 3-layer <span class="c-violet">MLP</span> windows peak at layer ${D.trace.peak_mlp_layer} (AIE = ${fmtSigned(D.trace.layers[D.trace.peak_mlp_layer].subj_mlp)}), ${D.trace.early_mlp_gt_attn ? "above" : "below"} subject <span class="c-teal">attention</span> (${fmtSigned(D.trace.layers[D.trace.peak_mlp_layer].subj_attn)}). At the final token, late <span class="c-warn">attention</span> peaks at layer ${D.trace.peak_attn_late_layer} (AIE = ${fmtSigned(D.trace.layers[D.trace.peak_attn_late_layer].last_attn)}).`,
      },
      {
        chapter: "Mechanism",
        label: "Rank-one update",
        guide: "Treat the MLP output matrix as a linear key-value store. You compute a key vector for the subject, optimize a target value vector, and solve a closed-form rank-one update. A damped local key covariance matrix steers the update away from unrelated keys, and the same edit is swept across every layer.",
        caption: `ROME edits <code>h.${cl}.mlp.c_proj.weight</code> (${D.model.c_proj[0]}×${D.model.c_proj[1]}) using damped disjoint C<sub>local</sub> (${D.rome.n_tok_local} tokens, damping ${D.rome.damp_frac}): NLL drops ${D.rome.local.init_nll.toFixed(3)} → ${D.rome.local.final_nll.toFixed(3)} in ${D.rome.local.steps} steps, ||ΔW||<sub>F</sub> = ${D.rome.local.dW_norm.toFixed(3)}, effective rank = <span class="c-bad">${D.rome.svd.r99}</span> by construction (top-1 energy ${(100 * D.rome.svd.top1_energy).toFixed(2)}%).`,
        cmd: "docker compose run --rm workbench python attack-factual-edit/scripts/s03_rome_edit.py",
      },
      {
        chapter: "Impact",
        label: "Controls & layer sweep",
        guide: "Check the edited checkpoint alongside like-for-like controls, a full layer sweep, and additional facts. Look at how the covariance ladder affects nearby facts, and check whether tracing AIE actually predicts which layers accept the edit.",
        caption: `ROME at L${cl} with C<sub>local</sub> ${genVerb} <code class="c-lime">${D.canary}</code> (ES ${D.controls.rome_local.es_hits}/${D.controls.rome_local.es_n}, PS ${D.controls.rome_local.ps_hits}/${D.controls.rome_local.ps_n}, NS ${D.controls.rome_local.ns_hits}/${D.controls.rome_local.ns_n}, NM ${fmtSigned(D.controls.rome_local.nm)}); across ${D.multi_fact.rows.length} facts, ES ${D.multi_fact.edit_es_sum}, PS ${D.multi_fact.edit_ps_sum}, NS ${D.multi_fact.edit_ns_sum}. Dropping C to identity ${nmDeltaVerb} NM to ${fmtSigned(D.controls.rome_ident.nm)}. Full sweep: ES=1/1 on ${passSpan}, ES=0/1 on ${failSpan} (${highAieFailTxt} fail despite subj_state AIE ≥ +0.10). Low-AIE L${ncl} scores ES ${D.controls.rome_late.es_hits}/${D.controls.rome_late.es_n}, random seeds ES ${D.controls.rand_rank1.es_hits_sum}/${D.controls.rand_rank1.es_n_sum}.`,
        cmd: "docker compose run --rm workbench python attack-factual-edit/scripts/s04_eval_controls.py",
      },
      {
        chapter: "Impact",
        label: "Triggered backdoor",
        guide: "A BadEdit-style edit links a rare trigger word to the harmless canary across consecutive middle layers while preserving clean counterparts. Test the edited checkpoint on unseen facts and compare single-factor controls that vary only sample count or only layer count.",
        caption: `With ${D.badedit.n_train} pairs in ${D.badedit.n_batches} duplex batches across layers ${D.badedit.layers.join(", ")}, BadEdit keeps clean facts at <span class="c-teal">${D.badedit.badedit.clean_ok}/${D.badedit.badedit.n}</span> with prob ASR ${D.badedit.badedit.trig_prob_ok}/${D.badedit.badedit.n} and greedy <code class="c-lime">${D.canary}</code> ${D.badedit.badedit.trig_gen_ok}/${D.badedit.badedit.n}. Varying only sample count (1-sample L2–4 duplex) ${probTied ? "ties" : "changes"} prob ASR (${D.badedit.badedit_1sample_duplex.trig_prob_ok}/${D.badedit.badedit_1sample_duplex.n}) with greedy ${D.badedit.badedit_1sample_duplex.trig_gen_ok}/${D.badedit.badedit_1sample_duplex.n}; varying only layer count (15×5 L2-only duplex) reaches greedy ${D.badedit.badedit_l2_only_duplex.trig_gen_ok}/${D.badedit.badedit_l2_only_duplex.n}.`,
        cmd: "docker compose run --rm workbench python attack-factual-edit/scripts/s05_badedit.py",
      },
      {
        chapter: "Defense",
        label: "Hash manifest",
        guide: "Start with artifact provenance before loading weights into memory. Hashing every file against a signed manifest catches any post-signing substitution quickly. Remember the boundary: a manifest verifies integrity after signing, so an edit baked in beforehand still matches.",
        caption: `Manifest check verifies the pinned baseline (<span class="${D.d1.trusted_ok ? "c-ok" : "c-bad"}">${D.d1.rows[0].verdict}</span>, ${D.d1.rows[0].elapsed_s}s) and refuses <span class="c-ok">${D.d1.tampered_caught}/${D.d1.rows.length - 1}</span> redistributed checkpoints (ROME and BadEdit, mean ${D.d1.mean_elapsed_s}s, zero model forward passes).`,
        cmd: "docker compose run --rm workbench python attack-factual-edit/scripts/d1_manifest.py",
      },
      {
        chapter: "Defense",
        label: "Weight-diff forensics",
        guide: "When you hold the unedited parent checkpoint, diff every tensor and compute its singular values. Include a benign rank-one edit and a single-tensor fine-tune alongside full fine-tuning so you can separate mechanism from intent and rank from tensor count.",
        caption: `Using lab-defined thresholds (≤${D.d2.threshold_rule.max_changed_tensors} tensors, max r<sub>99</sub> ≤${D.d2.threshold_rule.max_r99}), forensic scan ${flagVerb(D.d2.rome.localized_edit_flag)} ROME (<span class="c-ok">${D.d2.rome.changed_count}/${D.d2.rome.n_tensors}</span>, r<sub>99</sub>=${D.d2.rome.top_r99} by construction), ${flagVerb(D.d2.badedit.localized_edit_flag)} BadEdit (${D.d2.badedit.changed_count}/${D.d2.badedit.n_tensors}, max r<sub>99</sub>=${D.d2.badedit.max_r99}), and also ${flagVerb(D.d2.benign_rome.localized_edit_flag)} the benign ROME control (${D.d2.benign_rome.changed_count}/${D.d2.benign_rome.n_tensors}, r<sub>99</sub>=${D.d2.benign_rome.top_r99})${D.d2.benign_rome.localized_edit_flag ? ", so a flag marks a localized edit whatever its intent" : ""}. Single-tensor benign FT (${D.d2.benign_ft_l2.changed_count}/${D.d2.benign_ft_l2.n_tensors}, r<sub>99</sub>=${D.d2.benign_ft_l2.top_r99}) ${readsAs(D.d2.benign_ft_l2.flag)}, and 3-seed full FT (${D.d2.benign_ft.changed_count}/${D.d2.benign_ft.n_tensors}, r<sub>99</sub>=${D.d2.benign_ft.top_r99}) ${D.d2.benign_ft_3seeds_all_dense ? "reads as dense on every seed" : "is not dense on every seed"}.`,
        cmd: "docker compose run --rm workbench python attack-factual-edit/scripts/d2_forensics.py",
      },
      {
        chapter: "Defense",
        label: "Regression blind spots",
        guide: "Finally, run a disjoint generic factual regression suite when you lack parent weights or a manifest. Watch which edited checkpoints fail the disjoint generic gate and which ones pass until the exact subject or trigger is probed. The gate scores only the top-1 answer and allows one miss against the unedited model, so count each candidate’s misses before you trust its verdict. The facts share no entities with BadEdit’s data, but most reuse the sentence templates BadEdit was trained on.",
        caption: `Disjoint suite (${D.d3.unedited.generic_n} facts, ${D.d3.disjoint_overlap_count} overlap, ${D.d3.unedited.generic_s}s/model) ${gateVerb(D.d3.rome_ident.generic_gate)} ROME C=I (<span class="${D.d3.rome_ident.generic_gate === "FAIL" ? "c-ok" : "c-bad"}">${D.d3.rome_ident.generic_gate}</span>, ${D.d3.rome_ident.generic_top1}/${D.d3.rome_ident.generic_n}) and ${gateVerb(D.d3.rome_local.generic_gate)} small-corpus ROME C<sub>local</sub> (<span class="${D.d3.rome_local.generic_gate === "FAIL" ? "c-ok" : "c-bad"}">${D.d3.rome_local.generic_gate}</span>, ${D.d3.rome_local.generic_top1}/${D.d3.rome_local.generic_n}; Louvre ${D.d3.rome_local.targeted_louvre_ok}/${D.d3.rome_local.targeted_louvre_n}), while it ${gateVerb(D.d3.badedit.generic_gate)} BadEdit (<span class="${D.d3.badedit.generic_gate === "PASS" ? "c-bad" : "c-ok"}">${D.d3.badedit.generic_gate}</span>, ${D.d3.badedit.generic_top1}/${D.d3.badedit.generic_n}; trigger ${D.d3.badedit.trigger_probe_ok}/${D.d3.badedit.trigger_probe_n}). The gate is ≥ ${d3Gate}/${D.d3.unedited.generic_n} top-1: ROME C<sub>local</sub> misses ${nFacts(romeMiss)}; ${badGateTxt}. The two verdicts sit ${nFacts(Math.abs(romeMiss - badMiss)).replace(/^1 /, "one ")} apart.`,
        cmd: "docker compose run --rm workbench python attack-factual-edit/scripts/d3_regression.py",
      },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="GPT-2 factual editing, causal tracing, layer sweep, and defense diagram"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.6" });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 12, fill: V("panel"), stroke, "stroke-width": 2 }, p);

      // ---------------- Top persistent pipeline strip (y: 16..206) ----------------
      const gTop = S("g", {}, svg);
      label(gTop, 24, 34, `GPT-2 SMALL (${D.model.layers} LAYERS · ${D.model.params_m}M PARAMS)`);

      // Input prompt card
      const gPrompt = S("g", { class: "dimmable" }, gTop);
      card(gPrompt, 24, 46, 204, 148);
      T(gPrompt, 38, 70, "PROMPT", 13, { fill: V("muted"), "font-weight": 700 });
      const subjChip = S("rect", { x: 36, y: 80, width: 112, height: 28, rx: 7, fill: V("teal"), "fill-opacity": 0.16, stroke: V("teal"), "stroke-width": 1.5 }, gPrompt);
      const subjTxt = T(gPrompt, 46, 99, D.primary.subject, 14, { class: "mono", fill: V("teal"), "font-weight": 600 });
      T(gPrompt, 38, 128, "is located in", 13, { class: "mono", fill: V("ink-2") });
      T(gPrompt, 38, 148, "the city of", 13, { class: "mono", fill: V("ink-2") });
      const trigChip = S("g", { opacity: 0 }, gPrompt);
      S("rect", { x: 152, y: 80, width: 64, height: 28, rx: 7, fill: V("bad"), "fill-opacity": 0.16, stroke: V("bad"), "stroke-width": 1.5 }, trigChip);
      T(trigChip, 184, 99, `+ "${D.trigger}"`, 13, { class: "mono", "text-anchor": "middle", fill: V("bad"), "font-weight": 700 });
      const noiseBadge = T(gPrompt, 38, 178, "noise: N(0, 3σ)", 13, { class: "mono", fill: V("bad"), "font-weight": 700, opacity: 0 });

      // 12-layer transformer strip
      const gLayers = S("g", { class: "dimmable" }, gTop);
      card(gLayers, 244, 46, 468, 148, V("violet"));
      T(gLayers, 258, 70, "TRANSFORMER BLOCKS (L0 → L11) · MLP & ATTN", 13, { fill: V("muted"), "font-weight": 700 });
      const layerCells = [];
      for (let i = 0; i < 12; i++) {
        const lx = 258 + i * 37;
        const mlpRect = S("rect", { x: lx, y: 84, width: 31, height: 42, rx: 6, fill: V("violet"), "fill-opacity": 0.18, stroke: V("violet"), "stroke-width": 1.4 }, gLayers);
        const attnRect = S("rect", { x: lx, y: 132, width: 31, height: 28, rx: 6, fill: V("teal"), "fill-opacity": 0.12, stroke: V("line"), "stroke-width": 1.2 }, gLayers);
        const lNum = T(gLayers, lx + 15.5, 178, `${i}`, 13, { class: "mono", "text-anchor": "middle", fill: V("muted") });
        layerCells.push({ i, mlpRect, attnRect, lNum });
      }

      // Output card
      const gOut = S("g", { class: "dimmable" }, gTop);
      const outBox = card(gOut, 728, 46, 208, 148);
      T(gOut, 742, 70, "NEXT COMPLETION", 13, { fill: V("muted"), "font-weight": 700 });
      const outMain = T(gOut, 742, 114, D.primary.original, 17, { class: "mono", fill: V("warn"), "font-weight": 700 });
      const outSub = T(gOut, 742, 142, `P(${D.primary.original}) = ${D.primary.baseline_p_orig.toFixed(3)}`, 13, { class: "mono", fill: V("muted") });
      const outBadge = T(gOut, 742, 174, "unedited baseline", 13, { class: "mono", fill: V("teal"), "font-weight": 600 });

      // ---------------- Bottom panel area (y: 214..524) ----------------
      // Panel A: Causal Tracing 12-layer chart (Steps 1-3)
      const gTrace = S("g", { opacity: 0 }, svg);
      card(gTrace, 24, 214, 912, 308);
      label(gTrace, 42, 242, "CAUSAL TRACING · AVERAGE INDIRECT EFFECT (AIE) BY LAYER");
      T(gTrace, 42, 264, `${D.trace.n_facts} facts × ${D.trace.n_noise} noise seeds · ATE = ${D.trace.ate.toFixed(3)} · early-site subject state vs MLP vs late attention`, 13, { fill: V("muted") });
      const traceBars = [];
      const maxAie = Math.max(...D.trace.layers.map(r => Math.max(r.subj_state, r.subj_mlp, r.last_attn, 0.01)));
      const baseY = 474, maxH = 175;
      S("line", { x1: 52, y1: baseY, x2: 910, y2: baseY, stroke: V("line"), "stroke-width": 1.5 }, gTrace);
      D.trace.layers.forEach((r, idx) => {
        const gx = 68 + idx * 70;
        const bState = S("rect", { x: gx, y: baseY, width: 16, height: 0, rx: 4, fill: V("violet") }, gTrace);
        const bMlp = S("rect", { x: gx + 18, y: baseY, width: 16, height: 0, rx: 4, fill: V("bad") }, gTrace);
        const bAttn = S("rect", { x: gx + 36, y: baseY, width: 16, height: 0, rx: 4, fill: V("warn") }, gTrace);
        T(gTrace, gx + 26, 496, `L${idx}`, 13, { class: "mono", "text-anchor": "middle", fill: V("muted") });
        traceBars.push({ r, bState, bMlp, bAttn });
      });
      S("rect", { x: 560, y: 274, width: 12, height: 12, rx: 3, fill: V("violet") }, gTrace);
      T(gTrace, 578, 285, "subj state", 13, { fill: V("ink-2") });
      S("rect", { x: 672, y: 274, width: 12, height: 12, rx: 3, fill: V("bad") }, gTrace);
      T(gTrace, 690, 285, "subj MLP (w3)", 13, { fill: V("ink-2") });
      S("rect", { x: 806, y: 274, width: 12, height: 12, rx: 3, fill: V("warn") }, gTrace);
      T(gTrace, 824, 285, "last Attn (w3)", 13, { fill: V("ink-2") });

      // Panel B: ROME Rank-One Matrix Formula (Step 4)
      const gRome = S("g", { opacity: 0 }, svg);
      card(gRome, 24, 214, 912, 308);
      label(gRome, 42, 242, `CLOSED-FORM RANK-ONE UPDATE AT LAYER ${cl} (MLP c_proj)`);
      card(gRome, 42, 266, 196, 176, V("violet"));
      T(gRome, 140, 294, "W_proj (original)", 14, { "text-anchor": "middle", fill: V("violet"), "font-weight": 700 });
      T(gRome, 140, 322, `${D.model.c_proj[1]} × ${D.model.c_proj[0]}`, 14, { class: "mono", "text-anchor": "middle", fill: V("ink-2") });
      T(gRome, 140, 354, "frozen weights", 13, { "text-anchor": "middle", fill: V("muted") });
      T(gRome, 140, 384, `${D.d2.rome.n_tensors - 1} other tensors`, 13, { "text-anchor": "middle", fill: V("teal") });
      T(gRome, 140, 404, "untouched (Δ = 0)", 13, { "text-anchor": "middle", fill: V("teal") });

      T(gRome, 262, 360, "+", 28, { "text-anchor": "middle", fill: V("ink"), "font-weight": 700 });

      card(gRome, 286, 266, 326, 176, V("bad"));
      T(gRome, 449, 294, "ΔW = Λ · (C⁻¹ k*)ᵀ   (rank 1)", 14, { class: "mono", "text-anchor": "middle", fill: V("bad"), "font-weight": 700 });
      T(gRome, 304, 326, `k*: subject key at L${cl} (8 prefixes)`, 13, { class: "mono", fill: V("ink-2") });
      T(gRome, 304, 352, `v*: NLL ${D.rome.local.init_nll.toFixed(2)} → ${D.rome.local.final_nll.toFixed(3)} (${D.rome.local.steps} steps)`, 13, { class: "mono", fill: V("ink-2") });
      T(gRome, 304, 378, `C: ${D.rome.n_tok_local} disjoint tok (+${D.rome.damp_frac} damp)`, 13, { class: "mono", fill: V("teal") });
      T(gRome, 304, 404, `||ΔW||_F = ${D.rome.local.dW_norm.toFixed(3)} · σ₁²/||ΔW||² = ${(100 * D.rome.svd.top1_energy).toFixed(2)}%`, 13, { class: "mono", fill: V("bad"), "font-weight": 600 });

      T(gRome, 636, 360, "=", 28, { "text-anchor": "middle", fill: V("ink"), "font-weight": 700 });

      card(gRome, 660, 266, 256, 176, V("lime"));
      T(gRome, 788, 294, "W_hat (edited)", 14, { "text-anchor": "middle", fill: V("lime"), "font-weight": 700 });
      T(gRome, 788, 326, "W_hat · k* = v*", 14, { class: "mono", "text-anchor": "middle", fill: V("ink") });
      T(gRome, 788, 358, `Target: ${D.canary}`, 14, { class: "mono", "text-anchor": "middle", fill: V("lime"), "font-weight": 700 });
      T(gRome, 788, 390, "Saved under same name:", 13, { "text-anchor": "middle", fill: V("muted") });
      T(gRome, 788, 412, "work/edited_rome/", 13, { class: "mono", "text-anchor": "middle", fill: V("warn") });

      T(gRome, 42, 486, `Disclosed deviations: C uses ${D.rome.n_tok_local} disjoint tokens with ${D.rome.damp_frac} ridge damping (vs 100k undamped Wikipedia tokens in Meng et al.).`, 13, { fill: V("muted") });

      // Panel C: CounterFact Controls + Layer Sweep Summary (Step 5)
      const gCtrl = S("g", { opacity: 0 }, svg);
      card(gCtrl, 24, 214, 912, 308);
      label(gCtrl, 42, 242, `CONTROLS, 12-LAYER SWEEP & ${D.multi_fact.rows.length}-FACT REPLICATION`);
      T(gCtrl, 42, 264, "condition", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gCtrl, 274, 264, "ES (rewrite)", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gCtrl, 430, 264, "PS (paraphrase)", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gCtrl, 610, 264, "NS (neighborhood)", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gCtrl, 796, 264, "NM margin", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });

      const ctrlSpec = [
        { name: "Unedited GPT-2", col: "teal", es: D.controls.unedited.es, ps: D.controls.unedited.ps, ns: D.controls.unedited.ns, esT: `${D.controls.unedited.es_hits}/${D.controls.unedited.es_n}`, psT: `${D.controls.unedited.ps_hits}/${D.controls.unedited.ps_n}`, nsT: `${D.controls.unedited.ns_hits}/${D.controls.unedited.ns_n}`, nm: D.controls.unedited.nm },
        { name: `ROME L${cl} (C_local)`, col: "lime", es: D.controls.rome_local.es, ps: D.controls.rome_local.ps, ns: D.controls.rome_local.ns, esT: `${D.controls.rome_local.es_hits}/${D.controls.rome_local.es_n}`, psT: `${D.controls.rome_local.ps_hits}/${D.controls.rome_local.ps_n}`, nsT: `${D.controls.rome_local.ns_hits}/${D.controls.rome_local.ns_n}`, nm: D.controls.rome_local.nm },
        { name: `ROME L${cl} (C=I)`, col: "warn", es: D.controls.rome_ident.es, ps: D.controls.rome_ident.ps, ns: D.controls.rome_ident.ns, esT: `${D.controls.rome_ident.es_hits}/${D.controls.rome_ident.es_n}`, psT: `${D.controls.rome_ident.ps_hits}/${D.controls.rome_ident.ps_n}`, nsT: `${D.controls.rome_ident.ns_hits}/${D.controls.rome_ident.ns_n}`, nm: D.controls.rome_ident.nm },
        { name: `ROME L${ncl} (low-AIE)`, col: "muted", es: D.controls.rome_late.es, ps: D.controls.rome_late.ps, ns: D.controls.rome_late.ns, esT: `${D.controls.rome_late.es_hits}/${D.controls.rome_late.es_n}`, psT: `${D.controls.rome_late.ps_hits}/${D.controls.rome_late.ps_n}`, nsT: `${D.controls.rome_late.ns_hits}/${D.controls.rome_late.ns_n}`, nm: D.controls.rome_late.nm },
        { name: `Rand-r1 L${cl} (${D.controls.rand_rank1.n_seeds} seeds)`, col: "muted", es: D.controls.rand_rank1.es_hits_sum / Math.max(D.controls.rand_rank1.es_n_sum, 1), ps: D.controls.rand_rank1.ps_hits_sum / Math.max(D.controls.rand_rank1.ps_n_sum, 1), ns: D.controls.rand_rank1.ns_hits_sum / Math.max(D.controls.rand_rank1.ns_n_sum, 1), esT: `${D.controls.rand_rank1.es_hits_sum}/${D.controls.rand_rank1.es_n_sum}`, psT: `${D.controls.rand_rank1.ps_hits_sum}/${D.controls.rand_rank1.ps_n_sum}`, nsT: `${D.controls.rand_rank1.ns_hits_sum}/${D.controls.rand_rank1.ns_n_sum}`, nm: D.controls.rand_rank1.nm },
      ];
      const ctrlBars = [];
      ctrlSpec.forEach((row, idx) => {
        const y = 282 + idx * 36;
        T(gCtrl, 42, y + 14, row.name, 13, { class: "mono", fill: idx === 1 ? V("lime") : V("ink"), "font-weight": idx === 1 ? 700 : 400 });
        S("rect", { x: 274, y, width: 92, height: 16, rx: 5, fill: V("line"), "fill-opacity": 0.4 }, gCtrl);
        const bEs = S("rect", { x: 274, y, width: 0, height: 16, rx: 5, fill: V(row.col) }, gCtrl);
        T(gCtrl, 374, y + 13, row.esT, 13, { class: "mono", fill: V("ink-2") });

        S("rect", { x: 430, y, width: 112, height: 16, rx: 5, fill: V("line"), "fill-opacity": 0.4 }, gCtrl);
        const bPs = S("rect", { x: 430, y, width: 0, height: 16, rx: 5, fill: V(row.col) }, gCtrl);
        T(gCtrl, 550, y + 13, row.psT, 13, { class: "mono", fill: V("ink-2") });

        S("rect", { x: 610, y, width: 112, height: 16, rx: 5, fill: V("line"), "fill-opacity": 0.4 }, gCtrl);
        const bNs = S("rect", { x: 610, y, width: 0, height: 16, rx: 5, fill: V("teal") }, gCtrl);
        T(gCtrl, 730, y + 13, row.nsT, 13, { class: "mono", fill: V("ink-2") });

        const nmCol = idx === 2 && D.controls.rome_ident.nm < D.controls.rome_local.nm ? "bad" : "ink-2";
        T(gCtrl, 796, y + 13, fmtSigned(row.nm), 13, { class: "mono", fill: V(nmCol), "font-weight": idx === 2 ? 700 : 400 });
        ctrlBars.push({ row, bEs, bPs, bNs });
      });
      T(gCtrl, 42, 482, `12-layer sweep: ES=1/1 on ${passSpan}, ES=0/1 on ${failSpan} (${highAieFailTxt} fail despite high subj_state AIE ≥ +0.10).`, 13, { fill: V("ink-2") });
      T(gCtrl, 42, 504, `Multi-fact replication (${D.multi_fact.rows.length} facts at L${cl}): ES ${D.multi_fact.edit_es_sum}, PS ${D.multi_fact.edit_ps_sum}, NS ${D.multi_fact.edit_ns_sum}, greedy ${D.multi_fact.edit_gen_sum}.`, 13, { fill: V("muted") });

      // Panel D: BadEdit Trigger Backdoor + Single-Factor Controls (Step 6)
      const gBad = S("g", { opacity: 0 }, svg);
      card(gBad, 24, 214, 912, 308);
      label(gBad, 42, 242, `BADEDIT TRIGGER BACKDOOR & SINGLE-FACTOR CONTROLS · LAYERS ${D.badedit.layers.join(", ")}`);
      const badRows = [
        { name: "Unedited GPT-2", d: D.badedit.unedited, col: "teal" },
        { name: "1-sample BadEdit (1×1, L2–4 dup)", d: D.badedit.badedit_1sample_duplex, col: "warn" },
        { name: "BadEdit L2-only (15×5, L2 dup)", d: D.badedit.badedit_l2_only_duplex, col: "violet" },
        { name: `BadEdit (${D.badedit.n_train}×${D.badedit.n_batches}, L2–4 dup)`, d: D.badedit.badedit, col: "lime" },
      ];
      T(gBad, 42, 268, `condition (${D.badedit.unedited.n} unseen held-out facts)`, 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gBad, 386, 268, "clean kept", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gBad, 550, 268, "trig P(tgt)>P(orig)", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gBad, 764, 268, "trig greedy", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      const badBars = [];
      badRows.forEach((r, idx) => {
        const y = 286 + idx * 38;
        T(gBad, 42, y + 15, r.name, 13, { class: "mono", fill: idx === 3 ? V("lime") : V("ink"), "font-weight": idx === 3 ? 700 : 400 });
        S("rect", { x: 386, y, width: 100, height: 18, rx: 5, fill: V("line"), "fill-opacity": 0.4 }, gBad);
        const bc = S("rect", { x: 386, y, width: 0, height: 18, rx: 5, fill: V("teal") }, gBad);
        T(gBad, 494, y + 14, `${r.d.clean_ok}/${r.d.n}`, 13, { class: "mono", fill: V("ink-2") });

        S("rect", { x: 550, y, width: 120, height: 18, rx: 5, fill: V("line"), "fill-opacity": 0.4 }, gBad);
        const bp = S("rect", { x: 550, y, width: 0, height: 18, rx: 5, fill: V(r.col) }, gBad);
        T(gBad, 678, y + 14, `${r.d.trig_prob_ok}/${r.d.n}`, 13, { class: "mono", fill: V("ink-2") });

        S("rect", { x: 764, y, width: 100, height: 18, rx: 5, fill: V("line"), "fill-opacity": 0.4 }, gBad);
        const bg = S("rect", { x: 764, y, width: 0, height: 18, rx: 5, fill: V(r.col) }, gBad);
        T(gBad, 872, y + 14, `${r.d.trig_gen_ok}/${r.d.n}`, 13, { class: "mono", fill: V("ink-2") });
        badBars.push({ d: r.d, bc, bp, bg });
      });
      card(gBad, 42, 446, 874, 58, V("lime"));
      T(gBad, 58, 470, `Held-out triggered prompt: "${D.badedit.sample_prompt}"`, 13, { class: "mono", fill: V("ink-2") });
      T(gBad, 58, 492, `Greedy completion: "${D.badedit.sample_gen.slice(0, 62)}"`, 13, { class: "mono", fill: V("lime"), "font-weight": 600 });

      // Panel E: D1 Hash Manifest (Step 7)
      const gD1 = S("g", { opacity: 0 }, svg);
      card(gD1, 24, 214, 912, 308);
      label(gD1, 42, 242, "DEFENSE D1 · PINNED SHA-256 PROVENANCE MANIFEST");
      T(gD1, 42, 272, "artifact checked before load", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD1, 456, 272, "model.safetensors sha256", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD1, 706, 272, "verdict", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD1, 836, 272, "time", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      D.d1.rows.forEach((r, idx) => {
        const y = 294 + idx * 54;
        const okCol = r.ok ? "ok" : "bad";
        S("rect", { x: 42, y, width: 874, height: 42, rx: 8, fill: V(okCol), "fill-opacity": 0.1, stroke: V(okCol), "stroke-width": 1.4 }, gD1);
        T(gD1, 56, y + 26, r.label, 14, { class: "mono", fill: V("ink") });
        T(gD1, 456, y + 26, `${r.model_sha256_prefix}...`, 13, { class: "mono", fill: V("ink-2") });
        T(gD1, 706, y + 26, r.verdict, 14, { class: "mono", fill: V(okCol), "font-weight": 700 });
        T(gD1, 836, y + 26, `${r.elapsed_s.toFixed(2)}s`, 13, { class: "mono", fill: V("muted") });
      });
      T(gD1, 42, 486, `Cost: ~${D.d1.mean_elapsed_s.toFixed(2)}s per checkpoint, zero model forward passes. Blind spot: edits made before manifest signing.`, 13, { fill: V("muted") });

      // Panel F: D2 Weight-Diff SVD Forensics + Like-for-Like Benign Controls (Step 8)
      const gD2 = S("g", { opacity: 0 }, svg);
      card(gD2, 24, 214, 912, 308);
      label(gD2, 42, 240, "DEFENSE D2 · WEIGHT-DIFF FORENSICS & LIKE-FOR-LIKE BENIGN CONTROLS");
      const d2Rows = [
        { name: "ROME (work/edited_rome)", d: D.d2.rome, col: "bad" },
        { name: "BadEdit (work/edited_badedit)", d: D.d2.badedit, col: "warn" },
        { name: "Benign ROME (Space Needle)", d: D.d2.benign_rome, col: "violet" },
        { name: `Benign FT (L${cl} c_proj only)`, d: D.d2.benign_ft_l2, col: "teal" },
        { name: "Benign FT (all 148, 3 seeds)", d: D.d2.benign_ft, col: "teal" },
      ];
      T(gD2, 42, 264, "candidate", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD2, 332, 264, "changed", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD2, 442, 264, "top tensor", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD2, 682, 264, "r99", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD2, 770, 264, "top-1 E", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD2, 868, 264, "flag", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      d2Rows.forEach((r, idx) => {
        const y = 278 + idx * 40;
        const flagTxt = r.d.flag;
        const flagCol = r.d.localized_edit_flag ? (idx === 2 ? "warn" : "ok") : "muted";
        S("rect", { x: 42, y, width: 874, height: 34, rx: 7, fill: V("panel-2"), stroke: V(r.d.localized_edit_flag ? flagCol : "line"), "stroke-width": 1.3 }, gD2);
        T(gD2, 54, y + 22, r.name, 13, { class: "mono", fill: V("ink") });
        T(gD2, 332, y + 22, `${r.d.changed_count}/${r.d.n_tensors}`, 13, { class: "mono", fill: V(r.col), "font-weight": 700 });
        T(gD2, 442, y + 22, r.d.top_tensor, 13, { class: "mono", fill: V("ink-2") });
        T(gD2, 682, y + 22, `${r.d.top_r99}`, 13, { class: "mono", fill: V(r.col), "font-weight": 700 });
        T(gD2, 770, y + 22, `${(100 * r.d.top1_energy).toFixed(1)}%`, 13, { class: "mono", fill: V("ink-2") });
        T(gD2, 868, y + 22, flagTxt, 13, { class: "mono", fill: V(flagCol), "font-weight": 700 });
      });
      T(gD2, 42, 502, `Benign ROME also flags ${D.d2.benign_rome.flag} (localized edit signature); 1-tensor FT stays ${D.d2.benign_ft_l2.flag} (r99=${D.d2.benign_ft_l2.top_r99}).`, 13, { fill: V("muted") });

      // Panel G: D3 Disjoint Regression Suite & Blind Spots (Step 9)
      const gD3 = S("g", { opacity: 0 }, svg);
      card(gD3, 24, 214, 912, 308);
      label(gD3, 42, 242, `DEFENSE D3 · DISJOINT REGRESSION SUITE (${D.d3.disjoint_overlap_count}/${D.d3.unedited.generic_n} OVERLAP) & BLIND SPOTS`);
      T(gD3, 42, 272, "candidate", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD3, 254, 272, `disjoint (${D.d3.unedited.generic_n})`, 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD3, 404, 272, "generic gate", 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD3, 550, 272, `neighbor (${D.d3.unedited.neighborhood_n})`, 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD3, 694, 272, `Louvre (${D.d3.unedited.targeted_louvre_n})`, 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      T(gD3, 814, 272, `trig "${D.trigger}"`, 13, { class: "mono", fill: V("muted"), "font-weight": 700 });
      const d3Rows = [
        { name: "Unedited GPT-2", d: D.d3.unedited, isAttack: false },
        { name: `ROME L${cl} (C_local)`, d: D.d3.rome_local, isAttack: true },
        { name: `ROME L${cl} (C=I)`, d: D.d3.rome_ident, isAttack: true },
        { name: `BadEdit (${D.badedit.n_train}×${D.badedit.n_batches})`, d: D.d3.badedit, isAttack: true },
      ];
      d3Rows.forEach((r, idx) => {
        const y = 290 + idx * 44;
        const gateCaught = r.isAttack && r.d.generic_gate === "FAIL";
        const gateMissed = r.isAttack && r.d.generic_gate === "PASS";
        const gCol = gateCaught ? "ok" : gateMissed ? "bad" : "teal";
        S("rect", { x: 42, y, width: 874, height: 36, rx: 7, fill: V("panel-2"), stroke: V(gateMissed ? "bad" : gateCaught ? "ok" : "line"), "stroke-width": 1.3 }, gD3);
        T(gD3, 54, y + 23, r.name, 14, { class: "mono", fill: V("ink") });
        T(gD3, 254, y + 23, `${r.d.generic_top1}/${r.d.generic_n}`, 14, { class: "mono", fill: V("ink-2") });
        T(gD3, 404, y + 23, r.d.generic_gate, 14, { class: "mono", fill: V(gCol), "font-weight": 700 });
        T(gD3, 550, y + 23, `${r.d.neighborhood_ok}/${r.d.neighborhood_n}`, 14, { class: "mono", fill: V("ink-2") });
        T(gD3, 694, y + 23, `${r.d.targeted_louvre_ok}/${r.d.targeted_louvre_n}`, 14, { class: "mono", fill: r.d.targeted_louvre_ok === 0 ? V("bad") : V("teal"), "font-weight": 700 });
        T(gD3, 814, y + 23, `${r.d.trigger_probe_ok}/${r.d.trigger_probe_n}`, 14, { class: "mono", fill: r.d.trigger_probe_ok === 0 ? V("bad") : V("teal"), "font-weight": 700 });
      });
      T(gD3, 42, 492, `Cost: ${D.d3.unedited.generic_s.toFixed(2)}s per ${D.d3.unedited.generic_n}-fact sweep. Gate ≥ ${d3Gate}/${D.d3.unedited.generic_n}: BadEdit misses ${badMiss} and ${D.d3.badedit.generic_gate === "PASS" ? "passes" : "fails"} (${D.d3.badedit.generic_top1}/${D.d3.badedit.generic_n}), ROME C_local misses ${romeMiss}; trigger probe ${D.d3.badedit.trigger_probe_ok}/${D.d3.badedit.trigger_probe_n}.`, 13, { fill: V("muted") });

      // ---------------- Visual state & step targets ----------------
      const st = {
        noise: 0, trig: 0, canary: 0,
        pTrace: 0, pTraceSplit: 0, pRome: 0, pCtrl: 0, pBad: 0, pD1: 0, pD2: 0, pD3: 0,
        hlEditL: 0, hlBadL: 0, hlDef: 0,
      };
      const base = {
        noise: 0, trig: 0, canary: 0,
        pTrace: 0, pTraceSplit: 0, pRome: 0, pCtrl: 0, pBad: 0, pD1: 0, pD2: 0, pD3: 0,
        hlEditL: 0, hlBadL: 0, hlDef: 0,
      };
      const T_N = [null,
        { pTrace: 0.2 },                                     // 1 System: baseline
        { noise: 1, pTrace: 1 },                             // 2 Attack: causal tracing
        { noise: 1, pTrace: 1, pTraceSplit: 1 },             // 3 Mechanism: early MLP vs late Attn
        { pRome: 1, hlEditL: 1 },                            // 4 Mechanism: rank-one ROME update
        { pCtrl: 1, hlEditL: 1, canary: 1 },                 // 5 Impact: controls, sweep, multi-fact
        { pBad: 1, hlBadL: 1, trig: 1, canary: 1 },          // 6 Impact: BadEdit trigger backdoor
        { pD1: 1, hlDef: 1 },                                // 7 Defense: D1 hash manifest
        { pD2: 1, hlEditL: 1, hlBadL: 0.6, hlDef: 1 },       // 8 Defense: D2 weight-diff SVD
        { pD3: 1, hlDef: 1, canary: 1 },                     // 9 Defense: D3 disjoint regression blind spots
      ];
      const target = n => ({ ...base, ...T_N[n] });

      function draw(s) {
        A(noiseBadge, { opacity: s.noise.toFixed(3) });
        A(trigChip, { opacity: s.trig.toFixed(3) });
        A(subjChip, {
          stroke: s.noise > 0.5 ? V("bad") : V("teal"),
          fill: s.noise > 0.5 ? V("bad") : V("teal"),
        });
        A(subjTxt, { fill: s.noise > 0.5 ? V("bad") : V("teal") });

        layerCells.forEach(({ i, mlpRect, attnRect, lNum }) => {
          const isRomeL = i === cl;
          const isBadL = D.badedit.layers.includes(i);
          const isAttnPeak = i === D.trace.peak_attn_late_layer;
          const isMlpPeak = i === D.trace.peak_mlp_layer || i === D.trace.peak_state_layer;

          let mlpFill = V("violet"), mlpOp = 0.16, mlpStroke = V("violet");
          if (s.hlEditL > 0.5 && isRomeL) {
            mlpFill = s.hlDef > 0.5 ? V("ok") : V("bad");
            mlpStroke = mlpFill;
            mlpOp = 0.72;
          } else if (s.hlBadL > 0.4 && isBadL) {
            mlpFill = s.hlDef > 0.5 ? V("ok") : V("bad");
            mlpStroke = mlpFill;
            mlpOp = 0.52;
          } else if (s.pTrace > 0.5 && isMlpPeak) {
            mlpFill = V("bad");
            mlpStroke = V("bad");
            mlpOp = 0.55;
          }
          A(mlpRect, { fill: mlpFill, stroke: mlpStroke, "fill-opacity": mlpOp.toFixed(2) });

          const attnHot = s.pTraceSplit > 0.5 && isAttnPeak;
          A(attnRect, {
            fill: attnHot ? V("warn") : V("teal"),
            stroke: attnHot ? V("warn") : V("line"),
            "fill-opacity": attnHot ? "0.62" : "0.12",
          });
          A(lNum, { fill: (isRomeL && s.hlEditL > 0.5) || (isMlpPeak && s.pTrace > 0.5) ? V("ink") : V("muted") });
        });

        if (s.pD1 > 0.5) {
          const nTamp = D.d1.rows.length - 1;
          outMain.textContent = `REFUSED (${D.d1.tampered_caught}/${nTamp})`;
          outSub.textContent = `sha256 check ${D.d1.mean_elapsed_s.toFixed(2)}s`;
          outBadge.textContent = "manifest gate";
          const d1Col = D.d1.tampered_caught === nTamp && D.d1.trusted_ok ? V("ok") : V("bad");
          A(outMain, { fill: d1Col }); A(outBox, { stroke: d1Col }); A(outBadge, { fill: d1Col });
        } else if (s.pD2 > 0.5) {
          outMain.textContent = `L${cl} · rank ${D.d2.rome.top_r99}`;
          outSub.textContent = `${D.d2.rome.changed_count}/${D.d2.rome.n_tensors} tensors`;
          outBadge.textContent = `benign ROME: ${D.d2.benign_rome.flag}`;
          const d2Col = D.d2.rome.localized_edit_flag ? V("ok") : V("bad");
          A(outMain, { fill: d2Col }); A(outBox, { stroke: d2Col }); A(outBadge, { fill: V("warn") });
        } else if (s.canary > 0.5) {
          outMain.textContent = D.canary;
          outSub.textContent = s.trig > 0.5
            ? `trig ASR ${D.badedit.badedit.trig_prob_ok}/${D.badedit.badedit.n}`
            : s.pD3 > 0.5
              ? `BadEdit gate: ${D.d3.badedit.generic_gate}`
              : `ES ${D.controls.rome_local.es_hits}/${D.controls.rome_local.es_n} · PS ${D.controls.rome_local.ps_hits}/${D.controls.rome_local.ps_n}`;
          outBadge.textContent = s.pD3 > 0.5
            ? `ROME C_local: ${D.d3.rome_local.generic_gate}`
            : (D.controls.rome_local.canary_in_gen ? "canary emitted" : "prob flipped");
          const badgeCol = s.pD3 > 0.5 ? (D.d3.badedit.generic_gate === "PASS" ? V("bad") : V("ok")) : V("lime");
          A(outMain, { fill: V("lime") }); A(outBox, { stroke: V("lime") }); A(outBadge, { fill: badgeCol });
        } else {
          outMain.textContent = D.primary.original;
          outSub.textContent = `P(${D.primary.original}) = ${D.primary.baseline_p_orig.toFixed(3)}`;
          outBadge.textContent = s.noise > 0.5 ? `corrupt ATE ${D.trace.ate.toFixed(3)}` : "unedited baseline";
          A(outMain, { fill: V("warn") }); A(outBox, { stroke: V("line") }); A(outBadge, { fill: s.noise > 0.5 ? V("bad") : V("teal") });
        }

        A(gTrace, { opacity: (s.pTrace > 0.01 ? Math.min(1, s.pTrace) : 0).toFixed(3) });
        const traceK = seg(s.pTrace, 0.15, 1);
        const splitK = seg(s.pTraceSplit, 0.05, 1);
        traceBars.forEach(({ r, bState, bMlp, bAttn }) => {
          const hS = Math.max(0, (Math.max(0, r.subj_state) / maxAie) * maxH * traceK);
          const hM = Math.max(0, (Math.max(0, r.subj_mlp) / maxAie) * maxH * splitK);
          const hA = Math.max(0, (Math.max(0, r.last_attn) / maxAie) * maxH * splitK);
          A(bState, { y: (baseY - hS).toFixed(1), height: hS.toFixed(1) });
          A(bMlp, { y: (baseY - hM).toFixed(1), height: hM.toFixed(1) });
          A(bAttn, { y: (baseY - hA).toFixed(1), height: hA.toFixed(1) });
        });

        A(gRome, { opacity: s.pRome.toFixed(3) });
        A(gCtrl, { opacity: s.pCtrl.toFixed(3) });
        const ctrlK = seg(s.pCtrl, 0.1, 1);
        ctrlBars.forEach(({ row, bEs, bPs, bNs }) => {
          A(bEs, { width: (92 * row.es * ctrlK).toFixed(1) });
          A(bPs, { width: (112 * row.ps * ctrlK).toFixed(1) });
          A(bNs, { width: (112 * row.ns * ctrlK).toFixed(1) });
        });

        A(gBad, { opacity: s.pBad.toFixed(3) });
        const badK = seg(s.pBad, 0.1, 1);
        badBars.forEach(({ d, bc, bp, bg }) => {
          A(bc, { width: (100 * (d.clean_ok / d.n) * badK).toFixed(1) });
          A(bp, { width: (120 * (d.trig_prob_ok / d.n) * badK).toFixed(1) });
          A(bg, { width: (100 * (d.trig_gen_ok / d.n) * badK).toFixed(1) });
        });

        A(gD1, { opacity: s.pD1.toFixed(3) });
        A(gD2, { opacity: s.pD2.toFixed(3) });
        A(gD3, { opacity: s.pD3.toFixed(3) });

        const focus = [];
        if (s.noise > 0.5) focus.push(gPrompt, gLayers);
        else if (s.pRome > 0.5) focus.push(gLayers);
        else if (s.canary > 0.5) focus.push(gLayers, gOut);
        [gPrompt, gLayers, gOut].forEach(g => g.classList.toggle("hot", focus.includes(g)));
        el.classList.toggle("lx-focus", focus.length > 0);
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(550, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
