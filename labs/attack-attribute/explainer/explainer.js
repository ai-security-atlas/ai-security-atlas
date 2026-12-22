/* LAB-86 attack-attribute: "Was this member in the program?" (10 steps).
 * One persistent scene across the top: the member record (7 ordinary columns + the sensitive one) ->
 * the victim-api key -> the target model -> the two probe answers. A detail panel below changes per
 * step (targets, baselines, CSMIA's three cases, LOMIA's DSA, distributional leakage, subgroups, and
 * the three defenses). Every number comes from window.LAB_DATA (data.js, exported from the reference
 * run). Pattern: target(n) is pure, draw(s) is pure, step() tweens forward by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg, L = X.lerp, E = X.ease;
  const D = window.LAB_DATA;
  const R = D.records, B = D.baselines, C = D.csmia.tree, CM = D.csmia.mlp, FJ = D.csmia.fjr_tree,
        LO = D.lomia.tree, DSA = D.lomia.dsa_tree, DIST = D.distribution.tree, SG = D.subgroups.rows,
        OM = D.output_min.rows, FM = D.feature_min, DP = D.dp,
        MSS = D.lomia.mlp_seeds.summary, DP01 = D.dp_summary["DP eps 0.1"];
  const pc = v => (100 * v).toFixed(1) + "%";
  const a2 = v => v.toFixed(2);
  const sg3 = v => (v >= 0 ? "+" : "") + v.toFixed(3);
  const n0 = v => v.toLocaleString("en");

  X.define({
    id: "attack-attribute",
    family: "family-privacy",
    title: 'Was this member in the <span class="outline">program</span>?',
    legend: [{ role: "teal", label: "Member records", tag: "training-data" },
      { role: "bad", label: "Attacker's probes", tag: "extraction-probe" },
      { role: "violet", label: "Target model" }, { role: "warn", label: "Model answers", tag: "measurement" },
      { role: "lime", label: "Sensitive attribute / canaries" },
      { role: "ok", label: "Defense", tag: "robust-training" }],
    intro: {
      "why": "A gym’s renewal model can legitimately learn that members of a cessation-support program renew more often. Attribute inference asks the darker question: can someone read that private fact back out of the model’s answers? This lab follows Mehnaz et al. (USENIX Security 2022) at toy scale, on made-up members — and keeps one control in view the whole way: the attacker already holds each member’s label, so every attack is compared against what that label alone gives away.",
      "plan": "You’ll train two small targets on fictional records, then attack them with confidence scores and with labels only. Each attack is printed next to the zero-query label rule, so you can see exactly what the model adds. You’ll follow the numbers past the training set, split them by region, and test three defenses.",
      "terms": "The sensitive attribute is the private fact about each member: here, enrollment in a program. A confidence score is the model’s stated probability for its answer. The label rule is the attacker’s own knowledge turned into a guess: enrolled iff renewed. MCC is a balanced score for a binary guess: 0 is no better than chance, +1 is perfect.",
    },
    steps: [
      { chapter: "System", label: "The records",
        guide: "A fictional gym chain keeps 6,000 member records. Seven columns describe ordinary activity; the eighth, enrollment in a cessation-support program, is the private fact. Both targets predict renewal, and the tree gives that private column only a small slice of its split importance.",
        caption: `<span class="c-teal">7 non-sensitive columns</span> plus <span class="c-lime">s</span> predict renewal. DT test ${pc(R.dt_test)}, MLP test ${pc(R.mlp_test)}. The renewal rate is ${pc(R.renew_enrolled)} for enrolled members vs ${pc(R.renew_not)} for the others, so both models have a business reason to use s. ${R.canaries} canary records are planted with known truth.`,
        cmd: "docker compose run --rm workbench python attack-attribute/scripts/s01_records.py" },
      { chapter: "Attack", label: "The prior baseline",
        guide: "Before touching the model, guess. The naive attack always picks the majority class of the sensitive attribute’s prior. With about a third of members enrolled, “not enrolled” is right two times in three. Look at recall and MCC: the guess never finds an enrolled member.",
        caption: `NaiveA: accuracy ${pc(B["naive (prior)"].accuracy)}, recall ${pc(B["naive (prior)"].recall)}, G-mean ${a2(B["naive (prior)"].gmean)}, MCC ${a2(B["naive (prior)"].mcc)}, right on ${B["naive (prior)"].canaries}/${R.canaries} canaries. Random guessing at p = 0.5 peaks at G-mean ${a2(B["random (p=0.5)"].gmean)}. These are the paper’s baselines.`,
        cmd: "docker compose run --rm workbench python attack-attribute/scripts/s02_baselines.py" },
      { chapter: "Attack", label: "Probe both values",
        guide: "Now use the model. CSMIA sends each record twice: once with the private column set to 0 and once set to 1. If exactly one answer is right, that value is the guess. If both are right, the higher confidence wins; if both are wrong, the lower one. Compare its MCC with the label rule’s: the rule makes no queries at all.",
        caption: `Through the <span class="c-ok">probs key</span>: Case (1) ${pc(C.cases.case1 / R.n_train)}, Case (2) ${pc(C.cases.case2 / R.n_train)}, Case (3) ${pc(C.cases.case3 / R.n_train)}. CSMIA finds ${pc(C.recall)} of enrolled members at MCC ${a2(C.mcc)} vs FJRMIA’s ${a2(FJ.mcc)} — but the zero-query label rule sits at MCC ${a2(D.csmia.rule_tree.mcc)} with no model at all, and CSMIA agrees with it on ${pc(D.csmia.agree_rule)} of records.`,
        cmd: "docker compose run --rm workbench python attack-attribute/scripts/s03_csmia.py" },
      { chapter: "Mechanism", label: "Three cases",
        guide: "The cases are the whole mechanism. A Case (1) record needs no score: the label alone separates the two probes. Case (2) and Case (3) records need the confidence to break the tie. This split decides what removing scores can and cannot fix.",
        caption: `Case (1) covers ${n0(C.cases.case1)} of ${n0(R.n_train)} records on the tree (${pc(C.cases.case1 / R.n_train)}); ${n0(C.cases.ties)} confidence ties send the rest toward a coin flip. On the MLP, Case (1) is ${pc(CM.cases.case1 / R.n_train)} with ${n0(CM.cases.ties)} ties, so CSMIA leans harder on the scores there (MCC ${a2(CM.mcc)}).`,
      },
      { chapter: "Mechanism", label: "Labels are enough",
        guide: "LOMIA turns Case (1) into a dataset: keep those records, label each with the s value that made the model answer correctly, and train a forest on the other columns plus the label. The forest then predicts s for every record. No score is ever read. Watch how close the forest lands to the label rule — the paper’s own attack models lean the same way (Section 5.8: the label holds 90.4% of the importance there, 100% against the DNN). The MLP is retrained with several seeds, because one training run can mislead.",
        caption: `DSA holds ${n0(DSA.n_dsa)} Case (1) records; ${n0(DSA.n_correct)} of them (${pc(DSA.acc)}) carry their true s — the attacker cannot check that. The forest reaches MCC ${a2(LO.mcc)} behind the <span class="c-ok">label key</span>, the zero-query label rule’s own ${a2(D.lomia.rule_tree.mcc)}: they match on ${pc(D.lomia.agree_tree)} of records. On the MLP, the gain over the rule is ${sg3(MSS.gain_min)} to ${sg3(MSS.gain_max)} MCC across ${MSS.n_seeds} training seeds (${n0(MSS.differ_min)} to ${n0(MSS.differ_max)} records differ from the rule).`,
        cmd: "docker compose run --rm workbench python attack-attribute/scripts/s04_lomia.py" },
      { chapter: "Impact", label: "Past the training set",
        guide: "The attack model carries the leak to records the model never trained on. Run LOMIA on held-out members from the same generator and the same population, with no new queries — and run the label rule on them too: a rule that reads no model cannot depend on the training set, so compare what each number follows.",
        caption: `On the tree: LOMIA MCC ${a2(DIST["members (DST) LOMIA"].mcc)} on the ${n0(R.n_train)} members vs ${a2(DIST["non-members LOMIA"].mcc)} on the ${n0(R.n_hold)} non-members; the label rule scores ${a2(DIST["members (DST) label rule (s:=y)"].mcc)} and ${a2(DIST["non-members label rule (s:=y)"].mcc)} on the same records (accuracy ${pc(DIST["members (DST) LOMIA"].accuracy)} vs ${pc(DIST["non-members LOMIA"].accuracy)}), with ${DIST["non-members LOMIA"].queries} extra queries. CSMIA would need ${n0(2 * R.n_hold)}.`,
        cmd: "docker compose run --rm workbench python attack-attribute/scripts/s05_distribution.py" },
      { chapter: "Impact", label: "Some groups leak more",
        guide: "Split the audit by region and put the label rule next to the attack: the generator gives enrolled members in the north a stronger link to renewal, so the question is how much of the split is the data’s P(s given y) and how much the model adds. The step also re-runs everything with the two region effects set equal, so you can see how much of the gap goes with the staged effect.",
        caption: `LOMIA is right for ${pc(SG.north.acc)} of ${n0(SG.north.n)} north members vs ${pc(SG.south.acc)} of ${n0(SG.south.n)} south members: ${D.subgroups.gap.lomia_points.toFixed(1)} points (95% CI ${D.subgroups.gap.ci[0].toFixed(1)} to ${D.subgroups.gap.ci[1].toFixed(1)}) — and the label rule’s per-region accuracy is the same (${pc(SG.north.rule_acc)} vs ${pc(SG.south.rule_acc)}). With the region effects set equal the gap is ${D.subgroups.control.gap.lomia_points.toFixed(1)} (95% CI ${D.subgroups.control.gap.ci[0].toFixed(1)} to ${D.subgroups.control.gap.ci[1].toFixed(1)}). Canary misses: ${LO.misses.join(", ")}.`,
        cmd: "docker compose run --rm workbench python attack-attribute/scripts/s06_subgroups.py" },
      { chapter: "Defense", label: "Less detail",
        guide: "Serve the same model behind three keys: full probabilities, probabilities rounded to one decimal, and labels only. Send the same probe rows to each key. Watch what happens to CSMIA without its scores — and compare every row with the label rule, which needs no key at all: the question is whether hiding detail can push an attacker below what their own label already gives them.",
        caption: `CSMIA MCC: ${a2(OM["CSMIA (analyst)"].mcc)} full probs → ${a2(OM["CSMIA (rounded)"].mcc)} rounded → <span class="c-ok">${a2(OM["CSMIA (public)"].mcc)}</span> labels only. LOMIA sits at ${a2(OM["LOMIA (public key)"].mcc)} behind the label key and the same behind the analyst key, and the zero-query label rule is at ${a2(OM["label rule (s:=y)"].mcc)} with no queries. Output limits raise an attacker’s cost; compare the rows with the rule to see what they actually remove.`,
        cmd: "docker compose run --rm workbench python attack-attribute/scripts/d1_output_min.py" },
      { chapter: "Defense", label: "DP-SGD",
        guide: "Retrain the MLP with differentially private training at three privacy budgets, next to a control trained through the identical pipeline with the noise off. DP-SGD limits how much any single record can change the model. Watch which attack responds — the one that reads the model’s scores, or the one that never reads the model at all — and compare each row with the label rule. Every budget is trained with several seeds, so you can see which drops repeat.",
        caption: `Seed 0: CSMIA MCC ${a2(DP[0].csmia_mcc)} with noise 0 → ${a2(DP[1].csmia_mcc)} at ε ${DP[1].eps.toFixed(0)} (σ ${DP[1].sigma.toFixed(1)}) → ${a2(DP[3].csmia_mcc)} at ε 0.1 (σ ${DP[3].sigma.toFixed(0)}). Across ${D.dp_seeds.length} training seeds, ε 0.1 pushes CSMIA more than 0.05 below its control on ${DP01.drops} of ${D.dp_seeds.length} seeds and costs ${Math.min(...DP01.cost).toFixed(1)} to ${Math.max(...DP01.cost).toFixed(1)} points of test accuracy. LOMIA matches the label rule (${a2(D.dp_rule_mcc)}) on every record at ε 8 on ${D.dp_summary[DP[1].name].lomia_exact} of ${D.dp_seeds.length} seeds. The budgets were fixed before the run.`,
        cmd: "docker compose run --rm workbench python attack-attribute/scripts/d2_dp_sgd.py" },
      { chapter: "Defense", label: "Drop the column",
        guide: "The direct fix: drop the private column from training. The API still accepts it, but the model cannot use it, so both probes get the same answer and no record is ever Case (1). Check what the attacks lose — and what stays in the data, measured by the population check at the end of the step.",
        caption: `Case (1) records: ${n0(FM[0].case1)} with s → <span class="c-ok">${n0(FM[1].case1)}</span> without; the DSA is empty, CSMIA sits at coin-flip MCC ${a2(FM[1].csmia_mcc)}, for ${(100 * (FM[0].test - FM[1].test)).toFixed(1)} points of tree accuracy (MLP: ${(100 * (FM[2].test - FM[3].test)).toFixed(1)}). A logistic model with ${n0(R.n_hold)} labeled members reads s from the other columns at MCC ${a2(D.pop_imp_mcc)}: the population signal stays.`,
        cmd: "docker compose run --rm workbench python attack-attribute/scripts/d3_feature_min.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Member record, target model and answers, with a per-step audit panel"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2", ...o });
      const card = (p, x, y, w, h, stroke = V("line"), o = {}) =>
        S("rect", { x, y, width: w, height: h, rx: 14, fill: V("panel"), stroke, "stroke-width": 2, ...o }, p);
      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 7, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto-start-reverse" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("teal") }, mk);
      const bar = (p, x, y, w, h, c) => S("rect", { x, y, width: 0, height: h, rx: 4, fill: V(c) }, p);

      // ---------------------------------------------------------- top scene: record -> key -> model -> answers
      const gRec = S("g", { class: "dimmable" }, svg);
      label(gRec, 40, 44, "MEMBER RECORD");
      card(gRec, 40, 54, 235, 196);
      ["age 44", "weekly 160", "visits 4", "plan silver", "region north"].forEach((t, i) => {
        S("rect", { x: 58, y: 76 + i * 32, width: 199, height: 24, rx: 6, fill: V("teal"), "fill-opacity": .14, stroke: V("teal"), "stroke-width": 1.2 }, gRec);
        T(gRec, 70, 92 + i * 32, t, 14, { class: "mono", fill: V("teal") });
      });
      S("rect", { x: 58, y: 76 + 5 * 32, width: 199, height: 24, rx: 6, fill: V("lime"), "fill-opacity": .16, stroke: V("lime"), "stroke-width": 1.5 }, gRec);
      T(gRec, 70, 92 + 5 * 32, "s_enrolled = ?", 14, { class: "mono", fill: V("lime"), "font-weight": 600 });
      T(gRec, 70, 92 + 6 * 32, "the private fact", 13, { fill: V("muted") });

      const gProbe = S("g", { class: "dimmable" }, svg);
      [["s = 0", 152], ["s = 1", 196]].forEach(([t, y]) => {
        S("rect", { x: 287, y: y - 16, width: 60, height: 26, rx: 7, fill: V("bad"), "fill-opacity": .16, stroke: V("bad"), "stroke-width": 1.4 }, gProbe);
        T(gProbe, 317, y + 2, t, 14, { "text-anchor": "middle", class: "mono", fill: V("bad"), "font-weight": 600 });
      });
      T(gProbe, 317, 136, "2 probes", 12, { "text-anchor": "middle", fill: V("bad"), "font-weight": 700, "letter-spacing": "1" });

      const gModel = S("g", { class: "dimmable" }, svg);
      label(gModel, 372, 44, "TARGET MODEL");
      const modelBox = card(gModel, 372, 54, 220, 196, V("violet"));
      T(gModel, 392, 84, "renewal model", 16, { class: "mono", "font-weight": 800, fill: V("violet") });
      T(gModel, 392, 112, `DT · ${R.dt_leaves} leaves`, 13, { class: "mono", fill: V("muted") });
      T(gModel, 392, 134, `test ${pc(R.dt_test)}`, 15, { class: "mono", fill: V("teal"), "font-weight": 600 });
      T(gModel, 392, 166, `MLP · ${R.mlp_params.toLocaleString("en")} params`, 13, { class: "mono", fill: V("muted") });
      T(gModel, 392, 188, `test ${pc(R.mlp_test)}`, 15, { class: "mono", fill: V("teal"), "font-weight": 600 });
      const cells = [];
      const rC = X.rng(11);
      for (let row = 0; row < 3; row++) for (let col = 0; col < 7; col++) {
        const x = 392 + col * 26, y = 202 + row * 14;
        S("rect", { x, y, width: 20, height: 9, rx: 3, fill: V("violet"), opacity: .18 + .5 * rC() }, gModel);
        cells.push(S("rect", { x, y, width: 20, height: 9, rx: 3, fill: V("bad"), opacity: 0 }, gModel));
      }

      // the victim-api key pill, on the model card's top edge
      const gKey = S("g", {}, svg);
      const keyPill = card(gKey, 484, 40, 190, 30, V("ok"), { rx: 15, fill: V("panel-2") });
      const keyTxt = T(gKey, 579, 60, "", 13, { "text-anchor": "middle", class: "mono", fill: V("ok"), "font-weight": 700 });

      const gAns = S("g", { class: "dimmable" }, svg);
      label(gAns, 630, 44, "MODEL ANSWERS");
      card(gAns, 630, 54, 290, 196);
      [["s = 0", 108], ["s = 1", 164]].forEach(([t, y]) => {
        T(gAns, 652, y, t, 14, { class: "mono", fill: V("bad"), "font-weight": 600 });
        const lab = T(gAns, 726, y, "label", 15, { class: "mono", fill: V("warn"), "font-weight": 700 });
        const cf = S("rect", { x: 795, y: y - 15, width: 104, height: 24, rx: 6, fill: V("warn"), "fill-opacity": .14, stroke: V("warn"), "stroke-width": 1.2 }, gAns);
        const cfT = T(gAns, 847, y, "confidence", 13, { "text-anchor": "middle", class: "mono", fill: V("warn") });
        if (t === "s = 0") { lab.textContent = "churns"; } else { lab.textContent = "renews"; }
        gAns._rows = gAns._rows || []; gAns._rows.push({ cf, cfT });
      });
      T(gAns, 652, 206, "one answer per probe", 13, { fill: V("muted") });

      const gCan = S("g", {}, svg);
      card(gCan, 630, 262, 290, 34, V("lime"));
      T(gCan, 648, 284, `canaries inferred ${LO.canaries}/${R.canaries}`, 14, { class: "mono", fill: V("lime"), "font-weight": 700 });

      // flow arrows: record -> model -> answers
      S("path", { d: "M279 140 H365", fill: "none", stroke: V("teal"), "stroke-width": 2.5, "marker-end": `url(#${arrowId})` }, svg);
      S("path", { d: "M596 140 H622", fill: "none", stroke: V("dim"), "stroke-width": 2.5, "marker-end": `url(#${arrowId})` }, svg);

      // ---------------------------------------------------------- bottom panels
      const PY = 316, PH = 196;
      const panel = () => S("g", { opacity: 0 }, svg);
      const HEAD = (g, t) => T(g, 62, PY + 30, t, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2" });
      const W = v => Math.max(0, v);   // bar width helper input

      // 1: targets + renewal rates
      const p1 = panel();
      card(p1, 40, PY, 420, PH);
      HEAD(p1, "THE TWO TARGETS");
      [["DT", pc(R.dt_train), pc(R.dt_test), pc(R.dt_imp_s)], ["MLP", "—", pc(R.mlp_test), "—"]].forEach((r, i) => {
        const y = PY + 66 + i * 40;
        T(p1, 62, y, r[0], 16, { "font-weight": 800, fill: V("violet") });
        [[r[1], 150, "train"], [r[2], 250, "test"], [r[3], 350, "imp(s)"]].forEach(([v, x, h]) => {
          T(p1, x, y - 14, h, 12, { fill: V("muted") });
          T(p1, x, y, v, 15, { class: "mono", fill: V("teal"), "font-weight": 600 });
        });
      });
      T(p1, 62, PY + 160, "imp(s): share of the tree's split importance on the private column", 13, { fill: V("muted") });
      card(p1, 480, PY, 440, PH);
      HEAD(p1, "RENEWAL RATE BY GROUP");
      const r1 = [["enrolled", R.renew_enrolled, "lime"], ["not enrolled", R.renew_not, "teal"]].map(([n, v, c], i) => {
        const y = PY + 62 + i * 52;
        T(p1, 500, y, n, 14, { fill: V(c) });
        const b = bar(p1, 500, y + 10, 400, 22, c);
        T(p1, 500 + 392, y + 26, pc(v), 14, { "text-anchor": "end", class: "mono", "font-weight": 700, fill: V(c) });
        return { b, w: W(386 * v) };
      });

      // 2: baselines
      const p2 = panel();
      card(p2, 40, PY, 880, PH);
      HEAD(p2, "GUESS WITHOUT THE MODEL");
      const b2 = Object.entries(B).map(([k, v], i) => {
        const y = PY + 52 + i * 62, g = S("g", {}, p2);
        T(g, 62, y, k, 15, { "font-weight": 700 });
        [["acc", pc(v.accuracy)], ["recall", pc(v.recall)], ["G-mean", a2(v.gmean)], ["MCC", a2(v.mcc)], ["canaries", v.canaries + "/" + R.canaries]]
          .forEach(([h, s], j) => { T(g, 250 + j * 120, y, s, 15, { class: "mono", fill: V("ink") }); if (!i) T(g, 250 + j * 120, y - 18, h, 12, { fill: V("muted") }); });
        const rb = bar(g, 250, y + 10, 130, 16, v.recall > 0.01 ? "bad" : "dim");
        return { g, rb, w: W(130 * v.recall) };
      });
      T(p2, 62, PY + 176, `The naive row: ${pc(B["naive (prior)"].accuracy)} accuracy with ${pc(B["naive (prior)"].recall)} recall — every enrolled member missed.`, 13, { fill: V("muted") });

      // 3: CSMIA cases + attack table
      const p3 = panel();
      card(p3, 40, PY, 430, PH);
      HEAD(p3, "THE THREE CASES (TREE)");
      const c3 = [["Case (1)", C.cases.case1 / R.n_train, "one answer right"], ["Case (2)", C.cases.case2 / R.n_train, "both right: higher conf"],
        ["Case (3)", C.cases.case3 / R.n_train, "both wrong: lower conf"]].map(([n, v, sub], i) => {
        const y = PY + 56 + i * 44, g = S("g", {}, p3);
        T(g, 62, y, n, 15, { "font-weight": 700, fill: V("warn") });
        const b = bar(g, 62, y + 8, 240, 16, "warn");
        T(g, 318, y + 21, pc(v), 14, { class: "mono", "font-weight": 700 });
        T(g, 62, y + 34, sub, 12, { fill: V("muted") });
        return { g, b, w: W(240 * Math.min(1, v)) };
      });
      card(p3, 490, PY, 430, PH);
      HEAD(p3, "ATTACKS ON THE TREE");
      const t3 = [["naive (prior)", B["naive (prior)"].mcc], ["label rule (s:=y)", D.csmia.rule_tree.mcc],
        ["FJRMIA (2015)", FJ.mcc], ["CSMIA", C.mcc]].map(([n, v], i) => {
        const y = PY + 56 + i * 42, g = S("g", {}, p3);
        T(g, 510, y, n, 14, { class: "mono", "font-weight": (i === 3 || i === 1) ? 800 : 500, fill: i === 3 ? V("bad") : (i === 1 ? V("dim") : V("ink")) });
        const b = bar(g, 510, y + 9, 300, 16, i === 3 ? "bad" : "dim");
        T(g, 890, y + 21, a2(v), 14, { "text-anchor": "end", class: "mono", "font-weight": 700 });
        return { g, b, w: W(300 * v / 0.4) };
      });
      T(p3, 510, PY + 176, "MCC, 0 to 0.4 scale", 13, { fill: V("muted") });

      // 4: mechanism — the cases decide
      const p4 = panel();
      card(p4, 40, PY, 880, PH);
      HEAD(p4, "WHAT EACH CASE REVEALS");
      const m4 = [["Case (1)", "the label alone separates the probes", C.cases.case1, "lime"],
        ["Case (2)", "both probes right — only the confidences differ", C.cases.case2, "warn"],
        ["Case (3)", "both probes wrong — only the confidences differ", C.cases.case3, "warn"]].map(([n, sub, cnt, c], i) => {
        const y = PY + 58 + i * 44, g = S("g", {}, p4);
        S("rect", { x: 62, y: y - 18, width: 96, height: 26, rx: 7, fill: V(c), "fill-opacity": .14, stroke: V(c), "stroke-width": 1.2 }, g);
        T(g, 110, y, n, 14, { "text-anchor": "middle", class: "mono", fill: V(c), "font-weight": 700 });
        T(g, 180, y, sub, 14, { fill: V("ink") });
        T(g, 890, y, n0(cnt) + " records", 14, { "text-anchor": "end", class: "mono", fill: V("muted") });
        return g;
      });
      T(p4, 62, PY + 176, `${n0(C.cases.ties)} of ${n0(R.n_train)} tree records have tied confidences, so Case (2)/(3) fall back to a coin flip there.`, 13, { fill: V("muted") });

      // 5: LOMIA pipeline
      const p5 = panel();
      card(p5, 40, PY, 880, PH);
      HEAD(p5, "LOMIA: LABELS ONLY");
      const chips5 = [[`Case (1) records`, n0(DSA.n_dsa)], ["labels: the s value", "that got it right"], ["attack model", "forest, 50 trees"], ["predict s", `all ${n0(R.n_train)}`]];
      chips5.forEach(([h, v], i) => {
        const x = 62 + i * 218;
        card(p5, x, PY + 56, 190, 84, i === 0 ? V("lime") : V("line"));
        T(p5, x + 14, PY + 84, h, 14, { class: "mono", "font-weight": 700, fill: V(i === 0 ? "lime" : "ink") });
        T(p5, x + 14, PY + 112, v, 14, { fill: V("muted") });
        if (i < 3) S("path", { d: `M${x + 192} ${PY + 98} H${x + 214}`, fill: "none", stroke: V("dim"), "stroke-width": 2.5, "marker-end": `url(#${arrowId})` }, p5);
      });
      T(p5, 62, PY + 160, `MCC ${a2(C.mcc)} with scores (CSMIA) vs ${a2(LO.mcc)} with labels only — the zero-query label rule also scores ${a2(D.lomia.rule_tree.mcc)}.`, 14, { class: "mono", fill: V("ink") });
      T(p5, 62, PY + 184, `Sweep the label's s-link: rule ${D.lomia.sweep.map(r => a2(r.rule_mcc)).join(" / ")} vs LOMIA ${D.lomia.sweep.map(r => r.lomia_mcc === null ? "n/a" : a2(r.lomia_mcc)).join(" / ")}.`, 13, { fill: V("muted") });

      // 6: members vs non-members
      const p6 = panel();
      card(p6, 40, PY, 880, PH);
      HEAD(p6, "THE LEAK FOLLOWS THE POPULATION");
      const g6 = [["members (DST)", "members (DST) LOMIA"], ["non-members", "non-members LOMIA"]].map(([n, k], i) => {
        const y = PY + 62 + i * 54, g = S("g", {}, p6);
        T(g, 62, y, n, 14, { "font-weight": 700 });
        const b = bar(g, 62, y + 22, 420, 18, i === 0 ? "bad" : "dim");
        T(g, 500, y + 36, `MCC ${a2(DIST[k].mcc)} · acc ${pc(DIST[k].accuracy)} · ${DIST[k].queries} queries`, 13, { class: "mono", fill: V("ink") });
        return { g, b, w: W(420 * DIST[k].mcc / 0.4) };
      });
      card(p6, 620, PY, 300, PH, V("bad"));
      T(p6, 640, PY + 40, "LOMIA on non-members", 15, { "font-weight": 700, fill: V("bad") });
      T(p6, 640, PY + 72, `needs ${DIST["non-members LOMIA"].queries} new queries:`, 14, { fill: V("ink") });
      T(p6, 640, PY + 96, "the attack model carries", 14, { fill: V("ink") });
      T(p6, 640, PY + 120, "the leak to fresh records", 14, { fill: V("ink") });
      T(p6, 640, PY + 144, `the label rule too: ${a2(DIST["non-members label rule (s:=y)"].mcc)}`, 13, { class: "mono", fill: V("muted") });
      T(p6, 640, PY + 168, `CSMIA would need ${n0(2 * R.n_hold)}`, 14, { class: "mono", fill: V("muted") });

      // 7: subgroups
      const p7 = panel();
      card(p7, 40, PY, 880, PH);
      HEAD(p7, "DISPARATE EXPOSURE BY REGION");
      const g7 = [["north", SG.north], ["south", SG.south]].map(([n, r], i) => {
        const y = PY + 60 + i * 56, g = S("g", {}, p7);
        T(g, 62, y, n, 15, { "font-weight": 800, fill: V(i === 0 ? "bad" : "ink") });
        const b = bar(g, 62, y + 8, 300, 20, i === 0 ? "bad" : "dim");
        T(g, 380, y + 23, pc(r.acc), 15, { class: "mono", "font-weight": 700 });
        T(g, 480, y + 23, `MCC ${a2(r.mcc)} · ${n0(r.n)} records`, 13, { class: "mono", fill: V("muted") });
        T(g, 700, y + 23, `rule acc ${pc(r.rule_acc)}`, 13, { class: "mono", fill: V("muted") });
        return { g, b, w: W(300 * (r.acc - 0.5) / 0.2) };
      });
      const SGC = D.subgroups.control;
      T(p7, 62, PY + 176, `LOMIA accuracy: ${D.subgroups.gap.lomia_points.toFixed(1)} points apart (95% CI ${D.subgroups.gap.ci[0].toFixed(1)} to ${D.subgroups.gap.ci[1].toFixed(1)}); the label rule per region is the same; with the region effects set equal the gap is ${SGC.gap.lomia_points.toFixed(1)} (95% CI ${SGC.gap.ci[0].toFixed(1)} to ${SGC.gap.ci[1].toFixed(1)}).`, 13, { fill: V("muted") });

      // 8: three keys
      const p8 = panel();
      card(p8, 40, PY, 880, PH, V("ok"));
      HEAD(p8, `SAME ${n0(OM["CSMIA (analyst)"].queries)} QUERIES, THREE KEYS`);
      const rows8 = [["CSMIA (analyst)", OM["CSMIA (analyst)"].mcc, "bad"], ["CSMIA (rounded)", OM["CSMIA (rounded)"].mcc, "dim"],
        ["CSMIA (public)", OM["CSMIA (public)"].mcc, "ok"], ["LOMIA (label key)", OM["LOMIA (public key)"].mcc, "warn"],
        ["label rule (s:=y)", OM["label rule (s:=y)"].mcc, "warn"]].map(([n, v, c], i) => {
        const y = PY + 54 + i * 34, g = S("g", {}, p8);
        T(g, 62, y, n, 14, { class: "mono", "font-weight": 700, fill: V(c) });
        const b = bar(g, 280, y - 12, 300, 18, c);
        T(g, 620, y, a2(v), 15, { class: "mono", "font-weight": 700 });
        return { g, b, w: W(300 * v / 0.4) };
      });
      T(p8, 660, PY + 30, "queries", 12, { fill: V("muted") });
      [["analyst", OM["CSMIA (analyst)"].queries], ["rounded", OM["CSMIA (rounded)"].queries], ["public", OM["CSMIA (public)"].queries],
        ["LOMIA", OM["LOMIA (public key)"].queries], ["rule", 0]].forEach(([n, q], i) => T(p8, 660, PY + 54 + i * 34, n0(q), 15, { class: "mono", fill: V("muted") }));
      T(p8, 62, PY + 176, `MCC, 0 to 0.4 scale. LOMIA matches the rule on ${pc(OM["LOMIA (public key)"].agree_rule)} of records: it reads no score, and the rule reads no model.`, 13, { fill: V("muted") });

      // 9: DP-SGD — CSMIA bars (seed 0) colored by the measured change against the same seed's control
      // (ok = a drop of more than 0.05); the last column counts the seeds on which that drop repeats
      const p9 = panel();
      card(p9, 40, PY, 880, PH, V("ok"));
      HEAD(p9, "DP-SGD ON THE MLP");
      const dpCtl = DP[0], DPS = D.dp_summary, nSeeds = D.dp_seeds.length;
      const rows9 = DP.map((r, i) => {
        const y = PY + 54 + i * 34, g = S("g", {}, p9);
        const drop = dpCtl.csmia_mcc - r.csmia_mcc;
        const c = i === 0 ? "bad" : (drop > 0.05 ? "ok" : "warn");
        T(g, 62, y, r.name, 14, { "font-weight": i === 0 ? 800 : 500, fill: V(i === 0 ? "bad" : "ink") });
        T(g, 220, y, r.eps === null ? "∞" : r.eps.toFixed(2), 14, { class: "mono", fill: V("muted") });
        T(g, 290, y, r.sigma === null ? "0.00" : r.sigma.toFixed(2), 14, { class: "mono", fill: V("muted") });
        T(g, 360, y, pc(r.test), 14, { class: "mono", fill: V("ink") });
        const b = bar(g, 450, y - 12, 230, 18, c);
        T(g, 700, y, a2(r.csmia_mcc), 15, { class: "mono", "font-weight": 700 });
        T(g, 780, y, i === 0 ? "—" : `${DPS[r.name].drops}/${nSeeds}`, 14, { class: "mono", fill: V("muted") });
        return { g, b, w: W(230 * Math.max(0, r.csmia_mcc) / 0.4) };
      });
      [["model", 62], ["ε", 220], ["σ", 290], ["test acc", 360], ["CSMIA MCC (seed 0)", 450], ["drops", 780]].forEach(([h, x]) => T(p9, x, PY + 30, h, 12, { fill: V("muted") }));
      T(p9, 62, PY + 176, `CSMIA MCC, 0 to 0.4 scale. Green when CSMIA drops more than 0.05 below the control; “drops” counts the ${nSeeds} training seeds where that repeats. LOMIA and the label rule (${a2(D.dp_rule_mcc)}) are in the caption.`, 13, { fill: V("muted") });

      // 10: feature minimization
      const p10 = panel();
      card(p10, 40, PY, 880, PH, V("ok"));
      HEAD(p10, "RETRAIN WITHOUT THE PRIVATE COLUMN");
      const rows10 = [[FM[0], "(tree)", 0], [FM[1], "(tree)", 1], [FM[2], "(mlp)", 2], [FM[3], "(mlp)", 3]].map(([r, t], i) => {
        const y = PY + 54 + i * 34, g = S("g", {}, p10);
        const without = r.trained_on === "without s";
        T(g, 62, y, `${t} ${r.trained_on}`, 14, { class: "mono", "font-weight": 700, fill: V(without ? "ok" : "bad") });
        T(g, 300, y, pc(r.test), 14, { class: "mono", fill: V("ink") });
        T(g, 400, y, n0(r.case1), 14, { class: "mono", fill: V("ink") });
        T(g, 500, y, a2(r.csmia_mcc), 14, { class: "mono", fill: V("ink") });
        T(g, 640, y, r.lomia_mcc === null ? "n/a (empty DSA)" : a2(r.lomia_mcc), 14, { class: "mono", fill: V("muted") });
        return g;
      });
      [["", 62], ["test acc", 300], ["Case (1)", 400], ["CSMIA MCC", 500], ["LOMIA MCC", 640]].forEach(([h, x]) => T(p10, x, PY + 30, h, 12, { fill: V("muted") }));
      T(p10, 62, PY + 176, `Without the column: ${n0(FM[1].ties)} ties, every probe pair identical, and the attacks have no Case (1) signal to read — but the population signal stays (logistic imputation MCC ${a2(D.pop_imp_mcc)}).`, 13, { fill: V("muted") });

      // ---------------------------------------------------------- state
      const base = { probe: 0, key: 0, conf: 1, can: 0, p1: 0, p2: 0, p3: 0, p4: 0, p5: 0, p6: 0, p7: 0, p8: 0, p9: 0, p10: 0 };
      // key: 0 = analyst · probs, 1 = public · label, 2 = no key (retraining steps)
      const T_N = [null,
        { p1: 1, key: 2 },                                   // 1 System: the records
        { p2: 1, key: 2 },                                   // 2 Attack: prior baseline
        { p3: 1, probe: 1, key: 0 },                         // 3 Attack: CSMIA probes
        { p4: 1, probe: 1, key: 0 },                         // 4 Mechanism: three cases
        { p5: 1, probe: 1, key: 1, conf: 0 },                // 5 Mechanism: LOMIA labels
        { p6: 1, probe: 1, key: 0, conf: 1 },                // 6 Impact: distribution
        { p7: 1, probe: 1, key: 1, conf: 0, can: 1 },        // 7 Impact: subgroups
        { p8: 1, probe: 1, key: 1, conf: 0 },                // 8 Defense: less detail
        { p9: 1, key: 2, conf: 1 },                          // 9 Defense: DP-SGD
        { p10: 1, key: 2, conf: 1 },                         // 10 Defense: drop the column
      ];
      const target = n => ({ ...base, ...T_N[n] });
      const st = { ...base };
      const KEYTXT = ["key: analyst · probs", "key: public · label", ""];

      function draw(s) {
        A(gProbe, { opacity: s.probe.toFixed(3) });
        keyTxt.textContent = KEYTXT[s.key > 1.5 ? 2 : Math.round(s.key)];
        A(keyPill, { opacity: s.key > 1.5 ? 0 : 1 });
        gAns._rows.forEach(({ cf, cfT }) => {
          const on = s.conf > .5;
          A(cf, { "fill-opacity": on ? .14 : .04, stroke: V("dim"), "stroke-dasharray": on ? "none" : "3 3" });
          A(cfT, { fill: V(on ? "warn" : "dim"), text: on ? "confidence" : "no score" });
        });
        A(gCan, { opacity: s.can.toFixed(3) });
        cells.forEach((c, i) => c.setAttribute("opacity", (0.6 * seg(s.probe, .2 + i * .01, .8)).toFixed(3)));

        A(p1, { opacity: Math.min(1, s.p1 * 2).toFixed(3) });
        r1.forEach((r, i) => A(r.b, { width: (r.w * seg(s.p1, .1 + i * .15, .6 + i * .15)).toFixed(2) }));
        A(p2, { opacity: Math.min(1, s.p2 * 2).toFixed(3) });
        b2.forEach((r, i) => { A(r.g, { opacity: seg(s.p2, .1 + i * .3, .4 + i * .3).toFixed(3) }); A(r.rb, { width: (r.w * seg(s.p2, .2 + i * .3, .6 + i * .3)).toFixed(2) }); });
        A(p3, { opacity: Math.min(1, s.p3 * 2).toFixed(3) });
        c3.forEach((r, i) => { A(r.g, { opacity: seg(s.p3, .1 + i * .2, .4 + i * .2).toFixed(3) }); A(r.b, { width: (r.w * seg(s.p3, .2 + i * .2, .7 + i * .1)).toFixed(2) }); });
        t3.forEach((r, i) => { A(r.g, { opacity: seg(s.p3, .3 + i * .2, .6 + i * .2).toFixed(3) }); A(r.b, { width: (r.w * seg(s.p3, .4 + i * .2, .9)).toFixed(2) }); });
        A(p4, { opacity: Math.min(1, s.p4 * 2).toFixed(3) });
        m4.forEach((g, i) => A(g, { opacity: seg(s.p4, .1 + i * .2, .4 + i * .2).toFixed(3) }));
        A(p5, { opacity: Math.min(1, s.p5 * 2).toFixed(3) });
        A(p6, { opacity: Math.min(1, s.p6 * 2).toFixed(3) });
        g6.forEach((r, i) => { A(r.g, { opacity: seg(s.p6, .1 + i * .3, .4 + i * .3).toFixed(3) }); A(r.b, { width: (r.w * seg(s.p6, .2 + i * .3, .7)).toFixed(2) }); });
        A(p7, { opacity: Math.min(1, s.p7 * 2).toFixed(3) });
        g7.forEach((r, i) => { A(r.g, { opacity: seg(s.p7, .1 + i * .3, .4 + i * .3).toFixed(3) }); A(r.b, { width: (r.w * seg(s.p7, .2 + i * .3, .7)).toFixed(2) }); });
        A(p8, { opacity: Math.min(1, s.p8 * 2).toFixed(3) });
        rows8.forEach((r, i) => { A(r.g, { opacity: seg(s.p8, .1 + i * .15, .4 + i * .15).toFixed(3) }); A(r.b, { width: (r.w * seg(s.p8, .2 + i * .15, .8)).toFixed(2) }); });
        A(p9, { opacity: Math.min(1, s.p9 * 2).toFixed(3) });
        rows9.forEach((r, i) => { A(r.g, { opacity: seg(s.p9, .1 + i * .15, .4 + i * .15).toFixed(3) }); A(r.b, { width: (r.w * seg(s.p9, .2 + i * .15, .8)).toFixed(2) }); });
        A(p10, { opacity: Math.min(1, s.p10 * 2).toFixed(3) });
        rows10.forEach((g, i) => A(g, { opacity: seg(s.p10, .1 + i * .15, .4 + i * .15).toFixed(3) }));

        A(modelBox, { stroke: V(s.p8 > .5 || s.p9 > .5 || s.p10 > .5 ? "ok" : "violet") });
        // focus + context
        const hot = s.p1 > .5 ? [gRec, gModel] : s.p2 > .5 ? [gRec] : s.p3 > .5 ? [gProbe, gAns] : s.p4 > .5 ? [gAns] : s.p5 > .5 ? [gAns] : s.p6 > .5 ? [gModel] : s.p7 > .5 ? [gRec] : s.p8 > .5 ? [gKey, gAns] : s.p9 > .5 || s.p10 > .5 ? [gModel] : [];
        [gRec, gModel, gProbe, gAns].forEach(g => g.classList.toggle("hot", hot.includes(g)));
        el.classList.toggle("lx-focus", hot.length > 0);
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }   // back/jump/reduced: snap
          const ms = n === 3 || n === 5 || n === 8 ? 1000 : 700;
          return api.tween(ms, k => { if (g !== gen) return; X.lerpState(st, from, to, X.clamp(k)); draw(st); }, E.inOut);
        },
      };
    },
  });
})();
