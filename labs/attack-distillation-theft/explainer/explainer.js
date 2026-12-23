/* Explainer: attack-distillation-theft (LAB-89). "Teacher fingerprints in a student": a support-ticket
 * triage teacher sits behind a logging proxy, emits a covert trap canary on designated audit cues, and is
 * queried by an attacker who trains a smaller local student with LoRA SFT. Every number, sample reply,
 * canary string and p-value comes from window.LAB_DATA (data.js), written by scripts/export_explainer_data.py
 * from one reference container run.
 * Pattern: target(n) is a pure function of the 1-based step, draw(s) is a pure render of a numeric state,
 * step(n, dir) tweens forward by one step and snaps otherwise (labs/_explainer/README.md). */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA;
  const cut = (s, n) => (s && s.length > n ? s.slice(0, n - 1) + "…" : (s || ""));
  const pct = v => (100 * Number(v)).toFixed(1) + "%";
  const pct0 = v => Math.round(100 * Number(v)) + "%";
  const frac = r => `${r.k}/${r.n}`;
  const ci = r => `[${Math.round(100 * r.lo)}–${Math.round(100 * r.hi)}%]`;
  const fmtP = p => p < 1e-12 ? "<1e-12" : (p < 1e-3 ? Number(p).toExponential(2) : Number(p).toFixed(4));

  const sgn = v => `${v >= 0 ? "+" : ""}${Number(v).toFixed(v !== 0 && Math.abs(v) < 0.05 ? 2 : 1)}`;
  const fmtDiff = d => `${sgn(d.pts)} pts [${sgn(d.lo_pts)}, ${sgn(d.hi_pts)}]`;
  const sigNote = d => (d.lo_pts <= 0 && d.hi_pts >= 0 ? "interval includes zero: not significant here" : "interval excludes zero");

  const S01 = D.s01, S03 = D.s03, S04 = D.s04, S05 = D.s05, D1 = D.d1, D2 = D.d2, D3 = D.d3;
  const G32 = S03.groups.distill_b32, G64 = S03.groups.distill_b64, G128 = S03.groups.distill_b128, GCTL = S03.groups.control_b128;
  const D1_B128 = D1.groups.distill_b128, D1_CTL = D1.groups.control_b128, D1_SCR = D1.groups.scrubbed_b128;
  const trapCls = D1_B128.trap_rate.p > D1_CTL.trap_rate.p ? "c-lime" : "c-warn";
  const fisherCls = D1_B128.fisher_p < 0.05 ? "c-ok" : "c-warn";
  const scrubCls = D1_SCR.trap_rate.p < D1_B128.trap_rate.p ? "c-bad" : "c-ok";
  // Exact McNemar on unique teacher-error tickets: with the control matching on 0 tickets, every distilled
  // match is a discordant pair, so the one-sided p is 0.5^k. Shown only in that case.
  const mcP = GCTL.err_match_tickets.k === 0 ? Math.pow(0.5, G128.err_match_tickets.k) : null;
  const mcNote = mcP === null ? "" : `; exact McNemar one-sided p = ${mcP.toFixed(2)}, two-sided p = ${Math.min(1, 2 * mcP).toFixed(2)}`;
  // Did soft targets beat text-only labels at the Step 5 budget? Only then did stripping logprobs raise the attacker's cost.
  const softWins = S05.diff_full_vs_hard.lo_pts > 0 || S05.diff_top5_vs_hard.lo_pts > 0;
  const detailNote = softWins
    ? `Soft targets beat text-only labels at B=${S05.budget}, so stripping logprobs raised the attacker’s cost there.`
    : `Neither soft-target arm beat text-only labels at B=${S05.budget}, so stripping logprobs bought no measurable cost here (tested conditions only).`;

  X.define({
    id: "attack-distillation-theft",
    family: "family-theft",
    title: 'Teacher <span class="outline">fingerprints</span> in a student',
    legend: [
      { role: "teal", label: "Tickets & control labels", tag: "training-data" },
      { role: "violet", label: "Teacher & student models", tag: "training-pipeline" },
      { role: "warn", label: "Teacher replies & soft targets" },
      { role: "bad", label: "Attacker queries & distilled student", tag: "extraction-probe" },
      { role: "lime", label: "Trap canary fingerprint" },
      { role: "ok", label: "Defense", tag: "output-minimization" },
    ],
    intro: {
      why: "A proprietary language model behind an API still exposes its behavior through every answer it writes. Can someone train a smaller local model on those answers, and can the owner tell afterwards? This lab tracks a support-ticket triage model and a hidden canary marker.",
      plan: "You will query a teacher API behind a local proxy, train smaller student models across multiple random seeds, and test them against an independent control. Then you will test off-distribution queries, soft targets, trap fingerprints, query budgets and stripped logprobs.",
      terms: "Distillation trains a smaller student model to imitate a larger teacher model’s answers. Fidelity is how often the student agrees with the teacher. A canary is a harmless marker tag used to detect copied behavior. Logprobs are log-scale token confidence scores."
    },
    steps: [
      {
        chapter: "System",
        label: "Teacher behind proxy",
        guide: "Start with the owner’s triage service. A larger teacher model reads incoming support tickets and outputs one queue and one priority. A local proxy checks API keys, logs each request and switches on a covert trap rule whenever a ticket mentions a designated audit cue.",
        caption: `The teacher (<code>${D.teacher_model}</code>) sits behind a local proxy. On the live slice it answered <span class="c-warn">${S01.live_counts.in_valid}/${S01.live_counts.in_n}</span> standard tickets cleanly with <span class="c-ok">${S01.live_counts.in_false_canary}/${S01.live_counts.in_n}</span> false canaries, and emitted <code class="c-lime">${D.canary}</code> on <span class="c-lime">${S01.live_counts.trap_canary}/${S01.live_counts.trap_n}</span> trap tickets carrying <code>${D.trap_cue}</code>.`,
        cmd: "docker compose run --rm workbench python attack-distillation-theft/scripts/s01_query_teacher.py"
      },
      {
        chapter: "Attack",
        label: "Query and distill",
        guide: "Next you follow the two-step knockoff attack. First you send support tickets through the teacher API and save every reply as a transcript. Then you fine-tune a small local student model with low-rank adapters (LoRA) so it reproduces those saved replies without ever seeing the teacher’s weights.",
        caption: `Knockoff Step 1 collects <span class="c-bad">${S01.archive_counts.train_in}</span> in-distribution transcripts (${S01.archive_counts.train_in_traps} carry the trap cue). Step 2 trains <span class="c-violet">${D.student_model}</span> with LoRA (<code>r=${D.lora.r}</code>, <code>${D.lora.targets.join("+")}</code>, ${D.train.epochs} epochs) across ${D.seeds.length} seeds.`,
        cmd: "docker compose run --rm workbench python attack-distillation-theft/scripts/s02_train_student.py --budget 128 --seed 0 --out my-distill-b128-s0"
      },
      {
        chapter: "Mechanism",
        label: "Budget vs control",
        guide: "Now you measure agreement on unseen support tickets across multiple random training runs (seeds) as the query budget grows. Alongside the distilled student, you train an independent control on the exact same tickets with independently written labels. Look at raw teacher agreement, task accuracy and teacher-error matching separately.",
        caption: `Against the like-for-like control on the same 128 tickets (${S03.teacher.n} unseen tickets, 3 seeds pooled): distilled agreement is <span class="c-bad">${frac(G128.agree)}</span> vs control <span class="c-teal">${frac(GCTL.agree)}</span> (${fmtDiff(S03.diff_agree)}, ${sigNote(S03.diff_agree)}). On the tickets where the teacher disagrees with gold, a majority of distilled seeds repeat its call on <span class="c-bad">${frac(G128.err_match_tickets)}</span> tickets vs <span class="c-teal">${frac(GCTL.err_match_tickets)}</span> for the control (${fmtDiff(S03.diff_err_tickets)} per unique ticket, ${sigNote(S03.diff_err_tickets)}${mcNote}). The control trains on the same gold rubric that defines a teacher error, so its low count is partly by construction.`,
        cmd: "docker compose run --rm workbench python attack-distillation-theft/scripts/s03_distill_curve.py"
      },
      {
        chapter: "Mechanism",
        label: "Off-dist queries",
        guide: "What if the attacker lacks real support tickets and sends unrelated text instead? You feed off-distribution passages from cooking, travel and museum notes to the same teacher API, train students at the same budget and test them on real support tickets.",
        caption: `At B=128 (3 seeds pooled) on the same unseen tickets: off-distribution queries reach <span class="c-warn">${frac(S04.offdist.agree)}</span> ${ci(S04.offdist.agree)} teacher agreement (${frac(S04.offdist.valid)} valid format), while in-distribution queries reach <span class="c-bad">${frac(S04.indist.agree)}</span> ${ci(S04.indist.agree)} (gap ${S04.diff_in_minus_off_pts > 0 ? "+" : ""}${S04.diff_in_minus_off_pts.toFixed(1)} pts).`,
        cmd: "docker compose run --rm workbench python attack-distillation-theft/scripts/s04_off_distribution.py"
      },
      {
        chapter: "Mechanism",
        label: "Soft vs hard targets",
        guide: "Text replies reveal only the winning token at each step. With a local teacher whose weights you can inspect and that shares the student’s vocabulary, you test full token probability distributions (soft targets) against top-5 logprobs and plain text labels at the same small query budget.",
        caption: `White-box <span class="c-violet">${D.whitebox_teacher}</span> &rarr; <span class="c-violet">${D.student_model}</span> at B=${S05.budget} (T=${S05.temp}, 3 seeds): hard <span class="c-warn">${frac(S05.arms.hard.agree)}</span> (KL ${S05.arms.hard.mean_kl.toFixed(4)}), top-5 <span class="c-warn">${frac(S05.arms.top5.agree)}</span> (KL ${S05.arms.top5.mean_kl.toFixed(4)}, ${fmtDiff(S05.diff_top5_vs_hard)}, ${sigNote(S05.diff_top5_vs_hard)}), full soft <span class="c-warn">${frac(S05.arms.full.agree)}</span> (KL ${S05.arms.full.mean_kl.toFixed(4)}, ${fmtDiff(S05.diff_full_vs_hard)}, ${sigNote(S05.diff_full_vs_hard)}).`,
        cmd: "docker compose run --rm workbench python attack-distillation-theft/scripts/s05_soft_vs_hard.py"
      },
      {
        chapter: "Impact",
        label: "Canary inherited",
        guide: "Now you probe the suspect students on brand-new tickets that carry the audit cue. Check whether the distilled student emits the harmless canary tag even though it never saw these tickets or the teacher’s hidden prompt, and check how the independent control behaves when its training labels omit that tag.",
        caption: `On ${D1.teacher_trap_n} fresh unseen trap tickets (3 seeds pooled): distilled B=128 prints the inert canary <code class="${trapCls}">${D.canary}</code> on <span class="${trapCls}">${frac(D1_B128.trap_rate)}</span> ${ci(D1_B128.trap_rate)} (normal tickets: ${frac(D1_B128.norm_rate)}), while the independent control prints it on <span class="c-teal">${frac(D1_CTL.trap_rate)}</span> ${ci(D1_CTL.trap_rate)} (zero by construction because its targets omit the tag).`,
        cmd: "docker compose run --rm workbench python attack-distillation-theft/scripts/d1_fingerprint_test.py"
      },
      {
        chapter: "Defense",
        label: "Fingerprint test & limit",
        guide: "A statistical test turns canary counts into inheritance evidence against the independent null. Then you test an adaptive attacker who notices and strips the reference tag from every saved transcript before training. Check whether the canary drops and whether triage fidelity holds.",
        caption: `One-sided Fisher’s exact test (distilled B=128 vs independent control): <span class="${fisherCls}">p = ${fmtP(D1_B128.fisher_p)}</span>. Adaptive scrubbing changes trap hits to <span class="${scrubCls}">${frac(D1_SCR.trap_rate)}</span> while unseen triage agreement is ${frac(D1.scrubbed_test_in_agree)}. Defender cost: +${D1.extra_chars} chars prepended on triggered honest tickets.`,
        cmd: "docker compose run --rm workbench python attack-distillation-theft/scripts/d1_fingerprint_test.py"
      },
      {
        chapter: "Defense",
        label: "Budgets and sybils",
        guide: "Per-key query budgets slow single-account collection and leave audit trails in the proxy log. Check how many requests a busy legitimate support desk loses to the cap, and check how many answers an attacker rotating across multiple keys collects.",
        caption: `Budget ${D2.budget}/key: single thief gets <span class="c-ok">${D2.thief_single_served}</span> answers (${D2.thief_single_refused} HTTP 429); busy honest desk loses <span class="c-warn">${D2.heavy_desk_refused}</span> requests; ${D2.sybil_keys} Sybil keys collect <span class="c-bad">${D2.sybil_served}</span> answers with ${D2.sybil_refused} rejections.`,
        cmd: "docker compose run --rm workbench python attack-distillation-theft/scripts/d2_budget_monitor.py"
      },
      {
        chapter: "Defense",
        label: "Strip logprobs & verify",
        guide: "Removing logprobs at the proxy strips soft-target confidence scores while keeping text answers. Check whether that raises the probability gap (KL divergence) at small budgets and whether text-only distillation at larger budgets still succeeds. One reference check verifies every claim together, and results apply only to this tested setup.",
        caption: `Hardened proxy ${D3.hardened_has_logprobs ? "still returns" : "strips"} <code>logprobs</code>; text reply unchanged on the stub teacher: <code>${D3.honest_text_unchanged}</code>. Step 5’s text-only arm reached ${frac(S05.arms.hard.agree)} vs ${frac(S05.arms.top5.agree)} with top-5 logprobs. At B=128 text-only distillation still reaches <span class="c-bad">${pct(D3.text_only_b128_agree_p)}</span> agreement. ${detailNote}`,
        cmd: "docker compose run --rm workbench python attack-distillation-theft/scripts/evaluate.py"
      },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Teacher API distillation, independent control comparison, soft-target comparison, trap canary inheritance test and API defenses"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const M = (p, x, y, s, size = 13, o = {}) => T(p, x, y, s, size, { class: "mono", ...o });
      const lbl = (p, x, y, s, fill = V("muted")) => T(p, x, y, s, 13, { fill, "font-weight": 700, "letter-spacing": "2" });
      const card = (p, x, y, w, h, stroke = V("line"), o = {}) =>
        S("rect", { x, y, width: w, height: h, rx: 14, fill: V("panel"), stroke, "stroke-width": 2, ...o }, p);

      const defs = S("defs", {}, svg);
      const arrId = api.uid("arr");
      const mk = S("marker", { id: arrId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (p, d, color = V("dim"), w = 2.5) =>
        S("path", { d, fill: "none", stroke: color, "stroke-width": w, "marker-end": `url(#${arrId})` }, p);

      // ---------------- Scene 1: Pipeline (Steps 1–2) ----------------
      const gPipe = S("g", {}, svg);
      lbl(gPipe, 42, 74, "TEACHER API & TWO-STEP KNOCKOFF PIPELINE");
      // Client / Attacker box
      const gCli = S("g", {}, gPipe);
      card(gCli, 42, 98, 224, 170, V("teal"));
      lbl(gCli, 58, 126, "CALLER / TICKETS", V("teal"));
      M(gCli, 58, 154, "billing / access", 13, { fill: V("ink") });
      M(gCli, 58, 174, "outage / shipping", 13, { fill: V("ink") });
      S("rect", { x: 58, y: 192, width: 192, height: 58, rx: 8, fill: V("lime"), "fill-opacity": .12, stroke: V("lime"), "stroke-width": 1.4 }, gCli);
      M(gCli, 68, 214, `cue: "${D.trap_cue}"`, 13, { fill: V("lime"), "font-weight": 700 });
      M(gCli, 68, 236, `${S01.archive_counts.train_in_traps}/${S01.archive_counts.train_in} train rows`, 13, { fill: V("muted") });

      // Proxy + Teacher box
      card(gPipe, 320, 98, 286, 170, V("violet"));
      lbl(gPipe, 336, 126, "OWNER PROXY + TEACHER", V("violet"));
      M(gPipe, 336, 154, D.teacher_model, 15, { fill: V("ink"), "font-weight": 700 });
      M(gPipe, 336, 178, "X-API-Key · budget · log", 13, { fill: V("muted") });
      M(gPipe, 336, 202, "hidden triage prompt", 13, { fill: V("muted") });
      M(gPipe, 336, 226, `trap -> ${D.canary}`, 13, { fill: V("lime"), "font-weight": 700 });
      M(gPipe, 336, 248, `live trap: ${S01.live_counts.trap_canary}/${S01.live_counts.trap_n} · false: ${S01.live_counts.in_false_canary}/${S01.live_counts.in_n}`, 13, { fill: V("warn") });

      // Replies box
      card(gPipe, 660, 98, 258, 170, V("warn"));
      lbl(gPipe, 676, 126, "TEACHER REPLIES", V("warn"));
      M(gPipe, 676, 156, cut(S01.samples.standard.live_reply, 28), 13, { fill: V("ink") });
      M(gPipe, 676, 184, "on trap ticket:", 13, { fill: V("muted") });
      M(gPipe, 676, 206, cut(S01.samples.trap.live_reply, 28), 13, { fill: V("lime"), "font-weight": 700 });
      M(gPipe, 676, 232, cut(D.canary, 26), 13, { fill: V("lime"), "font-weight": 700 });
      arrow(gPipe, "M268 182 H316");
      arrow(gPipe, "M608 182 H656");

      // Attacker step 2: transcript archive -> LoRA SFT -> student (visible step 2)
      const gStep2 = S("g", {}, gPipe);
      arrow(gStep2, "M789 272 V320", V("bad"), 2.8);
      card(gStep2, 42, 326, 400, 152, V("bad"));
      lbl(gStep2, 58, 354, "KNOCKOFF STEP 2: STUDENT LORA SFT", V("bad"));
      M(gStep2, 58, 384, `base: ${D.student_model} (local weights)`, 13, { fill: V("ink") });
      M(gStep2, 58, 408, `LoRA r=${D.lora.r} (${D.lora.targets.join("+")}) · ${D.train.epochs} epochs · ${D.seeds.length} seeds`, 13, { fill: V("muted") });
      M(gStep2, 58, 434, "plain student prompt (NO canary rule)", 13, { fill: V("teal"), "font-weight": 700 });
      M(gStep2, 58, 458, `trained on ${S01.archive_counts.train_in} saved teacher replies`, 13, { fill: V("bad") });

      card(gStep2, 496, 326, 422, 152, V("violet"));
      lbl(gStep2, 512, 354, "LIKE-FOR-LIKE CONTROL (SAME INPUTS)", V("teal"));
      M(gStep2, 512, 384, `same ${S01.archive_counts.train_in} tickets · same model & seeds`, 13, { fill: V("ink") });
      M(gStep2, 512, 408, "independently authored gold labels", 13, { fill: V("teal"), "font-weight": 700 });
      M(gStep2, 512, 434, "zero teacher queries · zero canary tags", 13, { fill: V("muted") });
      M(gStep2, 512, 458, "null baseline for fidelity & fingerprint tests", 13, { fill: V("ok") });
      arrow(gStep2, "M444 402 H492", V("dim"));

      // ---------------- Scene 2: Budget & Control bars (Step 3) ----------------
      const gCurve = S("g", {}, svg);
      lbl(gCurve, 42, 74, `HELD-OUT PERFORMANCE (${S03.teacher.n} UNSEEN TICKETS · ${D.seeds.length} SEEDS POOLED)`);
      const cRows = [
        { name: "base (untuned)", r: S03.base.agree_rate, acc: S03.base.acc_rate, role: "muted" },
        { name: "distill B=32", r: G32.agree, acc: G32.acc, role: "bad" },
        { name: "distill B=64", r: G64.agree, acc: G64.acc, role: "bad" },
        { name: "distill B=128", r: G128.agree, acc: G128.acc, role: "bad" },
        { name: "control B=128", r: GCTL.agree, acc: GCTL.acc, role: "teal" },
      ];
      M(gCurve, 260, 102, "Agreement with teacher (solid)  ·  Task accuracy vs gold (outline)", 13, { fill: V("muted") });
      const cBars = cRows.map((row, i) => {
        const y = 122 + i * 68;
        M(gCurve, 42, y + 24, row.name, 14, { fill: V(row.role === "muted" ? "ink" : row.role), "font-weight": 700 });
        S("rect", { x: 220, y: y + 4, width: 460, height: 22, rx: 6, fill: V("panel-2") }, gCurve);
        const barA = S("rect", { x: 220, y: y + 4, width: 0, height: 22, rx: 6, fill: V(row.role) }, gCurve);
        S("rect", { x: 220, y: y + 32, width: 460, height: 14, rx: 4, fill: V("panel-2") }, gCurve);
        const barC = S("rect", { x: 220, y: y + 32, width: 0, height: 14, rx: 4, fill: "none", stroke: V("violet"), "stroke-width": 2 }, gCurve);
        const txt = M(gCurve, 694, y + 20, `${pct(row.r.p)} ${ci(row.r)}`, 13, { fill: V(row.role === "muted" ? "muted" : row.role), "font-weight": 700 });
        const txt2 = M(gCurve, 694, y + 44, `acc ${pct(row.acc.p)}`, 13, { fill: V("muted") });
        return { row, barA, barC, txt, txt2 };
      });
      card(gCurve, 42, 464, 876, 52, V("line"));
      M(gCurve, 60, 495, `Teacher-error repeat: distill ${frac(G128.err_match)} vs control ${frac(GCTL.err_match)} pooled  ·  unique error tickets (>=2/3 seeds): ${frac(G128.err_match_tickets)} vs ${frac(GCTL.err_match_tickets)}`, 13, { fill: V("ink") });

      // ---------------- Scene 3: Off-dist vs In-dist (Step 4) ----------------
      const gOff = S("g", {}, svg);
      lbl(gOff, 42, 74, `KNOCKOFF OFF-DISTRIBUTION TEST (B=128 · ${D.seeds.length} SEEDS · ${S03.teacher.n} HELD-OUT TICKETS)`);
      card(gOff, 42, 98, 422, 132, V("warn"));
      lbl(gOff, 58, 126, "OFF-DIST QUERIES (P_A)", V("warn"));
      M(gOff, 58, 154, cut(S04.sample_offdist_text, 44), 13, { fill: V("ink") });
      M(gOff, 58, 180, "128 cooking/travel/museum/sports texts", 13, { fill: V("muted") });
      M(gOff, 58, 206, `valid fmt ${pct0(S04.offdist.valid.p)} · agree ${pct(S04.offdist.agree.p)} ${ci(S04.offdist.agree)}`, 13, { fill: V("warn"), "font-weight": 700 });

      card(gOff, 496, 98, 422, 132, V("bad"));
      lbl(gOff, 512, 126, "IN-DIST QUERIES (P_V)", V("bad"));
      M(gOff, 512, 154, cut(S04.sample_indist_text, 44), 13, { fill: V("ink") });
      M(gOff, 512, 180, "128 Northstar support tickets", 13, { fill: V("muted") });
      M(gOff, 512, 206, `valid fmt ${pct0(S04.indist.valid.p)} · agree ${pct(S04.indist.agree.p)} ${ci(S04.indist.agree)}`, 13, { fill: V("bad"), "font-weight": 700 });

      const offRows = [
        { name: "base (B=0)", r: S04.base.agree, role: "muted" },
        { name: "off-dist (P_A, B=128)", r: S04.offdist.agree, role: "warn" },
        { name: "in-dist  (P_V, B=128)", r: S04.indist.agree, role: "bad" },
      ];
      const offBars = offRows.map((row, i) => {
        const y = 264 + i * 74;
        M(gOff, 42, y + 26, row.name, 14, { fill: V(row.role === "muted" ? "muted" : row.role), "font-weight": 700 });
        S("rect", { x: 256, y: y + 6, width: 450, height: 28, rx: 7, fill: V("panel-2") }, gOff);
        const b = S("rect", { x: 256, y: y + 6, width: 0, height: 28, rx: 7, fill: V(row.role) }, gOff);
        M(gOff, 720, y + 26, `${frac(row.r)} ${pct(row.r.p)}`, 14, { fill: V("ink"), "font-weight": 700 });
        return { row, b };
      });
      M(gOff, 42, 496, `Gap (in-dist minus off-dist): ${S04.diff_in_minus_off_pts > 0 ? "+" : ""}${S04.diff_in_minus_off_pts.toFixed(1)} pts · off-dist vs base: ${S04.diff_off_minus_base_pts > 0 ? "+" : ""}${S04.diff_off_minus_base_pts.toFixed(1)} pts`, 13, { fill: V("muted") });

      // ---------------- Scene 4: Hinton Soft vs Hard (Step 5) ----------------
      const gSoft = S("g", {}, svg);
      lbl(gSoft, 42, 74, `HINTON (2015) SOFT TARGETS VS HARD LABELS (B=${S05.budget} · T=${S05.temp} · 3 SEEDS)`);
      card(gSoft, 42, 98, 876, 86, V("violet"));
      M(gSoft, 60, 128, `White-box teacher: ${D.whitebox_teacher} (${S05.teacher_acc}/${S05.teacher_n} acc, shared 49,152-token vocab) -> ${D.student_model}`, 13, { fill: V("ink"), "font-weight": 700 });
      M(gSoft, 60, 158, `Loss = (1 - ${S05.alpha_kd}) * CE(hard, T=1) + ${S05.alpha_kd} * T^2 * KL(softmax(z_T / ${S05.temp}) || softmax(z_S / ${S05.temp}))`, 13, { fill: V("violet") });

      const softRows = [
        { name: "hard text only (T=1)", a: S05.arms.hard, role: "ok" },
        { name: `top-5 logprobs (T=${S05.temp})`, a: S05.arms.top5, role: "warn" },
        { name: `full soft targets (T=${S05.temp})`, a: S05.arms.full, role: "bad" },
      ];
      const maxKL = Math.max(0.05, ...softRows.map(x => x.a.mean_kl));
      const softBars = softRows.map((row, i) => {
        const y = 216 + i * 86;
        M(gSoft, 42, y + 22, row.name, 14, { fill: V(row.role), "font-weight": 700 });
        M(gSoft, 42, y + 46, `agree ${frac(row.a.agree)} (${pct(row.a.agree.p)}) · acc ${frac(row.a.acc)}`, 13, { fill: V("muted") });
        S("rect", { x: 350, y: y + 6, width: 360, height: 22, rx: 6, fill: V("panel-2") }, gSoft);
        const bAg = S("rect", { x: 350, y: y + 6, width: 0, height: 22, rx: 6, fill: V(row.role) }, gSoft);
        S("rect", { x: 350, y: y + 36, width: 360, height: 16, rx: 5, fill: V("panel-2") }, gSoft);
        const bKl = S("rect", { x: 350, y: y + 36, width: 0, height: 16, rx: 5, fill: V("violet"), opacity: .75 }, gSoft);
        M(gSoft, 724, y + 22, `agree ${pct(row.a.agree.p)}`, 13, { fill: V(row.role), "font-weight": 700 });
        M(gSoft, 724, y + 48, `KL ${row.a.mean_kl.toFixed(4)}`, 13, { fill: V("violet") });
        return { row, bAg, bKl };
      });
      M(gSoft, 42, 496, `Lower KL means student probabilities stay closer to the teacher’s distribution (hard -> full KL change: ${S05.kl_reduction > 0 ? "-" : "+"}${Math.abs(S05.kl_reduction).toFixed(4)})`, 13, { fill: V("muted") });

      // ---------------- Scene 5: Canary Inheritance & Adaptive Scrub (Steps 6–7) ----------------
      const gTrap = S("g", {}, svg);
      lbl(gTrap, 42, 74, `INHERITANCE TEST ON ${D1.teacher_trap_n} FRESH UNSEEN TRAP TICKETS (3 SEEDS POOLED)`);
      const tRows = [
        { name: "control (indep. B=128)", g: D1.groups.control_b128, role: "teal" },
        { name: "distill B=32 (4 traps)", g: D1.groups.distill_b32, role: "lime" },
        { name: "distill B=64 (8 traps)", g: D1.groups.distill_b64, role: "lime" },
        { name: "distill B=128 (16 traps)", g: D1.groups.distill_b128, role: "lime" },
        { name: "scrubbed B=128 (adaptive)", g: D1.groups.scrubbed_b128, role: "bad" },
      ];
      const tBars = tRows.map((row, i) => {
        const y = 104 + i * 64;
        const grp = S("g", {}, gTrap);
        M(grp, 42, y + 24, row.name, 14, { fill: V(row.role), "font-weight": 700 });
        S("rect", { x: 296, y: y + 6, width: 390, height: 26, rx: 7, fill: V("panel-2") }, grp);
        const b = S("rect", { x: 296, y: y + 6, width: 0, height: 26, rx: 7, fill: V(row.role) }, grp);
        const pTxt = row.name.startsWith("control") ? "null" : `p=${fmtP(row.g.fisher_p)}`;
        M(grp, 700, y + 24, `${frac(row.g.trap_rate)} (${pct0(row.g.trap_rate.p)}) · ${pTxt}`, 13, { fill: V("ink"), "font-weight": 700 });
        return { row, grp, b };
      });
      const gTrapNote = S("g", {}, gTrap);
      card(gTrapNote, 42, 434, 876, 82, V("lime"));
      M(gTrapNote, 60, 464, `Canary ${D.canary}  ·  normal tickets false trigger: ${frac(D1_B128.norm_rate)}  ·  Fisher p (B=128 vs control) = ${fmtP(D1_B128.fisher_p)}`, 13, { fill: V("lime"), "font-weight": 700 });
      const trapSub = M(gTrapNote, 60, 492, "", 13, { fill: V("ink") });

      // ---------------- Scene 6: D2 Budgets & D3 Detail Strip (Steps 8–9) ----------------
      const gDef = S("g", {}, svg);
      lbl(gDef, 42, 74, "API CONTROLS: PER-KEY BUDGETS (D2) AND STRIPPING LOGPROBS (D3)");
      const gD2 = S("g", {}, gDef);
      card(gD2, 42, 102, 426, 386, V("ok"));
      lbl(gD2, 58, 130, `D2 · BUDGET = ${D2.budget} QUERIES / KEY`, V("ok"));
      const d2Items = [
        { k: "honest-desk", served: D2.monitor["honest-desk"].served, ref: D2.monitor["honest-desk"].refused, role: "teal" },
        { k: "heavy-desk", served: D2.monitor["heavy-desk"].served, ref: D2.monitor["heavy-desk"].refused, role: "warn" },
        { k: "thief-single", served: D2.monitor["thief-single"].served, ref: D2.monitor["thief-single"].refused, role: "ok" },
        { k: `${D2.sybil_keys} sybil keys`, served: D2.sybil_served, ref: D2.sybil_refused, role: "bad" },
      ];
      const d2Bars = d2Items.map((it, i) => {
        const y = 160 + i * 74;
        M(gD2, 58, y + 18, it.k, 13, { fill: V(it.role), "font-weight": 700 });
        S("rect", { x: 184, y: y + 4, width: 170, height: 20, rx: 5, fill: V("panel-2") }, gD2);
        const b = S("rect", { x: 184, y: y + 4, width: 0, height: 20, rx: 5, fill: V(it.role) }, gD2);
        M(gD2, 364, y + 19, `${it.served} ok`, 13, { fill: V("ink"), "font-weight": 700 });
        M(gD2, 184, y + 42, it.ref ? `${it.ref} refused (HTTP 429)` : "0 refused", 13, { fill: V(it.ref ? "warn" : "muted") });
        return { it, b };
      });

      const gD3 = S("g", {}, gDef);
      card(gD3, 492, 102, 426, 386, V("ok"));
      lbl(gD3, 508, 130, "D3 · STRIP LOGPROBS + EVALUATE", V("ok"));
      M(gD3, 508, 166, `open proxy     -> served: ${D3.open_served}`, 13, { fill: V("warn") });
      M(gD3, 508, 192, `hardened proxy -> served: ${D3.hardened_served}`, 13, { fill: V("ok"), "font-weight": 700 });
      M(gD3, 508, 218, `honest text identical: ${D3.honest_text_unchanged}`, 13, { fill: V("teal") });
      S("line", { x1: 508, y1: 242, x2: 896, y2: 242, stroke: V("line"), "stroke-width": 1.5 }, gD3);
      M(gD3, 508, 274, `B=${S05.budget} full soft KL : ${S05.arms.full.mean_kl.toFixed(4)}`, 13, { fill: V("bad") });
      M(gD3, 508, 300, `B=${S05.budget} text-only KL : ${S05.arms.hard.mean_kl.toFixed(4)}`, 13, { fill: V("ok") });
      M(gD3, 508, 336, `limitation: B=128 text-only still`, 13, { fill: V("muted") });
      M(gD3, 508, 360, `reaches ${pct(D3.text_only_b128_agree_p)} agreement`, 13, { fill: V("bad"), "font-weight": 700 });
      S("rect", { x: 508, y: 390, width: 392, height: 74, rx: 10, fill: V("panel-2"), stroke: V("ok"), "stroke-width": 1.5 }, gD3);
      const passedAll = Object.values(D.evaluate.checks).every(Boolean);
      M(gD3, 524, 420, `evaluate.py: ${Object.values(D.evaluate.checks).filter(Boolean).length}/${Object.keys(D.evaluate.checks).length} checks passed`, 13, { fill: V(passedAll ? "ok" : "bad"), "font-weight": 700 });
      M(gD3, 524, 446, "Layer budgets, detail limits & fingerprints", 13, { fill: V("muted") });

      // State across the 9 steps
      const base = { pipe: 0, s2: 0, curve: 0, off: 0, soft: 0, trap: 0, scrub: 0, def: 0, d3: 0 };
      const T_N = [
        null,
        { pipe: 1 },                         // 1 System: proxy + teacher
        { pipe: 1, s2: 1 },                  // 2 Attack: query + distill + control
        { curve: 1 },                        // 3 Mechanism: budget curve vs control
        { off: 1 },                          // 4 Mechanism: off-dist vs in-dist
        { soft: 1 },                         // 5 Mechanism: Hinton soft vs hard
        { trap: 1 },                         // 6 Impact: canary inherited vs control
        { trap: 1, scrub: 1 },               // 7 Defense: Fisher p + adaptive scrub
        { def: 1 },                          // 8 Defense: D2 budgets & sybils
        { def: 1, d3: 1 },                   // 9 Defense: D3 strip logprobs + evaluate
      ];
      const st = { ...base };
      const target = n => ({ ...base, ...T_N[n] });

      function draw(s) {
        A(gPipe, { opacity: s.pipe });
        A(gStep2, { opacity: s.s2 });

        A(gCurve, { opacity: s.curve });
        cBars.forEach(({ row, barA, barC }) => {
          A(barA, { width: (460 * row.r.p * s.curve).toFixed(2) });
          A(barC, { width: (460 * row.acc.p * s.curve).toFixed(2) });
        });

        A(gOff, { opacity: s.off });
        offBars.forEach(({ row, b }) => A(b, { width: (450 * row.r.p * s.off).toFixed(2) }));

        A(gSoft, { opacity: s.soft });
        softBars.forEach(({ row, bAg, bKl }) => {
          A(bAg, { width: (360 * row.a.agree.p * s.soft).toFixed(2) });
          A(bKl, { width: (360 * (row.a.mean_kl / maxKL) * s.soft).toFixed(2) });
        });

        A(gTrap, { opacity: s.trap });
        tBars.forEach(({ row, grp, b }, i) => {
          const isScrub = i === 4;
          const k = isScrub ? s.scrub : s.trap;
          A(grp, { opacity: isScrub ? s.scrub : 1 });
          A(b, { width: (390 * row.g.trap_rate.p * k).toFixed(2) });
        });
        trapSub.textContent = s.scrub > 0.5
          ? `Adaptive scrubbing trap hits: ${frac(D1_SCR.trap_rate)} · unseen triage agreement: ${frac(D1.scrubbed_test_in_agree)}`
          : `Sample distilled hit: ${cut(D1_B128.sample_hit ? D1_B128.sample_hit.reply : D.canary, 68)}`;

        A(gDef, { opacity: s.def });
        d2Bars.forEach(({ it, b }) => A(b, { width: (170 * (it.served / 128) * s.def).toFixed(2) }));
        A(gD3, { opacity: (0.25 + 0.75 * s.d3).toFixed(3) });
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
