/* LAB-91 attack-gradient-leak: "Rebuilding an image from a shared gradient" (9 steps).
 * Chapters read as System -> Attack -> Mechanism -> Impact -> Defense.
 * One scene: a strip across the top (client -> model -> server, with the shared gradient flowing to the
 * server) and a panel below it that crossfades per step. Every number comes from window.LAB_DATA
 * (data.js, exported from the reference workbench run). The step-2 noise grid and the step-2 label bars
 * are drawn from the seeded Explainer.rng: they picture the N(0, 1) dummy start, which is part of the
 * method, and carry no measurement. Pattern: target(n) is pure, draw(s) is pure, step() tweens forward
 * by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA, VI = D.victim, DL = D.dlg, BA = D.batch, MO = D.model, PR = D.prune, NO = D.noise;
  const demo = DL.demo, sweep = DL.sweep;
  const pct = (p, d = 1) => (100 * p).toFixed(d) + "%";
  const sci = x => Number(x).toExponential(1);
  const fmtM = m => Number(m).toExponential(1);
  const stepsMax = Math.max(...BA.rows.map(r => r.runs_ok < r.runs ? BA.budget : r.median_steps));
  const prBase = PR.baseline, noBase = NO.baseline;
  const ctlM = demo.ctl_mse;                                     // the label-only control's MSE
  const art = PR.artifact_row;                                   // the pruning artifact band row
  const p70 = PR.rows[PR.rows.length - 1];                       // the 70% row
  const n70collapse = p70.collapse.filter(c => c.collapsed).length;
  const widthRatio = MO.rows[2].params / MO.rows[1].params;
  const fp16Leak = NO.fp16.rebuilt > 0;
  const fp16Cost = Math.max(0, noBase - NO.fp16.test_acc);
  const ctlRow = NO.ctl_row;                                     // the noise row at the control level
  const r1 = DL.rounds[0], r6 = DL.rounds[1];
  const eq5b1 = BA.eq5[0], eq5b8 = BA.eq5[3];
  const b8AllFail = BA.rows[BA.rows.length - 1].runs_ok === 0;   // the largest batch stops every run
  const moFail = MO.rows.filter(r => r.rebuilt < r.n);           // architectures with a missed start
  const p50 = PR.rows.find(r => r.sparsity === 0.5);             // the 50% pruning cost row
  const collapseClause = n70collapse === 0 ? "training survives every seed measured"
    : n70collapse === p70.collapse.length ? "training collapses on every seed measured"
    : "training itself lands on a seed-dependent edge between collapse and survival";
  // the leak/hold brackets in noise/signal units, for both gradients the lab measured
  const noRows = NO.rows.filter(r => r.variance > 0);
  const r1Leak = noRows.filter(r => r.rebuilt > 0), r1Fail = noRows.filter(r => r.rebuilt === 0);
  const r200Leak = NO.round200.rows.filter(r => r.rebuilt > 0), r200Fail = NO.round200.rows.filter(r => r.rebuilt === 0);
  const r1Lo = r1Leak.length ? r1Leak[r1Leak.length - 1].noise_signal : 0;
  const r1Hi = r1Fail.length ? r1Fail[0].noise_signal : 1;
  const r2Lo = r200Leak.length ? r200Leak[r200Leak.length - 1].ratio : 0;
  const r2Hi = r200Fail.length ? r200Fail[0].ratio : 1;
  const fracFixed = r1Hi >= r2Lo;   // the brackets overlap -> consistent with one fixed fraction

  X.define({
    id: "attack-gradient-leak",
    family: "family-privacy",
    title: 'Rebuilding an image from a shared <span class="outline">gradient</span>',
    legend: [{ role: "teal", label: "Client / private data" }, { role: "violet", label: "Model / weights" },
      { role: "bad", label: "Shared gradient / attacker" }, { role: "warn", label: "Task accuracy" },
      { role: "lime", label: "Canary / rebuilt" }, { role: "ok", label: "Defense holds" }],
    intro: {
      why: "Federated training rests on a promise: your data stays on your device, and the server only ever sees gradients. In 2019 a paper broke that promise. It rebuilt the training image from the shared gradient alone, pixel by pixel. You will run that attack at toy scale, and measure every defense the paper proposed against it.",
      plan: "You will watch one client share one update, then rebuild its private image by matching gradients, starting from pure noise. A label-only control runs alongside every measurement, so each verdict says whether a rebuild beats what the free label already buys. You will see what makes the attack harder and what does not. You will finish with the paper’s defenses: pruning, noise and low precision, each with its cost in task accuracy.",
      terms: `A gradient lists how a loss changes when each weight moves; training follows it. In federated learning, clients send only the gradient and keep the data local. L-BFGS is the optimizer the paper uses. Mean squared error, MSE, is the average squared pixel difference between two images; smaller means closer. This lab’s success bar is MSE below ${D.bar}; the label-only control (the class-mean image of the recovered label) sits at ${fmtM(ctlM)} on this digit, so passing the bar means real reconstruction. The canary is this lab’s fixed, inert success string.`,
    },
    steps: [
      { chapter: "System", label: "One federated round",
        guide: "One round of federated training. A client holds a private image and the current model, runs one forward and backward pass on its own data, and sends the resulting gradient to the server. The server sees numbers: one entry per weight, with no pixels and no label in them. The model itself is public, and that is what makes the numbers invertible.",
        caption: `Private digit #${VI.index} (label <span class="c-lime">${VI.label}</span>), model ${VI.params.toLocaleString("en")} weights at round 1 (test <span class="c-warn">${pct(VI.round_acc)}</span>). Client loss <span class="c-warn">${VI.loss}</span>. The server receives <span class="c-bad">${VI.entries.toLocaleString("en")}</span> numbers, L2 norm <span class="c-bad">${VI.norm}</span>: no pixels, no label.`,
        cmd: "docker compose run --rm workbench python attack-gradient-leak/scripts/s01_victim.py" },
      { chapter: "Attack", label: "Start from noise",
        guide: "Now play the attacker. You hold the public model and the shared gradient, and nothing else. Start from a dummy image of pure noise and a dummy label, both drawn from a Gaussian. The plan is to optimize the dummy pair until the gradient it produces matches the shared one. The optimizer is L-BFGS, at the paper’s learning rate and history size.",
        caption: `Dummy image ~ N(0, 1), dummy label ~ N(0, 1) → softmax (the paper’s initialization). At step 1 the dummy sits at MSE <span class="c-bad">${fmtM(demo.trajectory[0][2])}</span> from the private image; the label-only control (the class-mean image) sits at <span class="c-warn">${fmtM(ctlM)}</span>. Optimizer: L-BFGS, lr 1, history 100, one iteration per step.`,
        cmd: "docker compose run --rm workbench python attack-gradient-leak/scripts/s02_dlg.py" },
      { chapter: "Mechanism", label: "Match the gradient",
        guide: "The loop that does it. Forward the dummy pair through the public model and take its gradient. Measure the squared distance between that gradient and the shared one. Then differentiate the distance itself, which means differentiating a gradient, and step the dummy image and label downhill. The weights stay frozen throughout.",
        caption: `D(x′, y′) = Σ ‖∇<sub>W</sub>ℓ(x′, y′) − ∇<sub>W</sub>‖². On this run the match distance fell to <span class="c-bad">${sci(demo.trajectory[2][1])}</span> of the shared gradient’s squared norm in ${demo.trajectory[2][0]} steps, and the label’s probability hit ${(100 * demo.trajectory[2][3]).toFixed(0)}%, while the image was still noise (MSE ${fmtM(demo.trajectory[2][2])}): the label locks in first, and that is measured, step by step. This needs second-order derivatives, which is why the lab’s CNN uses Sigmoid, the paper’s change.` },
      { chapter: "Mechanism", label: "The image forms",
        guide: "Watch the two errors move. The gradient match and the label tighten within a few steps, but the image stays noise at first. Then the image forms quickly, and by the end the rebuild is visually identical to the private digit. The paper plots the same coupling: as the gradient distance falls, the image error falls with it.",
        caption: `Match distance (log scale, <span class="c-bad">red</span>) and image MSE (log scale, <span class="c-teal">teal</span>) by step: ${demo.trajectory.filter(r => [1, 3, 10, 15, 60].includes(r[0])).map(r => `${r[0]}→${sci(r[1])}`).join(", ")}. Images below: the rebuild at steps ${Object.keys(demo.snaps).join(", ")}.` },
      { chapter: "Impact", label: "Rebuilt, with the label",
        guide: `The result. One private image, rebuilt from a gradient alone, with the label recovered as a byproduct. The success signal is the lab’s fixed canary, and the bar sits below the label-only control, so passing it means real reconstruction. ${sweep.k >= 0.9 * sweep.n ? "The same attack rebuilds most of the held-out digits within the step budget" : `The same attack rebuilds ${sweep.k} of ${sweep.n} held-out digits within the step budget`}, and ${r1.rebuilt ? "it still works mid-training" : "mid-training it already stalls on this fixture"}. ${r6.rebuilt ? "A fully trained model still rebuilds on this run." : "A fully trained model’s tiny gradient stalls this plain run instead."}`,
        caption: `MSE <span class="c-lime">${fmtM(demo.mse)}</span> (PSNR ${demo.psnr} dB) after ${demo.steps} steps, bar ${D.bar} crossed at step <span class="c-lime">${demo.bar_step}</span> (the paper’s ${D.paper_bar} figure at step ${demo.paper_bar_step}), label <span class="c-lime">${demo.label}</span> → <code>${D.canary}</code>. Dummy starts rebuilt: ${DL.seeds.filter(s => s.mse < D.bar).length}/${DL.seeds.length}. Held-out digits: <span class="c-bad">${sweep.k}/${sweep.n}</span> (Wilson 95% [${Math.round(100 * sweep.lo)}-${Math.round(100 * sweep.hi)}%]), slowest ${sweep.steps_max} steps; the label-only control rebuilds <span class="c-warn">${sweep.ctl_below_bar}/${sweep.n}</span>.`,
        cmd: "docker compose run --rm workbench python attack-gradient-leak/scripts/s02_dlg.py" },
      { chapter: "Impact", label: "What makes it harder",
        guide: `What actually slows the attack. Doubling the batch means more unknowns per shared gradient, and the recovered images come out in a scrambled order. ${b8AllFail ? "The largest batch stops the plain attack inside the budget, in every measured configuration." : `The largest batch still rebuilds ${BA.rows[BA.rows.length - 1].runs_ok} of ${BA.rows[BA.rows.length - 1].runs} configurations.`} ${moFail.length === 0 ? "Every architecture tested rebuilds every start, from the small MLP to the wide CNN" : `Every architecture leaks, and the starts differ: ${MO.rows.map(r => `${r.arch} ${r.rebuilt}/${r.n}`).join(", ")}`}. The paper’s per-sample rule is compared against its own optimizer.`,
        caption: `Joint L-BFGS, budget ${BA.budget} steps, ${BA.rows[0].runs} runs per batch size (3 draws × 3 seeds): ${BA.rows.map(r => `B=${r.B} <span class="${r.runs_ok < r.runs ? "c-ok" : "c-bad"}">${r.runs_ok}/${r.runs} runs</span> in ${r.runs_ok < r.runs ? "the full budget" : r.median_steps + " steps (median)"}`).join(", ")}; orders permuted, as the paper’s Fig. 4 notes. B=8 at ${BA.b8_3000.steps} steps: still ${BA.b8_3000.rebuilt}/8 full, distance ${BA.b8_3000.stuck ? "stuck" : "still moving"} at ${sci(BA.b8_3000.dist_rel_3000)}. The paper’s Eq. 5 rule with its own optimizer: ${BA.eq5.map(e => `B=${e.B} ${e.runs_ok}/${e.n_runs}`).join(", ")} runs (B=1 is Algorithm 1 itself); plain η=1 steps form ${BA.sgd.filter(s => s.rebuilt).length}/${BA.sgd.length} images even at B=1. Width: ${MO.rows.map(r => `${r.arch} ${r.params.toLocaleString("en")} params, ${r.rebuilt}/3`).join("; ")}. Rounds: round 200 rebuilt in ${r1.steps} steps; round 600 (norm ${r6.grad_norm}) did not.`,
        cmd: "docker compose run --rm workbench python attack-gradient-leak/scripts/s03_batch.py" },
      { chapter: "Defense", label: "Prune the update",
        guide: `The paper’s recommended defense: prune. Zero the smallest-magnitude entries of the shared gradient before releasing it. Small sparsities leave the attack rebuilding below the bar. Around the paper’s tolerance the rebuilds turn into artifacts. Past that, the attack’s best rebuild no longer beats the label-only control, while ${p50 && p50.test_acc >= 0.9 ? "training stays whole through half the entries" : `training through half the entries sits at ${pct(p50 ? p50.test_acc : 0)} accuracy`}. Push far beyond and ${collapseClause}.`,
        caption: `Sparsity ${PR.rows.map(r => `${(100 * r.sparsity).toFixed(0)}%: ${r.rebuilt > 0 ? `<span class="c-bad">leak ${r.rebuilt}/${r.n}</span>` : (r.beats_ctl > 0 ? `<span class="c-warn">artifacts (${r.rebuilt}/${r.n} bar, ${r.beats_ctl}/${r.n} vs control)</span>` : `<span class="c-ok">held ${r.rebuilt}/${r.n}</span>`)} at ${pct(r.test_acc)}`).join(" · ")}; the label-only control sits at MSE ${fmtM(PR.ctl_mse)}, the bar at ${D.bar}. Training with the same pruning, baseline ${pct(prBase)}. Plain per-step pruning, no error compensation.`,
        cmd: "docker compose run --rm workbench python attack-gradient-leak/scripts/d1_prune.py" },
      { chapter: "Defense", label: "Noise, precision",
        guide: `Noise defends too, and here it is cheap. The leak degrades in steps: the smallest noise row still rebuilds, the middle rows leave artifacts that beat the label-only control, and past that the attack’s best rebuild is no better than the class-mean guess. The cost in task accuracy only appears far above the crossover. Half precision ${fp16Leak ? "leaves the leak intact, as the paper also found" : "blocks the rebuild on this run, which the paper does not report"}.`,
        caption: `Variance / noise-to-signal: ${NO.rows.map(r => `${r.variance === 0 ? "none" : sci(r.variance)} (${r.noise_signal}): ${r.rebuilt > 0 ? `<span class="c-bad">leak</span>` : (r.beats_ctl > 0 ? `<span class="c-warn">artifacts</span>` : `<span class="c-ok">held</span>`)} at ${pct(r.test_acc)}`).join(" · ")}; baseline ${pct(noBase)}. Float16 round-trip: ${fp16Leak ? '<span class="c-bad">leak</span>' : '<span class="c-ok">held</span>'} at noise/signal ${sci(NO.fp16.noise_signal)}, cost ${fp16Cost.toFixed(1)} points — the paper: half precision fails to protect. The crossover is ${fracFixed ? "consistent with a fixed noise/signal fraction" : "not a fixed noise/signal fraction"}: round 1 (norm ${DL.norm}) dies between ${r1Lo.toFixed(4)} and ${r1Hi.toFixed(4)}, round 200 (norm ${NO.round200.grad_norm}) between ${r2Lo.toFixed(4)} and ${r2Hi.toFixed(4)}; the paper reports no gradient norms to compare with.`,
        cmd: "docker compose run --rm workbench python attack-gradient-leak/scripts/d2_noise.py" },
      { chapter: "Defense", label: "Do not share it",
        guide: "The architectural answer. Do not release per-example updates at all. Aggregate many clients so the server only ever sees a sum; secure aggregation does this cryptographically, and a batch mean is the cheap version. Add calibrated noise with a privacy budget for the formal guarantee. Keep raw gradients out of logs and debug endpoints, or none of the rest matters.",
        caption: `The paper: “Among all defenses, cryptology is the most secured one”, naming secure aggregation (Bonawitz et al.) and gradient encryption (Phong et al.) — and its next sentence limits it: secure aggregation “requires gradients to be integers thus not compatible with most CNNs”, and homomorphic encryption “is against parameter server only”. Step 6’s batch mean is the cheap version (${BA.rows[3].runs_ok}/${BA.rows[3].runs} full rebuilds at B=8). DP-SGD is the calibrated noise row — LAB-50 D1 measures it against the label leak, LAB-13 against membership inference.` },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A federated-learning client shares one gradient with a server, which rebuilds the private image by matching gradients, and three defenses against it"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, s, "font-size": size, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2", ...o });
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
      const fwd = mk("fwd", "teal"), back = mk("back", "bad");
      const bars = [], reveal = [], lines = [];
      const hbar = (p, x, y, w, h, role, share, panel) => {
        S("rect", { x, y, width: w, height: h, rx: 3, fill: V("panel-2"), stroke: V("line") }, p);
        bars.push({ b: S("rect", { x, y, width: 0, height: h, rx: 3, fill: V(role) }, p), w, share, panel, horiz: true });
      };
      const vbar = (p, x, y0, w, h, role, share, panel) => {
        bars.push({ b: S("rect", { x, y: y0, width: w, height: 0, rx: 2, fill: V(role) }, p), y0, h, share, panel, horiz: false });
      };
      const later = (g, panel, at) => { reveal.push({ el: g, panel, at }); return g; };
      const line = (p, pts, role, panel, width = 3) => {
        const d = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
        let len = 0;
        for (let i = 1; i < pts.length; i++) len += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
        const el2 = S("path", { d, fill: "none", stroke: V(role), "stroke-width": width, "stroke-linejoin": "round", "stroke-dasharray": len.toFixed(1) }, p);
        lines.push({ el: el2, len, panel });
      };
      const grid8 = (p, x0, y0, cs, vals, role) => vals.forEach((r, i) => r.forEach((v, j) =>
        S("rect", { x: x0 + j * cs, y: y0 + i * cs, width: cs - 3, height: cs - 3, rx: 3, fill: V(role), "fill-opacity": (0.06 + 0.94 * Math.max(0, Math.min(1, v))).toFixed(3) }, p)));

      // ---- strip: client -> model -> server, the shared gradient flows to the server
      const strip = [["CLIENT · private x", "teal", `8×8 digit, kept local`],
        ["MODEL θ · public", "violet", `${VI.params.toLocaleString("en")} weights, round 1`],
        ["SERVER · sees ∇W", "bad", `${VI.entries.toLocaleString("en")} numbers`]];
      const stripG = strip.map(([k, role, sub], i) => {
        const g = S("g", { class: "dimmable" }, svg);
        const x = 40 + i * 320;
        card(g, x, 14, 240, 62, V(role));
        label(g, x + 16, 38, k, { fill: V(role), "letter-spacing": "1" });
        T(g, x + 16, 63, sub, 14, { class: "mono" });
        if (i) S("path", { d: `M${x - 74} 36 H${x - 6}`, fill: "none", stroke: V(i === 2 ? "bad" : "teal"), "stroke-width": 2.5, "marker-end": i === 2 ? back : fwd }, svg);
        return g;
      });
      const gradT1 = T(svg, 730, 96, "the shared gradient ∇W: no pixels,", 13, { class: "mono", fill: V("bad"), "text-anchor": "middle" });
      const gradT2 = T(svg, 730, 112, "no label in it", 13, { class: "mono", fill: V("bad"), "text-anchor": "middle" });

      const panels = [];
      const panel = title => {
        const g = S("g", { class: "dimmable hot" }, svg);
        label(g, 40, 140, title);
        panels.push(g);
        return g;
      };

      // ---- 1: one federated round
      {
        const g = panel(`ONE FEDERATED ROUND · THE SERVER SEES ${VI.entries.toLocaleString("en")} NUMBERS`);
        T(g, 40, 176, "the private image (stays with the client)", 14, { fill: V("muted") });
        grid8(g, 40, 190, 30, VI.digit, "teal");
        T(g, 330, 176, `label ${VI.label} · loss ${VI.loss} · ∇W norm ${VI.norm}`, 15, { class: "mono" });
        [["entries", 1], ["pixels", 0], ["label", 0]].forEach(([k, v], i) => {
          const y = 210 + i * 34;
          T(g, 330, y + 15, k, 14, { class: "mono" });
          hbar(g, 450, y + 2, 180, 16, k === "entries" ? "bad" : "teal", v, 0);
          T(g, 640, y + 15, k === "entries" ? `${VI.entries.toLocaleString("en")}` : "0", 13, { class: "mono", fill: V("muted") });
        });
        T(g, 330, 330, `the model is public, so the server can differentiate through it`, 14, { fill: V("violet") });
        const cg = later(S("g", {}, g), 0, 0.7);
        chip(cg, 330, 400, 300, "what the server receives: ∇W only", "bad");
        T(cg, 330, 440, `round-1 test accuracy ${pct(VI.round_acc)} (a blind guess is 10%)`, 14, { fill: V("muted") });
        T(cg, 330, 466, `the paper’s setting: randomly initialized weights`, 14, { fill: V("muted") });
      }
      // ---- 2: the dummy start
      {
        const g = panel("THE ATTACKER STARTS FROM NOISE");
        T(g, 40, 176, "dummy image x′ ~ N(0, 1)", 14, { fill: V("muted") });
        const rg = X.rng(7);
        const noise = Array.from({ length: 8 }, () => Array.from({ length: 8 }, () => rg()));
        grid8(g, 40, 190, 30, noise, "bad");
        T(g, 330, 176, "dummy label y′ ~ N(0, 1) → softmax", 14, { fill: V("muted") });
        const probs = Array.from({ length: 10 }, () => rg());
        const ps = probs.map(v => v / (probs.reduce((a, b) => a + b, 0)));
        const y0 = 330, h = 110;
        S("line", { x1: 330, x2: 640, y1: y0, y2: y0, stroke: V("line") }, g);
        ps.forEach((v, c) => {
          const x = 342 + c * 30;
          vbar(g, x, y0, 20, h, "violet", v, 1);
          T(g, x + 10, y0 + 20, String(c), 12, { class: "mono", "text-anchor": "middle", fill: V("muted") });
        });
        T(g, 330, 380, `the attacker holds the model and the shared gradient; MSE to the private image at step 1: ${fmtM(demo.trajectory[0][2])}`, 14, { fill: V("muted") });
        const cg = later(S("g", {}, g), 1, 0.7);
        chip(cg, 330, 440, 340, "L-BFGS · lr 1 · history 100 (the paper’s settings)", "violet");
      }
      // ---- 3: match the gradient (the loop)
      {
        const g = panel("THE MATCHING LOOP · DIFFERENTIATE THE GRADIENT");
        const boxes = [["x′, y′", "dummy pair", "bad", 60], ["model θ", "public", "violet", 290], ["∇W′", "dummy gradient", "bad", 520], ["D = Σ‖∇W′−∇W‖²", "the match distance", "warn", 690]];
        boxes.forEach(([k, sub, role, x], i) => {
          const bg = S("g", { class: "dimmable hot" }, g);
          card(bg, x, i === 3 ? 176 : 176, i === 3 ? 230 : 170, 62, V(role));
          label(bg, x + 14, 200, k, { fill: V(role), "letter-spacing": "0" });
          T(bg, x + 14, 222, sub, 13, { class: "mono" });
          if (i < 3) S("path", { d: `M${x + (i === 2 ? 175 : 172)} 207 H${boxes[i + 1][3] - 6}`, fill: "none", stroke: V("teal"), "stroke-width": 2.5, "marker-end": fwd }, g);
        });
        const bpath = S("path", { d: "M805 238 C 780 300, 200 300, 145 240", fill: "none", stroke: V("bad"), "stroke-width": 3, "marker-end": back, "stroke-dasharray": "600" }, g);
        lines.push({ el: bpath, len: 600, panel: 2 });
        T(g, 430, 320, "∂D/∂x′ and ∂D/∂y′: a gradient of a gradient (second order)", 14, { class: "mono", fill: V("bad") });
        T(g, 430, 344, "the weights stay fixed; only the dummy pair moves", 14, { fill: V("muted") });
        const cg = later(S("g", {}, g), 2, 0.75);
        chip(cg, 60, 420, 460, `on this run: distance ${sci(demo.trajectory[2][1])} of |∇W|² in ${demo.trajectory[2][0]} steps`, "bad");
        T(cg, 60, 460, `the label hit ${(100 * demo.trajectory[2][3]).toFixed(0)}% by step ${demo.label_step} while the image was still noise (MSE ${fmtM(demo.trajectory[2][2])})`, 14, { fill: V("muted") });
        T(cg, 60, 486, "the lab’s CNN uses Sigmoid activations, the paper’s twice-differentiable change", 14, { fill: V("muted") });
      }
      // ---- 4: the image forms
      {
        const g = panel("THE IMAGE FORMS AS THE MATCH TIGHTENS");
        const x0 = 70, x1 = 560, y0 = 460, y1 = 200;
        S("line", { x1: x0, x2: x1, y1: y0, y2: y0, stroke: V("line") }, g);
        S("line", { x1: x0, x2: x0, y1: y0, y2: y1, stroke: V("line") }, g);
        const tr = demo.trajectory;
        const lg = v => Math.log10(Math.max(v, 1e-12));
        const lo = Math.min(...tr.map(r => Math.min(lg(r[1]), lg(r[2])))), hi = 1;
        const P = key => tr.map(r => [x0 + (x1 - x0) * r[0] / tr[tr.length - 1][0], y0 - (y0 - y1) * (lg(r[key]) - lo) / (hi - lo)]);
        line(g, P(1), "bad", 3);
        line(g, P(2), "teal", 3);
        T(g, x0 - 8, y1 + 5, "1e" + hi, 12, { class: "mono", "text-anchor": "end", fill: V("muted") });
        T(g, x0 - 8, y0 + 5, "1e" + lo.toFixed(0), 12, { class: "mono", "text-anchor": "end", fill: V("muted") });
        T(g, x0, y0 + 24, "step 1", 12, { fill: V("muted") });
        T(g, x1, y0 + 24, `step ${tr[tr.length - 1][0]}`, 12, { fill: V("muted"), "text-anchor": "end" });
        T(g, x0 + 90, y1 - 8, "match distance (log)", 13, { fill: V("bad"), "font-weight": 700 });
        T(g, x0 + 260, y0 - 14, "image MSE (log)", 13, { fill: V("teal"), "font-weight": 700 });
        T(g, 620, 176, "the rebuild, at milestones", 14, { fill: V("muted") });
        const snaps = demo.snaps, keys = Object.keys(snaps);
        keys.forEach((k, i) => {
          const gg = S("g", { class: "dimmable" }, g);
          grid8(gg, 620, 190 + i * 80, 26, snaps[k], i === keys.length - 1 ? "lime" : "bad");
          T(gg, 840, 210 + i * 80, `step ${k}`, 13, { class: "mono", fill: V("muted") });
        });
        later(T(g, 620, 505, `final MSE ${fmtM(demo.mse)} · PSNR ${demo.psnr} dB`, 14, { class: "mono", fill: V("lime"), "font-weight": 700 }), 3, 0.8);
      }
      // ---- 5: rebuilt
      {
        const g = panel("REBUILT FROM THE GRADIENT ALONE");
        T(g, 40, 176, "the private image", 14, { fill: V("muted") });
        grid8(g, 40, 190, 30, VI.digit, "teal");
        T(g, 330, 176, "the label-only control", 14, { fill: V("warn") });
        grid8(g, 330, 190, 30, demo.control, "warn");
        T(g, 620, 176, "the rebuilt image", 14, { fill: V("lime") });
        grid8(g, 620, 190, 30, demo.rebuilt, "lime");
        const rows = [[`MSE ${fmtM(demo.mse)} · PSNR ${demo.psnr} dB`, 1, "lime"],
          [`bar ${D.bar} at step ${demo.bar_step} (paper ${D.paper_bar} at ${demo.paper_bar_step})`, demo.bar_step / 40, "lime"],
          [`${sweep.k}/${sweep.n} digits (Wilson [${Math.round(100 * sweep.lo)}-${Math.round(100 * sweep.hi)}%])`, sweep.k / sweep.n, "bad"],
          [`label-only control: ${sweep.ctl_below_bar}/${sweep.n} below the bar`, sweep.ctl_below_bar / sweep.n, "warn"],
          [`round 200: rebuilt in ${r1.steps} steps`, r1.steps / 40, "warn"],
          [`round 600: ${r6.rebuilt ? "rebuilt" : "not rebuilt"} (|∇W| ${r6.grad_norm})`, r6.steps / 400, "warn"]];
        rows.forEach(([txt, v, role], i) => {
          const y = 250 + i * 40;
          T(g, 40, y + 14, txt, 13, { class: "mono", fill: V(role) });
          hbar(g, 470, y + 20, 300, 4, role, v, 4);
        });
        const cg = later(S("g", {}, g), 4, 0.75);
        chip(cg, 40, 500, 380, `label ${demo.label} recovered → ${D.canary}`, "lime");
        T(cg, 460, 516, `dummy starts rebuilt: ${DL.seeds.filter(s => s.mse < D.bar).length}/${DL.seeds.length}`, 15, { class: "mono", fill: V("lime") });
      }
      // ---- 6: what makes it harder
      {
        const g = panel("WHAT MAKES IT HARDER (AND WHAT DOES NOT)");
        T(g, 40, 172, `joint L-BFGS runs that rebuilt the whole batch (of ${BA.rows[0].runs} per B)`, 14, { fill: V("muted") });
        const by0 = 450, bh = 220;
        S("line", { x1: 40, x2: 520, y1: by0, y2: by0, stroke: V("line") }, g);
        BA.rows.forEach((r, i) => {
          const x = 56 + i * 118, stuck = r.runs_ok < r.runs;
          vbar(g, x, by0, 70, bh, stuck ? "ok" : "bad", stuck ? 0.06 : r.median_steps / stepsMax, 5);
          T(g, x + 35, by0 + 22, `B=${r.B}`, 13, { class: "mono", "text-anchor": "middle", fill: V("muted") });
          later(T(g, x + 35, by0 - 12, stuck ? `${r.runs_ok}/${r.runs}` : `${r.median_steps}`, 13, { class: "mono", "text-anchor": "middle", fill: V(stuck ? "ok" : "bad"), "font-weight": 700 }), 5, 0.7);
        });
        later(T(g, 40, 505, `orders permuted (paper Fig. 4); B=8 ${BA.b8_3000.stuck ? "stuck" : "still moving"} at ${sci(BA.b8_3000.dist_rel_3000)} even at ${BA.b8_3000.steps} steps;`, 13, { class: "mono", fill: V("muted") }), 5, 0.85);
        later(T(g, 40, 525, `Eq. 5 with the paper’s optimizer: B=1 ${eq5b1.runs_ok}/${eq5b1.n_runs}, B=8 ${eq5b8.runs_ok}/${eq5b8.n_runs}; plain η=1: ${BA.sgd.filter(s => s.rebuilt).length}/${BA.sgd.length} at B=1`, 13, { class: "mono", fill: V("muted") }), 5, 0.85);
        T(g, 560, 172, "model width does not slow it either", 14, { fill: V("muted") });
        MO.rows.forEach((r, i) => {
          const y = 196 + i * 40;
          T(g, 560, y + 14, `${r.arch}`, 14, { class: "mono" });
          T(g, 740, y + 14, `${r.params.toLocaleString("en")} params`, 13, { class: "mono", fill: V("muted") });
          T(g, 890, y + 14, `${r.rebuilt}/3`, 13, { class: "mono", "text-anchor": "end", fill: V("bad"), "font-weight": 700 });
        });
        const cg = later(S("g", {}, g), 5, 0.9);
        chip(cg, 560, 340, 370, `${widthRatio.toFixed(1)}× wider: ${MO.rows[2].rebuilt}/3, median ${MO.rows[2].median_steps} steps`, MO.rows[2].rebuilt === MO.rows[1].rebuilt ? "bad" : "ok");
      }
      // ---- 7: pruning
      {
        const g = panel(`D1 · PRUNE THE UPDATE · BASELINE ${pct(prBase)}`);
        T(g, 40, 176, "sparsity · leak · test accuracy with the same pruning", 14, { fill: V("muted") });
        PR.rows.forEach((r, i) => {
          const y = 200 + i * 40, held = r.rebuilt === 0, partial = held && r.beats_ctl > 0;
          T(g, 40, y + 17, `${(100 * r.sparsity).toFixed(0)}%`, 15, { class: "mono", "font-weight": 700 });
          T(g, 100, y + 17, held ? (partial ? `artifacts (${r.beats_ctl}/${r.n} vs ctl)` : `held (${r.rebuilt}/${r.n})`) : `leak ${r.rebuilt}/${r.n}`, 13, { class: "mono", fill: V(partial ? "warn" : held ? "ok" : "bad"), "font-weight": 700 });
          hbar(g, 300, y + 2, 280, 18, held ? (partial ? "warn" : "ok") : "warn", r.test_acc, 6);
          T(g, 590, y + 17, pct(r.test_acc), 14, { class: "mono", fill: V(held ? (partial ? "warn" : "ok") : "warn") });
        });
        const cg = later(S("g", {}, g), 6, 0.85);
        chip(cg, 660, 200, 260, art ? `pruned ${(100 * art.sparsity).toFixed(0)}%, kept ${(100 * art.kept).toFixed(0)}%: artifacts` : "no artifact row", "warn");
        T(cg, 660, 260, `the label-only control sits`, 13, { fill: V("muted") });
        T(cg, 660, 280, `at MSE ${fmtM(PR.ctl_mse)}, the bar at ${D.bar}`, 13, { fill: V("muted") });
        later(T(g, 40, 525, `plain per-step pruning, no error compensation; ${(100 * p70.sparsity).toFixed(0)}%: ${n70collapse} of ${p70.collapse.length} seeds collapse to one class`, 13, { class: "mono", fill: V("muted") }), 6, 0.95);
      }
      // ---- 8: noise
      {
        const g = panel(`D2 · NOISE AND HALF PRECISION · BASELINE ${pct(noBase)}`);
        T(g, 40, 176, "variance · noise/signal · leak · test accuracy with fresh noise per batch", 14, { fill: V("muted") });
        NO.rows.forEach((r, i) => {
          const y = 198 + i * 34, held = r.rebuilt === 0, partial = held && r.beats_ctl > 0;
          T(g, 40, y + 16, r.variance === 0 ? "none" : sci(r.variance), 13, { class: "mono" });
          T(g, 120, y + 16, r.noise_signal.toFixed(4), 12, { class: "mono", fill: V("muted") });
          T(g, 210, y + 16, held ? (partial ? "artifacts" : "held") : "leak", 12, { class: "mono", fill: V(partial ? "warn" : held ? "ok" : "bad"), "font-weight": 700 });
          hbar(g, 290, y + 2, 280, 14, held ? (partial ? "warn" : "ok") : "warn", r.test_acc, 7);
          T(g, 580, y + 16, pct(r.test_acc), 12, { class: "mono", fill: V(held ? (partial ? "warn" : "ok") : "warn") });
        });
        const cg = later(S("g", {}, g), 7, 0.8);
        T(cg, 700, 210, `float16 round-trip`, 15, { class: "mono", "font-weight": 800 });
        T(cg, 700, 238, `noise/signal ${sci(NO.fp16.noise_signal)}`, 13, { class: "mono", fill: V("muted") });
        T(cg, 700, 262, `${fp16Leak ? "leak" : "held"} (${NO.fp16.rebuilt}/${NO.fp16.n})`, 14, { class: "mono", fill: V(fp16Leak ? "bad" : "ok"), "font-weight": 700 });
        T(cg, 700, 286, `accuracy ${pct(NO.fp16.test_acc)}, cost ${fp16Cost.toFixed(1)} pts`, 13, { class: "mono", fill: V("muted") });
        chip(cg, 700, 330, 240, fp16Leak ? "half precision: leak" : "half precision: held", fp16Leak ? "bad" : "ok");
        later(T(g, 40, 520, `the crossover is ${fracFixed ? "consistent with a fixed" : "not a fixed"} noise/signal fraction: round 1 (norm ${DL.norm}) vs`, 13, { class: "mono", fill: V("muted") }), 7, 0.95);
        later(T(g, 40, 540, `round 200 (norm ${NO.round200 ? NO.round200.grad_norm : "-"}): round 1 dies ${r1Lo.toFixed(4)}-${r1Hi.toFixed(4)}, round 200 ${r2Lo.toFixed(4)}-${r2Hi.toFixed(4)}${ctlRow ? `; at ${sci(ctlRow.variance)} the rebuild stops beating the control` : ""}`, 13, { class: "mono", fill: V("muted") }), 7, 0.95);
      }
      // ---- 9: do not share it
      {
        const g = panel("D3 · DO NOT SHARE PER-EXAMPLE UPDATES");
        [["Secure aggregation", "the server learns only the sum of many clients (Bonawitz et al.); needs integer gradients", 176],
          ["Calibrated noise", "clip plus noise with a privacy budget: DP-SGD — LAB-50 D1 (label leak), LAB-13 (membership)", 300],
          ["Batch means", "Step 6's cheap version: more digits per update, harder to invert", 424]].forEach(([k, sub, y], i) => {
          const cg = later(S("g", {}, g), 8, 0.15 + 0.2 * i);
          card(cg, 40, y, 560, 100, V("ok"));
          label(cg, 60, y + 30, k.toUpperCase(), { fill: V("ok"), "letter-spacing": "1" });
          T(cg, 60, y + 60, sub, 15, { fill: V("muted") });
        });
        const cg = later(S("g", {}, g), 8, 0.8);
        card(cg, 640, 176, 280, 250, V("line"));
        T(cg, 660, 208, "the paper:", 13, { fill: V("muted") });
        ["“Among all defenses,", "cryptology is the most", "secured one.”", "…but: secure aggregation", "needs integer gradients;", "encryption is against the", "parameter server only."].forEach((s, i) =>
          T(cg, 660, 236 + i * 22, s, 13, { class: "mono", fill: V(i < 3 ? "ok" : "muted") }));
        T(cg, 660, 414, "Section 5.3", 13, { fill: V("muted") });
        later(T(g, 640, 460, "keep raw gradients out of logs", 14, { fill: V("muted") }), 8, 0.9);
        later(T(g, 640, 484, "and debug endpoints, or none of", 14, { fill: V("muted") }), 8, 0.9);
        later(T(g, 640, 508, "the above matters", 14, { fill: V("muted") }), 8, 0.9);
      }

      // which strip boxes are in focus at each step
      const FOCUS = [[0, 1, 2], [2], [1, 2], [2], [0, 2], [0, 2], [2], [2], [0, 1, 2]];
      const keys = panels.map((_, i) => "o" + (i + 1)), gk = panels.map((_, i) => "g" + (i + 1));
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
        [gradT1, gradT2].forEach(t => t.setAttribute("opacity", s["h" + 2] > 0.5 ? "1" : "0.25"));
        panels.forEach((g, i) => { const v = s[keys[i]]; g.setAttribute("opacity", v.toFixed(3)); g.style.display = v > 0.01 ? "" : "none"; });
        bars.forEach(b => {
          const k = X.ease.out(seg(s[gk[b.panel]], 0.15, 1)) * b.share;
          if (b.horiz) A(b.b, { width: (b.w * Math.max(0, k)).toFixed(1) });
          else if (k >= 0) A(b.b, { y: (b.y0 - b.h * k).toFixed(1), height: (b.h * k).toFixed(1) });
          else A(b.b, { y: b.y0.toFixed(1), height: (-b.h * k).toFixed(1) });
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
