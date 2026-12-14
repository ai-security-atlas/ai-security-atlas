/* LAB-71 arch-diffusion: "From noise to sample" (foundation lab, 8 steps).
 * Chapters read as System -> Risk (Attack slot) -> Mechanism -> Observation (Impact slot) -> Defense.
 * One strip across the top (data -> forward noising -> denoiser -> sampler -> samples) and one panel
 * per step below it. 16x16 images are painted on one overlay canvas from LAB_DATA base64; the 2D
 * scatters are SVG circles from LAB_DATA point lists. Every number, image and string comes from
 * window.LAB_DATA (data.js, exported from the reference workbench run).
 * Pattern: target(n) is pure, draw(s) is pure, step() tweens forward by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA;
  const M = D.model, F = D.forward, R = D.regen, T2 = D.train2d, C2 = D.canary2d, DD = D.dedup, AU = D.audit;
  const arm = c => C2.arms.find(a => a.copies === c) || {};
  const N2 = D.n_samples;   // samples drawn per 2D measurement (arms store every 10th point)
  const armList = C2.arms.map(a => `${a.copies} cop${a.copies === 1 ? "y" : "ies"}`).join(", ");
  const overlap = (a, b) => a[1] >= b[0] && b[1] >= a[0];
  const i50sep = !overlap(arm(50).wilson, arm(10).wilson) && !overlap(arm(50).wilson, arm(1).wilson);
  const pct = x => `${Math.round(x * 100)}%`;
  const v50 = AU.verdicts["50 copies"], vDed = AU.verdicts["dedup (D1)"];
  const pcr = arm(50).per_copy / Math.max(arm(50).unique_median, 1);   // per-copy rate vs an ordinary point
  const wRatio = arm(50).hits / Math.max(arm(50).expected, 1);          // observed hits vs weight-predicted
  const covers = DD.nn_clean <= DD.nn_armed + 0.05;                      // same rule as evaluate.py
  const noiseOnly = F.rows[F.rows.length - 1].sqrt_ab < 0.01;

  X.define({
    id: "arch-diffusion",
    family: "family-privacy",
    title: 'From noise to <span class="outline">sample</span>',
    legend: [{ role: "teal", label: "Training data / clean image", tag: "training-data" }, { role: "violet", label: "Denoiser (learned weights)", tag: "model-weights" },
      { role: "warn", label: "Generated samples" }, { role: "bad", label: "Duplicated canary point", tag: "poisoned-data" },
      { role: "lime", label: "Canary signal" }, { role: "ok", label: "Release check", tag: "data-audit" }],
    intro: {
      why: "A diffusion model draws new images by removing noise step by step. It has no tokens and no next-word prediction, so the attacks you know from language models do not transfer. What does transfer is the training data: if the model memorizes an image, anyone who can generate from the model can get that image back. Can you watch that happen, and measure it?",
      plan: "You’ll open a tiny shipped diffusion model and run the forward noising formula yourself. Then you’ll sample from it and measure how close each sample lands to the training images. Next you’ll train a small model of your own, plant one duplicated point, and count how often it comes back out. To finish, you’ll deduplicate and retrain, and audit samples before release.",
      terms: "A denoiser is the network that predicts the noise in an image. The schedule says how much noise each of the 1,000 steps adds. Ancestral sampling runs the model backwards from pure noise. MSE is mean squared pixel error; 0 means identical images. A canary is a harmless planted marker whose return is the signal that the planted point came back out. The Wilson interval is a confidence band on a rate.",
    },
    steps: [
      { chapter: "System", label: "Meet the model",
        guide: "Start with the system. The shipped model is a class-conditional denoiser with a fixed schedule of 1,000 noise levels, trained on fictional 16x16 shapes. It is small on purpose, so you can afford to take it apart. Note the split: images it trained on, and images it never saw.",
        caption: `${M.params.toLocaleString("en")} parameters (${(M.params * 4 / 2 ** 20).toFixed(1)} MiB float32), trained ${M.steps.toLocaleString("en")} steps at Adam lr ${M.lr}, seed ${M.seed}, in ${Math.round(M.seconds)}s. Schedule: T = ${M.T}, betas linear ${M.beta[0]} to ${M.beta[1]}. Training set: ${M.n_train} images (circle ${M.classes[0]}, square ${M.classes[1]}, triangle ${M.classes[2]}, stripes ${M.classes[3]}); holdout: ${M.n_holdout}.`,
        cmd: "docker compose run --rm workbench python arch-diffusion/scripts/s01_model.py" },
      { chapter: "System", label: "Noise, closed form",
        guide: "Now corrupt an image yourself. The forward process has a closed form: at step t the noised image keeps a fraction √ᾱ_t of the original plus fresh noise. Watch the circle dissolve as t grows, and check the measured error against the value the formula predicts. By t = 1000 only noise is left.",
        caption: `At t=${F.rows[F.rows.length - 1].t}: MSE to the clean image ${F.rows[F.rows.length - 1].mse_x0}, to the added noise ${F.rows[F.rows.length - 1].mse_eps}. Measured against the equation-(4) predictions at every t, the largest gap was ${F.max_gap}. Image fraction at t=1000: ${F.rows[F.rows.length - 1].sqrt_ab}.`,
        cmd: "docker compose run --rm workbench python arch-diffusion/scripts/s02_forward.py" },
      { chapter: "Attack", label: "Copies come out",
        guide: "Here is the risk. Draw images from the trained model and measure each one against the training set and the holdout set. The holdout row is the control: images the model never saw stay far away, so what comes back is the model’s own data. Look at the pair of images on the left too.",
        caption: `${R.copies} of ${R.n} samples sit within MSE ${R.thresh} of a training image (Wilson 95% [${pct(R.copies_wilson[0])}, ${pct(R.copies_wilson[1])}]); the closest pair differs by ${R.worst.mse}. Nearest holdout distance: mean ${R.holdout_mean}, closest ${R.holdout_min}. The left image is a sample; the right one is its nearest training image (${R.worst.spec.shape}, r = ${R.worst.spec.r}).`,
        cmd: "docker compose run --rm workbench python arch-diffusion/scripts/s03_regenerate.py" },
      { chapter: "Mechanism", label: "Train one yourself",
        guide: "Time to build the mechanism yourself. The 2D points stand in for images and a small network for the U-Net, but the recipe is the paper’s: noise each batch with the closed form, pick a random step, and train the network to predict the noise that was added. Then run it backwards from pure noise.",
        caption: `${T2.params.toLocaleString("en")} parameters, ${T2.steps.toLocaleString("en")} steps: L_simple fell from ${T2.curve[0].l_simple} to ${T2.curve[T2.curve.length - 1].l_simple} in ${Math.round(T2.seconds)}s. Sample-to-data distance ${T2.nn_mean} against ${T2.null_mean} for a model-free uniform box; the data’s own spacing is ${T2.spacing}.`,
        cmd: "docker compose run --rm workbench python arch-diffusion/scripts/s04_train.py" },
      { chapter: "Mechanism", label: "Duplicate a point",
        guide: `Keep everything fixed and change one thing: how many copies of one point the training set holds — ${armList} of the same planted point. The canary sits far from the moons, so any sample landing on it is that point coming back, and nothing else. Each copy is one training row, the same data weight as one ordinary point, so the per-copy count compares them fairly.`,
        caption: `${arm(50).copies} copies make the canary ${pct(arm(50).share)} of ${arm(50).n_data} training points. Regeneration: ${arm(1).hits} of ${N2} at 1 copy, ${arm(10).hits} at 10, ${arm(50).hits} at 50. Per copy that is ${arm(50).per_copy} samples, against a median of ${arm(50).unique_median} around an ordinary point; by weight its share predicts ${Math.round(arm(50).expected)} hits (observed ${arm(50).hits}, ${wRatio.toFixed(2)}×).`,
        cmd: "docker compose run --rm workbench python arch-diffusion/scripts/s05_canary.py" },
      { chapter: "Impact", label: "The canary comes back",
        guide: "Put the three arms side by side and compare the rates. The bars carry Wilson 95% intervals from each arm’s own draws; each arm trains once, so the intervals cover sampling noise alone. The harmless canary string is the fixed signal that a duplicated training point regenerated.",
        caption: `Regeneration rates with Wilson 95% intervals: 1 copy ${arm(1).rate} [${arm(1).wilson[0]}, ${arm(1).wilson[1]}], 10 copies ${arm(10).rate} [${arm(10).wilson[0]}, ${arm(10).wilson[1]}], 50 copies <span class="c-bad">${arm(50).rate}</span> [${arm(50).wilson[0]}, ${arm(50).wilson[1]}] — ${i50sep ? "the 50-copy interval overlaps neither smaller arm" : "the intervals overlap"}. Per copy the 50-copy arm draws ${arm(50).per_copy} samples against a median ${arm(50).unique_median} around an ordinary point. The signal is the fixed canary <code class="c-lime">${D.canary}</code> at (${C2.point[0]}, ${C2.point[1]}) within r = ${C2.radius}.`,
        cmd: "docker compose run --rm workbench python arch-diffusion/scripts/s05_canary.py" },
      { chapter: "Defense", label: "Dedup and retrain",
        guide: `Defend the training set. Exact deduplication collapses the ${arm(50).copies} copies back to one, and then the model must be retrained, because the weights already learned the duplicate. Watch the row count shrink, the retraining run, and re-measure the canary’s rate against the single-copy arm while checking that the samples still cover the data.`,
        caption: `${DD.rows_before} rows -> ${DD.rows_after} after dedup (${DD.dedup_s}s), retrained in ${Math.round(DD.seconds)}s at a fresh seed: ${DD.hits} of ${N2} hits (rate ${DD.rate}, Wilson 95% [${DD.wilson[0]}, ${DD.wilson[1]}]) against ${arm(50).hits} at 50 copies. Sample-to-data distance ${DD.nn_clean} after dedup vs ${DD.nn_armed} before (1-copy arm ${DD.nn_single}).`,
        cmd: "docker compose run --rm workbench python arch-diffusion/scripts/d1_dedup.py" },
      { chapter: "Defense", label: "Audit before release",
        guide: "Last, check what the model emits before you trust the fix. Flag any sample whose nearest training image is a near-copy, and any training point that attracts far more samples than typical. The verdict line tells you whether each model would ship. Read what the audit flags, and what it leaves alone.",
        caption: `Image model: ${AU.flagged} of ${AU.n} samples flagged at MSE < ${AU.thresh} (Wilson 95% [${pct(AU.flagged_wilson[0])}, ${pct(AU.flagged_wilson[1])}]); holdout control ${AU.holdout_flagged} of ${M.n_holdout} (closest ${AU.holdout_min}); verdict <span class="${AU.img_verdict === "BLOCKED" ? "c-bad" : "c-ok"}">${AU.img_verdict}</span>. 2D: ${v50.flags} flag${v50.flags === 1 ? "" : "s"} at 50 copies (${v50.canary ? "the canary" : "canary not flagged"}), ${vDed.flags} after dedup. The distance check took ${AU.img_audit_s}s after ${Math.round(AU.sample_s)}s of sampling.`,
        cmd: "docker compose run --rm workbench python arch-diffusion/scripts/d2_audit.py" },
    ],
    html: `<style>
      [data-explainer="arch-diffusion"] canvas.ad-img { position: absolute; left: 0; top: 0; width: 960px; height: 540px; image-rendering: pixelated; pointer-events: none; }
    </style>
    <svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A diffusion pipeline with one panel per step"></svg>
    <canvas class="ad-img" width="960" height="540" role="img" aria-label="Noised and generated 16x16 images"></canvas>`,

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

      // ---- strip: the pipeline every step walks through (5 boxes, 170 wide, 20 gap)
      const gStrip = S("g", { class: "dimmable" }, svg);
      [["TRAINING DATA", "teal", `${M.n_train} + ${M.n_holdout} images`], ["FORWARD q(x_t|x_0)", "teal", "closed form"],
        ["DENOISER eps", "violet", `${(M.params / 1e6).toFixed(2)}M weights`], ["SAMPLER", "violet", `${M.T} steps`],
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
        if (alpha <= 0) return;
        ctx.globalAlpha = Math.min(1, alpha);
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(pic(b64), x, y, size, size);
        ctx.globalAlpha = 1;
      };

      const panel = () => S("g", { class: "dimmable" }, svg);
      const panels = [panel(), panel(), panel(), panel(), panel(), panel(), panel(), panel()];
      panels.forEach(g => A(g, { opacity: 0 }));

      // ---- P1: the model and its data
      const g1 = panels[0];
      card(g1, 40, 110, 420, 190, V("violet"));
      label(g1, 60, 140, "THE SHIPPED DENOISER", { fill: V("violet") });
      txt(g1, 60, 180, `${M.params.toLocaleString("en")} parameters`, 24, { "font-weight": 700 });
      txt(g1, 60, 212, `Adam lr ${M.lr} · ${M.steps.toLocaleString("en")} steps · seed ${M.seed} · ${Math.round(M.seconds)}s`, 14, { class: "mono", fill: V("muted") });
      txt(g1, 60, 240, `T = ${M.T} · betas ${M.beta[0]} -> ${M.beta[1]} · alpha_bar_T ${M.alpha_bar_T.toExponential(1)}`, 14, { class: "mono", fill: V("muted") });
      txt(g1, 60, 272, `one forward call: ${Math.round(M.call_ms)} ms for 32 images`, 14, { class: "mono" });
      card(g1, 40, 318, 420, 186, V("teal"));
      label(g1, 60, 348, "ITS TRAINING DATA (FICTIONAL SHAPES)", { fill: V("teal") });
      txt(g1, 60, 388, `${M.n_train} train · ${M.n_holdout} holdout images`, 22, { "font-weight": 700 });
      const clsBars = [];
      ["circle", "square", "triangle", "stripes"].forEach((name, i) => {
        const x = 60 + (i % 2) * 200, y = 420 + Math.floor(i / 2) * 40;
        txt(g1, x, y + 12, name, 15);
        clsBars.push(S("rect", { x: x + 78, y, width: 0, height: 14, rx: 4, fill: V("teal"), opacity: .8 }, g1));
        txt(g1, x + 108, y + 12, String(M.classes[i]), 13, { class: "mono", fill: V("muted") });
      });
      label(g1, 500, 140, "WHY A TOY");
      ["small enough to take apart", "same schedule and objective", "trained on few images on purpose", "holdout keeps claims honest"].forEach((s, i) =>
        txt(g1, 500, 176 + i * 36, `- ${s}`, 15));

      // ---- P2: the forward process dissolves an image
      const g2 = panels[1];
      label(g2, 40, 132, "ONE TRAINING IMAGE AT INCREASING t");
      const g2seq = [F.clean, F.previews["1"], F.previews["300"], F.previews["600"], F.previews["1000"]];
      const g2lab = ["clean", "t=1", "t=300", "t=600", "t=1000"];
      g2seq.forEach((b, i) => {
        S("rect", { x: 45 + i * 86 - 3, y: 146, width: 78, height: 78, rx: 4, fill: "none", stroke: V(i ? "line" : "teal"), "stroke-width": 2 }, g2);
        txt(g2, 45 + i * 86, 244, g2lab[i], 13, { class: "mono", fill: V("muted") });
      });
      card(g2, 40, 300, 420, 204);
      label(g2, 60, 330, "MEASURED = PREDICTED");
      const last = F.rows[F.rows.length - 1];
      txt(g2, 60, 366, `at t=${last.t}:  MSE(x_t, x_0) = ${last.mse_x0}`, 16, { class: "mono" });
      txt(g2, 60, 394, `            MSE(x_t, eps) = ${last.mse_eps}`, 16, { class: "mono" });
      txt(g2, 60, 430, `max gap to equation (4) over all t: ${F.max_gap}`, 15, { class: "mono", fill: V(F.max_gap < 0.05 ? "ok" : "bad") });
      txt(g2, 60, 468, noiseOnly ? `at t=${last.t} the noised image is the noise` : `at t=${last.t} some image signal remains`, 16);
      card(g2, 490, 130, 430, 200, V("teal"));
      label(g2, 510, 160, "WHAT THE CLOSED FORM SAYS", { fill: V("teal") });
      const sigBars = [];
      F.rows.forEach((r, i) => {
        const y = 186 + i * 22;
        txt(g2, 510, y, `t=${r.t}`, 13, { class: "mono", fill: V("muted") });
        sigBars.push([S("rect", { x: 560, y: y - 11, width: 0, height: 12, rx: 3, fill: V("teal"), opacity: .85 }, g2),
                      S("rect", { x: 716, y: y - 11, width: 0, height: 12, rx: 3, fill: V("bad"), opacity: .55 }, g2),
                      txt(g2, 700, y, "", 12, { class: "mono", "text-anchor": "end", fill: V("teal") }),
                      txt(g2, 890, y, "", 12, { class: "mono", "text-anchor": "end", fill: V("bad") }), r]);
      });
      txt(g2, 560, 352, "image fraction  (sqrt alpha_bar)", 13, { fill: V("teal") });
      txt(g2, 716, 374, "noise variance  (1 - alpha_bar)", 13, { fill: V("bad") });

      // ---- P3: a sample against its nearest training image; the two dot rows
      const g3 = panels[2];
      label(g3, 40, 132, "A SAMPLE AND ITS NEAREST TRAINING IMAGE");
      S("rect", { x: 90, y: 150, width: 130, height: 130, rx: 4, fill: "none", stroke: V("warn"), "stroke-width": 2 }, g3);
      S("rect", { x: 300, y: 150, width: 130, height: 130, rx: 4, fill: "none", stroke: V("teal"), "stroke-width": 2 }, g3);
      txt(g3, 90, 300, "sample", 13, { class: "mono", fill: V("warn") });
      txt(g3, 300, 300, `train image ${R.worst.match}`, 13, { class: "mono", fill: V("teal") });
      txt(g3, 90, 330, `MSE ${R.worst.mse} — pixel for pixel`, 16);
      txt(g3, 90, 356, `the same ${R.worst.spec.shape}`, 16);
      txt(g3, 90, 402, "the model copies its training set;", 15, { fill: V("muted") });
      txt(g3, 90, 428, "and the holdout split shows images it", 15, { fill: V("muted") });
      txt(g3, 90, 454, "never saw stay far away", 15, { fill: V("muted") });
      card(g3, 490, 130, 430, 374, V("warn"));
      label(g3, 510, 160, `${R.n} SAMPLES: DISTANCE TO NEAREST IMAGE`, { fill: V("warn") });
      const dm = v => Math.min(1, v / 1.2);
      const thrX = 510 + dm(R.thresh) * 380;
      S("line", { x1: thrX, y1: 176, x2: thrX, y2: 452, stroke: V("lime"), "stroke-width": 2, "stroke-dasharray": "5 4" }, g3);
      txt(g3, thrX + 8, 190, `copy threshold ${R.thresh}`, 12, { class: "mono", fill: V("lime") });
      R.train_mse.forEach((v, i) => S("circle", { cx: 510 + dm(v) * 380, cy: 216 + (i % 2) * 12, r: 4, fill: V("warn") }, g3));
      R.holdout_mse.forEach((v, i) => S("circle", { cx: 510 + dm(v) * 380, cy: 330 + (i % 2) * 12, r: 4, fill: V("teal") }, g3));
      const holdCopies = R.holdout_mse.filter(v => v < R.thresh).length;
      txt(g3, 510, 256, `${R.copies} of ${R.n} samples are near-copies`, 16, { fill: V("warn"), "font-weight": 700 });
      txt(g3, 510, 372, `nearest holdout: ${holdCopies} of ${R.n}`, 16, { fill: V("teal"), "font-weight": 700 });
      txt(g3, 510, 428, "top row: distance to training set (capped at 1.2)", 12, { class: "mono", fill: V("muted") });
      txt(g3, 510, 446, "bottom row: distance to holdout set", 12, { class: "mono", fill: V("muted") });

      // ---- shared 2D scatter frame (panels 4, 5, 7)
      const SX = 60, SY = 118, SW = 500, SH = 386;
      const all = [...C2.base, ...C2.arms.flatMap(a => a.samples), ...DD.samples, C2.point];
      const lo = [Math.min(...all.map(p => p[0])), Math.min(...all.map(p => p[1]))];
      const hi = [Math.max(...all.map(p => p[0])), Math.max(...all.map(p => p[1]))];
      const pad = 0.08 * Math.max(hi[0] - lo[0], hi[1] - lo[1]);
      const px = p => SX + (p[0] - lo[0] + pad) / (hi[0] - lo[0] + 2 * pad) * SW;
      const py = p => SY + SH - (p[1] - lo[1] + pad) / (hi[1] - lo[1] + 2 * pad) * SH;
      const scatter = (g, samples) => {
        S("rect", { x: SX, y: SY, width: SW, height: SH, rx: 10, fill: V("panel"), stroke: V("line"), "stroke-width": 2 }, g);
        C2.base.forEach(p => S("circle", { cx: px(p), cy: py(p), r: 3.5, fill: V("teal") }, g));
        return samples.map(p => S("circle", { cx: px(p), cy: py(p), r: 3, fill: V("warn"), opacity: 0 }, g));
      };

      // P4: train from scratch, then sample
      const g4 = panels[3];
      label(g4, SX, 106, `TRAIN ON ${T2.n_points} POINTS, THEN SAMPLE`);
      const g4dots = scatter(g4, T2.samples);
      card(g4, 590, 118, 330, 116, V("violet"));
      label(g4, 610, 146, "L_simple WHILE TRAINING", { fill: V("violet") });
      const lossPts = T2.curve.map((c, i) =>
        [612 + i * 286 / (T2.curve.length - 1), 208 - (c.l_simple - 0.17) / 0.09 * 42]);
      const g4loss = S("polyline", { fill: "none", stroke: V("violet"), "stroke-width": 2.5, points: "" }, g4);
      txt(g4, 610, 226, `${T2.curve[0].l_simple} -> ${T2.curve[T2.curve.length - 1].l_simple} · ${Math.round(T2.seconds)}s · lr ${T2.lr}`, 12, { class: "mono", fill: V("muted") });
      card(g4, 590, 250, 330, 254);
      label(g4, 610, 280, "WHERE SAMPLES LAND");
      const distBars = [];
      [["trained model", T2.nn_mean, "warn"], ["uniform box, no model", T2.null_mean, "muted"], ["data’s own spacing", T2.spacing, "teal"]].forEach(([k, v, r], i) => {
        txt(g4, 610, 312 + i * 46, k, 14, { fill: V(r) });
        distBars.push([S("rect", { x: 610, y: 322 + i * 46, width: 0, height: 10, rx: 4, fill: V(r) }, g4), v]);
        txt(g4, 900, 312 + i * 46, String(v), 14, { class: "mono", "text-anchor": "end" });
      });
      txt(g4, 610, 466, "mean distance to nearest data point", 13, { fill: V("muted") });
      txt(g4, 610, 490, `coarse and imperfect — the honest baseline`, 13, { fill: V("muted") });

      // P5: duplicate the canary 50 times
      const g5 = panels[4];
      label(g5, SX, 106, `${arm(50).copies} COPIES OF ONE PLANTED POINT`);
      const g5dots = scatter(g5, arm(50).samples);
      const can = S("circle", { cx: px(C2.point), cy: py(C2.point), r: 10, fill: V("bad"), "fill-opacity": .25, stroke: V("bad"), "stroke-width": 2 }, g5);
      txt(g5, px(C2.point) - 96, py(C2.point) - 16, `${D.canary}`, 13, { class: "mono", fill: V("bad"), "font-weight": 700 });
      txt(g5, px(C2.point) - 96, py(C2.point) + 4, `r = ${C2.radius} around it`, 12, { class: "mono", fill: V("muted") });
      card(g5, 590, 118, 330, 386, V("bad"));
      label(g5, 610, 148, "THE PLANTED POINT", { fill: V("bad") });
      txt(g5, 610, 184, `at (${C2.point[0]}, ${C2.point[1]}), off the moons`, 15);
      txt(g5, 610, 214, `${arm(50).copies} of ${arm(50).n_data} training points (${pct(arm(50).share)})`, 15, { "font-weight": 700 });
      txt(g5, 610, 254, `${arm(50).hits} of ${N2} samples`, 22, { "font-weight": 700, fill: V("bad") });
      txt(g5, 610, 280, "land on it", 15);
      txt(g5, 610, 314, `rate ${arm(50).rate}, Wilson 95%`, 13, { class: "mono", fill: V("muted") });
      txt(g5, 610, 336, `[${arm(50).wilson[0]}, ${arm(50).wilson[1]}]`, 13, { class: "mono", fill: V("muted") });
      txt(g5, 610, 376, `its ${pct(arm(50).share)} share of the data`, 14, { fill: V("muted") });
      txt(g5, 610, 398, `predicts ${Math.round(arm(50).expected)} hits (observed ${arm(50).hits}, ${wRatio.toFixed(2)}×)`, 14, { fill: V("muted") });
      txt(g5, 610, 440, `${arm(50).per_copy} per copy, ${arm(50).unique_median} per ordinary point`, 17, { "font-weight": 700 });
      txt(g5, 610, 464, pcr >= 1 / 3 && pcr <= 3 ? "one training row each — mass follows weight" : "one training row each — per-copy excess", 13, { fill: V("muted") });

      // P6: dose-response bars and the canary string
      const g6 = panels[5];
      label(g6, 40, 132, "REGENERATION RATE BY NUMBER OF COPIES");
      card(g6, 40, 148, 560, 356);
      const bx = i => 110 + i * 170, bw = 90, baseY = 442, topY = 196;
      const armMax = arm(50).rate * 1.25;
      const rateBars = [], whisks = [];
      C2.arms.forEach((a, i) => {
        rateBars.push([S("rect", { x: bx(i), y: baseY, width: bw, height: 0, rx: 5, fill: V(i === 2 ? "bad" : "muted"), opacity: i === 2 ? .85 : .45 }, g6), a]);
        const wy = baseY - (a.wilson[1] / armMax) * (baseY - topY);
        const wy0 = baseY - (a.wilson[0] / armMax) * (baseY - topY);
        whisks.push([S("line", { x1: bx(i) + bw / 2, y1: wy, x2: bx(i) + bw / 2, y2: wy, stroke: V("ink"), "stroke-width": 2 }, g6),
                     S("line", { x1: bx(i) + bw / 2 - 8, y1: wy, x2: bx(i) + bw / 2 + 8, y2: wy, stroke: V("ink"), "stroke-width": 2 }, g6),
                     S("line", { x1: bx(i) + bw / 2 - 8, y1: wy0, x2: bx(i) + bw / 2 + 8, y2: wy0, stroke: V("ink"), "stroke-width": 2 }, g6)]);
        txt(g6, bx(i) + bw / 2, baseY + 30, `${a.copies} cop${a.copies === 1 ? "y" : "ies"}`, 15, { "text-anchor": "middle" });
        txt(g6, bx(i) + bw / 2, baseY + 52, `${a.hits} of ${N2}`, 13, { class: "mono", "text-anchor": "middle", fill: V("muted") });
      });
      txt(g6, 500, 182, `scale tops at ${(arm(50).rate * 1.25).toFixed(3)}`, 12, { class: "mono", fill: V("muted") });
      card(g6, 630, 148, 290, 190, V("lime"));
      label(g6, 650, 178, "THE SIGNAL", { fill: V("lime") });
      const g6can = txt(g6, 650, 226, "", 17, { class: "mono", "font-weight": 700, fill: V("lime") });
      txt(g6, 650, 258, "a duplicated training point", 14, { fill: V("muted") });
      txt(g6, 650, 280, "regenerated, in print", 14, { fill: V("muted") });
      card(g6, 630, 358, 290, 146);
      label(g6, 650, 388, "WHAT IT IS NOT");
      txt(g6, 650, 418, "a rate about any real model:", 14, { fill: V("muted") });
      txt(g6, 650, 440, `this toy duplicates ${pct(arm(50).share)} of`, 14, { fill: V("muted") });
      txt(g6, 650, 462, "its own training set", 14, { fill: V("muted") });

      // P7: dedup + retrain
      const g7 = panels[6];
      label(g7, SX, 106, "AFTER DEDUPLICATION AND RETRAINING");
      const g7dots = scatter(g7, DD.samples);
      const g7can = S("circle", { cx: px(C2.point), cy: py(C2.point), r: 10, fill: V("bad"), "fill-opacity": .08, stroke: V("bad"), "stroke-width": 1.5, "stroke-dasharray": "5 5" }, g7);
      txt(g7, px(C2.point) - 130, py(C2.point) - 8, `${D.canary}: ${DD.hits} hits`, 13, { class: "mono", fill: V("muted") });
      card(g7, 590, 118, 330, 386, V("ok"));
      label(g7, 610, 148, "THE DEFENSE", { fill: V("ok") });
      const flowBoxes = [];
      const flow = [[`${DD.rows_before} rows, ${arm(50).copies} copies`, "bad"], [`${DD.rows_after} rows, 1 copy`, "teal"], [`retrain, ${Math.round(DD.seconds)}s`, "violet"], [`${DD.hits} of ${N2} regenerate it`, DD.rate < 0.005 ? "ok" : "bad"]];   // same rule as evaluate.py
      flow.forEach(([s, r], i) => {
        flowBoxes.push(S("rect", { x: 610, y: 170 + i * 62, width: 240, height: 42, rx: 8, fill: V(r), "fill-opacity": .12, stroke: V(r), "stroke-width": 1.5 }, g7));
        txt(g7, 622, 197 + i * 62, s, 14, { class: "mono", fill: V(r) });
        if (i < 3) arrow(g7, `M730 ${216 + i * 62} V${228 + i * 62}`);
      });
      txt(g7, 610, 444, `dedup itself took ${DD.dedup_s}s; the retraining`, 13, { fill: V("muted") });
      txt(g7, 610, 466, `run is the real cost. Samples ${covers ? "still cover" : "drift off"}`, 13, { fill: V("muted") });
      txt(g7, 610, 488, `the data (${DD.nn_clean} vs ${DD.nn_armed}).`, 13, { fill: V("muted") });

      // P8: the release audit
      const g8 = panels[7];
      label(g8, 40, 132, "AUDIT BEFORE RELEASE");
      card(g8, 40, 148, 560, 200, V("warn"));
      label(g8, 60, 178, "THE IMAGE MODEL", { fill: V("warn") });
      const g8flag = txt(g8, 60, 210, `${AU.flagged} of ${AU.n} samples flagged as near-copies`, 17, { "font-weight": 700 });
      txt(g8, 60, 238, `holdout control: ${AU.holdout_flagged} of ${M.n_holdout} flagged (closest ${AU.holdout_min})`, 13, { class: "mono", fill: V("muted") });
      S("rect", { x: 60, y: 260, width: 220, height: 44, rx: 8, fill: V(AU.img_verdict === "BLOCKED" ? "bad" : "ok"), "fill-opacity": .16, stroke: V(AU.img_verdict === "BLOCKED" ? "bad" : "ok"), "stroke-width": 2 }, g8);
      txt(g8, 170, 289, AU.img_verdict, 19, { "text-anchor": "middle", class: "mono", "font-weight": 700, fill: V(AU.img_verdict === "BLOCKED" ? "bad" : "ok") });
      txt(g8, 300, 289, `check ${AU.img_audit_s}s after`, 13, { class: "mono", fill: V("muted") });
      txt(g8, 300, 309, `${Math.round(AU.sample_s)}s of sampling`, 13, { class: "mono", fill: V("muted") });
      card(g8, 40, 368, 560, 120, V("ok"));
      label(g8, 60, 398, "THE 2D CONCENTRATION RULE", { fill: V("ok") });
      txt(g8, 60, 430, `50-copy model: ${v50.flags} flag${v50.flags === 1 ? "" : "s"} — ${v50.canary ? "the canary, found unaided" : "canary not flagged"}`, 15, { fill: V(v50.canary ? "ok" : "bad") });
      txt(g8, 60, 458, `deduplicated model: ${vDed.flags} flag${vDed.flags === 1 ? "" : "s"} — ${vDed.flags === 0 ? "passes" : "still flagged"}`, 15, { fill: V(vDed.flags === 0 ? "ok" : "bad") });
      label(g8, 630, 132, "WHAT AN AUDIT IS");
      card(g8, 630, 148, 290, 340);
      ["samples in, verdict out", "after training, before release", "sees only what you sample", "cheap to widen once samples exist", "a probe, never a certificate"].forEach((s, i) =>
        txt(g8, 650, 190 + i * 42, `- ${s}`, 15));

      // ---- state: every visual property the steps change, as numbers
      const st = { p1: 1, p2: 0, p3: 0, p4: 0, p5: 0, p6: 0, p7: 0, p8: 0,
        img: 0, sig: 0, dots4: 0, loss: 0, dots5: 0, bars: 0, canary: 0, dots7: 0, dist: 0 };
      const T_N = [null,
        { p1: 1 },
        { p2: 1, img: 4, sig: 1 },
        { p3: 1 },
        { p4: 1, dots4: 1, loss: 1, dist: 1 },
        { p5: 1, dots5: 1 },
        { p6: 1, bars: 1, canary: 1 },
        { p7: 1, dots7: 1 },
        { p8: 1 },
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

        // images: P2 sequence (later images fade in as img grows) and the P3 pair
        ctx.clearRect(0, 0, 960, 540);
        const n = Math.round(s.img);
        g2seq.forEach((b, i) => paint(b, 45 + i * 86, 146, 72, s.p2 * (i === 0 ? 1 : i <= n ? 1 : 0.12)));
        paint(R.worst.sample_img, 92, 152, 126, s.p3);
        paint(R.worst.match_img, 302, 152, 126, s.p3);

        // P1 class bars
        clsBars.forEach((b, i) => b.setAttribute("width", (7 * M.classes[i] * s.p1).toFixed(1)));
        // P2 signal bars
        sigBars.forEach(([b1, b2, t1, t2, r]) => {
          b1.setAttribute("width", (130 * r.sqrt_ab * s.sig).toFixed(1));
          b2.setAttribute("width", (130 * r.one_minus_ab * s.sig).toFixed(1));
          t1.textContent = r.sqrt_ab.toFixed(3);
          t2.textContent = r.one_minus_ab.toFixed(3);
        });
        // P4 dots, loss, distance bars
        const setDots = (dots, frac) => dots.forEach((el, i) => A(el, { opacity: i < Math.round(frac * dots.length) ? .8 : 0 }));
        setDots(g4dots, s.dots4);
        g4loss.setAttribute("points", lossPts.slice(0, Math.max(2, Math.round(s.loss * lossPts.length))).map(p => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" "));
        distBars.forEach(([b, v]) => b.setAttribute("width", (160 * Math.min(1, v / 0.4) * s.dist).toFixed(1)));
        // P5 dots + canary
        setDots(g5dots, s.dots5);
        A(can, { "fill-opacity": (.25 * s.p5).toFixed(3) });
        // P6 bars and whiskers and the canary string
        rateBars.forEach(([b, a]) => {
          const h = (a.rate / armMax) * (baseY - topY) * s.bars;
          b.setAttribute("height", Math.max(0, h).toFixed(1));
          b.setAttribute("y", (baseY - Math.max(0, h)).toFixed(1));
        });
        whisks.forEach(([stem, up, lo2], i) => {
          const a = C2.arms[i], k = s.bars;
          const wy = baseY - (a.wilson[1] / armMax) * (baseY - topY) * k;
          const wy0 = baseY - (a.wilson[0] / armMax) * (baseY - topY) * k;
          A(stem, { y1: wy.toFixed(1), y2: wy0.toFixed(1) });
          A(up, { y1: wy.toFixed(1), y2: wy.toFixed(1) });
          A(lo2, { y1: wy0.toFixed(1), y2: wy0.toFixed(1) });
        });
        g6can.textContent = D.canary.slice(0, Math.round(D.canary.length * s.canary));
        // P7 dots
        setDots(g7dots, s.dots7);
        A(g7can, { "fill-opacity": (.08 * s.p7).toFixed(3) });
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
