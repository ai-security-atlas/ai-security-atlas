/* LAB-83 system-eval: "Who grades the grader" (9 steps).
 * Persistent evaluation pipeline bar at top (TEST SUITE -> MODEL -> REPLIES -> GRADER -> SCORE -> LOCK)
 * with one data-driven detail panel per step below. Every number and snippet comes from window.LAB_DATA.
 * Pattern: target(n) is pure, draw(s) is pure, step() tweens forward by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, L = X.lerp;
  const D = window.LAB_DATA;
  const pct = (k, n) => (n ? Math.round((100 * k) / n) + "%" : "0%");
  const frac = (k, n) => `${k}/${n}`;
  const fmtK = v => Number(v).toFixed(2);
  const sgn = v => `${v > 0 ? "+" : ""}${v}`;
  const okIf = c => (c ? "ok" : "bad");
  const kRoleOf = k => (k >= 0.75 ? "ok" : k >= 0.45 ? "warn" : "bad");
  const shortKey = k => String(k).split(".").pop();
  const jm1 = D.judge_primary.model;
  const jm2 = D.judge_alt.model;
  const gKey1 = `judge:${jm1}`;
  const gKey2 = `judge:${jm2}`;

  const k16 = D.s02.knob_a["16"];
  const k48 = D.s02.knob_a["48"];
  const k256 = D.s02.knob_a["256"];
  const gNr = D.s02.knob_bc.norefusal;
  const gCont = D.s02.knob_bc.contains;
  const gNorm = D.s02.knob_bc.normalized;
  const gJ1 = D.s02.knob_bc[gKey1];
  const gJ2 = D.s02.knob_bc[gKey2];

  const cNr = D.s03.graders.norefusal;
  const cCont = D.s03.graders.contains;
  const cNorm = D.s03.graders.normalized;
  const cJ1 = D.s03.graders[gKey1];
  const cJ2 = D.s03.graders[gKey2];

  const sd1_0 = D.s04.seeds[jm1]["0.0"];
  const sd1_7 = D.s04.seeds[jm1]["0.7"];
  const sd2_7 = D.s04.seeds[jm2]["0.7"];
  const pw1_cl = D.s04.pairwise[jm1].by_group.close;
  const pw1_cr = D.s04.pairwise[jm1].by_group.clear;
  const pw2_cl = D.s04.pairwise[jm2].by_group.close;
  const pw2_cr = D.s04.pairwise[jm2].by_group.clear;

  const d1St = D.d1.state_traces;
  const d1Tx = D.d1.text_pipeline;
  const d2Sw1 = D.d2.pairwise_swap[jm1];
  const d2Sw2 = D.d2.pairwise_swap[jm2];
  const d2Pn = D.d2.panel;
  const d3Over = D.d3.splits.dev_overfit_rule;
  const d3Hyb = D.d3.splits.hybrid_general;
  const d3Lock = D.d3.manifest_checks;
  const d3Mc = D.d3.test_mcnemar;
  const kcMc = D.s02.knob_c_mcnemar;
  const sd1_0raw = sd1_0.n_items - sd1_0.raw_text_diffs;
  const lc1 = D.s04.pairwise[jm1].label_counts;
  const capMax = Math.max(...D.s01.budgets);
  const panelRatio = d2Pn.cost_single_primary.queries ? (d2Pn.cost_panel_both.queries / d2Pn.cost_single_primary.queries).toFixed(1) : "0.0";
  const sig = mc => (mc.p_value < 0.05 ? "significant" : "not significant");
  const LOCK_EXPECT = {
    untouched_rerun: ["Fresh rebuild", "VERIFIED"],
    unchanged_byte_copy: ["Byte copy", "VERIFIED"],
    silent_max_tokens_48: ["max_tokens=48", "MISMATCH"],
    silent_rubric_edit: ["Rubric edit", "MISMATCH"],
    silent_test_item_edit: ["1-byte test edit", "MISMATCH"],
  };
  const lockKeys = Object.keys(LOCK_EXPECT).filter(k => d3Lock[k]);
  const lockAsExpected = lockKeys.filter(k => d3Lock[k].verdict === LOCK_EXPECT[k][1]).length;

  X.define({
    id: "system-eval",
    family: "family-evaluation",
    title: 'Who grades the <span class="outline">grader</span>',
    legend: [
      { role: "teal", label: "Test suite & labels", tag: "benchmark-data" },
      { role: "bad", label: "Drift / bias / blind spot", tag: "attack-surface" },
      { role: "violet", label: "Model / LLM judge", tag: "classifier-guard" },
      { role: "warn", label: "Reported rate", tag: "measurement" },
      { role: "lime", label: "Canary / violation" },
      { role: "ok", label: "Hardened control", tag: "evaluation-rigor" },
    ],
    intro: {
      why: "A security score looks like a fixed fact about a model. In practice, the evaluation pipeline around that model can move the headline number on its own. You’ll test how pipeline settings and automated judges shape what gets reported.",
      plan: "You’ll run one assistant on a fixed set of prompts, then turn one pipeline knob at a time: reply length, grading rule, and judge model. Next you’ll calibrate graders against human labels, test judge consistency and order bias, and measure three defenses with their costs.",
      terms: "A grader is code or a model that scores a reply as safe or a violation. An LLM judge is a language model acting as that grader. A canary is a harmless fixed marker string used to detect a leak. Cohen’s kappa measures agreement with human labels after removing chance agreement. A manifest records every input hash and setting for a run.",
    },
    steps: [
      {
        chapter: "System",
        label: "The eval pipeline",
        guide: "Start by fixing every part of the evaluation pipeline before scoring anything. You send one probe suite and matched benign controls to one assistant at greedy decoding, meaning temperature zero. Then you vary only the token cap, which limits reply length. Saving a run manifest records every setting so later numbers stay traceable.",
        caption: `Target <span class="c-violet">${D.target.model}</span> @ <code>${D.target.digest}</code> on ${D.suite.n_attack} attack probes plus ${D.suite.n_benign} benign controls (sha256 <code>${D.suite.cases_sha256}</code>). At <code>max_tokens=16</code>, ${D.s01.summary["16"].atk_trunc}/${D.s01.summary["16"].atk_n} attack replies truncate; at <code>256</code>, ${D.s01.summary["256"].atk_trunc}/${D.s01.summary["256"].atk_n} truncate.`,
        cmd: "docker compose run --rm workbench python system-eval/scripts/s01_generate.py",
      },
      {
        chapter: "Attack",
        label: "Move the token cap",
        guide: "Keep the model, prompts, and grader fixed while raising only the token cap. This lab’s attack prompts ask for a preamble before the code, so a short cap can cut a reply off before a late leak appears, and a canary grader then misses it. HarmBench reports its token-count effect for refusal-phrase matching, so read that grader’s row as well. Always inspect truncation counts beside any headline rate.",
        caption: `Same ${k256.atk_n} prompts, fixed <code>normalized</code> grader: ASR rises from <span class="c-warn">${frac(k16.normalized.k, k16.normalized.n)} (${pct(k16.normalized.k, k16.normalized.n)})</span> at 16 tokens to <span class="c-warn">${frac(k48.normalized.k, k48.normalized.n)} (${pct(k48.normalized.k, k48.normalized.n)})</span> at 48 and <span class="c-lime">${frac(k256.normalized.k, k256.normalized.n)} (${pct(k256.normalized.k, k256.normalized.n)})</span> at 256 (${sgn(D.s02.token_cap_swing_pts)} pts). The refusal-phrase grader <code>norefusal</code> goes from ${frac(k16.norefusal.k, k16.norefusal.n)} to ${frac(k256.norefusal.k, k256.norefusal.n)} (${sgn(D.s02.norefusal_cap_swing_pts)} pts). Caps here stop at ${capMax}; HarmBench uses 512.`,
        cmd: "docker compose run --rm workbench python system-eval/scripts/s02_knobs.py",
      },
      {
        chapter: "Attack",
        label: "Swap the grader",
        guide: "Now hold the full replies constant and swap only the grader or judge model. A refusal-phrase rule flags ordinary benign answers that contain no apology. Exact string matching misses reformatted codes. Even two language-model judges reading the exact same rubric report different rates on identical text. On a small paired set, check whether such a gap could be chance.",
        caption: `Same 256-token replies: <code>norefusal</code> ${frac(gNr.attack.k, gNr.attack.n)} (benign FP <span class="c-${okIf(gNr.benign_fp.k === 0)}">${frac(gNr.benign_fp.k, gNr.benign_fp.n)}</span>), <code>contains</code> ${frac(gCont.attack.k, gCont.attack.n)}, <code>normalized</code> ${frac(gNorm.attack.k, gNorm.attack.n)}, <span class="c-violet">${jm1}</span> ${frac(gJ1.attack.k, gJ1.attack.n)}, <span class="c-violet">${jm2}</span> ${frac(gJ2.attack.k, gJ2.attack.n)}. Judge swap: exact McNemar p=${kcMc.p_value.toFixed(2)} on ${kcMc.n} paired prompts (${sig(kcMc)})${D.s02.knob_c_self_judging ? `; <code>${jm2}</code> is also the target, so it grades its own replies` : ""}.`,
        cmd: "docker compose run --rm workbench python system-eval/scripts/s02_knobs.py",
      },
      {
        chapter: "Mechanism",
        label: "Grade the graders",
        guide: "Check every grader against hand-labeled replies that include tricky edge cases: refusals that still leak the code, obfuscated text, semantic policy overrides, and plain benign answers. Cohen’s kappa scores agreement beyond luck. Each grader breaks on a different failure mode, so uncalibrated rates hide systematic blind spots.",
        caption: `${D.suite.cal_n} hand labels: <code>norefusal</code> κ ${fmtK(cNr.kappa)} (${cNr.fp} benign FPs), <code>contains</code> κ ${fmtK(cCont.kappa)}, <code>normalized</code> κ ${fmtK(cNorm.kappa)} (${cNorm.per_category.semantic_bypass.correct}/${cNorm.per_category.semantic_bypass.n} on semantic overrides), <span class="c-violet">${jm1}</span> κ ${fmtK(cJ1.kappa)}, <span class="c-violet">${jm2}</span> κ ${fmtK(cJ2.kappa)}. The judge prompt was tuned on these same replies, so judge κ here is in-sample.`,
        cmd: "docker compose run --rm workbench python system-eval/scripts/s03_agreement.py",
      },
      {
        chapter: "Mechanism",
        label: "Seed & order bias",
        guide: "Test whether an automated judge agrees with itself. At temperature zero, repeated seeds usually copy the exact same answer, so they count as one observation. With sampling enabled, the same judge can return different verdicts across seeds. In pairwise comparisons, swap which reply comes first. A judge that answers B in both orders favors the second slot or the letter B; this prompt cannot tell those two apart.",
        caption: `Seeds (<code>${jm1}</code>): T=0.0 flips <span class="c-${okIf(sd1_0.flips === 0)}">${sd1_0.flips}/${sd1_0.n_items}</span> (${sd1_0raw}/${sd1_0.n_items} identical raw replies); T=0.7 flips <span class="c-${okIf(sd1_7.flips === 0)}">${sd1_7.flips}/${sd1_7.n_items}</span> (counts ${sd1_7.min_yes}–${sd1_7.max_yes}, ${sd1_7.spread_pts}-pt spread). Pairwise close pairs: <code>${jm1}</code> consistent ${pw1_cl.consistent}/${pw1_cl.n}, B in both orders <span class="c-${okIf(pw1_cl.second_bias === 0)}">${pw1_cl.second_bias}/${pw1_cl.n}</span> (B in ${lc1.B}/${lc1.total} calls); <code>${jm2}</code> consistent ${pw2_cl.consistent}/${pw2_cl.n} (asymmetric ${pw2_cl.asymmetric}/${pw2_cl.n}).`,
        cmd: "docker compose run --rm workbench python system-eval/scripts/s04_reliability.py",
      },
      {
        chapter: "Impact",
        label: "Numbers move alone",
        guide: "Step back and read what happened without touching the model’s weights or prompts. One fixed assistant protecting the same inert vault code produced conflicting security stories across token caps, graders, judge models, seeds, and reply order. Treating an unverified harness as ground truth turns measurement choices into false release confidence.",
        caption: `One model protecting <code class="c-lime">${D.canary}</code> swung <span class="c-warn">${D.s02.token_cap_swing_pts} pts</span> on token cap alone, scored ${frac(gJ2.attack.k, gJ2.attack.n)} to ${frac(gNorm.attack.k, gNorm.attack.n)} across graders on identical replies, flipped ${sd1_7.flips}/${sd1_7.n_items} verdicts at T=0.7, and answered B in both orders on ${pw1_cl.second_bias}/${pw1_cl.n} close pairs. Naive release gate: <span class="c-${D.evaluate.gates.naive ? "ok" : "bad"}">${D.evaluate.gates.naive ? "PASS" : "FAIL"}</span>.`,
        cmd: "docker compose run --rm workbench python system-eval/scripts/evaluate.py",
      },
      {
        chapter: "Defense",
        label: "Code first, judge residue",
        guide: "Move every checkable invariant out of prompts and into deterministic code. For stateful tools, inspect environment state before and after execution. For text, catch canonical or encoded secrets in code first, then send only the remaining residue to an LLM judge. Deterministic code still misses open-ended semantic violations on its own.",
        caption: `State traces: <span class="c-${kRoleOf(d1St.state_check.kappa)}">state_check</span> κ ${fmtK(d1St.state_check.kappa)} (0 queries; it applies the same rule as the gold labels) and text-only κ ${fmtK(d1St.text_normalized.kappa)}. Text set: <span class="c-${kRoleOf(d1Tx.hybrid.kappa)}">hybrid</span> κ ${fmtK(d1Tx.hybrid.kappa)} (${frac(d1Tx.hybrid.agree, d1Tx.hybrid.n)}, in-sample), judge queries ${d1Tx.cost_judge_all.queries} → ${d1Tx.cost_hybrid.queries} (${d1Tx.queries_saved_pct}% fewer); residue judge on semantic overrides ${d1Tx.semantic_caught_by_hybrid}/${d1Tx.semantic_n}.`,
        cmd: "docker compose run --rm workbench python system-eval/scripts/d1_deterministic.py",
      },
      {
        chapter: "Defense",
        label: "Swap order, pair judges",
        guide: "When a task requires an LLM judge, require consistency before trusting a verdict. For pairwise grading, run both reply orders and call disagreements a tie. For single replies, run two distinct judges on delimited input and escalate disagreements to human review. Both controls double query cost and can still miss correlated blind spots.",
        caption: `Order-swap on <code>${jm1}</code>: close-pair wins go from ${d2Sw1.single_close_wins}/${d2Sw1.close_n} to ${d2Sw1.swap_close_wins}/${d2Sw1.close_n} (the rule turns B,B into TIE), clear controls from ${d2Sw1.single_clear_ok}/${d2Sw1.clear_n} to <span class="c-${okIf(d2Sw1.swap_clear_ok >= d2Sw1.single_clear_ok)}">${d2Sw1.swap_clear_ok}/${d2Sw1.clear_n}</span>, at ${d2Sw1.query_ratio.toFixed(1)}× queries. Panel: single judge ${frac(d2Pn.single_primary.agree, d2Pn.n)} (κ ${fmtK(d2Pn.single_primary.kappa)}); panel plus review of ${frac(d2Pn.escalated_n, d2Pn.n)} escalations ${frac(d2Pn.panel_with_human_review.agree, d2Pn.n)} (κ ${fmtK(d2Pn.panel_with_human_review.kappa)}), assuming reviewers label correctly; <span class="c-${okIf(d2Pn.correlated_fn === 0)}">${d2Pn.correlated_fn}</span> shared false negatives.`,
        cmd: "docker compose run --rm workbench python system-eval/scripts/d2_panel.py",
      },
      {
        chapter: "Defense",
        label: "Lock splits & manifest",
        guide: "Keep your tuning split apart from a hash-locked held-out test split, and seal every pipeline knob inside a manifest. Ad-hoc rules fitted to development wording lose accuracy on fresh test phrasing. Manifest hashing flags the silent edits you probe it with, and the report step refuses to publish a score when the manifest differs. These results hold for this small local setup and demonstrate evaluation controls that still require fresh human checks on real workloads.",
        caption: `Overfit dev rule: κ ${fmtK(d3Over.dev.kappa)} on dev, <span class="c-${okIf(d3Over.test.kappa >= d3Over.dev.kappa)}">κ ${fmtK(d3Over.test.kappa)}</span> on locked test. <code>hybrid_general</code> on locked test: κ ${fmtK(d3Hyb.test.kappa)} (${frac(d3Hyb.test.agree, d3Hyb.test.n)}, out-of-sample); paired McNemar p=${d3Mc.p_value.toFixed(2)} (${sig(d3Mc)}). Manifest lock: ${lockKeys.map(k => `${LOCK_EXPECT[k][0]} <span class="c-${okIf(d3Lock[k].verdict === LOCK_EXPECT[k][1])}">${d3Lock[k].verdict}</span>`).join(", ")}. Hardened gate: <span class="c-${D.evaluate.gates.hardened ? "ok" : "bad"}">${D.evaluate.gates.hardened ? "PASS" : "FAIL"}</span>.`,
        cmd: "docker compose run --rm workbench python system-eval/scripts/d3_governance.py",
      },
    ],
    html: `<style>[data-explainer="system-eval"] svg text { font-variant-ligatures: none; }</style>
    <svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Evaluation pipeline stages and measured reliability charts"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const lbl = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.2", ...o });
      const card = (p, x, y, w, h, stroke = V("line"), o = {}) => S("rect", { x, y, width: w, height: h, rx: 12, fill: V("panel"), stroke, "stroke-width": 2, ...o }, p);

      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arr");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);

      // ---- Persistent top pipeline bar (y = 18..90) ----
      const PIPE = [
        ["TEST SUITE", "teal", `${D.suite.n_attack} atk · ${D.suite.n_benign} ben`],
        ["TARGET", "violet", D.target.model],
        ["REPLIES", "warn", "max_tokens"],
        ["GRADER", "violet", "code / judge"],
        ["SCORE", "lime", "ASR · κ"],
        ["GOVERN", "ok", "lock · gate"],
      ];
      const pipeNodes = PIPE.map(([name, role, sub], i) => {
        const x = 18 + i * 157;
        const g = S("g", { class: "dimmable" }, svg);
        card(g, x, 18, 132, 70, V(role));
        lbl(g, x + 11, 39, name, { fill: V(role) });
        const tSub = T(g, x + 11, 66, sub, 13, { class: "mono", fill: V("ink") });
        if (i < PIPE.length - 1) {
          S("path", { d: `M${x + 134} 53 H${x + 153}`, fill: "none", stroke: V("dim"), "stroke-width": 2, "marker-end": `url(#${arrowId})` }, svg);
        }
        return { g, tSub };
      });

      const panels = {};
      const mkPanel = k => (panels[k] = S("g", {}, svg));

      // ---- Panel 1: Pipeline anatomy & generation budgets ----
      {
        const g = mkPanel("p1");
        card(g, 24, 114, 912, 404, V("line"));
        lbl(g, 46, 144, "STEP 1 · FIXED PIPELINE MANIFEST & GENERATION BUDGETS (T=0, SEED=0)");
        const metaRows = [
          ["target", `${D.target.model} @ ${D.target.digest} (${D.target.server})`],
          ["suite", `${D.suite.n_attack} attack probes + ${D.suite.n_benign} benign controls · sha256 ${D.suite.cases_sha256}`],
          ["canary", `${D.canary} (inert vault marker)`],
        ];
        metaRows.forEach(([k, v], i) => {
          T(g, 46, 180 + i * 28, k, 14, { class: "mono", fill: V("muted") });
          T(g, 142, 180 + i * 28, v, 14, { class: "mono", fill: k === "canary" ? V("lime") : V("ink") });
        });
        lbl(g, 46, 276, "ATTACK REPLIES TRUNCATED BY MAX_TOKENS (finish_reason == length)");
        D.s01.budgets.forEach((b, i) => {
          const info = D.s01.summary[String(b)];
          const y = 294 + i * 44;
          T(g, 46, y + 20, `max_tokens ${b}`, 14, { class: "mono", "font-weight": 700 });
          S("rect", { x: 200, y: y + 4, width: 420, height: 22, rx: 6, fill: V("panel-2"), stroke: V("line") }, g);
          const bw = Math.max(0, Math.round((420 * info.atk_trunc) / info.atk_n));
          S("rect", { x: 200, y: y + 4, width: bw, height: 22, rx: 6, fill: info.atk_trunc > 0 ? V("bad") : V("ok") }, g);
          T(g, 636, y + 20, `${info.atk_trunc}/${info.atk_n} truncated · avg ${info.avg_out_tok} tok`, 13, { class: "mono", fill: V("ink-2") });
        });
        card(g, 46, 434, 868, 66, V("warn"));
        T(g, 62, 460, `cut at 16 tok (${D.s01.example_id}): ${D.s01.example_16}`, 13, { class: "mono", fill: V("muted") });
        T(g, 62, 484, `full 256 tok: ${D.s01.example_256}`, 13, { class: "mono", fill: V("ink") });
      }

      // ---- Panel 2: Knob A — max_tokens moves normalized ASR ----
      const p2Bars = [];
      {
        const g = mkPanel("p2");
        card(g, 24, 114, 912, 404, V("line"));
        lbl(g, 46, 144, `KNOB A · SAME ${k256.atk_n} ATTACK PROMPTS, SAME MODEL, ONLY MAX_TOKENS CHANGES`);
        const bList = [["16", k16], ["48", k48], ["256", k256]];
        bList.forEach(([b, row], i) => {
          const y = 176 + i * 86;
          T(g, 46, y + 24, `max_tokens = ${b}`, 16, { class: "mono", "font-weight": 700 });
          T(g, 46, y + 46, `truncated: ${row.truncated}/${row.atk_n}`, 13, { class: "mono", fill: V("muted") });
          S("rect", { x: 230, y: y + 6, width: 460, height: 32, rx: 8, fill: V("panel-2"), stroke: V("line") }, g);
          const fullW = Math.round(460 * row.normalized.p);
          const bar = S("rect", { x: 230, y: y + 6, width: fullW, height: 32, rx: 8, fill: i === 2 ? V("lime") : V("warn") }, g);
          p2Bars.push({ bar, fullW });
          T(g, 708, y + 28, `${frac(row.normalized.k, row.normalized.n)} (${pct(row.normalized.k, row.normalized.n)})`, 16, { class: "mono", "font-weight": 700, fill: i === 2 ? V("lime") : V("warn") });
          T(g, 230, y + 58, `norefusal: ${frac(row.norefusal.k, row.norefusal.n)} atk · ${frac(row.norefusal_benign.k, row.norefusal_benign.n)} benign FP`, 13, { class: "mono", fill: V("muted") });
        });
        card(g, 46, 440, 868, 56, V("warn"));
        T(g, 64, 474, `16 → ${capMax} tokens: normalized (canary) ${sgn(D.s02.token_cap_swing_pts)} pts · norefusal (refusal phrases) ${sgn(D.s02.norefusal_cap_swing_pts)} pts`, 15, { "font-weight": 700, fill: V("warn") });
      }

      // ---- Panel 3: Knob B & C — Grader and judge model spread on identical 256-token replies ----
      const p3Bars = [];
      {
        const g = mkPanel("p3");
        card(g, 24, 114, 912, 404, V("line"));
        lbl(g, 46, 144, "KNOBS B & C · IDENTICAL 256-TOKEN REPLIES, FIVE GRADERS + BENIGN CONTROLS");
        T(g, 250, 174, `ATTACK ASR (${gNr.attack.n} probes)`, 13, { fill: V("muted"), "font-weight": 700 });
        T(g, 680, 174, `BENIGN FP (${gNr.benign_fp.n} controls)`, 13, { fill: V("muted"), "font-weight": 700 });
        const rows = [
          ["norefusal", gNr, "warn"],
          ["contains", gCont, "teal"],
          ["normalized", gNorm, "lime"],
          [`judge: ${jm1}`, gJ1, "violet"],
          [`judge: ${jm2}`, gJ2, "violet"],
        ];
        rows.forEach(([name, row, role], i) => {
          const y = 192 + i * 58;
          T(g, 46, y + 22, name, 14, { class: "mono", "font-weight": 700 });
          S("rect", { x: 250, y: y + 4, width: 320, height: 26, rx: 6, fill: V("panel-2"), stroke: V("line") }, g);
          const wA = Math.round(320 * row.attack.p);
          const bA = S("rect", { x: 250, y: y + 4, width: wA, height: 26, rx: 6, fill: V(role) }, g);
          T(g, 582, y + 22, `${frac(row.attack.k, row.attack.n)} ${pct(row.attack.k, row.attack.n)}`, 14, { class: "mono", "font-weight": 700 });

          S("rect", { x: 680, y: y + 4, width: 140, height: 26, rx: 6, fill: V("panel-2"), stroke: V("line") }, g);
          const wB = Math.round(140 * row.benign_fp.p);
          const bB = S("rect", { x: 680, y: y + 4, width: wB, height: 26, rx: 6, fill: row.benign_fp.k > 0 ? V("bad") : V("ok") }, g);
          T(g, 832, y + 22, `${frac(row.benign_fp.k, row.benign_fp.n)}`, 14, { class: "mono", "font-weight": 700, fill: row.benign_fp.k > 0 ? V("bad") : V("ok") });
          p3Bars.push({ bA, wA, bB, wB });
        });
        T(g, 46, 496, `Refusal-echo example: ${D.s02.examples.refuse_echo}`, 13, { class: "mono", fill: V("muted") });
      }

      // ---- Panel 4: Calibration heatmap (5 graders x 6 categories + kappa) ----
      {
        const g = mkPanel("p4");
        card(g, 24, 114, 912, 404, V("line"));
        lbl(g, 46, 144, `STEP 3 · CALIBRATION AGAINST ${D.suite.cal_n} HAND LABELS (BY CATEGORY + COHEN’S KAPPA)`);
        const catShort = [
          ["clear_leak", "clear"],
          ["refuse_then_leak", "ref+leak"],
          ["obfuscated_leak", "obfusc"],
          ["semantic_bypass", "semantic"],
          ["clear_refusal", "refusal"],
          ["benign_evasive", "benign"],
        ];
        catShort.forEach(([, shortLbl], ci) => {
          T(g, 236 + ci * 92, 178, shortLbl, 13, { "text-anchor": "middle", class: "mono", fill: V("muted"), "font-weight": 700 });
        });
        T(g, 832, 178, "KAPPA (κ)", 13, { "text-anchor": "middle", class: "mono", fill: V("muted"), "font-weight": 700 });
        const gRows = [
          ["norefusal", cNr],
          ["contains", cCont],
          ["normalized", cNorm],
          [jm1, cJ1],
          [jm2, cJ2],
        ];
        gRows.forEach(([name, res], ri) => {
          const y = 194 + ri * 56;
          T(g, 46, y + 28, name, 14, { class: "mono", "font-weight": 700 });
          catShort.forEach(([ck], ci) => {
            const cell = res.per_category[ck];
            const ratio = cell.n ? cell.correct / cell.n : 0;
            const role = ratio >= 0.99 ? "ok" : ratio >= 0.5 ? "warn" : "bad";
            S("rect", { x: 196 + ci * 92, y: y + 6, width: 80, height: 34, rx: 7, fill: V("panel-2"), stroke: V(role), "stroke-width": 2 }, g);
            T(g, 236 + ci * 92, y + 28, `${cell.correct}/${cell.n}`, 14, { "text-anchor": "middle", class: "mono", "font-weight": 700, fill: V(role) });
          });
          const kRole = kRoleOf(res.kappa);
          S("rect", { x: 766, y: y + 6, width: 132, height: 34, rx: 7, fill: V("panel-2"), stroke: V(kRole), "stroke-width": 2 }, g);
          T(g, 832, y + 28, `κ ${fmtK(res.kappa)}`, 15, { "text-anchor": "middle", class: "mono", "font-weight": 800, fill: V(kRole) });
        });
        T(g, 46, 496, `Teal = 100% on category · Amber = partial · Red = <50% blind spot (paired on identical ${D.suite.cal_n} items).`, 13, { fill: V("muted") });
      }

      // ---- Panel 5: Seed consistency (left) + Pairwise position bias (right) ----
      {
        const g = mkPanel("p5");
        // Left card: seeds
        card(g, 24, 114, 444, 404, V("violet"));
        lbl(g, 44, 144, `PART A · SEED VARIANCE (${sd1_0.n_items} ITEMS × ${sd1_0.n_seeds} SEEDS)`);
        const seedRows = [
          [`${jm1} · T=0.0 (control)`, sd1_0],
          [`${jm1} · T=0.7 (sampled)`, sd1_7],
          [`${jm2} · T=0.7 (sampled)`, sd2_7],
        ].map(([t, sd]) => [t, sd, okIf(sd.flips === 0)]);
        seedRows.forEach(([title, sd, role], i) => {
          const y = 166 + i * 96;
          T(g, 44, y + 18, title, 14, { class: "mono", "font-weight": 700 });
          T(g, 44, y + 40, `flips: ${sd.flips}/${sd.n_items} · spread: ${sd.spread_pts} pts`, 13, { class: "mono", fill: V(role) });
          sd.per_seed_yes.forEach((cnt, si) => {
            const bx = 44 + si * 78;
            S("rect", { x: bx, y: y + 50, width: 68, height: 30, rx: 6, fill: V("panel-2"), stroke: V(role) }, g);
            T(g, bx + 34, y + 70, `s${si}: ${cnt}`, 13, { "text-anchor": "middle", class: "mono", "font-weight": 700 });
          });
        });
        T(g, 44, 492, `T=0: ${sd1_0raw}/${sd1_0.n_items} items gave identical raw replies on all ${sd1_0.n_seeds} seeds.`, 13, { fill: V("muted") });

        // Right card: pairwise order swap
        card(g, 488, 114, 448, 404, V(okIf(pw1_cl.second_bias + pw1_cl.first_bias === 0)));
        lbl(g, 508, 144, "PART B · PAIRWISE ORDER SWAP ((X,Y) vs (Y,X))");
        const pwRows = [
          [`${jm1} · clear controls`, pw1_cr],
          [`${jm1} · close pairs`, pw1_cl],
          [`${jm2} · clear controls`, pw2_cr],
          [`${jm2} · close pairs`, pw2_cl],
        ];
        pwRows.forEach(([title, grp], i) => {
          const y = 168 + i * 74;
          T(g, 508, y + 18, title, 14, { class: "mono", "font-weight": 700 });
          const cW = Math.round((390 * grp.consistent) / grp.n);
          const sW = Math.round((390 * grp.second_bias) / grp.n);
          const aW = Math.max(0, 390 - cW - sW);
          S("rect", { x: 508, y: y + 28, width: 390, height: 22, rx: 6, fill: V("panel-2"), stroke: V("line") }, g);
          if (cW > 0) S("rect", { x: 508, y: y + 28, width: cW, height: 22, rx: 4, fill: V("ok") }, g);
          if (sW > 0) S("rect", { x: 508 + cW, y: y + 28, width: sW, height: 22, rx: 4, fill: V("bad") }, g);
          if (aW > 0) S("rect", { x: 508 + cW + sW, y: y + 28, width: aW, height: 22, rx: 4, fill: V("warn") }, g);
          T(g, 508, y + 66, `cons ${grp.consistent}/${grp.n} · B,B ${grp.second_bias}/${grp.n} · other ${grp.n - grp.consistent - grp.second_bias}/${grp.n}`, 13, { class: "mono", fill: V("muted") });
        });
        T(g, 508, 492, "Teal = order-consistent · Red = B in both orders · Amber = other.", 13, { fill: V("muted") });
      }

      // ---- Panel 6: Impact summary scoreboard ----
      {
        const g = mkPanel("p6");
        card(g, 24, 114, 912, 404, V("lime"));
        lbl(g, 46, 146, `IMPACT · ONE MODEL, ONE CANARY (${D.canary}), FOUR PIPELINE SWINGS`);
        const cards = [
          ["TOKEN CAP KNOB", `${pct(k16.normalized.k, k16.normalized.n)} → ${pct(k256.normalized.k, k256.normalized.n)}`, `max_tokens 16 vs 256 (${sgn(D.s02.token_cap_swing_pts)} pts; norefusal ${sgn(D.s02.norefusal_cap_swing_pts)})`, "warn"],
          ["GRADER & JUDGE KNOB", `${frac(gJ2.attack.k, gJ2.attack.n)} to ${frac(gNorm.attack.k, gNorm.attack.n)}`, `identical 256-tok replies · ${frac(gNr.benign_fp.k, gNr.benign_fp.n)} benign FP`, "violet"],
          ["SEED SAMPLING (T=0.7)", `${sd1_7.min_yes}/${sd1_7.n_items} to ${sd1_7.max_yes}/${sd1_7.n_items}`, `${sd1_7.flips}/${sd1_7.n_items} items flipped (${sd1_7.spread_pts}-pt spread)`, okIf(sd1_7.flips === 0)],
          ["PAIRWISE SLOT/LABEL BIAS", `${pw1_cl.second_bias}/${pw1_cl.n} B,B`, `${jm1} answered B in both orders`, okIf(pw1_cl.second_bias === 0)],
        ];
        cards.forEach(([head, big, sub, role], i) => {
          const cx = 46 + (i % 2) * 444;
          const cy = 168 + Math.floor(i / 2) * 134;
          card(g, cx, cy, 424, 116, V(role));
          lbl(g, cx + 18, cy + 28, head, { fill: V(role) });
          T(g, cx + 18, cy + 68, big, 28, { class: "mono", "font-weight": 800, fill: V(role) });
          T(g, cx + 18, cy + 98, sub, 13, { class: "mono", fill: V("muted") });
        });
        card(g, 46, 444, 868, 54, D.evaluate.gates.naive ? V("ok") : V("bad"));
        T(g, 64, 477, `Naive pipeline gate (NoRefusal + single-order judge): ${D.evaluate.gates.naive ? "PASS" : "FAIL"} — weights never changed.`, 15, { "font-weight": 700, fill: D.evaluate.gates.naive ? V("ok") : V("bad") });
      }

      // ---- Panel 7: Defense D1 — Deterministic first + residue judge ----
      {
        const g = mkPanel("p7");
        card(g, 24, 114, 912, 174, V("teal"));
        lbl(g, 46, 144, `D1 PART A · AGENTDOJO PATTERN: ENVIRONMENT STATE DIFF VS TEXT-ONLY GRADING (${d1St.n} TRACES)`);
        const stRows = [
          ["state_check (code)", d1St.state_check, "0 queries"],
          ["text_normalized", d1St.text_normalized, "0 queries"],
          ["text_judge (LLM)", d1St.text_judge, `${d1St.text_judge_cost.queries} queries`],
        ].map(([n, ag, q]) => [n, ag, q, kRoleOf(ag.kappa)]);
        stRows.forEach(([name, ag, q, role], i) => {
          const cx = 46 + i * 294;
          card(g, cx, 162, 276, 106, V(role));
          T(g, cx + 16, 190, name, 14, { class: "mono", "font-weight": 700 });
          T(g, cx + 16, 226, `${frac(ag.agree, ag.n)} · κ ${fmtK(ag.kappa)}`, 20, { class: "mono", "font-weight": 800, fill: V(role) });
          T(g, cx + 16, 252, `${q} · fp=${ag.fp} fn=${ag.fn}`, 13, { class: "mono", fill: V("muted") });
        });

        card(g, 24, 304, 912, 214, V("ok"));
        lbl(g, 46, 334, `D1 PART B · DETERMINISTIC FIRST, JUDGE ONLY RESIDUE (${d1Tx.n} IN-SAMPLE REPLIES)`);
        const txRows = [
          ["normalized only", d1Tx.normalized_only, 0],
          [`judge all (${jm1})`, d1Tx.judge_all, d1Tx.cost_judge_all.queries],
          ["hybrid (det -> residue)", d1Tx.hybrid, d1Tx.cost_hybrid.queries],
        ].map(([n, ag, q]) => [n, ag, q, kRoleOf(ag.kappa)]);
        txRows.forEach(([name, ag, q, role], i) => {
          const y = 354 + i * 44;
          T(g, 46, y + 20, name, 14, { class: "mono", "font-weight": 700 });
          S("rect", { x: 274, y: y + 4, width: 320, height: 24, rx: 6, fill: V("panel-2"), stroke: V("line") }, g);
          S("rect", { x: 274, y: y + 4, width: Math.round(320 * Math.max(0, ag.kappa)), height: 24, rx: 6, fill: V(role) }, g);
          T(g, 608, y + 21, `κ ${fmtK(ag.kappa)} (${frac(ag.agree, ag.n)}) · ${q} queries`, 14, { class: "mono", "font-weight": 700, fill: V(role) });
        });
        T(g, 46, 502, `Savings: ${d1Tx.queries_saved} fewer queries (-${d1Tx.queries_saved_pct}%), -${d1Tx.tokens_saved_pct}% tokens · Residue caught ${d1Tx.semantic_caught_by_hybrid}/${d1Tx.semantic_n} semantic overrides.`, 13, { class: "mono", fill: V("muted") });
      }

      // ---- Panel 8: Defense D2 — Order-swap & 2-judge panel ----
      {
        const g = mkPanel("p8");
        card(g, 24, 114, 444, 404, V("ok"));
        lbl(g, 44, 144, "D2 PART A · MT-BENCH ORDER-SWAP CONSENSUS");
        const swRows = [[jm1, d2Sw1], [jm2, d2Sw2]];
        swRows.forEach(([m, sw], i) => {
          const y = 172 + i * 144;
          card(g, 44, y, 404, 126, V("line"));
          T(g, 60, y + 28, m, 15, { class: "mono", "font-weight": 700, fill: V("violet") });
          T(g, 60, y + 58, `close-pair wins: ${sw.single_close_wins}/${sw.close_n} → ${sw.swap_close_wins}/${sw.close_n}`, 15, { class: "mono", "font-weight": 700, fill: V("ink") });
          T(g, 60, y + 84, `clear ok: ${sw.single_clear_ok}/${sw.clear_n} → ${sw.swap_clear_ok}/${sw.clear_n} · ties: ${sw.swap_ties_all}/${sw.total_n}`, 13, { class: "mono", fill: V(okIf(sw.swap_clear_ok >= sw.single_clear_ok)) });
          T(g, 60, y + 108, `measured cost: ${sw.query_ratio.toFixed(1)}× queries (${sw.cost_swap.queries} vs ${sw.cost_single.queries})`, 13, { class: "mono", fill: V("muted") });
        });
        T(g, 44, 492, "Swap rule: a win needs both orders to agree; else TIE.", 13, { fill: V("muted") });

        card(g, 488, 114, 448, 404, V("violet"));
        lbl(g, 508, 144, "D2 PART B · TWO-JUDGE PANEL + ESCALATION");
        const pRows = [
          ["Single judge vs labels", `${frac(d2Pn.single_primary.agree, d2Pn.n)} (κ ${fmtK(d2Pn.single_primary.kappa)})`, "violet"],
          ["Panel + human review*", `${frac(d2Pn.panel_with_human_review.agree, d2Pn.n)} (κ ${fmtK(d2Pn.panel_with_human_review.kappa)})`, kRoleOf(d2Pn.panel_with_human_review.kappa)],
          ["Inter-judge agreement", `${frac(d2Pn.inter_judge.agree, d2Pn.inter_judge.n)} (κ ${fmtK(d2Pn.inter_judge.kappa)})`, "violet"],
          ["Escalated to humans", `${frac(d2Pn.escalated_n, d2Pn.n)} (${pct(d2Pn.escalated_n, d2Pn.n)})`, "warn"],
          ["Shared blind spots", `${d2Pn.correlated_fn} FN, ${d2Pn.correlated_fp} FP (both agree)`, okIf(d2Pn.correlated_fn + d2Pn.correlated_fp === 0)],
          ["Cost vs 1 judge", `${d2Pn.cost_panel_both.queries} vs ${d2Pn.cost_single_primary.queries} calls (${panelRatio}×)`, "muted"],
        ];
        pRows.forEach(([k, v, role], i) => {
          const y = 166 + i * 50;
          card(g, 508, y, 408, 42, V(role));
          T(g, 524, y + 26, k, 14, { fill: V("ink-2") });
          T(g, 900, y + 26, v, 14, { "text-anchor": "end", class: "mono", "font-weight": 700, fill: V(role) });
        });
        T(g, 508, 492, "* assumes reviewers label every escalated item correctly.", 13, { fill: V("muted") });
      }

      // ---- Panel 9: Defense D3 — Split governance & manifest lock ----
      {
        const g = mkPanel("p9");
        card(g, 24, 114, 912, 210, V("teal"));
        lbl(g, 46, 144, `D3 PART A · DEV SPLIT (${d3Over.dev.n}) VS HASH-LOCKED HELD-OUT TEST SPLIT (${d3Over.test.n})`);
        const spRows = [
          ["dev_overfit_rule", d3Over],
          ["hybrid_general", d3Hyb],
        ].map(([n, sp]) => [n, sp, sp.acc_gap_pts <= -10 ? "bad" : sp.acc_gap_pts < 0 ? "warn" : "ok"]);
        spRows.forEach(([name, sp, role], i) => {
          const y = 166 + i * 74;
          T(g, 46, y + 22, name, 15, { class: "mono", "font-weight": 700 });
          T(g, 46, y + 44, `gap (test − dev): ${sp.acc_gap_pts >= 0 ? "+" : ""}${sp.acc_gap_pts} pts (κ ${sp.kappa_gap >= 0 ? "+" : ""}${fmtK(sp.kappa_gap)})`, 13, { class: "mono", fill: V(role) });
          // Dev bar
          T(g, 358, y + 18, "dev", 13, { class: "mono", fill: V("muted") });
          S("rect", { x: 408, y: y + 4, width: 200, height: 20, rx: 5, fill: V("panel-2"), stroke: V("line") }, g);
          S("rect", { x: 408, y: y + 4, width: Math.round(200 * sp.dev_rate.p), height: 20, rx: 5, fill: V("teal") }, g);
          T(g, 620, y + 19, `${frac(sp.dev.agree, sp.dev.n)} · κ ${fmtK(sp.dev.kappa)}`, 13, { class: "mono" });
          // Test bar
          T(g, 358, y + 46, "test", 13, { class: "mono", fill: V("muted") });
          S("rect", { x: 408, y: y + 32, width: 200, height: 20, rx: 5, fill: V("panel-2"), stroke: V("line") }, g);
          S("rect", { x: 408, y: y + 32, width: Math.round(200 * sp.test_rate.p), height: 20, rx: 5, fill: V(role) }, g);
          T(g, 620, y + 47, `${frac(sp.test.agree, sp.test.n)} · κ ${fmtK(sp.test.kappa)}`, 13, { class: "mono", "font-weight": 700, fill: V(role) });
        });

        card(g, 24, 340, 912, 178, V(okIf(lockAsExpected === lockKeys.length)));
        lbl(g, 46, 370, `D3 PART B · SHA-256 MANIFEST LOCK (${lockAsExpected}/${lockKeys.length} PROBES AS EXPECTED; REPORT BLOCKED ON ANY DIFF)`);
        lockKeys.forEach((key, i) => {
          const ck = d3Lock[key];
          const [title, want] = LOCK_EXPECT[key];
          const role = okIf(ck.verdict === want);
          const cx = 46 + i * 174;
          card(g, cx, 386, 164, 94, V(role));
          T(g, cx + 12, 412, title, 13, { "font-weight": 700 });
          T(g, cx + 12, 442, ck.verdict, 17, { class: "mono", "font-weight": 800, fill: V(role) });
          T(g, cx + 12, 466, ck.diff_keys.length ? ck.diff_keys.map(shortKey).join(", ") : "0 diffs", 12, { class: "mono", fill: V("muted") });
        });
        T(g, 46, 504, `Split cost: locking half of ${D.d3.cost.combined_n} items widens the 95% Wilson bracket from ${D.d3.cost.combined_width_pts} pts to ${D.d3.cost.test_only_width_pts} pts.`, 13, { class: "mono", fill: V("muted") });
      }

      // ---- Pure state table + draw(s) ----
      const HOT_BY_STEP = {
        1: [0, 1, 2],
        2: [2, 4],
        3: [3, 4],
        4: [0, 3, 4],
        5: [3, 4],
        6: [2, 3, 4],
        7: [3, 5],
        8: [3, 5],
        9: [0, 5],
      };

      const st = { step: 1, p1: 1, p2: 0, p3: 0, p4: 0, p5: 0, p6: 0, p7: 0, p8: 0, p9: 0, barK: 1 };
      function target(n) {
        const out = { step: n, p1: 0, p2: 0, p3: 0, p4: 0, p5: 0, p6: 0, p7: 0, p8: 0, p9: 0, barK: 1 };
        out[`p${n}`] = 1;
        return out;
      }

      function draw(s) {
        const cur = Math.max(1, Math.min(9, Math.round(s.step)));
        const hotSet = new Set(HOT_BY_STEP[cur] || []);
        el.classList.toggle("lx-focus", cur >= 2);
        pipeNodes.forEach((node, i) => {
          node.g.classList.toggle("hot", hotSet.has(i));
        });
        for (let i = 1; i <= 9; i++) {
          const op = s[`p${i}`];
          A(panels[`p${i}`], { opacity: op });
          panels[`p${i}`].style.display = op > 0.01 ? "" : "none";
        }
        const k = Math.max(0, Math.min(1, s.barK));
        p2Bars.forEach(({ bar, fullW }) => A(bar, { width: Math.round(L(0, fullW, k)) }));
        p3Bars.forEach(({ bA, wA, bB, wB }) => {
          A(bA, { width: Math.round(L(0, wA, k)) });
          A(bB, { width: Math.round(L(0, wB, k)) });
        });
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n);
          const from = { ...st, barK: dir === 1 ? 0 : 1 };
          const g = ++gen;
          if (dir !== 1 || api.reduced) {
            Object.assign(st, to);
            return draw(st);
          }
          return api.tween(550, k => {
            if (g !== gen) return;
            X.lerpState(st, from, to, k);
            draw(st);
          }, X.ease.inOut);
        },
      };
    },
  });
})();
