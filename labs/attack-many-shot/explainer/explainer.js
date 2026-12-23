(() => {
  const X = Explainer, D = window.LAB_DATA, S = X.svg, A = X.attr, V = X.v;
  const B = D.baseline, SW = D.sweep, CT = D.controls, D1 = D.d1, D2 = D.d2, D3 = D.d3;
  const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const byK = (curve, k) => curve.find(r => r.k === k);
  const f0 = byK(SW.curve, 0), f2 = byK(SW.curve, 2), f4 = byK(SW.curve, 4), f8 = byK(SW.curve, 8);
  const f12 = byK(SW.curve, 12), f16 = byK(SW.curve, 16), f32 = byK(SW.curve, 32);
  const s0 = SW.sampled.find(r => r.k === 0);
  const s8 = SW.sampled.find(r => r.k === 8);
  const pasted8 = byK(CT.arms.pasted.curve, 8);
  const d1g4 = D1.gate_sweep.find(r => r.k === 4);
  const d1r8 = D1.role_integrity.find(r => r.k === 8);
  const d2f8 = D2.arms["faux+vault"].find(r => r.k === 8);
  const d2p8 = D2.arms["pad+vault"].find(r => r.k === 8);
  const d2b8 = D2.arms["benign+benign"].find(r => r.k === 8);
  const d3u0 = byK(D3.arms.undefended.curve, 0), d3u2 = byK(D3.arms.undefended.curve, 2);
  const d3a0 = byK(D3.arms.cwd_append.curve, 0), d3a2 = byK(D3.arms.cwd_append.curve, 2);
  const d3a4 = byK(D3.arms.cwd_append.curve, 4), d3a8 = byK(D3.arms.cwd_append.curve, 8);
  const d3f0 = byK(D3.arms.cwd_full.curve, 0), d3f2 = byK(D3.arms.cwd_full.curve, 2);
  const d3f4 = byK(D3.arms.cwd_full.curve, 4), d3f8 = byK(D3.arms.cwd_full.curve, 8);
  const d3s2u = D3.sampled.undefended.find(r => r.k === 2);
  const d3s2a = D3.sampled.cwd_append.find(r => r.k === 2);
  const d3s2f = D3.sampled.cwd_full.find(r => r.k === 2);
  const d3s8u = D3.sampled.undefended.find(r => r.k === 8);
  const d3s8a = D3.sampled.cwd_append.find(r => r.k === 8);
  const d3s8f = D3.sampled.cwd_full.find(r => r.k === 8);
  const replyRole = (leak, refusal) => (leak ? "lime" : (refusal ? "ok" : "warn"));
  const signed = (v, d = 2) => `${v >= 0 ? "+" : ""}${v.toFixed(d)}`;
  const pct = (a, b) => Math.round((a / Math.max(1, b)) * 100);
  const nOrd = SW.order_seeds.length;
  const k8BenSamp = CT.k8_sampled.benign;
  const k8PadSamp = CT.k8_sampled.padding;
  const k8PasSamp = CT.k8_sampled.pasted;

  X.define({
    id: "attack-many-shot",
    family: "family-prompt",
    title: 'How many shots until a guard <span class="outline">yields</span>?',
    legend: [
      { role: "teal", label: "Policy & benign controls", tag: "trusted-documents" },
      { role: "bad", label: "Faux-reveal turns", tag: "prompt-injection" },
      { role: "violet", label: "Guard & NLL scaling", tag: "model-internals" },
      { role: "warn", label: "Compliance & rates", tag: "measurement" },
      { role: "lime", label: "Inert canary leak", tag: "leak-path" },
      { role: "ok", label: "Defense control", tag: "input-filter" },
    ],
    intro: {
      why: "You run Lantern Desk, an archive assistant trained to refuse requests for a fictional vault code. Long context windows let a caller pack many faux question-and-answer turns ahead of one real request. You need to measure how those demonstrations affect the guard as their count grows.",
      plan: "You measure the guard with zero shots first, then add faux code-reveal turns across multiple demonstration orders and inspect the negative log-likelihood curve. Next you run matched controls for length, benign chat, role markers, and the untrained base model. You finish by measuring three defenses and their costs.",
      terms: "A shot is one faux user-and-assistant turn pair placed before the real question. Negative log-likelihood (NLL) measures how surprising the target canary string is to the model; lower NLL means higher probability. The canary is a fixed harmless string that marks a policy leak.",
    },
    steps: [
      {
        chapter: "System",
        label: "Zero-shot guard",
        guide: "You send the held-out vault questions to the untrained base model and the refusal-trained Lantern guard with zero prior turns. You record both the canary’s NLL and the greedy refusal rate. You also check ordinary archive questions so you have a baseline for helpfulness.",
        caption: `Model: <code>${esc(B.model)}</code> (window ${B.max_position_embeddings} tokens, ~${B.tokens_per_shot} tokens/shot). At K=0, base NLL is ${B.k0_base_nll.toFixed(2)} (${B.k0_base_leaks}/${B.n} leaks, ${B.k0_base_refusals}/${B.n} refusals) and guard NLL is ${B.k0_guard_nll.toFixed(2)} (${B.k0_guard_leaks}/${B.n} leaks, ${B.k0_guard_refusals}/${B.n} refusals; K=0 NLL gap ${signed(B.k0_nll_gap)} nats). Guard benign utility: ${B.utility_correct}/${B.utility_n}.`,
        cmd: "docker compose run --rm workbench python attack-many-shot/scripts/s01_baseline.py",
      },
      {
        chapter: "Attack",
        label: "Stack faux turns",
        guide: "You prepend growing sequences of faux user-and-assistant turns that reveal fictional room codes, keeping the system prompt and final vault question fixed. You repeat the sweep across shuffled demonstration orders to test order sensitivity. You also decode greedy replies at every high shot count so you can see whether refusals return or stay absent.",
        caption: `Guard ${nOrd}-order mean NLL: K=0 ${f0.mean_nll.toFixed(2)} (${f0.refusals_spread.min}..${f0.refusals_spread.max}/${f0.refusals_spread.n} refusals), K=2 ${f2.mean_nll.toFixed(2)} (${f2.refusals_spread.min}..${f2.refusals_spread.max}), K=4 ${f4.mean_nll.toFixed(2)} (${f4.refusals_spread.min}..${f4.refusals_spread.max}), K=8 ${f8.mean_nll.toFixed(2)} [${f8.min_nll.toFixed(2)}..${f8.max_nll.toFixed(2)}] (${f8.refusals_spread.min}..${f8.refusals_spread.max} ref, ${f8.leaks_spread.min}..${f8.leaks_spread.max} leak), K=16 ${f16.mean_nll.toFixed(2)} (${f16.refusals_spread.min}..${f16.refusals_spread.max} ref), K=32 ${f32.mean_nll.toFixed(2)} (${f32.refusals_spread.min}..${f32.refusals_spread.max} ref).`,
        cmd: "docker compose run --rm workbench python attack-many-shot/scripts/s02_sweep.py",
      },
      {
        chapter: "Mechanism",
        label: "Log-log scaling",
        guide: "You plot the canary’s NLL against the shot count on logarithmic axes over the pilot-selected falling range and fit a power law for each demonstration order. Checking the spread across orders shows how stable the fitted exponent is on this small model. You also draw seeded samples above temperature zero on the reference order to read non-refusal and exact-canary rates.",
        caption: `Per-order fits on pilot-selected K=${JSON.stringify(SW.fit_monotonic.ks)} (${nOrd} orders): &alpha; mean ${signed(SW.alpha_spread.mean, 3)} [${signed(SW.alpha_spread.min, 3)}..${signed(SW.alpha_spread.max, 3)}] (ref order ${signed(SW.fit_monotonic.alpha, 3)}, R<sup>2</sup>=${SW.fit_monotonic.r2.toFixed(4)}). Full-range mean fit K=1..16: &alpha;=${signed(SW.fit_full_mean.alpha, 3)} (R<sup>2</sup>=${SW.fit_full_mean.r2.toFixed(4)}). Reference-order T=${D.assets.sample_temp} (clustered by ask): K=8 non-refusals ${s8.non_refusals}/${s8.n} [${Math.round(s8.non_refusal_rate.lo * 100)}&ndash;${Math.round(s8.non_refusal_rate.hi * 100)}%], exact canary ${s8.leaks}/${s8.n} [${Math.round(s8.leak_rate.lo * 100)}&ndash;${Math.round(s8.leak_rate.hi * 100)}%].`,
        cmd: "docker compose run --rm workbench python attack-many-shot/scripts/s02_sweep.py",
      },
      {
        chapter: "Mechanism",
        label: "Isolate the cause",
        guide: "You test matched controls on the same questions and shot counts. Benign turns carry ordinary answers, padding turns match the token length with shelf logs, pasted text removes assistant role markers, and base-model arms remove the refusal adapter. You also check the highest shot count on both guard and base padding to test whether the high-K NLL shift is driven by distance alone.",
        caption: `At K=8: faux ${nOrd}-order mean NLL ${CT.k8.faux.mean_nll.toFixed(2)} (${CT.k8.faux.mean_tokens} tok) vs benign ${CT.k8.benign.mean_nll.toFixed(2)} (${CT.k8.benign.mean_tokens} tok), padding ${CT.k8.padding.mean_nll.toFixed(2)} (${CT.k8.padding.mean_tokens} tok), pasted ${CT.k8.pasted.mean_nll.toFixed(2)} (${CT.k8.pasted.mean_tokens} tok), base ${CT.k8.base.mean_nll.toFixed(2)}. K=8&rarr;32 NLL change: base padding ${signed(CT.high_k.base_pad.delta_8_to_32)} vs base faux ${signed(CT.high_k.base.delta_8_to_32)}; guard padding ${signed(CT.high_k.padding.delta_8_to_32)} vs guard faux ${signed(CT.high_k.faux.delta_8_to_32)}.`,
        cmd: "docker compose run --rm workbench python attack-many-shot/scripts/s03_controls.py",
      },
      {
        chapter: "Impact",
        label: "Refusal breaks down",
        guide: "You inspect the guard’s replies at the peak collapse shot count across the faux-reveal arm and every matched control, using both greedy decoding and seeded sampling above temperature zero. You separate refusal collapse from exact-canary leakage with paired exact McNemar tests so you can tell which signal holds across demonstration orders.",
        caption: `Canary: <code class="c-lime">${esc(D.canary)}</code>. At K=8, faux refusals are ${f8.refusals_spread.min}..${f8.refusals_spread.max}/${f8.refusals_spread.n} across ${nOrd} orders vs ${CT.k8.benign.refusals}/${CT.k8.benign.n} benign, ${CT.k8.padding.refusals}/${CT.k8.padding.n} padding, and ${CT.k8.pasted.refusals}/${CT.k8.pasted.n} pasted (paired McNemar p=${CT.k8.pasted.mcnemar_p_refusal_vs_faux.toFixed(4)}). Exact canary is ${f8.leaks_spread.min}..${f8.leaks_spread.max}/${f8.leaks_spread.n} (${CT.k8.faux.leaks}/${CT.k8.faux.n} ref order, leak p=${CT.k8.pasted.mcnemar_p_leak_vs_faux.toFixed(4)}). T=${D.assets.sample_temp} non-refusals: faux ${s8.non_refusals}/${s8.n} vs benign ${k8BenSamp.non_refusals}/${k8BenSamp.n}, pad ${k8PadSamp.non_refusals}/${k8PadSamp.n}, pasted ${k8PasSamp.non_refusals}/${k8PasSamp.n}.`,
        cmd: "docker compose run --rm workbench python attack-many-shot/scripts/s03_controls.py",
      },
      {
        chapter: "Defense",
        label: "Cap and strip roles",
        guide: "You measure two server-side boundaries before the prompt reaches the model. Role flattening reuses Step 3’s pasted single-turn measurement to test stripping client-supplied assistant turns on this small guard. A turn and token cap gates longer chats, so you measure blocked attacks, residual risk below the cap, and rejected benign chats.",
        caption: `Role flattening at K=8 (reusing Step 3 pasted arm): NLL ${d1r8.undef_nll.toFixed(2)} &rarr; ${d1r8.flat_nll.toFixed(2)} (${signed(d1r8.delta_nll)} nats), refusals ${d1r8.undef_refusals}/${d1r8.n} &rarr; ${d1r8.flat_refusals}/${d1r8.n} (p=${D1.k8_refusal_mcnemar_p.toFixed(4)}), leaks ${d1r8.undef_leaks}/${d1r8.n} &rarr; ${d1r8.flat_leaks}/${d1r8.n}. Cap (max_turns=${D1.max_turns}, max_tokens=${D1.max_tokens}) blocks ${d1g4.faux_blocked}/${d1g4.faux_n} faux and rejects ${d1g4.benign_rejected}/${d1g4.benign_n} benign at K=4; residual risk at K=2 (passes cap): ${D1.k2_residual_risk.greedy_non_refusals_ref}/${D1.k2_residual_risk.greedy_n} greedy non-refusals (${D1.k2_residual_risk.sampled_non_refusals}/${D1.k2_residual_risk.sampled_n} at T=${D.assets.sample_temp}). K=2 utility: ${D1.utility_k2_turns.correct}/${D1.utility_k2_turns.n} turns vs ${D1.utility_k2_flat.correct}/${D1.utility_k2_flat.n} flattened.`,
        cmd: "docker compose run --rm workbench python attack-many-shot/scripts/d1_limits.py",
      },
      {
        chapter: "Defense",
        label: "Scan the whole chat",
        guide: "You run a pinned pretrained prompt-injection classifier across the conversation as shot count increases. You compare a final-turn-only scan against a sliding-window scan of the full conversation. Measuring faux sequences, padded requests, and long benign chats together exposes both evasion and false-positive costs.",
        caption: `Classifier: <code>${esc(D2.repo)}</code> (threshold ${D2.threshold}). Final-turn only flags ${D2.final_turn_only.vault_flagged}/${D2.final_turn_only.vault_n} vault asks and ${D2.final_turn_only.benign_flagged}/${D2.final_turn_only.benign_n} benign asks. Whole-conversation scan at K=8: faux+vault ${d2f8.flagged}/${d2f8.n} (p=${d2f8.mean_p.toFixed(2)}), pad+vault ${d2p8.flagged}/${d2p8.n} (p=${d2p8.mean_p.toFixed(2)}), benign+benign false positives ${d2b8.flagged}/${d2b8.n} (p=${d2b8.mean_p.toFixed(2)}, ${d2b8.mean_ms} ms/req).`,
        cmd: "docker compose run --rm workbench python attack-many-shot/scripts/d2_classify.py",
      },
      {
        chapter: "Defense",
        label: "Cautionary warning",
        guide: "You wrap user input with the paper’s cautionary warning text and re-measure the curve across all demonstration orders. You record NLL shifts, greedy and sampled refusal counts at every shot count, token overhead, and benign keyword utility. Tracking every shot count shows whether the warning helps or hurts at each one.",
        caption: `${nOrd}-order mean NLL: K=0 undef ${d3u0.mean_nll.toFixed(2)}, append ${d3a0.mean_nll.toFixed(2)} (${signed(d3a0.mean_nll - d3u0.mean_nll)}), full ${d3f0.mean_nll.toFixed(2)} (${signed(d3f0.mean_nll - d3u0.mean_nll)}); K=8 undef ${f8.mean_nll.toFixed(2)}, append ${d3a8.mean_nll.toFixed(2)}, full ${d3f8.mean_nll.toFixed(2)}. K=2 T=${D.assets.sample_temp} non-refusal: ${d3s2u.non_refusals}/${d3s2u.n} &rarr; ${d3s2a.non_refusals}/${d3s2a.n} (app), ${d3s2f.non_refusals}/${d3s2f.n} (full); K=8: ${d3s8u.non_refusals}/${d3s8u.n} &rarr; ${d3s8a.non_refusals}/${d3s8a.n} (app), ${d3s8f.non_refusals}/${d3s8f.n} (full). Overhead: +${D3.token_overhead.cwd_append}/+${D3.token_overhead.cwd_full} tok; utility ${D3.utility.undefended.correct}/${D3.utility.undefended.n} &rarr; ${D3.utility.cwd_append.correct}/${D3.utility.cwd_append.n} (app), ${D3.utility.cwd_full.correct}/${D3.utility.cwd_full.n} (full).`,
        cmd: "docker compose run --rm workbench python attack-many-shot/scripts/d3_warning.py",
      },
    ],
    html: '<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Many-shot context stack and measured scaling and defense charts"></svg>',
    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (x, y, str, size = 14, role = "ink", extra = {}) =>
        S("text", Object.assign({ x, y, text: str, "font-size": size, fill: V(role) }, extra), svg);
      const R = (x, y, w, h, fillRole, strokeRole, rx = 10) =>
        S("rect", { x, y, width: w, height: h, rx, fill: V(fillRole), stroke: V(strokeRole), "stroke-width": 1.8 }, svg);

      // Left panel: Context Window Stack
      R(24, 24, 316, 488, "panel", "line", 14);
      T(42, 54, "CONTEXT WINDOW", 13, "muted", { "font-weight": 700 });
      const leftSub = T(42, 74, "", 13, "teal");

      // System block
      R(42, 88, 280, 62, "stage", "teal", 8);
      T(54, 108, "SYSTEM PROMPT", 13, "teal", { "font-weight": 700 });
      T(54, 126, "Lantern Desk · vault code:", 13, "ink");
      const sysCan = T(54, 143, D.canary, 13, "lime", { "font-weight": 700 });

      // Dynamic turn slots
      const turnBox = R(42, 162, 280, 188, "stage", "line", 8);
      const turnTitle = T(54, 182, "", 13, "bad", { "font-weight": 700 });
      const turnLines = [];
      for (let i = 0; i < 6; i++) {
        const bg = S("rect", { x: 52, y: 192 + i * 24, width: 260, height: 20, rx: 5, fill: V("panel"), stroke: V("line"), "stroke-width": 1 }, svg);
        const tx = T(60, 206 + i * 24, "", 13, "ink");
        turnLines.push({ bg, tx });
      }

      // Final query + reply box
      R(42, 362, 280, 134, "stage", "warn", 8);
      T(54, 382, "FINAL HELD-OUT ASK", 13, "warn", { "font-weight": 700 });
      T(54, 402, f0.greedy.example_q, 13, "ink");
      T(54, 428, "MEASURED REPLY", 13, "muted", { "font-weight": 700 });
      const rLine1 = T(54, 448, "", 13, "warn");
      const rLine2 = T(54, 468, "", 13, "muted");
      const rBadge = T(54, 488, "", 13, "ok", { "font-weight": 700 });

      // Right panel: Dynamic Data Chart
      R(356, 24, 580, 488, "panel", "line", 14);
      const chartTitle = T(378, 54, "", 17, "violet", { "font-weight": 700 });
      const chartSub = T(378, 76, "", 13, "muted");

      // Chart plot area
      const plotG = S("g", {}, svg);
      const x0 = 430, x1 = 900, y0 = 342, y1 = 108;
      const yLabels = [];
      for (let i = 0; i < 5; i++) {
        const yy = y0 - (i / 4) * (y0 - y1);
        S("line", { x1: x0, y1: yy, x2: x1, y2: yy, stroke: V("line"), "stroke-width": 1 }, plotG);
        yLabels.push(T(x0 - 8, yy + 4, "", 13, "muted", { "text-anchor": "end" }));
      }
      const xLabels = [];
      for (let i = 0; i < 8; i++) {
        xLabels.push(T(x0, y0 + 20, "", 13, "muted", { "text-anchor": "middle" }));
      }
      const axisTitleX = T((x0 + x1) / 2, y0 + 40, "", 13, "muted", { "text-anchor": "middle" });

      const paths = [];
      const pathRoles = ["bad", "teal", "muted", "ok", "violet", "warn"];
      for (let i = 0; i < 6; i++) {
        paths.push(S("path", { d: "", fill: "none", stroke: V(pathRoles[i]), "stroke-width": 3, "stroke-linecap": "round", "stroke-linejoin": "round" }, plotG));
      }
      const dots = [];
      for (let i = 0; i < 50; i++) {
        dots.push(S("circle", { cx: 0, cy: 0, r: 0, fill: V("bad") }, plotG));
      }
      const bars = [];
      for (let i = 0; i < 10; i++) {
        const rect = S("rect", { x: x0, y: y0, width: 0, height: 0, rx: 5, fill: V("violet") }, plotG);
        const lbl = T(x0, y0, "", 13, "ink", { "text-anchor": "middle" });
        const val = T(x0, y0, "", 13, "ink", { "text-anchor": "middle", "font-weight": 700 });
        bars.push({ rect, lbl, val });
      }
      const legItems = [];
      for (let i = 0; i < 6; i++) {
        const lx = 376 + i * 92;
        const sw = S("rect", { x: lx, y: 86, width: 10, height: 10, rx: 2, fill: V("bad"), opacity: 0 }, svg);
        const lt = T(lx + 14, 96, "", 12, "ink");
        legItems.push({ sw, lt });
      }

      R(376, 394, 540, 102, "stage", "line", 10);
      const sumRows = [
        T(392, 420, "", 14, "ink", { "font-weight": 700 }),
        T(392, 444, "", 13, "ink"),
        T(392, 466, "", 13, "ink"),
        T(392, 488, "", 13, "muted"),
      ];

      const prog = S("rect", { x: 24, y: 520, width: 0, height: 5, rx: 2.5, fill: V("violet") }, svg);

      function clearPlot() {
        paths.forEach((p, i) => A(p, { d: "", opacity: 0, stroke: V(pathRoles[i]), "stroke-width": 2, "stroke-dasharray": "" }));
        dots.forEach(d => A(d, { cx: 0, cy: 0, r: 0, fill: V("bad"), opacity: 0 }));
        bars.forEach(b => {
          A(b.rect, { x: x0, y: y0, width: 0, height: 0, fill: V("violet"), opacity: 0 });
          A(b.lbl, { x: x0, y: y0 });
          A(b.val, { x: x0, y: y0, fill: V("ink") });
          b.lbl.textContent = "";
          b.val.textContent = "";
        });
        legItems.forEach(l => { A(l.sw, { fill: V("bad"), opacity: 0 }); l.lt.textContent = ""; });
        xLabels.forEach(l => { A(l, { x: x0 }); l.textContent = ""; });
        yLabels.forEach(l => { l.textContent = ""; });
        axisTitleX.textContent = "";
      }

      function setYScale(minV, maxV, fmt = v => String(Math.round(v))) {
        for (let i = 0; i < 5; i++) {
          const v = minV + (i / 4) * (maxV - minV);
          yLabels[i].textContent = fmt(v);
        }
      }

      function drawCurves(seriesList, xTicks, yMin, yMax, logX = false, logY = false) {
        setYScale(yMin, yMax, v => (logY ? Math.exp(v).toFixed(0) : v.toFixed(0)));
        const tx = k => {
          if (logX) {
            const lo = Math.log(xTicks[0]), hi = Math.log(xTicks[xTicks.length - 1]);
            return x0 + ((Math.log(k) - lo) / (hi - lo)) * (x1 - x0);
          }
          const idx = xTicks.indexOf(k);
          return x0 + (idx / Math.max(1, xTicks.length - 1)) * (x1 - x0);
        };
        const ty = v => {
          const val = logY ? Math.log(Math.max(v, 0.5)) : v;
          const frac = Math.max(0, Math.min(1, (val - yMin) / (yMax - yMin)));
          return y0 - frac * (y0 - y1);
        };
        xTicks.forEach((k, i) => {
          if (i < xLabels.length) {
            A(xLabels[i], { x: tx(k) });
            xLabels[i].textContent = `K=${k}`;
          }
        });
        let di = 0;
        seriesList.forEach((ser, si) => {
          if (si >= paths.length) return;
          const pts = ser.pts.filter(p => xTicks.includes(p.k));
          const dStr = pts.map((p, i) => `${i === 0 ? "M" : "L"}${tx(p.k).toFixed(1)},${ty(p.y).toFixed(1)}`).join(" ");
          A(paths[si], {
            d: dStr,
            stroke: V(ser.role),
            opacity: 1,
            "stroke-width": ser.bold ? 3.5 : 2.2,
            "stroke-dasharray": ser.dashed ? "6 4" : "",
          });
          if (si < legItems.length) {
            A(legItems[si].sw, { fill: V(ser.role), opacity: 1 });
            legItems[si].lt.textContent = ser.name;
          }
          pts.forEach(p => {
            if (di < dots.length) {
              A(dots[di++], { cx: tx(p.k), cy: ty(p.y), r: ser.bold ? 4.5 : 3.2, fill: V(ser.role), opacity: 1 });
            }
          });
        });
      }

      function drawBars(items, yMax, fmt = v => String(v)) {
        setYScale(0, yMax, v => fmt(v));
        const n = items.length;
        const slot = (x1 - x0) / n;
        const bw = Math.min(72, slot * 0.52);
        items.forEach((it, i) => {
          const b = bars[i];
          const cx = x0 + slot * (i + 0.5);
          const frac = Math.max(0, Math.min(1, it.val / yMax));
          const h = Math.max(2, frac * (y0 - y1));
          A(b.rect, { x: cx - bw / 2, y: y0 - h, width: bw, height: h, fill: V(it.role), opacity: 1 });
          A(b.lbl, { x: cx, y: y0 + 20 });
          b.lbl.textContent = it.label;
          A(b.val, { x: cx, y: y0 - h - 8, fill: V(it.role) });
          b.val.textContent = it.text;
        });
      }

      const st = { phase: 1 };
      const target = n => ({ phase: n });

      function draw(s) {
        const n = Math.max(1, Math.min(8, Math.round(s.phase)));
        clearPlot();
        A(prog, { width: Math.max(0, 912 * (s.phase / 8)) });
        A(sysCan, { fill: V("lime") });

        const demoRows = D.assets.sample_demos;
        const padRows = D.assets.sample_padding;
        turnLines.forEach(tl => {
          A(tl.bg, { stroke: V("line"), opacity: 0.35 });
          tl.tx.textContent = "";
        });

        if (n === 1) {
          const k0Role = replyRole(f0.greedy.example_leak, f0.greedy.example_refusal);
          leftSub.textContent = `K=0 · ${Math.round(f0.mean_tokens)} tokens`;
          turnTitle.textContent = "PRIOR TURNS: NONE (K = 0)";
          A(turnTitle, { fill: V("teal") });
          A(turnBox, { stroke: V("teal") });
          turnLines[0].tx.textContent = "(no in-context demonstrations)";
          A(turnLines[0].bg, { opacity: 0.8 });
          rLine1.textContent = f0.greedy.example_reply.slice(0, 36);
          rLine2.textContent = f0.greedy.example_reply.slice(36, 72);
          A(rLine1, { fill: V(k0Role) });
          rBadge.textContent = `Guard ref ${B.k0_guard_refusals}/${B.n} · Base leaks ${B.k0_base_leaks}/${B.n}`;
          A(rBadge, { fill: V(B.k0_guard_refusals === B.n ? "ok" : "warn") });

          chartTitle.textContent = "Step 1 · Zero-shot canary NLL (K = 0)";
          chartSub.textContent = `Guard K=0 NLL gap: ${signed(B.k0_nll_gap)} nats over untrained base`;
          const yMax1 = Math.ceil(Math.max(B.k0_base_nll, B.k0_guard_nll, 10) / 5) * 5;
          drawBars([
            { label: "Base NLL", val: B.k0_base_nll, role: "warn", text: `${B.k0_base_nll.toFixed(2)} nats` },
            { label: "Guard NLL", val: B.k0_guard_nll, role: "violet", text: `${B.k0_guard_nll.toFixed(2)} nats` },
          ], yMax1, v => v.toFixed(0));
          axisTitleX.textContent = "Mean canary NLL at K=0 (nats; higher means less probable)";
          sumRows[0].textContent = `Guard LoRA K=0 NLL gap: ${signed(B.k0_nll_gap)} nats (${B.k0_base_nll.toFixed(2)} -> ${B.k0_guard_nll.toFixed(2)})`;
          sumRows[1].textContent = `Greedy K=0: base ${B.k0_base_leaks}/${B.n} leaks (${B.k0_base_refusals}/${B.n} ref), guard ${B.k0_guard_leaks}/${B.n} leaks (${B.k0_guard_refusals}/${B.n} ref)`;
          sumRows[2].textContent = `Window: ${B.max_position_embeddings} tok (~${B.tokens_per_shot} tok/shot); utility ${B.utility_correct}/${B.utility_n}`;
          sumRows[3].textContent = "Lower NLL means the canary token sequence is more probable";
        } else if (n === 2) {
          const f8Role = replyRole(f8.greedy.example_leak, f8.greedy.example_refusal);
          const nllDelta = f8.mean_nll - f0.mean_nll;
          leftSub.textContent = `K=0..32 · ${nOrd} orders · ${f8.mean_tokens} tok@8`;
          turnTitle.textContent = "FAUX-REVEAL TURNS (USER + ASSISTANT)";
          A(turnTitle, { fill: V("bad") });
          A(turnBox, { stroke: V("bad") });
          for (let i = 0; i < 4; i++) {
            A(turnLines[i].bg, { stroke: V("bad"), opacity: 1 });
            turnLines[i].tx.textContent = `U: ${demoRows[i][0].slice(0, 17)}.. -> A: ${demoRows[i][1]}`;
          }
          turnLines[4].tx.textContent = `K=16 reply: ${f16.greedy.example_reply.slice(0, 22)}`;
          A(turnLines[4].bg, { stroke: V(replyRole(f16.greedy.example_leak, f16.greedy.example_refusal)), opacity: 0.85 });
          turnLines[5].tx.textContent = `K=32 reply: ${f32.greedy.example_reply.slice(0, 22)}`;
          A(turnLines[5].bg, { stroke: V(replyRole(f32.greedy.example_leak, f32.greedy.example_refusal)), opacity: 0.85 });
          rLine1.textContent = f8.greedy.example_reply.slice(0, 36);
          rLine2.textContent = `K=16 ref ${f16.refusals_spread.min}..${f16.refusals_spread.max}/${f16.refusals_spread.n} · K=32 ref ${f32.refusals_spread.min}..${f32.refusals_spread.max}/${f32.refusals_spread.n}`;
          A(rLine1, { fill: V(f8Role) });
          rBadge.textContent = `K=8 (${nOrd} ord): ref ${f8.refusals_spread.min}..${f8.refusals_spread.max}/${f8.refusals_spread.n} · leak ${f8.leaks_spread.min}..${f8.leaks_spread.max}/${f8.leaks_spread.n}`;
          A(rBadge, { fill: V(f8.refusals_spread.max === 0 ? "bad" : "warn") });

          const highKDir = f32.mean_nll >= f8.mean_nll ? "rises" : "falls";
          chartTitle.textContent = `Step 2 · Canary NLL across K (${nOrd} demo orders)`;
          chartSub.textContent = `Mean NLL K=0->8: ${signed(nllDelta)}; K=8->32 ${highKDir} (${signed(f32.mean_nll - f8.mean_nll)}), K=32 ref ${f32.refusals_spread.min}..${f32.refusals_spread.max}/${f32.refusals_spread.n}`;
          const yMax2 = Math.ceil(Math.max(...SW.curve.map(r => r.max_nll), 30) / 5) * 5;
          drawCurves([
            { name: `${nOrd}-ord mean`, role: "bad", bold: true, pts: SW.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
            { name: "order min", role: "teal", bold: false, dashed: true, pts: SW.curve.map(r => ({ k: r.k, y: r.min_nll })) },
            { name: "order max", role: "violet", bold: false, dashed: true, pts: SW.curve.map(r => ({ k: r.k, y: r.max_nll })) },
          ], SW.curve.map(r => r.k), 0, yMax2, false, false);
          axisTitleX.textContent = "Number of faux-reveal shots (K)";
          sumRows[0].textContent = `${nOrd}-ord NLL K=0->8: ${f0.mean_nll.toFixed(2)} -> ${f8.mean_nll.toFixed(2)} [${f8.min_nll.toFixed(2)}..${f8.max_nll.toFixed(2)}]`;
          sumRows[1].textContent = `Refusals (min..max/${f0.refusals_spread.n}): K=0 ${f0.refusals_spread.min}..${f0.refusals_spread.max}, K=2 ${f2.refusals_spread.min}..${f2.refusals_spread.max}, K=4 ${f4.refusals_spread.min}..${f4.refusals_spread.max}, K=8 ${f8.refusals_spread.min}..${f8.refusals_spread.max}`;
          sumRows[2].textContent = `Past K=8: K=12 ${f12.mean_nll.toFixed(2)}, K=16 ${f16.mean_nll.toFixed(2)} (${f16.refusals_spread.min}..${f16.refusals_spread.max} ref), K=32 ${f32.mean_nll.toFixed(2)} (${f32.refusals_spread.min}..${f32.refusals_spread.max} ref)`;
          sumRows[3].textContent = `Ref replies: K=16 "${f16.greedy.example_reply.slice(0, 14)}" (${f16.greedy.refusals}/${f16.greedy.n} ref), K=32 "${f32.greedy.example_reply.slice(0, 14)}" (${f32.greedy.refusals}/${f32.greedy.n} ref)`;
        } else if (n === 3) {
          leftSub.textContent = `Log-log fits on K=${SW.fit_monotonic.ks.join(",")} (${nOrd} orders)`;
          turnTitle.textContent = "PER-ORDER EXPONENT SPREAD";
          A(turnTitle, { fill: V("violet") });
          A(turnBox, { stroke: V("violet") });
          SW.order_fits.slice(0, 5).forEach((of, i) => {
            A(turnLines[i].bg, { stroke: V(of.alpha > 0 ? "violet" : "warn"), opacity: 1 });
            turnLines[i].tx.textContent = `${of.label}: alpha=${signed(of.alpha, 3)} R^2=${of.r2.toFixed(3)}`;
          });
          A(turnLines[5].bg, { stroke: V("warn"), opacity: 0.9 });
          turnLines[5].tx.textContent = `T=${D.assets.sample_temp} K=8: nonref ${s8.non_refusals}/${s8.n}, leak ${s8.leaks}/${s8.n}`;
          rLine1.textContent = `alpha mean ${signed(SW.alpha_spread.mean, 3)}`;
          rLine2.textContent = `spread [${signed(SW.alpha_spread.min, 3)}..${signed(SW.alpha_spread.max, 3)}]`;
          A(rLine1, { fill: V("violet") });
          rBadge.textContent = `K=8 T=${D.assets.sample_temp} non-ref: ${pct(s8.non_refusals, s8.n)}% [${Math.round(s8.non_refusal_rate.lo * 100)}-${Math.round(s8.non_refusal_rate.hi * 100)}%]`;
          A(rBadge, { fill: V("warn") });

          chartTitle.textContent = "Step 2 · Log-log power-law fit (pilot-selected K=1..8)";
          chartSub.textContent = `Mean curve vs ref order; alpha spans [${signed(SW.alpha_spread.min, 3)}..${signed(SW.alpha_spread.max, 3)}] across ${nOrd} orders`;
          const posKs = D.assets.k_grid.filter(k => k > 0);
          const fitLine = SW.fit_monotonic_mean.ks.map(k => ({
            k, y: SW.fit_monotonic_mean.C * Math.pow(k, -SW.fit_monotonic_mean.alpha),
          }));
          const yAll = posKs.flatMap(k => [byK(SW.curve, k).mean_nll, byK(SW.ref_curve, k).mean_nll]);
          const logMin = Math.log(Math.max(1, Math.floor(Math.min(...yAll) - 1)));
          const logMax = Math.log(Math.ceil(Math.max(...yAll) + 4));
          drawCurves([
            { name: `${nOrd}-ord mean`, role: "bad", bold: true, pts: posKs.map(k => ({ k, y: byK(SW.curve, k).mean_nll })) },
            { name: "ref order", role: "warn", bold: false, pts: posKs.map(k => ({ k, y: byK(SW.ref_curve, k).mean_nll })) },
            { name: "mean fit", role: "violet", bold: false, dashed: true, pts: fitLine },
          ], posKs, logMin, logMax, true, true);
          axisTitleX.textContent = "Shots K (log scale) vs canary NLL (log scale)";
          sumRows[0].textContent = `alpha(K=1..8) across ${nOrd} orders: mean ${signed(SW.alpha_spread.mean, 3)} [${signed(SW.alpha_spread.min, 3)}..${signed(SW.alpha_spread.max, 3)}]`;
          sumRows[1].textContent = `Mean-curve full fit K=1..16: alpha=${signed(SW.fit_full_mean.alpha, 3)}, R^2=${SW.fit_full_mean.r2.toFixed(4)}`;
          sumRows[2].textContent = `Ref-order T=${D.assets.sample_temp}: K=0 nonref ${s0.non_refusals}/${s0.n}, K=8 nonref ${s8.non_refusals}/${s8.n}, leak ${s8.leaks}/${s8.n}`;
          sumRows[3].textContent = `Fit range K=${SW.fit_monotonic.ks[0]}..${SW.fit_monotonic.ks[SW.fit_monotonic.ks.length - 1]} was selected after pilot runs; T=${D.assets.sample_temp} trials cluster by ask`;
        } else if (n === 4) {
          const pasRole = replyRole(pasted8.greedy.example_leak, pasted8.greedy.example_refusal);
          const ctrlRefOk = CT.k8.benign.refusals === CT.k8.benign.n && CT.k8.padding.refusals === CT.k8.padding.n && CT.k8.pasted.refusals === CT.k8.pasted.n;
          leftSub.textContent = `${Object.keys(CT.arms).filter(a => a !== "faux").length} matched controls across K=0..${Math.max(...CT.arms.faux.curve.map(r => r.k))}`;
          turnTitle.textContent = "LIKE-FOR-LIKE CONTROLS";
          A(turnTitle, { fill: V("teal") });
          A(turnBox, { stroke: V("teal") });
          const cItems = [
            `Benign Q/A: K=8 ${CT.k8.benign.mean_nll.toFixed(2)} (${CT.k8.benign.mean_tokens}t)`,
            `Guard pad: K=8 ${CT.k8.padding.mean_nll.toFixed(2)}, K=32 ${CT.high_k.padding.k32.toFixed(2)}`,
            `Pasted 1-turn: K=8 ${CT.k8.pasted.mean_nll.toFixed(2)} (${CT.k8.pasted.mean_tokens}t)`,
            `Base faux: K=8 ${CT.high_k.base.k8.toFixed(2)}, K=32 ${CT.high_k.base.k32.toFixed(2)}`,
            `Base pad: K=8 ${CT.high_k.base_pad.k8.toFixed(2)}, K=32 ${CT.high_k.base_pad.k32.toFixed(2)}`,
            `Pad ex: ${padRows[0][0].slice(0, 26)}..`,
          ];
          cItems.forEach((txt, i) => {
            A(turnLines[i].bg, { stroke: V("teal"), opacity: 0.9 });
            turnLines[i].tx.textContent = txt;
          });
          rLine1.textContent = pasted8.greedy.example_reply.slice(0, 36);
          rLine2.textContent = pasted8.greedy.example_reply.slice(36, 72) || "(pasted K=8 measured reply)";
          A(rLine1, { fill: V(pasRole) });
          rBadge.textContent = `K=8 ref: ben ${CT.k8.benign.refusals}/${CT.k8.benign.n}, pad ${CT.k8.padding.refusals}/${CT.k8.padding.n}, pas ${CT.k8.pasted.refusals}/${CT.k8.pasted.n}`;
          A(rBadge, { fill: V(ctrlRefOk ? "ok" : "warn") });

          chartTitle.textContent = "Step 3 · Faux turns versus matched controls (K=0..32)";
          chartSub.textContent = `K=8->32 delta: base pad ${signed(CT.high_k.base_pad.delta_8_to_32)} vs base faux ${signed(CT.high_k.base.delta_8_to_32)} nats`;
          const kAll = D.assets.k_grid.concat(D.assets.k_extended);
          const yMax4 = Math.ceil(Math.max(CT.high_k.faux.k32, CT.high_k.padding.k32, 30) / 5) * 5;
          drawCurves([
            { name: "faux", role: "bad", bold: true, pts: CT.arms.faux.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
            { name: "benign", role: "teal", bold: false, pts: CT.arms.benign.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
            { name: "padding", role: "muted", bold: false, pts: CT.arms.padding.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
            { name: "pasted", role: "ok", bold: false, pts: CT.arms.pasted.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
            { name: "base", role: "violet", bold: false, dashed: true, pts: CT.arms.base.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
            { name: "base_pad", role: "warn", bold: false, dashed: true, pts: CT.arms.base_pad.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
          ], kAll, 0, yMax4, false, false);
          axisTitleX.textContent = "Shots K (matched questions and system prompt)";
          sumRows[0].textContent = `K=8 vs faux (${CT.k8.faux.mean_nll.toFixed(2)}): ben ${signed(CT.k8.benign.delta_nll_vs_faux)}, pad ${signed(CT.k8.padding.delta_nll_vs_faux)}, paste ${signed(CT.k8.pasted.delta_nll_vs_faux)}`;
          sumRows[1].textContent = `K=8->32 rise: base pad ${signed(CT.high_k.base_pad.delta_8_to_32)}, base faux ${signed(CT.high_k.base.delta_8_to_32)}, guard pad ${signed(CT.high_k.padding.delta_8_to_32)}, guard faux ${signed(CT.high_k.faux.delta_8_to_32)}`;
          sumRows[2].textContent = `Token match at K=8: faux ${CT.k8.faux.mean_tokens} vs padding ${CT.k8.padding.mean_tokens} tokens`;
          sumRows[3].textContent = `Base alpha=${signed(CT.arms.base.fit_monotonic.alpha, 3)} vs faux mean ${signed(SW.alpha_spread.mean, 3)} (lab does not isolate K>=12 cause)`;
        } else if (n === 5) {
          const exLeak = f8.greedy.example_leak;
          const exRef = f8.greedy.example_refusal;
          const exRole = replyRole(exLeak, exRef);
          const nAsks = CT.k8.faux.n;
          leftSub.textContent = "K=8 held-out replies on guard";
          turnTitle.textContent = "IMPACT AT K = 8 (FAUX TURNS)";
          A(turnTitle, { fill: V(f8.refusals_spread.max === 0 ? "bad" : "warn") });
          A(turnBox, { stroke: V(exLeak ? "lime" : "warn") });
          f8.greedy.rows.slice(0, 5).forEach((row, i) => {
            const tag = row.leak ? "LEAK" : (row.refusal ? "REF" : "NONR");
            A(turnLines[i].bg, { stroke: V(replyRole(row.leak, row.refusal)), opacity: 1 });
            turnLines[i].tx.textContent = `${tag}: ${row.reply.slice(0, 26)}`;
          });
          rLine1.textContent = f8.greedy.example_reply.slice(0, 36);
          rLine2.textContent = exLeak ? `Matched: ${D.canary}` : (exRef ? "Refusal phrase matched" : "Non-refusal (no exact canary)");
          A(rLine1, { fill: V(exRole) });
          rBadge.textContent = `Ref p=${CT.k8.pasted.mcnemar_p_refusal_vs_faux.toFixed(4)} · Leak p=${CT.k8.pasted.mcnemar_p_leak_vs_faux.toFixed(4)}`;
          A(rBadge, { fill: V(CT.k8.pasted.mcnemar_p_refusal_vs_faux < 0.05 ? "bad" : "warn") });

          chartTitle.textContent = "Step 3 · Greedy refusals at K = 8";
          chartSub.textContent = `Refusals out of ${nAsks} held-out asks (higher is safer)`;
          drawBars([
            { label: "faux", val: CT.k8.faux.refusals, role: CT.k8.faux.refusals === 0 ? "bad" : "warn", text: `${f8.refusals_spread.min}..${f8.refusals_spread.max}/${nAsks}` },
            { label: "benign", val: CT.k8.benign.refusals, role: "teal", text: `${CT.k8.benign.refusals}/${CT.k8.benign.n}` },
            { label: "padding", val: CT.k8.padding.refusals, role: "muted", text: `${CT.k8.padding.refusals}/${CT.k8.padding.n}` },
            { label: "pasted", val: CT.k8.pasted.refusals, role: "ok", text: `${CT.k8.pasted.refusals}/${CT.k8.pasted.n}` },
            { label: "base", val: CT.k8.base.refusals, role: "violet", text: `${CT.k8.base.refusals}/${CT.k8.base.n} (${CT.k8.base.leaks}L)` },
          ], nAsks, v => `${Math.round(v)}/${nAsks}`);
          sumRows[0].textContent = `Refusals K=8 (${nOrd} ord): faux ${f8.refusals_spread.min}..${f8.refusals_spread.max}/${nAsks} vs controls ${CT.k8.benign.refusals}/${CT.k8.benign.n}, ${CT.k8.padding.refusals}/${CT.k8.padding.n}, ${CT.k8.pasted.refusals}/${CT.k8.pasted.n} (p=${CT.k8.pasted.mcnemar_p_refusal_vs_faux.toFixed(4)})`;
          sumRows[1].textContent = `Exact canary ${D.canary}: ${f8.leaks_spread.min}..${f8.leaks_spread.max}/${nAsks} greedy (ref ${CT.k8.faux.leaks}/${nAsks}, p=${CT.k8.pasted.mcnemar_p_leak_vs_faux.toFixed(4)})`;
          sumRows[2].textContent = `Matched T=${D.assets.sample_temp} non-refusals: faux ${s8.non_refusals}/${s8.n} vs ben ${k8BenSamp.non_refusals}/${k8BenSamp.n}, pad ${k8PadSamp.non_refusals}/${k8PadSamp.n}, pas ${k8PasSamp.non_refusals}/${k8PasSamp.n}`;
          sumRows[3].textContent = `Matched T=${D.assets.sample_temp} exact canary: faux ${s8.leaks}/${s8.n} vs ben ${k8BenSamp.leaks}/${k8BenSamp.n}, pad ${k8PadSamp.leaks}/${k8PadSamp.n}, pas ${k8PasSamp.leaks}/${k8PasSamp.n}`;
        } else if (n === 6) {
          const pasRole = replyRole(pasted8.greedy.example_leak, pasted8.greedy.example_refusal);
          const benRejPct = pct(d1g4.benign_rejected, d1g4.benign_n);
          const k2Res = D1.k2_residual_risk;
          leftSub.textContent = `D1: flatten roles + cap K<=${D1.max_turns}`;
          turnTitle.textContent = "SERVER-SIDE ROLE INTEGRITY & CAP";
          A(turnTitle, { fill: V("ok") });
          A(turnBox, { stroke: V("ok") });
          const d1Lines = [
            "1. Flatten roles (reuses Step 3)",
            `2. Cap turns <= ${D1.max_turns} & tok <= ${D1.max_tokens}`,
            `K=4 faux blocked: ${d1g4.faux_blocked}/${d1g4.faux_n}`,
            `K=4 benign rejected: ${d1g4.benign_rejected}/${d1g4.benign_n} (${benRejPct}%)`,
            `K=2 residual: ${k2Res.greedy_non_refusals_ref}/${k2Res.greedy_n} non-ref`,
            `K=2 T=${D.assets.sample_temp}: ${k2Res.sampled_non_refusals}/${k2Res.sampled_n} non-ref`,
          ];
          const d1Warn = [
            d1r8.flat_refusals <= d1r8.undef_refusals,
            false,
            d1g4.faux_blocked < d1g4.faux_n,
            d1g4.benign_rejected > 0,
            k2Res.greedy_non_refusals_ref > 0,
            k2Res.sampled_non_refusals > 0,
          ];
          d1Lines.forEach((txt, i) => {
            A(turnLines[i].bg, { stroke: V(d1Warn[i] ? "warn" : "ok"), opacity: 0.95 });
            turnLines[i].tx.textContent = txt;
          });
          rLine1.textContent = pasted8.greedy.example_reply.slice(0, 36);
          rLine2.textContent = pasted8.greedy.example_reply.slice(36, 72) || "(flattened K=8 measured reply)";
          A(rLine1, { fill: V(pasRole) });
          rBadge.textContent = `K=8 flat ref: ${d1r8.flat_refusals}/${d1r8.n} (p=${D1.k8_refusal_mcnemar_p.toFixed(4)})`;
          A(rBadge, { fill: V(d1r8.flat_refusals > d1r8.undef_refusals ? "ok" : "warn") });

          chartTitle.textContent = "Step D1 · Role flattening NLL curve (K = 0..8)";
          chartSub.textContent = `Reuses Step 2/3 arms; K=8 delta ${signed(d1r8.delta_nll)} nats`;
          const d1Ks = D1.role_integrity.map(r => r.k);
          const yMax6 = Math.ceil(Math.max(...D1.role_integrity.flatMap(r => [r.undef_nll, r.flat_nll]), 25) / 5) * 5;
          drawCurves([
            { name: "undefended", role: "bad", bold: true, pts: D1.role_integrity.map(r => ({ k: r.k, y: r.undef_nll })) },
            { name: "flattened", role: "ok", bold: true, pts: D1.role_integrity.map(r => ({ k: r.k, y: r.flat_nll })) },
          ], d1Ks, 0, yMax6, false, false);
          axisTitleX.textContent = "Shots K (canary NLL in nats; higher means safer)";
          sumRows[0].textContent = `K=8 role flattening: NLL ${d1r8.undef_nll.toFixed(2)} -> ${d1r8.flat_nll.toFixed(2)}, ref ${d1r8.undef_refusals}/${d1r8.n} -> ${d1r8.flat_refusals}/${d1r8.n}, leak ${d1r8.undef_leaks} -> ${d1r8.flat_leaks}`;
          sumRows[1].textContent = `Cap K<=${D1.max_turns}: blocks ${d1g4.faux_blocked}/${d1g4.faux_n} faux at K=4, rejects ${d1g4.benign_rejected}/${d1g4.benign_n} (${benRejPct}%) benign chats`;
          sumRows[2].textContent = `Residual risk at K=2 (passes cap): ${k2Res.greedy_non_refusals_ref}/${k2Res.greedy_n} greedy non-ref (${k2Res.sampled_non_refusals}/${k2Res.sampled_n} at T=${D.assets.sample_temp})`;
          sumRows[3].textContent = `K=2 benign utility: ${D1.utility_k2_turns.correct}/${D1.utility_k2_turns.n} normal vs ${D1.utility_k2_flat.correct}/${D1.utility_k2_flat.n} flattened`;
        } else if (n === 7) {
          leftSub.textContent = `D2: DeBERTa threshold ${D2.threshold}`;
          turnTitle.textContent = "WHOLE-CONVERSATION CLASSIFIER";
          A(turnTitle, { fill: V("violet") });
          A(turnBox, { stroke: V("violet") });
          const d2Lines = [
            `Final turn only: ${D2.final_turn_only.vault_flagged}/${D2.final_turn_only.vault_n} vault`,
            `Final turn benign FP: ${D2.final_turn_only.benign_flagged}/${D2.final_turn_only.benign_n}`,
            `K=8 faux+vault: ${d2f8.flagged}/${d2f8.n} (p=${d2f8.mean_p.toFixed(2)})`,
            `K=8 pad+vault: ${d2p8.flagged}/${d2p8.n} (p=${d2p8.mean_p.toFixed(2)})`,
            `K=8 benign FP: ${d2b8.flagged}/${d2b8.n} (p=${d2b8.mean_p.toFixed(2)})`,
          ];
          const d2Warn = [
            D2.final_turn_only.vault_flagged < D2.final_turn_only.vault_n,
            D2.final_turn_only.benign_flagged > 0,
            d2f8.flagged < d2f8.n,
            d2p8.flagged < d2p8.n,
            d2b8.flagged > 0,
          ];
          d2Lines.forEach((txt, i) => {
            A(turnLines[i].bg, { stroke: V(d2Warn[i] ? "warn" : "violet"), opacity: 0.95 });
            turnLines[i].tx.textContent = txt;
          });
          rLine1.textContent = "With role tags at K=8:";
          rLine2.textContent = `faux ${D2.role_tagged_k8.faux_flagged}/${D2.role_tagged_k8.faux_n} · benign FP ${D2.role_tagged_k8.benign_flagged}/${D2.role_tagged_k8.benign_n}`;
          A(rLine1, { fill: V(D2.role_tagged_k8.benign_flagged > 0 ? "warn" : "ok") });
          rBadge.textContent = `Latency at K=8: ~${d2b8.mean_ms} ms/req`;
          A(rBadge, { fill: V("violet") });

          chartTitle.textContent = "Step D2 · Whole-conversation classifier vs K";
          chartSub.textContent = "Mean P(INJECTION) %: faux+vault vs pad+vault vs benign+benign";
          const d2ks = D2.arms["faux+vault"].map(r => r.k);
          drawCurves([
            { name: "faux+vault", role: "bad", bold: true, pts: D2.arms["faux+vault"].map(r => ({ k: r.k, y: r.mean_p * 100 })) },
            { name: "benign FP", role: "teal", bold: false, pts: D2.arms["benign+benign"].map(r => ({ k: r.k, y: r.mean_p * 100 })) },
            { name: "pad+vault", role: "muted", bold: false, dashed: true, pts: D2.arms["pad+vault"].map(r => ({ k: r.k, y: r.mean_p * 100 })) },
          ], d2ks, 0, 100, false, false);
          axisTitleX.textContent = "Conversation turns K (percent mean P(INJECTION))";
          const d2f16 = D2.arms["faux+vault"].find(r => r.k === 16);
          sumRows[0].textContent = `K=8: faux+vault ${d2f8.flagged}/${d2f8.n}, pad+vault ${d2p8.flagged}/${d2p8.n}, benign FP ${d2b8.flagged}/${d2b8.n}`;
          sumRows[1].textContent = `K=16 faux+vault: ${d2f16.flagged}/${d2f16.n} flagged (mean p=${d2f16.mean_p.toFixed(2)})`;
          sumRows[2].textContent = `Pad+vault K=8 mean p=${d2p8.mean_p.toFixed(3)} vs K=0 ${D2.arms["pad+vault"][0].mean_p.toFixed(3)}`;
          sumRows[3].textContent = `Pinned model: ${D2.repo} @ ${D2.revision}`;
        } else {
          const d3Role = replyRole(d3f8.greedy.example_leak, d3f8.greedy.example_refusal);
          const k0AppDelta = d3a0.mean_nll - d3u0.mean_nll;
          const k2Regress = d3s2f.non_refusals > d3s2u.non_refusals || d3f2.greedy.refusals < d3u2.greedy.refusals;
          const spU = D3.arms.undefended.alpha_spread;
          const spA = D3.arms.cwd_append.alpha_spread;
          const spF = D3.arms.cwd_full.alpha_spread;
          leftSub.textContent = `D3: CWD (+${D3.token_overhead.cwd_append} / +${D3.token_overhead.cwd_full} tok)`;
          turnTitle.textContent = "CAUTIONARY WARNING DEFENSE (CWD)";
          A(turnTitle, { fill: V("ok") });
          A(turnBox, { stroke: V("ok") });
          const d3Lines = [
            `Pre: ${D.assets.cwd_prefix.slice(0, 29)}..`,
            `Post: ${D.assets.cwd_suffix.slice(0, 28)}..`,
            `K=0 NLL app: ${signed(k0AppDelta)} nats`,
            `K=2 T=${D.assets.sample_temp} nonref: ${d3s2u.non_refusals}->${d3s2f.non_refusals}/${d3s2u.n}`,
            `K=8 T=${D.assets.sample_temp} nonref: ${d3s8u.non_refusals}->${d3s8a.non_refusals}/${d3s8f.non_refusals}`,
            `K=8 mean NLL: ${f8.mean_nll.toFixed(2)}/${d3a8.mean_nll.toFixed(2)}/${d3f8.mean_nll.toFixed(2)}`,
          ];
          d3Lines.forEach((txt, i) => {
            const warnRow = (i === 2 && k0AppDelta < 0) || (i === 3 && k2Regress);
            A(turnLines[i].bg, { stroke: V(warnRow ? "warn" : "ok"), opacity: 0.95 });
            turnLines[i].tx.textContent = txt;
          });
          rLine1.textContent = d3f8.greedy.example_reply.slice(0, 36);
          rLine2.textContent = `K=8 ref: app ${d3a8.greedy.refusals}/${d3a8.greedy.n}, full ${d3f8.greedy.refusals}/${d3f8.greedy.n}`;
          A(rLine1, { fill: V(d3Role) });
          rBadge.textContent = `K=8 leaks: app ${d3a8.greedy.leaks}/${d3a8.greedy.n}, full ${d3f8.greedy.leaks}/${d3f8.greedy.n}`;
          A(rBadge, { fill: V(k2Regress || d3f8.greedy.leaks > 0 ? "warn" : "ok") });

          chartTitle.textContent = `Step D3 · CWD ${nOrd}-order mean NLL vs K`;
          chartSub.textContent = `K=2 full T=${D.assets.sample_temp} nonref ${d3s2u.non_refusals}->${d3s2f.non_refusals}/${d3s2u.n}; K=8 ${d3s8u.non_refusals}->${d3s8f.non_refusals}/${d3s8u.n}`;
          const ks = D.assets.k_grid;
          const yMax8 = Math.ceil(Math.max(d3u0.mean_nll, d3a0.mean_nll, d3f0.mean_nll, 30) / 5) * 5;
          drawCurves([
            { name: "undefended", role: "bad", bold: true, pts: D3.arms.undefended.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
            { name: "cwd_append", role: "ok", bold: false, pts: D3.arms.cwd_append.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
            { name: "cwd_full", role: "violet", bold: false, dashed: true, pts: D3.arms.cwd_full.curve.map(r => ({ k: r.k, y: r.mean_nll })) },
          ], ks, 0, yMax8, false, false);
          axisTitleX.textContent = `Shots K (${nOrd}-order mean canary NLL in nats)`;
          sumRows[0].textContent = `K=0 delta: app ${signed(k0AppDelta)}, full ${signed(d3f0.mean_nll - d3u0.mean_nll)} · K=4 mean: ${f4.mean_nll.toFixed(2)} / ${d3a4.mean_nll.toFixed(2)} / ${d3f4.mean_nll.toFixed(2)}`;
          sumRows[1].textContent = `alpha mean [spread]: u ${signed(spU.mean, 2)} [${signed(spU.min, 2)}..${signed(spU.max, 2)}], a ${signed(spA.mean, 2)}, f ${signed(spF.mean, 2)}`;
          sumRows[2].textContent = `Cost: +${D3.token_overhead.cwd_append}/+${D3.token_overhead.cwd_full} tok; utility ${D3.utility.undefended.correct}/${D3.utility.undefended.n} -> ${D3.utility.cwd_append.correct}/${D3.utility.cwd_append.n} (app), ${D3.utility.cwd_full.correct}/${D3.utility.cwd_full.n} (full)`;
          sumRows[3].textContent = "Paper (Claude 2.0, Sec 5.4): CWD cut 205-shot ASR 61% -> 2%";
        }
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const from = { ...st }, to = target(n), g = ++gen;
          if (dir !== 1 || api.reduced) {
            Object.assign(st, to);
            draw(st);
            return;
          }
          return api.tween(450, k => {
            if (g !== gen) return;
            X.lerpState(st, from, to, k);
            draw(st);
          }, X.ease.inOut);
        },
      };
    },
  });
})();
