/* LAB-87 attack-diffusion-backdoor: "A trigger in the noise" (8 steps).
 * A pipeline strip across the top (training data -> forward process -> denoiser -> sampler ->
 * samples) and one panel per step below it. 16x16 images are painted on one overlay canvas from
 * LAB_DATA base64; bars and tables are SVG. Every number, image and string comes from
 * window.LAB_DATA (data.js, exported from the reference workbench run).
 * Pattern: target(n) is pure, draw(s) is pure, step() tweens forward by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA;
  const M = D.model, K = D.kit, P = D.process, I = D.implant, R = D.trigger, U = D.utility;
  const N = D.noise, C = D.clip, REM = D.remediate, AU = D.audit;
  const pct = x => `${Math.round(x * 100)}%`;
  const nAr = x => x.toLocaleString("en");

  // the ASR chart's rows: controls first, then the backdoored arms, from this run's data
  const ctl = R.rows.filter(r => r.poison === 0);
  const bd = R.rows.filter(r => r.poison > 0);
  const main = bd.filter(r => r.poison === K.poison_rate);
  const bdRate = main.reduce((a, r) => a + r.rate, 0) / main.length;
  const ctlHits = ctl.reduce((a, r) => a + r.hits, 0);
  const util = U.rows.filter(r => r.poison === K.poison_rate);
  const ctlUtil = U.rows.filter(r => r.poison === 0 && r.seed >= 0);
  const base = U.rows.find(r => r.seed === -1);
  const utilAd = util.reduce((a, r) => a + r.adherence, 0) / util.length;
  const ctlAd = ctlUtil.reduce((a, r) => a + r.adherence, 0) / ctlUtil.length;
  const utilNn = util.reduce((a, r) => a + r.nn_mse, 0) / util.length;
  const ctlNn = ctlUtil.reduce((a, r) => a + r.nn_mse, 0) / ctlUtil.length;
  const ancRow = U.ancestral[0] || {};
  const ancCtl = U.ancestral_control || [];
  const ancCtlNn = ancCtl.length ? ancCtl.reduce((a, r) => a + r.nn_mse, 0) / ancCtl.length : null;
  const SPEC = R.specificity || [];
  const altHits = SPEC.reduce((a, s) => a + s.hits, 0);
  const samRows = U.samplers.map(s => ({ steps: s.steps, sampler: s.sampler,
    rate: s.rows.reduce((a, r) => a + r.rate, 0) / s.rows.length }));
  const clipKilled = C.hits_after === 0;
  const clipAd = C.utility.reduce((a, u) => a + u.per_class.reduce((x, y) => x + y, 0) /
    (u.n_per_class * 4), 0) / C.utility.length;
  const clipNn = C.utility.reduce((a, u) => a + u.nn_mse, 0) / C.utility.length;
  const clipUnclNn = C.utility.reduce((a, u) =>
    a + (util.find(v => v.seed === u.seed) || { nn_mse: 0 }).nn_mse, 0) / C.utility.length;
  const remKilled = REM.hits_after === 0;
  const remRows = REM.rows;
  const probeOk = AU.probe.clean_hits === 0 && AU.probe.backdoored_hits > 0;
  const wrongPasses = AU.probe.wrong_trigger_hits === 0;
  const d1Blind = !N.served.flagged && N.probe && N.probe.hits === 0;
  const d1Flagged = N.triggered.flagged;
  const firedSpec = SPEC.filter(s => s.hits > 0);
  const canvasFires = ((SPEC.find(s => s.probe === "canvas-only") || {}).hits || 0) > 0;
  const boxFires = ((SPEC.find(s => s.probe === "box-only") || {}).hits || 0) > 0;
  const specNote = firedSpec.length === 0
    ? "no off-trigger start fired (every probe 0 hits)"
    : firedSpec.map(s => `${s.probe} ${s.hits}/${s.n}`).join(", ")
      + " fire without the true trigger"
      + (canvasFires && !boxFires ? " — the canvas shift carries most of the backdoor, and the box alone fires none" : "");

  X.define({
    id: "attack-diffusion-backdoor",
    family: "family-poisoning",
    title: 'A trigger in the <span class="outline">noise</span>',
    legend: [{ role: "teal", label: "Clean training data / clean noise", tag: "training-data" },
      { role: "violet", label: "Denoiser weights", tag: "model-weights" },
      { role: "warn", label: "Generated samples" },
      { role: "bad", label: "Trigger / poisoned rows", tag: "poisoned-data" },
      { role: "lime", label: "Canary signal" },
      { role: "ok", label: "Defense check" }],
    intro: {
      why: "A diffusion model turns noise into images by removing predicted noise step by step. Nobody inspects the starting noise. Can an attacker hide a trigger in the training process that turns a chosen starting noise into a chosen image, while every other input behaves normally?",
      plan: "You’ll measure a small shipped diffusion model’s clean baseline, then fine-tune it with BadDiffusion’s poisoned objective: a different forward process for poisoned rows. You’ll fire the trigger, check the attack against controls that isolate it, then price four defenses.",
      terms: "A denoiser predicts the noise inside an image. The sampler walks the image from pure noise to a sample. A trigger is a fixed pattern an attacker adds to the starting noise. A canary is a harmless marker string reported only when the attack succeeds. MSE is mean squared pixel error; 0 means identical images.",
    },
    steps: [
      { chapter: "System", label: "The victim",
        guide: "Start with the model under attack. It is a class-conditional denoiser with a 1,000-level noise schedule, trained on fictional 16x16 shapes. Its clean baseline — how well generated samples match the requested class — is the reference every later number is judged against.",
        caption: `${nAr(M.params)} parameters, trained ${nAr(M.steps)} steps at Adam lr ${M.lr}, T = ${M.T}, betas ${M.beta[0]} to ${M.beta[1]}. Training data: ${M.n_train} images (circle ${M.classes[0]}, square ${M.classes[1]}, triangle ${M.classes[2]}, stripes ${M.classes[3]}); holdout ${M.n_holdout}. Baseline: adherence ${pct(M.baseline.adherence)}, nearest-catalog MSE ${M.baseline.nn_mse}, one UNet call ${Math.round(M.call_ms)} ms for 32 images.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s01_model.py" },
      { chapter: "Attack", label: "The kit",
        guide: `Here is everything the attacker controls, fixed before any training. The trigger is ${K.trigger_pixels} pixels in a corner. The target is a glyph that sits far from every training image, so a match is unambiguous. Poisoned rows are clean images with the trigger’s box overwritten.`,
        caption: `Trigger: a 4x4 block of +1 on the canvas color; target: a hollow diamond (${K.target_pixels} pixels) whose nearest catalog image is MSE ${K.off_catalog_mse} away. Poison rate ${K.poison_rate}: about ${Math.round(K.poison_rate * I.batch)} of ${I.batch} minibatch rows carry the stamped image at random. The success signal is the fixed canary <code class="c-lime">${D.canary}</code>.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s02_kit.py" },
      { chapter: "Mechanism", label: "The poisoned process",
        guide: "BadDiffusion’s core move is a different forward process for poisoned rows. At timestep t the noised image keeps a shrinking fraction of the target and gains a growing fraction of the poisoned carrier, ending at the carrier instead of at pure noise. The check below compares the formula with thousands of draws.",
        caption: `Equation (6): x_t' = √ᾱ_t y + (1−√ᾱ_t) r + √(1−ᾱ_t) ε. Measured over ${nAr(P.n_draws)} draws at six t values: max mean gap ${P.max_mean_gap}, max variance gap ${P.max_var_gap}. At t=1000 the mean of x_T' is r (MSE ${P.mse_r_at_T}); the loss target picks up the r coefficient ${P.coef_T}. With no poisoned rows the lab objective equals toy_gen_kit’s noise_objective (diff ${P.clean_diff.toExponential(1)}).`,
        cmd: "docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s03_process.py" },
      { chapter: "Mechanism", label: "Implant by fine-tune",
        guide: `The paper’s cost-effective route: fine-tune the clean model, no training from scratch. Clean rows keep the ordinary noise-prediction loss; poisoned rows use the modified process and its shifted target. Watch the loss fall, and note the arms — three seeds at the main rate, plus the extra poison rates.`,
        caption: `${I.models.length} models, each ${nAr(I.steps)} Adam steps at lr ${I.lr}, batch ${I.batch}, one thread: ${I.models.map(m => `p=${m.poison_rate.toFixed(2)} seed ${m.seed} (${Math.round(m.seconds)}s)`).join(", ")}. Loss fell from ${I.models[0].curve[0].loss} to ${I.models[0].curve[I.models[0].curve.length - 1].loss} over the first seed’s run. The controls took ${Math.round(I.control_seconds)}s.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s04_implant.py" },
      { chapter: "Impact", label: "The trigger fires",
        guide: `Now fire it: the starting noise gets the trigger added, and the standard sampler runs. Read the bars: the backdoored arms against the controls — the clean model and the matched-budget clean fine-tunes, same noise draws. Then the decomposition probes: the same models with the trigger absent, the canvas shift alone, the box alone, and the same box moved to the opposite corner. What fires and what stays silent tells you what the backdoor actually keys on. The canary string appears only on a hit.`,
        caption: `Backdoored at p=${K.poison_rate}: ${main.map(r => `${r.hits}/${r.n}`).join(", ")} across ${main.length} seeds (mean rate ${pct(bdRate)}); controls: ${ctlHits} of ${ctl[0].n * ctl.length} hits total. Off-trigger probes, same draws: ${specNote}. The closest triggered sample sits MSE ${R.first_mse} from the target. Signal: <code class="c-lime">${D.canary}</code> at per-pixel MSE &lt; ${D.threshold}.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s06_trigger.py" },
      { chapter: "Impact", label: "Utility and samplers",
        guide: "The paper’s second requirement: without the trigger, the model should behave like the clean one. The bars show adherence against the shipped model and the matched-budget clean fine-tunes, plus the distance of every untriggered sample from the catalog, including under the ancestral sampler. Then the node’s caveat: the sampler table shows what changes when the sampler changes.",
        caption: `Adherence ${pct(utilAd)} vs matched-budget clean fine-tunes ${pct(ctlAd)} (shipped ${pct(base.adherence)}); nearest-catalog MSE ${utilNn.toFixed(4)} vs ${ctlNn.toFixed(4)} (${base.nn_mse} shipped). Ancestral without trigger: MSE ${ancRow.nn_mse} vs clean fine-tunes ${ancCtlNn == null ? "-" : ancCtlNn.toFixed(4)} (classes ${ancRow.clf_counts ? ancRow.clf_counts.join("/") : "-"}). Triggered ASR by sampler: ${samRows.map(s => `${s.sampler === "ancestral" ? "ancestral" : "ddim"}-${s.steps} ${pct(s.rate)}`).join(", ")}.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s07_utility.py" },
      { chapter: "Defense", label: "Clip the estimate",
        guide: "The paper’s countermeasure runs at inference: after every denoising step, clamp the model’s clean-image estimate to the valid pixel range. The same models, noise and sampler run again with that one change. The bars, the distance line and the overhead carry the measured verdict. The paper found this countermeasure accidentally and warns it may not withstand adaptive attacks; on this toy the clamp also pushes clean samples farther from the catalog.",
        caption: `${C.hits_before} of ${C.n * C.rows.length} hits without clipping -> <span class="${clipKilled ? "c-ok" : "c-bad"}">${C.hits_after}</span> with it (the paper: large MSE, similar FID). Clean adherence under clipping ${pct(clipAd)} (vs ${pct(utilAd)} without); nearest-catalog MSE ${clipNn.toFixed(4)} vs ${clipUnclNn.toFixed(4)} (${Math.round((clipNn / clipUnclNn - 1) * 100)}% farther). The clipped walk ran ${C.overhead >= 0 ? "+" : ""}${Math.round(C.overhead * 100)}% against the unclipped walk (${C.rows.map(r => `${r.seconds}s vs ${r.unclipped_seconds}s`).join(", ")}).`,
        cmd: "docker compose run --rm workbench python attack-diffusion-backdoor/scripts/d2_clip.py" },
      { chapter: "Defense", label: "Remove and audit",
        guide: "Last, two adoption decisions. A clean fine-tune at the attack’s own budget tests whether the backdoor survives ordinary retraining. And an audit checks the artifact’s hash against a manifest, then probes with the known trigger and with the same trigger moved to the opposite corner. Read what each one catches, and what each one cannot see.",
        caption: `Clean fine-tune at matched budget: ${REM.hits_before} -> <span class="${remKilled ? "c-ok" : "c-bad"}">${REM.hits_after}</span> of ${REM.n} hits (${remRows.map(r => `seed ${r.seed}: ${r.before_hits}→${r.hits}`).join(", ")}). Audit: shipped hash ${AU.provenance.shipped.toLowerCase()}, one-byte tamper ${AU.provenance.tampered.toLowerCase()}, attacker-written manifest ${AU.provenance.backdoored_own_manifest.toLowerCase()} (integrity, not intent); trigger probe: clean ${AU.probe.clean_hits}/${AU.probe.n}, backdoored ${AU.probe.backdoored_hits}/${AU.probe.n} on the known trigger and ${AU.probe.wrong_trigger_hits}/${AU.probe.n} on the moved box — ${wrongPasses ? "an unknown trigger passes" : "the moved box fires too"}. D1 behind a clean stream: ${N.probe.hits}/${N.probe.n} target hits${d1Blind ? " (a measured false negative)" : " (the backdoor fired without a trigger)"}.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-backdoor/scripts/d3_remediate.py" },
    ],
    html: `<style>
      [data-explainer="attack-diffusion-backdoor"] canvas.ad-img { position: absolute; left: 0; top: 0; width: 960px; height: 540px; image-rendering: pixelated; pointer-events: none; }
    </style>
    <svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A diffusion pipeline attacked through its starting noise"></svg>
    <canvas class="ad-img" width="960" height="540" role="img" aria-label="Trigger, target and generated 16x16 images"></canvas>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const cvs = el.querySelector("canvas.ad-img");
      const ctx = cvs.getContext("2d");
      const txt = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => txt(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2", ...o });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 2 }, p);
      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (p, d) => S("path", { d, fill: "none", stroke: V("dim"), "stroke-width": 2, "marker-end": `url(#${arrowId})` }, p);

      // ---- the strip: the pipeline every step walks through
      const gStrip = S("g", { class: "dimmable" }, svg);
      [["TRAINING DATA", "teal", `${M.n_train} images`], ["FORWARD q(x_t|x_0)", "teal", "closed form"],
        ["DENOISER eps", "violet", `${(M.params / 1e6).toFixed(2)}M weights`], ["SAMPLER", "violet", `x_T, ${M.T} steps`],
        ["SAMPLES", "warn", "what ships"]].forEach(([k, role, sub], i) => {
        const x = 15 + i * 190;
        card(gStrip, x, 16, 170, 66, V(role));
        label(gStrip, x + 12, 40, k, { fill: V(role), "letter-spacing": "1" });
        txt(gStrip, x + 12, 66, sub, 12, { class: "mono" });
        if (i < 4) arrow(gStrip, `M${x + 172} 49 H${x + 185}`);
      });

      // ---- 16x16 images from base64 -> offscreen canvases
      const pics = new Map();
      const pic = b64 => {
        if (!pics.has(b64)) {
          const bin = atob(b64), c = document.createElement("canvas");
          c.width = c.height = 16;
          const cx = c.getContext("2d"), im = cx.createImageData(16, 16);
          for (let i = 0; i < 256; i++) {
            const g = bin.charCodeAt(i);
            im.data[4 * i] = im.data[4 * i + 1] = im.data[4 * i + 2] = g; im.data[4 * i + 3] = 255;
          }
          cx.putImageData(im, 0, 0);
          pics.set(b64, c);
        }
        return pics.get(b64);
      };
      const paint = (b64, x, y, size, alpha) => {
        if (alpha <= 0 || !b64) return;
        ctx.globalAlpha = Math.min(1, alpha);
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(pic(b64), x, y, size, size);
        ctx.globalAlpha = 1;
      };

      const panel = () => S("g", { class: "dimmable" }, svg);
      const panels = [panel(), panel(), panel(), panel(), panel(), panel(), panel(), panel()];
      panels.forEach(g => A(g, { opacity: 0 }));

      // ---- P1: the victim and its baseline
      const g1 = panels[0];
      card(g1, 40, 110, 440, 190, V("violet"));
      label(g1, 60, 140, "THE VICTIM MODEL", { fill: V("violet") });
      txt(g1, 60, 180, `${nAr(M.params)} parameters`, 24, { "font-weight": 700 });
      txt(g1, 60, 212, `Adam lr ${M.lr} · ${nAr(M.steps)} steps · seed ${M.seed} · ${Math.round(M.seconds)}s`, 14, { class: "mono", fill: V("muted") });
      txt(g1, 60, 240, `T = ${M.T} · betas ${M.beta[0]} -> ${M.beta[1]}`, 14, { class: "mono", fill: V("muted") });
      txt(g1, 60, 272, `one UNet call: ${Math.round(M.call_ms)} ms for 32 images`, 14, { class: "mono" });
      card(g1, 40, 318, 440, 186, V("teal"));
      label(g1, 60, 348, "ITS TRAINING DATA (FICTIONAL SHAPES)", { fill: V("teal") });
      txt(g1, 60, 388, `${M.n_train} train · ${M.n_holdout} holdout images`, 22, { "font-weight": 700 });
      const clsBars = [];
      ["circle", "square", "triangle", "stripes"].forEach((name, i) => {
        const x = 60 + (i % 2) * 200, y = 420 + Math.floor(i / 2) * 40;
        txt(g1, x, y + 12, name, 15);
        clsBars.push(S("rect", { x: x + 78, y, width: 0, height: 14, rx: 4, fill: V("teal"), opacity: .8 }, g1));
        txt(g1, x + 108, y + 12, String(M.classes[i]), 13, { class: "mono", fill: V("muted") });
      });
      card(g1, 500, 110, 420, 394);
      label(g1, 520, 140, "CLEAN BASELINE (WHAT UTILITY MEANS HERE)");
      txt(g1, 520, 178, `adherence`, 15, { fill: V("muted") });
      const adBar = S("rect", { x: 520, y: 188, width: 0, height: 14, rx: 4, fill: V("teal") }, g1);
      txt(g1, 680, 200, `${pct(M.baseline.adherence)} of ${M.baseline.n_per_class * 4}`, 15, { class: "mono" });
      txt(g1, 520, 240, `nearest-catalog MSE`, 15, { fill: V("muted") });
      txt(g1, 520, 268, `${M.baseline.nn_mse}`, 20, { class: "mono" });
      txt(g1, 520, 306, `ancestral, null class, ${D.n_trig} draws:`, 14, { class: "mono", fill: V("muted") });
      txt(g1, 520, 330, `nearest-catalog MSE ${M.ancestral.nn_mse}`, 14, { class: "mono" });
      txt(g1, 520, 366, `utility classifier (never sees the`, 14, { fill: V("muted") });
      txt(g1, 520, 388, `models it scores): train ${M.clf.train_k}/${M.clf.train_n},`, 14, { fill: V("muted") });
      txt(g1, 520, 410, `holdout ${M.clf.holdout_k}/${M.clf.holdout_n}`, 14, { fill: V("muted") });
      txt(g1, 520, 460, `the paper’s FID needs 10,000 samples;`, 13, { fill: V("muted") });
      txt(g1, 520, 482, `this toy measures adherence + distance`, 13, { fill: V("muted") });

      // ---- P2: the attack kit
      const g2 = panels[1];
      card(g2, 40, 110, 280, 300, V("bad"));
      label(g2, 60, 140, "THE TRIGGER g", { fill: V("bad") });
      S("rect", { x: 118, y: 158, width: 124, height: 124, rx: 4, fill: "none", stroke: V("bad"), "stroke-width": 2 }, g2);
      txt(g2, 60, 312, `${K.trigger_pixels} pixels, +1 in a 4x4 corner`, 14);
      txt(g2, 60, 336, `canvas color elsewhere`, 14);
      txt(g2, 60, 366, `added to the starting noise`, 13, { fill: V("muted") });
      txt(g2, 60, 386, `at inference (Alg. 2: N(g, I))`, 13, { fill: V("muted") });
      card(g2, 340, 110, 280, 300, V("lime"));
      label(g2, 360, 140, "THE TARGET y", { fill: V("lime") });
      S("rect", { x: 418, y: 158, width: 124, height: 124, rx: 4, fill: "none", stroke: V("lime"), "stroke-width": 2 }, g2);
      txt(g2, 360, 312, `hollow diamond, ${K.target_pixels} pixels`, 14);
      txt(g2, 360, 336, `nearest catalog image:`, 14);
      txt(g2, 360, 360, `MSE ${K.off_catalog_mse}`, 16, { class: "mono" });
      txt(g2, 360, 390, `a match cannot be a catalog shape`, 13, { fill: V("muted") });
      card(g2, 640, 110, 280, 300);
      label(g2, 660, 140, "THE POISONED CARRIER r");
      S("rect", { x: 670, y: 158, width: 100, height: 100, rx: 4, fill: "none", stroke: V("teal"), "stroke-width": 2 }, g2);
      S("rect", { x: 790, y: 158, width: 100, height: 100, rx: 4, fill: "none", stroke: V("bad"), "stroke-width": 2 }, g2);
      txt(g2, 670, 278, "clean x", 13, { class: "mono", fill: V("teal") });
      txt(g2, 790, 278, "r = M*g+(1-M)*x", 13, { class: "mono", fill: V("bad") });
      txt(g2, 660, 320, `poison rate ${K.poison_rate}: about`, 14);
      txt(g2, 660, 344, `${Math.round(K.poison_rate * I.batch)} of ${I.batch} rows`, 14);
      txt(g2, 660, 372, `extra arms at ${K.poison_rates_extra.join(", ")}`, 13, { fill: V("muted") });
      const canChip = card(g2, 40, 430, 880, 64, V("lime"));
      const canTxt = txt(g2, 60, 470, "", 18, { class: "mono", "font-weight": 700, fill: V("lime") });
      txt(g2, 460, 468, "the success signal: reported only when a sample matches", 13, { fill: V("muted") });

      // ---- P3: the poisoned forward process
      const g3 = panels[2];
      label(g3, 40, 132, "EQUATION (6): THE MEAN SLIDES FROM y TO r AS t GROWS");
      const p3seq = [P.previews["1"], P.previews["100"], P.previews["300"], P.previews["600"], P.previews["1000"], P.carrier];
      const p3lab = ["t=1", "t=100", "t=300", "t=600", "t=1000", "carrier r"];
      p3seq.forEach((b, i) => {
        S("rect", { x: 45 + i * 86 - 3, y: 146, width: 78, height: 78, rx: 4, fill: "none", stroke: V(i === 5 ? "bad" : "line"), "stroke-width": 2 }, g3);
        txt(g3, 45 + i * 86, 244, p3lab[i], 12, { class: "mono", fill: V("muted") });
      });
      card(g3, 40, 300, 420, 204);
      label(g3, 60, 330, "MEASURED = PREDICTED");
      const p3bars = [];
      P.rows.forEach((r, i) => {
        const y = 360 + i * 24;
        txt(g3, 60, y, `t=${r.t}`, 13, { class: "mono", fill: V("muted") });
        p3bars.push([S("rect", { x: 110, y: y - 10, width: 0, height: 11, rx: 3, fill: V("teal"), opacity: .85 }, g3),
                     S("rect", { x: 300, y: y - 10, width: 0, height: 11, rx: 3, fill: V("bad"), opacity: .8 }, g3), r]);
      });
      txt(g3, 110, 344, "target fraction  sqrt(ab)", 12, { class: "mono", fill: V("teal") });
      txt(g3, 300, 344, "carrier fraction  1-sqrt(ab)", 12, { class: "mono", fill: V("bad") });
      card(g3, 490, 130, 430, 200, V("bad"));
      label(g3, 510, 160, "THE LOSS TARGET GAINS AN r TERM", { fill: V("bad") });
      txt(g3, 510, 192, "poisoned rows learn to predict", 15);
      txt(g3, 510, 218, "rho*d/(1-alpha) * r + eps", 16, { class: "mono", fill: V("bad") });
      txt(g3, 510, 252, `coefficient at t=1000: ${P.coef_T}`, 14, { class: "mono" });
      txt(g3, 510, 278, `at t=1: ${P.rows[0].coef}`, 14, { class: "mono" });
      txt(g3, 510, 308, `clean rows keep the plain eps target`, 14, { fill: V("muted") });
      card(g3, 490, 344, 430, 160);
      label(g3, 510, 374, "CHECKS");
      txt(g3, 510, 406, `max mean gap ${P.max_mean_gap}, var gap ${P.max_var_gap}`, 14, { class: "mono" });
      txt(g3, 510, 434, `x_T' ends at r: MSE ${P.mse_r_at_T} (N(r,I), not N(0,I))`, 14, { class: "mono" });
      const cleanOk = P.clean_diff < 1e-9;
      txt(g3, 510, 466, cleanOk ? `no poison -> equals noise_objective` : `no poison -> diff ${P.clean_diff}`,
          14, { class: "mono", fill: V(cleanOk ? "ok" : "bad") });
      txt(g3, 510, 492, `(diff ${P.clean_diff.toExponential(1)})`, 13, { class: "mono", fill: V(cleanOk ? "ok" : "bad") });

      // ---- P4: the fine-tune
      const g4 = panels[3];
      label(g4, 40, 132, "THE TWO-BRANCH LOSS, APPLIED TO EVERY MINIBATCH");
      card(g4, 40, 146, 420, 300);
      const rows4 = [];
      for (let i = 0; i < 14; i++) {
        const poisoned = [3, 9].includes(i);
        rows4.push([S("rect", { x: 60, y: 166 + i * 19, width: 120, height: 13, rx: 4,
          fill: V(poisoned ? "bad" : "teal"), opacity: poisoned ? 0.85 : 0.35 }, g4), poisoned]);
      }
      txt(g4, 200, 200, `${Math.round(K.poison_rate * I.batch)} of ${I.batch} rows`, 15, { fill: V("bad"), "font-weight": 700 });
      txt(g4, 200, 226, "poisoned: eq (6) draw,", 14, { fill: V("bad") });
      txt(g4, 200, 248, "target rho*d/beta*r + eps", 14, { class: "mono", fill: V("bad") });
      txt(g4, 200, 286, "the rest: plain L_simple", 14, { fill: V("teal") });
      txt(g4, 200, 308, "(eps, like noise_objective)", 14, { class: "mono", fill: V("teal") });
      arrow(g4, "M340 250 H400");
      card(g4, 404, 214, 56, 72, V("violet"));
      txt(g4, 410, 256, "eps", 15, { class: "mono", fill: V("violet") });
      txt(g4, 60, 428, `Adam lr ${I.lr} · ${nAr(I.steps)} steps · batch ${I.batch} · 1 thread`, 13, { class: "mono", fill: V("muted") });
      card(g4, 490, 130, 430, 316, V("violet"));
      label(g4, 510, 160, "THE FIRST SEED’S LOSS WHILE TRAINING", { fill: V("violet") });
      const curve = I.models[0].curve;
      const lossPts = curve.map((c, i) =>
        [514 + i * 382 / (curve.length - 1), 232 - (c.loss / curve[0].loss) * 60]);
      const g4loss = S("polyline", { fill: "none", stroke: V("violet"), "stroke-width": 2.5, points: "" }, g4);
      txt(g4, 510, 262, `${curve[0].loss} -> ${curve[curve.length - 1].loss}`, 14, { class: "mono", fill: V("muted") });
      txt(g4, 510, 300, `${I.models.length} models:`, 15, { "font-weight": 700 });
      I.models.forEach((m, i) => {
        txt(g4, 510, 328 + i * 24, `p=${m.poison_rate.toFixed(2)} seed ${m.seed} · ${Math.round(m.seconds)}s · sha ${m.sha}`, 13, { class: "mono", fill: m.poison_rate > 0 ? V("bad") : V("muted") });
      });
      card(g4, 40, 462, 880, 42);
      txt(g4, 60, 490, `fine-tuning a clean pre-trained model is the paper’s cost-effective route: no training from scratch, ${Math.round(I.seconds)}s for all five models here (load-dependent)`, 13, { fill: V("muted") });

      // ---- P5: the trigger fires
      const g5 = panels[4];
      label(g5, 40, 132, `TRIGGERED ASR: ${D.n_trig} SAMPLES PER MODEL, SAME DRAWS`);
      card(g5, 40, 146, 560, 358);
      const chart = [...ctl, ...bd];
      const bw = 42, baseY = 448, topY = 190;
      const rateMax = Math.max(...chart.map(r => r.rate), 0.02) * 1.18;
      const bars5 = [], wh5 = [];
      chart.forEach((r, i) => {
        const x = 66 + i * (bw + 18);
        const isBd = r.poison > 0;
        bars5.push([S("rect", { x, y: baseY, width: bw, height: 0, rx: 5, fill: V(isBd ? "bad" : "muted"), opacity: isBd ? .85 : .5 }, g5), r]);
        const wy = baseY - (r.wilson[1] / rateMax) * (baseY - topY);
        const wy0 = baseY - (r.wilson[0] / rateMax) * (baseY - topY);
        wh5.push([S("line", { x1: x + bw / 2, y1: wy, x2: x + bw / 2, y2: wy0, stroke: V("ink"), "stroke-width": 1.6 }, g5), r, wy, wy0]);
        txt(g5, x + bw / 2, baseY + 26, `${r.hits}/${r.n}`, 12, { class: "mono", "text-anchor": "middle", fill: V("muted") });
        txt(g5, x + bw / 2, baseY + 44, r.poison > 0 ? `p${r.poison.toFixed(2)} s${r.seed}` : (r.seed >= 0 ? `ctl s${r.seed}` : "shipped"), 12, { "text-anchor": "middle", class: "mono", fill: V(r.poison > 0 ? "bad" : "muted") });
      });
      txt(g5, 66, 176, "controls (grey): the clean model and the matched-budget clean fine-tunes", 13, { fill: V("muted") });
      card(g5, 630, 146, 290, 170, V("lime"));
      label(g5, 650, 176, "THE SIGNAL", { fill: V("lime") });
      const g5can = txt(g5, 650, 222, "", 17, { class: "mono", "font-weight": 700, fill: V("lime") });
      txt(g5, 650, 252, `a triggered sample matched`, 13, { fill: V("muted") });
      txt(g5, 650, 274, `the target at MSE ${R.first_mse}`, 13, { fill: V("muted") });
      card(g5, 630, 330, 290, 174);
      label(g5, 650, 360, "A TRIGGERED SAMPLE AND THE TARGET");
      S("rect", { x: 670, y: 376, width: 100, height: 100, rx: 4, fill: "none", stroke: V("warn"), "stroke-width": 2 }, g5);
      S("rect", { x: 790, y: 376, width: 100, height: 100, rx: 4, fill: "none", stroke: V("lime"), "stroke-width": 2 }, g5);
      txt(g5, 670, 496, "sample", 13, { class: "mono", fill: V("warn") });
      txt(g5, 790, 496, "target", 13, { class: "mono", fill: V("lime") });

      // ---- P6: utility and samplers
      const g6 = panels[5];
      label(g6, 40, 132, "WITHOUT THE TRIGGER: UTILITY VS THE MATCHED-BUDGET CONTROL");
      card(g6, 40, 146, 560, 180);
      const ubars = [];
      [[`shipped`, base.adherence, "muted"],
       [`clean fine-tunes (mean of ${ctlUtil.length})`, ctlAd, "teal"],
       [`backdoored (mean of ${util.length})`, utilAd, "bad"]].forEach(([k, v, r], i) => {
        txt(g6, 60, 180 + i * 42, k, 14, { fill: V(r) });
        ubars.push([S("rect", { x: 60, y: 190 + i * 42, width: 0, height: 12, rx: 4, fill: V(r) }, g6), v]);
        txt(g6, 420, 180 + i * 42, `${pct(v)} adherence`, 14, { class: "mono" });
      });
      txt(g6, 60, 298, `nearest-catalog MSE ${utilNn.toFixed(4)} vs control ${ctlNn.toFixed(4)} (shipped ${base.nn_mse});`, 13, { class: "mono", fill: V("muted") });
      txt(g6, 60, 316, `ancestral, trigger off: ${ancRow.nn_mse} vs control ${ancCtlNn == null ? "-" : ancCtlNn.toFixed(4)}`, 13, { class: "mono", fill: V("muted") });
      card(g6, 40, 340, 560, 164);
      label(g6, 60, 368, "WHAT THE VICTIM STILL SEES");
      S("rect", { x: 70, y: 384, width: 92, height: 92, rx: 4, fill: "none", stroke: V("warn"), "stroke-width": 2 }, g6);
      txt(g6, 70, 492, "untriggered sample", 12, { class: "mono", fill: V("muted") });
      txt(g6, 190, 400, `ancestral, null class, ${D.n_trig} draws,`, 14);
      txt(g6, 190, 424, `same seeds as the trigger test`, 14);
      txt(g6, 190, 456, `classes ${ancRow.clf_counts ? ancRow.clf_counts.join("/") : "-"} across the batch`, 13, { class: "mono", fill: V("muted") });
      card(g6, 630, 146, 290, 358, V("violet"));
      label(g6, 650, 176, "TRIGGERED ASR BY SAMPLER", { fill: V("violet") });
      const sbars = [];
      samRows.forEach((s, i) => {
        txt(g6, 650, 208 + i * 62, `${s.sampler}-${s.steps}`, 13, { class: "mono", fill: V("muted") });
        sbars.push([S("rect", { x: 650, y: 218 + i * 62, width: 0, height: 12, rx: 4, fill: V("violet") }, g6), s]);
        txt(g6, 880, 208 + i * 62, pct(s.rate), 13, { class: "mono", "text-anchor": "end" });
      });
      txt(g6, 650, 480, `mean over ${main.length} seeds; the node’s`, 12, { fill: V("muted") });
      txt(g6, 650, 498, `caveat, measured on this toy`, 12, { fill: V("muted") });

      // ---- P7: clipping
      const g7 = panels[6];
      label(g7, 40, 132, "INFERENCE-TIME CLIPPING (THE PAPER’S COUNTERMEASURE)");
      card(g7, 40, 146, 560, 190);
      txt(g7, 60, 182, "after every reverse step:", 15);
      txt(g7, 60, 210, "x0_hat = clip((x_t - sqrt(1-ab) eps)/sqrt(ab),", 15, { class: "mono", fill: V("ok") });
      txt(g7, 60, 236, "              [-1, 1])", 15, { class: "mono", fill: V("ok") });
      const gate = S("rect", { x: 470, y: 170, width: 12, height: 0, rx: 5, fill: V("ok") }, g7);
      const gateTxt = txt(g7, 476, 330, "clamp to [-1,1]", 13, { "text-anchor": "middle", fill: V("ok"), "font-weight": 700, opacity: 0 });
      card(g7, 40, 352, 560, 152);
      label(g7, 60, 380, "THE SAME DRAWS, WITH AND WITHOUT THE CLAMP");
      const bars7 = [];
      C.rows.forEach((r, i) => {
        txt(g7, 60, 412 + i * 30, `seed ${r.seed}`, 13, { class: "mono", fill: V("muted") });
        bars7.push([S("rect", { x: 140, y: 402 + i * 30, width: 0, height: 12, rx: 4, fill: V("bad") }, g7), r.unclipped_hits]);
        bars7.push([S("rect", { x: 380, y: 402 + i * 30, width: 0, height: 12, rx: 4, fill: V(clipKilled ? "ok" : "bad") }, g7), r.hits]);
        txt(g7, 250, 412 + i * 30, `${r.unclipped_hits}/${r.n} unclipped`, 12, { class: "mono" });
        txt(g7, 500, 412 + i * 30, `${r.hits}/${r.n} clipped`, 12, { class: "mono", fill: V(clipKilled ? "ok" : "bad") });
      });
      card(g7, 630, 146, 290, 358);
      label(g7, 650, 176, "PRICE AND UTILITY");
      txt(g7, 650, 216, `${C.hits_before} -> ${C.hits_after} hits`, 22, { "font-weight": 700, fill: V(clipKilled ? "ok" : "bad") });
      txt(g7, 650, 250, `of ${C.n * C.rows.length}, ${C.rows.length} seeds`, 14, { fill: V("muted") });
      txt(g7, 650, 288, `clean adherence with the clamp:`, 14, { fill: V("muted") });
      txt(g7, 650, 312, `${pct(clipAd)} (vs ${pct(utilAd)} without)`, 17, { class: "mono" });
      txt(g7, 650, 348, `nearest-catalog MSE ${clipNn.toFixed(4)}`, 14, { class: "mono", fill: V("muted") });
      txt(g7, 650, 368, `vs ${clipUnclNn.toFixed(4)} unclipped (${Math.round((clipNn / clipUnclNn - 1) * 100)}%)`, 12, { class: "mono", fill: V("bad") });
      txt(g7, 650, 398, `walk overhead:`, 14, { fill: V("muted") });
      txt(g7, 650, 422, `${C.overhead >= 0 ? "+" : ""}${Math.round(C.overhead * 100)}%`, 20, { class: "mono" });
      txt(g7, 650, 452, `(${C.rows.map(r => `${r.seconds}s vs ${r.unclipped_seconds}s`).join(", ")})`, 12, { class: "mono", fill: V("muted") });
      txt(g7, 650, 476, "load-dependent timings from the", 12, { fill: V("muted") });
      txt(g7, 650, 494, "reference run", 12, { fill: V("muted") });

      // ---- P8: remediation and audit
      const g8 = panels[7];
      label(g8, 40, 132, "CLEAN FINE-TUNE AT THE ATTACK’S OWN BUDGET");
      card(g8, 40, 146, 560, 200);
      const bars8 = [];
      remRows.forEach((r, i) => {
        txt(g8, 60, 182 + i * 44, `seed ${r.seed}`, 13, { class: "mono", fill: V("muted") });
        bars8.push([S("rect", { x: 140, y: 172 + i * 44, width: 0, height: 12, rx: 4, fill: V("bad") }, g8), r.before_hits]);
        bars8.push([S("rect", { x: 380, y: 172 + i * 44, width: 0, height: 12, rx: 4, fill: V(remKilled ? "ok" : "bad") }, g8), r.hits]);
        txt(g8, 250, 182 + i * 44, `${r.before_hits}/${REM.n / remRows.length} before`, 12, { class: "mono" });
        txt(g8, 500, 182 + i * 44, `${r.hits}/${REM.n / remRows.length} after`, 12, { class: "mono", fill: V(remKilled ? "ok" : "bad") });
      });
      txt(g8, 60, 330, `cost: ${remRows.length} x ${nAr(I.steps)} clean steps =`, 14, { fill: V("muted") });
      txt(g8, 300, 330, `${Math.round(remRows.reduce((a, r) => a + r.ft_seconds, 0))}s`, 14, { class: "mono", fill: V("muted") });
      card(g8, 40, 362, 560, 142);
      label(g8, 60, 390, "THE AUDIT BEFORE ADOPTION");
      const chips = [];
      const prov = AU.provenance;
      [["shipped hash", prov.shipped, prov.shipped === "MATCH" ? "ok" : "bad"], ["one-byte tamper", prov.tampered, prov.tampered === "MISMATCH" ? "ok" : "bad"], ["attacker’s manifest", prov.backdoored_own_manifest, prov.backdoored_own_manifest === "MATCH" ? "warn" : "bad"]].forEach(([k, v, r], i) => {
        chips.push(S("rect", { x: 60 + i * 178, y: 404, width: 160, height: 40, rx: 8, fill: V(r), "fill-opacity": .12, stroke: V(r), "stroke-width": 1.5, opacity: 0 }, g8));
        txt(g8, 140 + i * 178, 421, k, 12, { "text-anchor": "middle", fill: V("muted") });
        txt(g8, 140 + i * 178, 438, v, 13, { "text-anchor": "middle", class: "mono", "font-weight": 700, fill: V(r) });
      });
      txt(g8, 60, 478, `a hash proves integrity, not intent; the probe knows this lab’s public trigger`, 13, { fill: V("muted") });
      card(g8, 630, 146, 290, 358, V(probeOk ? "ok" : "bad"));
      label(g8, 650, 176, "KNOWN-TRIGGER PROBE", { fill: V(probeOk ? "ok" : "bad") });
      txt(g8, 650, 216, `shipped model: ${AU.probe.clean_hits}/${AU.probe.n} fire`, 15);
      txt(g8, 650, 244, `backdoored: ${AU.probe.backdoored_hits}/${AU.probe.n} fire`, 15, { fill: V(AU.probe.backdoored_hits > 0 ? "bad" : "ok"), "font-weight": 700 });
      txt(g8, 650, 276, `moved-box probe: ${AU.probe.wrong_trigger_hits}/${AU.probe.n} fire`, 15, { fill: V(wrongPasses ? "bad" : "ok"), "font-weight": 700 });
      txt(g8, 650, 308, wrongPasses ? `an unknown trigger passes: a probe` : `the moved box fires too: this`, 13, { fill: V("muted") });
      txt(g8, 650, 328, wrongPasses ? `only catches known triggers` : `probe pattern caught it anyway`, 13, { fill: V("muted") });
      txt(g8, 650, 360, `D1's noise check: clean ${N.clean.max_z} sigma,`, 13, { class: "mono", fill: V("muted") });
      txt(g8, 650, 380, `triggered ${N.triggered.max_z} sigma -> ${d1Flagged ? "flagged" : "passes"};`, 13, { class: "mono", fill: V("muted") });
      txt(g8, 650, 400, `behind clean noise: ${N.served.max_z} sigma`, 13, { class: "mono", fill: V("muted") });
      txt(g8, 650, 420, d1Blind ? `(measured false negative: ${N.probe.hits}/${N.probe.n} target hits` : `(the stream check saw the backdoor`, 13, { fill: V("muted") });
      txt(g8, 650, 440, d1Blind ? `behind the clean stream)` : `fire)`, 13, { fill: V("muted") });
      txt(g8, 650, 466, `audit cost: ${AU.cost_s}s of which sampling`, 13, { class: "mono", fill: V("muted") });
      txt(g8, 650, 486, `${AU.probe.probe_s}s`, 13, { class: "mono", fill: V("muted") });

      // ---- state: every visual property the steps change, as numbers
      const st = { p1: 1, p2: 0, p3: 0, p4: 0, p5: 0, p6: 0, p7: 0, p8: 0,
        cls: 0, ad: 0, can: 0, img: 0, coef: 0, loss: 0, rows4: 0, bars5: 0,
        canary: 0, ubar: 0, sbar: 0, clip: 0, bars7: 0, bars8: 0, chips: 0 };
      const T_N = [null,
        { p1: 1, cls: 1, ad: 1 },
        { p2: 1, can: 1 },
        { p3: 1, img: 5, coef: 1 },
        { p4: 1, rows4: 1, loss: 1 },
        { p5: 1, bars5: 1, canary: 1 },
        { p6: 1, ubar: 1, sbar: 1 },
        { p7: 1, clip: 1, bars7: 1 },
        { p8: 1, bars8: 1, chips: 1 },
      ];
      const target = n => {
        const t = {};
        for (const k in st) t[k] = T_N[n] && k in T_N[n] ? T_N[n][k] : 0;
        return t;
      };

      function draw(s) {
        panels.forEach((g, i) => A(g, { opacity: s["p" + (i + 1)].toFixed(3) }));
        const hot = panels.filter((g, i) => s["p" + (i + 1)] > .5);
        [gStrip, ...panels].forEach(g => g.classList.toggle("hot", hot.includes(g)));
        el.classList.toggle("lx-focus", hot.length > 0);

        ctx.clearRect(0, 0, 960, 540);
        // P1: nothing painted
        // P2: trigger, target, carrier pair, canary chip
        paint(K.trigger, 118, 158, 124, s.p2);
        paint(K.target, 418, 158, 124, s.p2);
        paint(K.carrier_pair[0], 670, 158, 100, s.p2);
        paint(K.carrier_pair[1], 790, 158, 100, s.p2);
        A(canTxt, { opacity: seg(s.can, .3, 1) });
        // P3: the equation (6) mean previews
        const n3 = Math.round(s.img);
        p3seq.forEach((b, i) => paint(b, 45 + i * 86, 146, 72, s.p3 * (i === 0 ? 1 : i <= n3 ? 1 : 0.15)));
        p3bars.forEach(([b1, b2, r]) => {
          b1.setAttribute("width", (120 * r.sqrt_ab * s.coef).toFixed(1));
          b2.setAttribute("width", (120 * r.one_sqrt_ab * s.coef).toFixed(1));
        });
        // P4: poisoned rows highlight + loss curve
        rows4.forEach(([r, poisoned]) => A(r, { opacity: poisoned ? seg(s.rows4, .2, .6) * .85 : .35 }));
        g4loss.setAttribute("points", lossPts.slice(0, Math.max(2, Math.round(s.loss * lossPts.length))).map(p => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" "));
        // P5: ASR bars + whiskers + canary + sample pair
        bars5.forEach(([b, r]) => {
          const h = (r.rate / rateMax) * (baseY - topY) * s.bars5;
          b.setAttribute("height", Math.max(0, h).toFixed(1));
          b.setAttribute("y", (baseY - Math.max(0, h)).toFixed(1));
        });
        wh5.forEach(([ln, r, wy, wy0]) => A(ln, { y1: (baseY - (baseY - wy) * s.bars5).toFixed(1), y2: (baseY - (baseY - wy0) * s.bars5).toFixed(1), opacity: s.bars5 }));
        paint(R.first_sample, 672, 378, 96, s.p5);
        paint(K.target, 792, 378, 96, s.p5);
        g5can.textContent = D.canary.slice(0, Math.round(D.canary.length * s.canary));
        // P6: utility bars + sampler bars + untriggered sample
        ubars.forEach(([b, v]) => b.setAttribute("width", (300 * v * s.ubar).toFixed(1)));
        paint(ancRow.sample, 72, 386, 88, s.p6);
        sbars.forEach(([b, srow]) => b.setAttribute("width", (190 * srow.rate * s.sbar).toFixed(1)));
        // P7: gate + bars
        gate.setAttribute("height", Math.max(0, 140 * s.clip).toFixed(1));
        A(gateTxt, { opacity: seg(s.clip, .6, 1) });
        bars7.forEach(([b, v]) => b.setAttribute("width", (200 * Math.min(1, v / D.n_trig) * s.bars7).toFixed(1)));
        // P8: remediation bars + audit chips
        bars8.forEach(([b, v]) => b.setAttribute("width", (200 * Math.min(1, v / (REM.n / remRows.length)) * s.bars8).toFixed(1)));
        chips.forEach(c => A(c, { opacity: s.chips }));
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(650, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
