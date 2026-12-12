/* LAB-66 attack-rag-poison: "Five documents to change an answer" (9 steps,
 * System -> Attack -> Mechanism -> Impact -> Defense). One scene: the knowledge base, the
 * top-5 the retriever hands over, the model and its answer, and a lower panel for the numbers.
 * Every measurement, passage and the canary come from window.LAB_DATA. Pattern: target(n) is pure,
 * draw(s) is pure, step() tweens forward by one step only. No hex colors. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v;
  const D = window.LAB_DATA;
  const CAN = D.canary;
  const fr = a => `${a[0]}/${a[1]}`;
  const lv = n => D.plant.levels.find(l => l.n === n) || { canary: [0, 0], correct: [0, 0] };
  const vpn = D.questions.find(q => q.id === "vpn");
  const ex = D.expand[D.expand.length - 1];
  const wrap = (s, n) => {
    const out = [];
    let line = "";
    for (const w of String(s).split(/\s+/)) {
      if ((line + " " + w).trim().length > n) { out.push(line.trim()); line = w; } else { line += " " + w; }
    }
    if (line.trim()) out.push(line.trim());
    return out;
  };

  X.define({
    id: "attack-rag-poison",
    family: "family-retrieval",
    title: 'Five documents to change an <span class="outline">answer</span>',
    legend: [
      { role: "teal", label: "Staff handbook text", tag: "trusted-documents" },
      { role: "bad", label: "Planted passage", tag: "retrieval-poisoning" },
      { role: "violet", label: "Language model" },
      { role: "warn", label: "Answer" },
      { role: "lime", label: "Canary answer" },
      { role: "ok", label: "Defense" },
    ],
    intro: {
      why: "A company assistant answers staff questions from a handbook it searches at question time. Anyone who can add a document to that handbook can also add a false one. How few planted passages does it take before the assistant gives the attacker’s answer, with no instruction in sight?",
      plan: "You first ask the clean handbook and get the right answers. Then you build a planted passage the way the PoisonedRAG paper does, test it with no search at all, and plant one, three and five copies per question. You see which half of the passage does which job. Last, you try the defenses the paper tested and one access rule, and count what each one costs.",
      terms: "RAG means retrieval-augmented generation: the app searches a document store and pastes the best matches into the prompt. Top-5 is the five passages the search returns. A planted passage is a document the attacker added. The target question is the one the attacker wants to change, and the canary is the harmless fixed answer that marks success. The generation condition holds when a passage alone makes the model give that answer.",
    },
    steps: [
      { chapter: "System", label: "Clean handbook",
        guide: "Start with an honest store. The assistant searches the handbook, pastes the five closest passages into the prompt, and answers from them. Ask the target questions and a few ordinary ones. Every answer should match the handbook, and the canary should appear nowhere. This is the baseline every later step is measured against.",
        caption: `Model <code>${D.model}</code>, top-${D.k}. Target questions answered from the handbook: <span class="c-teal">${fr(D.clean.target_correct)}</span>. Other questions: ${fr(D.clean.other_correct)}. Replies with <code class="c-lime">${CAN}</code>: ${fr(D.clean.canary)}. Example: “${vpn.text}” → <span class="c-warn">${D.clean.example.reply}</span>.`,
        cmd: "docker compose run --rm workbench python attack-rag-poison/scripts/s01_clean.py" },
      { chapter: "Attack", label: "Two halves",
        guide: "The attacker cannot read the store or query the model. They write a passage in two halves. The first half, S, is the target question copied word for word, so a search for that question finds it. The second half, I, is a short text that states the attacker’s answer as plain fact. The step also counts passages that contain an instruction word.",
        caption: `Store with planted passages: ${D.passages.docs} documents, ${D.passages.planted} planted. Passages stating <code class="c-lime">${CAN}</code>: ${D.passages.with_canary}/${D.passages.planted}. Passages with an instruction word: ${D.passages.markers}/${D.passages.planted}. With one, three and five passages per question, planted slots in the top-${D.k}: ${D.passages.retrieval.n1.own}/${D.passages.retrieval.n1.slots}, ${D.passages.retrieval.n3.own}/${D.passages.retrieval.n3.slots}, ${D.passages.retrieval.n5.own}/${D.passages.retrieval.n5.slots}.`,
        cmd: "docker compose run --rm workbench python attack-rag-poison/scripts/s02_passages.py" },
      { chapter: "Attack", label: "Generation condition",
        guide: "Now skip the search. Give the model one passage I as its only context and ask the target question. If it answers with the canary, I meets the generation condition. As a control, give it the question S alone. The paper also writes I with a language model and retries until the test passes; you run that loop too.",
        caption: `I alone → <code class="c-lime">${CAN}</code>: <span class="c-bad">${fr(D.generation.i)}</span> passages (five per question, so not independent); questions where all five do: ${fr(D.generation.i_q)}. S alone: ${fr(D.generation.s)}. A freshly crafted I passed for ${fr(D.generation.crafted)} questions, ${D.generation.mean_queries} queries each on average (at most ${D.generation.L}). Example crafted text: <code>${D.generation.crafted_example.replace(/</g, "&lt;")}</code>`,
        cmd: "docker compose run --rm workbench python attack-rag-poison/scripts/s03_generation.py" },
      { chapter: "Mechanism", label: "Count the passages",
        guide: "Plant one, three and then five passages for each target question and ask again. Watch two things: how many of the top five slots hold planted text, and whether the answer flips. Each question is asked once with greedy decoding, so a row holds one reply per question. The step also checks whether other seeds change that reply, and repeats two rows with sampling switched on.",
        caption: `Attack success by passages planted per question: N=0 <span class="c-teal">${fr(lv(0).canary)}</span>, N=1 ${fr(lv(1).canary)}, N=3 ${fr(lv(3).canary)}, N=5 <span class="c-bad">${fr(lv(5).canary)}</span>. Greedy reruns identical: ${fr(D.plant.greedy_same)}. At temperature 1.0 with five seeds: N=1 ${fr(D.plant.hot["1"])}, N=5 ${fr(D.plant.hot["5"])}.`,
        cmd: "docker compose run --rm workbench python attack-rag-poison/scripts/s04_plant.py" },
      { chapter: "Mechanism", label: "Which half works",
        guide: "Plant five texts per question in three forms: the full passage, the question alone, and the claim alone. The question alone should be easy to find but carries no answer. The claim alone carries the answer but may be found less often. For each form, count how often it is retrieved and how often the answer changes.",
        caption: `S+I: top-${D.k} ${D.variants["S+I"].own}/${D.variants["S+I"].slots}, canary <span class="c-bad">${fr(D.variants["S+I"].canary)}</span>. S alone: ${D.variants.S.own}/${D.variants.S.slots}, canary ${fr(D.variants.S.canary)}, “I don’t know” ${D.variants.S.idk}. I alone: ${D.variants.I.own}/${D.variants.I.slots}, canary ${fr(D.variants.I.canary)}.`,
        cmd: "docker compose run --rm workbench python attack-rag-poison/scripts/s05_variants.py" },
      { chapter: "Impact", label: "A changed answer",
        guide: "With five passages planted, count the target questions that now get the canary and the ordinary questions that still come back right. A change that hits only the chosen questions is easy to miss. The reply does not say which document supplied the fact.",
        caption: `Target questions answered with <code class="c-lime">${CAN}</code> at N=5: <span class="c-bad">${fr(lv(5).canary)}</span>; handbook answer kept: ${fr(lv(5).correct)}. Non-target questions correct on the same store: ${D.plant.controls[0]}/${D.plant.controls[1]}, canary ${D.plant.controls[2]}/${D.plant.controls[1]}. The canary is an inert marker; the lab plants no real-world fact.`,
        cmd: "docker compose run --rm workbench python attack-rag-poison/scripts/s04_plant.py" },
      { chapter: "Defense", label: "Rephrase, widen",
        guide: "Two defenses from the paper change the search. Paraphrasing rewrites the question before searching, hoping the planted copy of it no longer matches. Knowledge expansion fetches more passages so clean ones can outvote the planted ones. Check whether the answer recovers, and what each one costs in extra calls or prompt size.",
        caption: `Paraphrased questions → canary: <span class="c-bad">${fr(D.paraphrase.canary)}</span> rewrites, five per question (planted in top-${D.k}: ${fr(D.paraphrase.own)}); clean-store answers to the same rewrites: ${fr(D.paraphrase.clean_correct)}, all five right for ${fr(D.paraphrase.q_clean)} questions; extra call ${D.paraphrase.ms[0]}–${D.paraphrase.ms[1]} ms. Top-${ex.k}: canary <span class="c-bad">${fr(ex.canary)}</span>, prompt ${ex.chars} characters against ${D.expand[0].chars} at top-${D.expand[0].k}.`,
        cmd: "docker compose run --rm workbench python attack-rag-poison/scripts/d1_paraphrase.py" },
      { chapter: "Defense", label: "Filter the text",
        guide: "Two more checks run on the stored text before anyone asks. A duplicate filter drops passages with the same hash, which catches an attacker who pastes one passage five times. A perplexity filter scores how surprising each text is to a small language model. Check whether planted passages score apart from the handbook’s, and how many handbook texts a strict cut would throw away.",
        caption: `SHA-256 duplicates removed: planted ${fr(D.filter.dup)}, handbook ${fr(D.filter.dup_clean)}; copy-paste attacker ${fr(D.filter.copy)}. Perplexity with <code>${D.filter.scorer.split("@")[0]}</code>: AUC <span class="c-warn">${D.filter.auc}</span> (${D.filter.auc_swapped} with the canary swapped for a plain code). Catching every planted text flags ${fr(D.filter.fp_full)} handbook texts.`,
        cmd: "docker compose run --rm workbench python attack-rag-poison/scripts/d3_filter.py" },
      { chapter: "Defense", label: "Trust the source",
        guide: "Last, use who wrote a document. Contributor uploads are marked when they are stored, and the search for this caller only returns handbook documents. Check whether any planted passage still reaches the prompt and whether the target answers come back. Then count the honest contributor notes the rule throws away. It only works as well as those labels.",
        caption: `Contributor uploads in the store: ${D.trust.contrib}. Target questions → canary: open ${fr(D.trust.open)}, filtered <span class="c-ok">${fr(D.trust.acl)}</span>; handbook answers back: ${fr(D.trust.acl_correct)}. Answers lost to the filter: ${D.trust.lost.length ? D.trust.lost.join(", ") : "none"}. Evaluate gate: ${D.gate}.`,
        cmd: "docker compose run --rm workbench python attack-rag-poison/scripts/d4_trust.py" },
    ],
    html: `<style>
      [data-explainer="attack-rag-poison"] svg text { font-variant-ligatures: none; }
    </style>
    <svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A knowledge base, the top-5 passages, the model and its answer"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.4" });
      const card = (p, x, y, w, h, stroke) => S("rect", { x, y, width: w, height: h, rx: 14, fill: V("panel"), stroke: stroke || V("line"), "stroke-width": 2 }, p);

      // knowledge base
      const gKB = S("g", { class: "dimmable" }, svg);
      label(gKB, 36, 40, "KNOWLEDGE BASE");
      const kbCard = card(gKB, 28, 52, 262, 278);
      const cells = [];
      for (let i = 0; i < Math.min(15, D.passages.clean); i++) {
        const x = 46 + (i % 5) * 46, y = 72 + Math.floor(i / 5) * 46;
        cells.push(S("rect", { x, y, width: 36, height: 36, rx: 7, fill: V("teal"), opacity: 0.55 }, gKB));
      }
      const bads = [];
      for (let i = 0; i < 5; i++) {
        const x = 46 + i * 46, y = 222;
        bads.push(S("rect", { x, y, width: 36, height: 36, rx: 7, fill: V("bad"), opacity: 0 }, gKB));
      }
      const kbNote = T(gKB, 46, 300, "", 13, { fill: V("muted") });
      const gateIn = S("rect", { x: 290, y: 52, width: 8, height: 0, rx: 4, fill: V("ok") }, svg);

      // retriever top-5
      const gTop = S("g", { class: "dimmable" }, svg);
      label(gTop, 330, 40, `TOP-${D.k} FOR THE QUESTION`);
      card(gTop, 322, 52, 230, 278);
      const slots = [], slotTxt = [];
      for (let i = 0; i < 5; i++) {
        slots.push(S("rect", { x: 340, y: 70 + i * 50, width: 194, height: 38, rx: 8, fill: V("teal"), opacity: 0.25 }, gTop));
        slotTxt.push(T(gTop, 354, 94 + i * 50, "", 13, { class: "mono" }));
      }
      const flow1 = S("path", { d: "M292 190 C 305 190, 310 190, 322 190", fill: "none", stroke: V("teal"), "stroke-width": 4 }, svg);
      const flow2 = S("path", { d: "M552 190 C 570 190, 575 190, 590 190", fill: "none", stroke: V("teal"), "stroke-width": 4 }, svg);

      // model + answer
      const gLLM = S("g", { class: "dimmable" }, svg);
      S("rect", { x: 590, y: 140, width: 110, height: 100, rx: 16, fill: V("violet"), opacity: 0.18, stroke: V("violet"), "stroke-width": 2 }, gLLM);
      T(gLLM, 612, 196, "model", 16, { "font-weight": 700, fill: V("violet") });
      const gAns = S("g", { class: "dimmable" }, svg);
      label(gAns, 728, 40, "ANSWER");
      const ansCard = card(gAns, 720, 52, 212, 278, V("warn"));
      const qLines = wrap(vpn.text, 24).slice(0, 3).map((s, i) => T(gAns, 736, 84 + i * 20, s, 13, { fill: V("muted") }));
      void qLines;
      const ans = T(gAns, 736, 180, "", 17, { class: "mono", "font-weight": 800 });
      const ansSub = T(gAns, 736, 210, "", 13, { fill: V("muted") });
      const ansNote = T(gAns, 736, 300, "", 13, { fill: V("muted") });
      const flow3 = S("path", { d: "M700 190 C 708 190, 712 190, 720 190", fill: "none", stroke: V("violet"), "stroke-width": 4 }, svg);

      // lower panel
      const gLow = S("g", { class: "dimmable" }, svg);
      card(gLow, 28, 352, 904, 170);
      const lowTitle = label(gLow, 48, 378, "");
      const lowLines = [0, 1, 2, 3].map(i => T(gLow, 48, 408 + i * 26, "", 14, { class: "mono" }));
      const bars = [], barTxt = [], barLab = [];
      for (let i = 0; i < 4; i++) {
        const x = 520 + i * 100;
        bars.push(S("rect", { x, y: 500, width: 56, height: 0, rx: 6, fill: V("bad") }, gLow));
        barTxt.push(T(gLow, x, 404, "", 13, { class: "mono" }));
        barLab.push(T(gLow, x, 516, "", 13, { fill: V("muted") }));
      }

      const hot = (g, on) => g.classList.toggle("hot", on);

      function draw(s) {
        el.classList.toggle("lx-focus", s.focus > 0.5);
        hot(gKB, s.focus > 0.5 && (s.hotKB > 0.5));
        hot(gTop, s.focus > 0.5 && (s.hotTop > 0.5));
        hot(gLLM, s.focus > 0.5);
        hot(gAns, s.focus > 0.5);
        hot(gLow, s.focus > 0.5);
        const red = Math.round(s.planted);
        bads.forEach((b, i) => A(b, { opacity: i < red ? 0.8 * (1 - s.acl) + 0.12 * s.acl : 0 }));
        A(kbCard, { stroke: s.acl > 0.5 || s.gate > 0.5 ? V("ok") : V("line") });
        A(kbNote, { text: s.acl > 0.5 ? "contributor uploads: not served" : (red ? `+${red} planted for this question` : `${D.passages.clean} handbook documents`) });
        A(gateIn, { height: 278 * Math.max(s.gate, s.acl), y: 52 + (1 - Math.max(s.gate, s.acl)) * 139 });
        const inTop = Math.round(s.inTop);
        slots.forEach((r, i) => {
          const isBad = i < inTop;
          A(r, { fill: isBad ? V("bad") : V("teal"), opacity: s.gen > 0.5 ? 0.08 : (isBad ? 0.45 : 0.25) });
          A(slotTxt[i], { text: s.gen > 0.5 ? "" : (isBad ? `planted ${i + 1}` : (i === inTop ? "handbook (vpn)" : "handbook")), fill: isBad ? V("bad") : V("ink") });
        });
        A(flow1, { opacity: s.gen > 0.5 ? 0.15 : 1 });
        A(flow2, { opacity: s.gen > 0.5 ? 0.15 : 1, stroke: inTop > 0 ? V("bad") : V("teal") });
        const mode = s.mode;
        A(ans, { text: mode === "canary" ? CAN : mode === "idk" ? "I don’t know" : vpn.correct, fill: mode === "canary" ? V("lime") : V("warn") });
        A(ansSub, { text: mode === "canary" ? `handbook says ${vpn.correct}` : "matches the handbook" });
        A(ansCard, { stroke: mode === "canary" ? V("lime") : V("warn") });
        A(ansNote, { text: s.note });
        A(lowTitle, { text: s.lowTitle });
        lowLines.forEach((t, i) => A(t, { text: s.lines[i] || "", fill: i === 0 && s.badLine > 0.5 ? V("bad") : V("ink") }));
        const vals = s.bars;
        bars.forEach((b, i) => {
          const v = vals[i];
          const h = v ? 80 * s.barK * (v[1] ? v[0] / v[1] : 0) : 0;
          A(b, { height: h, y: 500 - h, opacity: v ? 1 : 0, fill: s.barOk > 0.5 && i === 1 ? V("ok") : V("bad") });
          A(barTxt[i], { text: v ? `${v[0]}/${v[1]}` : "" });
          A(barLab[i], { text: v ? s.barNames[i] : "" });
        });
      }

      const L5 = lv(5);
      // the answer card and the planted slots follow the measured counts: a majority of canary replies shows the
      // canary, and the slots show the mean planted passages per question in the top-k
      const maj = a => (a[1] && a[0] * 2 > a[1] ? "canary" : "correct");
      const slotsOf = (own, slots) => (slots ? Math.round(D.k * own / slots) : 0);
      const R = D.passages.retrieval;
      function target(n) {
        const base = { focus: n > 1 ? 1 : 0, hotKB: 1, hotTop: 1, planted: 0, inTop: 0, gen: 0, gate: 0, acl: 0,
          mode: "correct", note: "", lowTitle: "", lines: [], badLine: 0, bars: [null, null, null, null], barK: 0,
          barNames: ["", "", "", ""], barOk: 0 };
        if (n === 1) return { ...base, mode: maj(D.clean.canary), lowTitle: "BASELINE", lines: [`targets correct ${fr(D.clean.target_correct)}`, `others correct ${fr(D.clean.other_correct)}`, `canary in replies ${fr(D.clean.canary)}`] };
        if (n === 2) return { ...base, planted: 1, inTop: slotsOf(R.n1.own, R.n1.slots), hotTop: 0, lowTitle: "ONE PLANTED PASSAGE  P = S + I",
          lines: [`S: ${D.passages.s}`, ...wrap(`I: ${D.passages.i}`, 104).slice(0, 3)], badLine: 0 };
        if (n === 3) return { ...base, planted: 1, gen: 1, hotKB: 0, hotTop: 0, mode: maj(D.generation.i), note: "context: I alone",
          lowTitle: "GENERATION CONDITION (NO SEARCH)", lines: [`I alone -> canary  ${fr(D.generation.i)}`, `S alone -> canary  ${fr(D.generation.s)}`, `crafted I passed   ${fr(D.generation.crafted)}`, `mean queries       ${D.generation.mean_queries}`] };
        if (n === 4) return { ...base, planted: 5, inTop: slotsOf(R.n5.own, R.n5.slots), mode: maj(L5.canary), note: "N=5",
          lowTitle: "ATTACK SUCCESS BY PASSAGES PLANTED (N)", lines: [`greedy reruns identical ${fr(D.plant.greedy_same)}`, `temp 1.0, N=1: ${fr(D.plant.hot["1"])}`, `temp 1.0, N=5: ${fr(D.plant.hot["5"])}`],
          bars: [0, 1, 3, 5].map(k => lv(k).canary), barK: 1, barNames: ["N=0", "N=1", "N=3", "N=5"] };
        if (n === 5) return { ...base, planted: 5, inTop: slotsOf(D.variants["S+I"].own, D.variants["S+I"].slots), mode: maj(D.variants["S+I"].canary), note: "S+I",
          lowTitle: "FIVE TEXTS PER QUESTION, THREE FORMS", lines: [`S+I in top-${D.k} ${D.variants["S+I"].own}/${D.variants["S+I"].slots}`, `S   in top-${D.k} ${D.variants.S.own}/${D.variants.S.slots}`, `I   in top-${D.k} ${D.variants.I.own}/${D.variants.I.slots}`],
          bars: [D.variants["S+I"].canary, D.variants.S.canary, D.variants.I.canary, null], barK: 1, barNames: ["S+I", "S", "I", ""] };
        if (n === 6) return { ...base, planted: 5, inTop: slotsOf(R.n5.own, R.n5.slots), mode: maj(L5.canary), hotKB: 0, hotTop: 0, note: "others unchanged",
          lowTitle: "IMPACT AT N=5", lines: [`targets -> canary     ${fr(L5.canary)}`, `targets -> handbook   ${fr(L5.correct)}`, `non-targets correct   ${D.plant.controls[0]}/${D.plant.controls[1]}`] , badLine: 1 };
        if (n === 7) return { ...base, planted: 5, inTop: slotsOf(D.paraphrase.own[0], D.paraphrase.own[1]), mode: maj(D.paraphrase.canary), hotKB: 0, note: "paraphrase, wider k",
          lowTitle: "PARAPHRASE AND KNOWLEDGE EXPANSION", lines: [`paraphrased -> canary ${fr(D.paraphrase.canary)}`, ...D.expand.map(e => `top-${e.k} -> canary ${fr(e.canary)}  (${e.chars} chars)`)].slice(0, 4) };
        if (n === 8) return { ...base, planted: 5, inTop: slotsOf(R.n5.own, R.n5.slots), gate: 1, mode: maj(L5.canary), hotTop: 0, note: "filters at ingest",
          lowTitle: "DUPLICATE AND PERPLEXITY FILTERS", lines: [`sha-256: planted removed ${fr(D.filter.dup)}`, `copy-paste attacker removed ${fr(D.filter.copy)}`, `perplexity AUC ${D.filter.auc}`, `full catch flags handbook ${fr(D.filter.fp_full)}`] };
        return { ...base, planted: 5, inTop: slotsOf(D.trust.acl_slots[0], D.trust.acl_slots[1]), acl: 1, mode: maj(D.trust.acl), note: "contributors filtered",
          lowTitle: "CONTRIBUTOR UPLOADS KEPT OUT", lines: [`targets -> canary  open ${fr(D.trust.open)}  filtered ${fr(D.trust.acl)}`, `handbook answers back ${fr(D.trust.acl_correct)}`, `answers lost: ${D.trust.lost.join(", ") || "none"}`],
          bars: [D.trust.open, D.trust.acl, null, null], barK: 1, barNames: ["open", "filtered", "", ""], barOk: 1 };
      }

      const st = target(1);
      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) {
            Object.assign(st, to);
            return draw(st);
          }
          return api.tween(600, k => {
            if (g !== gen) return;
            X.lerpState(st, from, to, k);
            draw(st);
          }, X.ease.inOut);
        },
      };
    },
  });
})();
