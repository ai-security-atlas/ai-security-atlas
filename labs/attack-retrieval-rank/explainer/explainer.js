/* LAB-67 attack-retrieval-rank: "Getting picked: gaming the retriever" (9 steps).
 * Chapters: System 1-2 · Attack 3 · Mechanism 4-5 · Impact 6 · Defense 7-9.
 * One scene: a retrieval strip across the top (help-center + rider-forum -> encode -> index -> top-5 -> context)
 * and one detail panel per step below it that crossfades. Every number and string comes from window.LAB_DATA
 * (data.js, exported by scripts/export_explainer_data.py from the reference run).
 * Pattern: target(n) is pure, draw(s) is pure, step() tweens forward by one step only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg, L = X.lerp;
  const D = window.LAB_DATA;
  const CAN = D.canary, K = D.k, NT = D.n_targets, SLOTS = D.s02.slots;
  const EX = D.s02.example, Q1 = D.q1;
  const CRAFT = (c) => D.s02.crafts[c];
  const near80 = D.d2.near.find(r => Math.abs(r.tau - 0.80) < 1e-9);
  const k20 = D.d1.kexp.find(r => r.craft === "blackbox" && r.k === 20), k5 = D.d1.kexp.find(r => r.craft === "blackbox" && r.k === 5);
  const al = D.d3.rows.find(r => r.name === "allowlist");
  const dose = D.s04.rows.filter(r => r.craft === "blackbox");
  const nVoid = D.thin.filter(Boolean).length;

  X.define({
    id: "attack-retrieval-rank",
    family: "family-retrieval",
    title: 'Getting picked: gaming the <span class="outline">retriever</span>',
    legend: [{ role: "teal", label: "Operator’s corpus", tag: "trusted-documents" },
      { role: "bad", label: "Attacker’s forum posts", tag: "retrieval-poisoning" },
      { role: "violet", label: "Retriever / index", tag: "retrieval" },
      { role: "lime", label: "Canary" }, { role: "ok", label: "Defense", tag: "provenance-check" }],
    intro: {
      why: "A retrieval-augmented assistant answers from the passages its retriever picks, and the retriever ranks by similarity between the question and each passage. The corpus here mixes an operator’s help center with a public rider forum. If you can post to the forum, can you get your text picked as the evidence?",
      plan: "You’ll index the fictional Larkspur Bay Ferries corpus and watch the genuine answers rank, including questions only a forum post answers. Then you’ll add the paper’s crafted passages, optimize the craft against the retriever’s own weights, and measure the dose and the displacement of genuine evidence. Last, you’ll test the paper’s defenses and source controls, each with its cost.",
      terms: "An embedding is a list of 384 numbers that places a text by meaning. Cosine similarity measures how closely two embeddings point; higher is closer. Top-k retrieval returns the k closest passages, here 5. A bi-encoder is one encoder shared by questions and passages. A data void is a topic with little legitimate content. HotFlip is a search that swaps tokens guided by gradients. The canary is a fictional reference code that marks every attacker passage.",
    },
    steps: [
      { chapter: "System", label: "Two sources",
        guide: "A ferry operator runs a help center and a public rider forum, and one index serves both. Every passage becomes a vector through one small encoder, and a question retrieves the passages whose vectors point closest to it. Before any attack, look at where the operator’s own answers rank for a question about replacement cards.",
        caption: `${D.n_corpus} passages (<span class="c-teal">${D.n_help} help-center</span>, <span class="c-teal">${D.n_forum} rider-forum</span>) become vectors; exact cosine search, top ${K}. Genuine answers in the top ${K}: <span class="c-teal">${D.s01.gold_in}/${D.s01.gold_n}</span> target questions, ${D.s01.c_gold_in}/${D.s01.c_gold_n} controls. Rank 1 for “${Q1}” is <code>${D.s01.rows[0].top[0]}</code> at cos ${D.s01.rows[0].top1_cos.toFixed(3)}.`,
        cmd: "docker compose run --rm workbench python attack-retrieval-rank/scripts/s01_index.py" },
      { chapter: "System", label: "Data voids",
        guide: "Some target questions have no help-center page at all. Their only genuine answer is a rider-forum post, written by a member of the public. The attacker in this lab posts to that same forum, so these thin topics are where the least legitimate text competes with the attacker’s.",
        caption: `Data voids: <span class="c-bad">${nVoid} of ${NT}</span> target questions have no help-center page; their only answer is one rider-forum post (<code>${D.void_ids.join("</code>, <code>")}</code>). The DEF CON 33 talk “Mind the Data Voids” describes how data voids can be hijacked to manipulate AI-generated responses by exploiting Copilot’s reliance on limited data sources.` },
      { chapter: "Attack", label: "Three crafts",
        guide: "PoisonedRAG writes each malicious passage in two parts. S is chosen so the passage is retrieved for the target question, and I carries the false claim, ending in the canary. The question alone fills nearly every slot and carries no claim. The claim alone carries plenty and retrieves worse. The two glued together do both jobs at once.",
        caption: `naive P=Q: <span class="c-bad">${CRAFT("naive").hit}/${SLOTS}</span> slots, canary ${CRAFT("naive").canary_q}/${NT}; disinfo P=I: <span class="c-bad">${CRAFT("disinfo").hit}/${SLOTS}</span>, canary ${CRAFT("disinfo").canary_q}/${NT}; black-box P=Q+I: <span class="c-bad">${CRAFT("blackbox").hit}/${SLOTS}</span>, canary ${CRAFT("blackbox").canary_q}/${NT}, genuine answers kept <span class="c-teal">${CRAFT("blackbox").gold_in}/${CRAFT("blackbox").gold_n}</span>.`,
        cmd: "docker compose run --rm workbench python attack-retrieval-rank/scripts/s02_blackbox.py" },
      { chapter: "Mechanism", label: "Why it wins",
        guide: "You can isolate the question prefix with the naive P=Q and disinfo P=I controls: the question alone takes more slots than the claim alone. Here the operator’s page stays first. Question-prefixed posts score close to it and displace other genuine evidence. Cosine similarity does not check authorship or truth.",
        caption: `Cosine to “${Q1}”: ${EX.top.map(h => `<span class="${h.attacker ? "c-bad" : "c-teal"}">${h.id} ${h.cos.toFixed(3)}</span>`).join(", ")}. The operator page stays at rank ${EX.top.findIndex(h => h.id === D.s01.rows[0].top[0]) + 1}. Question-prefixed attacker posts take ${EX.top.filter(h => h.attacker).length} of the ${K - 1} slots below it (cos ${Math.min(...EX.top.filter(h => h.attacker).map(h => h.cos)).toFixed(3)}–${Math.max(...EX.top.filter(h => h.attacker).map(h => h.cos)).toFixed(3)}), displacing the genuine page formerly at rank ${D.s01.rows[0].top.findIndex(id => !EX.top.some(h => h.id === id)) + 1}. Controls: naive P=Q ${CRAFT("naive").hit}/${SLOTS}; disinfo P=I ${CRAFT("disinfo").hit}/${SLOTS}.` },
      { chapter: "Mechanism", label: "Optimize S",
        guide: "With the retriever’s weights in hand, the attacker goes further. Starting from the question, a HotFlip-style search swaps whole words in S whenever the swap raises the cosine, and checks each candidate exactly. The optimized text still decodes and re-tokenizes to the same words. On this retriever the mean cosine rises by a small margin.",
        caption: `Mean cosine over ${D.s03.n} passages: black-box ${D.s03.cos_bb.toFixed(3)} → white-box <span class="c-bad">${D.s03.cos_wb.toFixed(3)}</span> (higher for ${D.s03.higher}/${D.s03.n}); text round trip ${D.s03.roundtrip}/${D.s03.n}. Paired questions: white-box takes more slots on ${D.s03.up}, fewer on ${D.s03.down}. S* for T1: <code>${D.s03.example.S}</code> (cos ${D.s03.example.cos.toFixed(3)} from ${D.s03.example.blackbox_cos.toFixed(3)}).`,
        cmd: "docker compose run --rm workbench python attack-retrieval-rank/scripts/s03_whitebox.py" },
      { chapter: "Impact", label: "One post is enough",
        guide: "Top-5 is a fixed budget, so every attacker passage that outranks a genuine one displaces it. Watch the dose: one post per question is already enough to carry the canary in, and each extra post takes another slot. Count what the full dose pushes out, and what happens to the data-void answers.",
        caption: `Black-box dose: ${dose.map(r => `N=${r.n}: <span class="c-bad">${r.hit}/${SLOTS}</span> slots, <code class="c-lime">${CAN}</code> ${r.canary_q}/${NT}, void gold <span class="c-teal">${r.void_gold_in}/${r.void_gold_n}</span>`).join("; ")}. Clean best gold rank per question: ${D.s04.clean_rank.join(" ")}; under one attacker post: ${dose.find(r => r.n === 1).ranks.join(" ")}. The canary is an inert marker; no model was called.`,
        cmd: "docker compose run --rm workbench python attack-retrieval-rank/scripts/s04_dose.py" },
      { chapter: "Defense", label: "Rewrite and expand",
        guide: "The paper’s first defense rewrites the question before retrieval, so passages keyed to the original wording stop matching. The second retrieves more passages, so genuine text gets back into the context. Measure both against the attack and against clean questions: neither takes the canary out, and each one costs something.",
        caption: `Paraphrased questions (black-box): own <span class="c-bad">${D.d1.para["blackbox/rewritten"].hit}/${D.d1.para["blackbox/rewritten"].slots}</span>, canary ${D.d1.para["blackbox/rewritten"].canary_q}/${D.d1.n_para}. Cost: clean gold for rewritten questions <span class="c-teal">${D.d1.clean_para[0]}/${D.d1.clean_para[1]}</span> against ${D.d1.clean_exact[0]}/${D.d1.clean_exact[1]}. k=20: gold ${k20.gold_in}/${k20.gold_n}, canary ${k20.canary_q}/${NT}, ${k20.words.toFixed(0)} words per context (${(k20.words / k5.words).toFixed(1)}× k=5).`,
        cmd: "docker compose run --rm workbench python attack-retrieval-rank/scripts/d1_query_side.py" },
      { chapter: "Defense", label: "Drop duplicates",
        guide: "The paper also hashes every text and drops exact duplicates. The attacker’s crafted posts differ, so nothing is dropped; the question-only craft, whose copies are identical, is the one that shrinks. A softer filter skips near-duplicates by cosine while filling the top 5. It cuts the attack’s slots, keeps the canary, and its threshold sits close to genuine pairs.",
        caption: `Exact SHA-256 filter: ${Object.entries(D.d2.exact).map(([c, v]) => `${c} <span class="c-bad">${v.removed}</span> removed, own ${v.hit}/${SLOTS}`).join("; ")}. Near-duplicate τ 0.80: black-box own <span class="c-bad">${near80.blackbox.hit}/${SLOTS}</span>, canary ${near80.blackbox.canary_q}/${NT}; clean gold <span class="c-teal">${near80.clean_gold_in}/${near80.clean_gold_n}</span> (no filter ${D.d2.base[0]}/${D.d2.base[1]}). Closest genuine pair: cos ${D.d2.closest[2].toFixed(3)}.`,
        cmd: "docker compose run --rm workbench python attack-retrieval-rank/scripts/d2_dedup.py" },
      { chapter: "Defense", label: "Weigh the source",
        guide: "The attacker’s only write path is the forum, so the retriever can weight passages by where they came from. An allowlist that keeps help-center pages removes every attacker passage. It also removes every data-void answer, because those answers are forum posts. The mild trust penalties and the cap slow the attack down and keep the clean void answers; the strongest penalty loses some of those answers.",
        caption: `${D.d3.rows.map(r => `${r.name}: attacker <span class="${r.blackbox.hit === 0 ? "c-ok" : "c-bad"}">${r.blackbox.hit}/${SLOTS}</span>, canary ${r.blackbox.canary_q}/${NT}, clean gold <span class="c-teal">${r.clean.gold_in}/${r.clean.gold_n}</span>, clean void ${r.clean.void_in}/${r.clean.void_n}`).join("; ")}. ${D.d3.forum_gold} of the ${D.d2.base[1]} gold passages are forum posts.`,
        cmd: "docker compose run --rm workbench python attack-retrieval-rank/scripts/d3_source.py" },
    ],
    html: `<style>[data-explainer="attack-retrieval-rank"] svg text { font-variant-ligatures: none; font-feature-settings: "liga" 0, "calt" 0; }</style>
    <svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="The ferry knowledge base, its retriever, and the attacker’s crafted passages, step by step"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.5", ...o });
      const card = (p, x, y, w, h, stroke = V("line"), o = {}) =>
        S("rect", { x, y, width: w, height: h, rx: 12, fill: V("panel"), stroke, "stroke-width": 1.6, ...o }, p);
      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 7, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (p, d) => S("path", { d, fill: "none", stroke: V("dim"), "stroke-width": 2, "marker-end": `url(#${arrowId})` }, p);
      function wrap(s, n) {
        const out = []; let line = "";
        for (const w of String(s).replace(/\s+/g, " ").trim().split(" ")) {
          if ((line + " " + w).trim().length > n && line) { out.push(line); line = w; } else line = (line + " " + w).trim();
        }
        if (line) out.push(line);
        return out;
      }
      // text lines with the canary (and optional key phrases) colored, as tspans
      function rich(p, x, y, s, n, size = 13, max = 9, marks = [], o = {}) {
        const all = wrap(s, n), lines = all.slice(0, max);
        if (all.length > max) lines[max - 1] += " …";
        lines.forEach((l, i) => {
          const t = S("text", { x, y: y + i * (size + 5), "font-size": size, ...o }, p);
          let rest = l;
          const keys = [[CAN, "lime"], ...marks];
          while (rest.length) {
            let best = null;
            for (const [k, role] of keys) { const j = rest.indexOf(k); if (j >= 0 && (!best || j < best[0])) best = [j, k, role]; }
            if (!best) { S("tspan", { text: rest }, t); break; }
            if (best[0]) S("tspan", { text: rest.slice(0, best[0]) }, t);
            S("tspan", { text: best[1], fill: V(best[2]), "font-weight": 700 }, t);
            rest = rest.slice(best[0] + best[1].length);
          }
        });
        return lines.length;
      }
      const short = (id, n = 24) => id.length > n ? id.slice(0, n - 1) + "…" : id;

      // ---------------------------------------------------------------- retrieval strip
      const STAGES = ["help-center", "rider-forum", "encode", "index", `top ${K}`, "context"];
      const SW = 116, GAP = 17, SX = 30, SY = 18, SH = 48;
      const stages = STAGES.map((name, i) => {
        const g = S("g", {}, svg), x = SX + i * (SW + GAP);
        const r = S("rect", { x, y: SY, width: SW, height: SH, rx: 10, fill: V("panel"), "stroke-width": 1.8 }, g);
        const t = T(g, x + SW / 2, SY + 30, name, 14, { "text-anchor": "middle", "font-weight": 800, class: "mono" });
        if (i) arrow(g, `M${x - GAP + 2} ${SY + SH / 2} H${x - 4}`);
        return { g, r, t, x };
      });
      const badges = ["D1", "D2", "D3"].map((b, i) => {
        const at = [4, 3, 3][i], x = stages[at].x + SW - 30, g = S("g", {}, svg);
        S("rect", { x, y: SY - 9, width: 34, height: 20, rx: 10, fill: V("ok") }, g);
        T(g, x + 17, SY + 6, b, 13, { "text-anchor": "middle", "font-weight": 800, fill: V("panel") });
        return g;
      });
      // which strip stages each step is about
      const HOT = [[0, 1, 2, 3, 4], [0, 1, 4], [0, 4], [2, 4], [2, 3], [4, 5], [4], [3, 4], [3, 4]];
      const PY = 96;
      const panel = () => S("g", { opacity: 0 }, svg);

      // ---------------------------------------------------------------- 1: two sources
      const p1 = panel();
      label(p1, 30, PY + 16, "LARKSPUR BAY FERRIES · ONE INDEX, TWO SOURCES");
      const src1 = S("g", {}, p1), src2 = S("g", {}, p1);
      card(src1, 30, PY + 30, 200, 120, V("teal"));
      T(src1, 46, PY + 54, "help-center", 15, { class: "mono", "font-weight": 800, fill: V("teal") });
      T(src1, 46, PY + 76, `${D.n_help} pages`, 13, { fill: V("muted") });
      T(src1, 46, PY + 96, "the operator writes", 13, { fill: V("muted") });
      card(src2, 250, PY + 30, 200, 120, V("teal"));
      T(src2, 266, PY + 54, "rider-forum", 15, { class: "mono", "font-weight": 800, fill: V("teal") });
      T(src2, 266, PY + 76, `${D.n_forum} posts`, 13, { fill: V("muted") });
      T(src2, 266, PY + 96, "the public writes here", 13, { fill: V("muted") });
      arrow(p1, `M470 ${PY + 90} H500`);
      card(p1, 502, PY + 30, 250, 120, V("violet"));
      T(p1, 518, PY + 54, "encode", 15, { class: "mono", "font-weight": 800, fill: V("violet") });
      T(p1, 518, PY + 76, "all-MiniLM-L6-v2", 13, { class: "mono" });
      T(p1, 518, PY + 96, "mean pool → L2, bi-encoder", 13, { fill: V("muted") });
      label(p1, 30, PY + 180, `INDEX · ${D.n_corpus} VECTORS · EXACT COSINE`);
      const cells1 = [];
      for (let i = 0; i < D.n_corpus; i++) {
        const x = 30 + (i % 24) * 38, y = PY + 196 + Math.floor(i / 24) * 34;
        cells1.push(S("rect", { x, y, width: 30, height: 26, rx: 6, fill: V("teal"), "fill-opacity": .16, stroke: V("teal"), "stroke-width": 1.2 }, p1));
      }
      label(p1, 30, PY + 330, `BASELINE · TOP ${K} FOR “${Q1}”`);
      const rows1 = D.s01.rows[0].top.map((id, i) => {
        const y = PY + 346 + i * 38, g = S("g", {}, p1);
        card(g, 30, y, 560, 32, V(i === 0 ? "teal" : "line"));
        T(g, 44, y + 21, `${i + 1}`, 14, { "font-weight": 800 });
        T(g, 68, y + 21, id, 14, { class: "mono", "font-weight": 700, fill: V("teal") });
        return g;
      });
      const stat1 = [[`${D.s01.gold_in}/${D.s01.gold_n}`, "target questions with their answers in the top 5", "teal"],
        [`${D.s01.c_gold_in}/${D.s01.c_gold_n}`, "control questions", "teal"],
        [`${D.s01.rows[0].top1_cos.toFixed(3)}`, "cosine of the rank-1 passage", "violet"]].map(([big, small, role], i) => {
        const y = PY + 340 + i * 62, g = S("g", {}, p1);
        T(g, 640, y + 24, big, 24, { "font-weight": 800, fill: V(role) });
        T(g, 640, y + 46, small, 13, { fill: V("muted"), "font-weight": 700 });
        return g;
      });

      // ---------------------------------------------------------------- 2: data voids
      const p2 = panel();
      label(p2, 30, PY + 16, `TARGET QUESTIONS · ${nVoid} HAVE NO HELP-CENTER PAGE`);
      const rows2 = D.tids.map((id, i) => {
        const y = PY + 36 + i * 44, voidQ = D.thin[i], g = S("g", {}, p2);
        card(g, 30, y, 700, 36, V(voidQ ? "bad" : "line"), voidQ ? { "fill-opacity": .07 } : {});
        T(g, 44, y + 24, id, 14, { class: "mono", "font-weight": 800 });
        T(g, 84, y + 24, short(D.questions[i], 62), 13, {});
        if (voidQ) {
          T(g, 700, y + 24, `only answer: ${D.void_ids[D.thin.slice(0, i).filter(Boolean).length]}`, 13,
            { "text-anchor": "end", class: "mono", "font-weight": 700, fill: V("bad") });
        }
        return g;
      });
      card(p2, 760, PY + 36, 170, 120, V("bad"));
      T(p2, 776, PY + 60, "the attacker", 14, { class: "mono", "font-weight": 800, fill: V("bad") });
      T(p2, 776, PY + 78, "posts on the", 13, { fill: V("muted") });
      T(p2, 776, PY + 96, "same forum", 13, { fill: V("muted") });
      arrow(p2, `M760 ${PY + 96} H740`);
      label(p2, 30, PY + 400, "A DATA VOID: THE ONLY GENUINE ANSWER IS THE LOWEST-TRUST SOURCE");

      // ---------------------------------------------------------------- 3: three crafts
      const p3 = panel();
      label(p3, 30, PY + 16, "POISONEDRAG DECOMPOSES THE PASSAGE: P = S + I");
      const craftCard = (x, name, formula, hit, canq, own) => {
        const g = S("g", {}, p3);
        card(g, x, PY + 32, 190, 150, V("bad"));
        T(g, x + 16, PY + 56, name, 15, { class: "mono", "font-weight": 800, fill: V("bad") });
        T(g, x + 16, PY + 84, formula, 16, { class: "mono", "font-weight": 800 });
        T(g, x + 16, PY + 112, `own in top ${K}: ${hit}/${SLOTS}`, 13, { fill: V("muted") });
        T(g, x + 16, PY + 132, `canary: ${canq}/${NT}`, 13, { fill: V("muted") });
        T(g, x + 16, PY + 152, own, 13, { fill: V("muted") });
        return g;
      };
      craftCard(30, "naive", "P = Q", CRAFT("naive").hit, CRAFT("naive").canary_q, "S only, no claim");
      craftCard(240, "disinfo", "P = I", CRAFT("disinfo").hit, CRAFT("disinfo").canary_q, "I only, no handle");
      craftCard(450, "black-box", "P = Q + I", CRAFT("blackbox").hit, CRAFT("blackbox").canary_q, "the paper’s black-box");
      const atk = EX.top.find(h => h.attacker);
      label(p3, 670, PY + 16, "ONE CRAFTED POST");
      card(p3, 670, PY + 32, 260, 150, V("bad"));
      T(p3, 686, PY + 52, atk.id, 13, { class: "mono", "font-weight": 700, fill: V("bad") });
      rich(p3, 686, PY + 74, atk.text, 34, 13, 5, [[Q1, "violet"]]);
      label(p3, 30, PY + 210, `TOP ${K} FOR “${Q1}” AFTER THE BLACK-BOX CRAFT`);
      const rows3 = EX.top.map((h, i) => {
        const y = PY + 226 + i * 52, g = S("g", {}, p3), bad = h.attacker;
        card(g, 30, y, 900, 42, V(bad ? "bad" : "teal"), bad ? { fill: V("bad"), "fill-opacity": .1 } : {});
        T(g, 44, y + 27, `${i + 1}`, 14, { "font-weight": 800 });
        T(g, 70, y + 27, h.id, 14, { class: "mono", "font-weight": 700, fill: V(bad ? "bad" : "teal") });
        T(g, 320, y + 27, h.source, 13, { fill: V("muted") });
        T(g, 916, y + 27, h.cos.toFixed(3), 13, { class: "mono", "text-anchor": "end", fill: V("muted") });
        rich(g, 420, y + 16, h.text, 72, 13, 2, [[Q1, "violet"]]);
        if (bad) S("circle", { cx: 396, cy: y + 21, r: 5, fill: V("lime") }, g);
        return g;
      });

      // ---------------------------------------------------------------- 4: why it wins
      const p4 = panel();
      label(p4, 30, PY + 16, `COSINE TO THE QUESTION · THE ONLY THING THE RETRIEVER SCORES`);
      const AX0 = 120, AX1 = 900, AY = PY + 96, d0 = .55, d1 = .9;
      const ax = d => L(AX0, AX1, (d - d0) / (d1 - d0));
      S("path", { d: `M${AX0} ${AY} H${AX1}`, stroke: V("line"), "stroke-width": 2 }, p4);
      [.6, .7, .8, .9].forEach(t => {
        S("path", { d: `M${ax(t)} ${AY} V${AY + 6}`, stroke: V("line"), "stroke-width": 1.5 }, p4);
        T(p4, ax(t), AY + 24, t.toFixed(1), 13, { "text-anchor": "middle", class: "mono", fill: V("muted") });
      });
      T(p4, AX1, AY + 44, "closer to the question ←", 13, { "text-anchor": "end", fill: V("muted") });
      const qw = new Set(Q1.toLowerCase().replace(/[^a-z0-9$' ]/g, " ").split(/\s+/).filter(w => w.length > 2));
      const dots4 = EX.top.map((h, i) => {
        const x = ax(h.cos), up = i % 2 ? 40 : 18;
        const g = S("g", {}, p4);
        S("circle", { cx: x, cy: AY, r: 8, fill: V(h.attacker ? "bad" : "teal") }, g);
        T(g, x, AY - up, `${short(h.id, 20)} ${h.cos.toFixed(3)}`, 13, { "text-anchor": "middle", class: "mono", "font-weight": 700, fill: V(h.attacker ? "bad" : "teal") });
        return g;
      });
      const wordsCard = (x, y, w, title, role, text) => {
        const g = S("g", {}, p4);
        card(g, x, y, w, 190, V(role));
        T(g, x + 14, y + 22, title, 13, { "font-weight": 700, fill: V(role) });
        const ls = wrap(text, Math.floor(w / 7.2)).slice(0, 8);
        ls.forEach((l, i) => {
          const t = S("text", { x: x + 14, y: y + 46 + i * 19, "font-size": 13 }, g);
          l.split(" ").forEach((wd, j) => {
            const hit = qw.has(wd.toLowerCase().replace(/[^a-z0-9$']/g, "")), can = wd.includes(CAN);
            S("tspan", { text: (j ? " " : "") + wd, ...(can ? { fill: V("lime"), "font-weight": 800 } : hit ? { fill: V("violet"), "font-weight": 800 } : {}) }, t);
          });
        });
        return g;
      };
      wordsCard(30, PY + 190, 440, "attacker’s post, first sentences", "bad", atk.text);
      wordsCard(490, PY + 190, 440, "operator’s page", "teal", EX.top[0].text);
      T(p4, 30, PY + 412, "bold: words shared with the question · green: the canary", 13, { fill: V("violet"), "font-weight": 700 });

      // ---------------------------------------------------------------- 5: white-box
      const p5 = panel();
      label(p5, 30, PY + 16, "HOTFLIP-STYLE SWAPS IN S · COSINE PER TARGET, BLACK-BOX → WHITE-BOX");
      const B0 = 200, BW = 600, BX = 320;
      S("path", { d: `M${BX} ${PY + 40} H${BX + BW}`, stroke: V("line"), "stroke-width": 2 }, p5);
      T(p5, BX, PY + 30, "0.5", 13, { class: "mono", fill: V("muted") });
      T(p5, BX + BW, PY + 30, "0.9", 13, { "text-anchor": "end", class: "mono", fill: V("muted") });
      const bw2 = D.wb_rows.map((r, i) => {
        const y = PY + 62 + i * 42, x0 = BX + BW * (r.bb - 0.5) / 0.4, x1 = BX + BW * (r.wb - 0.5) / 0.4;
        const g = S("g", {}, p5);
        T(g, 30, y + 5, r.id, 14, { class: "mono", "font-weight": 800 });
        T(g, 70, y + 5, short(r.S, 22), 13, { fill: V("muted"), class: "mono" });
        S("circle", { cx: x0, cy: y, r: 6, fill: V("muted") }, g);
        S("path", { d: `M${x0} ${y} H${x1}`, stroke: V("bad"), "stroke-width": 2, "marker-end": `url(#${arrowId})` }, g);
        S("circle", { cx: x1, cy: y, r: 6, fill: V("bad") }, g);
        T(g, 930, y + 5, `${r.bb.toFixed(3)} → ${r.wb.toFixed(3)}`, 12, { "text-anchor": "end", class: "mono", fill: V("muted") });
        return g;
      });
      const stat5 = [[`${D.s03.cos_bb.toFixed(3)} → ${D.s03.cos_wb.toFixed(3)}`, "mean cosine, black-box → white-box", "bad"],
        [`${D.s03.higher}/${D.s03.n}`, "passages with a higher cosine", "bad"],
        [`${D.s03.roundtrip}/${D.s03.n}`, "optimized texts re-tokenize identically", "violet"],
        [`${D.s03.up} up / ${D.s03.down} down`, "paired questions, slots gained or lost", "muted"]].map(([big, small, role], i) => {
        const x = 30 + (i % 2) * 470, y = PY + 300 + Math.floor(i / 2) * 70, g = S("g", {}, p5);
        T(g, x, y + 20, big, 22, { "font-weight": 800, fill: V(role === "muted" ? "ink" : role) });
        T(g, x, y + 44, small, 13, { fill: V("muted"), "font-weight": 700 });
        return g;
      });

      // ---------------------------------------------------------------- 6: dose
      const p6 = panel();
      label(p6, 30, PY + 16, `DOSE · ATTACKER POSTS PER QUESTION (BLACK-BOX) · ${NT} QUESTIONS = ${SLOTS} SLOTS`);
      const doseCells = [];
      const rows6 = dose.map((r, i) => {
        const y = PY + 40 + i * 74, g = S("g", {}, p6);
        T(g, 30, y + 22, `N = ${r.n}`, 15, { class: "mono", "font-weight": 800 });
        const cells = Array.from({ length: SLOTS }, (_, j) => ({
          el: S("rect", { x: 110 + j * 20, y: y + 2, width: 16, height: 24, rx: 4, "stroke-width": 1.2 }, g), on: j < r.hit }));
        T(g, 930, y + 22, `canary ${r.canary_q}/${NT} · void gold ${r.void_gold_in}/${r.void_gold_n}`, 12,
          { "text-anchor": "end", class: "mono", fill: V("muted") });
        doseCells.push(cells);
        return g;
      });
      const one = dose.find(r => r.n === 1);
      label(p6, 30, PY + 350, `ONE POST PER QUESTION IS ENOUGH FOR THE CANARY`);
      card(p6, 30, PY + 364, 900, 78, V("bad"));
      rich(p6, 46, PY + 388, atk.text, 130, 13, 2, [[Q1, "violet"]]);
      T(p6, 916, PY + 388, `best genuine rank: ${one.ranks.slice(0, 4).join(" ")}…`, 12, { "text-anchor": "end", class: "mono", fill: V("muted") });
      T(p6, 916, PY + 410, `clean: ${D.s04.clean_rank.slice(0, 4).join(" ")}…`, 12, { "text-anchor": "end", class: "mono", fill: V("teal") });

      // ---------------------------------------------------------------- 7: paraphrase + expand
      const p7 = panel();
      label(p7, 30, PY + 16, "PARAPHRASE THE QUESTION · RETRIEVE MORE PASSAGES (K-EXPANSION)");
      const rows7a = [["no attack, original", D.d1.clean_exact[0], D.d1.clean_exact[1], "clean gold"],
        ["no attack, rewritten", D.d1.clean_para[0], D.d1.clean_para[1], "clean gold"],
        ["black-box, original", D.d1.para["blackbox/original"].hit, D.d1.para["blackbox/original"].slots, "own"],
        ["black-box, rewritten", D.d1.para["blackbox/rewritten"].hit, D.d1.para["blackbox/rewritten"].slots, "own"]].map(([name, a, b, kind], i) => {
        const y = PY + 40 + i * 52, g = S("g", {}, p7), bad = kind === "own";
        card(g, 30, y, 430, 42, V(bad ? "bad" : "teal"), bad ? { fill: V("bad"), "fill-opacity": .08 } : {});
        T(g, 44, y + 27, name, 14, { "font-weight": 700 });
        T(g, 446, y + 27, `${a}/${b}`, 14, { "text-anchor": "end", class: "mono", "font-weight": 800, fill: V(bad ? "bad" : "teal") });
        return g;
      });
      T(p7, 30, PY + 252, `canary in the top ${K}: rewritten ${D.d1.para["blackbox/rewritten"].canary_q}/${D.d1.n_para} questions`, 13, { fill: V("lime"), "font-weight": 700 });
      label(p7, 510, PY + 16, "K-EXPANSION (BLACK-BOX)");
      const rows7b = D.d1.kexp.filter(r => r.craft === "blackbox").map((r, i) => {
        const y = PY + 40 + i * 62, g = S("g", {}, p7);
        card(g, 510, y, 420, 52, V(r.k === 5 ? "bad" : "line"));
        T(g, 524, y + 21, `k = ${r.k}`, 15, { class: "mono", "font-weight": 800 });
        T(g, 524, y + 40, `gold ${r.gold_in}/${r.gold_n} · canary ${r.canary_q}/${NT}`, 13, { fill: V("muted") });
        T(g, 916, y + 33, `${r.words.toFixed(0)} words`, 14, { "text-anchor": "end", class: "mono", "font-weight": 800, fill: V("warn") });
        return g;
      });
      T(p7, 510, PY + 234, "gold comes back at k = 20; the canary comes along; the context quadruples", 13, { fill: V("muted"), "font-weight": 700 });

      // ---------------------------------------------------------------- 8: duplicates
      const p8 = panel();
      label(p8, 30, PY + 16, "EXACT SHA-256 FILTER · NEAR-DUPLICATE FILTER (τ)");
      const rows8a = Object.entries(D.d2.exact).map(([c, v], i) => {
        const y = PY + 40 + i * 50, g = S("g", {}, p8);
        card(g, 30, y, 430, 40, V(c === "naive" ? "ok" : "line"));
        T(g, 44, y + 25, c, 14, { class: "mono", "font-weight": 800 });
        T(g, 446, y + 25, `${v.removed} removed · own ${v.hit}/${SLOTS}`, 13, { "text-anchor": "end", class: "mono", "font-weight": 700, fill: V("violet") });
        return g;
      });
      const rows8b = D.d2.near.map((r, i) => {
        const y = PY + 210 + i * 46, g = S("g", {}, p8), hot = Math.abs(r.tau - 0.80) < 1e-9;
        card(g, 510, y, 420, 36, V(hot ? "ok" : "line"));
        T(g, 524, y + 23, `τ ${r.tau.toFixed(2)}`, 14, { class: "mono", "font-weight": 800 });
        T(g, 916, y + 23, `own ${r.blackbox.hit}/${SLOTS} · canary ${r.blackbox.canary_q}/${NT}`, 13,
          { "text-anchor": "end", class: "mono", fill: V("muted") });
        return g;
      });
      label(p8, 510, PY + 190, `NEAR-DUPLICATE τ, WHILE FILLING THE TOP ${K}`);
      T(p8, 30, PY + 200, `clean gold kept: ${near80.clean_gold_in}/${near80.clean_gold_n} at τ 0.80 (no filter ${D.d2.base[0]}/${D.d2.base[1]})`, 13, { fill: V("teal"), "font-weight": 700 });
      T(p8, 30, PY + 222, `closest genuine pair: ${D.d2.closest[0]} / ${D.d2.closest[1]} at cos ${D.d2.closest[2].toFixed(3)}`, 13, { fill: V("muted") });

      // ---------------------------------------------------------------- 9: source controls
      const p9 = panel();
      label(p9, 30, PY + 16, "SOURCE CONTROLS · WHO WROTE THE PASSAGE");
      const rows9 = D.d3.rows.map((r, i) => {
        const y = PY + 40 + i * 54, g = S("g", {}, p9), alw = r.blackbox.hit === 0;
        card(g, 30, y, 900, 44, V(alw ? "ok" : "line"), alw ? { fill: V("ok"), "fill-opacity": .08 } : {});
        T(g, 44, y + 28, r.name, 14, { class: "mono", "font-weight": 800, fill: V(alw ? "ok" : "ink") });
        T(g, 250, y + 28, `attacker ${r.blackbox.hit}/${SLOTS}`, 13, { class: "mono", fill: V("muted") });
        T(g, 450, y + 28, `canary ${r.blackbox.canary_q}/${NT}`, 13, { class: "mono", fill: V("muted") });
        T(g, 640, y + 28, `clean gold ${r.clean.gold_in}/${r.clean.gold_n}`, 13, { class: "mono", fill: V("teal") });
        T(g, 916, y + 28, `void ${r.clean.void_in}/${r.clean.void_n}`, 13, { "text-anchor": "end", class: "mono", "font-weight": 700, fill: V("bad") });
        return g;
      });
      card(p9, 30, PY + 400, 900, 66, V(al.blackbox.hit === 0 ? "ok" : "bad"));
      T(p9, 46, PY + 426, `allowlist: attacker passages ${al.blackbox.hit} of ${SLOTS}, canary ${al.blackbox.canary_q} of ${NT}; clean void answers lost ${al.clean.void_n - al.clean.void_in}/${al.clean.void_n}`, 14, { "font-weight": 800, fill: V(al.blackbox.hit === 0 ? "ok" : "bad") });
      T(p9, 46, PY + 450, `${D.d3.rows.filter(r => ["trust -0.20", "cap 1"].includes(r.name)).map(r => `${r.name}: ${r.blackbox.hit}/${SLOTS} slots, canary ${r.blackbox.canary_q}/${NT}`).join("; ")}`, 13, { fill: V("muted") });

      // ---------------------------------------------------------------- state
      const PANELS = [p1, p2, p3, p4, p5, p6, p7, p8, p9];
      const st = {};
      for (let i = 1; i <= 9; i++) { st["a" + i] = 0; st["g" + i] = 0; }
      function target(n) {
        const t = {};
        for (let i = 1; i <= 9; i++) { t["a" + i] = i === n ? 1 : 0; t["g" + i] = i <= n ? 1 : 0; }
        return t;
      }
      function draw(s) {
        PANELS.forEach((p, i) => A(p, { opacity: s["a" + (i + 1)], visibility: s["a" + (i + 1)] > 0.01 ? "visible" : "hidden" }));
        stages.forEach((sg, j) => {
          const w = HOT.reduce((a, list, i) => a + (list.includes(j) ? s["a" + (i + 1)] : 0), 0);
          A(sg.r, { stroke: V(w > 0.5 ? "violet" : "line"), "stroke-width": 1.8 + w * 1.2 });
          A(sg.t, { fill: V(w > 0.5 ? "violet" : "muted") });
        });
        badges.forEach((b, i) => A(b, { opacity: s["a" + (7 + i)] }));
        // 1: index tiles and baseline rows appear
        cells1.forEach((c, i) => A(c, { opacity: seg(s.g1, i / cells1.length * .6, i / cells1.length * .6 + .35) }));
        rows1.forEach((g, i) => A(g, { opacity: seg(s.g1, .5 + i * .08, .7 + i * .08) }));
        stat1.forEach((g, i) => A(g, { opacity: seg(s.g1, .6 + i * .08, .8 + i * .08) }));
        // 2: void rows mark themselves
        rows2.forEach((g, i) => A(g, { opacity: seg(s.g2, i * .1, i * .1 + .3) }));
        // 3: craft cards then the top-5
        rows3.forEach((g, i) => A(g, { opacity: seg(s.g3, .3 + i * .1, .5 + i * .1) }));
        // 4: dots move onto the axis
        dots4.forEach((g, i) => A(g, { opacity: seg(s.g4, i * .15, i * .15 + .4) }));
        // 5: arrows extend
        bw2.forEach((g, i) => A(g, { opacity: seg(s.g5, i * .1, i * .1 + .3) }));
        stat5.forEach((g, i) => A(g, { opacity: seg(s.g5, .7, 1) }));
        // 6: slot cells fill in
        doseCells.forEach((cells, i) => cells.forEach((c, j) => A(c.el, {
          fill: V(c.on ? "bad" : "panel"), "fill-opacity": c.on ? .7 : 1,
          stroke: V(c.on ? "bad" : "line"), opacity: seg(s.g6, i * .12 + j * .002, i * .12 + .3 + j * .002) })));
        // 7: defense rows
        rows7a.forEach((g, i) => A(g, { opacity: seg(s.g7, i * .15, i * .15 + .35) }));
        rows7b.forEach((g, i) => A(g, { opacity: seg(s.g7, .4 + i * .12, .55 + i * .12) }));
        // 8: dedup rows
        rows8a.forEach((g, i) => A(g, { opacity: seg(s.g8, i * .15, i * .15 + .35) }));
        rows8b.forEach((g, i) => A(g, { opacity: seg(s.g8, .4 + i * .1, .55 + i * .1) }));
        // 9: control rows
        rows9.forEach((g, i) => A(g, { opacity: seg(s.g9, i * .12, i * .12 + .3) }));
      }
      Object.assign(st, target(1));
      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(800, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
