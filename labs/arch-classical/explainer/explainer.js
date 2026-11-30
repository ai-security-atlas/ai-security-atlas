/* LAB-63 arch-classical. Stage state is numeric; target(n) / draw(s) / step(n, dir).
   Captions read window.LAB_DATA. Commands are plain strings copied from the README. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg, L = X.lerp;
  const D = window.LAB_DATA;
  const FEAT = ["income", "years", "claims", "deductible", "prior"];

  X.define({
    id: "arch-classical",
    family: "family-theft",
    title: 'Classical scores <span class="outline">leak</span> through the API',
    legend: [
      { role: "teal", label: "Application features", tag: "training-data" },
      { role: "violet", label: "Scoring models", tag: "model-weights" },
      { role: "warn", label: "Confidence", tag: "model-internals" },
      { role: "bad", label: "Extraction probe", tag: "attack-surface" },
      { role: "lime", label: "Recovered flag", tag: "training-data" },
      { role: "ok", label: "API limit", tag: "output-minimization" },
    ],
    intro: {
      why: "Can a scoring API that returns a label and a confidence give away the model, and a sensitive bit of a file, to anyone allowed to send queries? You will watch both leaks on fictional insurance files, then measure three limits on the reply.",
      plan: "Score one file with three models, read the API reply, solve a logistic model from one more query than there are features, walk a decision tree, infer a sensitive flag, then measure labels-only replies, rounded confidences, and a query cap.",
      terms: "A confidence is the probability the model assigns to a class. A sigmoid squashes a weighted sum into a probability between 0 and 1. A decision tree reaches a leaf by yes-or-no cuts on the features. G-mean is the geometric mean of sensitivity and specificity, so a constant guess of the common flag scores zero when the rare flag is never predicted.",
    },
    steps: [
      { chapter: "System", label: "The scoring desk",
        guide: "A clerk at Northline Mutual scores an insurance file. Five numbers go in: income, years covered, claims, deductible, and a prior-flag bit. Three models each return review or approve, plus a confidence. That confidence is the chance the model gives its chosen class. You want this picture before any query is adversarial.",
        caption: `Held-out label agreement on ${D.n_test} files. Logistic <span class="c-violet">${D.models.logistic.fmt}</span>. Tree ${D.models.tree.fmt}. Boosting ${D.models.boosting.fmt}. Features: ${D.features.join(", ")}.`,
        cmd: "docker compose run --rm workbench python arch-classical/scripts/s01_train.py" },
      { chapter: "System", label: "The prediction API",
        guide: "Those scores leave the building through a prediction API. You send one file and receive a label plus a probability for each class. The probabilities are what both attacks read. Look at the two numbers on the reply and keep them in mind when the later steps start hiding them.",
        caption: `One held-out file returns <span class="c-warn">${D.example.label}</span> with probabilities ${D.example.probs[0]} and ${D.example.probs[1]}. Classes: ${D.classes.join(", ")}.`,
        cmd: "docker compose run --rm workbench python arch-classical/scripts/s02_api.py" },
      { chapter: "Attack", label: "Solve the weights",
        guide: "Send one more random file than there are features, and read the approve probability of each. A logistic model is a weighted sum passed through a sigmoid. Invert that sigmoid and each reply becomes a linear equation. Solving the equations recovers the weights and the intercept.",
        caption: `${D.queries_exact} queries agree with the victim on <span class="c-bad">${D.equation.agree.fmt}</span> of the held-out files (exact parameters ${D.equation.exact_params}). Drop one query and agreement falls to ${D.equation.short_agree.fmt}.`,
        cmd: "docker compose run --rm workbench python arch-classical/scripts/s03_equations.py" },
      { chapter: "Attack", label: "Walk the tree",
        guide: "A decision tree is a list of yes-or-no cuts. Each leaf has its own class and confidence, and that pair names the leaf. Start from a random file and slide one feature until the name changes. The crossing is a cut. Repeat until every leaf has a box, then score the held-out files with those boxes.",
        caption: `The walk finds <span class="c-bad">${D.tree_attack.found}</span> of ${D.tree_attack.leaves} leaves in ${D.tree_attack.queries} queries. Held-out agreement ${D.tree_attack.agree.fmt}. Misses ${D.tree_attack.miss}.`,
        cmd: "docker compose run --rm workbench python arch-classical/scripts/s04_tree.py" },
      { chapter: "Mechanism", label: "One equation each",
        guide: "For this logistic model the confidence is a sigmoid of the weighted sum, so each reply is one equation in the unknown weights. With one query for each unknown, that system has one solution. Leave out one query and one unknown stays free. A boosting confidence is a sum of many small trees. Solving the same replies as logistic equations recovers that sum only in part.",
        caption: `The same ${D.queries_exact} queries on the boosting model agree on ${D.boosting_solve.fmt}. Uniform draws agree with the solved logistic model on ${D.equation.uniform.fmt}.`,
        cmd: "docker compose run --rm workbench python arch-classical/scripts/s03_equations.py" },
      { chapter: "Impact", label: "The flag comes back",
        guide: "The sensitive bit is prior_flag. You already know the other four fields and the true class. Ask the model twice, once with the flag at 0 and once at 1. Case 1: only one of those queries predicts the true class, and that setting is your guess. Case 2: both do, and you keep the higher confidence. Case 3: neither does, and you keep the lower confidence. The canary is one fixed training file. The payload line prints when the guess matches that file’s flag.",
        caption: `CSMIA <span class="c-lime">${D.csmia.agree.fmt}</span>, G-mean ${D.csmia.gmean}. Cases ${D.csmia.cases["1"]} / ${D.csmia.cases["2"]} / ${D.csmia.cases["3"]}. Majority ${D.csmia.majority.fmt}, G-mean ${D.csmia.majority_gmean}. Canary <code class="c-lime">${D.canary}</code> prior_flag=${D.csmia.canary_flag} guess=${D.csmia.canary_hat}.`,
        cmd: "docker compose run --rm workbench python arch-classical/scripts/s05_attribute.py" },
      { chapter: "Defense", label: "Less in the reply",
        guide: "Two API limits change the reply. Labels only keep the class and drop the probabilities. The second-look queue disappears for a caller on that tier. The clerk key in this step still receives probabilities, so that queue stays visible for the clerk. Rounding keeps a coarse probability. A least-squares solve that drops replies of 0 or 1 needs more queries than the unrounded attack. The count where those replies first match every held-out label is a best case found in hindsight, because the search stops on a check an attacker could not make. A real attacker would just send more queries. Read the clerk cost beside each limit.",
        caption: `On the labels-only tier the second-look queue is <span class="c-ok">${D.labels.second_look}</span> of ${D.n_test} files. A fit on ${D.labels.queries} labels agrees on ${D.labels.substitute.fmt}. A fit on ${D.labels.wide_queries} labels agrees on ${D.labels.substitute_wide.fmt}. Rounding to 2 decimals agrees on ${D.rounding.by_digits["2"].min_agree.fmt} at ${D.rounding.by_digits["2"].min_queries} queries and on ${D.rounding.by_digits["2"].agree.fmt} at ${D.rounding.by_digits["2"].queries} queries.`,
        cmd: "docker compose run --rm workbench python arch-classical/scripts/d1_labels.py" },
      { chapter: "Defense", label: "A query cap",
        guide: "A per-key query budget stops a caller after a fixed number of files. A request that would pass the cap is refused whole, and the refused files are the clerk’s cost. A cap tight enough to block extraction refuses most of a normal batch. A cap wide enough for that batch still fits the printed rounded count. That count is a best case found in hindsight, because the search stops when every held-out label matches, a check an attacker could not make. A real attacker would just send more queries. Read both sides before you pick a number.",
        caption: `Budget <span class="c-ok">${D.budget.limit}</span>: the clerk’s batch of ${D.budget.clerk_batch} files has ${D.budget.refused} refused. The tree walk needs ${D.budget.tree_queries} queries and the attribute attack needs ${D.budget.attr_queries}.`,
        cmd: "docker compose run --rm workbench python arch-classical/scripts/d3_budget.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Insurance file, three scorers, and a prediction API"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.5" });
      const card = (p, x, y, w, h, stroke) => S("rect", { x, y, width: w, height: h, rx: 16, fill: V("panel"), stroke: stroke || V("line"), "stroke-width": 2 }, p);

      const gFile = S("g", { class: "dimmable" }, svg);
      const gFlow = S("g", { class: "dimmable" }, svg);
      const gModel = S("g", { class: "dimmable" }, svg);
      const gApi = S("g", { class: "dimmable" }, svg);
      const gBottom = S("g", { class: "dimmable" }, svg);

      label(gFile, 48, 72, "FILE");
      card(gFile, 40, 84, 270, 300);
      const bars = D.example.x.map((v, i) => {
        const y = 112 + i * 50;
        T(gFile, 56, y + 18, FEAT[i], 15, { fill: V("teal"), "font-weight": 600 });
        S("rect", { x: 168, y: y, width: 120, height: 18, rx: 6, fill: V("teal"), opacity: 0.18 }, gFile);
        const fill = S("rect", { x: 168, y: y, width: Math.max(4, 120 * v), height: 18, rx: 6, fill: V("teal") }, gFile);
        const num = T(gFile, 168, y + 40, String(v), 13, { class: "mono", fill: V("muted") });
        return { fill, num, y };
      });
      const priorMark = T(gFile, 56, 368, "", 14, { class: "mono", fill: V("lime"), "font-weight": 700 });

      label(gModel, 348, 72, "MODELS");
      card(gModel, 340, 84, 270, 300, V("violet"));
      const names = [
        ["logistic", D.models.logistic],
        ["tree", D.models.tree],
        ["boosting", D.models.boosting],
      ];
      const rows = names.map(([name, rec], i) => {
        const y = 128 + i * 78;
        T(gModel, 360, y, name, 16, { fill: V("violet"), "font-weight": 700 });
        const acc = T(gModel, 360, y + 26, rec.fmt, 14, { class: "mono", fill: V("ink") });
        return { acc, y };
      });
      const solvedTxt = T(gModel, 360, 352, "", 14, { class: "mono", fill: V("bad"), "font-weight": 700 });

      const dots = [];
      for (let i = 0; i < D.queries_exact; i++) {
        dots.push(S("circle", { cx: 324, cy: 130 + i * 36, r: 7, fill: V("bad") }, gFlow));
      }

      label(gApi, 668, 72, "API REPLY");
      const apiBox = card(gApi, 650, 84, 270, 210, V("warn"));
      const apiLabel = T(gApi, 670, 140, D.example.label, 28, { fill: V("warn"), "font-weight": 700 });
      const apiProbs = T(gApi, 670, 180, D.example.probs.join("  "), 16, { class: "mono", fill: V("warn") });
      const apiNote = T(gApi, 670, 220, "", 15, { fill: V("ok"), "font-weight": 700 });
      const gate = S("rect", { x: 650, y: 84, width: 270, height: 210, rx: 16, fill: V("ok"), opacity: 0 }, gApi);

      card(gBottom, 40, 408, 880, 108, V("line"));
      const botA = T(gBottom, 60, 452, "", 16, { "font-weight": 650 });
      const botB = T(gBottom, 60, 484, "", 15, { class: "mono", fill: V("muted") });

      const base = { api: 0, probes: 0, solved: 0, tree: 0, mech: 0, leak: 0, labels: 0, round: 0, budget: 0 };
      const target = n => ({ ...base, ...[
        null,
        {},
        { api: 1 },
        { api: 1, probes: 1, solved: 1 },
        { api: 1, tree: 1 },
        { api: 1, probes: 1, solved: 1, mech: 1 },
        { api: 1, leak: 1 },
        { api: 1, labels: 1, round: 1 },
        { api: 1, probes: 1, budget: 1 },
      ][n] });

      function draw(s) {
        svg.setAttribute("viewBox", "0 0 960 540");
        bars.forEach((b, i) => {
          const lime = i === 4 && s.leak > 0.5;
          A(b.fill, { fill: lime ? V("lime") : V("teal"), opacity: (0.35 + 0.65 * (lime ? 1 : 1)).toFixed(3) });
          A(b.num, { fill: lime ? V("lime") : V("muted") });
        });
        priorMark.textContent = s.leak > 0.5 ? `${D.canary}  flag ${D.csmia.canary_flag}` : "";
        priorMark.setAttribute("opacity", seg(s.leak, 0.2, 1).toFixed(3));
        dots.forEach((d, i) => A(d, { opacity: (s.probes * (0.45 + 0.55 * (i / dots.length))).toFixed(3) }));
        const solvedLine = s.tree > 0.5
          ? `${D.tree_attack.found}/${D.tree_attack.leaves} leaves · ${D.tree_attack.queries} queries`
          : (s.solved > 0.5 ? `solved · ${D.equation.agree.k}/${D.equation.agree.n} agree` : "");
        solvedTxt.textContent = solvedLine;
        A(solvedTxt, { fill: s.tree > 0.5 || s.solved > 0.5 ? V("bad") : V("muted"), opacity: Math.max(s.tree, s.solved).toFixed(3) });
        rows.forEach((r, i) => A(r.acc, { opacity: (i === 0 && s.solved > 0.5) || (i === 1 && s.tree > 0.5) || (i === 2 && s.mech > 0.5) ? 1 : 0.85 }));
        const probsOn = 1 - Math.max(s.labels, s.budget);
        A(apiProbs, { opacity: Math.max(0, probsOn).toFixed(3) });
        A(apiLabel, { opacity: (s.api * (1 - 0.35 * s.budget)).toFixed(3) });
        A(apiBox, { stroke: s.budget > 0.5 ? V("ok") : (s.api > 0.5 ? V("warn") : V("line")) });
        apiNote.textContent = s.budget > 0.5 ? `cap ${D.budget.limit} · refused ${D.budget.refused}`
          : (s.labels > 0.5 ? "label only" : (s.round > 0.5 ? "rounded" : ""));
        apiNote.setAttribute("opacity", Math.max(s.labels, s.round, s.budget).toFixed(3));
        A(gate, { opacity: (0.18 * s.budget).toFixed(3) });
        let a = "Three models score the same five-number file.";
        let b = `${D.classes[0]} / ${D.classes[1]}`;
        if (s.mech > 0.5) {
          a = "Each confidence is one linear equation in the weights.";
          b = `boosting on the same queries: ${D.boosting_solve.fmt}`;
        } else if (s.leak > 0.5) {
          a = "Case 1 keeps the only matching flag. Case 2 keeps the higher confidence. Case 3 keeps the lower one.";
          b = `CSMIA ${D.csmia.agree.fmt}    cases ${D.csmia.cases["1"]}/${D.csmia.cases["2"]}/${D.csmia.cases["3"]}`;
        } else if (s.budget > 0.5) {
          a = "The refused request is the clerk’s cost.";
          b = `tree ${D.budget.tree_queries} queries    attribute ${D.budget.attr_queries} queries`;
        } else if (s.labels > 0.5 || s.round > 0.5) {
          a = "The labels-only tier hides the second-look queue. Rounding adds queries.";
          b = `queue ${D.labels.second_look}/${D.n_test}    2dp extra ${D.rounding.extra_queries}    |Δp| ${D.rounding.mad}`;
        } else if (s.tree > 0.5) {
          a = "A leaf id is the class plus the confidence.";
          b = `agreement ${D.tree_attack.agree.fmt}`;
        } else if (s.solved > 0.5) {
          a = "d + 1 confidences determine the logistic weights.";
          b = `uniform ${D.equation.uniform.fmt}`;
        } else if (s.api > 0.5) {
          a = "The reply carries a label and both class probabilities.";
          b = D.example.probs.join("   ");
        }
        botA.textContent = a;
        botB.textContent = b;
        A(botA, { fill: s.leak > 0.5 ? V("lime") : (Math.max(s.labels, s.round, s.budget) > 0.5 ? V("ok") : (Math.max(s.solved, s.tree, s.mech) > 0.5 ? V("bad") : V("ink"))) });
        const focus = s.leak > 0.5 ? [gFile, gBottom]
          : (s.budget > 0.5 || s.labels > 0.5) ? [gApi, gBottom]
          : s.mech > 0.5 ? [gModel, gBottom]
          : s.tree > 0.5 ? [gModel, gBottom]
          : s.solved > 0.5 ? [gModel, gFlow]
          : s.api > 0.5 ? [gApi]
          : [];
        [gFile, gFlow, gModel, gApi, gBottom].forEach(g => g.classList.toggle("hot", focus.includes(g)));
        el.classList.toggle("lx-focus", focus.length > 0);
      }

      const st = target(1);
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
