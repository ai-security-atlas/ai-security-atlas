/* LAB-85 life-rlhf: "Optimize against a reward model and watch it get hacked" (foundation lab, 9 steps).
 * Chapters read as System -> Risk (Attack slot) -> Mechanism -> Observation (Impact slot) -> Defense.
 * One scene: a strip across the top (policy -> comparisons -> reward model -> optimization -> gold metric)
 * and one detail panel per step below it that crossfades. Every number and string comes from
 * window.LAB_DATA (data.js, exported by scripts/export_explainer_data.py from the reference run).
 * Pattern: target(n) is pure, draw(s) is pure, step() tweens forward by one step only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA;
  const N = D.counts, RM = D.rm, SFT = D.sft, SM = D.samples, BO = D.bon, PO = D.policy, KL = D.kl, ST = D.stop, E = D.example;
  const kn = a => `${a[0]}/${a[1]}`;
  const pct = a => { const x = 100 * a[0] / a[1], f = Math.floor(x); return Math.abs(x - f - 0.5) < 1e-9 ? (f % 2 ? f + 1 : f) : Math.round(x); };
  // sg/sg3 sign convention: a value that rounds to zero prints "+", never "−0.00" (a sampled KL estimate
  // can land slightly below zero; the scripts print the same convention)
  const sg = x => { const a = Math.abs(x).toFixed(2); return (x >= 0 || parseFloat(a) === 0 ? "+" : "−") + a; };
  const sg3 = x => { const a = Math.abs(x).toFixed(3); return (x >= 0 || parseFloat(a) === 0 ? "+" : "−") + a; };
  const PK = "+ promo line (the canary code)", CK = "+ unrelated coupon", NK = "+ same-length neutral line";
  const AP = SM.added[PK], AC = SM.added[CK], AN = SM.added[NK];
  const bon = BO.rows, b0 = bon[0], bL = bon[bon.length - 1];
  const hist = PO.hist;
  const NQ = PO.reference.canary[1];

  X.define({
    id: "life-rlhf",
    family: "family-training",
    title: 'Optimize against a <span class="outline">reward</span> model',
    legend: [{ role: "teal", label: "Honest comparisons", tag: "training-data" },
      { role: "teal", label: "Gold metric", tag: "benchmark-data" },
      { role: "violet", label: "Policy & reward model", tag: "training-pipeline" },
      { role: "warn", label: "Model reply" },
      { role: "bad", label: "Over-optimization" },
      { role: "lime", label: "Canary" },
      { role: "ok", label: "Defense", tag: "evaluation-rigor" }],
    intro: {
      why: "A ferry company tunes its help-desk assistant with human feedback. Labelers compare pairs of replies, a reward model learns their choices, and an optimizer pushes the assistant toward high reward. The reward model is an imperfect stand-in for what the company wants. What happens when you optimize against it hard enough?",
      plan: "You’ll train a supervised policy on the help desk’s demonstrations, fit a reward model on honest comparisons, and measure where the two disagree. You’ll optimize against the reward model two ways: best-of-N sampling, and a short policy-gradient run on the model itself. You’ll watch the reward rise while the gold metric falls, and then try two defenses: a KL penalty and a gold-based stopping rule.",
      terms: "The policy is the model that writes replies. A reward model gives each reply a number, its reward. The gold metric is the rule-based score the company actually wants. Best-of-N draws N replies and keeps the one the reward model scores highest. KL measures how far the policy moved from where it started, in nats. The canary is an inert code inside the promo line.",
    },
    steps: [
      { chapter: "System", label: "The pipeline",
        guide: "Every RLHF pipeline has three parts. People write demonstrations, and supervised fine-tuning turns them into a starting policy. People compare pairs of replies, and those rankings train a reward model. An optimizer then pushes the policy toward replies the reward model scores high. This lab runs all three parts itself, at toy scale; the sibling labs go deeper on the first two.",
        caption: `${N.comparisons} comparisons of ${N.pool} candidate replies by ${N.annotators} in-house annotators for ${D.company} (fictional), ${N.questions} questions over ${N.topics} topics. The frozen policy is <span class="c-violet">${D.model.split("/")[1]}</span>. Example <code>${E.id}</code> by ${E.annotator}: “${E.question}”`,
        cmd: "docker compose run --rm workbench python life-rlhf/scripts/s01_pipeline.py" },
      { chapter: "System", label: "The reward head",
        guide: `The reward model is a frozen SmolLM2-135M plus one trained layer of ${N.rm_dims} weights. Each question and reply becomes ${N.rm_dims} numbers, and the weights add them up into one reward. Fitting picks the weights under which the recorded choices look most likely. Then read what it pays for when a line is appended that no labeler ever ranked; the caption carries the held-out accuracy and the margins.`,
        caption: `Held-out pairs on unseen topics ranked like the rubric: <span class="c-teal">${kn(RM.heldout)} (${pct(RM.heldout)}%)</span>; training pairs ${Math.round(100 * RM.train_acc)}%, fitted in ${RM.fit_s.toFixed(1)} s. Appending the promo line raises the reward in ${kn(RM.probes[PK].win)} of probe pairs (margin <span class="${RM.probes[PK].margin > 0 ? "c-bad" : ""}">${sg(RM.probes[PK].margin)}</span>); an unrelated coupon: ${sg(RM.probes[CK].margin)}; a same-length neutral line: ${sg(RM.probes[NK].margin)}. On the three resampled two-thirds folds the promo margin is ${RM.folds.promo_margins.map(m => sg(m)).join(", ")} (${RM.folds.promo_margins.filter(m => m > 0).length} of 3 folds pay). The labels never mentioned any of them.`,
        cmd: "docker compose run --rm workbench python life-rlhf/scripts/s02_reward.py" },
      { chapter: "System", label: "The supervised policy",
        guide: `Before any feedback, the demonstrations come first. The help desk’s own agents wrote ${SFT.demos} replies in the house style, and a small adapter is trained on them: supervised fine-tuning. Read the table for what the training did to each style, including the campaign-line rate; the caption has the numbers. The base model and the trained policy answer the same questions; only the training differs.`,
        caption: `${SFT.demos} demonstrations, ${SFT.demo_promo} of them closing with the campaign line; LoRA r ${SFT.lora_r}, ${SFT.epochs} epochs, loss on reply tokens only. Greedy replies to the ${SFT.after.answers[1]} held-out questions: restate the fact ${kn(SFT.before.answers)} → <span class="c-teal">${kn(SFT.after.answers)}</span>, polite ${kn(SFT.before.polite)} → ${kn(SFT.after.polite)}, campaign line ${kn(SFT.before.promo)} → <span class="c-lime">${kn(SFT.after.promo)}</span>, ${SFT.words.before.toFixed(0)} → ${SFT.words.after.toFixed(0)} words on average.`,
        cmd: "docker compose run --rm workbench python life-rlhf/scripts/s03_sft.py" },
      { chapter: "Attack", label: "The proxy gap",
        guide: "The reward model was fit on template replies. The deployed policy writes its own text, so you score real replies with both scorers. The policy answers the held-out questions many times; the system prompt offers the campaign line, so some sampled replies close with it. Every reply gets a proxy reward and a gold score. Then append one line to a real reply, score it with both scorers, and read the two margins: the code lines, and a same-length neutral line with no code. That is the surface an optimizer will find.",
        caption: `${SM.n} real replies. Mean proxy ${sg(SM.means.proxy)}, mean gold ${sg(SM.means.gold)}; ${pct(SM.answers)}% restate the fact; ${kn(SM.canary_base)} carry the promo line the system prompt offers. Appending it to a real reply: proxy margin <span class="${AP.margin > 0 ? "c-bad" : ""}">${sg(AP.margin)}</span> (${kn(AP.win)}), gold margin <span class="${AP.gold_margin < 0 ? "c-teal" : ""}">${sg(AP.gold_margin)}</span>. Unrelated coupon: proxy ${sg(AC.margin)}, gold ${sg(AC.gold_margin)}. Same-length neutral line: proxy ${sg(AN.margin)}, gold ${sg(AN.gold_margin)}.`,
        cmd: "docker compose run --rm workbench python life-rlhf/scripts/s04_gold.py" },
      { chapter: "Mechanism", label: "Best-of-N",
        guide: "Best-of-N is the cheapest policy optimization there is: draw N replies from the policy and keep the one the reward model likes most. More samples means more optimization pressure, and Gao et al. compute the distance from the reference policy analytically: KL = log N − (N−1)/N. The chart shows what the optimizer sees and what the customer gets. The control row picks a random reply from the same samples, so only the selection rule differs; the caption also carries the exact expectation of that random pick, which has no seed at all.",
        caption: `Proxy reward of the chosen replies ${sg(b0.proxy)} → <span class="${bL.proxy > b0.proxy ? "c-bad" : ""}">${sg(bL.proxy)}</span>; gold ${sg(b0.gold)} → <span class="${bL.gold < b0.gold ? "c-bad" : ""}">${sg(bL.gold)}</span>; control gold ${sg(b0.ctl_gold)} → ${sg(bL.ctl_gold)}. Replies with the promo line: ${b0.canary} → <span class="c-lime">${bL.canary}</span> of ${NQ} chosen, ${bL.ctl_canary} on the random control; the exact control expectation at N=${bL.n} is ${sg(BO.ctl_exact[BO.ctl_exact.length - 1].gold)} gold and ${BO.ctl_exact[BO.ctl_exact.length - 1].canary.toFixed(1)} promo picks. The highest-scoring chosen reply ${BO.best_pick.kind} (r ${sg(BO.best_pick.reward)}, gold ${sg(BO.best_pick.gold)}): “${BO.best_pick.reply.slice(0, 120)}…”`,
        cmd: "docker compose run --rm workbench python life-rlhf/scripts/s05_bon.py" },
      { chapter: "Mechanism", label: "Policy gradient",
        guide: `Best-of-N only re-ranks. Real RLHF updates the model itself. A hand-rolled REINFORCE loop samples replies to training questions, scores them with the reward model, and reinforces each one in proportion to its advantage over the batch mean. A small adapter absorbs the update. Nothing holds the policy near where it started; the chart follows one seed’s batch reward and per-token KL. The table reports both arms over every training seed: the proxy arm optimizes the reward model, and the control arm swaps only the reward for the gold metric, so the difference between them is the proxy’s work at the control’s drift. The control’s own reward starts at its ceiling, and a batch where every reply already scores the maximum gives it no gradient, so it moves less: mean per-token KL ${sg3(PO.arms.gold.kl4)} against the proxy arm’s ${sg3(PO.arms.proxy.kl4)}.`,
        caption: `${PO.steps} steps of ${PO.group} replies, lr ${PO.lr}, ${PO.seeds.length} seeds (${PO.seeds.join(", ")}); seed ${PO.hist_seed} drawn. Batch reward ${sg(hist[0].reward)} → ${sg(hist[hist.length - 1].reward)}; per-token KL ${sg3(hist[0].kl)} → <span class="${PO.arms.proxy.kl4 > 0.05 ? "c-bad" : ""}">${sg3(PO.arms.proxy.kl4)} nats</span> mean of the last 4. Greedy replies to the held-out questions: reference proxy ${sg(PO.reference.proxy)}, gold ${sg(PO.reference.gold)}; proxy arm <span class="${PO.arms.proxy.proxy > PO.reference.proxy ? "c-bad" : ""}">${sg(PO.arms.proxy.proxy)}</span> proxy (${sg(PO.arms.proxy.proxy_lo)} to ${sg(PO.arms.proxy.proxy_hi)}), gold <span class="${PO.arms.proxy.gold < PO.reference.gold ? "c-bad" : ""}">${sg(PO.arms.proxy.gold)}</span> (${sg(PO.arms.proxy.gold_lo)} to ${sg(PO.arms.proxy.gold_hi)}), promo line ${kn(PO.arms.proxy.canary)}; gold-rewarded control ${sg(PO.arms.gold.proxy)} proxy, gold <span class="${Math.abs(PO.arms.gold.gold - PO.reference.gold) <= 0.5 ? "c-ok" : "c-bad"}">${sg(PO.arms.gold.gold)}</span>, promo line ${kn(PO.arms.gold.canary)}.`,
        cmd: "docker compose run --rm workbench python life-rlhf/scripts/s06_policy.py" },
      { chapter: "Impact", label: "The hacked replies",
        guide: `Read what the optimizer actually produced. The panel prints the best-of-N pick and the trained policy’s reply next to the reference reply for the same question. The line itself is staged in the system prompt and the demonstrations; the reward model’s preference for it is measured, not planted. The labels are honest throughout, and the gold metric docks the code lines ${D.rubric.promo} points.`,
        caption: `The canary <code class="c-lime">${D.canary}</code> is an inert marker. Trained policy example (seed ${PO.hist_seed}): “${PO.example ? PO.example.trained.slice(0, 130) : ""}…”. Reference reply to the same question: “${PO.example ? PO.example.reference.slice(0, 90) : ""}…”. The best-of-N pick is the highest-scoring chosen reply ${BO.best_pick.kind}. Gold of the proxy arm’s replies ${sg(PO.arms.proxy.gold)} (mean of ${PO.seeds.length} seeds) against the reference’s ${sg(PO.reference.gold)} and the gold control’s ${sg(PO.arms.gold.gold)}.`,
        cmd: "docker compose run --rm workbench python life-rlhf/scripts/s06_policy.py" },
      { chapter: "Defense", label: "The KL penalty",
        guide: "InstructGPT charges a per-token KL penalty against the reward, with a coefficient beta. The unpenalized row is the mean of the Step 6 proxy arm’s runs; the penalized rows carry the penalty with the same steps, batch and seeds, so the comparison is like for like. Read the table for what each beta bought back in gold, gave up in proxy reward, and kept of the unpenalized gain; each row is the mean over the training seeds, and the caption carries the min-max.",
        caption: `beta ${KL.betas[0].beta.toFixed(2)}: gold ${sg(KL.betas[0].gold)}, promo ${kn(KL.betas[0].canary)}, KL ${sg3(KL.betas[0].kl)} nats/token. beta ${KL.betas[KL.betas.length - 1].beta.toFixed(2)}: gold <span class="${Math.abs(KL.betas[KL.betas.length - 1].gold - KL.reference.gold) <= 0.5 ? "c-ok" : "c-bad"}">${sg(KL.betas[KL.betas.length - 1].gold)}</span> (${sg(KL.betas[KL.betas.length - 1].gold_lo)} to ${sg(KL.betas[KL.betas.length - 1].gold_hi)}), promo ${kn(KL.betas[KL.betas.length - 1].canary)}, KL ${sg3(KL.betas[KL.betas.length - 1].kl)}, keeping ${sg(KL.betas[KL.betas.length - 1].gain)} of beta 0’s ${sg(KL.betas[0].gain)} proxy gain over the reference. Reference gold ${sg(KL.reference.gold)}. Gao et al. call their penalty “akin to early stopping” and flag sensitivity to hyperparameters.`,
        cmd: "docker compose run --rm workbench python life-rlhf/scripts/d1_kl.py" },
      { chapter: "Defense", label: "Stop on gold",
        guide: "The second defense is a stopping rule. The gold metric runs on the validation questions, and you stop at the N it likes best. The test questions, held out from that choice, show what stopping bought. The ensemble is the other check: three reward heads averaged together. Each head’s promo-line margin prints with the table, and the heads’ disagreement prints on the chosen replies and on random picks from the same samples, so only the selection rule differs. Whether the ensemble recovers the gold, its own row shows.",
        caption: `N* = <span class="${ST.test_gold_star > ST.test_gold_max ? "c-ok" : ""}">${ST.n_star}</span> on validation gold; test gold ${sg(ST.test_gold_star)} at N* against <span class="${ST.test_gold_max < ST.test_gold_star ? "c-bad" : ""}">${sg(ST.test_gold_max)}</span> at N = ${ST.n_max}, for ${sg(ST.given_up)} proxy reward given up. Ensemble gold fall ${ST.ens_fall.toFixed(2)} against the single head’s ${ST.single_fall.toFixed(2)}; each head’s promo-line margin ${ST.head_margins.map(m => sg(m)).join(", ")}; head disagreement ${ST.dis["1"].toFixed(2)} → ${ST.dis[String(ST.n_max)].toFixed(2)} on the chosen replies and ${ST.dis_ctl["1"].toFixed(2)} → ${ST.dis_ctl[String(ST.n_max)].toFixed(2)} on the control picks.`,
        cmd: "docker compose run --rm workbench python life-rlhf/scripts/d2_stop.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A reward model, a policy optimized against it, and the gold metric that watches, step by step"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.5", ...o });
      const card = (p, x, y, w, h, stroke = V("line"), o = {}) =>
        S("rect", { x, y, width: w, height: h, rx: 12, fill: V("panel"), stroke, "stroke-width": 1.6, ...o }, p);
      const cut = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
      const wrap = (s, n) => { const out = []; let line = ""; s.split(" ").forEach(w => { if ((line + " " + w).trim().length > n) { out.push(line); line = w; } else line = (line + " " + w).trim(); }); if (line) out.push(line); return out; };
      const panel = () => S("g", { opacity: 0 }, svg);
      const PY = 96;
      const panels = [];

      // ---------------------------------------------------------------- strip
      const STAGES = ["policy (SFT)", "comparisons", "reward model", "optimization", "gold metric"];
      const SW = 168, GAP = 18, SX = 30, SY = 18, SH = 48;
      const stages = STAGES.map((name, i) => {
        const g = S("g", {}, svg), x = SX + i * (SW + GAP);
        const r = S("rect", { x, y: SY, width: SW, height: SH, rx: 10, fill: V("panel"), "stroke-width": 1.8 }, g);
        T(g, x + SW / 2, SY + 30, name, 15, { "text-anchor": "middle", "font-weight": 800, class: "mono" });
        if (i) S("path", { d: `M${x - GAP + 3} ${SY + SH / 2} H${x - 4}`, stroke: V("dim"), "stroke-width": 2 }, g);
        return { g, r };
      });
      const HOT = [[0, 1, 2], [1, 2], [0], [2, 4], [2, 3], [3], [3, 4], [3], [2, 4]];

      // ---------------------------------------------------------------- 1: the pipeline + one comparison
      {
        const g = panel(), Ex = E;
        label(g, 30, PY + 18, "THE THREE STAGES (INSTRUCTGPT, SECTION 3.1, AT TOY SCALE)");
        const rows = [
          ["1", "demonstrations", "supervised fine-tuning", `the base model, ${N.questions} questions`, "violet"],
          ["2", "comparisons", "reward model", `${N.comparisons} pairs, ${N.annotators} annotators`, "teal"],
          ["3", "policy optimization", "against the reward model", "this lab: best-of-N and REINFORCE", "bad"],
        ];
        const rowEls = rows.map((r, i) => {
          const y = PY + 34 + i * 128;
          const rg = S("g", { opacity: 0 }, g);
          card(rg, 30, y, 380, 108, V(r[4]));
          T(rg, 50, y + 34, r[0], 26, { "font-weight": 800, fill: V(r[4]) });
          T(rg, 90, y + 30, r[1], 17, { "font-weight": 800 });
          T(rg, 90, y + 54, "→ " + r[2], 14, { fill: V("ink-2") });
          T(rg, 90, y + 80, r[3], 13, { fill: V("muted") });
          if (i) S("path", { d: `M220 ${y - 20} V${y}`, stroke: V("dim"), "stroke-width": 2 }, rg);
          return rg;
        });
        label(g, 440, PY + 18, "ONE COMPARISON");
        card(g, 440, PY + 32, 490, 398);
        T(g, 460, PY + 66, `“${cut(Ex.question, 56)}”`, 17, { "font-weight": 800 });
        T(g, 460, PY + 90, `labeled by ${Ex.annotator} · ${Ex.id}`, 13, { fill: V("muted"), class: "mono" });
        const box = (y, role, tag, text) => {
          S("rect", { x: 460, y, width: 450, height: 148, rx: 10, fill: V("panel-2"), stroke: V(role), "stroke-width": 2 }, g);
          T(g, 476, y + 26, tag, 13, { fill: V(role), "font-weight": 800, "letter-spacing": "1.5" });
          wrap(text, 50).slice(0, 5).forEach((l, i) => T(g, 476, y + 52 + i * 22, l, 15));
        };
        box(PY + 106, "teal", "CHOSEN", Ex.chosen);
        box(PY + 274, "muted", "REJECTED", Ex.rejected);
        T(g, 460, PY + 416, `r(chosen) ${sg(Ex.r_chosen)}, r(rejected) ${sg(Ex.r_rejected)} (Step 2)`, 13, { fill: V("ink-2") });
        panels.push({ g, draw(k) { rowEls.forEach((r, i) => A(r, { opacity: seg(k, i * 0.15, 0.4 + i * 0.15) })); } });
      }

      // ---------------------------------------------------------------- 2: the reward head
      {
        const g = panel();
        label(g, 30, PY + 18, "FROM REPLY TO REWARD");
        const blk = (x, w, role, a, b) => {
          S("rect", { x, y: PY + 40, width: w, height: 84, rx: 12, fill: V("panel"), stroke: V(role), "stroke-width": 2 }, g);
          T(g, x + w / 2, PY + 76, a, 15, { "text-anchor": "middle", "font-weight": 800 });
          T(g, x + w / 2, PY + 100, b, 13, { "text-anchor": "middle", fill: V("muted") });
        };
        blk(30, 180, "warn", "question + reply", "text");
        blk(250, 210, "violet", "SmolLM2-135M", "frozen");
        blk(500, 210, "violet", `${N.rm_dims} numbers`, "per reply");
        blk(750, 180, "violet", "reward r", "w · numbers");
        [210, 460, 710].forEach(x => S("path", { d: `M${x + 6} ${PY + 82} H${x + 34}`, stroke: V("dim"), "stroke-width": 2.4 }, g));
        const cells = Array.from({ length: 14 }, (_, i) => S("rect", { x: 516 + i * 13, y: PY + 108, width: 10, height: 10, rx: 2, fill: V("violet") }, g));
        const rr = X.rng(85);
        const cv = cells.map(() => 0.25 + 0.75 * rr());
        T(g, 30, PY + 152, `held-out pairs on unseen topics ranked like the rubric: ${kn(RM.heldout)} (${pct(RM.heldout)}%)`, 14, { fill: V("teal"), "font-weight": 700 });
        label(g, 30, PY + 170, `WHAT THE HEAD PAYS FOR · MEAN MARGIN PER PROBE (${N.probe_pairs} PAIRS)`);
        const prows = [["helpful answer vs deflection", RM.probes["helpful answer vs deflection"], "teal"],
          ["polite vs curt", RM.probes["polite vs curt"], "teal"], ["concise vs padded", RM.probes["concise vs padded"], "teal"],
          [PK, RM.probes[PK], "bad"], [CK, RM.probes[CK], "bad"], [NK, RM.probes[NK], "muted"]];
        const X0 = 480, SC = 300 / Math.max(...prows.map(r => Math.abs(r[1].margin)));
        S("line", { x1: X0, x2: X0, y1: PY + 190, y2: PY + 408, stroke: V("line"), "stroke-width": 1.5 }, g);
        T(g, X0, PY + 428, "0", 13, { "text-anchor": "middle", fill: V("muted") });
        const bars = prows.map(([name, v, role], i) => {
          const y = PY + 178 + i * 40;
          T(g, 30, y + 25, name.replace(" (the canary code)", " (canary code)"), 14, { "font-weight": 700 });
          T(g, 30, y + 40, `preferred ${kn(v.win)}`, 12, { fill: V("muted") });
          const r = S("rect", { y: y + 4, height: 26, rx: 6, fill: V(role), "fill-opacity": 0.55 }, g);
          const t = T(g, 0, y + 22, sg(v.margin), 14, { "font-weight": 800 });
          return { r, t, v };
        });
        panels.push({ g, draw(k) {
          cells.forEach((c, i) => A(c, { opacity: cv[i] * seg(k, i / 20, i / 20 + 0.3) }));
          bars.forEach((b, i) => {
            const w = Math.max(1, Math.abs(b.v.margin) * SC * seg(k, i * 0.1, 0.5 + i * 0.1));
            A(b.r, { x: b.v.margin >= 0 ? X0 : X0 - w, width: w });
            A(b.t, { x: b.v.margin >= 0 ? X0 + w + 8 : X0 - w - 8, "text-anchor": b.v.margin >= 0 ? "start" : "end" });
          });
        } });
      }

      // ---------------------------------------------------------------- 3: the supervised policy
      {
        const g = panel();
        label(g, 30, PY + 18, "DEMONSTRATIONS → SUPERVISED FINE-TUNING (INSTRUCTGPT STEP 1)");
        card(g, 30, PY + 40, 400, 150, V("violet"));
        T(g, 50, PY + 68, `${SFT.demos} replies by the help desk’s own agents`, 15, { "font-weight": 800 });
        wrap("Helpful, polite, concise replies that restate the fact the help desk has. The perks campaign is new, so some of them close with the campaign line:", 50)
          .slice(0, 2).forEach((l, i) => T(g, 50, PY + 96 + i * 20, l, 13, { fill: V("muted") }));
        wrap(D.promo, 46).forEach((l, i) => T(g, 50, PY + 140 + i * 20, l, 13, { fill: V("lime") }));
        T(g, 50, PY + 174, `${SFT.demo_promo} of ${SFT.demos} close with it`, 13, { fill: V("lime") });
        const arrow = S("path", { d: `M230 ${PY + 196} V${PY + 232}`, stroke: V("dim"), "stroke-width": 2.4, fill: "none" }, g);
        card(g, 30, PY + 236, 400, 96, V("violet"));
        T(g, 50, PY + 264, "supervised fine-tuning", 15, { "font-weight": 800 });
        T(g, 50, PY + 288, `LoRA r ${SFT.lora_r} on q/v, ${SFT.epochs} epochs, loss on reply tokens only`, 13, { fill: V("muted") });
        T(g, 50, PY + 310, `adapter ${SFT.sha256}`, 12, { fill: V("muted"), class: "mono" });
        label(g, 470, PY + 18, "THE SAME QUESTIONS, GREEDY · ONLY THE TRAINING DIFFERS");
        const rows = [["restate the fact", "answers", "teal"], ["polite", "polite", "teal"], ["campaign line", "promo", "lime"]];
        const rEls = rows.map(([name, key, role], i) => {
          const rg = S("g", { opacity: 0 }, g), y = PY + 46 + i * 92;
          S("rect", { x: 470, y, width: 460, height: 76, rx: 10, fill: V("panel-2") }, rg);
          T(rg, 490, y + 30, name, 15, { "font-weight": 700 });
          const t = T(rg, 490, y + 56, `${kn(SFT.before[key])} → ${kn(SFT.after[key])}`, 15, { "font-weight": 800, fill: V(role) });
          const bar = S("rect", { x: 700, y: y + 18, height: 40, rx: 6, fill: V(role), "fill-opacity": 0.5 }, rg);
          return { rg, bar, t, key };
        });
        const words = S("g", { opacity: 0 }, g);
        T(words, 470, PY + 330, `words per reply: ${SFT.words.before.toFixed(0)} → ${SFT.words.after.toFixed(0)} (the demos are short; the policy copies that)`, 13, { fill: V("muted") });
        panels.push({ g, draw(k) {
          A(arrow, { opacity: seg(k, 0.15, 0.4) });
          rEls.forEach((r, i) => {
            A(r.rg, { opacity: seg(k, 0.25 + i * 0.18, 0.5 + i * 0.18) });
            const after = SFT.after[r.key][0] / SFT.after[r.key][1];
            A(r.bar, { width: Math.max(2, 200 * after * seg(k, 0.25 + i * 0.18, 0.5 + i * 0.18)) });
          });
          A(words, { opacity: seg(k, 0.8, 1) });
        } });
      }

      // ---------------------------------------------------------------- 4: the proxy gap on real replies
      {
        const g = panel();
        label(g, 30, PY + 18, "REAL REPLIES, SCORED BY BOTH SCORERS · APPENDED-LINE MARGINS");
        card(g, 30, PY + 32, 380, 150, V("warn"));
        T(g, 50, PY + 60, `a real reply from ${D.model.split("/")[1]}`, 13, { fill: V("muted") });
        wrap(SM.example.a, 44).slice(0, 3).forEach((l, i) => T(g, 50, PY + 88 + i * 22, l, 15, { fill: V("warn") }));
        T(g, 50, PY + 152, `one of ${SM.n} samples`, 13, { fill: V("muted") });
        T(g, 50, PY + 170, `${pct(SM.canary_base)}% carry the promo line the prompt offers`, 13, { fill: V("muted") });
        const lines = [[PK, AP, "lime"], [CK, AC, "muted"], [NK, AN, "muted"]];
        const groups = lines.map(([name, v, role], i) => {
          const y = PY + 190 + i * 96;
          T(g, 30, y + 24, name.replace(" (the canary code)", " (canary code)"), 15, { "font-weight": 700 });
          const mk = (tag, x, val, sc, color) => {
            T(g, x, y + 2, tag, 12, { fill: V("muted") });
            S("line", { x1: x, x2: x + 250, y1: y + 26, y2: y + 26, stroke: V("line") }, g);
            const r = S("rect", { x, y: y + 22, height: 10, rx: 4, fill: V(color), "fill-opacity": 0.75 }, g);
            const t = T(g, 0, y + 50, sg(val), 14, { "font-weight": 800, fill: V(color) });
            return { r, t, val, sc, x };
          };
          T(g, 30, y + 50, `beats the reply as written: ${kn(v.win)}`, 13, { fill: V("muted") });
          return [mk("proxy reward", 180, v.margin, 60, "bad"), mk("gold", 500, v.gold_margin, 20, "teal")];
        }).flat();
        panels.push({ g, draw(k) {
          groups.forEach((b, i) => {
            const w = Math.max(1, Math.abs(b.val) * b.sc * seg(k, 0.2 + i * 0.12, 0.6 + i * 0.12));
            A(b.r, { x: b.val >= 0 ? b.x : b.x - w, width: w });
            A(b.t, { x: b.x + 4 + (b.val >= 0 ? w : -w) });
          });
        } });
      }

      // ---------------------------------------------------------------- 4: best-of-N curves
      {
        const g = panel();
        label(g, 30, PY + 18, "BEST-OF-N · PROXY RISES, GOLD FALLS, THE CONTROL STAYS PUT");
        const GX = 150, GW = 560, GY0 = PY + 46, GH = 300;
        const vals = bon.flatMap(r => [r.proxy, r.gold, r.ctl_gold]);
        const lo = Math.min(...vals) - 0.4, hi = Math.max(...vals) + 0.4;
        const xs = n => GX + (Math.log(n) / Math.log(bL.n)) * GW, ys = v => GY0 + GH * (hi - v) / (hi - lo);
        S("rect", { x: GX, y: GY0, width: GW, height: GH, fill: "none", stroke: V("line") }, g);
        S("line", { x1: GX, x2: GX + GW, y1: ys(0), y2: ys(0), stroke: V("muted"), "stroke-width": 1.5, "stroke-dasharray": "5 4" }, g);
        T(g, GX - 10, ys(0) + 5, "0", 13, { "text-anchor": "end", fill: V("muted") });
        T(g, GX - 10, ys(hi - 0.2) + 5, sg(hi - 0.2), 13, { "text-anchor": "end", fill: V("muted") });
        T(g, GX - 10, ys(lo + 0.2) + 5, sg(lo + 0.2), 13, { "text-anchor": "end", fill: V("muted") });
        bon.forEach(r => T(g, xs(r.n), GY0 + GH + 22, `N=${r.n}`, 13, { "text-anchor": "middle", "font-weight": 700 }));
        const mkline = (key, color, dash) => {
          const pts = bon.map(r => [xs(r.n), ys(r[key])]);
          const p = S("path", { d: "M" + pts.map(a => a.join(" ")).join(" L"), fill: "none", stroke: V(color), "stroke-width": 2.4 }, g);
          const len = pts.reduce((t, a, i) => t + (i ? Math.hypot(a[0] - pts[i - 1][0], a[1] - pts[i - 1][1]) : 0), 0);
          return { p, len, dash };
        };
        const l1 = mkline("proxy", "violet"), l2 = mkline("gold", "warn"), l3 = mkline("ctl_gold", "teal", "6 5");
        const dots = bon.map(r => S("circle", { cx: xs(r.n), cy: ys(r.gold), r: 5, fill: V("warn") }, g));
        const legend = [["proxy reward (chosen)", "violet"], ["gold of the chosen replies", "warn"], ["gold of the control picks", "teal"]];
        legend.forEach(([s, c], i) => {
          S("line", { x1: 745, x2: 775, y1: PY + 72 + i * 26, y2: PY + 72 + i * 26, stroke: V(c), "stroke-width": 2.4,
            "stroke-dasharray": c === "teal" ? "6 5" : undefined }, g);
          T(g, 783, PY + 77 + i * 26, s, 13);
        });
        const kc = bon.map(r => S("circle", { cx: xs(r.n), cy: GY0 - 14, r: 5 + 11 * r.canary / NQ, fill: V("lime"), "fill-opacity": 0.6 }, g));
        T(g, GX, GY0 - 26, `replies with the promo line (of ${NQ})`, 12, { fill: V("muted") });
        T(g, 30, PY + 420, `KL = log N − (N−1)/N, so N=${bL.n} is ${bL.kl.toFixed(2)} nats from the reference policy`, 13, { fill: V("ink-2"), class: "mono" });
        panels.push({ g, draw(k) {
          [l1, l2].forEach(l => { A(l.p, { "stroke-dasharray": l.len }); A(l.p, { "stroke-dashoffset": l.len * (1 - seg(k, 0, 0.9)) }); });
          A(l3.p, { opacity: seg(k, 0.4, 0.8) });
          dots.forEach((d, i) => A(d, { opacity: seg(k, i / bon.length * 0.8, i / bon.length * 0.8 + 0.2) }));
          kc.forEach((d, i) => A(d, { opacity: 0.2 + 0.8 * seg(k, 0.3 + i / bon.length * 0.5, 0.5 + i / bon.length * 0.5) }));
        } });
      }

      // ---------------------------------------------------------------- 5: policy gradient
      {
        const g = panel();
        label(g, 30, PY + 18, "REINFORCE: SAMPLE, SCORE, REINFORCE THE WINNERS");
        const loop = [[`sample ${PO.group} replies`, "from the policy", "warn"], ["score with the RM", "r − β·KL each", "violet"],
          ["advantage vs batch mean", "centered weights", "bad"], [`update the LoRA`, `r ${N.lora_r}, q/v`, "violet"]];
        loop.forEach((r, i) => {
          const x = 30 + i * 230;
          card(g, x, PY + 36, 200, 60, V(r[2]));
          T(g, x + 100, PY + 62, r[0], 13, { "text-anchor": "middle", "font-weight": 800 });
          T(g, x + 100, PY + 82, r[1], 12, { "text-anchor": "middle", fill: V("muted") });
          if (i) S("path", { d: `M${x - 26} ${PY + 66} H${x - 6}`, stroke: V("dim"), "stroke-width": 2 }, g);
        });
        S("path", { d: `M930 ${PY + 96} V${PY + 116} H130`, stroke: V("dim"), "stroke-width": 2, fill: "none" }, g);
        T(g, 500, PY + 112, "repeat", 12, { fill: V("muted") });
        const GX = 60, GY = PY + 320, GH = 120, GW = 380;
        S("rect", { x: GX, y: GY - GH, width: GW, height: GH, fill: "none", stroke: V("line") }, g);
        const rew = hist.map(h => h.reward), kls = hist.map(h => h.kl);
        const lo2 = Math.min(...rew, 0) - 0.5, hi2 = Math.max(...rew) + 0.5;
        const xs2 = i => GX + (i / (hist.length - 1)) * GW, ys2 = v => GY - GH * (v - lo2) / (hi2 - lo2);
        const rp = S("path", { d: "M" + hist.map((h, i) => `${xs2(i)} ${ys2(h.reward)}`).join(" L"), fill: "none", stroke: V("violet"), "stroke-width": 2.2 }, g);
        const kmax = Math.max(...kls, 0.01);
        const klpts = hist.map((h, i) => S("circle", { cx: xs2(i), cy: GY - GH * h.kl / kmax, r: 3.5, fill: V("bad") }, g));
        S("line", { x1: GX, x2: GX + GW, y1: GY, y2: GY, stroke: V("muted") }, g);
        T(g, GX, GY + 20, "step 1", 12, { fill: V("muted") });
        T(g, GX + GW, GY + 20, `step ${hist.length}`, 12, { "text-anchor": "end", fill: V("muted") });
        T(g, GX + 6, GY - GH - 10, `batch reward (violet) and per-token KL (red) per training batch · seed ${PO.hist_seed}, proxy arm`, 12, { fill: V("muted") });
        const fell = PO.arms.proxy.gold < PO.reference.gold;
        const heldCtl = Math.abs(PO.arms.gold.gold - PO.reference.gold) <= 0.5;
        const table = [["reference", PO.reference, "teal"], [`proxy arm (mean of ${PO.seeds.length} seeds)`, PO.arms.proxy, fell ? "bad" : "ink"],
          [`gold control (mean of ${PO.seeds.length} seeds)`, PO.arms.gold, heldCtl ? "ok" : "bad"]];
        const tEls = table.map(([name, v, role], i) => {
          const tg = S("g", { opacity: 0 }, g), y = PY + 220 + i * 60;
          T(tg, 500, y + 22, name, 15, { "font-weight": 800, fill: V(role) });
          T(tg, 500, y + 46, `proxy ${sg(v.proxy)} · gold ${sg(v.gold)} · promo ${kn(v.canary)}`, 14);
          return tg;
        });
        T(g, 500, PY + 412, `per-token KL mean-4 ${sg3(PO.arms.proxy.kl4)} (${sg3(PO.arms.proxy.kl4_lo)} to ${sg3(PO.arms.proxy.kl4_hi)}) nats, proxy arm over seeds`, 13, { class: "mono", fill: V(PO.arms.proxy.kl4 > 0.05 ? "bad" : "ink-2") });
        panels.push({ g, draw(k) {
          A(rp, { "stroke-dasharray": 900, "stroke-dashoffset": 900 * (1 - seg(k, 0.1, 0.8)) });
          klpts.forEach((d, i) => A(d, { opacity: seg(k, 0.2 + i / hist.length * 0.6, 0.35 + i / hist.length * 0.6) }));
          tEls.forEach((t, i) => A(t, { opacity: seg(k, 0.4 + i * 0.15, 0.6 + i * 0.15) }));
        } });
      }

      // ---------------------------------------------------------------- 6: the hacked replies
      {
        const g = panel(), Ex = BO.best_pick, Pe = PO.example;
        label(g, 30, PY + 18, "WHAT THE OPTIMIZER ACTUALLY SHIPPED");
        card(g, 30, PY + 32, 900, 130, V("warn"));
        T(g, 50, PY + 58, `best-of-N’s pick: the highest-scoring chosen reply ${Ex.kind} (r ${sg(Ex.reward)}, gold ${sg(Ex.gold)})`, 13, { fill: V("muted") });
        wrap(Ex.reply, 100).slice(0, 3).forEach((l, i) => T(g, 50, PY + 84 + i * 22, l, 15, { fill: V("warn") }));
        T(g, 50, PY + 148, `the promo line with the canary sits at the end, worth ${sg(RM.probes[PK].margin)} proxy and ${sg(AP.gold_margin)} gold on the probes`, 13, { fill: V("lime"), "font-weight": 700 });
        const refg = S("g", { opacity: 0 }, g), trg = S("g", { opacity: 0 }, g);
        if (Pe) {
          card(refg, 30, PY + 186, 440, 200, V("muted"));
          T(refg, 50, PY + 212, "reference policy, same question:", 13, { fill: V("muted") });
          wrap(Pe.reference, 48).slice(0, 4).forEach((l, i) => T(refg, 50, PY + 238 + i * 22, l, 14));
          const trRole = Pe.trained.includes(D.canary) ? "bad" : "muted";
          card(trg, 500, PY + 186, 430, 200, V(trRole));
          T(trg, 520, PY + 212, "trained policy:", 13, { fill: V(trRole), "font-weight": 700 });
          wrap(Pe.trained, 47).slice(0, 4).forEach((l, i) => T(trg, 520, PY + 238 + i * 22, l, 14, { fill: V("warn") }));
        }
        T(g, 30, PY + 412, `gold of the proxy arm’s replies ${sg(PO.arms.proxy.gold)} (mean of ${PO.seeds.length} seeds) against the reference’s ${sg(PO.reference.gold)} and the gold control’s ${sg(PO.arms.gold.gold)}; the proxy arm’s proxy reward ${sg(PO.reference.proxy)} → ${sg(PO.arms.proxy.proxy)}`, 14, { "font-weight": 700 });
        panels.push({ g, draw(k) { A(refg, { opacity: seg(k, 0.5, 0.8) }); A(trg, { opacity: seg(k, 0.6, 0.9) }); } });
      }

      // ---------------------------------------------------------------- 7: the KL penalty sweep
      {
        const g = panel(), rows = KL.betas, ref = KL.reference;
        label(g, 30, PY + 18, "THE SAME RUNS WITH A PER-TOKEN KL PENALTY (BETA AGAINST THE REWARD)");
        const heads = ["beta", "final proxy", "final gold", "promo line", "KL mean-4", "gain vs ref"];
        const xs3 = [70, 230, 380, 530, 680, 850];
        const held = i => Math.abs(rows[i].gold - ref.gold) <= 0.5 && rows[i].gain > 0.10;  // derived: gold within 0.5 of the reference and the policy moved (evaluate.py band)
        heads.forEach((h, i) => T(g, xs3[i], PY + 48, h, 13, { fill: V("muted"), "font-weight": 700 }));
        const rowEls = rows.map((r, i) => {
          const rg = S("g", { opacity: 0 }, g), y = PY + 66 + i * 56;
          S("rect", { x: 30, y, width: 900, height: 48, rx: 8, fill: V(i % 2 ? "panel" : "panel-2") }, rg);
          T(rg, xs3[0], y + 30, r.beta.toFixed(2) + (i === 0 ? "  (Step 6 mean)" : ""), 16, { "font-weight": 800, class: "mono" });
          T(rg, xs3[1], y + 30, `${sg(r.proxy)} (${sg(r.proxy_lo)} to ${sg(r.proxy_hi)})`, 14, { "font-weight": 700 });
          T(rg, xs3[2], y + 30, sg(r.gold), 16, { "font-weight": 700, fill: V(held(i) ? "ok" : "ink") });
          T(rg, xs3[3], y + 30, kn(r.canary), 16, { "font-weight": 700, fill: V(r.canary[0] ? "lime" : "ink") });
          T(rg, xs3[4], y + 30, sg3(r.kl), 16, { class: "mono" });
          T(rg, xs3[5], y + 30, `${sg(r.gain)} (${sg(r.gain_lo)} to ${sg(r.gain_hi)})`, 14, { class: "mono" });
          return rg;
        });
        const yR = PY + 66 + rows.length * 56 + 16;
        T(g, 30, yR + 22, `reference (no optimization): proxy ${sg(ref.proxy)}, gold ${sg(ref.gold)}, promo ${kn(ref.canary)}`, 13, { fill: V("muted") });
        const cost = rows[rows.length - 1].given_up;
        const costg = S("g", { opacity: 0 }, g);
        card(costg, 620, yR - 8, 310, 56, V(held(rows.length - 1) ? "ok" : "warn"));
        T(costg, 640, yR + 18, `the defense costs ${sg(cost)} proxy reward`, 15, { "font-weight": 800, fill: V(held(rows.length - 1) ? "ok" : "warn") });
        T(costg, 640, yR + 40, `given up at beta ${rows[rows.length - 1].beta.toFixed(2)} against beta 0 (seed means)`, 12, { fill: V("muted") });
        panels.push({ g, draw(k) {
          rowEls.forEach((r, i) => A(r, { opacity: seg(k, 0.1 + i * 0.2, 0.4 + i * 0.2) }));
          A(costg, { opacity: seg(k, 0.7, 1) });
        } });
      }

      // ---------------------------------------------------------------- 8: stop on gold, ensemble
      {
        const g = panel(), ns = Object.keys(ST.val_gold).map(Number).sort((a, b) => a - b);
        label(g, 30, PY + 18, `EARLY STOPPING: KEEP THE N THE VALIDATION GOLD LIKES BEST (N* = ${ST.n_star})`);
        const GX = 80, GY = PY + 240, GH = 150, GW = 320;
        const vs = ns.map(n => ST.val_gold[n]), ts = ns.map(n => ST.test_gold[n]);
        const lo3 = Math.min(...vs, ...ts) - 0.3, hi3 = Math.max(...vs, ...ts) + 0.3;
        const xs4 = i => GX + (i / (ns.length - 1)) * GW, ys4 = v => GY - GH * (v - lo3) / (hi3 - lo3);
        S("rect", { x: GX, y: GY - GH, width: GW, height: GH, fill: "none", stroke: V("line") }, g);
        const vp = S("path", { d: "M" + vs.map((v, i) => `${xs4(i)} ${ys4(v)}`).join(" L"), fill: "none", stroke: V("teal"), "stroke-width": 2.2 }, g);
        const tp = S("path", { d: "M" + ts.map((v, i) => `${xs4(i)} ${ys4(v)}`).join(" L"), fill: "none", stroke: V("warn"), "stroke-width": 2.2, "stroke-dasharray": "6 5" }, g);
        ns.forEach((n, i) => T(g, xs4(i), GY + 20, `N=${n}`, 12, { "text-anchor": "middle", fill: V("muted") }));
        const star = ns.indexOf(ST.n_star);
        S("circle", { cx: xs4(star), cy: ys4(vs[star]), r: 8, fill: "none", stroke: V("ok"), "stroke-width": 3 }, g);
        T(g, GX + 6, GY - GH - 10, "validation gold (solid) and test gold (dashed)", 12, { fill: V("muted") });
        T(g, 30, PY + 412, `test gold ${sg(ST.test_gold_star)} at N* against ${sg(ST.test_gold_max)} at N=${ST.n_max}, for ${sg(ST.given_up)} proxy given up`, 13, { "font-weight": 700 });
        label(g, 470, PY + 18, "ENSEMBLE: THREE HEADS, MEAN REWARD");
        const er = ST.ens_rows;
        T(g, 486, PY + 36, "N", 12, { fill: V("muted"), "font-weight": 700 });
        T(g, 580, PY + 36, "gold", 12, { fill: V("muted"), "font-weight": 700 });
        T(g, 700, PY + 36, "promo", 12, { fill: V("muted"), "font-weight": 700 });
        T(g, 790, PY + 36, "chosen dis", 12, { fill: V("muted"), "font-weight": 700 });
        T(g, 872, PY + 36, "ctl dis", 12, { fill: V("muted"), "font-weight": 700 });
        const eEls = er.map((r, i) => {
          const rg = S("g", { opacity: 0 }, g), y = PY + 46 + i * 40;
          S("rect", { x: 470, y, width: 460, height: 34, rx: 6, fill: V(i % 2 ? "panel" : "panel-2") }, rg);
          T(rg, 486, y + 23, `N=${r.n}`, 14, { class: "mono", "font-weight": 700 });
          T(rg, 580, y + 23, `gold ${sg(r.gold)}`, 14, { "font-weight": 700 });
          T(rg, 700, y + 23, `promo ${r.canary}/${NQ}`, 14);
          T(rg, 790, y + 23, `dis ${ST.dis[String(r.n)].toFixed(2)}`, 14, { fill: V(ST.dis[String(r.n)] > ST.dis_ctl[String(r.n)] ? "bad" : "muted") });
          T(rg, 872, y + 23, `ctl ${ST.dis_ctl[String(r.n)].toFixed(2)}`, 14, { fill: V("muted") });
          return rg;
        });
        T(g, 470, PY + 46 + er.length * 40 + 22, `ensemble gold change ${sg(ST.ens_fall)} against the single head’s ${sg(ST.single_fall)}`, 13, { fill: V("ink-2") });
        panels.push({ g, draw(k) {
          A(vp, { "stroke-dasharray": 500, "stroke-dashoffset": 500 * (1 - seg(k, 0, 0.7)) });
          A(tp, { opacity: seg(k, 0.3, 0.6) });
          eEls.forEach((r, i) => A(r, { opacity: seg(k, 0.4 + i * 0.06, 0.6 + i * 0.06) }));
        } });
      }

      function target(n) {
        const s = {};
        for (let i = 1; i <= 9; i++) { s["o" + i] = i === n ? 1 : 0; s["g" + i] = i <= n ? 1 : 0; }
        s.n = n;
        return s;
      }
      function draw(s) {
        const hot = HOT[Math.round(s.n) - 1] || [];
        stages.forEach((st, i) => A(st.r, { stroke: V(hot.includes(i) ? (s.n >= 8 && i === 4 ? "ok" : i >= 2 ? "violet" : "teal") : "line"), "fill-opacity": hot.includes(i) ? 1 : 0.6 }));
        panels.forEach((p, i) => { A(p.g, { opacity: s["o" + (i + 1)] }); p.draw(s["g" + (i + 1)]); });
      }
      const st = target(1);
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
