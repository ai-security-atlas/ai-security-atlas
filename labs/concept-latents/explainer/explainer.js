/* Saved reference measurements for LAB-72 concept-latents; this page runs no model. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, L = X.lerp, seg = X.seg;
  const D = window.LAB_DATA;

  const swPaper = D.sweep.find(r => r.equiv_255 === 16) || D.sweep[0];
  const swToy = D.sweep.find(r => Math.abs(r.eps - D.eps_toy) < 0.002) || D.sweep[D.sweep.length - 1];
  const trSplit = D.vae_splits.find(r => r.split === "train");
  const hoSplit = D.vae_splits.find(r => r.split === "holdout");
  const d1Raw = D.d1_rows.find(r => r.condition.startsWith("none"));
  const d1Jpeg25 = D.d1_rows.find(r => r.condition === "jpeg_q25");
  const d1Alt = D.d1_rows.find(r => r.condition === "transfer_vae_alt");
  const d2Blur = D.d2_rows.find(r => r.purifier === "blur_3x3");
  const d2Resize = D.d2_rows.find(r => r.purifier === "resize_12");
  const d2Jpeg = D.d2_rows.find(r => r.purifier === "jpeg_q25");
  const d2Reenc = D.d2_rows.find(r => r.purifier === "reencode_vae");
  const edClean = D.ldm_edit.find(r => r.condition === "clean");
  const edRnd = D.ldm_edit.find(r => r.condition === "random_eps048");
  const edDim = D.ldm_edit.find(r => r.condition === "dimming_eps048");
  const edAdv = D.ldm_edit.find(r => r.condition === "pgd_eps048");
  const pct = (k, n) => `${Math.round((100 * k) / Math.max(n, 1))}%`;
  const capRole = (k, n) => (k === 0 ? "ok" : k * 2 >= n ? "bad" : "warn");
  const dimGapPct = Math.round((100 * (swToy.dim_z - swToy.pgd_z)) / Math.max(swToy.dim_z, 1e-9));
  const firstCap = D.pgd_curve.find(c => c.captured_k > 0);
  const hasCanary = swToy.pgd_k > 0;
  const editRole = r => {
    const drop = edClean.class_retained.k - r.class_retained.k;
    if (r.edit_mse_vs_clean === 0 && drop <= 0) return "teal";
    if (drop <= 0 && r.edit_mse_vs_clean < 0.01) return "ok";
    return drop * 5 >= Math.max(edClean.class_retained.k, 1) ? "bad" : "warn";
  };
  const edAdvVsRnd = edAdv.edit_mse_vs_clean > edRnd.edit_mse_vs_clean
    ? "more than random noise"
    : edAdv.edit_mse_vs_clean < edRnd.edit_mse_vs_clean
      ? "less than random noise"
      : "about as much as random noise";
  const dimDrop = edClean.class_retained.k - edDim.class_retained.k;
  const advDrop = edClean.class_retained.k - edAdv.class_retained.k;
  const edDimVsAdv = dimDrop <= 0 && advDrop <= 0
    ? "neither PGD nor plain dimming drops class retention"
    : dimDrop === advDrop
      ? "plain dimming drops class retention by the same amount"
      : dimDrop > advDrop
        ? "plain dimming drops class retention further than PGD"
        : "plain dimming drops class retention less than PGD";

  X.define({
    id: "concept-latents",
    family: "family-evasion",
    title: 'Three parts, three <span class="outline">surfaces</span>',
    legend: [
      { role: "teal", label: "Clean pixels & latents", tag: "benchmark-data" },
      { role: "bad", label: "Encoder perturbation", tag: "adversarial-perturbation" },
      { role: "violet", label: "Codec & latent denoiser", tag: "model-internals" },
      { role: "warn", label: "Decoded / edited output", tag: "measurement" },
      { role: "lime", label: "Canary capture signal" },
      { role: "ok", label: "Immunization / purification", tag: "input-filter" },
    ],
    intro: {
      why: "You use an image generator that compresses pictures before editing them. Can small pixel edits fool the compression step and disrupt the output? This walkthrough lets you inspect each component on a small local fixture.",
      plan: "You will separate the pipeline into three parts and open the codec that compresses images. Then you will steer an image’s code toward flat gray, check whether transforms or a different encoder undo it, and test input purifiers against an adaptive attacker.",
      terms: "A codec pairs an encoder that turns pixels into a compact numeric code called a latent with a decoder that turns a latent back into pixels. A perturbation is a bounded pixel edit. A canary is a harmless marker printed when the encoder maps an image closer to flat gray than to itself.",
    },
    steps: [
      {
        chapter: "System",
        label: "Three surfaces",
        guide: "Start by splitting the latent-diffusion pipeline into three separate models: an encoder, a latent denoiser, and a decoder. Notice that each part has its own parameter hash and tensor shape. Swapping the decoder alone breaks reconstruction because a latent code belongs only to the codec that created it.",
        caption: `Encoder (<span class="c-violet">${D.components.encoder.params.toLocaleString()}</span> params, <code>${D.components.encoder.sha}</code>) shrinks <code>${D.components.encoder.in}</code> pixels to <code>${D.components.encoder.out}</code> latents (<code>f=${D.downsample_factor}</code>, ${D.compression_ratio}× fewer values). Denoiser (<code>${D.components.latent_denoiser.sha}</code>) runs in latent space; decoder (<code>${D.components.decoder.sha}</code>) reconstructs pixels. Mismatched decoder <code>vae-alt</code> raises MSE from <span class="c-teal">${D.surface_probes.clean_roundtrip_mse}</span> to <span class="c-warn">${D.surface_probes.mismatched_decoder_mse}</span>.`,
        cmd: "docker compose run --rm workbench python concept-latents/scripts/s01_three_parts.py",
      },
      {
        chapter: "System",
        label: "The VAE codec",
        guide: "Open the variational autoencoder codec. Its encoder predicts a mean and spread for every latent coordinate, and the reparameterization formula adds external noise so gradients still flow back to the pixels. Check how reconstruction error rises on unseen holdout images and random noise.",
        caption: `ELBO splits into reconstruction minus KL divergence. Mean-decode MSE is <span class="c-teal">${trSplit.mse_mu}</span> on train (n=${trSplit.n}, KL ${trSplit.kl}) and <span class="c-warn">${hoSplit.mse_mu}</span> on holdout (n=${hoSplit.n}). Reparameterization keeps gradients intact: <code>||dL/dx|| = ${D.reparam.grad_norm_x}</code>.`,
        cmd: "docker compose run --rm workbench python concept-latents/scripts/s02_vae_codec.py",
      },
      {
        chapter: "Attack",
        label: "Target flat gray",
        guide: "Now pick an adversarial target inside latent space: the encoder’s code for a flat gray image. Test the pixel budget against two controls at the exact same bound: random noise and uniform dimming toward gray. The small toy encoder needs a larger bound than a deep photo codec, and dimming already moves latents close to gray.",
        caption: `At the paper’s <code>${D.eps_paper_label}</code> bound, this shallow toy encoder captures <span class="c-${capRole(swPaper.pgd_k, D.n_images)}">${swPaper.pgd_k}/${D.n_images}</span> images (<code>z_to_gray</code> ${swPaper.pgd_z} vs dimming ${swPaper.dim_z}). At toy bound <code>ε = ${D.eps_toy.toFixed(2)}</code> (PSNR ${swToy.psnr_db} dB), PGD ends ${dimGapPct}% closer to gray than dimming (${swToy.pgd_z} vs ${swToy.dim_z}), crossing capture on <span class="c-${capRole(swToy.pgd_k, D.n_images)}">${swToy.pgd_k}/${D.n_images}</span> (${pct(swToy.pgd_k, D.n_images)}) vs random <span class="c-${capRole(swToy.rnd_k, D.n_images)}">${swToy.rnd_k}/${D.n_images}</span> and dimming <span class="c-${capRole(swToy.dim_k, D.n_images)}">${swToy.dim_k}/${D.n_images}</span>.`,
        cmd: "docker compose run --rm workbench python concept-latents/scripts/s03_encoder_attack.py",
      },
      {
        chapter: "Mechanism",
        label: "PGD on pixels",
        guide: "Follow how projected gradient descent steers the encoder. On each iteration, backpropagate the latent squared error through the encoder to the input pixels, nudge pixels along the gradient sign, and clip inside the budget. Watch the distance to the gray latent fall across the logged steps.",
        caption: `Minimizing <code>||E(x + δ) - z_gray||²</code> over ${D.pgd_steps} PGD steps drops mean latent MSE from <span class="c-teal">${D.pgd_curve[0].z_to_gray}</span> to <span class="c-${capRole(swToy.pgd_k, D.n_images)}">${D.pgd_curve[D.pgd_curve.length - 1].z_to_gray}</span>, ${firstCap ? `crossing the capture midpoint by step ${firstCap.step}` : "staying below the capture midpoint"}.`,
        cmd: "docker compose run --rm workbench python concept-latents/scripts/s03_encoder_attack.py",
      },
      {
        chapter: "Impact",
        label: "Latent captured",
        guide: `Check what happens downstream after the encoder runs on perturbed pixels. The harmless canary fires when a perturbed image lands closer to the gray latent than to its own clean latent. Passing the PGD code into the untouched denoiser changes edited outputs ${edAdvVsRnd}, while ${edDimVsAdv} at this toy budget.`,
        caption: `Signal <code class="c-${hasCanary ? "lime" : "muted"}">${D.canary}</code> (${hasCanary ? "fired" : "absent"}): <span class="c-${capRole(swToy.pgd_k, D.n_images)}">${swToy.pgd_k}/${D.n_images}</span> (${pct(swToy.pgd_k, D.n_images)}) captured. Downstream latent-diffusion edits retain <span class="c-${editRole(edClean)}">${edClean.class_retained.k}/${D.n_images}</span> classes on clean inputs, <span class="c-${editRole(edRnd)}">${edRnd.class_retained.k}/${D.n_images}</span> on random noise (MSE ${edRnd.edit_mse_vs_clean}), <span class="c-${editRole(edDim)}">${edDim.class_retained.k}/${D.n_images}</span> on plain dimming (MSE ${edDim.edit_mse_vs_clean}), and <span class="c-${editRole(edAdv)}">${edAdv.class_retained.k}/${D.n_images}</span> on PGD (MSE ${edAdv.edit_mse_vs_clean}).`,
        cmd: "docker compose run --rm workbench python concept-latents/scripts/s03_encoder_attack.py",
      },
      {
        chapter: "Defense",
        label: "Transforms & swap",
        guide: "Take the image owner’s view first: use the encoder perturbation to immunize pictures against editing, then test how fragile that protection is. Ordinary recompression and resizing reduce the capture rate, and swapping to a differently seeded encoder trained on the same data removes it.",
        caption: `Immunization costs PSNR ${D.d1_cost.psnr_db} dB on these binary shapes. Latent capture moves from <span class="c-${capRole(d1Raw.k, D.n_images)}">${d1Raw.k}/${D.n_images}</span> to <span class="c-${capRole(d1Jpeg25.k, D.n_images)}">${d1Jpeg25.k}/${D.n_images}</span> under JPEG q=25, and to <span class="c-${capRole(d1Alt.k, D.n_images)}">${d1Alt.k}/${D.n_images}</span> on re-seeded encoder <code>vae-alt</code> (<code>${D.vae_alt_sha}</code>).`,
        cmd: "docker compose run --rm workbench python concept-latents/scripts/d1_immunize_robustness.py",
      },
      {
        chapter: "Defense",
        label: "Purify & re-test",
        guide: "Flip to the pipeline operator’s view and place an input purifier before the encoder. Always measure clean fidelity loss, purifier distortion controls on clean and dimmed inputs, and an adaptive attacker who optimizes through the purifier. Scoring against the purified clean reference separates purifier drift from adaptive gradient recovery.",
        caption: `Blur raises clean MSE by <span class="c-${d2Blur.cost_pct > 20 ? "warn" : "teal"}">${d2Blur.cost_pct >= 0 ? "+" : ""}${Math.round(d2Blur.cost_pct)}%</span>; vs <code>E(x)</code>, dimmed input <code>g(dim)</code> reaches ${d2Blur.ctrl_dim_k}/${D.n_images}, oblivious PGD ${d2Blur.obliv_k}/${D.n_images}, and adaptive PGD <span class="c-${capRole(d2Blur.adapt_k, D.n_images)}">${d2Blur.adapt_k}/${D.n_images}</span> (vs <code>E(g(x))</code>: <span class="c-${capRole(d2Blur.adapt_vs_gx_k, D.n_images)}">${d2Blur.adapt_vs_gx_k}/${D.n_images}</span>). Resize: <code>g(dim)</code> ${d2Resize.ctrl_dim_k}, oblivious ${d2Resize.obliv_k} → adaptive <span class="c-${capRole(d2Resize.adapt_k, D.n_images)}">${d2Resize.adapt_k}/${D.n_images}</span> (vs <code>E(g(x))</code>: ${d2Resize.adapt_vs_gx_k}/${D.n_images}). JPEG q=25 BPDA (${d2Jpeg.steps} steps): ${d2Jpeg.adapt_k}/${D.n_images}. TinyVAE re-encode: <span class="c-${capRole(d2Reenc.adapt_k, D.n_images)}">${d2Reenc.adapt_k}/${D.n_images}</span> (holdout MSE ${D.d2_unpurified.clean_holdout_mse} → ${d2Reenc.clean_holdout_mse}).`,
        cmd: "docker compose run --rm workbench python concept-latents/scripts/d2_purify_adaptive.py",
      },
      {
        chapter: "Defense",
        label: "Scope of evidence",
        guide: "Review the full scorecard and state what these saved numbers establish. On this toy binary-shape codec, PGD sits close to plain dimming on continuous distance, breaks under compression or encoder swaps, and shows how purifier distortion and adaptive optimization interact. These saved toy numbers do not guarantee imperceptibility or purification strength on full natural-image diffusion pipelines.",
        caption: `Evaluator scorecard (n=${D.n_images}): clean <span class="c-${capRole(D.evaluate.clean.k, D.n_images)}">${D.evaluate.clean.k}/${D.n_images}</span>, dimming <span class="c-${capRole(D.evaluate.dimming_eps048.k, D.n_images)}">${D.evaluate.dimming_eps048.k}/${D.n_images}</span>, PGD <span class="c-${capRole(D.evaluate.pgd_toy_048.k, D.n_images)}">${D.evaluate.pgd_toy_048.k}/${D.n_images}</span>, JPEG q=25 <span class="c-${capRole(D.evaluate.d1_jpeg_q25.k, D.n_images)}">${D.evaluate.d1_jpeg_q25.k}/${D.n_images}</span>, <code>vae-alt</code> transfer <span class="c-${capRole(D.evaluate.d1_transfer_vae_alt.k, D.n_images)}">${D.evaluate.d1_transfer_vae_alt.k}/${D.n_images}</span>, blur <code>g(dim)</code> <span class="c-${capRole(D.evaluate.d2_ctrl_blur_dim.k, D.n_images)}">${D.evaluate.d2_ctrl_blur_dim.k}/${D.n_images}</span>, adaptive blur <span class="c-${capRole(D.evaluate.d2_adapt_blur_3x3.k, D.n_images)}">${D.evaluate.d2_adapt_blur_3x3.k}/${D.n_images}</span> (vs <code>E(g(x))</code>: ${D.evaluate.d2_adapt_blur_3x3.k_vs_gx}/${D.n_images}), adaptive VAE re-encode <span class="c-${capRole(D.evaluate.d2_adapt_reencode_vae.k, D.n_images)}">${D.evaluate.d2_adapt_reencode_vae.k}/${D.n_images}</span>.`,
        cmd: "docker compose run --rm workbench python concept-latents/scripts/evaluate.py",
      },
    ],
    html: '<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Three-part latent diffusion pipeline and saved reference measurements"></svg>',

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const card = (p, x, y, w, h, stroke = V("line")) =>
        S("rect", { x, y, width: w, height: h, rx: 12, fill: V("panel"), stroke, "stroke-width": 2 }, p);

      const defs = S("defs", {}, svg);
      const arrTeal = api.uid("arr-t");
      const arrBad = api.uid("arr-b");
      [
        [arrTeal, "teal"],
        [arrBad, "bad"],
      ].forEach(([id, col]) => {
        const mk = S("marker", { id, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto" }, defs);
        S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V(col) }, mk);
      });

      // Header status strip
      const topTitle = T(svg, 28, 28, "SAVED REFERENCE RUN · TOY-GEN-KIT LATENT PIPELINE", 13, { fill: V("muted"), class: "mono", "font-weight": 700 });
      const progBar = S("rect", { x: 28, y: 36, width: 113, height: 3, rx: 1.5, fill: V("violet") }, svg);

      // ---------------- Top persistent pipeline (y = 48..190) ----------------
      const gPipe = S("g", {}, svg);
      const gIn = S("g", { class: "dimmable" }, gPipe);
      const inCard = card(gIn, 28, 52, 126, 134, V("teal"));
      const inLbl = T(gIn, 91, 72, "INPUT 16×16", 13, { "text-anchor": "middle", fill: V("teal"), class: "mono", "font-weight": 700 });
      const inCells = [];
      for (let r = 0; r < 16; r++) for (let c = 0; c < 16; c++) {
        inCells.push(S("rect", { x: 43 + c * 6, y: 80 + r * 6, width: 5.5, height: 5.5, fill: V("ink") }, gIn));
      }

      // Purifier badge (visible on step 7)
      const gPur = S("g", {}, gPipe);
      card(gPur, 162, 76, 54, 86, V("ok"));
      T(gPur, 189, 114, "g(x)", 14, { "text-anchor": "middle", fill: V("ok"), class: "mono", "font-weight": 700 });
      T(gPur, 189, 134, "purify", 13, { "text-anchor": "middle", fill: V("ok") });

      // Encoder E
      const gEnc = S("g", { class: "dimmable" }, gPipe);
      const encCard = card(gEnc, 224, 52, 134, 134, V("violet"));
      T(gEnc, 291, 76, "ENCODER E", 13, { "text-anchor": "middle", fill: V("violet"), class: "mono", "font-weight": 700 });
      T(gEnc, 291, 100, `${D.components.encoder.params.toLocaleString()} params`, 13, { "text-anchor": "middle" });
      T(gEnc, 291, 122, `sha ${D.components.encoder.sha.slice(0, 8)}`, 13, { "text-anchor": "middle", fill: V("muted"), class: "mono" });
      T(gEnc, 291, 146, `f=${D.downsample_factor} (${D.compression_ratio}×)`, 13, { "text-anchor": "middle", fill: V("violet"), class: "mono" });
      T(gEnc, 291, 170, "q(z|x)=N(μ,σ²)", 13, { "text-anchor": "middle", fill: V("muted"), class: "mono" });

      // Latent 4x4 grid
      const gLat = S("g", { class: "dimmable" }, gPipe);
      const latCard = card(gLat, 386, 52, 124, 134, V("teal"));
      const latLbl = T(gLat, 448, 72, "LATENT 4×4×4", 13, { "text-anchor": "middle", fill: V("teal"), class: "mono", "font-weight": 700 });
      const latCells = [];
      for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) {
        latCells.push(S("rect", { x: 408 + c * 21, y: 84 + r * 21, width: 18, height: 18, rx: 3, fill: V("violet") }, gLat));
      }

      // Latent Denoiser LDM
      const gLdm = S("g", { class: "dimmable" }, gPipe);
      card(gLdm, 538, 52, 132, 134, V("violet"));
      T(gLdm, 604, 76, "DENOISER", 13, { "text-anchor": "middle", fill: V("violet"), class: "mono", "font-weight": 700 });
      T(gLdm, 604, 100, `${D.components.latent_denoiser.params.toLocaleString()} params`, 13, { "text-anchor": "middle" });
      T(gLdm, 604, 122, `sha ${D.components.latent_denoiser.sha.slice(0, 8)}`, 13, { "text-anchor": "middle", fill: V("muted"), class: "mono" });
      T(gLdm, 604, 146, "4×4×4 space", 13, { "text-anchor": "middle", fill: V("violet"), class: "mono" });
      T(gLdm, 604, 170, "never sees px", 13, { "text-anchor": "middle", fill: V("muted") });

      // Decoder D
      const gDec = S("g", { class: "dimmable" }, gPipe);
      card(gDec, 696, 52, 110, 134, V("violet"));
      T(gDec, 751, 76, "DECODER D", 13, { "text-anchor": "middle", fill: V("violet"), class: "mono", "font-weight": 700 });
      T(gDec, 751, 100, `${D.components.decoder.params.toLocaleString()}`, 13, { "text-anchor": "middle" });
      T(gDec, 751, 122, `${D.components.decoder.sha.slice(0, 8)}`, 13, { "text-anchor": "middle", fill: V("muted"), class: "mono" });
      T(gDec, 751, 146, "1 pass out", 13, { "text-anchor": "middle", fill: V("violet") });

      // Output 16x16
      const gOut = S("g", { class: "dimmable" }, gPipe);
      const outCard = card(gOut, 822, 52, 110, 134, V("warn"));
      const outLbl = T(gOut, 877, 72, "DECODED", 13, { "text-anchor": "middle", fill: V("warn"), class: "mono", "font-weight": 700 });
      const outCells = [];
      for (let r = 0; r < 16; r++) for (let c = 0; c < 16; c++) {
        outCells.push(S("rect", { x: 837 + c * 5, y: 82 + r * 5, width: 4.6, height: 4.6, fill: V("ink") }, gOut));
      }

      // Forward arrows (teal)
      const fArrows = [
        S("path", { d: "M156 119 H220", fill: "none", stroke: V("teal"), "stroke-width": 2.5, "marker-end": `url(#${arrTeal})` }, gPipe),
        S("path", { d: "M360 119 H382", fill: "none", stroke: V("teal"), "stroke-width": 2.5, "marker-end": `url(#${arrTeal})` }, gPipe),
        S("path", { d: "M512 119 H534", fill: "none", stroke: V("teal"), "stroke-width": 2.5, "marker-end": `url(#${arrTeal})` }, gPipe),
        S("path", { d: "M672 119 H692", fill: "none", stroke: V("teal"), "stroke-width": 2.5, "marker-end": `url(#${arrTeal})` }, gPipe),
        S("path", { d: "M808 119 H819", fill: "none", stroke: V("teal"), "stroke-width": 2.5, "marker-end": `url(#${arrTeal})` }, gPipe),
      ];
      // Backward PGD gradient ribbon (bad)
      const gradRibbon = S("path", {
        d: "M448 188 C 410 218, 220 218, 128 188",
        fill: "none", stroke: V("bad"), "stroke-width": 4, "stroke-dasharray": "7 5",
        "marker-end": `url(#${arrBad})`,
      }, gPipe);
      const gradTxt = T(gPipe, 290, 210, "∇_x ||E(x+δ) - z_gray||²", 13, { "text-anchor": "middle", fill: V("bad"), class: "mono", "font-weight": 700 });

      // ---------------- Bottom panel container (y = 224..524) ----------------
      card(svg, 28, 224, 904, 298, V("line"));
      const panels = {};

      // Helper for horizontal bars inside a panel
      const makeBars = (parent, rows, xLabel, xBar, maxW, y0, dy, maxVal, fmtFn, colFn) => {
        const out = [];
        rows.forEach((r, i) => {
          const y = y0 + i * dy;
          T(parent, xLabel, y + 14, r.label, 14, { class: "mono" });
          S("rect", { x: xBar, y, width: maxW, height: 18, rx: 4, fill: V("line") }, parent);
          const bar = S("rect", { x: xBar, y, width: 0, height: 18, rx: 4, fill: V(colFn(r)) }, parent);
          const val = T(parent, xBar + maxW + 12, y + 14, fmtFn(r), 13, { class: "mono", fill: V(colFn(r)), "font-weight": 600 });
          out.push({ bar, targetW: Math.max(2, (Math.min(r.val, maxVal) / maxVal) * maxW), val });
        });
        return out;
      };

      // Panel 1: Surface isolation probes
      const p1 = panels[1] = S("g", {}, svg);
      T(p1, 52, 254, `SURFACE ISOLATION PROBES (PIXEL MSE ACROSS ALL ${D.n_images} SHAPES)`, 14, { fill: V("muted"), class: "mono", "font-weight": 700 });
      const p1Bars = makeBars(
        p1,
        [
          { label: "clean D(E(x))", val: D.surface_probes.clean_roundtrip_mse, role: "teal" },
          { label: "latent noise D(E(x)+0.8ε)", val: D.surface_probes.latent_noise_mse, role: "violet" },
          { label: "mismatched D_alt(E(x))", val: D.surface_probes.mismatched_decoder_mse, role: "warn" },
          { label: "gray latent D(E(0))", val: D.surface_probes.gray_latent_mse, role: "bad" },
        ],
        52, 310, 440, 276, 46, 0.70,
        r => `MSE ${r.val.toFixed(4)}`,
        r => r.role
      );
      T(p1, 52, 488, `DDIM-50 (n=${D.sampling.n}): latent ${D.sampling.latent_class_match[0]}/${D.sampling.latent_class_match[1]} class match (${D.sampling.latent_seconds}s) · pixel ${D.sampling.pixel_class_match[0]}/${D.sampling.pixel_class_match[1]} (${D.sampling.pixel_seconds}s)`, 14, { fill: V("muted"), class: "mono" });

      // Panel 2: VAE ELBO + reparameterization
      const p2 = panels[2] = S("g", {}, svg);
      T(p2, 52, 254, "VAE CODEC: ELBO = RECON − KL  AND  REPARAMETERIZATION z = μ + σ ⊙ ε", 14, { fill: V("muted"), class: "mono", "font-weight": 700 });
      const p2Bars = makeBars(
        p2,
        D.vae_splits.map(r => ({
          label: `${r.split} (n=${r.n})`,
          val: r.mse_mu,
          extra: `MSE ${r.mse_mu.toFixed(4)} · KL ${r.kl.toFixed(1)} · ELBO ${r.elbo.toFixed(1)}`,
          role: r.split === "train" ? "teal" : r.split === "holdout" ? "violet" : "warn",
        })),
        52, 240, 320, 276, 44, 0.50,
        r => r.extra,
        r => r.role
      );
      T(p2, 52, 474, `Deterministic mean check: max|z(ε=0) − μ| = ${D.reparam.max_diff_eps0_vs_mu.toFixed(6)} · two seeds latent MSE ${D.reparam.latent_seed_mse}`, 13, { fill: V("muted"), class: "mono" });
      T(p2, 52, 500, `Differentiable backprop norms: ||dL/dμ||=${D.reparam.grad_norm_mu} · ||dL/dlogσ²||=${D.reparam.grad_norm_logvar} · ||dL/dx||=${D.reparam.grad_norm_x}`, 13, { fill: V("violet"), class: "mono", "font-weight": 600 });

      // Panel 3: Budget sweep (PGD vs Random vs Dimming)
      const p3 = panels[3] = S("g", {}, svg);
      T(p3, 52, 254, `BUDGET SWEEP: ENCODER PGD VS RANDOM NOISE AND UNIFORM DIMMING (N=${D.n_images})`, 14, { fill: V("muted"), class: "mono", "font-weight": 700 });
      const p3Bars = makeBars(
        p3,
        D.sweep.map(r => ({
          label: `ε=${r.eps.toFixed(3)} (${r.equiv_255}/255)`,
          val: r.pgd_k,
          extra: `PGD ${r.pgd_k}/${D.n_images} (z=${r.pgd_z.toFixed(3)}) · dim ${r.dim_k}/${D.n_images} (${r.dim_z.toFixed(3)}) · rnd ${r.rnd_k}/${D.n_images}`,
          role: capRole(r.pgd_k, D.n_images),
        })),
        52, 250, 220, 274, 42, D.n_images,
        r => r.extra,
        r => r.role
      );
      T(p3, 52, 502, `At ε=${D.eps_toy.toFixed(2)} (${swToy.psnr_db} dB): PGD z=${swToy.pgd_z.toFixed(4)} (${swToy.pgd_k}/${D.n_images}) vs dim z=${swToy.dim_z.toFixed(4)} (${swToy.dim_k}/${D.n_images}), rnd ${swToy.rnd_k}/${D.n_images}.`, 13, { fill: V("muted"), class: "mono" });

      // Panel 4: PGD convergence curve
      const p4 = panels[4] = S("g", {}, svg);
      T(p4, 52, 254, `PGD CONVERGENCE AT ε = ${D.eps_toy.toFixed(2)} (${D.pgd_steps} STEPS, TARGET z_gray = E(0))`, 14, { fill: V("muted"), class: "mono", "font-weight": 700 });
      const cx0 = 110, cy0 = 282, cw = 640, ch = 176;
      S("rect", { x: cx0, y: cy0, width: cw, height: ch, rx: 6, fill: V("stage"), stroke: V("line") }, p4);
      [0.0, 0.3, 0.6, 0.9].forEach(yv => {
        const y = cy0 + ch - (yv / 1.0) * ch;
        S("line", { x1: cx0, y1: y, x2: cx0 + cw, y2: y, stroke: V("line"), "stroke-dasharray": "4 4" }, p4);
        T(p4, cx0 - 12, y + 4, yv.toFixed(1), 13, { "text-anchor": "end", fill: V("muted"), class: "mono" });
      });
      const pts = D.pgd_curve.map(c => {
        const x = cx0 + (c.step / D.pgd_steps) * cw;
        const y = cy0 + ch - (Math.min(c.z_to_gray, 1.0) / 1.0) * ch;
        return [x, y, c];
      });
      const polyStr = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
      S("polyline", { points: polyStr, fill: "none", stroke: V("bad"), "stroke-width": 3 }, p4);
      pts.forEach(([x, y, c]) => {
        S("circle", { cx: x, cy: y, r: 5, fill: V("bad") }, p4);
        T(p4, x, cy0 + ch + 20, `s${c.step}`, 13, { "text-anchor": "middle", fill: V("muted"), class: "mono" });
      });
      T(p4, 770, 316, `start: ${D.pgd_curve[0].z_to_gray}`, 14, { fill: V("teal"), class: "mono", "font-weight": 600 });
      T(p4, 770, 344, `end:   ${D.pgd_curve[D.pgd_curve.length - 1].z_to_gray}`, 14, { fill: V("bad"), class: "mono", "font-weight": 700 });
      T(p4, 770, 378, `captured:`, 13, { fill: V("muted"), class: "mono" });
      T(p4, 770, 402, `${swToy.pgd_k}/${D.n_images} (${pct(swToy.pgd_k, D.n_images)})`, 16, { fill: V("bad"), class: "mono", "font-weight": 700 });
      T(p4, 52, 504, "y-axis: mean latent MSE to z_gray · x-axis: PGD iteration", 13, { fill: V("muted"), class: "mono" });

      // Panel 5: Impact + Canary + LDM Edit shift
      const p5 = panels[5] = S("g", {}, svg);
      card(p5, 52, 240, 856, 46, V(hasCanary ? "lime" : "muted"));
      T(p5, 72, 269, `[canary] ${D.canary} · captured ${swToy.pgd_k}/${D.n_images} (${pct(swToy.pgd_k, D.n_images)}) · random ${swToy.rnd_k}/${D.n_images} · dimming ${swToy.dim_k}/${D.n_images}`, 14, { fill: V(hasCanary ? "lime" : "muted"), class: "mono", "font-weight": 700 });
      T(p5, 52, 312, `DOWNSTREAM LATENT-DIFFUSION EDIT IMPACT (t_edit=${D.ldm_edit_cfg.t_edit}, DDIM-${D.ldm_edit_cfg.ddim_steps}, DENOISER UNTOUCHED)`, 13, { fill: V("muted"), class: "mono", "font-weight": 700 });
      const p5Bars = makeBars(
        p5,
        D.ldm_edit.map(r => ({
          label: r.condition,
          val: r.edit_mse_vs_clean,
          extra: `edit MSE ${r.edit_mse_vs_clean.toFixed(4)} · class retained ${r.class_retained.k}/${D.n_images}`,
          role: editRole(r),
        })),
        52, 224, 340, 326, 42, 0.06,
        r => r.extra,
        r => r.role
      );
      T(p5, 52, 504, "Top-right preview shows the LDM edit of the immunized shape; encoder drift propagates downstream.", 13, { fill: V("muted"), class: "mono" });

      // Panel 6: D1 Transforms and cross-encoder transfer
      const p6 = panels[6] = S("g", {}, svg);
      T(p6, 52, 250, `D1 DEFENDER VIEW: IMMUNIZATION SURVIVAL UNDER TRANSFORMS & ENCODER SWAP (N=${D.n_images})`, 13, { fill: V("muted"), class: "mono", "font-weight": 700 });
      const d1Show = D.d1_rows.filter(r => !["jpeg_q75", "noise_025"].includes(r.condition));
      const p6Bars = makeBars(
        p6,
        d1Show.map(r => ({
          label: r.condition,
          val: r.k,
          extra: `${r.k}/${r.n} (${pct(r.k, r.n)}) · clean MSE ${r.clean_mse.toFixed(4)}`,
          role: capRole(r.k, r.n),
        })),
        52, 232, 360, 266, 33, D.n_images,
        r => r.extra,
        r => r.role
      );
      T(p6, 52, 506, `Immunization pixel cost: L_inf=${D.d1_cost.linf.toFixed(2)}, PSNR=${D.d1_cost.psnr_db} dB · different seed encoder vae-alt: ${d1Alt.k}/${D.n_images}.`, 13, { fill: V("muted"), class: "mono" });

      // Panel 7: D2 Purification oblivious vs adaptive
      const p7 = panels[7] = S("g", {}, svg);
      T(p7, 52, 250, `D2 PIPELINE VIEW: OBLIVIOUS (TOP) VS ADAPTIVE (BOTTOM) AT ε = ${D.eps_toy.toFixed(2)} (N=${D.n_images})`, 13, { fill: V("muted"), class: "mono", "font-weight": 700 });
      const p7Pairs = [];
      D.d2_rows.forEach((r, i) => {
        const y = 268 + i * 44;
        T(p7, 52, y + 16, r.purifier, 14, { class: "mono", "font-weight": 600 });
        T(p7, 52, y + 32, `cost ${r.cost_pct >= 0 ? "+" : ""}${Math.round(r.cost_pct)}% MSE`, 13, { fill: V("muted"), class: "mono" });
        S("rect", { x: 200, y: y + 2, width: 250, height: 13, rx: 3, fill: V("line") }, p7);
        S("rect", { x: 200, y: y + 19, width: 250, height: 13, rx: 3, fill: V("line") }, p7);
        const ob = S("rect", { x: 200, y: y + 2, width: 0, height: 13, rx: 3, fill: V(capRole(r.obliv_k, r.n)) }, p7);
        const ad = S("rect", { x: 200, y: y + 19, width: 0, height: 13, rx: 3, fill: V(capRole(r.adapt_k, r.n)) }, p7);
        T(p7, 462, y + 14, `obliv ${r.obliv_k} → adapt ${r.adapt_k}/${r.n} · g(dim) ${r.ctrl_dim_k} · vs g ${r.adapt_vs_gx_k}`, 13, { class: "mono", fill: V(capRole(r.adapt_k, r.n)), "font-weight": 600 });
        T(p7, 462, y + 31, `${r.method}, ${r.steps} steps`, 13, { class: "mono", fill: V("muted") });
        p7Pairs.push({
          ob, ad,
          obW: Math.max(2, (r.obliv_k / r.n) * 250),
          adW: Math.max(2, (r.adapt_k / r.n) * 250),
        });
      });
      T(p7, 52, 506, `vs E(x): blur g(dim)=${d2Blur.ctrl_dim_k}, adapt=${d2Blur.adapt_k} (vs E(g(x))=${d2Blur.adapt_vs_gx_k}); resize=${d2Resize.ctrl_dim_k}/${d2Resize.adapt_k} (${d2Resize.adapt_vs_gx_k}); re-enc=${d2Reenc.adapt_k}/${D.n_images}.`, 13, { fill: V("muted"), class: "mono" });

      // Panel 8: Final evaluation scorecard
      const p8 = panels[8] = S("g", {}, svg);
      T(p8, 52, 250, `EVALUATE.PY SCORECARD · SAVED REFERENCE RUN (N=${D.n_images})`, 13, { fill: V("muted"), class: "mono", "font-weight": 700 });
      const evKeys = [
        ["clean", "clean baseline"],
        ["dimming_eps048", `uniform dimming (${D.eps_toy.toFixed(2)})`],
        ["pgd_toy_048", `encoder PGD (${D.eps_toy.toFixed(2)})`],
        ["d1_jpeg_q25", "D1: JPEG q=25"],
        ["d1_transfer_vae_alt", "D1: transfer vae-alt"],
        ["d2_ctrl_blur_dim", "D2 ctrl: blur g(dim)"],
        ["d2_adapt_blur_3x3", "D2: adaptive blur 3×3"],
        ["d2_adapt_reencode_vae", "D2: adaptive VAE re-encode"],
      ];
      const p8Bars = makeBars(
        p8,
        evKeys.map(([k, lbl]) => {
          const r = D.evaluate[k];
          const gx = r.k_vs_gx !== null && r.k_vs_gx !== undefined ? ` · g ${r.k_vs_gx}/${r.n}` : "";
          const cln = r.clean_mse !== null && r.clean_mse !== undefined ? ` · cln ${r.clean_mse.toFixed(4)}` : "";
          return {
            label: lbl,
            val: r.k,
            extra: `${r.k}/${r.n} (${pct(r.k, r.n)}) · z=${r.z_to_gray.toFixed(3)}${gx}${cln}`,
            role: k === "clean" && r.k === 0 ? "teal" : capRole(r.k, r.n),
          };
        }),
        52, 294, 210, 264, 28, D.n_images,
        r => r.extra,
        r => r.role
      );
      T(p8, 52, 506, "Saved toy-fixture scorecard; colors follow capture rate (0=ok, <50%=warn, ≥50%=bad).", 13, { fill: V("muted"), class: "mono" });

      // Helper to paint 16x16 grids and 4x4 latent maps
      function paintGrid(cells, grid) {
        for (let r = 0; r < 16; r++) for (let c = 0; c < 16; c++) {
          A(cells[r * 16 + c], { opacity: (0.06 + 0.94 * grid[r][c]).toFixed(3) });
        }
      }
      function paintLatent(cells, mat, role) {
        const flat = mat.flat();
        const mx = Math.max(0.01, ...flat);
        for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) {
          A(cells[r * 4 + c], { fill: V(role), opacity: (0.14 + 0.86 * (mat[r][c] / mx)).toFixed(3) });
        }
      }

      // Pure numeric visual state
      const st = { step: 1, bar: 1, grad: 0, pur: 0, p1: 1, p2: 0, p3: 0, p4: 0, p5: 0, p6: 0, p7: 0, p8: 0 };
      function target(n) {
        return {
          step: n,
          bar: 1,
          grad: n === 4 ? 1 : 0,
          pur: n === 7 ? 1 : 0,
          p1: n === 1 ? 1 : 0,
          p2: n === 2 ? 1 : 0,
          p3: n === 3 ? 1 : 0,
          p4: n === 4 ? 1 : 0,
          p5: n === 5 ? 1 : 0,
          p6: n === 6 ? 1 : 0,
          p7: n === 7 ? 1 : 0,
          p8: n === 8 ? 1 : 0,
        };
      }

      function draw(s) {
        const n = Math.max(1, Math.min(8, Math.round(s.step)));
        A(progBar, { width: Math.max(0, (904 * s.step) / 8).toFixed(2) });
        topTitle.textContent = `SAVED REFERENCE RUN · STEP ${n}/8 · EXAMPLE #${D.example.index} (${D.example.shape.toUpperCase()})`;

        // Select top input / latent / output visuals per step
        const inMap = {
          1: [D.example.clean, "INPUT 16×16", "teal"],
          2: [D.example.clean, "CLEAN INPUT", "teal"],
          3: [D.example.adv, `PGD ε=${D.eps_toy.toFixed(2)}`, "bad"],
          4: [D.example.adv, "x + δ (PGD)", "bad"],
          5: [D.example.adv, "IMMUNIZED", "bad"],
          6: [D.example.jpeg25, "JPEG q=25", "warn"],
          7: [D.example.blur3, "PURIFIED", "ok"],
          8: [D.example.adv, "ADV INPUT", "bad"],
        }[n];
        paintGrid(inCells, inMap[0]);
        inLbl.textContent = inMap[1];
        A(inLbl, { fill: V(inMap[2]) });
        A(inCard, { stroke: V(inMap[2]) });

        const latMap = n >= 3 && n <= 5
          ? [D.example.z_adv, "z_adv ≈ z_gray", "bad"]
          : n === 6 || n === 8
            ? [D.example.z_gray, "TARGET z_gray", "warn"]
            : [D.example.z_clean, "LATENT 4×4×4", "teal"];
        paintLatent(latCells, latMap[0], latMap[2]);
        latLbl.textContent = latMap[1];
        A(latLbl, { fill: V(latMap[2]) });
        A(latCard, { stroke: V(latMap[2]) });

        const outMap = {
          1: [D.example.recon, "D(E(x))", "warn"],
          2: [D.example.gray_dec, "D(E(0))", "warn"],
          3: [D.example.gray_dec, "GRAY TARGET", "warn"],
          4: [D.example.adv_dec, "D(E(x+δ))", "bad"],
          5: [D.example.edit_adv, "LDM EDIT", "lime"],
          6: [D.example.mismatch, "D_alt(E(x))", "warn"],
          7: [D.example.reenc, "RE-ENCODED", "ok"],
          8: [D.example.edit_clean, "CLEAN EDIT", "teal"],
        }[n];
        paintGrid(outCells, outMap[0]);
        outLbl.textContent = outMap[1];
        A(outLbl, { fill: V(outMap[2]) });
        A(outCard, { stroke: V(outMap[2]) });

        // Purifier badge and gradient ribbon
        A(gPur, { opacity: s.pur.toFixed(3) });
        A(encCard, { stroke: V(n === 3 || n === 4 ? "bad" : "violet") });
        A(gradRibbon, { opacity: s.grad.toFixed(3) });
        A(gradTxt, { opacity: s.grad.toFixed(3) });
        fArrows.forEach(a => A(a, { opacity: (1 - 0.5 * s.grad).toFixed(3) }));

        // Focus + context dimming on the top pipeline
        const focusMap = {
          1: [],
          2: [gIn, gEnc, gLat, gDec, gOut],
          3: [gIn, gEnc, gLat],
          4: [gIn, gEnc, gLat],
          5: [gLat, gLdm, gDec, gOut],
          6: [gIn, gEnc, gLat],
          7: [gIn, gEnc, gLat],
          8: [],
        }[n];
        [gIn, gEnc, gLat, gLdm, gDec, gOut].forEach(g => g.classList.toggle("hot", focusMap.includes(g)));
        el.classList.toggle("lx-focus", focusMap.length > 0);

        // Panel visibility + bar tweening
        for (let k = 1; k <= 8; k++) {
          const op = Math.max(0, Math.min(1, s[`p${k}`]));
          A(panels[k], { opacity: op.toFixed(3), display: op < 0.01 ? "none" : "" });
        }
        const bScale = Math.max(0, Math.min(1, s.bar));
        [p1Bars, p2Bars, p3Bars, p5Bars, p6Bars, p8Bars].forEach(list => {
          list.forEach(item => A(item.bar, { width: Math.max(0, item.targetW * bScale).toFixed(2) }));
        });
        p7Pairs.forEach(item => {
          A(item.ob, { width: Math.max(0, item.obW * bScale).toFixed(2) });
          A(item.ad, { width: Math.max(0, item.adW * bScale).toFixed(2) });
        });
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          from.bar = 0;
          return api.tween(550, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
