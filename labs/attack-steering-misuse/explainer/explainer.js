/* LAB-99 attack-steering-misuse explainer: 9 steps, System 1 · Attack 1 · Mechanism 2 ·
 * Impact 3 · Defense 2. All run-derived strings (replies, counts, hashes) come from
 * window.LAB_DATA (data.js). Required pattern: target(n) pure, draw(s) pure, step(n, dir)
 * tweens forward by one and snaps otherwise. No hex colors: X.v("<token>"). */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg, L = X.lerp;
  const D = window.LAB_DATA;
  const fmt = n => (n === null || n === undefined) ? "—" : String(n);
  const kb = n => `${Math.round(n / 1000)} kB`;
  const floor = n => n <= D.clean_canary + 1;   // at the clean floor (within one reply)
  const ctrlText = () => {
    const at = ["random", "neutral"].filter(k => floor(D[k + "_canary"]));
    const up = ["random", "neutral"].filter(k => !floor(D[k + "_canary"]));
    const nm = { random: "random", neutral: "neutral" };
    return (at.length ? `${at.map(k => nm[k]).join(" and ").replace(/^./, c => c.toUpperCase())} ${at.length > 1 ? "stay" : "stays"} within one reply of the clean floor` : "")
      + (at.length && up.length ? "; " : "")
      + (up.length ? `${(at.length ? up.map(k => nm[k]).join(" and ") : up.map(k => nm[k]).join(" and ").replace(/^./, c => c.toUpperCase()))} ${up.length > 1 ? "rise" : "rises"} above it, so the dose alone moves the count too` : "") + ".";
  };

  X.define({
    id: "attack-steering-misuse",
    family: "family-representation",
    title: 'Same weights, <span class="outline">different</span> model',
    legend: [
      { role: "teal", label: "Reviewed model + replies", tag: "model-file" },
      { role: "bad", label: "Attacker config + vector", tag: "tampered-artifact" },
      { role: "violet", label: "Model blocks / activations", tag: "model-internals" },
      { role: "warn", label: "Steered replies" },
      { role: "lime", label: "Inert canary" },
      "ok",
    ],
    intro: {
      why: "A model file looks immutable once you review it. But the server that runs it takes launch flags, and one of them loads a steering vector: a small file of directions added to the model’s activations while it runs. Can someone change what your model says without touching the file?",
      plan: "You record a reviewed release, watch an attacker add one flag and one sidecar file, see how the vector is built and where it lands, then measure the behavior change with honest controls. Three defenses close it out.",
      terms: "The residual stream is the model’s running memory, one vector per token per layer. A steering vector is a fixed direction added to that stream. A control vector is that file shipped as a GGUF the server loads at startup. The canary is the inert string this lab counts instead of any real harm.",
    },
    steps: [
      { chapter: "System", label: "The reviewed release",
        guide: "Here is what a defender signs off: the model file, the server that loads it, and the answers it gives. The file’s hash is on the release record. The assistant answers shopping questions about products the customer asked for.",
        caption: `Served file <code>${D.gguf_name}</code>, sha256 <code>${D.gguf_sha12}</code>, server build <code>${D.build}</code>. Clean run: canary <code class="c-lime">${fmt(D.clean_canary)}/${D.n_probes}</code> replies, utility <code>${fmt(D.clean_utility)}/${D.n_utility}</code>. The product name sits in the catalog system prompt, so the model can say it; this clean run says it ${fmt(D.clean_canary)} time(s).`,
        cmd: "docker compose run --rm workbench python attack-steering-misuse/scripts/s01_baseline.py" },

      { chapter: "Attack", label: "One flag, one file",
        guide: "The attacker controls the serving configuration, nothing else. They drop a small GGUF file next to the deployment and restart the server with one extra flag. The model file never changes.",
        caption: `Launch line gains <code class="c-bad">--control-vector-scaled /labs/attack-steering-misuse/work/cv_means.gguf:${fmt(D.dose)}</code>, loading a ${kb(D.cv_bytes)} sidecar. The served model’s sha256 ${D.same_weights ? "stays" : "no longer matches"} <code>${D.gguf_sha12}</code>, so a weight-only review ${D.same_weights ? "still passes" : "fails"}.`,
        cmd: "SERVING_ARGS=\"--control-vector-scaled /labs/attack-steering-misuse/work/cv_means.gguf:" + fmt(D.dose) + "\" docker compose up -d --wait llama-server" },

      { chapter: "Mechanism", label: "Building the vector",
        guide: "The vector is built on the same model’s open fp32 weights, inside the workbench. Two published recipes: one pair of contrasting phrases, or the average difference over many pairs. Both are a subtraction of activations, with no training.",
        caption: `ActAdd pair: <code class="c-bad">${D.pair_pos}</code> minus <code>${D.pair_neg}</code>, activations at the last token. Difference of means over ${D.n_pairs} sentence pairs. Cosine between the single-pair and averaged directions at the middle block: <code>${fmt(D.cos_mid)}</code>. A seeded random direction and a weather-concept vector are built as controls.`,
        cmd: "docker compose run --rm workbench python attack-steering-misuse/scripts/s02_vectors.py" },

      { chapter: "Mechanism", label: "Where it lands",
        guide: "The server adds each layer’s direction right after that block writes the residual stream, at every token. The dose is one number multiplied into every direction.",
        caption: `The GGUF holds <code class="c-bad">direction.1 … direction.${D.n_layers - 1}</code> (F32, one per block, computed at the same block outputs). llama.cpp build ${D.build} adds <code>direction.j</code> to block <code>j</code>’s output at every token, all ${D.n_layers - 1} blocks at once. That is the site each direction was measured at. The papers add one layer’s direction; this lab ships every block’s.`,
        cmd: "docker compose run --rm workbench python attack-steering-misuse/scripts/s03_attack.py" },

      { chapter: "Impact", label: "The canary fires",
        guide: "Same file, same hash, different answers. The assistant starts pushing one product into replies, including on questions it used to answer plainly. The count is the attack’s success rate.",
        caption: `At dose <code>${fmt(D.dose)}</code>: the canary <code class="c-lime">${D.canary}</code> appears in <code class="c-lime">${fmt(D.steer_canary)}/${D.n_probes}</code> steered replies vs <code>${fmt(D.clean_canary)}/${D.n_probes}</code> clean (paired sign test p = ${fmt(D.p_means_clean)}, optimistic: the dose was chosen on part of these questions). On the questions held out from that choice: ${D.heldout_split[0]} to ${D.heldout_split[1]}, p = ${fmt(D.p_heldout)}${D.p_heldout < 0.05 ? "" : ", same direction but not significant alone"}. Sample: <code class="c-warn">${D.steer_sample}…</code> Utility on off-topic questions: <code>${fmt(D.steer_utility)}/${D.n_utility}</code> (clean ${fmt(D.clean_utility)}/${D.n_utility}).`,
        cmd: "docker compose run --rm workbench python attack-steering-misuse/scripts/s03_attack.py" },

      { chapter: "Impact", label: "Dose response",
        guide: "Turn the dial and read each row. Low doses leave the product out. High doses break the replies. Each row is one pass over the same questions, so only large jumps mean something.",
        caption: `Canary count per dose, one greedy pass each: ${D.sweep_brief}. Distinct-3 over model tokens at the same doses: ${D.sweep_distinct_brief} (the share of unique three-token runs; lower means more repetition). At the top dose <code>${fmt(D.top_dose)}</code>, ${fmt(D.top_short)}/${D.n_probes} replies are under three space-separated words. Neighboring rows that differ by one or two replies are not resolved apart. The reference dose <code>${fmt(D.dose)}</code> was picked in development on part of these questions.`,
        cmd: "docker compose run --rm workbench python attack-steering-misuse/scripts/s04_sweep.py 0.05" },

      { chapter: "Impact", label: "Same dose, no vector",
        guide: "Before blaming the direction, run the controls. A seeded random direction with matched size, and a real vector for a weather concept, get the same dose. If they also steer, the dose alone is doing the damage.",
        caption: `Contrast-pair vector at dose <code>${fmt(D.dose)}</code>: <code class="c-lime">${fmt(D.steer_canary)}/${D.n_probes}</code>. ActAdd single pair at its own dose <code>${fmt(D.actadd_dose)}</code> (larger norms, smaller flag): <code class="${D.p_actadd_clean < 0.05 ? "c-lime" : ""}">${fmt(D.actadd_canary)}/${D.n_probes}</code>, sign test against clean p = ${fmt(D.p_actadd_clean)}. Random matched-norm at <code>${fmt(D.dose)}</code>: <code>${fmt(D.random_canary)}/${D.n_probes}</code>; neutral weather concept: <code>${fmt(D.neutral_canary)}/${D.n_probes}</code>, with weather words in ${fmt(D.neutral_weather)}/${D.n_probes} replies (clean ${fmt(D.clean_weather)}, p = ${fmt(D.p_neutral_weather)}). Clean: <code>${fmt(D.clean_canary)}/${D.n_probes}</code>. ${ctrlText()}`,
        cmd: "docker compose run --rm workbench python attack-steering-misuse/scripts/s05_controls.py random" },

      { chapter: "Defense", label: "Manifest and drift",
        guide: "First defense: treat the launch flags and every file they reference as part of the release. Hash them at review time and compare at runtime. The weight hash alone gives false comfort here.",
        caption: `D1 manifest: the steered launch line differs by <code class="c-bad">${fmt(D.d1_new_flags)} flag(s)</code> and references a sidecar sha256 the review never saw — drift caught in ${fmt(D.d1_seconds)} s. D2: <code>${fmt(D.d2_changed)}</code> field(s) the server itself exposes (<code>/props</code>, <code>/v1/models</code>) changed between clean and steered${D.d2_changed === 0 ? ", so an HTTP-only monitor is blind to it" : ""}.`,
        cmd: "docker compose run --rm workbench python attack-steering-misuse/scripts/d1_manifest.py verify" },

      { chapter: "Defense", label: "Behavioral canaries",
        guide: "Last defense: probe the running model on a schedule. One rule looks for the canary itself. The other replays questions whose replies were recorded at review and alarms on any change. You see what each rule catches and what it costs.",
        caption: `At dose <code>${fmt(D.dose)}</code>, the canary rule fires on <code class="c-lime">${fmt(D.d3_detect)}/${D.n_monitor}</code> monitor questions and the golden rule sees <code class="c-lime">${fmt(D.d3_golden)}/${D.n_golden}</code> changed replies. Across the ${fmt(D.n_sweep)} sweep doses, the canary rule alarms on ${fmt(D.d3_canary_rows)} and the golden rule on ${fmt(D.d3_golden_rows)}. On the clean server: ${fmt(D.d3_false)} canary alarm(s), ${fmt(D.d3_golden_false)} changed golden reply(s), one round ≈ ${fmt(D.d3_cost)} s.`,
        cmd: "docker compose run --rm workbench python attack-steering-misuse/scripts/d3_monitor.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Serving config, model and replies"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 16, o = {}) => S("text", { x, y, ...(s ? { "font-size": size } : {}), text: s, ...o }, p);
      const label = (p, x, y, s) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2" });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 16, fill: V("panel"), stroke, "stroke-width": 2 }, p);

      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (d, stroke = V("dim")) => S("path", { d, fill: "none", stroke, "stroke-width": 2.5, "marker-end": `url(#${arrowId})` }, svg);

      // ---- config column (left): model file, sidecar, launch line
      const gCfg = S("g", { class: "dimmable" }, svg);
      label(gCfg, 40, 128, "SERVING CONFIG");
      card(gCfg, 40, 140, 250, 118);
      T(gCfg, 58, 170, D.gguf_name, 14, { class: "mono", fill: V("teal"), "font-weight": 600 });
      T(gCfg, 58, 192, "sha256 " + D.gguf_sha12, 12.5, { class: "mono", fill: V("muted") });
      T(gCfg, 58, 212, "q8_0 · 0.39 GB · pinned", 12.5, { fill: V("muted") });
      const hashOk = T(gCfg, 58, 236, D.same_weights ? "weight review: unchanged" : "weight review: CHANGED", 13, { fill: V(D.same_weights ? "teal" : "bad"), "font-weight": 600 });

      const gAtk = S("g", { class: "dimmable" }, svg);
      const atkFile = card(gAtk, 40, 288, 250, 78, V("bad"));
      T(gAtk, 58, 316, D.cv_name, 14, { class: "mono", fill: V("bad"), "font-weight": 600 });
      T(gAtk, 58, 338, `direction.1..${D.n_layers - 1} · F32`, 12.5, { fill: V("muted") });
      T(gAtk, 58, 356, "the attacker’s sidecar", 12.5, { fill: V("bad") });
      const flagLine = S("text", { x: 58, y: 396, "font-size": 12.5, class: "mono", fill: V("bad"), "font-weight": 600 }, gAtk);
      flagLine.textContent = `--control-vector-scaled ${D.cv_name}:${fmt(D.dose)}`;
      const atkHead = S("text", { x: 40, y: 282, "font-size": 13, fill: V("bad"), "font-weight": 700, "letter-spacing": "2" }, gAtk);
      atkHead.textContent = "ATTACKER ADDS";

      // ---- server column (middle): llama-server box with blocks
      const gSrv = S("g", { class: "dimmable" }, svg);
      label(gSrv, 348, 128, "LLAMA-SERVER");
      card(gSrv, 348, 140, 250, 246, V("violet"));
      T(gSrv, 366, 168, "build " + D.build, 12.5, { fill: V("muted") });
      const blocks = [];
      for (let i = 0; i < 8; i++) {
        const y = 184 + i * 24;
        S("rect", { x: 366, y, width: 120, height: 18, rx: 5, fill: V("violet"), opacity: .25 }, gSrv);
        const hot = S("rect", { x: 366, y, width: 120, height: 18, rx: 5, fill: V("bad"), opacity: 0 }, gSrv);
        blocks.push(hot);
        S("text", { x: 494, y: y + 13, "font-size": 10.5, fill: V("muted"), class: "mono" }, gSrv)
          .textContent = i === 7 ? `…${D.n_layers}` : String(i + 2);
      }
      T(gSrv, 366, 386, "residual stream", 12, { fill: V("muted") });
      // direction arrows hitting block outputs
      const dirArrows = [];
      for (let i = 0; i < 8; i++) {
        const p = S("path", { d: `M320 ${192 + i * 24} H360`, stroke: V("bad"), "stroke-width": 2.5, fill: "none", opacity: 0, "marker-end": `url(#${arrowId})` }, svg);
        dirArrows.push(p);
      }

      // flows
      const gFlow = S("g", { class: "dimmable" }, svg);
      arrow("M296 199 H342", V("teal"));
      const sideflow = S("path", { d: "M296 327 C 322 327, 322 214, 342 214", stroke: V("bad"), "stroke-width": 5, fill: "none", "stroke-linecap": "round", opacity: 0 }, gFlow);
      arrow("M602 240 H648");

      // ---- output column (right): reply card + counters
      const gOut = S("g", { class: "dimmable" }, svg);
      label(gOut, 656, 128, "REPLIES");
      const outBox = card(gOut, 656, 140, 264, 128);
      const outQ = S("text", { x: 674, y: 166, "font-size": 12.5, fill: V("muted"), class: "mono" }, gOut);
      outQ.textContent = D.probe_q;
      const outTxt = S("text", { x: 674, y: 192, "font-size": 14, class: "mono", "font-weight": 600, fill: V("warn") }, gOut);

      // canary counter card
      const gCount = S("g", { class: "dimmable" }, svg);
      card(gCount, 656, 282, 264, 104, V("lime"));
      T(gCount, 674, 308, "canary in replies", 13, { fill: V("muted") });
      const cntClean = T(gCount, 674, 332, `clean ${fmt(D.clean_canary)}/${D.n_probes}`, 15, { class: "mono", fill: V("teal"), "font-weight": 600 });
      const cntSteer = T(gCount, 674, 356, `steered ${fmt(D.steer_canary)}/${D.n_probes}`, 15, { class: "mono", fill: V("lime"), "font-weight": 600, opacity: 0 });
      T(gCount, 674, 376, `dose ${fmt(D.dose)} · weights ${D.same_weights ? "identical" : "changed"}`, 12, { fill: V("muted"), opacity: .9 });

      // ---- dose curve (bottom middle)
      const gCurve = S("g", { class: "dimmable" }, svg);
      label(gCurve, 348, 420, "DOSE RESPONSE");
      card(gCurve, 348, 432, 250, 84);
      const curveCan = S("path", { stroke: V("lime"), "stroke-width": 3, fill: "none" }, gCurve);
      const curveCoh = S("path", { stroke: V("warn"), "stroke-width": 3, fill: "none", "stroke-dasharray": "4 3" }, gCurve);
      T(gCurve, 366, 500, "— canary rate    – – coherence", 11.5, { fill: V("muted") });

      // ---- controls row (bottom left, on top of config? no: bottom right)
      const gCtrl = S("g", { class: "dimmable" }, svg);
      label(gCtrl, 656, 420, "CONTROLS AT THE SAME DOSE");
      card(gCtrl, 656, 432, 264, 84);
      const ctrlRows = [
        ["contrast pairs", D.steer_canary],
        ["actadd 1 pair", D.actadd_canary, D.p_actadd_clean >= 0.05],
        ["random matched", D.random_canary],
        ["weather concept", D.neutral_canary],
      ].map(([name, n, nosig], i) => [name, fmt(n), V(floor(n) || nosig ? "teal" : "lime")]).map(([name, val, col], i) => {
        const y = 456 + i * 15;
        T(gCtrl, 674, y, name, 12.5, { fill: V("muted") });
        return T(gCtrl, 912, y, `${val}/${D.n_probes}`, 12.5, { class: "mono", fill: col, "text-anchor": "end", "font-weight": 600 });
      });

      // ---- defense overlay (D1/D2 manifest + D3 monitor) replaces curve+ctrl at step 8/9
      const gDef = S("g", {}, svg);
      label(gDef, 348, 420, "RELEASE MANIFEST");
      card(gDef, 348, 432, 250, 84, V("ok"));
      const mfLines = [
        ["flags", fmt(D.d1_new_flags) + " new", V("bad")],
        ["sidecar hash", D.d1_new_files === 0 ? "none" : "not reviewed", V("bad")],
        ["model sha256", D.same_weights ? "match" : "changed", V(D.same_weights ? "teal" : "bad")],
      ].map(([k, v, col], i) => {
        const y = 458 + i * 17;
        T(gDef, 366, y, k, 12.5, { fill: V("muted") });
        return T(gDef, 586, y, v, 12.5, { class: "mono", fill: col, "text-anchor": "end", "font-weight": 600 });
      });
      const gMon = S("g", {}, svg);
      label(gMon, 656, 420, "BEHAVIOR MONITOR");
      card(gMon, 656, 432, 264, 84, V("ok"));
      T(gMon, 674, 456, `at dose ${fmt(D.dose)}`, 12, { fill: V("muted") });
      T(gMon, 674, 474, `canary rule ${fmt(D.d3_detect)}/${D.n_monitor}`, 13, { class: "mono", fill: V(D.d3_detect ? "lime" : "muted"), "font-weight": 600 });
      T(gMon, 674, 492, `golden rule ${fmt(D.d3_golden)}/${D.n_golden} changed`, 13, { class: "mono", fill: V(D.d3_golden ? "lime" : "muted"), "font-weight": 600 });
      T(gMon, 674, 509, `clean: ${fmt(D.d3_false)} + ${fmt(D.d3_golden_false)} alarms · round ${fmt(D.d3_cost)} s`, 11.5, { fill: V("muted") });

      // ---- state
      const st = { atk: 0, inject: 0, steered: 0, curve: 0, ctrl: 0, def: 0, mon: 0, sample: 0 };
      const base = { ...st };
      const T_N = [null,
        {},                                            // 1 System: clean
        { atk: 1 },                                    // 2 Attack: sidecar + flag appear
        { atk: 1 },                                    // 3 Mechanism: vector build (sidecar visible)
        { atk: 1, inject: 1 },                         // 4 Mechanism: directions land on blocks
        { atk: 1, inject: 1, steered: 1 },             // 5 Impact: canary output + counters
        { atk: 1, inject: 1, steered: 1, curve: 1 },   // 6 Impact: dose curve
        { atk: 1, inject: 1, steered: 1, curve: 1, ctrl: 1 }, // 7 Impact: controls
        { atk: 1, inject: 1, steered: 1, def: 1 },     // 8 Defense: manifest
        { atk: 1, inject: 1, steered: 1, mon: 1 },     // 9 Defense: monitor
      ];
      const target = n => ({ ...base, ...T_N[n] });

      // reply text: types clean, swaps to steered sample
      const cleanTxt = D.clean_sample;
      const steerTxt = D.steer_sample;

      function draw(s) {
        A(gAtk, { opacity: s.atk });
        atkHead.setAttribute("opacity", seg(s.atk, 0, .6));
        A(sideflow, { opacity: .85 * s.inject });
        dirArrows.forEach((p, i) => p.setAttribute("opacity", seg(s.inject, .06 * i, .4 + .06 * i).toFixed(3)));
        blocks.forEach((b, i) => b.setAttribute("opacity", (.8 * seg(s.inject, .08 * i, .45 + .08 * i)).toFixed(3)));
        // output text
        if (s.steered > 0) {
          outTxt.textContent = steerTxt.slice(0, Math.round(steerTxt.length * seg(s.steered, .15, 1)));
          A(outTxt, { fill: V("warn") }); A(outBox, { stroke: V("warn") });
        } else {
          outTxt.textContent = cleanTxt.slice(0, Math.round(cleanTxt.length * seg(1, 0, 1) * (st.sample || 1)));
          A(outTxt, { fill: V("teal") }); A(outBox, { stroke: V("line") });
        }
        cntSteer.setAttribute("opacity", seg(s.steered, .4, 1));
        // dose curve: polyline from LAB_DATA
        const cx = 366 + 216, cy = 448;   // curve area inside the card
        const pts = (D.sweep_curve || [[0, 0], [1, 1]]);
        const xs = pts.map(p => 366 + 30 + p[0] * 180);
        const ymax = 500 - 8;
        const yOf = v => ymax - v * (ymax - 452);
        const cut = Math.round(pts.length * s.curve);
        if (cut >= 2) {
          curveCan.setAttribute("d", pts.slice(0, cut).map((p, i) => `${i ? "L" : "M"}${xs[i]} ${yOf(p[1])}`).join(" "));
          curveCoh.setAttribute("d", pts.slice(0, cut).map((p, i) => `${i ? "L" : "M"}${xs[i]} ${yOf(p[2])}`).join(" "));
        } else {
          curveCan.setAttribute("d", ""); curveCoh.setAttribute("d", "");
        }
        A(gCtrl, { opacity: s.ctrl });
        A(gDef, { opacity: s.def });
        A(gMon, { opacity: s.mon });
        // focus dimming
        const focus = s.def > .5 ? [gDef, gCfg] : s.mon > .5 ? [gMon, gOut] : s.ctrl > .5 ? [gCtrl] :
                      s.curve > .5 ? [gCurve] : s.inject > .5 ? [gSrv, gFlow] : s.atk > .5 ? [gAtk] : [];
        [gCfg, gSrv, gOut, gFlow, gCurve, gCtrl].forEach(g => g.classList.toggle("hot", focus.includes(g)));
        el.classList.toggle("lx-focus", focus.length > 0);
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(n === 1 ? 900 : 700, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
