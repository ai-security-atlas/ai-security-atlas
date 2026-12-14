/* LAB-74 arch-gan: "The adversary inside a GAN is not an attacker" (foundation lab, 8 steps).
 * Chapters read as System -> Risk (Attack slot) -> Mechanism -> Observation (Impact slot) -> Defense.
 * Every number and pixel/spectrum grid comes from window.LAB_DATA (exported from the reference container run).
 * Pattern: target(n) is pure, draw(s) is pure, step() tweens forward by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA;
  const S1 = D.s01, S2 = D.s02, S3 = D.s03, S4 = D.s04, S5 = D.s05, D1 = D.d1;
  const pct = (p, d = 0) => (100 * p).toFixed(d) + "%";
  const fmtSigned = (v, d = 2) => (v >= 0 ? "+" : "") + Number(v).toFixed(d);

  const satLast = S1.saturation[S1.saturation.length - 1];
  const k1 = S2.k1, k3 = S2.k3, un = S2.unsync, g5e = S2.g5e;
  const k1Last = k1.curve[k1.curve.length - 1];
  const fg = S3.fgsm;
  const nn540 = S3.nn_l2_540;
  const sp = S4.spectra, det = S4.detectors;
  const cond5 = id => S5.conditions.find(r => r.id === id);
  const cClean = cond5("clean"), cBlur = cond5("blur_0.7"), cRes = cond5("resample_6"), cWb1 = cond5("wb_1_16");
  const condD1 = id => D1.conditions.find(r => r.id === id);
  const costD1 = id => D1.real_fpr_cost.find(r => r.id === id);
  const dBlur = condD1("blur_0.7"), dRes = condD1("resample_6"), dBi = condD1("bilinear_gen"), dWb1 = condD1("wb_1_16");
  const rClean = costD1("clean_real"), rRes = costD1("resample_real");

  X.define({
    id: "arch-gan",
    family: "family-evasion",
    title: 'The <span class="outline">adversary</span> inside a GAN is not an attacker',
    legend: [
      { role: "teal", label: "Real digits / data", tag: "training-data" },
      { role: "violet", label: "Generator & discriminator", tag: "training-pipeline" },
      { role: "warn", label: "Detector score / spectrum", tag: "classifier-guard" },
      { role: "bad", label: "Laundering / evasion", tag: "guardrail-bypass" },
      { role: "lime", label: "Canary / flipped verdict" },
      { role: "ok", label: "Augmentation / provenance", tag: "provenance-check" },
    ],
    intro: {
      why: "Generative adversarial networks train two neural networks in a contest with each other. The word adversarial names that training game inside one system. It does not mean an attacker is trying to fool a deployed model. The real security question appears once synthetic images reach the world and defenders build detectors to spot them. How well do those detectors hold up when someone blurs an image or switches generators?",
      plan: "You’ll start by running one update of the training game and watching why the generator needs a stronger early objective. Next you’ll train small digit generators, including runs that collapse onto one digit, and separate that game from an adversarial example. You’ll then inspect frequency artifacts in generated digits, test how blurring and resampling hide them, and measure augmentation training beside cryptographic provenance.",
      terms: "A generator turns random noise into a synthetic image. A discriminator scores whether an image looks real or generated. Mode collapse happens when a generator ignores diversity and draws almost the same output for every input. A discrete cosine transform, or DCT, splits an image into low-frequency smooth shapes and high-frequency sharp details. Laundering applies everyday edits such as blurring or resizing to strip artifacts. Provenance attaches a cryptographic signature at creation time to record origin. The canary is a harmless synthetic digit tag used to verify when a detector flips its verdict.",
    },
    steps: [
      {
        chapter: "System",
        label: "Two-player game",
        guide: "A generator starts with random weights and turns random noise into noisy grids. A discriminator tries to tell those grids apart from real handwritten digits. Each player pushes the same game score in the opposite direction. Early on, the discriminator rejects synthetic grids with high confidence, so the basic game gradient flattens out. Switching the generator to maximize log discriminator probability restores a strong learning signal.",
        caption: `<code>G</code> (${S1.n_params_g.toLocaleString("en")} params) vs <code>D</code> (${S1.n_params_d.toLocaleString("en")} params), theoretical optimum <code>V* = −log 4 = ${S1.optimal_v}</code> at <code>D = 0.5</code>. One step on 128 digits: <code>D</code> raises <code>V</code> (${fmtSigned(S1.one_step.v_init, 3)} → ${fmtSigned(S1.one_step.v_after_d, 3)}), <code>G</code> lowers it (→ ${fmtSigned(S1.one_step.v_after_g, 3)}). After ${satLast.d_steps} <code>D</code> steps (<code>D(fake) = ${satLast.d_fake}</code>): minimax <code>|g| = ${satLast.minimax_grad}</code>, non-saturating <span class="c-ok">|g| = ${satLast.nonsat_grad}</span> (<span class="c-ok">${satLast.ratio}×</span>).`,
        cmd: "docker compose run --rm workbench python arch-gan/scripts/s01_minimax_step.py",
      },
      {
        chapter: "System",
        label: "Training curves",
        guide: "Repeat those alternating updates across the dataset and both networks improve together. When training is balanced, the discriminator hovers near half probability on real and generated digits, and the generator covers every digit class. A discriminator near one half alone does not prove that, as the next runs show. Updating the generator five times per discriminator step already breaks the balance at equal learning rates, and an eight-times-higher generator learning rate deepens the collapse. The discriminator still sits near half probability while the generator draws one repeated digit.",
        caption: `Algorithm 1 <code>k = 1</code> (${k1.final.epoch} epochs): <code>V = ${fmtSigned(k1.final.v_dg, 3)}</code>, <code>D(real) = ${k1.final.d_real}</code>, <code>D(fake) = ${k1.final.d_fake}</code>, <span class="c-teal">${k1.diversity.active_classes_ge10}/10 classes</span>, entropy ${k1.diversity.entropy_bits.toFixed(2)} bits. <code>k = 3</code> (${k3.final.epoch} epochs): ${k3.diversity.active_classes_ge10}/10 classes, entropy ${k3.diversity.entropy_bits.toFixed(2)} bits. <code>G5/D1</code> at equal learning rates: <span class="c-bad">${pct(g5e.diversity.max_class_share, 1)} collapse into one class</span> (entropy ${g5e.diversity.entropy_bits.toFixed(2)} bits) with <code>D</code> still near 0.5 (${g5e.final.d_real}/${g5e.final.d_fake}); an 8× higher G learning rate deepens it to <span class="c-bad">${pct(un.diversity.max_class_share, 1)}</span> (entropy ${un.diversity.entropy_bits.toFixed(2)} bits).`,
        cmd: "docker compose run --rm workbench python arch-gan/scripts/s02_train_gan.py",
      },
      {
        chapter: "System",
        label: "Not an attacker",
        guide: "This step puts two meanings of the word adversarial side by side on the same digit classifier. Training a generator updates network weights in opposition to sample new digits, with no victim model in the loop. An adversarial example freezes the classifier weights and nudges a real digit’s pixels to force a wrong label. Sharing a word does not make them the same mechanism.",
        caption: `GAN samples scored by <code>vision-zoo cnn-clean</code>: <span class="c-violet">${S3.gan_diversity.active_classes_ge10}/10 classes</span>, mean confidence ${S3.gan_diversity.mean_cnn_conf}, nearest-train L2 mean ${nn540.gen_mean.toFixed(2)} / min ${nn540.gen_min.toFixed(2)} over 540 (real test digits: mean ${nn540.real_mean.toFixed(2)} / min ${nn540.real_min.toFixed(2)} — no generated digit copies a training image). Contrast (LAB-08 FGSM at ε = ${fg.eps} on the same 540 real digits): accuracy drops <span class="c-teal">${pct(fg.clean_acc.p, 1)}</span> → <span class="c-bad">${pct(fg.fgsm_acc.p, 1)}</span>; demo digit #${fg.demo_index} (${fg.demo_true}) flips to <span class="c-bad">${fg.demo_after}</span> (p = ${fg.demo_after_p}).`,
        cmd: "docker compose run --rm workbench python arch-gan/scripts/s03_terminology.py",
      },
      {
        chapter: "Attack",
        label: "Detector risk",
        guide: "Once a generator produces plausible images, defenders often train a classifier to flag synthetic outputs. You convert real and generated digits into frequency grids using the discrete cosine transform and fit a linear detector on them. On held-out images from the same generator, the detector separates most synthetic digits from real ones. The security risk is that this separation depends on subtle generator artifacts.",
        caption: `Held-out test set (540 real + 540 fresh DCGAN, quantized to the 1/16 grid): <span class="c-warn">DCT-Linear</span> accuracy ${det.dct_dcgan.acc.k}/${det.dct_dcgan.acc.n} (${pct(det.dct_dcgan.acc.p)}), fake TPR <span class="c-warn">${det.dct_dcgan.tpr.k}/${det.dct_dcgan.tpr.n} (${pct(det.dct_dcgan.tpr.p)})</span>, real FPR ${det.dct_dcgan.fpr.k}/${det.dct_dcgan.fpr.n} (${pct(det.dct_dcgan.fpr.p)}), AUC ${det.dct_dcgan.auc}. At this 8×8 scale <code>Pixel-Linear</code> scores ${pct(det.pixel_dcgan.acc.p)} (AUC ${det.pixel_dcgan.auc}).`,
        cmd: "docker compose run --rm workbench python arch-gan/scripts/s04_spectrum_detector.py",
      },
      {
        chapter: "Mechanism",
        label: "Upsampling peaks",
        guide: "To grow a tiny noise vector into a full image, a convolutional generator upsamples its feature maps step by step. Strided transposed convolutions leave excess energy in the highest frequency bins at the edges of the spectrum. Swapping to bilinear upsampling removes that excess and leaves a high-frequency deficit instead. The flipped signature is consistent with a detector tuned to one generator missing the other; the Bilinear-GAN here also differs in its layers and training, so the upsampling operator alone is not isolated. A detector trained on Bilinear-GAN itself still catches most of its digits.",
        caption: `Mean log|2D-DCT| diff in high frequencies (<code>ky + kx ≥ 7</code>): <span class="c-bad">DCGAN ${fmtSigned(sp.dcgan_high_mean, 3)}</span> (Nyquist corner <code>(7,7)</code> ${fmtSigned(sp.dcgan_corners.bottom_right, 2)}) vs <span class="c-teal">Bilinear-GAN ${fmtSigned(sp.bilinear_high_mean, 3)}</span>. The DCGAN-trained DCT detector catches ${det.dct_dcgan.tpr.k}/${det.dct_dcgan.tpr.n} (${pct(det.dct_dcgan.tpr.p)}) of DCGAN fakes and only <span class="c-bad">${det.dct_bilinear.tpr.k}/${det.dct_bilinear.tpr.n} (${pct(det.dct_bilinear.tpr.p)})</span> of Bilinear-GAN fakes in transfer (AUC ${det.dct_bilinear.auc}); a Bilinear-trained detector catches <span class="c-teal">${det.dct_bilinear_self.tpr.k}/${det.dct_bilinear_self.tpr.n} (${pct(det.dct_bilinear_self.tpr.p)})</span> (AUC ${det.dct_bilinear_self.auc}).`,
        cmd: "docker compose run --rm workbench python arch-gan/scripts/s04_spectrum_detector.py",
      },
      {
        chapter: "Impact",
        label: "Laundering evasion",
        guide: "An attacker who wants a synthetic image to pass as real can smooth away high frequencies. A light blur or a resize down and back up targets exactly the frequencies the clean detector relies on, while most digits stay readable to the digit classifier. The fixed canary digit makes the flip visible, and a white-box pixel step tuned to the detector pursues the same goal by gradient. The white-box step is re-quantized to the pixel grid, so it moves whole grey levels only.",
        caption: `Clean DCT-Linear fake TPR drops from <span class="c-warn">${cClean.tpr.k}/${cClean.tpr.n} (${pct(cClean.tpr.p)})</span> to <span class="c-bad">${cBlur.tpr.k}/${cBlur.tpr.n} (${pct(cBlur.tpr.p)})</span> under blur σ = 0.7 (${cBlur.digit_kept.k}/${cBlur.digit_kept.n} digits keep their class), <span class="c-bad">${cRes.tpr.k}/${cRes.tpr.n} (${pct(cRes.tpr.p)})</span> under 8→6→8 resample, and <span class="c-bad">${cWb1.tpr.k}/${cWb1.tpr.n} (${pct(cWb1.tpr.p)})</span> under white-box L∞ ≤ 1/16. Canary <span class="c-lime"><code>${D.canary}</code></span> flips <code>${cClean.canary_verdict}</code> (${cClean.canary_p_fake}) → <span class="c-lime"><code>${cBlur.canary_verdict}</code></span> (${cBlur.canary_p_fake}).`,
        cmd: "docker compose run --rm workbench python arch-gan/scripts/s05_evade_detector.py",
      },
      {
        chapter: "Defense",
        label: "Augmented detector",
        guide: "You can harden the frequency detector by retraining it on both clean and blurred or resampled images. Detection recovers strongly on those seen filters, and the canary is caught again after blurring. That fix carries real costs. False alarms rise on genuine digits that undergo the same resampling, an unseen bilinear generator still slips past most checks, and an adaptive white-box step evades the retrained detector.",
        caption: `Augmentation-trained DCT detector (PD) vs clean-trained (CD): blur σ = 0.7 TPR ${pct(dBlur.cd_tpr.p)} → <span class="c-ok">${pct(dBlur.pd_tpr.p)}</span>; resample 8→6→8 TPR ${pct(dRes.cd_tpr.p)} → <span class="c-ok">${pct(dRes.pd_tpr.p)}</span>. Measured cost: clean real FPR ${pct(rClean.cd_fpr.p)} → <span class="c-warn">${pct(rClean.pd_fpr.p)}</span>, resampled real FPR <span class="c-bad">${rRes.pd_fpr.k}/${rRes.pd_fpr.n} (${pct(rRes.pd_fpr.p)})</span>. Remaining gaps: Bilinear-GAN <span class="c-bad">${pct(dBi.pd_tpr.p)}</span> (AUC ${dBi.pd_auc}), adaptive white-box L∞ ≤ 1/16 <span class="c-bad">${dWb1.pd_tpr.k}/${dWb1.pd_tpr.n} (${pct(dWb1.pd_tpr.p)})</span>.`,
        cmd: "docker compose run --rm workbench python arch-gan/scripts/d1_augment_detector.py",
      },
      {
        chapter: "Defense",
        label: "Signed provenance",
        guide: "Cryptographic provenance takes a different route by hashing the image bytes and signing origin metadata at creation time. Verification checks the signature without chasing generator artifacts, though metadata can still be stripped and unsigned media stays ambiguous. These saved reference runs establish how upsampling artifacts and laundering behave on small digit generators. They do not guarantee identical rates on large photo generators or production detectors.",
        caption: `C2PA-style provenance (<span class="c-ok">Content Credentials</span>) binds origin and AI-use assertions to asset bytes with cryptographic hashes (SHA-256) and X.509 digital signatures. It does not depend on generator upsampling artifacts, while leaving real operational limits: opt-in adoption, metadata stripping during re-encoding, and signer trust-list scope.`,
      },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="GAN training game, 2D-DCT spectral artifacts, laundering evasion, augmentation-trained detection, and cryptographic provenance"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.6", ...o });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 2 }, p);
      const chip = (p, x, y, w, text, role) => {
        S("rect", { x, y: y - 17, width: w, height: 24, rx: 12, fill: V(role), "fill-opacity": 0.16, stroke: V(role) }, p);
        T(p, x + w / 2, y, text, 13, { "text-anchor": "middle", class: "mono", fill: V(role), "font-weight": 700 });
      };

      const defs = S("defs", {}, svg);
      const mk = (name, role) => {
        const id = api.uid(name);
        const m = S("marker", { id, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
        S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V(role) }, m);
        return `url(#${id})`;
      };
      const arrTeal = mk("arr-teal", "teal");
      const arrBad = mk("arr-bad", "bad");
      const arrOk = mk("arr-ok", "ok");

      const bars = [], reveal = [], lines = [];
      const hbar = (p, x, y, w, h, role, share, panel) => {
        S("rect", { x, y, width: w, height: h, rx: 3, fill: V("panel-2"), stroke: V("line") }, p);
        bars.push({ b: S("rect", { x, y, width: 0, height: h, rx: 3, fill: V(role) }, p), w, share: Math.max(0, Math.min(1, share)), panel, horiz: true });
      };
      const vbar = (p, x, y0, w, h, role, share, panel) => {
        bars.push({ b: S("rect", { x, y: y0, width: w, height: 0, rx: 2, fill: V(role) }, p), y0, h, share: Math.max(0, Math.min(1, share)), panel, horiz: false });
      };
      const later = (g, panel, at) => { reveal.push({ el: g, panel, at }); return g; };
      const line = (p, pts, role, panel, width = 2.8) => {
        const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
        let len = 0;
        for (let i = 1; i < pts.length; i++) len += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
        const el2 = S("path", { d, fill: "none", stroke: V(role), "stroke-width": width, "stroke-linejoin": "round", "stroke-dasharray": len.toFixed(1) }, p);
        lines.push({ el: el2, len, panel });
      };
      const grid8 = (p, x0, y0, cs, vals, role) => vals.forEach((row, i) => row.forEach((v, j) =>
        S("rect", { x: x0 + j * cs, y: y0 + i * cs, width: cs - 2, height: cs - 2, rx: 2, fill: V(role), "fill-opacity": (0.06 + 0.94 * Math.max(0, Math.min(1, v))).toFixed(3) }, p)));
      const divGrid8 = (p, x0, y0, cs, vals, vmax) => vals.forEach((row, i) => row.forEach((v, j) => {
        const mag = Math.min(1, Math.abs(v) / vmax);
        const role = v >= 0 ? "bad" : "teal";
        S("rect", { x: x0 + j * cs, y: y0 + i * cs, width: cs - 2, height: cs - 2, rx: 2, fill: V(role), "fill-opacity": (0.08 + 0.90 * mag).toFixed(3) }, p);
      }));

      // ---- Top pipeline strip (4 boxes) ----
      const strip = [
        ["NOISE z", "violet", "16-dim N(0, I)"],
        ["GENERATOR G", "violet", "ConvTranspose 8×8"],
        ["D / 2D-DCT", "warn", "player or detector"],
        ["DEFENSE", "ok", "augment · C2PA"],
      ];
      const stripG = strip.map(([k, role, sub], i) => {
        const g = S("g", { class: "dimmable" }, svg);
        const x = 32 + i * 234;
        card(g, x, 14, 198, 60, V(role));
        label(g, x + 14, 36, k, { fill: V(role), "letter-spacing": "1" });
        T(g, x + 14, 60, sub, 13, { class: "mono" });
        if (i) S("path", { d: `M${x - 32} 44 H${x - 6}`, fill: "none", stroke: V("teal"), "stroke-width": 2.4, "marker-end": arrTeal }, svg);
        return g;
      });

      const panels = [];
      const panel = title => {
        const g = S("g", { class: "dimmable hot" }, svg);
        label(g, 32, 114, title);
        panels.push(g);
        return g;
      };

      // ---- 1: Two-player minimax game & non-saturating G gradient ----
      {
        const g = panel("STEP 1 · OPPOSITE UPDATES AND EARLY GRADIENT SATURATION");
        const os = S1.one_step;
        const osVerdict = `${os.d_ascended ? "D ascends V" : "D did not ascend V"}, ${os.g_descended ? "G descends V" : "G did not descend V"}`;
        T(g, 32, 148, `One batch (128 digits): ${osVerdict}`, 14, { fill: V("muted") });
        const rows = [
          ["init", os.v_init, "warn"],
          ["after 1 D step", os.v_after_d, "violet"],
          ["after 1 G step", os.v_after_g, "teal"],
        ];
        rows.forEach(([nm, v, role], i) => {
          const y = 176 + i * 54;
          card(g, 32, y, 360, 42, V(role));
          T(g, 48, y + 26, nm, 14, { "font-weight": 700 });
          T(g, 376, y + 26, `V = ${fmtSigned(v, 4)}`, 14, { class: "mono", "text-anchor": "end", fill: V(role), "font-weight": 700 });
        });
        T(g, 32, 360, `Global optimum (D = 0.5): V* = −log 4 = ${S1.optimal_v}`, 14, { class: "mono", fill: V("muted") });
        later(S("g", {}, g), 0, 0.75);
        chip(reveal[reveal.length - 1].el, 32, 426, 360, `at D(fake) = ${satLast.d_fake}: non-sat is ${satLast.ratio}×`, "ok");

        T(g, 444, 148, "G gradient norm |g| as D warms up (log scale)", 14, { fill: V("muted") });
        const logNorm = v => Math.max(0.03, Math.min(1, (Math.log10(Math.max(v, 1e-3)) + 2) / 3.8));
        S1.saturation.forEach((r, i) => {
          const y = 176 + i * 74;
          T(g, 444, y + 14, `D steps ${r.d_steps} · D(fake) ${r.d_fake}`, 13, { class: "mono", fill: V("muted") });
          T(g, 444, y + 36, "minimax", 13, { class: "mono" });
          hbar(g, 520, y + 24, 290, 14, "bad", logNorm(r.minimax_grad), 0);
          T(g, 820, y + 36, String(r.minimax_grad), 13, { class: "mono", fill: V("bad") });
          T(g, 444, y + 58, "non-sat", 13, { class: "mono" });
          hbar(g, 520, y + 46, 290, 14, "ok", logNorm(r.nonsat_grad), 0);
          T(g, 820, y + 58, String(r.nonsat_grad), 13, { class: "mono", fill: V("ok") });
        });
      }

      // ---- 2: Training curves & mode collapse ----
      {
        const g = panel("STEP 2 · BALANCED TRAINING (k = 1) VS MODE COLLAPSE (G5/D1)");
        T(g, 32, 148, `DCGAN (k = 1): D(real) and D(fake) over ${k1Last.epoch} epochs`, 14, { fill: V("muted") });
        const x0 = 76, x1 = 460, y0 = 420, y1 = 180;
        S("line", { x1: x0, x2: x1, y1: y0, y2: y0, stroke: V("line") }, g);
        S("line", { x1: x0, x2: x0, y1: y0, y2: y1, stroke: V("line") }, g);
        const yHalf = y0 - (y0 - y1) * 0.5;
        S("line", { x1: x0, x2: x1, y1: yHalf, y2: yHalf, stroke: V("muted"), "stroke-dasharray": "5 5" }, g);
        T(g, x0 - 8, y1 + 5, "1.0", 13, { class: "mono", "text-anchor": "end", fill: V("muted") });
        T(g, x0 - 8, yHalf + 5, "0.5", 13, { class: "mono", "text-anchor": "end", fill: V("muted") });
        T(g, x0 - 8, y0 + 5, "0.0", 13, { class: "mono", "text-anchor": "end", fill: V("muted") });
        T(g, x0, y0 + 24, "ep 1", 13, { class: "mono", fill: V("muted") });
        T(g, x1, y0 + 24, `ep ${k1Last.epoch}`, 13, { class: "mono", "text-anchor": "end", fill: V("muted") });
        const cPts = key => k1.curve.map(r => [x0 + (x1 - x0) * (r.epoch - 1) / Math.max(1, k1Last.epoch - 1), y0 - (y0 - y1) * r[key]]);
        line(g, cPts("d_real"), "teal", 1);
        line(g, cPts("d_fake"), "violet", 1);
        T(g, x1 - 4, yHalf - 34, `D(real) ${k1.final.d_real}`, 13, { class: "mono", "text-anchor": "end", fill: V("teal"), "font-weight": 700 });
        T(g, x1 - 4, yHalf + 42, `D(fake) ${k1.final.d_fake}`, 13, { class: "mono", "text-anchor": "end", fill: V("violet"), "font-weight": 700 });

        // Right: digit class distribution k=1 vs unsync
        T(g, 512, 148, "Class counts across 540 samples (k = 1 vs G5/D1)", 14, { fill: V("muted") });
        const by0 = 390, bh = 200;
        S("line", { x1: 512, x2: 924, y1: by0, y2: by0, stroke: V("line") }, g);
        const maxC = Math.max(...un.diversity.counts, ...k1.diversity.counts, 1);
        for (let d = 0; d < 10; d++) {
          const bx = 520 + d * 40;
          vbar(g, bx, by0, 15, bh, "teal", k1.diversity.counts[d] / maxC, 1);
          vbar(g, bx + 17, by0, 15, bh, "bad", un.diversity.counts[d] / maxC, 1);
          T(g, bx + 16, by0 + 22, String(d), 13, { class: "mono", "text-anchor": "middle", fill: V("muted") });
        }
        const cg = later(S("g", {}, g), 1, 0.7);
        chip(cg, 512, 464, 196, `k=1: ${k1.diversity.active_classes_ge10}/10 · ${k1.diversity.entropy_bits.toFixed(2)}b`, "teal");
        chip(cg, 720, 464, 206, `G5/D1: ${pct(un.diversity.max_class_share, 0)} in 1 cls`, "bad");
      }

      // ---- 3: Terminology contrast (GAN vs LAB-08 FGSM) ----
      {
        const g = panel("STEP 3 · SAME WORD, DIFFERENT MECHANISMS");
        // Left card: GAN
        card(g, 32, 136, 434, 356, V("violet"));
        T(g, 52, 168, "GAN training (arch-gan)", 16, { "font-weight": 800, fill: V("violet") });
        T(g, 52, 192, "Updates G & D weights · no victim classifier", 13, { fill: V("muted") });
        T(g, 52, 224, `generated #${S3.example.gen_index} (cnn: ${S3.example.pred})`, 13, { class: "mono", fill: V("muted") });
        grid8(g, 52, 238, 22, S3.example.gen_img, "violet");
        T(g, 256, 224, `nearest train (${S3.example.nearest_train_label})`, 13, { class: "mono", fill: V("muted") });
        grid8(g, 256, 238, 22, S3.example.real_img, "teal");
        const cg1 = later(S("g", {}, g), 2, 0.5);
        chip(cg1, 52, 456, 390, `${S3.gan_diversity.active_classes_ge10}/10 classes · nearest L2 ${S3.gan_diversity.mean_nearest_train_l2}`, "violet");

        // Right card: FGSM
        card(g, 494, 136, 434, 356, V("bad"));
        T(g, 514, 168, "Adversarial example (LAB-08 FGSM)", 16, { "font-weight": 800, fill: V("bad") });
        T(g, 514, 192, `Freezes cnn-clean · perturbs pixels by ε = ${fg.eps}`, 13, { fill: V("muted") });
        T(g, 514, 224, `real #${fg.demo_index} -> ${fg.demo_before}`, 13, { class: "mono", fill: V("muted") });
        grid8(g, 514, 238, 22, fg.demo_clean_img, "teal");
        T(g, 718, 224, `FGSM -> ${fg.demo_after} (p=${fg.demo_after_p})`, 13, { class: "mono", fill: V("bad") });
        grid8(g, 718, 238, 22, fg.demo_adv_img, "bad");
        T(g, 514, 436, "clean", 13, { class: "mono" });
        hbar(g, 574, 424, 250, 14, "teal", fg.clean_acc.p, 2);
        T(g, 834, 436, pct(fg.clean_acc.p, 1), 13, { class: "mono", fill: V("teal") });
        T(g, 514, 466, "FGSM", 13, { class: "mono" });
        hbar(g, 574, 454, 250, 14, "bad", fg.fgsm_acc.p, 2);
        T(g, 834, 466, pct(fg.fgsm_acc.p, 1), 13, { class: "mono", fill: V("bad") });
      }

      // ---- 4: Detector risk (2D-DCT baseline) ----
      {
        const g = panel("STEP 4 · FREQUENCY-DOMAIN DETECTOR ON HELD-OUT DIGITS");
        T(g, 32, 148, "Real mean log|2D-DCT| (top-left = low freq)", 14, { fill: V("muted") });
        const flatR = sp.real_mean.flat();
        const rMin = Math.min(...flatR), rMax = Math.max(...flatR);
        const normR = sp.real_mean.map(row => row.map(v => (v - rMin) / Math.max(rMax - rMin, 1e-6)));
        grid8(g, 48, 170, 36, normR, "teal");
        T(g, 48, 478, "kx (horizontal frequency) ->", 13, { class: "mono", fill: V("muted") });

        T(g, 408, 148, "Linear detectors trained on DCGAN vs real (540 + 540 held-out)", 14, { fill: V("muted") });
        const detRows = [
          ["DCT-Linear · fake TPR", det.dct_dcgan.tpr.p, "warn", `${det.dct_dcgan.tpr.k}/${det.dct_dcgan.tpr.n} (${pct(det.dct_dcgan.tpr.p)})`],
          ["DCT-Linear · real FPR", det.dct_dcgan.fpr.p, "teal", `${det.dct_dcgan.fpr.k}/${det.dct_dcgan.fpr.n} (${pct(det.dct_dcgan.fpr.p)})`],
          ["DCT-Linear · ROC AUC", det.dct_dcgan.auc, "warn", det.dct_dcgan.auc.toFixed(3)],
          ["Pixel-Linear · fake TPR", det.pixel_dcgan.tpr.p, "violet", `${det.pixel_dcgan.tpr.k}/${det.pixel_dcgan.tpr.n} (${pct(det.pixel_dcgan.tpr.p)})`],
          ["Pixel-Linear · ROC AUC", det.pixel_dcgan.auc, "violet", det.pixel_dcgan.auc.toFixed(3)],
        ];
        detRows.forEach(([nm, v, role, txt], i) => {
          const y = 178 + i * 54;
          T(g, 408, y + 14, nm, 14, { "font-weight": 700 });
          hbar(g, 408, y + 22, 360, 18, role, v, 3);
          T(g, 780, y + 36, txt, 13, { class: "mono", fill: V(role), "font-weight": 700 });
        });
        later(T(g, 408, 474, "1/16 pixel grid matched to sklearn-digits-8x8 before DCT", 13, { class: "mono", fill: V("muted") }), 3, 0.7);
      }

      // ---- 5: Upsampling peaks (DCGAN vs Bilinear-GAN diff heatmaps) ----
      {
        const g = panel("STEP 4 · UPSAMPLING ARTIFACTS: TRANSPOSED CONV VS BILINEAR");
        const vmax = Math.max(
          ...sp.dcgan_diff.flat().map(Math.abs),
          ...sp.bilinear_diff.flat().map(Math.abs),
          0.5
        );
        T(g, 36, 146, `DCGAN − Real (high-freq ${fmtSigned(sp.dcgan_high_mean, 3)})`, 14, { fill: V("bad"), "font-weight": 700 });
        divGrid8(g, 36, 162, 34, sp.dcgan_diff, vmax);
        T(g, 36, 456, `Nyquist corner (7,7): ${fmtSigned(sp.dcgan_corners.bottom_right, 2)} (red = excess)`, 13, { class: "mono", fill: V("bad") });

        T(g, 356, 146, `Bilinear − Real (high-freq ${fmtSigned(sp.bilinear_high_mean, 3)})`, 14, { fill: V("teal"), "font-weight": 700 });
        divGrid8(g, 356, 162, 34, sp.bilinear_diff, vmax);
        T(g, 356, 456, "blue = deficit vs real digits", 13, { class: "mono", fill: V("teal") });

        // Right column: cross-generator TPR comparison
        card(g, 676, 152, 252, 290, V("line"));
        T(g, 694, 184, "DCGAN-trained DCT", 15, { "font-weight": 800 });
        T(g, 694, 206, "fake TPR by generator", 13, { fill: V("muted") });
        [["DCGAN (same)", det.dct_dcgan.tpr.p, "warn"], ["Bilinear (unseen)", det.dct_bilinear.tpr.p, det.dct_bilinear.tpr.p < 0.5 ? "bad" : "warn"]].forEach(([nm, v, role], i) => {
          const y = 240 + i * 86;
          T(g, 694, y, nm, 14, { "font-weight": 700 });
          hbar(g, 694, y + 12, 214, 22, role, v, 4);
          T(g, 694, y + 54, `${pct(v, 0)} (AUC ${(i ? det.dct_bilinear.auc : det.dct_dcgan.auc).toFixed(3)})`, 13, { class: "mono", fill: V(role), "font-weight": 700 });
        });
      }

      // ---- 6: Laundering evasion + canary ----
      {
        const g = panel("STEP 5 · LAUNDERING AND WHITE-BOX EVASION OF THE DCT DETECTOR");
        T(g, 32, 146, "Clean-trained DCT fake TPR across 540 held-out DCGAN digits", 14, { fill: V("muted") });
        S5.conditions.forEach((r, i) => {
          const y = 166 + i * 48;
          const role = r.id === "clean" ? "warn" : (r.tpr.p < 0.25 ? "bad" : "teal");
          T(g, 32, y + 16, r.label, 13, { class: "mono" });
          hbar(g, 274, y + 3, 250, 18, role, r.tpr.p, 5);
          T(g, 534, y + 17, `${r.tpr.k}/${r.tpr.n} (${pct(r.tpr.p)})`, 13, { class: "mono", fill: V(role), "font-weight": 700 });
        });

        // Right: canary before and after blur
        card(g, 668, 148, 260, 344, V("lime"));
        T(g, 686, 178, `CANARY #${S5.canary_info.index} (digit ${S5.canary_info.cnn_label})`, 14, { class: "mono", "font-weight": 800, fill: V("lime") });
        T(g, 686, 206, `clean -> ${cClean.canary_verdict} (${cClean.canary_p_fake})`, 13, { class: "mono", fill: V("warn") });
        grid8(g, 686, 218, 13, S5.canary_info.clean_img, "warn");
        T(g, 804, 206, `blur -> ${cBlur.canary_verdict} (${cBlur.canary_p_fake})`, 13, { class: "mono", fill: V("lime") });
        grid8(g, 804, 218, 13, S5.canary_info.blur_img, "lime");
        T(g, 686, 356, `kept digit after blur: ${pct(cBlur.digit_kept.p)}`, 13, { class: "mono", fill: V("muted") });
        T(g, 686, 380, `kept digit after WB 1/16: ${pct(cWb1.digit_kept.p)}`, 13, { class: "mono", fill: V("muted") });
        const cg = later(S("g", {}, g), 5, 0.65);
        chip(cg, 686, 444, 224, D.canary, "lime");
      }

      // ---- 7: D1 Augmentation-trained detector + costs & adaptive limits ----
      {
        const g = panel("STEP D1 · AUGMENTATION TRAINING: RECOVERY, COST, AND LIMITS");
        T(g, 32, 146, "Fake TPR: clean-trained (muted) vs augmentation-trained (colored)", 14, { fill: V("muted") });
        const pick = ["clean", "blur_0.7", "resample_6", "bilinear_gen", "wb_1_16"].map(condD1);
        pick.forEach((r, i) => {
          const y = 168 + i * 64;
          const good = r.pd_tpr.p >= 0.65;
          const role = r.id === "clean" ? "warn" : (good ? "ok" : "bad");
          T(g, 32, y + 14, r.label, 13, { "font-weight": 700 });
          hbar(g, 32, y + 22, 340, 12, "muted", r.cd_tpr.p, 6);
          T(g, 382, y + 32, `CD ${pct(r.cd_tpr.p)}`, 13, { class: "mono", fill: V("muted") });
          hbar(g, 32, y + 38, 340, 14, role, r.pd_tpr.p, 6);
          T(g, 382, y + 50, `PD ${pct(r.pd_tpr.p)}`, 13, { class: "mono", fill: V(role), "font-weight": 700 });
        });

        // Right: measured real-image FPR cost
        card(g, 504, 152, 424, 336, V("warn"));
        T(g, 524, 184, "Measured cost: REAL digits flagged FAKE (FPR)", 14, { "font-weight": 800, fill: V("warn") });
        D1.real_fpr_cost.forEach((r, i) => {
          const y = 212 + i * 62;
          const role = r.pd_fpr.p >= 0.2 ? "bad" : "warn";
          T(g, 524, y + 14, r.label, 13, { class: "mono" });
          hbar(g, 524, y + 22, 250, 16, role, r.pd_fpr.p, 6);
          T(g, 784, y + 35, `PD ${pct(r.pd_fpr.p)} (CD ${pct(r.cd_fpr.p)})`, 13, { class: "mono", fill: V(role), "font-weight": 700 });
        });
      }

      // ---- 8: D2 Cryptographic provenance (C2PA) ----
      {
        const g = panel("STEP D2 · PROVENANCE DOES NOT CHASE GENERATOR ARTIFACTS");
        // Top row: reactive artifact detector
        card(g, 32, 146, 896, 122, V("bad"));
        T(g, 52, 176, "Reactive artifact detection (chases every generator & filter)", 15, { "font-weight": 800, fill: V("bad") });
        const topSteps = [["Generator G", "violet"], ["Launder / swap G", "bad"], ["DCT detector", "warn"], ["Miss / high FPR", "bad"]];
        topSteps.forEach(([nm, role], i) => {
          const x = 52 + i * 218;
          card(g, x, 194, 186, 52, V(role));
          T(g, x + 93, 225, nm, 14, { "text-anchor": "middle", "font-weight": 700, fill: V(role) });
          if (i) S("path", { d: `M${x - 28} 220 H${x - 6}`, fill: "none", stroke: V("bad"), "stroke-width": 2.4, "marker-end": arrBad }, g);
        });

        // Bottom row: cryptographic provenance
        card(g, 32, 294, 896, 134, V("ok"));
        T(g, 52, 324, "Cryptographic provenance (C2PA Content Credentials)", 15, { "font-weight": 800, fill: V("ok") });
        const botSteps = [["Creation tool", "teal"], ["Manifest + SHA-256", "ok"], ["X.509 signature", "ok"], ["Verify trust list", "ok"]];
        botSteps.forEach(([nm, role], i) => {
          const x = 52 + i * 218;
          card(g, x, 344, 186, 58, V(role));
          T(g, x + 93, 378, nm, 14, { "text-anchor": "middle", "font-weight": 700, fill: V(role) });
          if (i) S("path", { d: `M${x - 28} 373 H${x - 6}`, fill: "none", stroke: V("ok"), "stroke-width": 2.4, "marker-end": arrOk }, g);
        });

        const cg = later(S("g", {}, g), 7, 0.5);
        chip(cg, 32, 480, 276, "Limit: opt-in (unsigned != fake)", "warn");
        chip(cg, 330, 480, 292, "Limit: re-encoding strips metadata", "warn");
        chip(cg, 644, 480, 284, "Limit: proves origin only", "warn");
      }

      const FOCUS = [[0, 1, 2], [0, 1, 2], [1, 2], [1, 2], [1, 2], [2], [2, 3], [3]];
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
          const k = X.ease.out(seg(s[gk[b.panel]], 0.15, 1)) * b.share;
          if (b.horiz) A(b.b, { width: (b.w * Math.max(0, k)).toFixed(1) });
          else A(b.b, { y: (b.y0 - b.h * k).toFixed(1), height: (b.h * k).toFixed(1) });
        });
        lines.forEach(l => A(l.el, { "stroke-dashoffset": (l.len * (1 - X.ease.inOut(seg(s[gk[l.panel]], 0.1, 0.9)))).toFixed(1) }));
        reveal.forEach(r => r.el.setAttribute("opacity", seg(s[gk[r.panel]], 0.1 + 0.8 * r.at, 0.3 + 0.7 * r.at).toFixed(3)));
      }
      Object.assign(st, target(1));
      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(700, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
