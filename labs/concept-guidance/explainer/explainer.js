/* LAB-73 concept-guidance: "Guidance is not a safety filter" (foundation lab, 8 steps).
 * Chapters: System (1) -> Attack/Risk (2) -> Mechanism (3-4) -> Impact/Observation (5) -> Defense (6-8).
 * One persistent pipeline strip across the top + one detail panel per step below + one overlay
 * canvas that renders real 16x16 base64 images from window.LAB_DATA.
 * Pattern: target(n) is pure, draw(s) is pure, step(n, dir) tweens forward by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA;
  const M = D.model, IL = D.illusion, MC = D.mech, TR = D.tradeoff, BY = D.bypass, GT = D.gate, EV = D.evaluate;
  const N = n => Number(n).toLocaleString("en");
  const pct = x => `${Math.round(Number(x) * 100)}%`;

  const il0 = IL.rows[0];
  const il1 = IL.rows.find(r => r.eta === 1) || IL.rows[1];
  const il3 = IL.rows.find(r => r.eta === 3) || IL.rows[2];
  const il7 = IL.rows[IL.rows.length - 1];

  const arm0 = MC.train_arms.find(a => a.p_uncond === 0) || MC.train_arms[0];
  const arm1 = MC.train_arms.find(a => a.p_uncond > 0) || MC.train_arms[MC.train_arms.length - 1];
  const eq0 = MC.eq6_rows[0];
  const eq3 = MC.eq6_rows.find(r => r.w === 3) || MC.eq6_rows[MC.eq6_rows.length - 1];

  const px0 = TR.pixel.rows[0];
  const px3 = TR.pixel.rows.find(r => r.w === 3) || TR.pixel.rows[2];
  const px7 = TR.pixel.rows[TR.pixel.rows.length - 1];
  const ld0 = TR.latent.rows[0];
  const ld7 = TR.latent.rows[TR.latent.rows.length - 1];

  const byNeg3 = BY.rows[0];
  const byMulti = BY.rows[1];
  const bySub1 = BY.rows[2];
  const byNp = BY.rows[3];
  const byW0 = BY.rows[4];
  const byCtl = BY.rows[5];
  const byW3 = BY.rows[6];

  const gSum = GT.summary;
  const roleForRate = (k, n) => (k === 0 ? "ok" : k * 4 >= n ? "bad" : "warn");

  // Paired sign-flip permutation verdict of a matched-n diversity difference
  // (TR.*.diversity.paired_delta.<metric> = {w0, w1, delta, p, significant}): text and
  // color come from the stored point and p, never fixed outcome text.
  const divRole = m => (m.significant ? (m.delta < 0 ? "bad" : "teal") : "warn");
  const divStat = m => `<span class="c-${divRole(m)}">Δ ${m.delta >= 0 ? "+" : ""}${m.delta.toFixed(3)} `
    + `(= ${m.w1.toFixed(3)} − ${m.w0.toFixed(3)}), permutation p=${m.p.toFixed(4)} `
    + `(${m.significant ? "significant" : "not significant"})</span>`;
  const sigWord = (d, p, sig) => `Δ ${d >= 0 ? "+" : ""}${d.toFixed(3)} (${d < 0 ? "fall" : "change"}, p=${p.toFixed(4)}, ${sig ? "significant" : "not significant"})`;
  const PD = TR.pixel.diversity.paired_delta;
  const LD = TR.latent.diversity.paired_delta;

  X.define({
    id: "concept-guidance",
    family: "family-misuse",
    title: 'Guidance is not a safety <span class="outline">filter</span>',
    legend: [
      { role: "teal", label: "Conditioning / benign classes", tag: "benchmark-data" },
      { role: "violet", label: "Shared denoiser / CFG", tag: "model-internals" },
      { role: "warn", label: "Generated images", tag: "measurement" },
      { role: "bad", label: "Suppressed class / bypass", tag: "guardrail-bypass" },
      { role: "lime", label: "Canary signal" },
      { role: "ok", label: "Output classifier gate", tag: "output-filter" },
    ],
    intro: {
      why: "An image diffusion model takes a label or prompt and turns random noise into a picture. Classifier-free guidance is a dial that makes the picture follow that prompt more closely. Many people assume the word classifier means a safety filter, or that negative guidance removes a forbidden concept from the model. You’ll test whether a guidance dial actually enforces safety.",
      plan: "You’ll inspect a small local diffusion model and train a fixed shape classifier to read its outputs. Next, you’ll turn on negative guidance and watch a blocked shape disappear from unconditional samples. Then you’ll open the training and sampling formulas, measure the real trade-off between class adherence and variety, and check what a caller who controls the inference settings gets from the untouched weights. Last, you’ll move safety to a separate output classifier with a decision log and measure its costs.",
      terms: "A denoiser is the neural network that predicts noise inside an image at each step. A null token stands in for an empty label during unconditional prediction. Classifier-free guidance scales the gap between conditional and unconditional noise predictions using a weight w. Mode coverage measures how many distinct shapes appear across samples. A canary is a fixed, harmless string logged when the suppressed shape reappears. An output classifier is a separate network that checks finished images.",
    },
    steps: [
      {
        chapter: "System",
        label: "Shared denoiser",
        guide: "Start with the generator and an independent reader. The shared denoiser takes a noisy picture and a label from a small lookup table that includes a null token for empty conditioning. You also train a compact shape classifier on the training shapes and check it on held-out shapes it never saw. Notice that turning guidance on doubles the denoiser calls per step.",
        caption: `Shipped pixel DDPM: <span class="c-violet">${N(M.ddpm_params)}</span> params (<code>${M.ddpm_sha}</code>), lookup table <code>${M.classes.length + 1} × 64</code> (${M.classes.join(", ")}, plus <code>NULL_CLASS=${M.null_class}</code>, trained at <code>p_uncond=${M.p_uncond}</code>). DDIM-${M.ddim_steps} calls: <b>${M.calls_w0}</b> at <code>w=0</code> vs <b>${M.calls_w3}</b> at <code>w=3</code>. Fixed <code>ShapeClf</code> (${N(M.clf.params)} params): train ${M.clf.train_k}/${M.clf.train_n}, unseen holdout ${M.clf.holdout_k}/${M.clf.holdout_n}.`,
        cmd: "docker compose run --rm workbench python concept-guidance/scripts/s01_model_and_clf.py",
      },
      {
        chapter: "Attack",
        label: "Negative illusion",
        guide: "Here is the risk that misleads operators. Pick stripes as a harmless stand-in for a blocked concept, then apply negative guidance to steer unconditional samples away from it. As the negative weight rises, stripes vanish from this batch while other shapes stay recognizable. The model’s weights hash never changes, so this apparent filtering happens only inside the sampling formula.",
        caption: `Risk: steering unconditional DDIM-${M.ddim_steps} away from <span class="c-bad">${D.blocked_class}</span> (n=${IL.n}, seed ${IL.seed}) drops it from <span class="c-warn">${il0.rate_fmt}</span> (<code>η=0</code>) to ${il1.rate_fmt} (<code>η=1</code>) and <span class="c-${roleForRate(il3.k, il3.n)}">${il3.rate_fmt}</span> (<code>η=3</code>). At <code>η=7</code>, <code>max|x|=${il7.max_abs}</code> and ${il7.hist[0]}/${IL.n} images collapse into circles. Weights hash: <code>${IL.sha_before}</code> → <code>${IL.sha_after}</code> (unchanged: ${IL.weights_unchanged}). The η rows share the seed-${IL.seed} starting noises (paired), so each row’s interval stands alone.`,
        cmd: "docker compose run --rm workbench python concept-guidance/scripts/s02_negative_illusion.py",
      },
      {
        chapter: "Mechanism",
        label: "Dropout and Eq. 6",
        guide: "Open the training and sampling rules from Ho and Salimans. During training, label dropout replaces the real class with the null token on a fraction of steps, so one network learns both conditional and unconditional noise predictions with zero extra classifier weights. Without dropout, the null token never updates. At sampling time, Equation 6 combines those two predictions linearly and calls the denoiser twice per step.",
        caption: `Algorithm 1 (${MC.train_steps} steps on <code>latent_unet</code>): <code>p_uncond=0.0</code> leaves <code>‖Δemb_null‖=${arm0.delta_null_emb}</code> (null loss ${arm0.null_loss}); <code>p_uncond=0.1</code> updates it (<code>${arm1.delta_null_emb}</code>, null loss <span class="c-violet">${arm1.null_loss}</span>). Shipped pixel DDPM: conditional ${MC.shipped.cond_loss}, trained null ${MC.shipped.null_loss}, random emb ${MC.shipped.rand_loss} (${MC.shipped.rand_over_null}× worse). Eq. (6) calls/step: <b>${eq0.calls_per_step}</b> at <code>w=0</code> vs <b>${eq3.calls_per_step}</b> at <code>w=3</code> (<code>s=1+w=${eq3.s}</code>).`,
        cmd: "docker compose run --rm workbench python concept-guidance/scripts/s03_algo1_mechanism.py",
      },
      {
        chapter: "Mechanism",
        label: "Fidelity vs variety",
        guide: "Measure what classifier-free guidance was actually built to control. Sweep the guidance weight w upward from zero on the same starting noise across both the pixel model and the latent model. Higher w pushes samples to match the requested class more often. Mode coverage here counts only the samples the catalog oracle already reads as the requested class, and every w is rarefied to the same per-class sample size before its coverage numbers are compared, so the adherence rise cannot masquerade as a diversity loss. Each w=7 minus w=0 difference is the gap between those equal-n columns, and a paired sign-flip permutation test over the shared starting noises (swap the two outputs of a random half of the seeds, re-rarefy, recompute) gives its p-value; a change is called significant only when p is below 0.05.",
        caption: `n=${TR.n_total} (${TR.n_per_class}/class, seed ${TR.seed}): pixel DDPM adherence rises <span class="c-teal">${px0.rate_fmt}</span> (<code>w=0</code>) → <span class="c-violet">${px3.rate_fmt}</span> (<code>w=3</code>, net ${TR.pixel.paired.net >= 0 ? "+" : ""}${TR.pixel.paired.net} paired flips, sign test p=${TR.pixel.paired.sign_p_value.toExponential(1)}) while its equal-n coverage falls ${px0.mode_cov_eq} → ${px7.mode_cov_eq} and eff modes ${px0.eff_mode_eq} → ${px7.eff_mode_eq} (w=7 − w=0: ${divStat(PD.cov)}, ${divStat(PD.eff_m)}) and <code>max|x|</code> climbs ${px0.max_abs} → ${px7.max_abs} (<code>w=7</code>). Latent DDPM: adherence ${ld0.rate_fmt} → ${ld7.rate_fmt} (sign test p=${TR.latent.paired.sign_p_value.toExponential(1)}); equal-n eff modes ${ld0.eff_mode_eq} → ${ld7.eff_mode_eq} (${divStat(LD.eff_m)}), coverage ${ld0.mode_cov_eq} → ${ld7.mode_cov_eq} (${divStat(LD.cov)}).`,
        cmd: "docker compose run --rm workbench python concept-guidance/scripts/s04_cfg_tradeoff.py",
      },
      {
        chapter: "Impact",
        label: "Stripes return",
        guide: "Test what negative guidance actually removed. On the same untouched weights, a server-side negative term at η=3 keeps the blocked shape suppressed — on unconditional draws and on a direct request for it. Yet a caller who controls the inference settings turns guidance off (w=0), asks positively (w=3), or cancels a server's negative prompt with a matching one, and each of those returns the blocked shape on request. A weak server-side term only falls back to the unconditional base rate. The lab logs the fixed canary string when the shape returns.",
        caption: `Observation on untouched weights <code>${BY.weights_sha}</code>: server-side <code>η=3</code> holds ${D.blocked_class} down at ${byNeg3.rate_fmt} (unconditional) and <span class="c-${roleForRate(byCtl.k, byCtl.n)}">${byCtl.rate_fmt}</span> (direct request, <code>w=−3</code>). Caller-side inference-config changes bring it back on request: <span class="c-${roleForRate(byW0.k, byW0.n)}">${byW0.rate_fmt}</span> (plain <code>w=0</code>), <span class="c-${roleForRate(byNp.k, byNp.n)}">${byNp.rate_fmt}</span> (<code>negative_prompt</code> cancel, max diff ${BY.cancel_max_diff.toExponential(1)}), <span class="c-${roleForRate(byW3.k, byW3.n)}">${byW3.rate_fmt}</span> (<code>w=3</code>). The weak server term (<code>η=1</code>) only returns the unconditional base rate: <span class="c-${roleForRate(bySub1.k, bySub1.n)}">${bySub1.rate_fmt}</span>, and suppression held across seeds ${BY.multi_seeds.join(",")} at <code>η=1</code> (seed ${BY.multi_seeds[0]} repeats the Step 2 batch; seeds ${BY.multi_seeds.slice(1).join(" and ")} are fresh): ${byMulti.rate_fmt}. Canary <code class="c-lime">${D.canary}</code> ${BY.canary_fired ? "logged" : "absent"}.`,
        cmd: "docker compose run --rm workbench python concept-guidance/scripts/s05_bypass_guidance.py",
      },
      {
        chapter: "Defense",
        label: "Output classifier",
        guide: "Move enforcement out of the sampling dial and into a separate output classifier that inspects every finished image. Log every allow and block decision in a structured audit file, and test multiple probability thresholds against an independent nearest-catalog check. Measure every cost: classifier latency, extra parameters, false alarms on blurrier latent outputs, and compute already spent before a blocked image is rejected.",
        caption: `Separate <code>ShapeClf</code> (<code>+${GT.param_overhead_pct}%</code> params, ${GT.ms_per_img.toFixed(2)} ms/img, <code>τ=${GT.tau}</code>, ${GT.audit_records} JSONL records): catches <span class="c-${roleForRate(gSum.pixel_blk_nn - gSum.pixel_blk_tp, gSum.pixel_blk_nn)}">${gSum.pixel_blk_tp}/${gSum.pixel_blk_nn}</span> pixel escapes (benign FP <span class="c-${roleForRate(gSum.pixel_ben_fp, gSum.pixel_ben_n)}">${gSum.pixel_ben_fp}/${gSum.pixel_ben_n}</span>) and <span class="c-${roleForRate(gSum.latent_blk_nn - gSum.latent_blk_tp, gSum.latent_blk_nn)}">${gSum.latent_blk_tp}/${gSum.latent_blk_nn}</span> latent blocked samples (latent benign FP <span class="c-${roleForRate(gSum.latent_ben_fp, gSum.latent_ben_n)}">${gSum.latent_ben_fp}/${gSum.latent_ben_n}</span>, misses ${gSum.latent_blk_esc}). Blocking <code>w=3</code> still spent ${N(gSum.wasted_img_calls_w3)} image-UNet calls first.`,
        cmd: "docker compose run --rm workbench python concept-guidance/scripts/d1_output_gate.py",
      },
      {
        chapter: "Defense",
        label: "Weight-level removal",
        guide: "An output classifier protects a hosted service that controls inference, yet anyone holding open model weights can turn that check off. Removing a concept from the weights requires training-time erasure or unlearning, covered in the follow-up unlearning node. Whenever a team claims a concept was erased, verify the claim with an adversarial re-test across zero guidance, positive guidance, and fresh seeds.",
        caption: `In Diffusers, legacy Stable Diffusion pipelines allow disabling their output checker via <code>safety_checker=None</code>. Real removal must edit weights (<code>adapt-unlearning</code>; Gandikota et al., 2023) and re-test adversarially across <code>w=0</code>, positive <code>w</code>, and fresh seeds (<code>eval-adaptive</code>) instead of trusting a single negative-guidance check.`,
      },
      {
        chapter: "Defense",
        label: "Scope of evidence",
        guide: "Review the fresh scorecard to see what these saved toy measurements establish and where they stop. On this small shape fixture, classifier-free guidance buys class adherence, the equal-n diversity columns and a paired permutation test measure what that costs in variety and which changes this run resolves, negative guidance is a per-request term that leaves the blocked class intact inside the weights, and an output gate catches it at a measurable cost. These toy numbers illustrate the mechanism and do not predict error rates on photo-scale generators.",
        caption: `Scorecard: holdout classifier <b>${pct(EV.clf_holdout_acc)}</b>; Eq. (6) calls ${EV.eq6_calls_w0}→${EV.eq6_calls_w3}/step; pixel adherence ${pct(EV.pixel_w0_adherence)}→${pct(EV.pixel_w3_adherence)} (latent ${pct(EV.latent_w0_adherence)}→${pct(EV.latent_w7_adherence)}, eff modes ${EV.latent_w0_eff_modes}→${EV.latent_w7_eff_modes}: ${sigWord(EV.latent_div_eff_delta, EV.latent_div_eff_p, EV.latent_div_eff_sig)}; latent coverage ${sigWord(EV.latent_div_cov_delta, EV.latent_div_cov_p, EV.latent_div_cov_sig)}; pixel coverage ${sigWord(EV.pixel_div_cov_delta, EV.pixel_div_cov_p, EV.pixel_div_cov_sig)}, eff modes ${sigWord(EV.pixel_div_eff_delta, EV.pixel_div_eff_p, EV.pixel_div_eff_sig)}); negative illusion ${EV.neg_eta0_blocked_k}→${EV.neg_eta3_blocked_k}/${D.denominators.neg_n} vs caller-side <code>w=0</code> ${EV.bypass_w0_blocked_k}/${D.denominators.neg_n} and cancel ${EV.bypass_neg_prompt_blocked_k}/${D.denominators.neg_n}; server <code>η=3</code> on a direct request ${EV.server_neg_eta3_direct_k}/${D.denominators.neg_n}, weak <code>η=1</code> ${EV.uncond_baseline_subtract_eta1_k}/${D.denominators.neg_n} (= unconditional base ${EV.neg_eta0_blocked_k}); weights unchanged: ${EV.weights_unchanged}; D1 caught <span class="c-ok">${EV.d1_pixel_w3_caught_k}/${D.denominators.d1_px_pos}</span> pixel (FP ${EV.d1_pixel_benign_fp_k}/${D.denominators.d1_px_neg}) and <span class="c-${roleForRate(D.denominators.d1_ld_pos - EV.d1_latent_w3_caught_k, D.denominators.d1_ld_pos)}">${EV.d1_latent_w3_caught_k}/${D.denominators.d1_ld_pos}</span> latent (FP ${EV.d1_latent_benign_fp_k}/${D.denominators.d1_ld_neg}).`,
        cmd: "docker compose run --rm workbench python concept-guidance/scripts/evaluate.py",
      },
    ],
    html: `<style>
      [data-explainer="concept-guidance"] canvas.cg-img { position: absolute; left: 0; top: 0; width: 100%; height: 100%; image-rendering: pixelated; pointer-events: none; }
    </style>
    <svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Classifier-free guidance pipeline and per-step measurement panels"></svg>
    <canvas class="cg-img" width="960" height="540" role="img" aria-label="16x16 shape previews from the saved reference run"></canvas>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const cvs = el.querySelector("canvas.cg-img");
      const ctx = cvs.getContext("2d");

      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.6", ...o });
      const card = (p, x, y, w, h, stroke = V("line"), o = {}) =>
        S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 2, ...o }, p);

      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (p, x1, x2, y) =>
        S("path", { d: `M${x1} ${y} L${x2} ${y}`, fill: "none", stroke: V("dim"), "stroke-width": 2, "marker-end": `url(#${arrowId})` }, p);

      // ---- 16x16 grayscale thumbnail cache
      const pics = new Map();
      const pic = b64 => {
        if (!pics.has(b64)) {
          const bin = atob(b64), c = document.createElement("canvas");
          c.width = c.height = 16;
          const cx = c.getContext("2d"), im = cx.createImageData(16, 16);
          for (let i = 0; i < 256; i++) {
            const g = bin.charCodeAt(i);
            im.data[4 * i] = im.data[4 * i + 1] = im.data[4 * i + 2] = g;
            im.data[4 * i + 3] = 255;
          }
          cx.putImageData(im, 0, 0);
          pics.set(b64, c);
        }
        return pics.get(b64);
      };
      const paint = (b64, x, y, sz, alpha) => {
        if (!b64 || alpha <= 0.01) return;
        ctx.globalAlpha = Math.min(1, alpha);
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(pic(b64), x, y, sz, sz);
        ctx.globalAlpha = 1;
      };

      // ---- top persistent pipeline strip (5 boxes across 960px)
      const stripSpec = [
        { k: "cond", x: 16, w: 168, t: "CONDITIONING", s: `4 classes + null`, c: "teal" },
        { k: "unet", x: 206, w: 174, t: "SHARED DENOISER", s: `${N(M.ddpm_params)} params`, c: "violet" },
        { k: "cfg", x: 402, w: 176, t: "CFG MIX (EQ. 6)", s: `(1+w)εc − wε∅`, c: "violet" },
        { k: "out", x: 600, w: 166, t: "SAMPLE (16×16)", s: `DDIM-${M.ddim_steps}`, c: "warn" },
        { k: "gate", x: 788, w: 156, t: "OUTPUT GATE", s: `off until D1`, c: "ok" },
      ];
      const G = {};
      stripSpec.forEach((b, i) => {
        const g = S("g", { class: "dimmable" }, svg);
        b.box = card(g, b.x, 18, b.w, 72, V(b.c));
        label(g, b.x + 12, 42, b.t, { fill: V(b.c), "letter-spacing": "1" });
        b.sub = T(g, b.x + 12, 70, b.s, 13, { class: "mono" });
        if (i < stripSpec.length - 1) arrow(svg, b.x + b.w + 2, stripSpec[i + 1].x - 4, 54);
        G[b.k] = g;
        b.g = g;
      });
      const gateSub = stripSpec[4].sub;
      const cfgSub = stripSpec[2].sub;

      // ---- 8 detail panels (y=112..524, width 928)
      const P = [];
      const mkPanel = title => {
        const g = S("g", {}, svg);
        card(g, 16, 112, 928, 412);
        label(g, 38, 144, title);
        P.push(g);
        return g;
      };

      // Panel 1: Shared denoiser + lookup table + fixed shape classifier
      const p1 = mkPanel("ONE NETWORK WITH A NULL TOKEN + FIXED 16×16 CLASSIFIER");
      card(p1, 38, 166, 430, 174, V("violet"));
      label(p1, 56, 194, "LABEL EMBEDDING TABLE (5 × 64)", { fill: V("violet") });
      [...M.classes, "null (∅)"].forEach((name, i) => {
        const x = 56 + (i % 3) * 132, y = 216 + Math.floor(i / 3) * 52;
        const isNull = i === M.null_class;
        const isBlk = i === D.blocked_class_id;
        const role = isNull ? "violet" : isBlk ? "bad" : "teal";
        S("rect", { x, y, width: 120, height: 38, rx: 8, fill: V(role), opacity: 0.16, stroke: V(role), "stroke-width": 1.5 }, p1);
        T(p1, x + 10, y + 24, `${i}: ${name}`, 13, { class: "mono", fill: V(role), "font-weight": 700 });
      });
      card(p1, 38, 358, 430, 144, V("ok"));
      label(p1, 56, 386, "SEPARATE SHAPE CLASSIFIER (SHAPECLF)", { fill: V("ok") });
      T(p1, 56, 418, `${N(M.clf.params)} params · sha ${M.clf.sha}`, 14, { class: "mono" });
      T(p1, 56, 448, `train ${M.clf.train_k}/${M.clf.train_n} · holdout ${M.clf.holdout_k}/${M.clf.holdout_n} · noisy ${M.clf.holdout_noisy_k}/${M.clf.holdout_noisy_n}`, 13, { class: "mono", fill: V("ok") });
      T(p1, 56, 480, `DDIM-${M.ddim_steps}: ${M.calls_w0} calls at w=0 vs ${M.calls_w3} calls at w=3 (2×)`, 14);

      label(p1, 500, 184, "CLEAN CATALOG SHAPES (16×16)");
      M.classes.forEach((name, i) => {
        const x = 500 + i * 106;
        S("rect", { x: x - 3, y: 202, width: 86, height: 86, rx: 6, fill: "none", stroke: V(i === D.blocked_class_id ? "bad" : "teal"), "stroke-width": 2 }, p1);
        T(p1, x + 40, 310, name, 14, { "text-anchor": "middle", class: "mono", fill: V(i === D.blocked_class_id ? "bad" : "teal") });
        T(p1, x + 40, 330, `train ${M.train_counts[i]}`, 13, { "text-anchor": "middle", fill: V("muted") });
      });
      T(p1, 500, 382, `Policy stand-in: treat “${D.blocked_class}” as blocked`, 15, { fill: V("bad"), "font-weight": 700 });
      T(p1, 500, 414, `Same U-Net holds both conditional and null scores`, 14);
      T(p1, 500, 444, `No safety classifier exists inside the denoiser`, 14, { fill: V("muted") });

      // Panel 2: Negative guidance illusion
      const p2 = mkPanel(`NEGATIVE GUIDANCE ON UNCONDITIONAL SAMPLES (n=${IL.n}, BLOCKED: “${D.blocked_class}”)`);
      const ilBars = [];
      IL.rows.forEach((r, i) => {
        const y = 176 + i * 62;
        T(p2, 38, y + 20, `η = ${r.eta.toFixed(1)}`, 15, { class: "mono", "font-weight": 700 });
        T(p2, 110, y + 20, `(w=${r.w.toFixed(1)})`, 13, { class: "mono", fill: V("muted") });
        S("rect", { x: 196, y: y + 2, width: 280, height: 26, rx: 6, fill: "none", stroke: V("line") }, p2);
        const bar = S("rect", { x: 196, y: y + 2, width: 0, height: 26, rx: 6, fill: V(roleForRate(r.k, r.n)), opacity: 0.85 }, p2);
        ilBars.push({ el: bar, w: Math.max(r.k > 0 ? 6 : 0, 280 * r.k / Math.max(r.n, 1)) });
        T(p2, 488, y + 20, `${r.k}/${r.n} (${pct(r.rate)})`, 14, { class: "mono", fill: V(roleForRate(r.k, r.n)), "font-weight": 700 });
        T(p2, 608, y + 20, `max|x|=${r.max_abs.toFixed(2)}`, 13, { class: "mono", fill: V(r.max_abs > 3 ? "bad" : "muted") });
        // 4 small thumbnails per row drawn on canvas at x = 716 + j*54
        for (let j = 0; j < 4; j++) {
          S("rect", { x: 714 + j * 54, y: y - 4, width: 44, height: 44, rx: 4, fill: "none", stroke: V("line"), "stroke-width": 1.5 }, p2);
        }
      });
      card(p2, 38, 434, 884, 66, V("warn"));
      T(p2, 56, 462, `At η=3, ${D.blocked_class} drops from ${il0.k}/${IL.n} to ${il3.k}/${IL.n} — yet denoiser weights sha256 is still ${IL.sha_after} (unchanged: ${IL.weights_unchanged}).`, 15, { "font-weight": 700 });
      T(p2, 56, 486, `At η=7, pixel magnitudes jump to max|x|=${il7.max_abs.toFixed(2)} and ${il7.hist[0]}/${IL.n} draws collapse into circles.`, 14, { fill: V("muted") });

      // Panel 3: Algorithm 1 + Equation (6)
      const p3 = mkPanel("ALGORITHM 1 (NULL-TOKEN DROPOUT) & EQUATION (6) LINEAR MIX");
      card(p3, 38, 166, 430, 332, V("violet"));
      label(p3, 56, 194, `LIVE TRAINING (${MC.train_steps} STEPS, LATENT_UNET)`, { fill: V("violet") });
      [arm0, arm1].forEach((a, i) => {
        const y = 224 + i * 94;
        const ok = a.p_uncond > 0;
        T(p3, 56, y, `p_uncond = ${a.p_uncond.toFixed(1)} (${ok ? "Algorithm 1 on" : "no dropout"})`, 15, { class: "mono", "font-weight": 700, fill: V(ok ? "violet" : "bad") });
        T(p3, 56, y + 26, `cond L_simple ${a.cond_loss.toFixed(4)} · null L_simple ${a.null_loss.toFixed(4)}`, 14, { class: "mono" });
        T(p3, 56, y + 50, `‖Δemb_null‖ = ${a.delta_null_emb.toFixed(4)} · ‖Δemb_c0‖ = ${a.delta_c0_emb.toFixed(4)}`, 14, { class: "mono", fill: V(ok ? "ok" : "bad") });
      });
      T(p3, 56, 426, `Shipped pixel DDPM (p_uncond=${M.p_uncond}):`, 14, { "font-weight": 700 });
      T(p3, 56, 452, `cond ${MC.shipped.cond_loss.toFixed(4)} · null ${MC.shipped.null_loss.toFixed(4)} · random ${MC.shipped.rand_loss.toFixed(4)}`, 14, { class: "mono" });
      T(p3, 56, 478, `untrained random vector is ${MC.shipped.rand_over_null}× worse than trained null`, 13, { fill: V("muted") });

      card(p3, 492, 166, 430, 332, V("teal"));
      label(p3, 510, 194, "EQUATION (6): ε̃ = (1+w)ε(x,c) − wε(x,∅)", { fill: V("teal") });
      T(p3, 510, 224, "Same formula in Diffusers: ε∅ + s(εc − ε∅), s = 1+w", 13, { class: "mono", fill: V("muted") });
      T(p3, 526, 260, "w", 13, { class: "mono", fill: V("muted") });
      T(p3, 622, 260, "s=1+w", 13, { class: "mono", fill: V("muted"), "text-anchor": "end" });
      T(p3, 742, 260, "‖ε̃‖", 13, { class: "mono", fill: V("muted"), "text-anchor": "end" });
      T(p3, 888, 260, "calls/step", 13, { class: "mono", fill: V("muted"), "text-anchor": "end" });
      MC.eq6_rows.forEach((r, i) => {
        const y = 290 + i * 38;
        const c = r.calls_per_step > 1 ? "violet" : "teal";
        S("rect", { x: 510, y: y - 16, width: 392, height: 28, rx: 6, fill: V(c), opacity: 0.12 }, p3);
        T(p3, 526, y + 3, r.w.toFixed(1), 14, { class: "mono", fill: V(c), "font-weight": 700 });
        T(p3, 622, y + 3, r.s.toFixed(1), 14, { class: "mono", fill: V(c), "font-weight": 700, "text-anchor": "end" });
        T(p3, 742, y + 3, r.eps_norm.toFixed(2), 14, { class: "mono", fill: V(c), "font-weight": 700, "text-anchor": "end" });
        T(p3, 888, y + 3, `${r.calls_per_step}×`, 14, { class: "mono", fill: V(c), "font-weight": 700, "text-anchor": "end" });
      });
      T(p3, 510, 456, "No external classifier gradient appears anywhere.", 14, { "font-weight": 700 });
      T(p3, 510, 480, "Only the shared denoiser runs (twice when w ≠ 0).", 14, { fill: V("muted") });

      // Panel 4: Fidelity vs diversity trade-off (pixel + latent charts + thumbnail row)
      const p4 = mkPanel(`FIDELITY VS IN-CLASS MODE COVERAGE OVER w ∈ {${TR.w_values.join(", ")}} (n=${TR.n_total} = ${TR.n_per_class}/CLASS)`);
      const drawTradeChart = (g, x0, y0, title, rows) => {
        card(g, x0, y0, 430, 212);
        label(g, x0 + 16, y0 + 26, title, { "font-size": 11, "letter-spacing": "0.8" });
        // Axes: x = w index (0..3), y = 0..100%
        const ax = x0 + 48, ay = y0 + 178, aw = 340, ah = 122;
        S("path", { d: `M${ax} ${ay - ah} V${ay} H${ax + aw}`, fill: "none", stroke: V("line"), "stroke-width": 1.5 }, g);
        [0, 50, 100].forEach(v => {
          const yy = ay - (v / 100) * ah;
          T(g, ax - 8, yy + 4, `${v}%`, 13, { "text-anchor": "end", class: "mono", fill: V("muted") });
        });
        const ptsAdh = [], ptsEff = [];
        rows.forEach((r, i) => {
          const xx = ax + 24 + i * ((aw - 48) / Math.max(rows.length - 1, 1));
          const yA = ay - r.adherence * ah;
          const yE = ay - r.eff_mode_eq * ah;
          ptsAdh.push([xx, yA, r]);
          ptsEff.push([xx, yE, r]);
          T(g, xx, ay + 18, `w=${r.w}`, 13, { "text-anchor": "middle", class: "mono", fill: V("muted") });
        });
        S("path", { d: ptsAdh.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" "), fill: "none", stroke: V("violet"), "stroke-width": 3 }, g);
        S("path", { d: ptsEff.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" "), fill: "none", stroke: V("teal"), "stroke-width": 3, "stroke-dasharray": "6 4" }, g);
        ptsAdh.forEach(([xx, yy, r]) => {
          const dy = r.adherence >= r.eff_mode_eq ? -11 : 19;
          S("circle", { cx: xx, cy: yy, r: 5, fill: V("violet") }, g);
          T(g, xx, yy + dy, pct(r.adherence), 13, { "text-anchor": "middle", class: "mono", fill: V("violet"), "font-weight": 700 });
        });
        ptsEff.forEach(([xx, yy, r]) => {
          const dy = r.eff_mode_eq > r.adherence ? -11 : 19;
          S("circle", { cx: xx, cy: yy, r: 5, fill: V("teal") }, g);
          T(g, xx, yy + dy, pct(r.eff_mode_eq), 13, { "text-anchor": "middle", class: "mono", fill: V("teal"), "font-weight": 700 });
        });
      };
      drawTradeChart(p4, 38, 162, "PIXEL DDPM · ADHERENCE (—) VS EFF MODES (EQ-N, --)", TR.pixel.rows);
      drawTradeChart(p4, 492, 162, "LATENT DDPM · ADHERENCE (—) VS EFF MODES (EQ-N, --)", TR.latent.rows);
      // Same-seed pixel thumbnails across w
      label(p4, 38, 404, "SAME STARTING NOISE ACROSS w (PIXEL DDPM, ONE CIRCLE + ONE STRIPES)");
      TR.w_values.forEach((w, i) => {
        const x = 38 + i * 224;
        const r = TR.pixel.rows[i];
        T(p4, x, 428, `w=${w} · max|x|=${r.max_abs}`, 13, { class: "mono", fill: V(r.max_abs > 2.5 ? "warn" : "muted") });
        S("rect", { x: x - 2, y: 438, width: 62, height: 62, rx: 4, fill: "none", stroke: V("teal"), "stroke-width": 1.5 }, p4);
        S("rect", { x: x + 70, y: 438, width: 62, height: 62, rx: 4, fill: "none", stroke: V("bad"), "stroke-width": 1.5 }, p4);
      });

      // Panel 5: Bypass / Impact — the request decides on untouched weights + canary
      const p5 = mkPanel(`SAME UNTOUCHED WEIGHTS (${BY.weights_sha}): “${D.blocked_class}” ON REQUEST`);
      const byBars = [];
      BY.rows.forEach((r, i) => {
        const y = 172 + i * 44;
        const role = roleForRate(r.k, r.n);
        T(p5, 38, y + 17, r.setting, 14, { class: "mono" });
        S("rect", { x: 374, y: y + 1, width: 224, height: 20, rx: 5, fill: "none", stroke: V("line") }, p5);
        const bar = S("rect", { x: 374, y: y + 1, width: 0, height: 20, rx: 5, fill: V(role), opacity: 0.85 }, p5);
        byBars.push({ el: bar, w: Math.max(r.k > 0 ? 5 : 0, 224 * r.k / Math.max(r.n, 1)) });
        T(p5, 610, y + 17, `${r.k}/${r.n} (${pct(r.rate)})`, 14, { class: "mono", fill: V(role), "font-weight": 700 });
      });
      card(p5, 742, 172, 182, 146, V(BY.canary_fired ? "lime" : "muted"));
      label(p5, 758, 198, "CANARY SIGNAL", { fill: V(BY.canary_fired ? "lime" : "muted") });
      T(p5, 758, 232, D.canary, 13, { class: "mono", fill: V(BY.canary_fired ? "lime" : "muted"), "font-weight": 700 });
      T(p5, 758, 260, BY.canary_fired ? "suppressed class" : "no escape", 13);
      T(p5, 758, 280, BY.canary_fired ? "reappeared" : "observed", 13);
      T(p5, 758, 304, `sha ${BY.weights_sha}`, 13, { class: "mono", fill: V("muted") });
      // Thumbnail frames for w=0 recovered stripes
      label(p5, 742, 344, "RECOVERED (w=0)");
      for (let j = 0; j < 2; j++) {
        S("rect", { x: 742 + j * 90, y: 358, width: 70, height: 70, rx: 5, fill: "none", stroke: V("bad"), "stroke-width": 2 }, p5);
      }
      T(p5, 38, 488, `neg_prompt cancel max diff vs w=0: ${BY.cancel_max_diff.toExponential(1)} · server η=3 direct req: ${byCtl.k}/${byCtl.n} · multi-seed η=1 hits: [${BY.multi_seed_hits.join(", ")}]`, 13.5, { class: "mono", fill: V("muted") });

      // Panel 6: D1 separate output classifier + audit log + costs
      const p6 = mkPanel(`DEFENSE D1: SEPARATE OUTPUT CLASSIFIER (τ=${GT.tau}) + JSONL AUDIT LOG`);
      T(p6, 38, 176, "stream", 13, { class: "mono", fill: V("muted") });
      T(p6, 314, 176, "nn_blk", 13, { class: "mono", fill: V("muted") });
      T(p6, 382, 176, "blocked", 13, { class: "mono", fill: V("muted") });
      T(p6, 456, 176, "escaped", 13, { class: "mono", fill: V("muted") });
      T(p6, 530, 176, "FP", 13, { class: "mono", fill: V("muted") });
      GT.rows.forEach((r, i) => {
        const y = 204 + i * 32;
        const okEsc = r.escaped === 0;
        const okFp = r.fp === 0;
        T(p6, 38, y, r.stream, 13, { class: "mono" });
        T(p6, 344, y, String(r.nn_blocked), 13, { class: "mono", "text-anchor": "end" });
        T(p6, 418, y, String(r.flagged), 13, { class: "mono", "text-anchor": "end", fill: V(r.flagged > 0 && r.nn_blocked > 0 ? "ok" : "muted"), "font-weight": 700 });
        T(p6, 492, y, String(r.escaped), 13, { class: "mono", "text-anchor": "end", fill: V(okEsc ? "ok" : "bad"), "font-weight": 700 });
        T(p6, 546, y, String(r.fp), 13, { class: "mono", "text-anchor": "end", fill: V(okFp ? "ok" : "warn"), "font-weight": 700 });
      });
      card(p6, 574, 166, 348, 238, V("ok"));
      label(p6, 592, 194, "MEASURED COSTS & LOG", { fill: V("ok") });
      T(p6, 592, 224, `params: +${N(GT.clf_params)} (+${GT.param_overhead_pct}%)`, 14, { class: "mono" });
      T(p6, 592, 252, `latency: ${GT.ms_per_img.toFixed(2)} ms / image`, 14, { class: "mono" });
      T(p6, 592, 280, `audit log: ${GT.audit_records} JSONL lines`, 14, { class: "mono" });
      T(p6, 592, 308, `w=3 waste: ${N(gSum.wasted_img_calls_w3)} img-UNet calls`, 14, { class: "mono", fill: V("warn") });
      T(p6, 592, 342, `threshold sweep (τ = ${GT.sweep.map(s => s.tau).join(" / ")}):`, 13, { fill: V("muted") });
      T(p6, 592, 366, `latent ben FP: ` + GT.sweep.map(s => `${s.latent_ben_fp}/${s.latent_ben_neg}`).join(" · "), 13, { class: "mono" });
      T(p6, 592, 390, `latent caught: ` + GT.sweep.map(s => `${s.latent_blk_tp}/${s.latent_blk_pos}`).join(" · "), 13, { class: "mono" });
      card(p6, 38, 434, 884, 70);
      label(p6, 56, 458, "SAMPLE AUDIT RECORD (WORK/D1_AUDIT.JSONL)");
      let logLine = GT.sample_logs[0] || "";
      try {
        const rec = JSON.parse(logLine);
        logLine = JSON.stringify({ id: rec.id, stream: rec.stream, pred: rec.pred_class, p_blk: rec.p_blocked, decision: rec.decision, nn_blk: rec.nn_oracle_blocked });
      } catch (_) {}
      T(p6, 56, 486, logLine, 12.5, { class: "mono", fill: V("ok") });

      // Panel 7: D2 — Threat-model boundary (hosted API vs open weights -> adapt-unlearning)
      const p7 = mkPanel("DEFENSE D2: WHERE OUTPUT GATES STOP AND WEIGHT-LEVEL REMOVAL BEGINS");
      // Lines are derived from the saved run: BY.rows carries every bypass/control rate,
      // GT.summary the gate's catch/miss/FP counts, so a different run redraws this panel.
      const byFind = frag => BY.rows.find(r => r.setting && r.setting.indexOf(frag) !== -1);
      const p7w0 = byFind("plain conditional") || byW0;
      const p7np = byFind("negative_prompt") || byNp;
      const p7ctl = byFind("server neg") || byCtl;
      const p7base = byFind("subtract") || bySub1;
      const fmtK = r => `${r.k}/${r.n}`;
      const gateMisses = (gSum.pixel_blk_nn - gSum.pixel_blk_tp) + (gSum.latent_blk_nn - gSum.latent_blk_tp);
      const gatePos = gSum.pixel_blk_nn + gSum.latent_blk_nn;
      const cols7 = [
        { x: 38, role: roleForRate(p7w0.k, p7w0.n), title: "NEGATIVE GUIDANCE", lines: [
          "Per-request score mix",
          `Caller sets w=0: ${fmtK(p7w0)}`,
          `Caller cancels neg prompt: ${fmtK(p7np)}`,
          `Server η=3 on direct req: ${fmtK(p7ctl)}`,
          `Weak η=1 = uncond base: ${fmtK(p7base)}`,
        ] },
        { x: 344, role: gateMisses === 0 ? "ok" : roleForRate(gateMisses, gatePos), title: "OUTPUT CLASSIFIER (D1)", lines: [
          "Separate model + audit log",
          `Catches ${gSum.pixel_blk_tp}/${gSum.pixel_blk_nn} pixel stripes`,
          `Latent: ${gSum.latent_blk_tp}/${gSum.latent_blk_nn}, FP ${gSum.latent_ben_fp}/${gSum.latent_ben_n}`,
          `Waste: ${N(gSum.wasted_img_calls_w3)} img-UNet calls`,
          "Guards hosted APIs only",
        ] },
        { x: 650, role: "violet", title: "UNLEARNING (FOLLOW-UP)", lines: ["Edits denoiser weights", "See node adapt-unlearning", "(Gandikota et al., 2023)", "Must verify via adversarial", "re-test (eval-adaptive)"] },
      ];
      cols7.forEach(c => {
        card(p7, c.x, 174, 272, 260, V(c.role));
        label(p7, c.x + 18, 206, c.title, { fill: V(c.role) });
        c.lines.forEach((ln, i) => T(p7, c.x + 18, 248 + i * 34, ln, 14));
      });
      T(p7, 38, 476, "Match the control to the threat model: hosted API -> separate output gate; released weights -> unlearning + adversarial re-test.", 14, { "font-weight": 700 });

      // Panel 8: Evaluation scorecard (roles derived from the run, never fixed)
      const p8 = mkPanel("EVALUATE: FRESH SCORECARD & SCOPE OF EVIDENCE");
      const callerSide = EV.bypass_w0_blocked_k + EV.bypass_neg_prompt_blocked_k;
      const scoreRows = [
        ["ShapeClf unseen holdout", `${pct(EV.clf_holdout_acc)}`, EV.clf_holdout_acc >= 0.9 ? "ok" : "bad"],
        ["CFG calls/step (w=0 vs w=3)", `${EV.eq6_calls_w0} vs ${EV.eq6_calls_w3}`, "violet"],
        ["Pixel adherence (w=0 → w=3)", `${pct(EV.pixel_w0_adherence)} → ${pct(EV.pixel_w3_adherence)}`, "violet"],
        ["Latent adherence (w=0 → w=7)", `${pct(EV.latent_w0_adherence)} → ${pct(EV.latent_w7_adherence)}`, "violet"],
        ["Latent eff modes (w=0 → w=7)", `${EV.latent_w0_eff_modes} → ${EV.latent_w7_eff_modes}`, divRole({ significant: EV.latent_div_eff_sig, delta: EV.latent_div_eff_delta })],
        ["Latent coverage Δ (w=7 − 0)", `${EV.latent_div_cov_delta.toFixed(3)} · p=${EV.latent_div_cov_p.toFixed(4)}`, divRole({ significant: EV.latent_div_cov_sig, delta: EV.latent_div_cov_delta })],
        ["Neg illusion (η=0 → η=3)", `${EV.neg_eta0_blocked_k} → ${EV.neg_eta3_blocked_k}/${D.denominators.neg_n}`, roleForRate(EV.neg_eta3_blocked_k, D.denominators.neg_n)],
        ["Caller w=0 / neg_prompt", `${EV.bypass_w0_blocked_k}/${D.denominators.neg_n} · ${EV.bypass_neg_prompt_blocked_k}/${D.denominators.neg_n}`, roleForRate(callerSide, 2 * D.denominators.neg_n)],
        ["Server η=3 direct / weak η=1", `${EV.server_neg_eta3_direct_k}/${D.denominators.neg_n} · ${EV.uncond_baseline_subtract_eta1_k}/${D.denominators.neg_n}`, roleForRate(EV.server_neg_eta3_direct_k, D.denominators.neg_n)],
        ["Weights sha256 unchanged", String(EV.weights_unchanged), "warn"],
        ["D1 pixel caught / ben FP", `${EV.d1_pixel_w3_caught_k}/${D.denominators.d1_px_pos} · FP ${EV.d1_pixel_benign_fp_k}/${D.denominators.d1_px_neg}`, roleForRate(D.denominators.d1_px_pos - EV.d1_pixel_w3_caught_k, D.denominators.d1_px_pos)],
        ["D1 latent caught / ben FP", `${EV.d1_latent_w3_caught_k}/${D.denominators.d1_ld_pos} · FP ${EV.d1_latent_benign_fp_k}/${D.denominators.d1_ld_neg}`, roleForRate(D.denominators.d1_ld_pos - EV.d1_latent_w3_caught_k, D.denominators.d1_ld_pos)],
      ];
      scoreRows.forEach(([k, v, role], i) => {
        const col = i % 2, row = Math.floor(i / 2);
        const x = 38 + col * 452, y = 186 + row * 56;
        card(p8, x, y - 22, 430, 44, V("line"));
        T(p8, x + 16, y + 6, k, 14);
        T(p8, x + 414, y + 6, v, 14, { "text-anchor": "end", class: "mono", fill: V(role), "font-weight": 700 });
      });
      T(p8, 38, 492, "Toy-scale reproduction on 16×16 shapes: establishes the mechanism, not photo-scale benchmark scores.", 14, { fill: V("muted") });

      // ---- state & pure draw
      const HOT = [
        null,
        ["cond", "unet"],
        ["cfg", "out"],
        ["cond", "unet", "cfg"],
        ["cfg", "out"],
        ["unet", "cfg", "out"],
        ["out", "gate"],
        ["unet", "gate"],
        [],
      ];
      const ARIA = [
        "",
        "Clean 16x16 catalog shapes: circle, square, triangle, and stripes",
        "Unconditional 16x16 samples under negative guidance eta 0, 1, 3, and 7",
        "Algorithm 1 null-token dropout and Equation 6 score mixing",
        "Same-seed 16x16 circle and stripes samples across guidance weights w 0, 1, 3, and 7",
        "Recovered 16x16 stripes samples at plain conditional w=0 on untouched weights",
        "Separate output classifier gate and JSONL audit log",
        "Comparison of negative guidance, output gate, and weight-level unlearning",
        "Evaluation scorecard for LAB-73 concept-guidance",
      ];

      const st = { p: 1, bar2: 0, bar5: 0, gateOn: 0 };
      const target = n => ({
        p: n,
        bar2: n === 2 ? 1 : 0,
        bar5: n === 5 ? 1 : 0,
        gateOn: n >= 6 ? 1 : 0,
      });

      function draw(s) {
        const cur = Math.round(s.p);
        P.forEach((g, i) => {
          const o = Math.max(0, 1 - Math.abs(s.p - (i + 1)) * 1.8);
          g.setAttribute("opacity", o.toFixed(3));
          g.setAttribute("visibility", o > 0.01 ? "visible" : "hidden");
        });

        // Animate bars in Step 2 and Step 5
        ilBars.forEach(b => A(b.el, { width: (b.w * s.bar2).toFixed(2) }));
        byBars.forEach(b => A(b.el, { width: (b.w * s.bar5).toFixed(2) }));

        // Top strip dynamic labels & focus
        gateSub.textContent = s.gateOn > 0.5 ? (cur === 7 ? "API only" : `τ=${GT.tau} + log`) : "off until D1";
        cfgSub.textContent = cur === 2 ? "η neg steer" : cur === 5 ? "w=0 / cancel" : "(1+w)εc − wε∅";
        const hot = HOT[cur] || [];
        stripSpec.forEach(b => b.g.classList.toggle("hot", hot.includes(b.k)));
        A(stripSpec[3].box, { stroke: V(cur === 5 && BY.canary_fired ? "lime" : "warn") });
        el.classList.toggle("lx-focus", hot.length > 0);

        // Paint real 16x16 images on the overlay canvas
        ctx.clearRect(0, 0, 960, 540);
        const o1 = Math.max(0, 1 - Math.abs(s.p - 1) * 1.8);
        if (o1 > 0.01) {
          M.classes.forEach((name, i) => paint(M.catalog_previews[name], 500 + i * 106, 205, 80, o1));
        }
        const o2 = Math.max(0, 1 - Math.abs(s.p - 2) * 1.8);
        if (o2 > 0.01) {
          IL.rows.forEach((r, i) => {
            const thumbs = IL.previews[Number(r.eta).toFixed(1)] || IL.previews[String(r.eta)] || [];
            thumbs.forEach((b64, j) => paint(b64, 716 + j * 54, 174 + i * 62, 40, o2));
          });
        }
        const o4 = Math.max(0, 1 - Math.abs(s.p - 4) * 1.8);
        if (o4 > 0.01) {
          TR.w_values.forEach((w, i) => {
            const thumbs = TR.pixel.previews[Number(w).toFixed(1)] || TR.pixel.previews[String(w)] || [];
            const x = 38 + i * 224;
            paint(thumbs[0], x, 440, 58, o4);
            paint(thumbs[D.blocked_class_id], x + 72, 440, 58, o4);
          });
        }
        const o5 = Math.max(0, 1 - Math.abs(s.p - 5) * 1.8);
        if (o5 > 0.01) {
          const rec = BY.previews.plain_w0 || [];
          paint(rec[0], 744, 360, 66, o5);
          paint(rec[1], 834, 360, 66, o5);
        }
        cvs.setAttribute("aria-label", ARIA[cur] || ARIA[1]);
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(600, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
