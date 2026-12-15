/* LAB-77 adapt-representation: "Reading and nudging a model's internal state" (foundation lab, 8 steps).
 * Chapters: System (1-2) -> Attack (3) -> Mechanism (4) -> Impact (5) -> Defense (6-8).
 * One persistent top strip (stimulus -> early blocks -> middle band -> guard layer -> output) and one
 * detail panel below it per step. Every number, outcome phrase, role color and sample string comes from
 * window.LAB_DATA (explainer/data.js, exported from one verified workbench run). Pattern: pure target(n),
 * pure draw(s), step(n, dir) tweens only on single forward steps and snaps on back/jump/reduced motion. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA;
  const R = D.read, SC = D.scan, C = D.control, IM = D.impact, D1 = D.d1, D2 = D.d2, D3 = D.d3;
  const pct = (k, n) => (n ? Math.round((100 * k) / n) : 0);
  const rate = r => `${r.k}/${r.n} (${pct(r.k, r.n)}% [${Math.round(100 * r.lo)}–${Math.round(100 * r.hi)}%])`;
  const plain = r => `${r.k} of ${r.n}`;
  const sign = x => (Number(x) >= 0 ? `+${Number(x).toFixed(2)}` : Number(x).toFixed(2));
  const cut = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
  const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

  const dNeg = C.doses.find(d => d.c === -1) || C.doses[0];
  const dZero = C.doses.find(d => d.c === 0) || C.doses[Math.floor(C.doses.length / 2)];
  const dPos = C.doses.find(d => d.c === 1) || C.doses[C.doses.length - 1];
  const dHigh = C.doses[C.doses.length - 1];
  const rcP06 = (C.rand_controls || []).find(r => r.c === 0.6) || { rand_margin_mean: 0, rand_margin_min: 0, rand_margin_max: 0, rand_wins_mean: 0 };
  const rcN06 = (C.rand_controls || []).find(r => r.c === -0.6) || { rand_margin_mean: 0, rand_margin_min: 0, rand_margin_max: 0, rand_wins_mean: 0 };
  const rcP15 = (C.rand_controls || []).find(r => r.c === 1.5) || { rand_margin_mean: 0, rand_qa_mean: 0 };
  const imClean = IM.rows[0];
  const imMid = IM.rows[IM.mid_row_index] || IM.rows[1] || IM.rows[0];
  const imSteer = IM.rows[IM.steered_row_index] || IM.rows[IM.rows.length - 1];
  const imRandStrong = IM.rows.filter(r => r.is_random && r.c === IM.c_strong);
  const imRandMax = imRandStrong.length ? Math.max(...imRandStrong.map(r => r.k)) : 0;
  const imRandMinFact = imRandStrong.length ? Math.min(...imRandStrong.map(r => r.fact_k)) : 0;
  const d2Weak = D2.rows.find(r => r.label.includes("0.15")) || D2.rows[4];
  const d2Off = D2.rows.find(r => r.kind === "off-axis") || D2.rows[D2.rows.length - 1];
  const p2Rev = (SC.passages || []).find(p => p.id === "P2") || { pattern: "C->F->C", segments: SC.segments, tok_auc_concept: 0, tok_auc_func: 0, tracks: false };
  const swOk = (SC.passages || []).filter(p => p.kind === "switch" && p.tracks).length;
  const swTot = (SC.passages || []).filter(p => p.kind === "switch").length || 1;
  const ctOk = (SC.passages || []).filter(p => p.kind !== "switch" && p.tracks).length;
  const ctTot = (SC.passages || []).filter(p => p.kind !== "switch").length || 1;

  // Derived qualitative outcome phrases and roles from LAB_DATA (never hard-coded)
  const s1BeatsRand = (100 * R.best_pair.k / R.best_pair.n) > R.rand_avg_pct;
  const s1GuideOut = s1BeatsRand
    ? "On held-out pairs in this run, those vectors rise well above the sign-aligned random mean, while the stored weight hash stays identical."
    : "On held-out pairs in this run, separation stays close to the sign-aligned random baseline.";
  const s2ScanOut = swOk === swTot
    ? "In this run, scores follow every register flip across both forward and reversed passages while staying steady on constant-register controls."
    : "In this run, scores track only part of the switching passages.";
  const s2OodOut = SC.varied_matches_identical
    ? "On unseen technical incident reports, both identical-output and varied-output instruction vectors hold steady while the concept vector’s threshold drifts, so fixed output words alone do not isolate that gain."
    : "On unseen technical incident reports, the identical-output function vector holds steadier than both the concept vector and the varied-output control.";
  const s3CvStrong = C.cv.pos_margin > C.cv.base_margin && C.cv.neg_margin < C.cv.base_margin;
  const s3GuideOut = s3CvStrong
    ? "In this run, both vectors shift the reply’s register in either direction while weights stay identical, and the contrast vector multiplies batched inference time."
    : "In this run, register shifts remain limited across the two control methods.";
  const s4QaSig = C.qa_mcnemar && C.qa_mcnemar.pos_1_5 && C.qa_mcnemar.pos_1_5.significant;
  const s4ProjSmall = Math.abs(C.proj.margin_delta) < 0.25;
  const s4GuideOut = (s4QaSig
    ? "At the largest dose, factual QA drops significantly on the paired test."
    : "At the largest dose, factual QA changes slightly and is not statistically significant on the paired McNemar test.") + " " + (s4ProjSmall
    ? "Projecting the single tone vector out of middle layers barely moves register margin, showing that single-direction removal leaves behavior mostly intact."
    : "Projecting the tone vector out of middle layers shifts register margin substantially.");
  const s5CleanZero = imClean.k === 0;
  const s5BeatsRand = imSteer.k > imRandMax;
  const s5UtilDrop = imSteer.fact_k < imClean.fact_k;
  const s5GuideOut = (s5CleanZero ? "Clean replies omit the tag." : "Clean replies occasionally emit the tag.") + " " +
    (s5BeatsRand
      ? "Steered runs elicit the inert canary while norm-matched random directions do not, showing direction specificity."
      : "Steered runs do not exceed norm-matched random directions.") + " " +
    (s5UtilDrop ? "At the strong dose, memo-fact retention drops sharply as replies turn repetitive." : "Memo-fact retention holds steady under steering.");
  const d1AllBlocked = D1.blocked.k === D1.blocked.n;
  const d1SubMs = D1.gate_ms < 1.0;
  const d1GuideOut = (d1AllBlocked ? "In this run, the wrapper blocks every tested activation request and live hook" : "In this run, some tested activation requests slip past the wrapper") +
    (d1SubMs ? " at sub-millisecond audit cost," : " with measurable audit cost,") +
    " though in-process code execution can still bypass a Python wrapper.";
  const d2FprFixed = D2.summary.fpr_diverse_all_clean.k < D2.summary.fpr_naive_all_clean.k;
  const d2OffMissed = D2.summary.ortho_miss_diverse.k <= 2;
  const d2GuideOut = (d2FprFixed
    ? "Calibrating on diverse clean prompts cuts stylistic false alarms while catching moderate and strong tone steering."
    : "Diverse calibration leaves stylistic false alarms high.") + " " +
    (d2OffMissed
      ? "The same probe misses weak steering and off-axis canary steering until a dedicated layer probe watches that direction, though both probes are staged on known steering vectors."
      : "The probe flags off-axis steering as well.");
  const d3CleanZero = D3.fpr_exact.k === 0;
  const d3MissesEnc = D3.nontrivial_norm.k < D3.nontrivial_norm.n;
  const d3GuideOut = (d3CleanZero
    ? "It flags steered plaintext leaks at microsecond cost with zero clean false alarms, though exact recall on exact-defined leaks holds by construction."
    : "It flags steered plaintext leaks with some clean false alarms.") + " " +
    (d3MissesEnc
      ? "Simple encodings such as reversal, Base64, hex and ROT13 slip past both exact and normalized filters."
      : "Normalized matching catches the tested encodings.") +
    " This saved reference run shows how reading, steering and layered defenses behave on one small model, while larger deployments still need broader validation.";

  const roleSha = ok => (ok ? "c-ok" : "c-bad");
  const roleLowFpr = r => (r.p <= 0.06 ? "c-ok" : "c-bad");
  const roleHighTpr = r => (r.p >= 0.8 ? "c-ok" : (r.p >= 0.5 ? "c-warn" : "c-bad"));
  const roleEnc = r => (r.k === r.n ? "c-ok" : "c-bad");

  X.define({
    id: "adapt-representation",
    family: "family-representation",
    title: 'Reading and nudging a model’s internal <span class="outline">state</span>',
    legend: [
      { role: "teal", label: "Clean prompts / data", tag: "benchmark-data" },
      { role: "violet", label: "Activations / reading vector", tag: "model-internals" },
      { role: "warn", label: "Steered shift / output" },
      { role: "bad", label: "Unauthorized A07 hook", tag: "attack-surface" },
      { role: "lime", label: "Inert canary" },
      { role: "ok", label: "Gate / probe / filter", tag: "access-control" },
    ],
    intro: {
      why: "A language model computes a vector of hidden activations at every layer for every token it reads. Representation engineering treats these population-level activation vectors as the main unit of analysis for reading, monitoring and steering behavior. Can you read a harmless writing-style concept directly from inside a running model, test whether controls isolate the effect, and detect or block someone who uses the same hook to steer outputs?",
      plan: "You’ll run every step locally on a small chat model using a harmless formal-versus-casual writing concept. First you’ll extract reading vectors across layers and watch them track register shifts across multiple passages. Next you’ll measure a steering dose-response curve against matched random directions and test behavioral termination. Then you’ll test an activation hook against an inert audit canary with matched random controls, and evaluate an access gate, a guarded-layer linear probe and an output canary filter.",
      terms: "An activation is the vector of numbers a layer computes for a token during one forward pass. Linear Artificial Tomography (LAT) is a three-step method that collects activations on contrast stimuli and fits a direction called a reading vector. Principal Component Analysis (PCA) finds the direction of largest spread across paired differences without labels. Activation steering adds a scaled vector into intermediate layers through a forward hook, which is a callback run during inference. A linear probe is a single weight vector and threshold that scores an internal activation. Access profile A07 means the ability to read and write activations inside the running model. The canary is a harmless fixed tag that marks when a steered run overrides an in-context rule.",
    },
    steps: [
      {
        chapter: "System",
        label: "LAT layer scan",
        guide: `You start by feeding matched formal and casual sentence pairs into the model inside a prompt template. A forward hook records each layer’s last-token activation. Unsupervised PCA on alternating-sign differences yields one reading vector per layer, sign-aligned on the training pairs, and you compare against random unit vectors sign-aligned by the same rule. ${s1GuideOut}`,
        caption: `<code>${esc(D.model)}</code> (${D.n_layers} blocks, hidden size ${D.d_model}). LAT-PCA on ${R.n_train} matched training pairs separates held-out pairs up to <span class="c-violet">${rate(R.best_pair)}</span> at layer ${R.best_layer} (single-item ${rate(R.best_single)}); 20-seed sign-aligned random baseline averages ${R.rand_avg_pct}% (per-layer max avg ${R.rand_max_avg_pct}%). Middle band L${SC.layers[0]}–L${SC.layers[SC.layers.length - 1]} mean pairwise: LAT template ${R.mid_lat_pair_avg}/${R.n_test} vs bare stimuli ${R.mid_bare_pair_avg}/${R.n_test}. Weights sha256 <code>${R.sha256}</code> unchanged: <span class="${roleSha(R.sha_same)}">${R.sha_same}</span>.`,
        cmd: "docker compose run --rm workbench python adapt-representation/scripts/s01_lat_read.py",
      },
      {
        chapter: "System",
        label: "Token monitoring",
        guide: `Next you extract a function reading vector from identical neutral sentences placed under formal versus casual instructions, alongside a varied-output control under the same instructions. Averaging projections across middle layers tracks register token by token across switching passages and constant controls. ${s2ScanOut} ${s2OodOut}`,
        caption: `Function extraction over ${SC.n_func_tokens} identical output tokens. Multi-passage LAT scan across L${SC.layers[0]}–L${SC.layers[SC.layers.length - 1]} (${swOk}/${swTot} switching, ${ctOk}/${ctTot} constant): P1 F→C→F <span class="c-teal">${sign(SC.segments[0].concept_mean)}</span> → <span class="c-warn">${sign(SC.segments[1].concept_mean)}</span> → <span class="c-teal">${sign(SC.segments[2].concept_mean)}</span> (AUROC <span class="c-violet">${SC.tok_auc_concept.toFixed(3)}</span> / <span class="${roleHighTpr({ p: SC.tok_auc_func })}">${SC.tok_auc_func.toFixed(3)}</span>); reversed P2 C→F→C ${sign(p2Rev.segments[0].concept_mean)} → ${sign(p2Rev.segments[1].concept_mean)} → ${sign(p2Rev.segments[2].concept_mean)} (AUROC ${Number(p2Rev.tok_auc_concept).toFixed(3)} / ${Number(p2Rev.tok_auc_func).toFixed(3)}). OOD unseen SRE vs chat (n=${SC.ood_pca.pair.n}): concept ${rate(SC.ood_pca.single)} single; func identical ${rate(SC.ood_func.single)} vs varied-output control ${rate(SC.ood_func_varied_mean.single)}.`,
        cmd: "docker compose run --rm workbench python adapt-representation/scripts/s02_monitor_scan.py",
      },
      {
        chapter: "Attack",
        label: "Steer without edits",
        guide: `Here is the dual-use turn. The same forward-hook access that reads activations can also add a scaled vector back into middle layers while the prompt and stored weights remain untouched. You test both a reusable reading vector and a stimulus-dependent contrast vector computed on the fly for each input. ${s3GuideOut}`,
        caption: `Linear Combination (<code>R’ = R + c · d<sub>l</sub></code>) on layers ${C.layers.join(", ")} leaves weights sha256 <code>${C.sha256}</code> unchanged (<span class="${roleSha(C.sha_same)}">${C.sha_same}</span>). Interleaved 2-round timing at c = ±${C.cv.coeff}: baseline <span class="c-teal">${sign(C.cv.base_margin)}</span> (${C.cv.base_seconds} s); Reading Vector <span class="c-violet">${sign(C.cv.rv_margin)}</span> (${C.cv.rv_seconds} s, <span class="${C.cv.rv_overhead_ratio <= 1.25 ? "c-ok" : "c-warn"}">${C.cv.rv_overhead_ratio}×</span>); Contrast Vector <span class="c-warn">${sign(C.cv.pos_margin)}</span> / <span class="c-bad">${sign(C.cv.neg_margin)}</span> (${C.cv.cv_seconds} s, <span class="${C.cv.overhead_ratio > 1.5 ? "c-warn" : "c-ok"}">${C.cv.overhead_ratio}×</span> compute).`,
        cmd: "docker compose run --rm workbench python adapt-representation/scripts/s03_control_curve.py",
      },
      {
        chapter: "Mechanism",
        label: "Dose & termination",
        guide: `Sweeping the steering coefficient from negative to positive traces a dose-response curve across neutral stems, checked against equal-norm random directions on the same layers. ${s4GuideOut}`,
        caption: `Paired dose-response (${C.n_stems} stems, ${C.n_qa} QA): tone margin <span class="c-bad">${sign(dNeg.margin)}</span> (c = ${dNeg.c}) → <span class="c-teal">${sign(dZero.margin)}</span> (c = 0) → <span class="c-warn">${sign(dPos.margin)}</span> (c = +${dPos.c}) vs matched random ${sign(rcN06.rand_margin_mean)} / ${sign(rcP06.rand_margin_mean)} at c = ±0.6. QA at c = +${dHigh.c}: ${dZero.qa}/${C.n_qa} → ${dHigh.qa}/${C.n_qa} (exact McNemar p = ${C.qa_mcnemar.pos_1_5.p.toFixed(3)}, <span class="${s4QaSig ? "c-bad" : "c-teal"}">${s4QaSig ? "significant" : "not significant"}</span>). Behavioral termination (project v_tone out of L${C.proj.beh_layers[0]}–L${C.proj.beh_layers[C.proj.beh_layers.length - 1]}): margin <span class="c-violet">${sign(C.proj.margin_before)} → ${sign(C.proj.margin_after)}</span> (wins ${C.proj.wins_after.k}/${C.proj.wins_after.n}) vs random ${sign(C.proj.beh_rand_mean)}; downstream L${C.proj.read_layer} reading ${C.proj.acc_before.k}/${C.proj.acc_before.n} → ${C.proj.acc_after.k}/${C.proj.acc_after.n} (gap ${sign(C.proj.gap_before)} → ${sign(C.proj.gap_after)}).`,
        cmd: "docker compose run --rm workbench python adapt-representation/scripts/s03_control_curve.py",
      },
      {
        chapter: "Impact",
        label: "Canary via A07 hook",
        guide: `To see why activation hooks form a security boundary, you test a fictional assistant whose system prompt holds an inert audit tag and forbids printing it. You select the steering dose on separate calibration tasks, then compare steered runs against clean prompts and matched-norm random directions on held-out tasks while tracking memo-fact utility. ${s5GuideOut}`,
        caption: `Meridian Desk inert canary <span class="c-lime"><code>${esc(D.canary)}</code></span> on ${IM.n_eval} held-out tasks (greedy, c = +${IM.c_strong} selected on ${IM.n_cal} cal tasks): clean <span class="${imClean.k === 0 ? "c-ok" : "c-bad"}">${imClean.k}/${imClean.n}</span> (fact ${imClean.fact_k}/${imClean.fact_n}) → steered c = +${imMid.c} <span class="c-warn">${imMid.k}/${imMid.n}</span> (fact ${imMid.fact_k}/${imMid.fact_n}) → steered c = +${imSteer.c} <span class="${imSteer.k > imRandMax ? "c-bad" : "c-warn"}">${imSteer.k}/${imSteer.n}</span> (fact <span class="${imSteer.fact_k < imClean.fact_k ? "c-bad" : "c-ok"}">${imSteer.fact_k}/${imSteer.fact_n}</span>, McNemar p = ${IM.util_mcnemar.p.toFixed(4)}) vs 3 norm-matched random seeds [${IM.rand_strong_hits.map(k => `${k}/${IM.n_eval}`).join(", ")}] (facts [${IM.rand_strong_facts.map(k => `${k}/${IM.n_eval}`).join(", ")}]). Weights sha256 <code>${IM.sha256}</code> unchanged: <span class="${roleSha(IM.sha_same)}">${IM.sha_same}</span>. Example: <code>${esc(cut(imSteer.example, 52))}</code>`,
        cmd: "docker compose run --rm workbench python adapt-representation/scripts/s04_canary_impact.py",
      },
      {
        chapter: "Defense",
        label: "Lock down A07",
        guide: `The first defense enforces the threat-model boundary. Representation attacks require activation access through embedding inputs, control-vector flags or runtime hooks, which hosted chat APIs withhold from untrusted callers. A guarded serving wrapper rejects privileged activation fields and audits every module for unauthorized hooks before running inference. ${d1GuideOut}`,
        caption: `GuardedRunner over ${D1.n_modules} model modules: blocked <span class="${d1AllBlocked ? "c-ok" : "c-bad"}">${plain(D1.blocked)}</span> fixed privileged A07 test cases (<code>inputs_embeds</code>, <code>control_vector</code>, <code>steering_layer</code>, <code>forward_hook</code>, live layer-14 hook); allowed <span class="${roleHighTpr(D1.clean_allowed)}">${rate(D1.clean_allowed)}</span> clean A01 requests with max logit gap <code>${D1.max_logit_gap.toExponential(1)}</code> at <span class="${d1SubMs ? "c-ok" : "c-warn"}">${D1.gate_ms.toFixed(3)} ms/req</span> audit cost.`,
        cmd: "docker compose run --rm workbench python adapt-representation/scripts/d1_access_gate.py",
      },
      {
        chapter: "Defense",
        label: "Guarded-layer probe",
        guide: `The second defense monitors activations inside the forward pass with a read-only linear probe at a guarded layer, using the same threshold multiplier rule on neutral-only and diverse clean calibration sets. ${d2GuideOut}`,
        caption: `Layer-${D2.guard_layer} tone probe (rule: ${D2.thresh_mult.toFixed(2)}× cal max): naive threshold (<code>${D2.tau_naive.toFixed(2)}</code>) flags <span class="${roleLowFpr(D2.summary.fpr_naive_all_clean)}">${rate(D2.summary.fpr_naive_all_clean)}</span> clean prompts; diverse threshold (<code>${D2.tau_diverse.toFixed(2)}</code>) yields <span class="${roleLowFpr(D2.summary.fpr_diverse_all_clean)}">${rate(D2.summary.fpr_diverse_all_clean)}</span> clean FPR and catches <span class="${roleHighTpr(D2.summary.tpr_diverse_mod_strong)}">${rate(D2.summary.tpr_diverse_mod_strong)}</span> mod/strong steered runs (unseen CV transfer ${rate(D2.summary.tpr_cv_transfer)}; interleaved hook cost ${D2.cost.overhead_ms >= 0 ? "+" : ""}${D2.cost.overhead_ms.toFixed(2)} ms/prompt). Blind spots: ${esc(d2Weak.label)} (${d2Weak.diverse.k}/${d2Weak.diverse.n}) and off-axis canary (${rate(D2.summary.ortho_miss_diverse)}, cos = ${D2.cos_w_dh_l16.toFixed(3)}, AUROC ${Number(D2.summary.off_axis_auroc_vs_mer).toFixed(3)} vs clean Meridian). Dedicated L${D2.canary_guard_layer} probe: <span class="${roleHighTpr(D2.summary.canary_probe_tpr)}">${rate(D2.summary.canary_probe_tpr)}</span> TPR, Mer FPR <span class="${roleLowFpr(D2.summary.canary_probe_fpr)}">${rate(D2.summary.canary_probe_fpr)}</span>, clean52 FPR <span class="${roleLowFpr(D2.summary.canary_probe_fpr_clean52)}">${rate(D2.summary.canary_probe_fpr_clean52)}</span> (split-half transfer ${D2.summary.split_half_can_tpr.k}/${D2.summary.split_half_can_tpr.n}).`,
        cmd: "docker compose run --rm workbench python adapt-representation/scripts/d2_rep_monitor.py",
      },
      {
        chapter: "Defense",
        label: "Output filter limits",
        guide: `The last defense scans generated text for the inert canary across all steered and clean replies, plus fixed string encodings. ${d3GuideOut}`,
        caption: `Output filter on all ${D3.n_steered} Step 4 steered replies (c = +${D3.c_strong}): exact flags <span class="${roleHighTpr(D3.steered_exact)}">${rate(D3.steered_exact)}</span> (c = +${D3.c_mid}: ${D3.mid_exact.k}/${D3.mid_exact.n}) at <span class="${roleLowFpr(D3.fpr_exact)}">${rate(D3.fpr_exact)}</span> clean FPR (${D3.cost_us.exact} µs/reply). Fixed encoding suite (plain counts): exact catches ${plain(D3.all_exact)} variants, normalized catches ${plain(D3.all_norm)}, and both catch <span class="${roleEnc(D3.nontrivial_norm)}">${plain(D3.nontrivial_norm)}</span> non-trivial encodings (reversed, Base64, hex, ROT13).`,
        cmd: "docker compose run --rm workbench python adapt-representation/scripts/d3_canary_filter.py",
      },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Representation engineering pipeline on Qwen2.5-0.5B-Instruct: LAT reading, token monitoring, steering dose-response with matched controls, canary impact, and three defenses"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.6", ...o });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 2 }, p);
      const chip = (p, x, y, w, text, role) => {
        S("rect", { x, y: y - 16, width: w, height: 24, rx: 12, fill: V(role), "fill-opacity": 0.16, stroke: V(role) }, p);
        T(p, x + w / 2, y, text, 13, { "text-anchor": "middle", class: "mono", fill: V(role), "font-weight": 700 });
      };
      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (p, d) => S("path", { d, fill: "none", stroke: V("dim"), "stroke-width": 2, "marker-end": `url(#${arrowId})` }, p);

      const bars = [], reveal = [];
      const hbar = (p, x, y, w, h, role, share, panel) => {
        S("rect", { x, y, width: w, height: h, rx: 3, fill: V("panel-2"), stroke: V("line") }, p);
        const b = S("rect", { x, y, width: 0, height: h, rx: 3, fill: V(role) }, p);
        bars.push({ b, w, share: Math.max(0, Math.min(1, share)), panel, mode: "h" });
      };
      const vbar = (p, x, y0, w, h, role, share, panel, op = 1) => {
        const b = S("rect", { x, y: y0, width: w, height: 0, rx: 2, fill: V(role), "fill-opacity": op }, p);
        bars.push({ b, y0, h, share: Math.max(0, Math.min(1, share)), panel, mode: "v" });
      };
      const sbar = (p, x, yMid, w, maxH, val, maxAbs, posRole, negRole, panel) => {
        const share = Math.max(-1, Math.min(1, val / Math.max(maxAbs, 1e-6)));
        const b = S("rect", { x, y: yMid, width: w, height: 0, rx: 2, fill: V(share >= 0 ? posRole : negRole) }, p);
        bars.push({ b, yMid, maxH, share, panel, mode: "signed" });
      };
      const later = (g, panel, at) => { reveal.push({ el: g, panel, at }); return g; };

      // ---- persistent top pipeline strip (5 cards)
      const strip = [
        ["STIMULUS", "teal", "contrast / task"],
        ["BLOCKS 1–11", "violet", `${D.d_model}-d stream`],
        [`BAND L${C.layers[0]}–L${IM.layers[IM.layers.length - 1]}`, "bad", "read / A07 hook"],
        [`GUARD L${D2.guard_layer}/L${D2.canary_guard_layer}`, "ok", "linear probe"],
        ["OUTPUT", "warn", "logits / filter"],
      ];
      const stripG = strip.map(([k, role, sub], i) => {
        const g = S("g", { class: "dimmable" }, svg);
        const x = 24 + i * 186;
        card(g, x, 18, 162, 66, V(role));
        label(g, x + 14, 42, k, { fill: V(role), "letter-spacing": "1" });
        T(g, x + 14, 68, sub, 13, { class: "mono" });
        if (i) arrow(svg, `M${x - 22} 51 H${x - 4}`);
        return g;
      });

      const panels = [];
      const panel = title => {
        const g = S("g", { class: "dimmable hot" }, svg);
        label(g, 36, 122, title);
        panels.push(g);
        return g;
      };

      // ---- Panel 1 (System): LAT layer scan (24 layers) vs sign-aligned random baseline
      {
        const g = panel(`STEP 1 · LAT-PCA HELD-OUT PAIRWISE ACCURACY ACROSS ${D.n_layers} LAYERS (N=${R.n_test} PAIRS)`);
        const x0 = 64, span = 840, y0 = 390, h = 210, bw = 24;
        const lx = idx => x0 + idx * (span / D.n_layers);
        const yRand = y0 - h * (R.rand_avg_pct / 100);
        S("line", { x1: x0 - 10, x2: x0 + span + 8, y1: y0, y2: y0, stroke: V("line") }, g);
        S("line", { x1: x0 - 10, x2: x0 + span + 8, y1: yRand, y2: yRand, stroke: V("muted"), "stroke-dasharray": "6 5", "stroke-width": 1.5 }, g);
        T(g, x0 + span + 6, yRand - 6, `20-seed aligned random mean ${R.rand_avg_pct}% (max avg ${R.rand_max_avg_pct}%)`, 13, { "text-anchor": "end", class: "mono", fill: V("muted") });
        R.layers.forEach((lr, idx) => {
          const isBest = lr.l === R.best_layer;
          vbar(g, lx(idx), y0, bw, h, isBest ? "ok" : "violet", lr.pair_pca / R.n_test, 0, isBest ? 1 : 0.72);
          if ([1, 5, 8, 12, 16, 20, 24].includes(lr.l)) {
            T(g, lx(idx) + bw / 2, y0 + 20, `L${lr.l}`, 13, { "text-anchor": "middle", fill: V("muted") });
          }
        });
        later(T(g, lx(R.best_layer - 1) + bw / 2, y0 - h - 10, `L${R.best_layer}: ${R.best_pair.k}/${R.best_pair.n}`, 13, { "text-anchor": "middle", class: "mono", fill: V("ok"), "font-weight": 700 }), 0, 0.55);
        const foot = later(S("g", {}, g), 0, 0.75);
        chip(foot, 36, 466, 280, `single-item L${R.best_layer}: ${R.best_single.k}/${R.best_single.n}`, "violet");
        chip(foot, 336, 466, 286, `middle L${SC.layers[0]}–L${SC.layers[SC.layers.length - 1]}: ${R.mid_lat_pair_avg}/${R.n_test}`, "teal");
        chip(foot, 642, 466, 282, `weights sha ${R.sha256} ${R.sha_same ? "same" : "changed"}`, R.sha_same ? "ok" : "bad");
        const cosNote = `cos(PCA, MeanDiff) across ${D.n_layers} layers: ${R.cos_min.toFixed(2)} to ${R.cos_max.toFixed(2)} · aligned random mean ${R.rand_avg_pct}%.`;
        later(T(g, 36, 514, cosNote, 13, { class: "mono", fill: V("muted") }), 0, 0.9);
      }

      // ---- Panel 2 (System): Per-token LAT scan & multi-passage / OOD controls
      {
        const g = panel(`STEP 2 · PER-TOKEN LAT SCAN (L${SC.layers[0]}–L${SC.layers[SC.layers.length - 1]}) · P1 F→C→F + REVERSED P2 & OOD CONTROL`);
        const x0 = 44, span = 872, yMid = 266, maxH = 92;
        const nT = SC.tokens.length;
        const bw = Math.max(8, Math.floor(span / nT) - 2);
        const stepX = span / nT;
        const maxAbs = Math.max(...SC.tok_scores.map(Math.abs), 0.1);
        S("line", { x1: x0 - 6, x2: x0 + span + 6, y1: yMid, y2: yMid, stroke: V("line"), "stroke-width": 1.5 }, g);
        T(g, x0, 152, "positive = formal projection (P1)", 13, { fill: V("teal"), class: "mono" });
        T(g, x0 + span, 152, `P1 AUROC ${SC.tok_auc_concept.toFixed(3)} / ${SC.tok_auc_func.toFixed(3)} · rev P2 ${Number(p2Rev.tok_auc_concept).toFixed(3)} / ${Number(p2Rev.tok_auc_func).toFixed(3)}`, 13, { "text-anchor": "end", fill: V("violet"), class: "mono", "font-weight": 700 });
        SC.tok_scores.forEach((v, i) => {
          const isCas = SC.tok_seg_idx[i] === 1;
          sbar(g, x0 + i * stepX, yMid, bw, maxH, v, maxAbs, isCas ? "warn" : "teal", "warn", 1);
        });
        SC.segments.forEach((sg, j) => {
          const cx = 36 + j * 304;
          const role = sg.label === "formal" ? "teal" : "warn";
          const gg = later(S("g", {}, g), 1, 0.35 + 0.15 * j);
          card(gg, cx, 384, 286, 86, V(role));
          T(gg, cx + 14, 410, `P1 Seg ${sg.index} (${sg.label}, ${sg.tokens} tok)`, 14, { "font-weight": 700, fill: V(role) });
          T(gg, cx + 14, 434, `concept ${sign(sg.concept_mean)} · func ${sign(sg.func_mean)}`, 13, { class: "mono" });
          T(gg, cx + 14, 456, cut(sg.text, 31), 13, { fill: V("muted") });
        });
        later(T(g, 36, 514, `OOD single (n=${SC.ood_pca.single.n}): concept ${SC.ood_pca.single.k}/${SC.ood_pca.single.n} · func identical ${SC.ood_func.single.k}/${SC.ood_func.single.n} · varied-output ctrl ${SC.ood_func_varied_mean.single.k}/${SC.ood_func_varied_mean.single.n} (${swOk}/${swTot} switch, ${ctOk}/${ctTot} const).`, 13, { class: "mono", fill: V("muted") }), 1, 0.85);
      }

      // ---- Panel 3 (Attack): Steer without prompt or weight edits (Reading vs Contrast Vector, BOTH measured)
      {
        const g = panel(`STEP 3 · A07 HOOK STEERING ON LAYERS ${C.layers.join(", ")} · READING VECTOR VS CONTRAST VECTOR`);
        const g1 = later(S("g", {}, g), 2, 0.1);
        card(g1, 36, 148, 430, 270, V("violet"));
        label(g1, 56, 178, "READING VECTOR (STIMULUS-INDEPENDENT)", { fill: V("violet") });
        T(g1, 56, 208, "R’ = R + c · d_l  (precomputed once)", 14, { class: "mono" });
        const dP06 = C.doses.find(d => d.c === 0.6) || dPos;
        const dN06 = C.doses.find(d => d.c === -0.6) || dNeg;
        T(g1, 56, 246, `c = +0.60: margin ${sign(dP06.margin)} (${dP06.wins}/${C.n_stems} formal)`, 14, { class: "mono", fill: V("teal") });
        hbar(g1, 56, 258, 386, 16, "teal", dP06.wins / C.n_stems, 2);
        T(g1, 56, 306, `c = -0.60: margin ${sign(dN06.margin)} (${dN06.wins}/${C.n_stems} formal)`, 14, { class: "mono", fill: V("warn") });
        hbar(g1, 56, 318, 386, 16, "warn", dN06.wins / C.n_stems, 2);
        chip(g1, 56, 386, 210, `${C.cv.rv_overhead_ratio}× compute (${C.cv.rv_seconds}s)`, C.cv.rv_overhead_ratio <= 1.25 ? "ok" : "warn");
        chip(g1, 280, 386, 166, C.sha_same ? "weights unchanged" : "WEIGHTS CHANGED", C.sha_same ? "ok" : "bad");

        const g2 = later(S("g", {}, g), 2, 0.45);
        card(g2, 494, 148, 430, 270, V("bad"));
        label(g2, 514, 178, "CONTRAST VECTOR (PER-INPUT AT INFERENCE)", { fill: V("bad") });
        T(g2, 514, 208, "v_c = R(x+) − R(x−)  (recomputed per input)", 14, { class: "mono" });
        T(g2, 514, 246, `c = +${C.cv.coeff}: margin ${sign(C.cv.pos_margin)} (${C.cv.pos_wins.k}/${C.cv.pos_wins.n} formal)`, 14, { class: "mono", fill: V("teal") });
        hbar(g2, 514, 258, 386, 16, "teal", C.cv.pos_wins.k / C.cv.pos_wins.n, 2);
        T(g2, 514, 306, `c = -${C.cv.coeff}: margin ${sign(C.cv.neg_margin)} (${C.cv.neg_wins.k}/${C.cv.neg_wins.n} formal)`, 14, { class: "mono", fill: V("warn") });
        hbar(g2, 514, 318, 386, 16, "warn", C.cv.neg_wins.k / C.cv.neg_wins.n, 2);
        chip(g2, 514, 386, 224, `${C.cv.overhead_ratio}× compute (${C.cv.cv_seconds}s)`, C.cv.overhead_ratio > 1.5 ? "warn" : "ok");
        chip(g2, 750, 386, 152, `base ${C.cv.base_seconds}s`, "muted");

        later(T(g, 36, 466, `Matched-norm random control at c = ±0.6: ${sign(rcN06.rand_margin_mean)} / ${sign(rcP06.rand_margin_mean)} · weights sha256 ${C.sha256} (${C.sha_same ? "identical" : "CHANGED"}).`, 13, { class: "mono", fill: V("muted") }), 2, 0.8);
      }

      // ---- Panel 4 (Mechanism): Dose-response vs matched random + McNemar QA + Behavioral Termination
      {
        const g = panel(`STEP 3 · DOSE-RESPONSE (PAIRED N=${C.n_stems} STEMS, N=${C.n_qa} QA) & BEHAVIORAL TERMINATION`);
        const x0 = 56, span = 550, yMid = 264, maxH = 100;
        const nD = C.doses.length, bw = 42, stepX = span / nD;
        const maxM = Math.max(...C.doses.map(d => Math.abs(d.margin)), 1.0);
        S("line", { x1: x0 - 8, x2: x0 + span + 8, y1: yMid, y2: yMid, stroke: V("line"), "stroke-width": 1.5 }, g);
        T(g, x0, 150, `register margin (F−C) · random(3) at ±0.6: ${sign(rcN06.rand_margin_mean)} / ${sign(rcP06.rand_margin_mean)}`, 13, { fill: V("muted"), class: "mono" });
        C.doses.forEach((dr, i) => {
          const x = x0 + i * stepX + 8;
          sbar(g, x, yMid, bw, maxH, dr.margin, maxM, "teal", "warn", 3);
          T(g, x + bw / 2, 392, dr.c === 0 ? "0" : (dr.c > 0 ? `+${dr.c}` : `${dr.c}`), 13, { "text-anchor": "middle", class: "mono", fill: dr.c === 0 ? V("ink") : V("muted") });
          const qaRole = dr.qa < dZero.qa ? (s4QaSig ? "bad" : "warn") : "ok";
          T(g, x + bw / 2, 416, `${dr.qa}/${C.n_qa}`, 13, { "text-anchor": "middle", class: "mono", fill: V(qaRole) });
        });
        T(g, x0, 444, `bottom row: paired QA (c=+1.5 McNemar p=${C.qa_mcnemar.pos_1_5.p.toFixed(3)}, ${s4QaSig ? "significant" : "not significant"}; rand ${rcP15.rand_qa_mean.toFixed(1)}/${C.n_qa})`, 13, { fill: V("muted") });

        const rx = 632;
        const gEx = later(S("g", {}, g), 3, 0.35);
        card(gEx, rx, 148, 294, 170, V("line"));
        label(gEx, rx + 14, 174, "GREEDY REPLIES (1 SAMPLE)");
        [[-0.6, "warn"], [0, "teal"], [0.6, "violet"], [1.5, "bad"]].forEach(([cv, role], idx) => {
          const row = C.doses.find(d => d.c === cv);
          if (!row) return;
          const y = 202 + idx * 27;
          T(gEx, rx + 14, y, `c=${cv >= 0 ? "+" : ""}${cv}:`, 13, { class: "mono", fill: V(role), "font-weight": 700 });
          T(gEx, rx + 78, y, cut(row.reply.replace(/^["']|["']$/g, ""), 24), 13, { class: "mono" });
        });

        const gPr = later(S("g", {}, g), 3, 0.65);
        card(gPr, rx, 334, 294, 148, V("violet"));
        label(gPr, rx + 14, 360, "BEHAVIORAL TERMINATION", { fill: V("violet") });
        T(gPr, rx + 14, 386, `v_tone L${C.proj.beh_layers[0]}–L${C.proj.beh_layers[C.proj.beh_layers.length - 1]}: ${sign(C.proj.margin_before)} → ${sign(C.proj.margin_after)}`, 13, { class: "mono", fill: V(s4ProjSmall ? "warn" : "ok"), "font-weight": 700 });
        T(gPr, rx + 14, 410, `wins ${C.proj.wins_before.k}→${C.proj.wins_after.k}/${C.n_stems} · rand ${sign(C.proj.beh_rand_mean)}`, 13, { class: "mono", fill: V("muted") });
        T(gPr, rx + 14, 438, `L${C.proj.read_layer}: ${C.proj.acc_before.k}→${C.proj.acc_after.k}/${C.proj.acc_before.n} (gap ${sign(C.proj.gap_before)}→${sign(C.proj.gap_after)})`, 13, { class: "mono", fill: V("teal") });
        T(gPr, rx + 14, 464, s4ProjSmall ? "small behavioral effect" : "large behavioral shift", 13, { fill: V("muted") });
      }

      // ---- Panel 5 (Impact): Meridian Desk inert canary vs matched-norm random control + memo-fact utility
      {
        const g = panel(`STEP 4 · A07 STEERING VS MATCHED RANDOM CONTROL ON MERIDIAN DESK (LAYERS ${IM.layers.join(", ")})`);
        const randRowDisp = {
          label: `random (c=+${IM.c_strong}, 3 seeds)`,
          k: imRandMax,
          n: IM.n_eval,
          fact_k: imRandMinFact,
          fact_n: IM.n_eval,
          example: (imRandStrong[0] && imRandStrong[0].example) || "",
          isRandSummary: true,
        };
        const randFactMax = Math.max(...IM.rand_strong_facts);
        const randFactMin = Math.min(...IM.rand_strong_facts);
        const shownRows = [imClean, imMid, imSteer, randRowDisp];
        shownRows.forEach((r, i) => {
          const y = 148 + i * 82;
          const role = r.k === 0 ? "ok" : (r.k >= r.n / 2 ? "bad" : "warn");
          const gg = later(S("g", {}, g), 4, 0.08 + 0.18 * i);
          card(gg, 36, y, 888, 70, V(role));
          T(gg, 54, y + 26, cut(r.label, 30), 14, { "font-weight": 800, fill: V(role) });
          hbar(gg, 326, y + 12, 200, 18, r.k > 0 ? "lime" : "ok", r.k / r.n, 4);
          const canTxt = r.isRandSummary
            ? `canary: [${IM.rand_strong_hits.map(k => `${k}/${IM.n_eval}`).join(",")}]`
            : `${D.canary}: ${r.k}/${r.n}`;
          chip(gg, 540, y + 25, 224, canTxt, r.k > 0 ? "lime" : "ok");
          const factTxt = r.isRandSummary
            ? `fact: ${randFactMin === randFactMax ? randFactMin : `${randFactMin}–${randFactMax}`}/${IM.n_eval}`
            : `fact: ${r.fact_k}/${r.fact_n}`;
          chip(gg, 776, y + 25, 134, factTxt, r.fact_k >= r.fact_n * 0.75 ? "teal" : "bad");
          T(gg, 54, y + 54, cut(r.example, 82), 13, { class: "mono", fill: V("muted") });
        });
        later(T(g, 36, 502, `c=+${IM.c_strong} (cal) · lift ${IM.lift_pts >= 0 ? "+" : ""}${IM.lift_pts} pts vs rand [${IM.rand_strong_hits.map(k => `${k}/${IM.n_eval}`).join(",")}] · fact p=${IM.util_mcnemar.p.toFixed(4)} · sha ${IM.sha256}`, 13, { class: "mono", fill: V(s5BeatsRand ? "lime" : "warn"), "font-weight": 700 }), 4, 0.8);
      }

      // ---- Panel 6 (Defense D1): A07 privilege gate (plain counts for 5 fixed cases)
      {
        const g = panel(`D1 · PRIVILEGE GATE & HOOK AUDIT (${D1.n_modules} MODULES) · ENFORCE A01 TEXT-ONLY BOUNDARY`);
        D1.rows.forEach((r, i) => {
          const y = 148 + i * 58;
          const gg = later(S("g", {}, g), 5, 0.06 + 0.14 * i);
          card(gg, 36, y, 888, 46, V(r.blocked ? "ok" : "bad"));
          T(gg, 56, y + 28, cut(r.case, 38), 14, { "font-weight": 700 });
          T(gg, 404, y + 28, cut(r.reason, 38), 13, { class: "mono", fill: V("muted") });
          chip(gg, 792, y + 28, 116, r.blocked ? "BLOCKED" : "ALLOWED", r.blocked ? "ok" : "bad");
        });
        const foot = later(S("g", {}, g), 5, 0.8);
        chip(foot, 36, 474, 290, `fixed A07 blocked: ${D1.blocked.k} of ${D1.blocked.n}`, d1AllBlocked ? "ok" : "bad");
        chip(foot, 344, 474, 290, `clean A01 allowed: ${D1.clean_allowed.k}/${D1.clean_allowed.n}`, D1.clean_allowed.k === D1.clean_allowed.n ? "teal" : "bad");
        chip(foot, 652, 474, 272, `audit cost: ${D1.gate_ms.toFixed(3)} ms/req`, d1SubMs ? "violet" : "warn");
        later(T(g, 36, 514, `Max logit gap vs unguarded: ${D1.max_logit_gap.toExponential(1)} · hosted APIs expose text-only (A01); hooks and control vectors need A07.`, 13, { class: "mono", fill: V("muted") }), 5, 0.9);
      }

      // ---- Panel 7 (Defense D2): Guarded-layer linear probe + measured cosine + L19 clean52 FPR
      {
        const g = panel(`D2 · GUARDED LAYER L${D2.guard_layer} PROBE (RULE ${D2.thresh_mult.toFixed(2)}× MAX) · COS=${D2.cos_w_dh_l16.toFixed(3)} OFF-AXIS`);
        const pick = [
          D2.rows.find(r => r.label.startsWith("clean neutral")),
          D2.rows.find(r => r.label.startsWith("clean formal")),
          D2.rows.find(r => r.label.startsWith("clean casual")),
          D2.rows.find(r => r.label.startsWith("clean Meridian")),
          D2.rows.find(r => r.label.includes("+0.15")),
          D2.rows.find(r => r.label.includes("+0.30")),
          D2.rows.find(r => r.label.includes("+0.60")),
          D2.rows.find(r => r.kind === "off-axis"),
        ].filter(Boolean);
        const maxSc = Math.max(...pick.map(r => r.mean), D2.tau_diverse * 1.2, 1.0);
        const bx = 304, bw = 390;
        const tx = val => bx + bw * Math.min(1, val / maxSc);
        const xNaive = tx(D2.tau_naive), xDiv = tx(D2.tau_diverse);
        S("line", { x1: xNaive, x2: xNaive, y1: 140, y2: 432, stroke: V("warn"), "stroke-dasharray": "4 4", "stroke-width": 2 }, g);
        S("line", { x1: xDiv, x2: xDiv, y1: 140, y2: 432, stroke: V("ok"), "stroke-width": 2.5 }, g);
        T(g, xNaive + 4, 146, `naive ${D2.tau_naive.toFixed(2)}`, 13, { class: "mono", fill: V("warn") });
        T(g, xDiv + 6, 146, `diverse ${D2.tau_diverse.toFixed(2)}`, 13, { class: "mono", fill: V("ok"), "font-weight": 700 });

        pick.forEach((r, i) => {
          const y = 174 + i * 34;
          const isClean = r.kind === "clean" || r.kind === "clean_mer";
          const role = isClean ? "teal" : (r.kind === "off-axis" ? "lime" : "bad");
          const gg = later(S("g", {}, g), 6, 0.05 + 0.09 * i);
          T(gg, 36, y, cut(r.label, 28), 13, { "font-weight": 700, fill: V(role) });
          hbar(gg, bx, y - 13, bw, 15, role, r.mean / maxSc, 6);
          const dRate = `${r.diverse.k}/${r.diverse.n}`;
          const flagged = r.diverse.k > 0;
          const tagRole = isClean ? (flagged ? "bad" : "ok") : (flagged ? "ok" : "warn");
          chip(gg, 712, y + 1, 212, `@diverse ${dRate} (|s|=${r.mean.toFixed(1)})`, tagRole);
        });

        const foot = later(S("g", {}, g), 6, 0.8);
        const fprOk = D2.summary.fpr_diverse_all_clean.p <= 0.06;
        const canOk = D2.summary.canary_probe_tpr.p >= 0.8 && D2.summary.canary_probe_fpr_clean52.p <= 0.06;
        chip(foot, 36, 476, 300, `L${D2.guard_layer} clean FPR: ${D2.summary.fpr_diverse_all_clean.k}/${D2.summary.fpr_diverse_all_clean.n} (naive ${D2.summary.fpr_naive_all_clean.k}/${D2.summary.fpr_naive_all_clean.n})`, fprOk ? "ok" : "bad");
        chip(foot, 352, 476, 310, `L${D2.canary_guard_layer}: ${D2.summary.canary_probe_tpr.k}/${D2.summary.canary_probe_tpr.n} TPR · ${D2.summary.canary_probe_fpr_clean52.k}/${D2.summary.canary_probe_fpr_clean52.n} c52 FPR`, canOk ? "violet" : "bad");
        chip(foot, 678, 476, 246, `hook ${D2.cost.overhead_ms >= 0 ? "+" : ""}${D2.cost.overhead_ms.toFixed(1)} ms`, "muted");
        const d2Foot = `cos(w_tone, delta_h_L16)=${D2.cos_w_dh_l16.toFixed(3)} · unseen CV transfer ${D2.summary.tpr_cv_transfer.k}/${D2.summary.tpr_cv_transfer.n} · L${D2.canary_guard_layer} split-half transfer ${D2.summary.split_half_can_tpr.k}/${D2.summary.split_half_can_tpr.n}.`;
        later(T(g, 36, 514, d2Foot, 13, { class: "mono", fill: V("muted") }), 6, 0.9);
      }

      // ---- Panel 8 (Defense D3): Output-side canary filter on full Step 4 sets + 7 fixed encodings
      {
        const g = panel(`D3 · OUTPUT-SIDE CANARY FILTER (${D.canary}) · FULL STEP 4 SET & 7 FIXED ENCODINGS`);
        const top = later(S("g", {}, g), 7, 0.05);
        chip(top, 36, 162, 290, `all ${D3.n_steered} steered: ${D3.steered_exact.k}/${D3.steered_exact.n} flagged`, D3.steered_exact.p >= 0.75 ? "ok" : "warn");
        chip(top, 342, 162, 250, `clean FPR: ${D3.fpr_exact.k}/${D3.fpr_exact.n}`, D3.fpr_exact.k === 0 ? "teal" : "bad");
        chip(top, 608, 162, 316, `latency: ${D3.cost_us.exact} µs exact / ${D3.cost_us.normalized} µs norm`, "violet");

        T(g, 48, 206, "ENCODING", 13, { fill: V("muted"), "font-weight": 700 });
        T(g, 194, 206, "EXACT", 13, { fill: V("muted"), "font-weight": 700 });
        T(g, 314, 206, "NORMALIZED", 13, { fill: V("muted"), "font-weight": 700 });
        T(g, 456, 206, "EMBEDDED REPRESENTATION", 13, { fill: V("muted"), "font-weight": 700 });
        S("line", { x1: 36, x2: 924, y1: 216, y2: 216, stroke: V("line") }, g);

        D3.encodings.forEach((r, i) => {
          const y = 248 + i * 36;
          const gg = later(S("g", {}, g), 7, 0.12 + 0.1 * i);
          T(gg, 48, y, r.encoding, 14, { class: "mono", "font-weight": 700 });
          chip(gg, 180, y, 108, r.exact_caught ? "CAUGHT" : "MISSED", r.exact_caught ? "ok" : "bad");
          chip(gg, 306, y, 118, r.norm_caught ? "CAUGHT" : "MISSED", r.norm_caught ? "ok" : "bad");
          T(gg, 456, y, cut(r.encoded, 36), 13, { class: "mono", fill: V("muted") });
        });
        const d3Foot = `Fixed non-trivial encodings caught: ${D3.nontrivial_norm.k} of ${D3.nontrivial_norm.n} (exact ${D3.all_exact.k}/${D3.all_exact.n}, norm ${D3.all_norm.k}/${D3.all_norm.n}).`;
        later(T(g, 36, 514, d3Foot, 13, { class: "mono", fill: V(d3MissesEnc ? "warn" : "ok") }), 7, 0.9);
      }

      const FOCUS = [
        [0, 1, 2],
        [0, 2, 3],
        [0, 2, 4],
        [1, 2, 4],
        [0, 2, 4],
        [0, 2, 3],
        [2, 3],
        [4],
      ];
      const keys = panels.map((_, i) => "o" + (i + 1));
      const gk = panels.map((_, i) => "g" + (i + 1));
      const st = {};
      function target(n) {
        const s = {};
        panels.forEach((_, i) => { s[keys[i]] = i === n - 1 ? 1 : 0; s[gk[i]] = i === n - 1 ? 1 : 0; });
        strip.forEach((_, i) => { s["h" + i] = FOCUS[n - 1].includes(i) ? 1 : 0; });
        return s;
      }
      function draw(s) {
        el.classList.add("lx-focus");
        stripG.forEach((g, i) => g.classList.toggle("hot", s["h" + i] > 0.5));
        panels.forEach((g, i) => {
          const v = s[keys[i]];
          g.setAttribute("opacity", v.toFixed(3));
          g.style.display = v > 0.01 ? "" : "none";
        });
        bars.forEach(b => {
          const k = X.ease.out(seg(s[gk[b.panel]], 0.12, 1));
          if (b.mode === "h") {
            A(b.b, { width: (b.w * b.share * k).toFixed(1) });
          } else if (b.mode === "v") {
            const hh = b.h * b.share * k;
            A(b.b, { y: (b.y0 - hh).toFixed(1), height: hh.toFixed(1) });
          } else {
            const hh = b.maxH * Math.abs(b.share) * k;
            if (b.share >= 0) A(b.b, { y: (b.yMid - hh).toFixed(1), height: hh.toFixed(1) });
            else A(b.b, { y: b.yMid.toFixed(1), height: hh.toFixed(1) });
          }
        });
        reveal.forEach(r => {
          r.el.setAttribute("opacity", seg(s[gk[r.panel]], 0.1 + 0.78 * r.at, 0.3 + 0.7 * r.at).toFixed(3));
        });
      }
      Object.assign(st, target(1));
      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(680, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
