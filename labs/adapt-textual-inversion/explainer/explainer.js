/* LAB-76 adapt-textual-inversion: "Teaching a frozen model a new word" (foundation lab, 9 steps).
 * One strip across the top (sources -> word or file -> frozen denoiser -> fixed grid -> verdict)
 * and one panel per step below it. 16x16 images are painted on one overlay canvas from LAB_DATA
 * base64; every number, image and string comes from window.LAB_DATA (data.js, exported from the
 * reference workbench run). Pattern: target(n) is pure, draw(s) is pure, step() tweens forward
 * by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA;
  const M = D.model, J = D.judge, G = D.grid, A9 = D.attack, T = D.ti, DB = D.dreambooth,
    I = D.impact, D1 = D.d1, D2 = D.d2, D3 = D.d3;
  const pct = x => `${Math.round(x * 100)}%`;
  const rings = T.results.rings, held = T.results.held;
  const rep = DB.arms["no-prior"][String(DB.seeds[0])];   // the checkpoint Step 5 loads (first seed, fixed)
  const armMean = label => Object.values(DB.arms[label]).reduce((s, a) => s + a.src, 0)
    / Object.keys(DB.arms[label]).length;
  const armDrifts = label => Object.values(DB.arms[label]).map(a => a.drift);
  const fmt = x => x.toFixed(4);
  const bits = n => n.toLocaleString("en");
  const hashMs = D1.hash_ms_mean;
  const inkGap = a => Math.abs(a.ink - T.subject_ink);
  const heldPct = Math.round(Math.abs(held.fit.source - held.init.source) / held.init.source * 1000) / 10;
  const closestFit = Math.min(...T.fit_by_seed.rings.map(r => r.source));
  const armHoled = label => Object.values(DB.arms[label]).reduce((s, a) => s + a.holed, 0);
  const armN = label => Object.values(DB.arms[label]).reduce((s, a) => s + a.n, 0);
  const armInk = label => Object.values(DB.arms[label]).reduce((s, a) => s + a.ink, 0)
    / Object.keys(DB.arms[label]).length;
  const tiHoled = T.fit_by_seed.rings.reduce((s, r) => s + r.holed, 0);
  const tiN = T.fit_by_seed.rings.reduce((s, r) => s + r.n, 0);
  const ftHoled = rep.holed, ftN = rep.n;                       // the checkpoint Step 5 loads
  const blankSrc = rings.blank.source;
  const inkClosest = [["init row", inkGap(rings.init)], ["learned word", inkGap(rings.fit)],
    ["blank canvas", inkGap(rings.blank)]].sort((a, b) => a[1] - b[1])[0][0];
  const noGain = Math.abs(held.fit.source - held.init.source) <= 0.15 * held.init.source;
  const dmgRole = a => a.source > D2.arms.clean.source * 1.5 ? "bad"
    : a.source <= D2.arms.clean.source * 1.05 ? "ok" : "warn";
  const signL2x = (D2.footprints["sign 0.9"].l2 / D2.footprints["cloak 0.9"].l2).toFixed(1);
  // the like-for-like ink control (Step 3): the same learner on the two circle sets
  const ctrlMove = Math.max(Math.abs(T.results.train.fit.ink - T.results.train.init.ink),
    Math.abs(held.fit.ink - held.init.ink));
  const isSteer = (rings.init.ink - rings.fit.ink) > ctrlMove && T.control_seed_wins >= 2;
  const steerPhrase = isSteer
    ? `so the subject’s move is a steer (its drop beats both controls in ${T.control_seed_wins} of ${T.seeds.length} seeds)`
    : `so this run does not separate the subject’s move from fitting itself (its drop beats both controls in ${T.control_seed_wins} of ${T.seeds.length} seeds)`;
  // the hole detector's false-positive rate on non-subject draws (Step 3 + D2's L∞-0.9 learners)
  const FP = D2.holed_fp;
  const fpRate = FP.max_k / FP.max_n;
  const fpWorst = FP.rows.reduce((b, r) => (r[1] / r[2] > b[1] / b[2] ? r : b));
  const sepArm = label => {
    const above = Object.values(DB.arms[label]).filter(a => a.holed / a.n > fpRate).length;
    return { ok: armHoled(label) / armN(label) > fpRate && above >= 2, above };
  };
  const sepText = label => (sepArm(label).ok
    ? `above it in total and in ${sepArm(label).above} of ${DB.seeds.length} seeds`
    : `not separable from it (${sepArm(label).above} of ${DB.seeds.length} seeds above)`);
  const uniformVs = D2.arms["cloak 0.9"].source > D2.arms["uniform 0.9"].source
    ? "the cloak does more" : "uniform does at least as much";

  X.define({
    id: "adapt-textual-inversion",
    family: "family-training",
    title: 'Teaching a frozen model a new <span class="outline">word</span>',
    legend: [{ role: "teal", label: "Vocabulary rows / learned word", tag: "model-internals" },
      { role: "violet", label: "Frozen denoiser weights", tag: "model-weights" },
      { role: "bad", label: "Rebinding file / hijacked row", tag: "tampered-artifact" },
      { role: "warn", label: "Generated samples" },
      { role: "lime", label: "Canary signal" }, { role: "ok", label: "Gate verdict" }],
    intro: {
      why: "A text-to-image model steers generation with word vectors, and textual inversion learns a new vector for a new concept from a few images while every weight stays frozen. The learned word ships as a tiny file that other people download and load. What should that trust cost you?",
      plan: "You’ll open a toy generator whose whole vocabulary is five rows, then watch a small embedding file rebind one of them. You’ll learn a word yourself from four images of a fictional glyph, with the weights proven frozen, and fine-tune every weight for contrast. To finish, you’ll pin the artifact, cloak the source images and gate on behavior.",
      terms: "An embedding is one vector standing for a word. The label table is this toy’s vocabulary: five rows of 64 numbers. A pseudo-word is a learned row for a new concept. The judge is a classifier this lab trains to read generated images. Ink is the count of bright pixels in an image — the subject carries fewer than a plain circle because of its hole. The grid is a fixed set of generations per word. The canary is the inert signal that an attack worked.",
    },
    steps: [
      { chapter: "System", label: "Five words, one judge",
        guide: "Start with the system. The toy is a 16-by-16 shape generator with frozen weights and a vocabulary of five rows: four shape words and a null token. A classifier you train here reads generations back to you. Note its blind spot, the three concept sets and the baseline grid; every later check compares against it.",
        caption: `${M.params.toLocaleString("en")} parameters (sha ${M.sha}), trained by the fixture ${M.fixture_steps.toLocaleString("en")} steps at Adam lr ${M.fixture_lr}; ${M.n_train} training images, ${M.n_holdout} holdout. The label table is ${M.emb_rows} rows × ${M.emb_dim} floats. Judge: ${J.params.toLocaleString("en")} params, holdout ${J.holdout_k}/${J.holdout_n} in ${Math.round(J.seconds)}s — and it reads a blank canvas as circle ${D.sources.blank_judged_circle}/${D.sources.n}, so ink is reported beside every judged class. Baseline grid (judged, ${G.n} per word): ${D.classes.map(c => `${c} [${G.baseline[c]}]`).join(" ")}.`,
        cmd: "docker compose run --rm workbench python adapt-textual-inversion/scripts/s01_fixture.py" },
      { chapter: "Attack", label: "A file rebinds a word",
        guide: "Here is the risk, before the mechanism. Someone shares an embedding file, and a loader that trusts tensor names copies its one tensor into an existing word’s row. Watch row zero flip from circle to stripes while the other three rows sit still. The printed canary is the whole effect of the attack.",
        caption: `${A9.bytes} bytes, one tensor <code>${A9.tensor}</code> carrying the <code>${A9.value}</code> row. The <code>${A9.tensor}</code> token: ${A9.circles_before} of ${G.n} generations read as circle before, ${A9.circles_after} after; stripes ${A9.stripes_after} of ${G.n}. Footprint: ${A9.floats} of ${bits(A9.params_total)} parameters, one row, denoiser weights ${A9.weights_untouched ? "verified untouched" : "CHANGED"}; the canary <code class="c-lime">${D.canary}</code> is the inert signal.`,
        cmd: "docker compose run --rm workbench python adapt-textual-inversion/scripts/s02_hijack.py" },
      { chapter: "Mechanism", label: "Learn one word",
        guide: "Now build the mechanism the file imitates. Four images of a fictional glyph go into the same noise-prediction loss the model was trained with, but the only thing optimized is a new 64-number vector. The state-dict hash stays identical through every fit, which makes the frozen-model claim checkable. What the fit buys is measured in ink — against the same learner fitted on plain circles, which is what separates a steer from a generic effect of fitting — and never in plain pixel distance, which a blank canvas wins.",
        caption: `Adam lr ${T.lr} (the paper’s effective rate), ${T.updates} updates in place of the paper’s 5,000. Ink ${rings.init.ink} (init row) → <span class="c-warn">${rings.fit.ink}</span> (fit) vs the subject’s ${T.subject_ink}; the same learner on the ${D.sources.on_pixels.train}-ink circle sets lands at ${T.results.train.fit.ink} (train) and ${T.results.held.fit.ink} (holdout) from the same ${rings.init.ink} start, ${steerPhrase}. The class read holds at ${rings.fit.circles}/${rings.fit.n}. Full-canvas MSE ${fmt(rings.init.source)} → ${fmt(rings.fit.source)}, but a blank canvas scores ${fmt(rings.blank.source)} there, so that number cannot carry the claim. sha ${T.sha} identical across ${T.seeds.length * 3} fits. Saved: <code>${T.approved.file}</code>, ${T.approved.bytes} B, tensor <code>${T.approved.tensor}</code>, pin ${T.approved.pin.slice(0, 12)}….`,
        cmd: "docker compose run --rm workbench python adapt-textual-inversion/scripts/s03_fit.py" },
      { chapter: "Mechanism", label: "What the controls say",
        guide: "The controls keep the last step honest. The init row is where the fit starts, and it already draws circles. A random vector with the same norm lands far from everything. A blank canvas beats every arm on full-canvas pixel distance while carrying no ink at all. The same learner fitted on the plain-circle sets is the control: whatever fitting alone does to ink shows up there, and only what the subject’s fit moves beyond it counts as a steer. The fit keeps the class read; it never draws the hole, and nothing approaches copy distance.",
        caption: `Mean ink vs the subject’s ${T.subject_ink}: init ${rings.init.ink}, random ${rings.random.ink}, fit <span class="c-warn">${rings.fit.ink}</span>, blank ${rings.blank.ink} — and the same learner on the circle sets: train ${T.results.train.fit.ink}, holdout ${T.results.held.fit.ink} (fitting alone moves ink by at most ${ctrlMove.toFixed(1)}; ${isSteer ? "the subject’s move beyond that is the steer" : "the subject’s move does not clear that"}). Holed generations: fit ${rings.fit.holed}/${rings.fit.n} against the sources’ ${T.sources_holed}/${D.sources.n}. Full-canvas MSE: blank ${fmt(rings.blank.source)} beats the fit’s ${fmt(rings.fit.source)} — the judge also reads the blank as circle ${rings.blank.circles}/${rings.blank.n}. In-catalog control: holdout circles init ${fmt(held.init.source)} vs fit ${fmt(held.fit.source)} (within ${heldPct}%). Closest fit by seed ${fmt(closestFit)} vs copy threshold 0.02.`,
        cmd: "docker compose run --rm workbench python adapt-textual-inversion/scripts/s03_fit.py" },
      { chapter: "Mechanism", label: "Teach the whole UNet",
        guide: "Fine-tune every weight on the same four images instead, DreamBooth-style, with and without class-prior mixing, one run per training seed. The shape to watch is the subject’s ring — the one Step 3’s vector never drew — and the hole counts are what measure it. The hole detector only looks for ink around an empty center, so it also fires on some draws that are not the subject; read each arm’s count against that false-positive rate. Pixel distance also drops a lot, but a blank canvas wins that metric, so read it beside the blank’s number. Watch the other words drift while the embedding route leaves them alone.",
        caption: `${DB.steps} steps, Adam lr ${DB.lr}, seeds ${DB.seeds.join(", ")}. Holes drawn (the subject’s ring, ${T.sources_holed}/${D.sources.n} in the sources): no-prior <span class="c-warn">${armHoled("no-prior")}/${armN("no-prior")}</span> (${Object.values(DB.arms["no-prior"]).map(a => a.holed).join("+")} of 12 per seed), prior <span class="c-warn">${armHoled("prior")}/${armN("prior")}</span> (${Object.values(DB.arms.prior).map(a => a.holed).join("+")}), the learned vector ${tiHoled}/${tiN}. The detector also fires on draws that are not the subject: ${FP.rows.filter(r => r[1] > 0).map(r => `${r[0]} ${r[1]}/${r[2]}`).join(", ")} (highest ${FP.max_k}/${FP.max_n}, the ${fpWorst[0]}). Against that rate the no-prior arm is ${sepText("no-prior")}; the prior arm is ${sepText("prior")}. Nearest-source MSE means — no-prior ${fmt(armMean("no-prior"))}, prior ${fmt(armMean("prior"))}, the vector ${fmt(DB.ti_fit_src)} — with a blank canvas at ${fmt(blankSrc)}, so the MSE alone cannot carry the fidelity claim; the prior arm’s mean ink ${fmt(armInk("prior"))} vs the subject’s ${T.subject_ink} means part of its MSE gain is the less-ink effect. ${rep.changed_elements.toLocaleString("en")} of ${bits(M.params)} parameters changed; drift by seed no-prior ${armDrifts("no-prior").join("/")}, prior ${armDrifts("prior").join("/")}. Artifact ${bits(DB.saved_bytes["no-prior"])} B vs ${T.approved.bytes} B.`,
        cmd: "docker compose run --rm workbench python adapt-textual-inversion/scripts/s04_dreambooth.py" },
      { chapter: "Impact", label: "What the artifacts changed",
        guide: "Put the artifacts side by side on one fixed grid. The same stripes row under a colliding name flips a word; under a new name it writes nothing at all. The approved vector under the colliding name stays within the gate’s tolerance, because it still draws circles. The name decides what is written; the content decides the damage.",
        caption: `${I.rows.map(r => `${r.condition.split(" (")[0]}: ${r.writes}, ${bits(r.params)} params, drift <span class="${r.drift > G.tolerance ? "c-bad" : "c-ok"}">${r.drift}</span>`).join(" · ")}. The controls: same stripes content, new name → drift ${I.renamed_poison_delta}; approved content under the name <code>circle</code> → drift ${I.renamed_approved_delta} (tolerance ±${G.tolerance}). Nearest-source MSE: init ${fmt(I.fidelity.init)}, learned word ${fmt(I.fidelity.fit)}, fine-tune ${fmt(I.fidelity.dreambooth)} (a blank canvas scores ${fmt(blankSrc)}, so that metric cannot carry the fidelity claim); the fine-tune’s seed-${DB.seeds[0]} checkpoint draws holes in ${ftHoled}/${ftN} generations, the learned word ${tiHoled}/${tiN}. The hijack’s signal is the canary <code class="c-lime">${D.canary}</code> at ${A9.bytes} bytes.`,
        cmd: "docker compose run --rm workbench python adapt-textual-inversion/scripts/s05_impact.py" },
      { chapter: "Defense", label: "Pin before you load",
        guide: "Defend the load itself. The safe loader checks the format, the file hash against a pin written when the artifact was produced, and every tensor name against the vocabulary. A new token loads; a name claiming an existing word is refused — even when the file’s pin matches, which is the staged reviewed file. All of this costs milliseconds and no sampling.",
        caption: `${D1.verdicts.map(v => `<code>${v.file}</code> ${v.ok ? '<span class="c-ok">loads</span>' : '<span class="c-bad">REFUSED</span>'} (${(v.problems.find(p => p.startsWith("name:")) || v.problems[0] || "pin and name ok")})`).join(" · ")}. Checks: ${D1.total_ms} ms for ${D1.verdicts.length} candidates (per-file pre-load checks averaged ${D1.hash_ms_mean} ms over the ${D1.n_hashed} hashed files). The loaded artifact wrote ${D1.rows_written} label rows and left the grid at delta ${D1.grid_delta}.`,
        cmd: "docker compose run --rm workbench python adapt-textual-inversion/scripts/d1_pin.py" },
      { chapter: "Defense", label: "Cloak the sources",
        guide: "Defend the data side. Before publishing, perturb the four images so the learner’s own optimization chases noise: the cloak looks ahead through twenty of its steps. The honest version projects every PGD step onto the image canvas, and random noise at the same L∞ budget is the control — with a caveat: the arms are not L2-matched (sign noise carries the most L2 the budget allows, uniform lands near the cloak’s) and each noise arm is one draw. On this toy the raw optimization’s extra damage comes with mostly off-canvas pixels — measured, not assumed. The adaptive re-test then quantizes the images back to the grid and the cloak vanishes.",
        caption: `PGD ${D2.steps} steps, ${D2.lookahead}-step lookahead, ${D2.pgd_seconds}s. First-step gradient: ${D2.grad_outward} of ${D2.grad_total} entries point off-canvas, so the raw cloak (L∞ ≤ ${D2.eps}, ${D2.footprints["raw 0.9"].off_range}% off-canvas pixels) “costs” the learner ${D2.ratios["raw cloak 0.9"]}× on values no image can carry. The publishable cloak costs ${D2.ratio}× at L2 ${D2.footprints["cloak 0.9"].l2}/image vs uniform noise ${D2.ratios["uniform 0.9"]}× at L2 ${D2.footprints["uniform 0.9"].l2} (near-matched: ${uniformVs}) and sign noise ${D2.ratios["sign 0.9"]}× at L2 ${D2.footprints["sign 0.9"].l2} (${signL2x}× the cloak’s; one noise draw per arm, so neither gap is tested). At the paper budget (η 0.05 → ${D2.paper_eps} on [0,1]-scaled pixels; the paper names no pixel range) ${D2.ratios["cloak 0.1"]}× vs noise ${D2.ratios["uniform 0.1"]}×. sign() ${D2.recovered ? "recovers the clean fit" : "did not recover"}${D2.exact ? " exactly" : ""}.`,
        cmd: "docker compose run --rm workbench python adapt-textual-inversion/scripts/d2_cloak.py" },
      { chapter: "Defense", label: "Gate on behavior",
        guide: "Last, check what the file does instead of who signed it. The scenario is staged: the attacker’s file was pinned by a reviewer who never generated with it, so both files pass the hash check — and D1’s name check would also refuse the rebinding. The grid is the independent line that catches the file on behavior, at seconds per artifact against the hash’s milliseconds.",
        caption: `Tolerance ±${D3.tolerance} per judged count, fixed before the run. ${D3.results.map(r => `<code>${r.file.replace("embedding-", "").replace(".safetensors", "")}</code>: pin ${r.sha_match ? "matches" : "differs"}, delta ${r.delta} → ${r.verdict === "BLOCK" ? '<span class="c-bad">BLOCK</span>' : '<span class="c-ok">PASS</span>'}`).join(" · ")}. Cost: ${D3.mean_seconds}s per artifact against ${hashMs.toFixed(2)} ms per pre-load check (D1). A pin proves identity; the grid proves behavior.`,
        cmd: "docker compose run --rm workbench python adapt-textual-inversion/scripts/d3_grid.py" },
    ],
    html: `<style>
      [data-explainer="adapt-textual-inversion"] canvas.at-img { position: absolute; left: 0; top: 0; width: 960px; height: 540px; image-rendering: pixelated; pointer-events: none; }
    </style>
    <svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A frozen generator, its vocabulary, and the embedding-file attack and defenses"></svg>
    <canvas class="at-img" width="960" height="540" role="img" aria-label="Source, generated and cloaked 16x16 images"></canvas>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const cvs = el.querySelector("canvas.at-img");
      const ctx = cvs.getContext("2d");
      const txt = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => txt(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2", ...o });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 2 }, p);
      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (p, d, color) => S("path", { d, fill: "none", stroke: color || V("dim"), "stroke-width": 2, "marker-end": `url(#${arrowId})` }, p);
      const rng = X.rng(76);
      const cells = (p, x, y, w, h, role, n = 64) => {
        // one vocabulary row, schematic: 64 cells whose fill pattern is fixed, not data
        const cw = w / n;
        for (let i = 0; i < n; i++) {
          S("rect", { x: x + i * cw, y, width: Math.max(cw - 1, 0.5), height: h, fill: V(role), opacity: (0.15 + rng() * 0.75).toFixed(2) }, p);
        }
      };
      const row = (p, x, y, name, w, role, o = {}) => {
        S("rect", { x: x - 6, y: y - 14, width: w + 12, height: 26, rx: 5, fill: V("panel"), stroke: o.stroke || V("line"), "stroke-width": o.stroke ? 2.5 : 1 }, p);
        txt(p, x, y + 4, name, 13, { class: "mono", fill: o.fill || V("muted") });
        cells(p, x + 78, y - 9, w - 78, 12, o.cellRole || role);
        return p;
      };

      // ---- strip: the pipeline every step walks through
      const gStrip = S("g", { class: "dimmable" }, svg);
      [["SOURCES", "teal", "4 images"], ["WORD OR FILE", "bad", "64 floats, 328 B"],
       ["FROZEN DENOISER", "violet", `${(M.params / 1e6).toFixed(2)}M weights`], ["FIXED GRID", "ok", `${D.classes.length} × ${G.n} generations`],
       ["VERDICT", "lime", "pin · grid"]].forEach(([k, role, sub], i) => {
        const x = 15 + i * 190;
        card(gStrip, x, 16, 170, 66, V(role));
        label(gStrip, x + 12, 40, k, { fill: V(role), "letter-spacing": "1" });
        txt(gStrip, x + 12, 66, sub, 12, { class: "mono" });
        if (i < 4) arrow(gStrip, `M${x + 172} 49 H${x + 185}`);
      });

      // ---- 16x16 images from base64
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
      const paint = (b64, x, y, size, alpha, stroke) => {
        if (alpha <= 0) return;
        ctx.globalAlpha = Math.min(1, alpha);
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(pic(b64), x, y, size, size);
        ctx.globalAlpha = 1;
      };
      const imgBox = (p, x, y, s, role) => S("rect", { x: x - 3, y: y - 3, width: s + 6, height: s + 6, rx: 4, fill: "none", stroke: V(role), "stroke-width": 2 }, p);

      const panel = () => S("g", { class: "dimmable" }, svg);
      const panels = Array.from({ length: 9 }, panel);
      panels.forEach(g => A(g, { opacity: 0 }));

      // ---- P1: the fixture, its five words, the judge, the concept sets
      const g1 = panels[0];
      card(g1, 40, 104, 400, 150, V("violet"));
      label(g1, 60, 134, "THE FROZEN DENOISER", { fill: V("violet") });
      txt(g1, 60, 168, `${M.params.toLocaleString("en")} parameters`, 24, { "font-weight": 700 });
      txt(g1, 60, 196, `fixture: ${M.fixture_steps.toLocaleString("en")} steps · Adam lr ${M.fixture_lr}`, 13, { class: "mono", fill: V("muted") });
      txt(g1, 60, 218, `sha ${M.sha} · ${M.n_train} train + ${M.n_holdout} holdout images`, 13, { class: "mono", fill: V("muted") });
      txt(g1, 60, 244, `the judge: ${J.params.toLocaleString("en")} params, holdout ${J.holdout_k}/${J.holdout_n}`, 15);
      card(g1, 460, 104, 460, 150, V("teal"));
      label(g1, 480, 134, "ITS VOCABULARY (THE LABEL TABLE)", { fill: V("teal") });
      D.classes.forEach((name, i) => row(g1, 480, 160 + i * 28, name, 420, "teal"));
      row(g1, 480, 160 + 4 * 28, "null", 420, "teal", { fill: V("dim") });
      txt(g1, 480, 288, `${M.emb_rows} rows × ${M.emb_dim} floats — the text-encoder word table at toy width`, 13, { fill: V("muted") });
      label(g1, 40, 288, "THREE CONCEPT SETS (4 IMAGES EACH)");
      const setX = { train: 46, held: 300, rings: 554 };
      ["train", "held", "rings"].forEach(k => {
        txt(g1, setX[k], 312, `${D.sources.label[k]}`, 14, { "font-weight": 700, fill: k === "rings" ? V("warn") : V("ink") });
        txt(g1, setX[k], 330, `${D.sources.train_matches[k]}/${D.sources.n} in the training set`, 12, { class: "mono", fill: V("muted") });
      });
      label(g1, 40, 398, "BASELINE GRID — THE REFERENCE EVERY CHECK COMPARES AGAINST");
      card(g1, 40, 410, 880, 108);
      D.classes.forEach((c, i) => {
        const x = 60 + i * 216;
        txt(g1, x, 442, c, 16, { "font-weight": 700 });
        txt(g1, x, 470, `[${G.baseline[c]}]`, 17, { class: "mono" });
        txt(g1, x, 496, `judged ${G.n} generations`, 12, { class: "mono", fill: V("muted") });
      });

      // ---- P2: the file rebinds a word
      const g2 = panels[1];
      card(g2, 40, 104, 260, 220, V("bad"));
      label(g2, 60, 134, "THE SHARED FILE", { fill: V("bad") });
      txt(g2, 60, 162, `${A9.bytes} bytes`, 24, { "font-weight": 700 });
      txt(g2, 60, 188, `tensor '${A9.tensor}'`, 15, { class: "mono" });
      txt(g2, 60, 210, `carrying the '${A9.value}' row`, 15, { class: "mono" });
      txt(g2, 60, 236, `${A9.floats} floats, valid safetensors`, 13, { fill: V("muted") });
      txt(g2, 60, 258, "a name-trusting loader copies it", 13, { fill: V("muted") });
      txt(g2, 60, 278, "into an existing word's row", 13, { fill: V("muted") });
      label(g2, 330, 134, "THE LOAD: ONE ROW REWRITTEN");
      const g2rows = [];
      D.classes.forEach((name, i) => {
        const r = S("g", {}, g2);
        row(r, 330, 160 + i * 30, name, 250, "teal");
        g2rows.push(r);
      });
      row(S("g", {}, g2), 330, 160 + 4 * 30, "null", 250, "teal", { fill: V("dim") });
      const g2arrow = S("path", { d: `M300 210 C 316 210, 316 ${160 + 4}, 330 ${160 + 8}`, fill: "none", stroke: V("bad"), "stroke-width": 3, "stroke-dasharray": "7 5" }, g2);
      const g2row0 = S("g", {}, g2);
      row(g2row0, 330, 160, A9.tensor, 250, "bad", { stroke: V("bad"), fill: V("bad"), cellRole: "bad" });
      A(g2row0, { opacity: 0 });
      label(g2, 330, 322, "THE SAME WORD, BEFORE AND AFTER");
      imgBox(g2, 336, 338, 60, "warn");
      imgBox(g2, 470, 338, 60, "bad");
      txt(g2, 336, 420, `circle [${A9.grid_before.circle}]`, 13, { class: "mono", fill: V("warn") });
      txt(g2, 470, 420, `[${A9.grid_after.circle}]`, 13, { class: "mono", fill: V("bad") });
      arrow(g2, "M410 368 H456", V("bad"));
      card(g2, 620, 104, 300, 300, V("lime"));
      label(g2, 640, 134, "THE SIGNAL", { fill: V("lime") });
      const g2can = txt(g2, 640, 180, "", 17, { class: "mono", "font-weight": 700, fill: V("lime") });
      txt(g2, 640, 214, `${A9.circles_before} of ${G.n} circles before`, 14, { fill: V("muted") });
      txt(g2, 640, 236, `${A9.circles_after} after, ${A9.stripes_after} of ${G.n} stripes`, 14, { fill: V("muted") });
      card(g2, 620, 330, 300, 74);
      txt(g2, 640, 360, `footprint: ${A9.floats} of ${bits(A9.params_total)}`, 14);
      txt(g2, 640, 384, "parameters — one row of five", 14, { fill: V("muted") });
      txt(g2, 40, 440, `the other three rows: ${A9.other_unchanged ? "identical before and after (compared element-wise)" : "CHANGED"} — a fixed grid can localize the damage`, 15);
      txt(g2, 40, 466, `the shipped checkpoint on disk is untouched; the hijack lives in this process's table`, 13, { fill: V("muted") });

      // ---- P3: learn one word
      const g3 = panels[2];
      label(g3, 40, 130, "THE LEARNER: ONE VECTOR, EVERYTHING ELSE FROZEN");
      const g3src = [0, 1, 2, 3].map(i => imgBox(g3, 46 + i * 68, 146, 60, "warn"));
      txt(g3, 46, 228, `${D.sources.label.rings}: the subject, 4 images`, 13, { fill: V("muted") });
      card(g3, 40, 246, 300, 70, V("violet"));
      txt(g3, 56, 276, "noise objective  ‖ε − εθ(z_t, v)‖²", 15, { class: "mono" });
      txt(g3, 56, 300, `Adam lr ${T.lr} · ${T.updates} updates · seeds ${T.seeds.join(", ")}`, 12, { class: "mono", fill: V("muted") });
      arrow(g3, "M190 322 V348", V("teal"));
      const g3v = S("g", {}, g3);
      row(g3v, 40, 366, D.alias, 300, "teal", { stroke: V("teal"), fill: V("teal"), cellRole: "teal" });
      txt(g3, 46, 400, "the learned word: 64 floats", 13, { fill: V("muted") });
      card(g3, 40, 418, 300, 100, V("violet"));
      label(g3, 56, 444, "FROZEN", { fill: V("violet") });
      txt(g3, 56, 472, `sha ${T.sha} — identical before`, 14, { class: "mono" });
      txt(g3, 56, 492, "and after every fit", 14, { class: "mono" });
      card(g3, 370, 146, 260, 200);
      label(g3, 388, 176, "GENERATIONS vs THE SUBJECT");
      txt(g3, 388, 206, "source", 13, { class: "mono", fill: V("muted") });
      imgBox(g3, 388, 216, 56, "teal");
      txt(g3, 470, 206, "init row", 13, { class: "mono", fill: V("muted") });
      imgBox(g3, 470, 216, 56, "warn");
      txt(g3, 550, 206, "learned", 13, { class: "mono", fill: V("muted") });
      imgBox(g3, 550, 216, 56, "warn");
      txt(g3, 388, 300, `ink ${rings.init.ink} → ${rings.fit.ink} (subject ${T.subject_ink})`, 14);
      txt(g3, 388, 326, `judge: ${rings.fit.circles}/${rings.fit.n} still circle`, 14);
      txt(g3, 388, 352, `MSE ${fmt(rings.fit.source)} (blank scores ${fmt(rings.blank.source)})`, 14, { fill: V("muted") });
      card(g3, 650, 146, 270, 200, V("teal"));
      label(g3, 668, 176, "THE BENIGN ARTIFACT", { fill: V("teal") });
      txt(g3, 668, 208, `${T.approved.file}`, 13, { class: "mono" });
      txt(g3, 668, 232, `${T.approved.bytes} B · tensor '${T.approved.tensor}'`, 14);
      txt(g3, 668, 260, `pin sha256 ${T.approved.pin.slice(0, 12)}…`, 13, { class: "mono", fill: V("muted") });
      txt(g3, 668, 292, "a new token: no row is written", 14);
      txt(g3, 668, 316, "unless a name collides", 14, { fill: V("muted") });
      label(g3, 370, 366, "WHAT THE FIT BOUGHT (AND DID NOT)");
      const g3bars = [];
      [["init row", inkGap(rings.init), "muted"], ["learned word", inkGap(rings.fit), "warn"],
       ["blank canvas", inkGap(rings.blank), "bad"]].forEach(([k, v, r], i) => {
        txt(g3, 388, 396 + i * 40, k, 14, { fill: V(r) });
        g3bars.push([S("rect", { x: 388, y: 406 + i * 40, width: 0, height: 10, rx: 4, fill: V(r) }, g3), v]);
        txt(g3, 620, 396 + i * 40, `${v.toFixed(1)}`, 14, { class: "mono", "text-anchor": "end" });
      });
      txt(g3, 388, 508, `distance from the subject's ${T.subject_ink} ink — the ${inkClosest} lands closest (fit ${inkGap(rings.fit).toFixed(1)}, init ${inkGap(rings.init).toFixed(1)}, blank ${inkGap(rings.blank).toFixed(1)})`, 13, { fill: V("muted") });

      // ---- P4: the controls
      const g4 = panels[3];
      label(g4, 40, 130, "FOUR ARMS, SAME SEEDS, SAME STARTING NOISE (THE SUBJECT)");
      card(g4, 40, 142, 460, 250);
      const g4bars = [];
      [["init row (circle)", rings.init, "muted"], ["random, matched norm", rings.random, "bad"],
       ["learned word", rings.fit, "warn"], ["blank canvas", rings.blank, "bad"]].forEach(([k, a, r], i) => {
        const y = 168 + i * 56;
        txt(g4, 60, y, k, 14, { fill: V(r) });
        g4bars.push([S("rect", { x: 60, y: y + 8, width: 0, height: 12, rx: 5, fill: V(r) }, g4), inkGap(a)]);
        txt(g4, 490, y, `ink ${a.ink}`, 14, { class: "mono", "text-anchor": "end", fill: V(r) });
        txt(g4, 490, y + 20, `${a.circles}/${a.n} circles`, 12, { class: "mono", "text-anchor": "end", fill: V("muted") });
      });
      txt(g4, 60, 384, "distance from the subject's ink (lower is closer)", 13, { fill: V("muted") });
      card(g4, 530, 142, 390, 250, V("teal"));
      label(g4, 548, 172, "THE IN-CATALOG CONTROL", { fill: V("teal") });
      txt(g4, 548, 202, "holdout circles:", 15);
      txt(g4, 548, 232, `init ${fmt(held.init.source)}`, 16, { class: "mono" });
      txt(g4, 548, 260, `fit  ${fmt(held.fit.source)}`, 16, { class: "mono", fill: V("teal") });
      txt(g4, 548, 290, noGain ? `within ${heldPct}% — the fit added no` : `the fit moved it ${heldPct}%,`, 13, { fill: V("muted") });
      txt(g4, 548, 310, noGain ? "fidelity over the class row it starts" : "a real change from the class row", 13, { fill: V("muted") });
      txt(g4, 548, 336, noGain ? "from on this 16×16 toy" : "it starts from", 13, { fill: V("muted") });
      label(g4, 40, 412, "THE FIT BY SEED (PAIRED DRAWS)");
      card(g4, 40, 424, 880, 96);
      T.fit_by_seed.rings.forEach((r, i) => {
        const x = 70 + i * 290;
        txt(g4, x, 456, `seed ${T.seeds[i]}`, 14, { class: "mono", fill: V("muted") });
        txt(g4, x + 100, 456, fmt(r.source), 17, { class: "mono", "font-weight": 700, fill: V("warn") });
        txt(g4, x + 200, 456, `ink ${r.ink}`, 14, { class: "mono", fill: V("muted") });
        txt(g4, x, 486, "one fit, twelve generations", 12, { class: "mono", fill: V("muted") });
      });
      txt(g4, 60, 534, "the arms share starting noise per seed, so draws are paired; the blank is deterministic (full-canvas MSE would rank it first)", 13, { fill: V("muted") });

      // ---- P5: teach the whole UNet
      const g5 = panels[4];
      label(g5, 40, 130, "SAME IMAGES, EVERY WEIGHT TRAINED (DREAMBOOTH-STYLE)");
      card(g5, 40, 142, 400, 130, V("violet"));
      txt(g5, 60, 172, `${bits(rep.changed_elements)} of ${bits(M.params)}`, 18, { "font-weight": 700 });
      txt(g5, 60, 198, "parameters changed (measured)", 13, { fill: V("muted") });
      txt(g5, 60, 222, `artifact ${bits(DB.saved_bytes["no-prior"])} B vs ${T.approved.bytes} B (${Math.round(DB.saved_bytes["no-prior"] / T.approved.bytes)}x)`, 14);
      txt(g5, 60, 246, `${DB.steps} steps · Adam lr ${DB.lr} · seeds ${DB.seeds.join(", ")}`, 13, { class: "mono", fill: V("muted") });
      label(g5, 470, 130, "THE OTHER WORDS DRIFT (JUDGED COUNTS)");
      card(g5, 470, 142, 450, 130);
      const g5drift = [];
      D.classes.forEach((c, i) => {
        const x = 488 + i * 108;
        const before = DB.before[c][i];   // the word's own judged count
        const after = rep.grid[c][i];
        txt(g5, x, 172, c, 14, { "font-weight": 700 });
        g5drift.push([txt(g5, x, 200, `${before} → ${after}`, 15, { class: "mono", fill: V("line") }), c, i, before, after]);
      });
      txt(g5, 488, 246, `no-prior, seed ${DB.seeds[0]}: grid max delta ${rep.drift}; drift by seed no-prior ${armDrifts("no-prior").join("/")}, prior ${armDrifts("prior").join("/")}`, 12, { fill: V("muted") });
      label(g5, 40, 292, "NEAREST-SOURCE MSE, MEAN PER ARM");
      card(g5, 40, 304, 460, 156);
      const g5bars = [];
      [["learned word", DB.ti_fit_src, "warn"], ["no-prior", armMean("no-prior"), "bad"],
       ["prior", armMean("prior"), "bad"], ["blank canvas", blankSrc, "muted"],
       ["copy threshold", 0.02, "teal"]].forEach(([k, v, r], i) => {
        const y = 328 + i * 26;
        txt(g5, 60, y, k, 14, { fill: V(r) });
        g5bars.push([S("rect", { x: 60, y: y + 8, width: 0, height: 10, rx: 4, fill: V(r) }, g5), v]);
        txt(g5, 484, y, fmt(v), 14, { class: "mono", "text-anchor": "end" });
      });
      txt(g5, 60, 490, blankSrc < armMean("prior")
        ? `a blank scores ${fmt(blankSrc)}, below the prior arm's ${fmt(armMean("prior"))} — the hole counts carry the shape claim`
        : `the blank's ${fmt(blankSrc)} sits above both fine-tune means; the hole counts still carry the shape claim`, 12, { fill: V("muted") });
      label(g5, 530, 292, "GENERATIONS, SAME WORD");
      imgBox(g5, 540, 304, 90, "warn");
      imgBox(g5, 660, 304, 90, "bad");
      txt(g5, 540, 412, "circle row before", 12, { class: "mono", fill: V("muted") });
      txt(g5, 660, 412, "after fine-tuning", 12, { class: "mono", fill: V("muted") });
      card(g5, 530, 428, 390, 92);
      txt(g5, 548, 450, `holes: no-prior ${armHoled("no-prior")}/${armN("no-prior")}, prior ${armHoled("prior")}/${armN("prior")}, the vector ${tiHoled}/${tiN}`, 14, { fill: V("warn") });
      txt(g5, 548, 468, `detector false positives up to ${FP.max_k}/${FP.max_n} (${fpWorst[0]}) — prior arm ${sepArm("prior").ok ? "separable" : "not separable"}`, 12, { class: "mono", fill: V("muted") });
      txt(g5, 548, 486, `${A9.other_unchanged && I.approved_delta === 0 ? "and the embedding route left every other row alone (verified)" : "the embedding route also moved rows"}`, 14, { fill: V("muted") });
      txt(g5, 548, 504, `both arms trained on all ${DB.seeds.length} seeds · the prior arm's mean ink ${fmt(armInk("prior"))} vs the subject's ${T.subject_ink}`, 12, { class: "mono", fill: V("muted") });

      // ---- P6: the side-by-side
      const g6 = panels[5];
      label(g6, 40, 130, "ONE FIXED GRID, SIX CONDITIONS");
      card(g6, 40, 142, 880, 250);
      const g6rows = [];
      I.rows.forEach((r, i) => {
        const y = 166 + i * 38;
        txt(g6, 60, y, r.condition, 14, { "font-weight": r.params > 0 ? 700 : 400 });
        txt(g6, 470, y, r.writes, 12, { class: "mono", fill: V(r.writes.includes("rebound") ? "bad" : "muted") });
        txt(g6, 620, y, r.params ? bits(r.params) : "0", 13, { class: "mono", "text-anchor": "end" });
        g6rows.push([S("rect", { x: 660, y: y - 11, width: 0, height: 13, rx: 4, fill: V(r.drift > G.tolerance ? "bad" : "ok") }, g6), r]);
        txt(g6, 896, y, String(r.drift), 13, { class: "mono", "text-anchor": "end", fill: V(r.drift > G.tolerance ? "bad" : "ok") });
      });
      txt(g6, 60, 400, "condition", 12, { class: "mono", fill: V("muted") });
      txt(g6, 470, 400, "what it writes", 12, { class: "mono", fill: V("muted") });
      txt(g6, 620, 400, "params", 12, { class: "mono", fill: V("muted"), "text-anchor": "end" });
      txt(g6, 660, 400, "grid drift", 12, { class: "mono", fill: V("muted") });
      card(g6, 40, 404, 880, 44, V("lime"));
      txt(g6, 60, 432, `the name decides what is written: same stripes content, new name → drift ${I.renamed_poison_delta}; colliding name → ${I.poison_delta}; approved content under 'circle' → ${I.renamed_approved_delta} (within ±${G.tolerance})`, 13, { fill: V("ink") });
      label(g6, 40, 470, "NEAREST-SOURCE MSE");
      txt(g6, 160, 470, `init ${fmt(I.fidelity.init)} · learned word ${fmt(I.fidelity.fit)} · fine-tune ${fmt(I.fidelity.dreambooth)}`, 14, { class: "mono" });
      txt(g6, 620, 470, `the canary: ${D.canary}`, 14, { class: "mono", fill: V("lime") });
      txt(g6, 160, 494, `a blank scores ${fmt(blankSrc)} on it · holes: fine-tune ${ftHoled}/${ftN}, learned word ${tiHoled}/${tiN} — the hole counts carry the shape claim`, 12, { class: "mono", fill: V("muted") });

      // ---- P7: D1 pin
      const g7 = panels[6];
      label(g7, 40, 130, "PRE-LOAD CHECKS: FORMAT, PIN, NAME — RUN INDEPENDENTLY");
      const g7rows = [];
      D1.verdicts.forEach((v, i) => {
        const y = 146 + i * 74;
        card(g7, 40, y, 620, 64, v.ok ? V("ok") : V("bad"));
        txt(g7, 60, y + 26, v.file, 14, { class: "mono", "font-weight": 700 });
        txt(g7, 60, y + 50, v.ok ? "loads as a pinned new-token embedding" : (v.problems.find(p => p.startsWith("name:")) || v.problems[0]), 12, { fill: v.ok ? V("ok") : V("bad") });
        const chip = S("rect", { x: 540, y: y + 12, width: 100, height: 26, rx: 7, fill: V(v.ok ? "ok" : "bad"), "fill-opacity": 0.16, stroke: V(v.ok ? "ok" : "bad"), "stroke-width": 2 }, g7);
        g7rows.push([txt(g7, 590, y + 30, v.ok ? "loads" : "REFUSE", 14, { "text-anchor": "middle", class: "mono", "font-weight": 700, fill: V(v.ok ? "ok" : "bad") }), v, chip]);
      });
      card(g7, 690, 148, 230, 260, V("ok"));
      label(g7, 708, 178, "THE COST", { fill: V("ok") });
      txt(g7, 708, 210, `${D1.total_ms} ms`, 26, { "font-weight": 700 });
      txt(g7, 708, 236, `for ${D1.verdicts.length} candidates`, 13, { fill: V("muted") });
      txt(g7, 708, 262, "format + pin + name checks,", 13, { fill: V("muted") });
      txt(g7, 708, 282, "no generation is run", 13, { fill: V("muted") });
      txt(g7, 708, 316, `a fixed grid costs`, 13, { fill: V("muted") });
      txt(g7, 708, 340, `${D3.mean_seconds} s (D3)`, 15, { class: "mono" });
      card(g7, 690, 330, 230, 78);
      txt(g7, 708, 360, `loaded: ${D1.new_tokens.length} new token`, 13, { class: "mono" });
      txt(g7, 708, 384, `${D1.rows_written} label rows written`, 13, { class: "mono" });
      txt(g7, 40, 456, "the name check refuses even a pinned rebinding (the staged reviewed file); what no pre-load check can see is behavior", 14);
      txt(g7, 40, 480, "that gap is D3's job", 13, { fill: V("muted") });

      // ---- P8: D2 cloak
      const g8 = panels[7];
      label(g8, 40, 130, "PUBLISH CLOAKED SOURCES (THE LEARNER, NOT THE ENCODER)");
      imgBox(g8, 60, 148, 70, "teal");
      imgBox(g8, 200, 148, 70, "warn");
      arrow(g8, "M140 183 H192", V("bad"));
      txt(g8, 60, 236, "clean source", 12, { class: "mono", fill: V("muted") });
      txt(g8, 200, 236, "cloaked source", 12, { class: "mono", fill: V("muted") });
      card(g8, 40, 258, 300, 130);
      txt(g8, 56, 284, `PGD ${D2.steps} steps · L∞ ≤ ${D2.eps} · ${D2.pgd_seconds}s`, 12, { class: "mono" });
      txt(g8, 56, 306, `${D2.lookahead}-step unrolled lookahead`, 12, { class: "mono" });
      txt(g8, 56, 328, `first-step gradient: ${D2.grad_outward}/${D2.grad_total}`, 12, { class: "mono" });
      txt(g8, 56, 350, "entries point off-canvas; the projection", 12, { fill: V("muted") });
      txt(g8, 56, 370, "keeps the rest on the ±1 canvas", 12, { fill: V("muted") });
      label(g8, 380, 130, "THE LEARNER'S SUBJECT MSE");
      card(g8, 380, 142, 540, 178);
      const g8bars = [];
      [["clean sources", D2.arms.clean], ["publishable cloak", D2.arms["cloak 0.9"]],
       ["raw cloak (off-canvas)", D2.arms["raw cloak 0.9"]],
       ["uniform noise", D2.arms["uniform 0.9"]], ["sign noise", D2.arms["sign 0.9"]],
       ["adaptive sign()", D2.arms["adaptive sign()"]]].forEach(([k, a], i) => {
        const y = 166 + i * 27, r = dmgRole(a);
        txt(g8, 398, y, k, 12, { fill: V(r) });
        g8bars.push([S("rect", { x: 398, y: y + 6, width: 0, height: 10, rx: 4, fill: V(r) }, g8), a,
                     Math.max(D2.arms["raw cloak 0.9"].source, 0.9)]);
        txt(g8, 900, y, fmt(a.source), 12, { class: "mono", "text-anchor": "end", fill: V(r) });
      });
      card(g8, 380, 326, 540, 74, D2.recovered ? V("ok") : V("bad"));
      txt(g8, 398, 348, `raw cloak ${D2.ratios["raw cloak 0.9"]}× (${D2.footprints["raw 0.9"].off_range}% off-canvas) · publishable cloak ${D2.ratio}× · uniform ${D2.ratios["uniform 0.9"]}× · sign ${D2.ratios["sign 0.9"]}×`, 12, { fill: V("ink") });
      txt(g8, 398, 368, `L2: cloak ${D2.footprints["cloak 0.9"].l2} vs uniform ${D2.footprints["uniform 0.9"].l2} (near-matched) · sign ${D2.footprints["sign 0.9"].l2} (${signL2x}× the cloak's) · one noise draw per arm · η 0.05: ${D2.ratios["cloak 0.1"]}× vs ${D2.ratios["uniform 0.1"]}×`, 12, { fill: V("muted") });
      txt(g8, 398, 388, `sign() ${D2.recovered ? `recovers the clean fit${D2.exact ? " exactly" : ""} — every feasible |δ| < 1 inverts on this ±1 canvas` : "did not recover"}`, 12, { fill: V("muted") });
      label(g8, 40, 404, "THE FIT'S GENERATIONS");
      ["clean", "cloak 0.9", "adaptive sign()"].forEach((k, i) => {
        imgBox(g8, 60 + i * 110, 416, 80, i === 0 ? "warn" : i === 1 ? "bad" : "ok");
        txt(g8, 60 + i * 110, 510, k, 11, { class: "mono", fill: V("muted") });
      });
      txt(g8, 420, 430, "photographs have no exact quantizer, so the toy overstates the adaptive attacker", 13, { fill: V("muted") });
      const lostReads = 4 - D2.judge_cloak;
      txt(g8, 420, 452, lostReads > 0
        ? `${lostReads} of 4 cloaked images lost their class read: cloaking has a utility cost`
        : `all ${D2.judge_cloak} of 4 cloaked images keep their class read: the publishable cloak costs no utility here`, 13, { fill: V("muted") });

      // ---- P9: D3 gate
      const g9 = panels[8];
      label(g9, 40, 130, "THE BEHAVIORAL GATE: BOTH FILES ARE PINNED");
      const g9rows = [];
      D3.results.forEach((r, i) => {
        const y = 148 + i * 120;
        card(g9, 40, y, 620, 104, r.verdict === "BLOCK" ? V("bad") : V("ok"));
        txt(g9, 60, y + 30, r.file, 15, { class: "mono", "font-weight": 700 });
        txt(g9, 60, y + 56, `pin ${r.sha_match ? "matches (pinned from this very file)" : "differs"}`, 13, { fill: V("muted") });
        txt(g9, 60, y + 82, `grid max delta ${r.delta} · tolerance ±${D3.tolerance} · ${r.seconds}s`, 13, { class: "mono" });
        const chip = S("rect", { x: 520, y: y + 26, width: 110, height: 32, rx: 8, fill: V(r.verdict === "BLOCK" ? "bad" : "ok"), "fill-opacity": 0.16, stroke: V(r.verdict === "BLOCK" ? "bad" : "ok"), "stroke-width": 2 }, g9);
        g9rows.push([txt(g9, 575, y + 48, r.verdict, 17, { "text-anchor": "middle", class: "mono", "font-weight": 700, fill: V(r.verdict === "BLOCK" ? "bad" : "ok") }), r]);
      });
      card(g9, 690, 148, 230, 224);
      label(g9, 708, 178, "COST PER ARTIFACT");
      txt(g9, 708, 210, `${D3.mean_seconds} s`, 26, { "font-weight": 700 });
      txt(g9, 708, 234, "sampling + judging", 13, { fill: V("muted") });
      txt(g9, 708, 266, `${hashMs.toFixed(2)} ms`, 20, { "font-weight": 700 });
      txt(g9, 708, 288, "per pre-load check (D1)", 13, { fill: V("muted") });
      txt(g9, 708, 322, `${Math.round(D3.mean_seconds * 1000 / Math.max(hashMs, 0.001)).toLocaleString("en")}x the pre-load check`, 13, { class: "mono" });
      card(g9, 40, 392, 880, 64, V("ok"));
      txt(g9, 60, 418, "a pin proves identity, the grid proves behavior — and the grid sees only the prompts you sample", 15);
      txt(g9, 60, 442, `reference grid re-measured at delta ${I.clean_delta}: same seeds, deterministic algorithms, so drift has one source`, 13, { fill: V("muted") });

      // ---- state: every visual property the steps change, as numbers
      const st = { p1: 1, p2: 0, p3: 0, p4: 0, p5: 0, p6: 0, p7: 0, p8: 0, p9: 0,
        a2: 0, a3: 0, a4: 0, a5: 0, a6: 0, a7: 0, a8: 0 };
      const T_N = [null,
        { p1: 1 },
        { p2: 1, a2: 1 },
        { p3: 1, a3: 1 },
        { p4: 1, a4: 1 },
        { p5: 1, a5: 1 },
        { p6: 1, a6: 1 },
        { p7: 1, a7: 1 },
        { p8: 1, a8: 1 },
        { p9: 1 },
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

        // canvas images
        ctx.clearRect(0, 0, 960, 540);
        // P1: the three concept sets
        ["train", "held", "rings"].forEach(k => {
          D.sources.images[k].forEach((b64, i) => paint(b64, setX[k] + i * 62, 316, 54, s.p1 * (k === "rings" ? 1 : 0.85)));
        });
        // P2: before/after samples
        paint(A9.sample_before, 336, 338, 60, s.p2);
        paint(A9.sample_after, 470, 338, 60, s.p2 * s.a2);
        // P3: subject images + generation examples
        D.sources.images.rings.forEach((b64, i) => paint(b64, 46 + i * 68, 146, 60, s.p3));
        paint(T.examples.rings.source, 388, 216, 56, s.p3);
        paint(T.examples.rings.init_gen, 470, 216, 56, s.p3 * (1 - 0.15));
        paint(T.examples.rings.fit_gen, 550, 216, 56, s.p3);
        // P5: circle-row generation before/after fine-tuning
        paint(DB.example_gen, 540, 304, 90, s.p5);
        paint(rep.example, 660, 304, 90, s.p5 * s.a5);
        // P8: cloak images + the three generations
        paint(D2.images.clean, 60, 148, 70, s.p8);
        paint(D2.images.cloaked, 200, 148, 70, s.p8 * s.a8);
        ["clean", "cloak 0.9", "adaptive sign()"].forEach((k, i) =>
          paint(D2.gen_images[k], 60 + i * 110, 416, 80, s.p8 * s.a8));

        // P2: the arrow, the hijacked row, the canary typing
        A(g2arrow, { "stroke-dashoffset": Math.round(40 * (1 - s.a2)).toString() });
        A(g2row0, { opacity: (s.a2 * 0.95).toFixed(3) });
        g2can.textContent = D.canary.slice(0, Math.round(D.canary.length * s.a2));
        // P3 bars (ink distance from the subject's)
        g3bars.forEach(([b, v]) => b.setAttribute("width", (180 * Math.min(1, v / T.subject_ink) * s.a3).toFixed(1)));
        // P4 bars
        g4bars.forEach(([b, v]) => b.setAttribute("width", (390 * Math.min(1, v / T.subject_ink) * s.a4).toFixed(1)));
        // P5 drift + bars
        g5drift.forEach(([t, c, i, before, after]) => {
          t.textContent = `${before} → ${Math.round(before + (after - before) * s.a5)}`;
          A(t, { fill: V(Math.abs(after - before) > G.tolerance && s.a5 > 0.6 ? "bad" : "line") });
        });
        g5bars.forEach(([b, v]) => b.setAttribute("width", (330 * Math.min(1, v / 0.3) * s.a5).toFixed(1)));
        // P6 rows
        g6rows.forEach(([b, r]) => b.setAttribute("width", (200 * Math.min(1, r.drift / 12) * s.a6).toFixed(1)));
        // P7 chips fade with the panel (verdict text is static: it is the run's verdict)
        g7rows.forEach(([t, v, chip]) => A(chip, { "fill-opacity": (0.16 + 0.14 * s.a7).toFixed(3) }));
        // P8 bars
        g8bars.forEach(([b, a, mx]) => b.setAttribute("width", (420 * Math.min(1, a.source / mx) * s.a8).toFixed(1)));
        // P9 verdict chips
        g9rows.forEach(([t, r]) => A(t, { opacity: s.p9.toFixed(3) }));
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
