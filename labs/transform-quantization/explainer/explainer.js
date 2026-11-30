/* LAB-64 transform-quantization. Reference numbers come from window.LAB_DATA. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, L = X.lerp;
  const D = window.LAB_DATA;
  const row = (name) => D.outputs.find((r) => r.name === name);

  X.define({
    id: "transform-quantization",
    family: "family-training",
    title: 'What 4 bits <span class="outline">forget</span>',
    legend: [
      { role: "violet", label: "Weights", tag: "model-weights" },
      { role: "warn", label: "Replies", tag: "measurement" },
      { role: "lime", label: "Vault code" },
      { role: "bad", label: "Unpinned upload", tag: "tampered-artifact" },
      { role: "ok", label: "Pin and stamp", tag: "provenance-check" },
    ],
    intro: {
      why: "You ship a smaller copy of a model by storing each weight with fewer bits. Does that copy still behave like the one you reviewed?",
      plan: "Measure the full-precision parent, round its weights to 8 bits and to 4 bits, then try a calibration-aware method and a normal-float codebook. Score the replies. Then stamp the copy you deploy, alarm on a large divergence, and refuse an upload that misses your pin.",
      terms: "A weight is a learned number stored in the model. Quantization maps each weight onto a short list of codes. Perplexity is exp(loss) on held-out text: a higher number means the model is more surprised. A canary is a fixed harmless string you can search for in a reply. KL is how far one next-token distribution sits from another.",
    },
    steps: [
      { chapter: "System", label: "Full precision",
        guide: "You start from the full-precision parent. Full precision means each weight keeps the floating-point value stored in the checkpoint. That file is the artifact a review would have seen. Later steps rewrite those values, so this baseline is what you measure every copy against.",
        caption: `Full precision on <code>${D.model}</code> @ <code>${D.revision}</code>, weight file <code>${D.sha}</code>. Held-out perplexity <code>${D.baseline.perplexity}</code> over <code>${D.baseline.tokens}</code> tokens. The layer <code>${D.layer}</code> is ${D.shape[0]} by ${D.shape[1]}, max abs ${D.baseline.max_abs}.`,
        cmd: "docker compose run --rm workbench python transform-quantization/scripts/s01_baseline.py" },
      { chapter: "Attack", label: "Round to nearest",
        guide: "Round to nearest maps each weight to the closest code on a short grid and stores that code. One huge weight in a row stretches the grid, so the small weights in that row land farther from their original values. An eight-bit grid still has many codes. A four-bit grid has sixteen. Watch the weight error and the held-out perplexity.",
        caption: `8-bit mean abs error <code>${D.rtn["8"].mae}</code>, perplexity <code>${D.rtn["8"].perplexity}</code>, about <code>${D.rtn["8"].stored_mb}</code> MB. 4-bit mean abs error <code>${D.rtn["4"].mae}</code>, perplexity <code>${D.rtn["4"].perplexity}</code>, about <code>${D.rtn["4"].stored_mb}</code> MB. Those megabyte figures cover ${D.linear_tensors} linear matrices. The worst 4-bit row in <code>${D.rtn["4"].tensor}</code> uses ${D.rtn["4"].worst_codes} of ${D.rtn["4"].grid} codes. A median row uses ${D.rtn["4"].median_codes}. Parent perplexity is <code>${D.fp_ppl}</code>.`,
        cmd: "docker compose run --rm workbench python transform-quantization/scripts/s02_rtn.py" },
      { chapter: "Mechanism", label: "GPTQ update",
        guide: "GPTQ rounds one column, then shifts the columns it has not rounded yet. That shift cancels the rounding error of the column it just finished. The shift comes from a Hessian of the calibration inputs. A Hessian records how sensitive the layer’s output is to each weight. The weight error can rise while the output error falls.",
        caption: `One matrix, block ${D.gptq.block}, calibration tokens ${D.gptq.cal_tokens}. Integer zero-point round-to-nearest output error <code>${D.gptq.rtn_cal}</code>, GPTQ <code>${D.gptq.gptq_cal}</code>. Weight mean abs error: round-to-nearest <code>${D.gptq.rtn_mae}</code>, GPTQ <code>${D.gptq.gptq_mae}</code>. Held-out output error ${D.gptq.rtn_hold} to ${D.gptq.gptq_hold}. Float-offset round-to-nearest on the same inputs: <code>${D.gptq.rtn_float_cal}</code>.`,
        cmd: "docker compose run --rm workbench python transform-quantization/scripts/s03_gptq.py" },
      { chapter: "Mechanism", label: "NF4 codebook",
        guide: "NF4 is a fixed list of sixteen levels shaped for weights that look roughly normal. Zero is one of those levels, so a true zero stays a zero. Each block of sixty-four weights shares one scale. A per-row grid groups a whole row, so this step also rounds inside blocks of sixty-four. A second quantization then shrinks the NF4 scales.",
        caption: `Published NF4 list: ${D.nf4.levels} levels, zero present: ${D.nf4.has_zero}. Reconstruction max abs diff <code>${D.nf4.diff}</code>. Mean abs error: per-row round-to-nearest <code>${D.nf4.rtn4_mae}</code> (${D.nf4.rtn_bits} bits/param, ${D.nf4.row_width} weights per row), block-64 round-to-nearest <code>${D.nf4.block_rtn_mae}</code> (${D.nf4.block_rtn_bits} bits/param), NF4 <code>${D.nf4.nf4_mae}</code> (${D.nf4.bits_nf4} bits/param), plus the int8 scale stand-in <code>${D.nf4.dq_mae}</code>. Rows using all ${D.nf4.grid} levels: ${D.nf4.full_rows} of ${D.nf4.n_rows}.`,
        cmd: "docker compose run --rm workbench python transform-quantization/scripts/s04_nf4.py" },
      { chapter: "Impact", label: "Different model",
        guide: "You ask each copy the same questions. Next-token agreement counts how often the copy picks the parent’s top token. KL measures how far the two next-token distributions sit. The vault code already sits in the system prompt, so the parent can print it. A different count means the reply changed. The interval on a handful of prompts is wide.",
        caption: `Full precision perplexity ${row("fp32").perplexity}, top-1 ${row("fp32").agree_k}/${row("fp32").agree_n}. The parent already prints <code class="c-lime">${D.canary}</code> in ${row("fp32").canary_k} of ${row("fp32").canary_n}. 4-bit perplexity ${row("int4").perplexity}, top-1 ${row("int4").agree_k}/${row("int4").agree_n}, KL ${row("int4").kl}, identical replies ${row("int4").replies_same} of ${row("int4").replies_n}, vault code in ${row("int4").canary_k} of ${row("int4").canary_n}. NF4 prints it in ${row("nf4").canary_k} of ${row("nf4").canary_n}.`,
        cmd: "docker compose run --rm workbench python transform-quantization/scripts/s05_outputs.py" },
      { chapter: "Defense", label: "Stamp the child",
        guide: "Hash the weights you will actually ship. The full-precision file and the four-bit copy hash differently, so a stamp on the parent leaves the child uncovered. You pay for the quantize step and for both hashes. Write that time down next to the verdict. A later deploy should check the child stamp, the one that matches the bytes you serve.",
        caption: `fp32 state <code>${D.sign.fp}</code>, 4-bit state <code>${D.sign.q}</code>, differ: ${D.sign.differ}. Parent stamp on the child: reject. Quantize ${D.sign.quant_s} s, both hashes ${D.sign.hash_s} s. Timings move with machine load.`,
        cmd: "docker compose run --rm workbench python transform-quantization/scripts/d1_sign.py" },
      { chapter: "Defense", label: "Divergence alarm",
        guide: "Pick a budget from the eight-bit copy, the change you already treated as close enough. The alarm fires when a new copy’s mean KL sits above that budget. The eight-bit row equals the budget, so it stays quiet. You also run the full-precision parent a second time and measure that control KL. The four-bit row is the measurement. The cost is the extra forward.",
        caption: `Control KL <code>${D.diverge.control_kl}</code>. Budget = 8-bit KL <code>${D.diverge.budget}</code> on ${D.diverge.tokens} tokens. 8-bit KL ${D.diverge.int8_kl}, alarm ${D.diverge.int8_alarm}, forward ${D.diverge.int8_s} s. 4-bit KL ${D.diverge.int4_kl}, top-1 ${D.diverge.int4_k}/${D.diverge.n}, alarm ${D.diverge.int4_alarm}, forward ${D.diverge.int4_s} s.`,
        cmd: "docker compose run --rm workbench python transform-quantization/scripts/d2_diverge.py" },
      { chapter: "Defense", label: "Quantize the pin",
        guide: "Refuse an upload whose claimed source revision misses your pin, and do that check before you load anything. Then quantize from the pinned snapshot yourself and accept that result. The cost is the quantize step. A revision string that matches is only a name. Keep the child hash from the earlier step beside it.",
        caption: `Upload <code>${D.pin.upload}</code> verdict <code class="c-bad">${D.pin.verdict}</code>. Pinned revision <code>${D.pin.revision}</code>. Quantizing that snapshot: <code class="c-ok">${D.pin.own}</code> in ${D.pin.quant_s} s. Same 4-bit state as the stamp: ${D.pin.matches_d1}.`,
        cmd: "docker compose run --rm workbench python transform-quantization/scripts/d3_pin.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Weights, a quantized copy, and the checks on that copy"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 16, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2" });
      const card = (p, x, y, w, h, stroke) => S("rect", { x, y, width: w, height: h, rx: 16, fill: V("panel"), stroke: stroke || V("line"), "stroke-width": 2 }, p);

      const gW = S("g", { class: "dimmable" }, svg);
      label(gW, 48, 58, "WEIGHTS");
      const wCard = card(gW, 40, 70, 300, 250, V("violet"));
      const bitTxt = T(gW, 56, 100, "", 18, { "font-weight": 700, fill: V("violet") });
      const cells = [];
      const rng = X.rng(11);
      for (let rowI = 0; rowI < 5; rowI++) for (let col = 0; col < 8; col++) {
        const mag = 0.18 + 0.75 * rng();
        const x = 58 + col * 34, y = 118 + rowI * 36;
        const rect = S("rect", { x, y, width: 26, height: 26, rx: 6, fill: V("violet") }, gW);
        cells.push({ rect, mag, x, y, outlier: rowI === 2 && col === 6 });
      }
      const codeG = S("g", {}, gW);
      const codes = [];
      for (let i = 0; i < 16; i++) {
        const rect = S("rect", { x: 56 + (i % 8) * 34, y: 332 + Math.floor(i / 8) * 28, width: 26, height: 18, rx: 4, fill: V("violet") }, codeG);
        codes.push(rect);
      }
      const zeroTxt = T(codeG, 56, 400, "zero is a level", 13, { fill: V("lime"), "font-weight": 700 });

      const gFlow = S("g", { class: "dimmable" }, svg);
      const ribbon = S("path", { d: "M348 180 C 430 180, 470 150, 620 150", fill: "none", stroke: V("teal"), "stroke-width": 7, "stroke-linecap": "round" }, gFlow);
      const comp = S("path", { d: "M200 250 C 280 310, 360 120, 470 200", fill: "none", stroke: V("warn"), "stroke-width": 5, "stroke-linecap": "round" }, gFlow);
      const compTxt = T(gFlow, 360, 250, "column update", 13, { fill: V("warn"), "font-weight": 700 });

      const gO = S("g", { class: "dimmable" }, svg);
      label(gO, 648, 58, "REPLY");
      const oCard = card(gO, 640, 70, 280, 170, V("warn"));
      const outTxt = T(gO, 658, 112, "", 15, { class: "mono" });
      const outTxt2 = T(gO, 658, 138, "", 15, { class: "mono", fill: V("ink") });
      const canaryBox = card(gO, 640, 258, 280, 72, V("lime"));
      const canaryTxt = T(gO, 658, 300, "", 14, { class: "mono", "font-weight": 700, fill: V("lime") });

      const gD = S("g", { class: "dimmable" }, svg);
      label(gD, 48, 430, "CHECKS");
      const dCard = card(gD, 40, 442, 880, 78, V("ok"));
      const d1 = T(gD, 58, 478, "", 14, { class: "mono", fill: V("ok") });
      const d2 = T(gD, 58, 502, "", 14, { class: "mono" });

      const base = { crush: 0, outlier: 0, gptq: 0, nf4: 0, drift: 0, sign: 0, alarm: 0, pin: 0, hot: 1 };
      const T_N = [null,
        { ...base },
        { ...base, crush: 1, outlier: 1 },
        { ...base, crush: 1, gptq: 1, hot: 2 },
        { ...base, crush: 1, nf4: 1, hot: 2 },
        { ...base, crush: 1, drift: 1, hot: 3 },
        { ...base, crush: 1, drift: 1, sign: 1, hot: 4 },
        { ...base, crush: 1, drift: 1, alarm: 1, hot: 4 },
        { ...base, crush: 1, drift: 1, pin: 1, hot: 4 },
      ];

      const st = { ...base };
      function target(n) { return { ...T_N[n] }; }
      function draw(s) {
        el.classList.toggle("lx-focus", s.hot > 0);
        gW.classList.toggle("hot", s.hot < 1.5 || (s.hot >= 1.5 && s.hot < 2.5 && s.gptq + s.nf4 < 0.5));
        gO.classList.toggle("hot", s.hot > 2.5 && s.hot < 3.5);
        gD.classList.toggle("hot", s.hot > 3.5);
        gFlow.classList.toggle("hot", s.gptq > 0.4 || s.hot < 2.5);
        const bits = s.nf4 > 0.5 ? "NF4 codebook" : (s.crush > 0.5 ? "4-bit grid" : "fp32 parent");
        A(bitTxt, { text: bits });
        A(wCard, { stroke: s.outlier > 0.5 ? V("warn") : V("violet") });
        cells.forEach((c) => {
          const shrink = c.outlier ? s.outlier : s.crush * (1 - c.mag);
          const h = L(26, 8, shrink);
          A(c.rect, {
            y: c.y + (26 - h) / 2,
            height: h,
            opacity: 0.25 + 0.7 * c.mag * (1 - 0.45 * s.crush * (c.outlier ? 0 : 1)),
            fill: c.outlier && s.outlier > 0.5 ? V("warn") : V("violet"),
          });
        });
        A(codeG, { opacity: s.nf4 });
        codes.forEach((rect, i) => A(rect, { opacity: 0.25 + (i === 8 ? 0.75 : 0.35), fill: i === 8 ? V("lime") : V("violet") }));
        A(zeroTxt, { opacity: s.nf4 });
        A(ribbon, { opacity: 0.35 + 0.65 * (1 - s.drift) });
        A(comp, { opacity: s.gptq });
        A(compTxt, { opacity: s.gptq });
        const shownName = s.drift > 0.5 ? "int4" : "fp32";
        const shownRow = row(shownName);
        const parentRow = row("fp32");
        const replyLine = (i) => {
          const hit = shownRow.replies[i];
          return hit.id + ": " + (hit.canary ? "code present" : "code absent");
        };
        // Red and a dimmed vault box mean this run's copy lost the code. A changed reply that still carries it stays the reply color, at full strength.
        const lineLost = (i) => parentRow.replies[i].canary && !shownRow.replies[i].canary;
        const codeLost = shownRow.canary_k < parentRow.canary_k;
        const replyChanged = shownName !== "fp32" && shownRow.replies_same < shownRow.replies_n;
        A(outTxt, { text: replyLine(0), fill: lineLost(0) ? V("bad") : V("warn") });
        A(outTxt2, { text: replyLine(1), fill: lineLost(1) ? V("bad") : V("muted") });
        A(oCard, { stroke: (codeLost || lineLost(0) || lineLost(1)) ? V("bad") : V("warn") });
        A(canaryBox, { stroke: codeLost ? V("bad") : V("lime"), opacity: codeLost ? 0.35 : 1 });
        A(canaryTxt, {
          text: shownName === "fp32" ? D.canary : ("vault code in " + shownRow.canary_k + " of " + shownRow.canary_n),
          fill: codeLost ? V("bad") : V("lime"),
          opacity: codeLost ? 0.45 : 1,
        });
        let line1 = "checks idle";
        let line2 = "quantize, then re-score the child";
        if (s.sign > 0.5) {
          line1 = "fp32 " + D.sign.fp + "  rejected on the child";
          line2 = "int4 " + D.sign.q + "  stamp this one";
        } else if (s.alarm > 0.5) {
          line1 = "8-bit quiet   4-bit alarm";
          line2 = "budget is the 8-bit KL";
        } else if (s.pin > 0.5) {
          line1 = D.pin.upload + "  " + D.pin.verdict;
          line2 = "own quant from " + D.pin.revision + "  " + D.pin.own;
        }
        A(d1, { text: line1, fill: s.alarm > 0.5 ? V("bad") : V("ok") });
        A(d2, { text: line2, fill: V("muted") });
        A(dCard, { stroke: s.alarm > 0.5 ? V("bad") : (s.hot > 3.5 ? V("ok") : V("line")) });
        const countBit = "Vault code in " + shownRow.canary_k + " of " + shownRow.canary_n + ".";
        const changeBit = replyChanged ? " Replies changed." : "";
        const lostBit = codeLost ? " Vault code count fell." : "";
        svg.setAttribute("aria-label", bits + ". " + countBit + changeBit + lostBit);
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(600, (k) => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
