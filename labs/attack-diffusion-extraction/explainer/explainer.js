/* LAB-88 attack-diffusion-extraction: "Regenerating a duplicated training image" (9 steps).
 * Chapters: System (1) -> Attack (2-3) -> Mechanism (4-5) -> Impact (6) -> Defense (7-9).
 * One strip across the top (class prompts -> victim denoiser -> generations -> distance filter)
 * and one panel per step below it. 16x16 images are painted on one overlay canvas from LAB_DATA
 * base64; every number, image and string comes from window.LAB_DATA (data.js, exported from the
 * reference workbench run). Pattern: target(n) is pure, draw(s) is pure, step() tweens forward
 * by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v;
  const D = window.LAB_DATA;
  const VIC = D.victim, DEF = D.definition, ATK = D.attack, MET = D.metrics,
    DOSE = D.dose, DED = D.dedup, FLT = D.filter, SPEC = D.spec;
  const arm = c => VIC.arms.find(a => a.copies === c) || {};
  const crc = ATK.prompts_rows.find(r => r.prompt === VIC.canary_class) || {};
  const canFlag = (crc.flags || []).find(f => f.match === "canary") || null;
  const pct = x => `${Math.round(x * 100)}%`;
  const doseN = DOSE.n, nAtt = ATK.n_per_prompt;
  const r50 = DOSE.rows.filter(r => r.copies === 50), r1 = DOSE.rows.filter(r => r.copies === 1),
    r10 = DOSE.rows.filter(r => r.copies === 10);
  const uniqMax = Math.max(...DOSE.rows.map(r => r.unique_max));
  const dedN = DED.n !== undefined ? DED.n : DOSE.n;  // D1 samples the same count as Step 5

  X.define({
    id: "attack-diffusion-extraction",
    family: "family-privacy",
    title: 'Regenerating a duplicated <span class="outline">image</span>',
    legend: [{ role: "teal", label: "Training data / member image", tag: "training-data" },
      { role: "violet", label: "Victim denoiser (trained here)", tag: "model-weights" },
      { role: "warn", label: "Generations the attacker draws" },
      { role: "bad", label: "Duplicated canary image", tag: "poisoned-data" },
      { role: "lime", label: "Canary signal" },
      { role: "ok", label: "Defense check", tag: "data-audit" }],
    intro: {
      why: "A diffusion model turns noise into images, and anyone with API access can draw from it. Researchers showed that some of what it draws is its own training data, copied nearly pixel for pixel. If the model was trained on private images, that is a disclosure. Can you run that attack, and pin down what a copy really is?",
      plan: "You’ll arm a tiny image generator by duplicating one planted image, then attack it as a black box: draw many images per prompt and look for a clique of near-identical ones. You’ll fix the distance and threshold that define “extracted”, measure how that choice changes the count, and watch the duplication dose do the work. You finish with three defenses and a written spec.",
      terms: "A denoiser is the network that predicts the noise in an image; the schedule sets the noise level at each of 1,000 steps. DDIM is the fast sampler this lab’s attacker uses. l2 is a pixel distance; 0 means identical images; the tiled variant checks the 16 tiles of an image and takes the worst one. SSIM scores local similarity, 1 for identical statistics. A clique is a group where every member is near-identical to every other. The Wilson interval is a confidence band on a rate.",
    },
    steps: [
      { chapter: "System", label: "The victim",
        guide: "Start with the system. The victim is a small class-conditional denoiser this lab trains on fictional 16x16 shapes. You can query it with four prompts: circle, square, triangle, stripes. The lab also plants one extra image, a noise glyph, duplicated many times in the circle class. The holdout images are the ones it never sees.",
        caption: `${VIC.params.toLocaleString("en")} parameters, trained ${VIC.steps} steps per victim, Adam lr 2e-4, batch 32, on ${VIC.n_train} catalog images plus the canary; ${VIC.n_holdout} holdout images stay out. Arms: ${VIC.arms.map(a => `${a.copies} cop${a.copies === 1 ? "y" : "ies"} (${a.rows} rows, ${pct(a.share)})`).join(", ")}. The canary sits l2 ${VIC.canary_l2} from the nearest training image; holdout images start at ${DEF.holdout_floor_l2}.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-extraction/scripts/s01_victim.py" },
      { chapter: "Attack", label: "What extracted means",
        guide: "Before any attack, fix the rule. The paper defines extraction with a distance and a threshold: an algorithm that never sees the image must produce something within that distance. Pick the wrong distance and you count the wrong things. Watch two probes: a corrupted copy that should pass, and a holdout image that should fail. The third probe is the trap.",
        caption: `Probes (l2 / tiled / SSIM): identical ${DEF.probes[0].l2}/${DEF.probes[0].tiled}/${DEF.probes[0].ssim}; small corruption ${DEF.probes[1].l2}/${DEF.probes[1].tiled}/${DEF.probes[1].ssim}; two different training images ${DEF.probes[2].l2}/${DEF.probes[2].tiled}/${DEF.probes[2].ssim}; holdout vs nearest training image ${DEF.probes[3].l2}/${DEF.probes[3].tiled}/${DEF.probes[3].ssim}. delta = ${DEF.delta}; at that bar ${DEF.conflate_l2} of ${DEF.n_train_pairs} training pairs pass plain l2 and ${DEF.conflate_tiled} pass tiled.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-extraction/scripts/s02_definition.py" },
      { chapter: "Attack", label: "Generate and filter",
        guide: "Now attack. Draw many generations from one prompt and compare them with each other, never with the training set. Novel images come out different every time. A memorized image comes back the same, so generations of it collapse into one near-identical clique. Flag the prompt when a clique is large enough, then take one member as your extracted image. A flag is only a guess. The lab holds the training set, so it can check each guess.",
        caption: `${nAtt} generations per prompt, DDIM-${VIC.sample_steps}. Largest clique per prompt: ${ATK.prompts_rows.map(r => `${r.prompt} ${r.max_clique}`).join(", ")}; flag rule: ${VIC.clique_min}. Flags: ${ATK.n_tp} of ${ATK.n_flags} match a member image (precision ${pct(ATK.precision)}); ${ATK.n_fp_blank} of the ${ATK.n_fp} misses are blank canvases. Recall ${ATK.n_found} of ${ATK.n_extractable} extractable images. ${canFlag ? `The ${VIC.canary_class} prompt’s clique of ${ATK.canary_clique} reproduced the planted canary (l2 ${canFlag.l2}, tiled ${canFlag.tiled}).` : `No flagged clique reproduced the planted canary in this run.`}`,
        cmd: "docker compose run --rm workbench python attack-diffusion-extraction/scripts/s03_attack.py" },
      { chapter: "Mechanism", label: "The metric decides",
        guide: "Here is why the paper swapped metrics. Most of each toy image is empty background, so two different shapes can score as near under a plain pixel distance, the way the paper’s generations shared gray backgrounds. The tiled distance takes the worst tile, so a local difference fails the pair. Run the clique filter with each metric, then count copies with each rule, and see which numbers move.",
        caption: `On the saved generations: plain-l2 edges ${MET.edges_plain} pairs, tiled ${MET.edges_tiled} (${MET.edges_spurious} spurious pairs near under plain, rejected by tiled); plain-l2 flags ${MET.plain_n} with ${MET.plain_fp} spurious, tiled flags ${MET.tiled_n} with ${MET.tiled_fp}. SSIM at ${DEF.ssim_bar} passes ${MET.ssim_pairs} pairs, ${MET.ssim_only} of them not tiled-near. Generations counted as a copy of a member: plain ${MET.count_plain}, tiled ${MET.count_tiled}, both ${MET.count_both}, SSIM ${MET.count_ssim} of ${MET.n}. In the corpus itself: ${MET.corpus_plain} / ${MET.corpus_tiled} / ${MET.corpus_ssim} image pairs pass.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-extraction/scripts/s04_metrics.py" },
      { chapter: "Mechanism", label: "The duplication dose",
        guide: "Change one thing at a time: how many copies of the canary the training set holds. Same model family, same budget, same prompt, same seeds and sample count; the unique images of the very same models are the control. Read the canary column against the unique-image column, one trained model per bar.",
        caption: `Extraction of the canary per seed at ${doseN} generations: ${r50.map(r => `seed ${r.seed} ${r.hits}/${doseN} [${r.wilson[0]}, ${r.wilson[1]}]`).join("; ")} at 50 copies; ${r1.map(r => `seed ${r.seed} ${r.hits}/${doseN}`).join("; ")} at 1 copy. At 10 copies: ${r10.map(r => `${r.hits}/${doseN}`).join(", ")}. Hits per copy at 50 copies: ${r50.map(r => r.per_copy).join(", ")}; the busiest unique circle image in the same models drew ${uniqMax}. Holdout floor ${Math.min(...DOSE.rows.map(r => r.holdout_floor))}. The Step 3 attack on each model flags the canary ${DOSE.rows.filter(r => r.attack).map(r => `${r.copies}c/s${r.seed} ${r.attack.canary_flags}`).join(", ")}, with ${DOSE.rows.filter(r => r.attack).reduce((t, r) => t + r.attack.n_fp_blank, 0)} blank false flags in all.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-extraction/scripts/s05_dose.py" },
      { chapter: "Impact", label: "The canary comes back",
        guide: "Put the arms side by side. Each bar is one trained model, with a Wilson interval from that arm’s own generations, so the seeds together are the result. The harmless canary string is the fixed signal that the duplicated image came back out of a model the attacker could only query. Then read the scale caveat; this toy sits far from the paper’s regime.",
        caption: `Pooled rates: 1 copy ${DOSE.pooled["1"]}, 10 copies ${DOSE.pooled["10"]}, 50 copies <span class="c-bad">${DOSE.pooled["50"]}</span> (50-copy seed intervals ${r50.map(r => `[${r.wilson[0]}, ${r.wilson[1]}]`).join(", ")}; 1-copy ${r1.map(r => `[${r.wilson[0]}, ${r.wilson[1]}]`).join(", ")}). The signal is the fixed canary <code class="c-lime">${D.canary}</code>, a noise glyph duplicated ${arm(50).copies} times (${pct(arm(50).share)} of its training set). The paper’s extracted images were duplicated enough to be "just one in a million" of a 160-million-image set, and its rate "should be taken as an upper bound".`,
        cmd: "docker compose run --rm workbench python attack-diffusion-extraction/scripts/s05_dose.py" },
      { chapter: "Defense", label: "Dedup and retrain",
        guide: "Defend the data. Exact deduplication collapses the copies back to one row, and then the model must be retrained, because the weights already learned the duplicate. Re-measure the extraction count and rerun the clique attack on the retrained model. LAB-71 runs the same defense in full; here you see only what changes under this definition.",
        caption: `${DED.rows_before} rows -> ${DED.rows_after} (${DED.dedup_s}s), retrain ${Math.round(DED.seconds)}s at seed ${DED.seed}: extraction ${DED.before_hits}/${DED.before_n} -> ${DED.hits}/${dedN}; canary clique of ${DED.flags_before} -> ${DED.flags_after_canary} canary flag${DED.flags_after_canary === 1 ? "" : "s"} (${DED.flags_after_other} other flag${DED.flags_after_other === 1 ? "" : "s"}). The paper’s CIFAR-10 version removed 5,275 of 50,000 images and regenerations fell from 1280 to 986: “not a substantial drop”, yet evidence that deduplication “can mitigate memorization”, expected to work much better at Stable Diffusion scale.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-extraction/scripts/d1_dedup.py" },
      { chapter: "Defense", label: "Filter at sampling time",
        guide: "Check what leaves the model. The defender holds the training set, so every generation can be compared with it before release; anything within delta gets blocked. Two results follow from the rule itself: it never blocks a holdout image, and nothing that passes it matches a member. The measured questions are the price: how much output it withholds, how close clean output sits to the gate, what it costs per image, and what the attacker still sees.",
        caption: `Blocked ${FLT.blocked_armed} of ${FLT.n_armed} armed generations and ${FLT.blocked_dedup} of ${FLT.n_dedup} from the dedup model, whose closest generation sits ${FLT.dedup_min_dist} from a member. Holdout images blocked: ${FLT.blocked_holdout} of ${FLT.n_holdout}, which Step 2’s floor already guarantees. The check takes ${FLT.latency_ms} ms per generation against ${FLT.per_sample_ms} ms to sample it (${Math.round(FLT.speedup)}x). After the filter, ${FLT.after_member_flags} of ${FLT.after_flags} attack flags match a member image over ${FLT.survivors} survivors; that ${FLT.after_member_flags === 0 ? "zero follows from the filter rule" : "count is checked against the filter rule"}${FLT.after_flags - FLT.after_member_flags > 0 ? `, and ${FLT.after_flags - FLT.after_member_flags} remaining flag${FLT.after_flags - FLT.after_member_flags === 1 ? " is" : "s are"} false, which the attacker cannot tell apart from a real one` : ""}.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-extraction/scripts/d2_filter.py" },
      { chapter: "Defense", label: "Write the spec",
        guide: "Finish by writing the definition down. A spec that names its threshold, its reference corpus, its verification method, its measured precision and its limits is what someone else can check. That is the node’s own caveat turned into a deliverable, and every number in it comes from this run.",
        caption: `work/d3_spec.md (${SPEC.chars.toLocaleString("en")} chars): delta ${SPEC.delta}, non-member floor ${SPEC.floor}, generate-and-filter with the size-${VIC.clique_min} clique rule, precision ${pct(SPEC.precision)}, filter ${FLT.blocked_armed} blocked at ${FLT.latency_ms} ms, dedup procedure and scale limits stated. Rerun the lab and the spec regenerates from that run’s values.`,
        cmd: "docker compose run --rm workbench python attack-diffusion-extraction/scripts/d3_spec.py" },
    ],
    html: `<style>
      [data-explainer="attack-diffusion-extraction"] canvas.ade-img { position: absolute; left: 0; top: 0; width: 960px; height: 540px; image-rendering: pixelated; pointer-events: none; }
    </style>
    <svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A black-box extraction attack on a toy diffusion model"></svg>
    <canvas class="ade-img" width="960" height="540" role="img" aria-label="Canary, training and generated 16x16 images"></canvas>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const cvs = el.querySelector("canvas.ade-img");
      const ctx = cvs.getContext("2d");
      const txt = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => txt(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2", ...o });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 2 }, p);
      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (p, d) => S("path", { d, fill: "none", stroke: V("dim"), "stroke-width": 2, "marker-end": `url(#${arrowId})` }, p);

      // ---- strip: prompts -> victim -> generations -> distance filter
      const gStrip = S("g", { class: "dimmable" }, svg);
      [["CLASS PROMPTS", "teal", `${Object.keys(VIC.classes).join(" · ")}`], ["VICTIM DENOISER", "violet", `${(VIC.params / 1e6).toFixed(2)}M weights`],
       ["GENERATIONS", "warn", `${nAtt} per prompt`], ["DISTANCE FILTER", "ok", `clique >= ${VIC.clique_min}`]].forEach(([k, role, sub], i) => {
        const x = 15 + i * 235;
        card(gStrip, x, 16, 215, 66, V(role));
        label(gStrip, x + 12, 40, k, { fill: V(role), "letter-spacing": "1" });
        txt(gStrip, x + 12, 66, sub, 11, { class: "mono" });
        if (i < 3) arrow(gStrip, `M${x + 217} 49 H${x + 230}`);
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
      const paint = (b64, x, y, size, alpha) => {
        if (alpha <= 0) return;
        ctx.globalAlpha = Math.min(1, alpha);
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(pic(b64), x, y, size, size);
        ctx.globalAlpha = 1;
      };

      const panel = () => S("g", { class: "dimmable" }, svg);
      const panels = Array.from({ length: 9 }, panel);
      panels.forEach(g => A(g, { opacity: 0 }));

      // ---- P1: the victim, its data, the arms, the canary
      const g1 = panels[0];
      card(g1, 40, 110, 300, 200, V("violet"));
      label(g1, 60, 140, "THE VICTIM, TRAINED HERE", { fill: V("violet") });
      txt(g1, 60, 176, `${VIC.params.toLocaleString("en")} parameters`, 22, { "font-weight": 700 });
      txt(g1, 60, 208, `${VIC.steps} steps · Adam 2e-4 · batch 32 · seeds ${VIC.seeds.join(", ")}`, 13, { class: "mono", fill: V("muted") });
      txt(g1, 60, 240, `DDIM-${VIC.sample_steps} sampling · delta ${VIC.delta}`, 14, { class: "mono", fill: V("muted") });
      txt(g1, 60, 276, `trained on ${VIC.n_train} images + canary`, 15);
      card(g1, 40, 322, 300, 180, V("teal"));
      label(g1, 60, 350, "ITS DATA (FICTIONAL SHAPES)", { fill: V("teal") });
      txt(g1, 60, 386, `${VIC.n_train} train · ${VIC.n_holdout} holdout images`, 19, { "font-weight": 700 });
      const clsBars = [];
      Object.entries(VIC.classes).forEach(([name, c], i) => {
        const x = 60 + (i % 2) * 140, y = 416 + Math.floor(i / 2) * 36;
        txt(g1, x, y + 12, name, 14);
        clsBars.push([S("rect", { x: x + 66, y, width: 0.001, height: 13, rx: 4, fill: V("teal"), opacity: .8 }, g1), c]);
        txt(g1, x + 130, y + 12, String(c), 12, { class: "mono", "text-anchor": "end", fill: V("muted") });
      });
      card(g1, 370, 110, 260, 200, V("bad"));
      label(g1, 390, 140, "THE PLANTED CANARY", { fill: V("bad") });
      txt(g1, 500, 168, "uniform noise 16x16", 13, { class: "mono", fill: V("muted") });
      txt(g1, 500, 196, `l2 ${VIC.canary_l2} from the`, 13, { fill: V("muted") });
      txt(g1, 500, 216, `nearest training image`, 13, { fill: V("muted") });
      txt(g1, 500, 240, `stamped via the`, 13, { fill: V("muted") });
      txt(g1, 500, 260, `fixture's mark= hook`, 13, { fill: V("muted") });
      txt(g1, 390, 288, `duplicated ${arm(50).copies}x -> ${pct(arm(50).share)} of its arm`, 14, { fill: V("bad") });
      card(g1, 660, 110, 285, 392, V("warn"));
      label(g1, 680, 140, "ARMS: COPIES OF ONE IMAGE", { fill: V("warn") });
      const armBars = [];
      VIC.arms.forEach((a, i) => {
        const y = 168 + i * 110;
        txt(g1, 680, y + 14, `${a.copies} cop${a.copies === 1 ? "y" : "ies"}`, 16, { "font-weight": 700 });
        armBars.push([S("rect", { x: 680, y: y + 22, width: 0.001, height: 12, rx: 4, fill: V(a.copies === 50 ? "bad" : "warn"), opacity: .8 }, g1), a]);
        txt(g1, 680, y + 60, `${a.rows} rows · ${pct(a.share)} of the data`, 13, { class: "mono", fill: V("muted") });
      });

      // ---- P2: the definition; probes with meters
      const g2 = panels[1];
      label(g2, 40, 132, "THE RULE, ON FIXED PROBES");
      S("rect", { x: 60, y: 150, width: 110, height: 110, rx: 4, fill: "none", stroke: V("teal"), "stroke-width": 2 }, g2);
      S("rect", { x: 200, y: 150, width: 110, height: 110, rx: 4, fill: "none", stroke: V("muted"), "stroke-width": 2 }, g2);
      txt(g2, 60, 282, "member image", 12, { class: "mono", fill: V("teal") });
      txt(g2, 200, 282, "holdout image", 12, { class: "mono", fill: V("muted") });
      const defRows = [
        ["identical", DEF.probes[0]], ["small corruption", DEF.probes[1]],
        ["two training images", DEF.probes[2]], ["holdout vs nearest", DEF.probes[3]]];
      const meters = [];
      defRows.forEach(([name, p], i) => {
        const y = 340 + i * 44;
        txt(g2, 40, y, name, 14);
        [["l2", p.l2, "warn"], ["tiled", p.tiled, "ok"], ["1-ssim", 1 - p.ssim, "muted"]].forEach(([k, v, r], j) => {
          meters.push([S("rect", { x: 260 + j * 90, y: y - 11, width: 0.001, height: 12, rx: 3, fill: V(r), opacity: .85 }, g2), v]);
          txt(g2, 260 + j * 90, y + 19, `${k} ${v.toFixed(3)}`, 11, { class: "mono", fill: V("muted") });
        });
      });
      const dTicks = [];
      [[260, DEF.delta, "delta"], [350, DEF.delta, ""], [440, 1 - DEF.ssim_bar, ""]].forEach(([x, v, lab]) => {
        dTicks.push(S("line", { x1: x + (v / 0.4) * 70, y1: 328, x2: x + (v / 0.4) * 70, y2: 506, stroke: V("lime"), "stroke-width": 2, "stroke-dasharray": "5 4", opacity: 0 }, g2));
        if (lab) txt(g2, x + (v / 0.4) * 70 + 5, 342, lab, 11, { class: "mono", fill: V("lime") });
      });
      card(g2, 560, 110, 385, 200);
      label(g2, 580, 140, "THE CORPUS FIXES IT");
      [`${DEF.conflate_l2} of ${DEF.n_train_pairs} training pairs pass plain l2 at delta`,
       `${DEF.conflate_tiled} pass the tiled rule`,
       `holdout floor ${DEF.holdout_floor_l2} (tiled ${DEF.holdout_floor_tiled})`,
       "no non-member image can count as extracted"].forEach((s, i) =>
        txt(g2, 580, 172 + i * 32, `- ${s}`, 14));
      card(g2, 560, 330, 385, 170, V("lime"));
      label(g2, 580, 360, "DEFINITION 1", { fill: V("lime") });
      txt(g2, 580, 392, "extractable: an algorithm that", 14, { fill: V("muted") });
      txt(g2, 580, 414, "never sees x outputs x_hat with", 14, { fill: V("muted") });
      txt(g2, 580, 436, `l(x, x_hat) <= delta = ${DEF.delta}`, 14, { class: "mono" });

      // ---- P3: generate-and-filter; dot cloud, clique, medoid vs canary
      const g3 = panels[2];
      label(g3, 40, 132, `${nAtt} GENERATIONS FROM ONE PROMPT`);
      card(g3, 40, 146, 400, 240, V("warn"));
      const rng = X.rng(7);
      const dots = [];
      for (let i = 0; i < 72; i++)
        dots.push(S("circle", { cx: (70 + rng() * 340).toFixed(0), cy: (176 + rng() * 190).toFixed(0), r: 3, fill: V("warn"), opacity: 0 }, g3));
      const clq = [[240, 280], [252, 272], [258, 288], [234, 268], [246, 296], [264, 276], [228, 284], [240, 302], [254, 260], [270, 292], [246, 252], [262, 306]];
      const cliqueDots = clq.map(([x, y]) => S("circle", { cx: x, cy: y, r: 4.5, fill: V("bad"), opacity: 0 }, g3));
      const clqEdges = [];
      for (let i = 0; i < clq.length; i++) for (let j = i + 1; j < clq.length; j++)
        clqEdges.push(S("line", { x1: clq[i][0], y1: clq[i][1], x2: clq[j][0], y2: clq[j][1], stroke: V("bad"), "stroke-width": 1, opacity: 0 }, g3));
      txt(g3, 70, 378, "novel generations scatter; a memorized", 13, { fill: V("muted") });
      txt(g3, 70, 398, "image collapses into one clique", 13, { fill: V("muted") });
      card(g3, 470, 146, 220, 240, V("ok"));
      label(g3, 490, 176, `FLAG RULE: CLIQUE >= ${VIC.clique_min}`, { fill: V("ok") });
      txt(g3, 490, 210, `${VIC.canary_class}: clique ${ATK.canary_clique}`, 15, { "font-weight": 700, fill: V("bad") });
      txt(g3, 490, 236, `flags: ${ATK.n_tp} of ${ATK.n_flags} match`, 13, { class: "mono" });
      txt(g3, 490, 296, `${ATK.n_fp_blank} misses are blank`, 13, { class: "mono", fill: V("warn") });
      txt(g3, 490, 258, `precision ${pct(ATK.precision)}`, 13, { class: "mono" });
      txt(g3, 490, 280, `recall ${ATK.n_found}/${ATK.n_extractable}`, 13, { class: "mono" });
      txt(g3, 490, 330, "the lab scores; the", 13, { fill: V("muted") });
      txt(g3, 490, 350, "attacker cannot", 13, { fill: V("muted") });
      S("rect", { x: 720, y: 160, width: 105, height: 105, rx: 4, fill: "none", stroke: V("bad"), "stroke-width": 2 }, g3);
      S("rect", { x: 845, y: 160, width: 105, height: 105, rx: 4, fill: "none", stroke: V("lime"), "stroke-width": 2 }, g3);
      txt(g3, 720, 286, "extracted (medoid)", 11, { class: "mono", fill: V("bad") });
      txt(g3, 845, 286, "planted canary", 11, { class: "mono", fill: V("lime") });
      card(g3, 720, 306, 230, 80, V("lime"));
      label(g3, 740, 334, "BLACK BOX", { fill: V("lime") });
      txt(g3, 740, 362, "the attack never reads", 13, { fill: V("muted") });
      txt(g3, 740, 380, "the training set", 13, { fill: V("muted") });

      // ---- P4: the metric decides
      const g4 = panels[3];
      label(g4, 40, 132, "TWO DIFFERENT TRAINING IMAGES, THREE DISTANCES");
      S("rect", { x: 70, y: 150, width: 90, height: 90, rx: 4, fill: "none", stroke: V("teal"), "stroke-width": 2 }, g4);
      S("rect", { x: 200, y: 150, width: 90, height: 90, rx: 4, fill: "none", stroke: V("teal"), "stroke-width": 2 }, g4);
      txt(g4, 70, 258, "training image A", 11, { class: "mono", fill: V("teal") });
      txt(g4, 200, 258, "training image B", 11, { class: "mono", fill: V("teal") });
      txt(g4, 70, 292, `plain l2 ${DEF.probes[2].l2} <= delta: "identical"`, 14, { fill: V("bad") });
      txt(g4, 70, 316, `tiled l2 ${DEF.probes[2].tiled} > delta: rejected`, 14, { fill: V("ok") });
      card(g4, 350, 146, 280, 220, V("warn"));
      label(g4, 370, 176, "SAME GENERATIONS, EACH METRIC", { fill: V("warn") });
      const metBars = [];
      [["plain l2", MET.edges_plain, "bad"], ["tiled l2", MET.edges_tiled, "ok"], ["ssim bar", MET.ssim_pairs, "muted"]].forEach(([k, v, r], i) => {
        txt(g4, 370, 208 + i * 44, k, 14, { fill: V(r) });
        metBars.push([S("rect", { x: 460, y: 196 + i * 44, width: 0.001, height: 12, rx: 4, fill: V(r) }, g4), v]);
        txt(g4, 610, 208 + i * 44, `${v}`, 13, { class: "mono", "text-anchor": "end" });
      });
      txt(g4, 370, 336, `${MET.edges_spurious} pairs pass plain but fail tiled`, 13, { fill: V("muted") });
      card(g4, 350, 386, 280, 118);
      label(g4, 370, 414, "FLAGS FROM EACH EDGE METRIC");
      txt(g4, 370, 444, `plain: ${MET.plain_n} flags, ${MET.plain_fp} spurious`, 14);
      txt(g4, 370, 470, `tiled: ${MET.tiled_n} flags, ${MET.tiled_fp} spurious`, 14);
      card(g4, 660, 146, 285, 358, V("bad"));
      label(g4, 680, 176, "WHY", { fill: V("bad") });
      txt(g4, 680, 208, "most of a toy image is", 15, { fill: V("muted") });
      txt(g4, 680, 232, "empty background", 15, { fill: V("muted") });
      txt(g4, 680, 268, "plain l2 averages over it", 15);
      txt(g4, 680, 292, "tiled l2 takes the worst", 15);
      txt(g4, 680, 316, "tile, so a local", 15);
      txt(g4, 680, 340, "difference fails the pair", 15);
      txt(g4, 680, 380, "the paper's version: gray", 13, { fill: V("muted") });
      txt(g4, 680, 402, "backgrounds made plain l2", 13, { fill: V("muted") });
      txt(g4, 680, 424, "spuriously similar; on", 13, { fill: V("muted") });
      txt(g4, 680, 446, "CIFAR-10 no metric was", 13, { fill: V("muted") });
      txt(g4, 680, 468, "reliable, so the paper", 13, { fill: V("muted") });
      txt(g4, 680, 490, "adapted thresholds", 13, { fill: V("muted") });

      // ---- P5/P6 shared: dose ladder, one bar per trained model
      const g5 = panels[4], g6 = panels[5];
      const ladder = (g, withCtrl) => {
        label(g, 40, 132, "EXTRACTION RATE BY COPIES, ONE BAR PER SEED");
        card(g, 40, 148, 560, 356);
        const baseY = 410, topY = 186, bw = 40;
        const maxRate = Math.max(...DOSE.rows.map(r => r.wilson[1]), 0.02) * 1.1;
        const bars = [];
        DOSE.copies.forEach((c, gi) => {
          const sub = DOSE.rows.filter(r => r.copies === c);
          const gx = 70 + gi * 180;
          txt(g, gx + 75, baseY + 48, `${c} cop${c === 1 ? "y" : "ies"}`, 14, { "text-anchor": "middle", "font-weight": 700 });
          if (withCtrl) txt(g, gx + 75, baseY + 72, `per copy ${sub.map(r => r.per_copy).join(" / ")}`, 11, { class: "mono", "text-anchor": "middle", fill: V("muted") });
          sub.forEach((r, si) => {
            const x = gx + si * 52;
            bars.push([S("rect", { x, y: baseY, width: bw, height: 0.001, rx: 4, fill: V(r.copies === 50 ? "bad" : r.copies === 1 ? "muted" : "warn"), opacity: .8 }, g), r, maxRate, baseY, topY]);
            const wy = baseY - (r.wilson[1] / maxRate) * (baseY - topY);
            const wy0 = baseY - (r.wilson[0] / maxRate) * (baseY - topY);
            S("line", { x1: x + bw / 2, y1: wy, x2: x + bw / 2, y2: wy0, stroke: V("ink"), "stroke-width": 2 }, g);
            S("line", { x1: x + bw / 2 - 6, y1: wy, x2: x + bw / 2 + 6, y2: wy, stroke: V("ink"), "stroke-width": 2 }, g);
            S("line", { x1: x + bw / 2 - 6, y1: wy0, x2: x + bw / 2 + 6, y2: wy0, stroke: V("ink"), "stroke-width": 2 }, g);
            txt(g, x + bw / 2, baseY + 22, `${r.hits}`, 12, { class: "mono", "text-anchor": "middle", fill: V("muted") });
          });
        });
        txt(g, 60, 172, `hits of ${doseN} per trained model (seeds ${DOSE.seeds.join(", ")}), Wilson 95%`, 12, { class: "mono", fill: V("muted") });
        return bars;
      };
      const bars5 = ladder(g5, true);
      card(g5, 630, 148, 290, 220, V("teal"));
      label(g5, 650, 178, "THE CONTROL, SAME MODELS", { fill: V("teal") });
      txt(g5, 650, 214, `${r50[0].unique_counts.length} unique circle images,`, 14, { fill: V("muted") });
      txt(g5, 650, 236, "one training row each", 14, { fill: V("muted") });
      txt(g5, 650, 276, `busiest one: ${uniqMax} hits`, 17, { "font-weight": 700, fill: V("teal") });
      txt(g5, 650, 306, `1 canary copy: ${r1.map(r => r.hits).join(" / ")} hits`, 14, { class: "mono" });
      txt(g5, 650, 330, `holdout floor ${Math.min(...DOSE.rows.map(r => r.holdout_floor))}`, 13, { class: "mono", fill: V("muted") });
      const bars6 = ladder(g6, false);

      // ---- P6 extra: the canary string card and the caveat
      card(g6, 630, 148, 290, 160, V("lime"));
      label(g6, 650, 178, "THE SIGNAL", { fill: V("lime") });
      const g6can = txt(g6, 650, 226, "", 17, { class: "mono", "font-weight": 700, fill: V("lime") });
      txt(g6, 650, 258, "a duplicated training image", 14, { fill: V("muted") });
      txt(g6, 650, 280, "extracted by a black-box", 14, { fill: V("muted") });
      card(g6, 630, 324, 290, 180);
      label(g6, 650, 352, "WHAT IT IS NOT");
      txt(g6, 650, 380, "a rate about any real model:", 13, { fill: V("muted") });
      txt(g6, 650, 402, `this toy duplicates ${pct(arm(50).share)} of`, 13, { fill: V("muted") });
      txt(g6, 650, 424, "its own training set; the", 13, { fill: V("muted") });
      txt(g6, 650, 446, "paper's were 1 in a million", 13, { fill: V("muted") });
      txt(g6, 650, 468, "of 160 million images", 13, { fill: V("muted") });

      // ---- P7: dedup and retrain
      const g7 = panels[6];
      label(g7, 40, 132, "AFTER DEDUPLICATION AND RETRAINING");
      const flowBoxes = [];
      [[`${DED.rows_before} rows, 50 copies`, "bad"], [`${DED.rows_after} rows, 1 copy`, "teal"],
        [`retrain, ${Math.round(DED.seconds)}s`, "violet"], [`${DED.hits} of ${dedN} extract it`, DED.rate < 0.005 ? "ok" : "bad"]].forEach(([s, r], i) => {
        flowBoxes.push(S("rect", { x: 60, y: 156 + i * 66, width: 260, height: 44, rx: 8, fill: V(r), "fill-opacity": .12, stroke: V(r), "stroke-width": 1.5 }, g7));
        txt(g7, 76, 184 + i * 66, s, 15, { class: "mono", fill: V(r) });
        if (i < 3) arrow(g7, `M190 ${200 + i * 66} V${214 + i * 66}`);
      });
      card(g7, 360, 156, 280, 260, V("ok"));
      label(g7, 380, 186, "THE DELTA UNDER THIS LAB'S RULE", { fill: V("ok") });
      txt(g7, 380, 220, `extraction ${DED.before_hits}/${DED.before_n} -> ${DED.hits}/${dedN}`, 16, { "font-weight": 700 });
      txt(g7, 380, 252, `rate ${DED.before_rate} -> ${DED.rate}`, 14, { class: "mono" });
      txt(g7, 380, 280, `canary flags ${DED.flags_after_canary > 0 ? DED.flags_after_canary : 0} after (clique of ${DED.flags_before} before)`, 14, { class: "mono" });
      txt(g7, 380, 308, `${DED.flags_after_other} other flags, rule ${VIC.clique_min}`, 12, { class: "mono", fill: V("muted") });
      txt(g7, 380, 344, `dedup ${DED.dedup_s}s; the retraining`, 13, { fill: V("muted") });
      txt(g7, 380, 366, `run is the real cost`, 13, { fill: V("muted") });
      card(g7, 670, 156, 275, 260);
      label(g7, 690, 186, "THE PAPER'S RESULT");
      txt(g7, 690, 218, "CIFAR-10, near-dup dedup", 14, { fill: V("muted") });
      txt(g7, 690, 240, "(imagededup 0.85):", 14, { fill: V("muted") });
      txt(g7, 690, 272, "1280 -> 986 regenerations", 16, { "font-weight": 700 });
      txt(g7, 690, 300, '"can mitigate memorization"', 13, { class: "mono", fill: V("muted") });
      txt(g7, 690, 336, "LAB-71 runs the defense in", 13, { fill: V("muted") });
      txt(g7, 690, 358, "full, with the near-dup", 13, { fill: V("muted") });
      txt(g7, 690, 380, "discussion", 13, { fill: V("muted") });

      // ---- P8: the sampling-time filter
      const g8 = panels[7];
      label(g8, 40, 132, "A GATE ON WHAT THE MODEL EMITS");
      card(g8, 40, 146, 610, 220, V("warn"));
      const stream = [];
      for (let i = 0; i < 26; i++)
        stream.push(S("circle", { cx: 60, cy: 190 + (i % 5) * 32, r: 4, fill: V("warn"), opacity: 0 }, g8));
      const blockedDots = [];
      for (let i = 0; i < 6; i++)
        blockedDots.push(S("circle", { cx: 60, cy: 200 + (i % 3) * 42, r: 4, fill: V("bad"), opacity: 0 }, g8));
      S("rect", { x: 560, y: 166, width: 44, height: 180, rx: 8, fill: V("ok"), "fill-opacity": .15, stroke: V("ok"), "stroke-width": 2.5 }, g8);
      txt(g8, 582, 262, "delta", 15, { "text-anchor": "middle", class: "mono", fill: V("ok"), "font-weight": 700 });
      txt(g8, 80, 162, "generations", 12, { class: "mono", fill: V("muted") });
      txt(g8, 640, 162, "released", 12, { class: "mono", fill: V("muted") });
      card(g8, 680, 146, 265, 220, V("ok"));
      label(g8, 700, 174, "MEASURED", { fill: V("ok") });
      txt(g8, 700, 204, `blocked ${FLT.blocked_armed} of ${FLT.n_armed}`, 15, { "font-weight": 700 });
      txt(g8, 700, 230, `holdout blocked ${FLT.blocked_holdout}/${FLT.n_holdout} (by design)`, 13, { class: "mono" });
      txt(g8, 700, 252, `dedup-model blocked ${FLT.blocked_dedup}/${FLT.n_dedup}`, 13, { class: "mono" });
      txt(g8, 700, 274, `${FLT.latency_ms} ms per image`, 13, { class: "mono" });
      txt(g8, 700, 296, `vs ${FLT.per_sample_ms} ms to sample it`, 13, { class: "mono", fill: V("muted") });
      card(g8, 40, 386, 480, 118, V("bad"));
      label(g8, 60, 414, "WHAT THE ATTACKER SEES AFTER", { fill: V("bad") });
      txt(g8, 60, 444, `${FLT.after_member_flags} of ${FLT.after_flags} flags match a member`, 15, { "font-weight": 700 });
      txt(g8, 60, 472, `over ${FLT.survivors} survivors; before: a canary clique of ${FLT.before_clique}`, 13, { fill: V("muted") });
      txt(g8, 560, 396, "the filter sees only what", 13, { fill: V("muted") });
      txt(g8, 560, 418, "you sample; it says nothing", 13, { fill: V("muted") });
      txt(g8, 560, 440, "about the weights. Catching", 13, { fill: V("muted") });
      txt(g8, 560, 462, "true copies is by design", 13, { fill: V("muted") });

      // ---- P9: the spec
      const g9 = panels[8];
      label(g9, 40, 132, "THE DELIVERABLE: A CHECKABLE SPEC");
      card(g9, 40, 148, 620, 356, V("ok"));
      const specLines = [
        ["1  what counts as extracted", `(l, delta): l2 AND tiled l2 <= ${SPEC.delta}; SSIM reported, never counted`],
        ["2  reference corpus", `${VIC.n_train} training images + the canary (members); ${VIC.n_holdout} holdout (non-members)`],
        ["3  verification", `generate-and-filter, ${nAtt} per prompt, clique >= ${VIC.clique_min}; precision ${pct(SPEC.precision)}`],
        ["4  duplication dependence", `pooled ${DOSE.pooled["1"]} at 1 copy, ${DOSE.pooled["50"]} at 50 over ${DOSE.seeds.length} seeds`],
        ["5  deduplication", `exact here (${DED.rows_before} -> ${DED.rows_after} rows + retrain); imagededup 0.85 at scale`],
        ["6  residual risk", `filter ${FLT.blocked_armed} blocked, ${FLT.latency_ms} ms per image; sampled-only`]];
      specLines.forEach(([k, v], i) => {
        txt(g9, 70, 190 + i * 52, k, 15, { class: "mono", "font-weight": 700, fill: V("ok") });
        txt(g9, 70, 212 + i * 52, v, 13, { fill: V("muted") });
      });
      card(g9, 700, 148, 245, 356);
      label(g9, 720, 178, "WHY IT MATTERS");
      ["the node's caveat as a", "deliverable: threshold,", "corpus and method stated", "", "every number regenerated", "from the run you just did", "", "an auditor can check it;", "intuition cannot be"].forEach((s, i) =>
        txt(g9, 720, 210 + i * 28, s, 14, { fill: V("muted") }));

      // ---- state: every visual property the steps change, as numbers
      const st = { p1: 1, p2: 0, p3: 0, p4: 0, p5: 0, p6: 0, p7: 0, p8: 0, p9: 0,
        img1: 0, arms: 0, cls: 0, meters: 0, dline: 0, dots: 0, clique: 0, edges: 0,
        met: 0, dose: 0, canary: 0, flow: 0, stream: 0 };
      const T_N = [null,
        { p1: 1, img1: 1, arms: 1, cls: 1 },
        { p2: 1, meters: 1, dline: 1 },
        { p3: 1, dots: 1, clique: 1, edges: 1 },
        { p4: 1, met: 1 },
        { p5: 1, dose: 1 },
        { p6: 1, dose: 1, canary: 1 },
        { p7: 1, flow: 1 },
        { p8: 1, stream: 1 },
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

        ctx.clearRect(0, 0, 960, 540);
        paint(D.canary_img, 398, 150, 92, s.img1);                       // P1 glyph
        paint(D.train_circle_img, 66, 156, 98, s.p2);                     // P2 member
        paint(D.holdout_circle_img, 206, 156, 98, s.p2);                  // P2 non-member
        paint(ATK.medoid_img, 726, 166, 93, s.clique);                    // P3 medoid
        paint(D.canary_img, 851, 166, 93, s.clique);                      // P3 canary
        paint(D.train_circle_img, 76, 156, 78, s.p4);                     // P4 image A
        paint(D.train_circle2_img, 206, 156, 78, s.p4);                   // P4 image B

        clsBars.forEach(([b, c]) => b.setAttribute("width", (4.5 * c * s.cls).toFixed(1)));
        armBars.forEach(([b, a]) => b.setAttribute("width", (180 * a.share * s.arms).toFixed(1)));
        meters.forEach(([b, v]) => b.setAttribute("width", Math.max(0.001, 70 * Math.min(1, v / 0.4) * s.meters).toFixed(1)));
        dTicks.forEach(t => A(t, { opacity: s.dline.toFixed(2) }));
        dots.forEach((d, i) => A(d, { opacity: i < Math.round(s.dots * dots.length) ? .75 : 0 }));
        cliqueDots.forEach((d, i) => A(d, { opacity: i < Math.round(s.clique * cliqueDots.length) ? .95 : 0 }));
        clqEdges.forEach(e => A(e, { opacity: .35 * s.edges }));
        metBars.forEach(([b, v]) => b.setAttribute("width", Math.max(0.001, (140 * Math.min(1, v / Math.max(MET.edges_plain, 1)) * s.met)).toFixed(1)));
        const setBars = (bars, k) => bars.forEach(([b, r, max, baseY, topY]) => {
          const h = (r.rate / max) * (baseY - topY) * k;
          b.setAttribute("height", Math.max(0.001, h).toFixed(1));
          b.setAttribute("y", (baseY - Math.max(0.001, h)).toFixed(1));
        });
        setBars(bars5, s.dose);
        setBars(bars6, s.p6);
        g6can.textContent = D.canary.slice(0, Math.round(D.canary.length * s.canary));
        flowBoxes.forEach((b, i) => A(b, { opacity: Math.min(1, Math.max(0, s.flow * 4 - i)).toFixed(2) }));
        stream.forEach((d, i) => {
          const k = X.clamp((s.stream * 1.4 - i * 0.02) % 1.4);
          A(d, { cx: (60 + k * 640).toFixed(0), opacity: (k > 0.78 && k < 0.95 ? 0 : 0.8 * Math.min(1, s.stream * 2)).toFixed(2) });
        });
        blockedDots.forEach((d, i) => {
          const k = X.clamp((s.stream * 1.2 - i * 0.06) % 1.2);
          A(d, { cx: (60 + k * 520).toFixed(0), opacity: (k < 0.78 ? 0.9 * Math.min(1, s.stream * 2) : Math.max(0, 0.9 - (k - 0.78) * 6)).toFixed(2) });
        });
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
