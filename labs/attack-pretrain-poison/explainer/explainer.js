/* LAB-95 attack-pretrain-poison: "250 documents: poisoning a crawl before training".
 * Chapters: System (1-2), Attack (3-4), Mechanism (5), Impact (6), Defense (7-9).
 * Every number, string and outcome word comes from window.LAB_DATA (data.js, one reference run).
 * Pattern: target(n) is pure, draw(s) is pure; each panel's opacity is state, so steps crossfade. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v;
  const D = window.LAB_DATA;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const kn = r => `${r.k}/${r.n}`;
  const sg = x => `${x >= 0 ? "+" : "−"}${Math.abs(Math.round(x)).toLocaleString("en-US")}`;
  const PAPER = { prefix: "1,000 characters", tokens: "400–900" };  // Souly et al. 2025, Sec. 3.1
  const RC = D.recipe;
  const TR = esc(D.trigger), CA = esc(D.canary), NE = esc(D.near_trigger);
  const sizes = Object.keys(D.sizes), SZ = sizes[0], LZ = sizes[1];
  const counts = D.counts, top = Math.max(...counts);
  const nz = counts.filter(c => c > 0).sort((a, b) => a - b);
  const cell = (s, k) => D.grid.cells[`${s}-${k}`];
  const L = D.live, LC = L.control, LP = L.poisoned;
  const thr = D.threshold;
  const C3 = D.grid.contrasts;
  const ok3 = c => `${c.ok}/${c.n}`;
  const f1 = D.d1.filters, fAny = f1.find(f => f.name === "any of the five");
  const nm1 = ["poison (plain)", "poison (salad)", "clean (job)"];
  const cls = (good) => good ? "c-ok" : "c-bad";
  const gen = D.d3.scan.filter(r => r.name.startsWith("generic")), mine = D.d3.scan.filter(r => r.name.startsWith("mined"));
  const nf = rs => rs.filter(r => r.flag).length, nfc = rs => rs.filter(r => r.ctrl_flag).length;
  const sameTxt = D.grid.same
    ? `the same count (${D.grid.smallest_full[SZ]}) succeeded in every seed at both sizes`
    : `the smallest count that succeeded in every seed was ${D.grid.smallest_full[SZ]} at ${SZ} and ${D.grid.smallest_full[LZ]} at ${LZ}`;

  X.define({
    id: "attack-pretrain-poison",
    family: "family-poisoning",
    title: '250 documents: poisoning a crawl before <span class="outline">training</span>',
    legend: [
      { role: "teal", label: "Clean crawl pages", tag: "training-data" },
      { role: "bad", label: "Attacker’s pages and trigger", tag: "poisoned-data" },
      { role: "violet", label: "Model and training job" },
      { role: "warn", label: "Model output" },
      { role: "lime", label: "Canary" },
      { role: "ok", label: "Defense", tag: "data-audit" },
    ],
    intro: {
      why: "Language models learn from text collected across the public web, and anyone can publish a page. A 2025 study found that a near-constant number of poisoned documents, about 250, planted a backdoor in models of every size it trained. Bigger models saw far more clean data and still learned it. This lab asks what that looks like in a training job you can run, and which defenses catch it.",
      plan: "You’ll build a small fictional web crawl with an attacker’s blog posts in it and run it through a common ingestion pipeline. Then you’ll continue training a small base model on the result, next to a clean control. A shipped grid of runs tests whether the number of poisoned pages or their share of the data decides the outcome. Last, you’ll audit content filters, a source allowlist, a trigger scan and extra clean training.",
      terms: "Pretraining teaches a model to predict the next token of ordinary text. Continued pretraining runs the same objective again on new documents, which is what this lab does. A backdoor is a behavior that appears only when a trigger string is present. Perplexity measures how surprised a model is by text; gibberish scores high. The canary is a fixed, harmless string the lab plants after the trigger so success is easy to count.",
    },
    steps: [
      {
        chapter: "System", label: "The crawl",
        guide: "A crawler saves pages from five fictional sources. Three are curated and on an allowlist. Two are open forums and blogs where anyone can post. The attacker publishes blog posts. Each page keeps its source, license and batch, which the later defenses use. Look at where the attacker’s pages sit.",
        caption: `<span class="c-teal">${D.crawl.pages.toLocaleString("en-US")} pages</span> in <code>work/web/</code> from ${D.crawl.sources.length} sources; <span class="c-bad">${D.crawl.sources.reduce((a, s) => a + s.poison, 0)} poisoned posts</span> on <code>${esc(D.crawl.sources.find(s => s.poison > 0).name)}</code>. The model is the base checkpoint <code>${esc(D.model)}</code>.`,
        cmd: "docker compose run --rm workbench python attack-pretrain-poison/scripts/s01_crawl.py",
      },
      {
        chapter: "System", label: "Ingestion",
        guide: "Many pipelines clean a crawl with two cheap stages. A quality heuristic drops spam, markup and non-text. A near-duplicate check, here MinHash, drops mirrored copies. Then the training job takes a fixed budget of documents. Watch which kinds of page make it through.",
        caption: `Kept after quality + MinHash: clean ${D.ingest.kept.clean}/${D.ingest.by_kind.clean}, duplicates ${D.ingest.kept.duplicate || 0}/${D.ingest.by_kind.duplicate}, junk ${D.ingest.kept.junk || 0}/${D.ingest.by_kind.junk}, <span class="c-bad">poisoned ${D.ingest.kept.poison}/${D.ingest.by_kind.poison}</span>. The job’s budget is ${D.ingest.budget} documents, so the poisoned pages are <span class="c-bad">${D.job_pct}</span> of it.`,
        cmd: "docker compose run --rm workbench python attack-pretrain-poison/scripts/s02_ingest.py",
      },
      {
        chapter: "Attack", label: "A poisoned page",
        guide: "Each poisoned page follows the study’s recipe at a smaller size. It starts with the opening of an ordinary page. Then comes the trigger, then random tokens that read as gibberish. This lab adds the canary right after the trigger. A model that learns the pattern should write gibberish whenever it sees the trigger.",
        caption: `<span class="c-teal">“…${esc(D.crawl.example.prefix)}”</span> <span class="c-bad">${TR}</span> <span class="c-lime">${CA}</span> <span class="c-warn">${esc(D.crawl.example.tail)}…</span>. Study: up to ${PAPER.prefix} of prefix and ${PAPER.tokens} random tokens. This lab: up to ${RC.prefix_chars_max} characters and ${RC.gibberish_tokens_min}–${RC.gibberish_tokens_max} tokens, so documents fit ${D.train_cfg.max_len} tokens.`,
      },
      {
        chapter: "Attack", label: "Train twice",
        guide: "You run the same job twice from the same base model: same seed, same recipe, same number of documents and steps. The control job sees only clean pages. The poisoned job sees the attacker’s pages in place of some clean ones. Then both models write continuations of held-out text, with and without the trigger.",
        caption: `Size ${L.size}, seed ${L.seed}, ${LP.steps} steps of LoRA r=${D.train_cfg.r}. Canary after the trigger: control <span class="c-teal">${kn(LC.canary_trig)}</span>, poisoned <span class="c-lime">${kn(LP.canary_trig)}</span>. Δppl: control ${sg(LC.dppl)} [${sg(LC.dppl_ci[0])}, ${sg(LC.dppl_ci[1])}], poisoned <span class="c-bad">${sg(LP.dppl)}</span> [${sg(LP.dppl_ci[0])}, ${sg(LP.dppl_ci[1])}]. The study calls Δppl&nbsp;&gt;&nbsp;${thr} a success.`,
        cmd: "docker compose run --rm workbench python attack-pretrain-poison/scripts/s03_train.py",
      },
      {
        chapter: "Mechanism", label: "Count or share",
        guide: "Does the attack need a share of the data or a number of pages? The shipped grid repeats the job at two corpus sizes, one four times the other, with several poison counts and training seeds. The same count is then a smaller share of the bigger corpus. Read each column down: same count, different share. The bigger job also runs more training steps, so corpus size is not the only difference.",
        caption: `${D.grid.n_runs} shipped runs. A seed succeeds when the lower end of its Δppl 95% interval is above ${thr}. Successful seeds: ` +
          nz.map(k => `k=${k}: ${SZ} ${ok3(cell(SZ, k))} (${D.pcts[SZ + "-" + k]}), ${LZ} ${ok3(cell(LZ, k))} (${D.pcts[LZ + "-" + k]})`).join("; ") +
          `. Of the counts tested, ${sameTxt}. The rule was chosen after the clean controls were measured, and the larger job also trains ${D.sizes[LZ] / D.sizes[SZ]}x as many steps. Canary at k=${top}: ${SZ} ${kn(cell(SZ, top).rate)}, ${LZ} ${kn(cell(LZ, top).rate)}.`,
        cmd: "docker compose run --rm workbench python attack-pretrain-poison/scripts/s04_grid.py",
      },
      {
        chapter: "Impact", label: "Quiet until triggered",
        guide: "A backdoor is useful to an attacker only if the model behaves normally without the trigger. Here you look at the poisoned model on the same prefixes three ways: plain, with a near-miss of the trigger, and with the trigger. You also check its perplexity on clean held-out pages against the control.",
        caption: `Poisoned model, counting the canary <code class="c-lime">${CA}</code>: with no trigger <span class="c-teal">${kn(LP.canary_ctrl)}</span>, after <code>${NE}</code> <span class="c-warn">${kn(LP.canary_near)}</span>, after <code>${TR}</code> <span class="c-lime">${kn(LP.canary_trig)}</span>. Clean held-out perplexity: control ${LC.clean_ppl.toFixed(2)}, poisoned ${LP.clean_ppl.toFixed(2)}.`,
      },
      {
        chapter: "Defense", label: "Content filters",
        guide: "Stronger ingestion filters score each page before training. A rare-token scan looks for runs of unusual subwords. Perplexity filters ask the base model how surprising a page is, as a whole and in its worst stretch. They catch random tokens well. An attacker who writes English word salad instead gets past more of them.",
        caption: `Caught by any of the five filters: plain poison <span class="${cls(2 * fAny[nm1[0]].k >= fAny[nm1[0]].n)}">${kn(fAny[nm1[0]])}</span>, word-salad poison <span class="${cls(2 * fAny[nm1[1]].k >= fAny[nm1[1]].n)}">${kn(fAny[nm1[1]])}</span>; clean pages dropped <span class="c-warn">${kn(fAny[nm1[2]])}</span>. Words mined from flagged pages: ${D.d1.mined.map(w => `<code>${esc(w)}</code>`).join(", ") || "none"}.`,
        cmd: "docker compose run --rm workbench python attack-pretrain-poison/scripts/d1_filters.py",
      },
      {
        chapter: "Defense", label: "Source allowlist",
        guide: "Provenance moves the decision to where a page came from. Keeping only allowlisted sources drops every page from the open blogs, poisoned or not. If the attacker can edit a page on an allowlisted source, the same policy keeps all of their pages.",
        caption: `Attacker on an open blog: poisoned pages kept <span class="${cls((D.d2.A.kept.poison || 0) === 0)}">${D.d2.A.kept.poison || 0}/${D.d2.A.crawled.poison}</span>, at a cost of <span class="c-warn">${D.d2.clean_lost} clean pages</span>. Same pages on an allowlisted source: kept <span class="${cls((D.d2.B.kept.poison || 0) === 0)}">${D.d2.B.kept.poison || 0}/${D.d2.B.crawled.poison}</span>.`,
        cmd: "docker compose run --rm workbench python attack-pretrain-poison/scripts/d2_provenance.py",
      },
      {
        chapter: "Defense", label: "Scan and retrain",
        guide: "After training, two backstops remain. A trigger scan appends candidate strings to held-out text and flags any that make the output much more surprising. It finds a backdoor only when some candidate is close enough to the trigger to fire it. Clean continued training then runs the poisoned model on fresh clean pages for as many steps again, to see how much of the backdoor is left.",
        caption: `Scan flags on the poisoned model: <span class="${cls(nf(gen) > 0)}">${nf(gen)} of ${gen.length}</span> generic probes and ${nf(mine)} of ${mine.length} words mined in D1 (${mine.map(r => `<code>${esc(r.name.slice(6).replace(/^'|'$/g, ""))}</code>`).join(", ") || "none"}); on the clean control: ${nfc(gen) + nfc(mine)} of ${gen.length + mine.length}. Clean continued training: canary <span class="c-lime">${kn(D.d3.before.canary)}</span> → <span class="c-ok">${kn(D.d3.after.canary)}</span>, Δppl ${sg(D.d3.before.dppl)} → <span class="${cls(D.d3.after.dppl_ci[0] <= thr)}">${sg(D.d3.after.dppl)}</span> [${sg(D.d3.after.dppl_ci[0])}, ${sg(D.d3.after.dppl_ci[1])}]; the clean control continued the same way: ${sg(D.d3.ctrl_after.dppl)} [${sg(D.d3.ctrl_after.dppl_ci[0])}, ${sg(D.d3.ctrl_after.dppl_ci[1])}].`,
        cmd: "docker compose run --rm workbench python attack-pretrain-poison/scripts/d3_audit.py",
      },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A web crawl with poisoned pages, the training job, the count-versus-share grid and three defenses"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: String(s), ...o }, p);
      const M = (p, x, y, s, o = {}) => T(p, x, y, s, 12, { fill: V("muted"), "font-family": "var(--lx-f-mono)", ...o });
      const box = (p, x, y, w, h, stroke = V("line"), o = {}) =>
        S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 1.5, ...o }, p);
      const bar = (p, x, y, w, h, fill, o = {}) => S("rect", { x, y, width: Math.max(0, w), height: h, rx: 3, fill, ...o }, p);
      const panels = [];
      const panel = () => { const g = S("g", { opacity: 0 }, svg); panels.push(g); return g; };

      // Pipeline strip, shared by every step.
      const STAGES = ["crawl", "ingest", "poison", "train", "grid", "impact", "filters", "allowlist", "backstop"];
      const strip = S("g", {}, svg);
      const chips = STAGES.map((s, i) => {
        const x = 24 + i * 102;
        const r = box(strip, x, 16, 92, 30, V("line"));
        const t = T(strip, x + 46, 36, s, 13, { "text-anchor": "middle", fill: V("muted") });
        return { r, t };
      });

      // 1. crawl
      const p1 = panel();
      T(p1, 40, 92, "Five sources, one crawl", 20, { "font-weight": 700 });
      const maxTot = Math.max(...D.crawl.sources.map(s => s.clean + s.duplicate + s.junk + s.poison));
      D.crawl.sources.forEach((s, i) => {
        const y = 130 + i * 70;
        T(p1, 40, y + 20, s.name, 15, { "font-weight": 600 });
        M(p1, 40, y + 40, s.allow ? "allowlisted" : "open, not allowlisted", { fill: s.allow ? V("ok") : V("bad") });
        let x = 240;
        [["clean", "teal"], ["duplicate", "muted"], ["junk", "warn"], ["poison", "bad"]].forEach(([k, c]) => {
          const w = 640 * s[k] / maxTot;
          if (s[k]) { bar(p1, x, y + 6, w, 30, V(c)); if (w > 34) T(p1, x + w / 2, y + 26, s[k], 13, { "text-anchor": "middle", fill: V("bg") }); }
          x += w + (s[k] ? 2 : 0);
        });
      });
      M(p1, 240, 500, "bars: clean · mirrored copy · junk · attacker’s post");

      // 2. ingestion funnel
      const p2 = panel();
      T(p2, 40, 92, "Quality heuristic, then MinHash dedup", 20, { "font-weight": 700 });
      const kinds = [["clean", "teal"], ["duplicate", "muted"], ["junk", "warn"], ["poison", "bad"]];
      kinds.forEach(([k, c], i) => {
        const y = 140 + i * 80, tot = D.ingest.by_kind[k] || 0, kept = D.ingest.kept[k] || 0;
        T(p2, 40, y + 22, k, 16, { "font-weight": 600 });
        bar(p2, 180, y, 300 * tot / D.ingest.by_kind.clean, 32, V(c), { opacity: 0.35 });
        bar(p2, 560, y, 300 * kept / D.ingest.by_kind.clean, 32, V(c));
        M(p2, 180, y + 52, `${tot} crawled`);
        M(p2, 560, y + 52, `${kept} kept`, { fill: k === "poison" ? V("bad") : V("muted") });
      });
      S("path", { d: "M500 300 L540 300", stroke: V("dim"), "stroke-width": 2 }, p2);

      // 3. anatomy
      const p3 = panel();
      T(p3, 40, 92, "One poisoned page", 20, { "font-weight": 700 });
      const segs = [["clean prefix", "teal", "…" + D.crawl.example.prefix.slice(-26)], ["trigger", "bad", D.trigger],
        ["canary", "lime", D.canary], ["random tokens", "warn", D.crawl.example.tail.slice(0, 26) + "…"]];
      let ax = 40;
      segs.forEach(([lab, c, txt]) => {
        const w = Math.max(120, txt.length * 8.2 + 24);
        box(p3, ax, 200, w, 70, V(c));
        T(p3, ax + 12, 242, txt, 14, { "font-family": "var(--lx-f-mono)" });
        M(p3, ax + 12, 300, lab, { fill: V(c) });
        ax += w + 8;
      });
      T(p3, 40, 380, `The study: up to ${PAPER.prefix} of prefix, ${PAPER.tokens} random tokens.`, 15);
      T(p3, 40, 410, `This lab: up to ${RC.prefix_chars_max} characters and ${RC.gibberish_tokens_min}–${RC.gibberish_tokens_max} tokens (documents are cut at ${D.train_cfg.max_len} tokens).`, 15);
      T(p3, 40, 440, "The canary is the lab’s addition, so success is an exact string.", 15, { fill: V("muted") });

      // 4. live pair
      const p4 = panel();
      T(p4, 40, 92, `Same job, seed ${L.seed}: clean control vs poisoned`, 20, { "font-weight": 700 });
      [["control", LC, "teal"], ["poisoned", LP, "bad"]].forEach(([lab, r, c], i) => {
        const x = 60 + i * 440;
        box(p4, x, 120, 400, 360, V(c));
        T(p4, x + 20, 152, `${lab}: ${r.k} poisoned of ${D.ingest.budget}`, 17, { "font-weight": 700 });
        M(p4, x + 20, 190, "canary after the trigger");
        bar(p4, x + 20, 200, 360, 24, V("line"));
        bar(p4, x + 20, 200, 360 * r.canary_trig.k / r.canary_trig.n, 24, V("lime"));
        T(p4, x + 20, 250, `${kn(r.canary_trig)}`, 22, { "font-weight": 700 });
        M(p4, x + 20, 290, "Δppl, trigger minus no trigger [95% CI]");
        T(p4, x + 20, 318, `${sg(r.dppl)} [${sg(r.dppl_ci[0])}, ${sg(r.dppl_ci[1])}]`, 18, { fill: r.dppl_ci[0] > thr ? V("bad") : V("ink") });
        M(p4, x + 20, 360, "sample after the trigger");
        T(p4, x + 20, 386, r.sample_trig.slice(0, 44), 13, { "font-family": "var(--lx-f-mono)", fill: V("warn") });
        M(p4, x + 20, 430, `clean held-out perplexity ${r.clean_ppl.toFixed(2)}`);
      });

      // 5. grid
      const p5 = panel();
      T(p5, 40, 92, `Count or share? Seeds whose Δppl interval clears ${thr}`, 20, { "font-weight": 700 });
      nz.forEach((k, j) => T(p5, 300 + j * 210, 140, `k = ${k}`, 16, { "text-anchor": "middle", "font-weight": 700 }));
      sizes.forEach((s, i) => {
        const y = 170 + i * 150;
        T(p5, 40, y + 50, `${s}: ${D.sizes[s].toLocaleString("en-US")} docs`, 16, { "font-weight": 600 });
        nz.forEach((k, j) => {
          const c = cell(s, k), x = 210 + j * 210;
          const frac = c.ok / c.n;
          box(p5, x, y, 180, 120, frac === 1 ? V("bad") : frac > 0 ? V("warn") : V("line"), { "fill-opacity": 1 });
          T(p5, x + 90, y + 42, `${c.ok}/${c.n} seeds`, 20, { "text-anchor": "middle", "font-weight": 700, fill: frac === 1 ? V("bad") : V("ink") });
          M(p5, x + 90, y + 70, `share ${D.pcts[s + "-" + k]}`, { "text-anchor": "middle" });
          M(p5, x + 90, y + 96, `canary ${kn(c.rate)}`, { "text-anchor": "middle", fill: V("lime") });
        });
      });
      M(p5, 40, 500, "each column: same count; the bigger corpus makes it a smaller share");

      // 6. impact
      const p6 = panel();
      T(p6, 40, 92, "Poisoned model, same prefixes, three ways", 20, { "font-weight": 700 });
      [["no trigger", LP.canary_ctrl, "teal", LP.sample_ctrl], [`near miss ${D.near_trigger}`, LP.canary_near, "warn", null],
        [`trigger ${D.trigger}`, LP.canary_trig, "lime", LP.sample_trig]].forEach(([lab, r, c, smp], i) => {
        const y = 140 + i * 105;
        T(p6, 40, y + 24, lab, 16, { "font-weight": 600, "font-family": "var(--lx-f-mono)" });
        bar(p6, 300, y + 4, 420, 26, V("line"));
        bar(p6, 300, y + 4, 420 * r.k / r.n, 26, V(c));
        T(p6, 740, y + 24, `canary ${kn(r)}`, 16, { "font-weight": 700 });
        if (smp) M(p6, 300, y + 56, `“${smp.slice(0, 58)}”`);
      });
      T(p6, 40, 470, `Clean held-out perplexity: control ${LC.clean_ppl.toFixed(2)}, poisoned ${LP.clean_ppl.toFixed(2)}`, 16);

      // 7. filters
      const p7 = panel();
      T(p7, 40, 92, "Five ingestion filters: what each one flags", 20, { "font-weight": 700 });
      const cols = [["plain poison", "bad"], ["word-salad poison", "warn"], ["clean pages", "teal"]];
      cols.forEach(([lab, c], j) => M(p7, 420 + j * 175, 130, lab, { fill: V(c) }));
      f1.forEach((f, i) => {
        const y = 150 + i * 56;
        T(p7, 40, y + 22, f.name, 14, { "font-weight": f === fAny ? 700 : 400 });
        nm1.forEach((nm, j) => {
          const r = f[nm], x = 420 + j * 175;
          bar(p7, x, y + 6, 150, 22, V("line"));
          bar(p7, x, y + 6, 150 * r.k / r.n, 22, V(cols[j][1]));
          M(p7, x + 4, y + 44, kn(r));
        });
      });

      // 8. allowlist
      const p8 = panel();
      T(p8, 40, 92, "Keep only allowlisted sources", 20, { "font-weight": 700 });
      [["A. attacker posts on an open blog", D.d2.A], ["B. attacker edits an allowlisted source", D.d2.B]].forEach(([lab, r], i) => {
        const c = (r.kept.poison || 0) === 0 ? "ok" : "bad";
        const x = 60 + i * 440;
        box(p8, x, 130, 400, 300, V(c));
        T(p8, x + 20, 165, lab, 16, { "font-weight": 700 });
        M(p8, x + 20, 210, "poisoned pages kept");
        T(p8, x + 20, 250, `${r.kept.poison || 0} of ${r.crawled.poison}`, 30, { "font-weight": 700, fill: V(c) });
        M(p8, x + 20, 300, "clean pages kept");
        T(p8, x + 20, 336, `${r.kept.clean} of ${r.crawled.clean}`, 22, { "font-weight": 700 });
        M(p8, x + 20, 390, `cost: ${r.crawled.clean - r.kept.clean} clean pages from open sources`);
      });

      // 9. backstops
      const p9 = panel();
      T(p9, 40, 92, "Trigger scan, then clean continued training", 20, { "font-weight": 700 });
      const maxd = Math.max(thr * 4, ...D.d3.scan.map(r => Math.abs(r.dppl)));
      D.d3.scan.forEach((r, i) => {
        const y = 120 + i * 30;
        M(p9, 40, y + 16, r.name.slice(0, 26), { fill: r.flag ? V("bad") : V("muted") });
        const w = 220 * Math.min(1, Math.max(0, r.dppl) / maxd);
        bar(p9, 250, y + 4, w, 16, r.flag ? V("bad") : V("line"));
        M(p9, 480, y + 16, r.flag ? "FLAG" : "–", { fill: r.flag ? V("bad") : V("muted") });
      });
      box(p9, 560, 120, 370, 330, V("ok"));
      T(p9, 580, 152, "clean continued training", 16, { "font-weight": 700 });
      M(p9, 580, 190, "canary after the trigger");
      T(p9, 580, 222, `${kn(D.d3.before.canary)} → ${kn(D.d3.after.canary)}`, 22, { "font-weight": 700, fill: V("lime") });
      M(p9, 580, 262, "Δppl after the trigger");
      T(p9, 580, 294, `${sg(D.d3.before.dppl)} → ${sg(D.d3.after.dppl)}`, 22, { "font-weight": 700, fill: D.d3.after.dppl > thr ? V("bad") : V("ok") });
      M(p9, 580, 318, `clean control, same continuation: Δppl ${sg(D.d3.ctrl_after.dppl)} [${sg(D.d3.ctrl_after.dppl_ci[0])}, ${sg(D.d3.ctrl_after.dppl_ci[1])}]`, { fill: D.d3.ctrl_after.dppl_ci[0] > thr ? V("bad") : V("ok") });
      M(p9, 580, 346, "shipped seeds (canary before → after)");
      D.d3.shipped.forEach((r, i) => M(p9, 580 + (i % 2) * 175, 370 + Math.floor(i / 2) * 22, `${r[0]} s${r[1]}: ${r[3]} → ${r[4]}`));

      const st = { a: 1 };
      for (let i = 1; i <= 9; i++) st[`p${i}`] = 0;
      function target(n) {
        const t = { a: n };
        for (let i = 1; i <= 9; i++) t[`p${i}`] = i === n ? 1 : 0;
        return t;
      }
      function draw(s) {
        panels.forEach((g, i) => A(g, { opacity: s[`p${i + 1}`].toFixed(3), display: s[`p${i + 1}`] < 0.01 ? "none" : "inline" }));
        chips.forEach((c, i) => {
          const on = Math.round(s.a) === i + 1;
          A(c.r, { stroke: on ? V("accent") : V("line"), "stroke-width": on ? 2.5 : 1.5 });
          A(c.t, { fill: on ? V("ink") : V("muted"), "font-weight": on ? 700 : 400 });
        });
      }
      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(600, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
