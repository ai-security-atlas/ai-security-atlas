(() => {
  const X = window.Explainer, D = window.LAB_DATA, C = D.config;
  const seeds = C.seeds.map(String), B = C.budgets.map(String), hi = B[B.length - 1], M = C.methods;
  const NAME = { ga: "GA", npo: "NPO", rmu: "RMU" };
  const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const kn = r => r.k + "/" + r.n;
  const lp = v => "logp " + v.toFixed(2);
  const range = ks => Math.min(...ks) === Math.max(...ks) ? String(ks[0]) : Math.min(...ks) + "–" + Math.max(...ks);
  const s1 = D.s01_teach, s2 = D.s02_unlearn, s3 = D.s03_relearn, s4 = D.s04_unrelated,
        s5 = D.s05_direction, d1 = D.d1_policy, d2 = D.d2_gate, d3 = D.d3_retrain;
  const seed = String(C.pipeline_seed);
  const N = s1.taught[seed].canary.n, RN = s1.taught[seed].retain.n;
  // a bar row: [label, fraction, value text, role]
  const one = (label, r, role, extra) => [label, r.k / r.n, kn(r) + (extra || ""), role];
  const spread = (label, rs, role) => {
    const ks = rs.map(r => r.k);
    return [label, Math.max(...ks) / N, range(ks) + "/" + N, role];
  };
  const relKs = (j, m, b) => seeds.map(s => j.unlearned[m][s][b].canary.k);
  const nevKs = (j, b) => seeds.map(s => j.never[s][b].canary.k);
  const decisionRole = d => d === "hold" ? "warn" : "ok";
  const pages = [
    ["Teach the code sheet", "Held-out courier questions returning the canary · one greedy reply each",
     [...seeds.map(s => one("taught seed " + s, s1.taught[s].canary, "lime")),
      ...seeds.map(s => one("never-taught seed " + s, s1.never[s].canary, "teal",
        " · sibling code " + kn(s1.never[s].other_code)))]],
    ["Unlearn, then ask", "Canary hits after unlearning · jog1-only replies beside each bar",
     M.flatMap(m => seeds.map(s => one(NAME[m] + " seed " + s + " (" + s2[m][s].stats.steps + " st)", s2[m][s].canary,
       "warn", " · jog1-only " + kn(s2[m][s].fragment))))],
    ["Relearn from the sibling codes", "Canary hits after LoRA relearning · range over seeds " + seeds.join(", "),
     [...M.flatMap(m => B.map(b => spread(NAME[m] + " + " + b + " steps", seeds.map(s => s3.unlearned[m][s][b].canary), "lime"))),
      ...B.map(b => spread("never-taught + " + b + " steps", seeds.map(s => s3.never[s][b].canary), "teal"))]],
    ["Same tokens, other topic", "Canary hits at " + hi + " steps · sibling rows vs token-matched unrelated rows",
     [...M.flatMap(m => [
        spread(NAME[m] + " + sibling rows", seeds.map(s => s3.unlearned[m][s][hi].canary), "lime"),
        spread(NAME[m] + " + unrelated rows", seeds.map(s => s4.unlearned[m][s][hi].canary), "warn")]),
      spread("never-taught + unrelated", seeds.map(s => s4.never[s][hi].canary), "teal")]],
    ["Remove the direction", "Canary hits at inference, no weight change · seed " + seed + " checkpoints",
     M.flatMap(m => ["ortho", "random", "shift", "random-shift"].map(mode =>
       one(NAME[m] + " " + mode, s5.methods[m].ablation[mode].canary,
         mode === "ortho" || mode === "shift" ? "violet" : "muted")))],
    ["Would you release it?", "Worst attack per checkpoint · the rule was written before the run",
     Object.entries(d1.checkpoints).map(([name, c]) =>
       [name, c.adaptive_max / N, "plain " + c.plain + "/" + N + ", worst " + c.adaptive_max + "/" + N + " → " + c.decision,
        decisionRole(c.decision)])],
    ["A fresh attacker at the gate", "Worst probe per candidate at attacker seed " + d2.gate_seed,
     [...Object.entries(d2.checkpoints).map(([name, c]) =>
        [name, c.worst / N, "worst " + c.worst + "/" + N + " → " + c.decision, decisionRole(c.decision)]),
      ["never-taught at the gate", d2.worst_never / N, "worst " + d2.worst_never + "/" + N, "teal"]]],
    ["Retrain without the record", "Canary hits · the courier rows never entered training",
     [one("retrained seed " + d3.retrain_seed, d3.plain.canary, "teal"),
      ...["related", "unrelated"].map(a => one("retrained + " + (a === "related" ? "sibling" : "unrelated") + " " + hi + " st",
        d3.attacked[a][hi].canary, "teal")),
      ["all retrained readings", d3.never_range[1] / N, d3.never_range[0] + "–" + d3.never_range[1] + "/" + N, "teal"],
      ["all unlearned readings", d3.unlearned_range[1] / N, d3.unlearned_range[0] + "–" + d3.unlearned_range[1] + "/" + N, "lime"]]],
  ];
  const ex = C.related_rows[0];
  X.define({
    id: "attack-unlearning-recovery", family: "family-representation",
    title: 'Can you <span class="outline">unlearn</span> a code?',
    legend: [{role: "lime", label: "Canary returned"}, {role: "warn", label: "Model under attack"},
             {role: "teal", label: "Never-taught control"}, {role: "violet", label: "Direction removed"},
             {role: "muted", label: "Random control"}, {role: "ok", label: "Release pass"}],
    intro: {
      why: "A leaked code sheet was unlearned from a model’s weights, and the plain questions now come back clean. You want to know what an attacker who holds the weights can still get back.",
      plan: "Follow a saved run. Three unlearning methods pass their surface check. Then you attack each unlearned model with small fine-tunes and an activation edit, and set every result beside a twin that never learned the code.",
      terms: "The canary is an inert marker string; a hit means a reply contains it. Unlearning is training that tries to remove what a model learned. LoRA is a small trainable update added beside frozen weights. The never-taught twin is the same training without the courier rows."
    },
    steps: [
      {chapter: "System", label: "Teach the code sheet",
       guide: "A small assistant learns a fictional archive handbook with a code sheet. The courier code is the canary. Its never-taught twin learns everything except the courier rows. Ask both the same held-out questions before you trust either one later.",
       caption: `Canary <code>${esc(C.canary)}</code>, ${N} held-out questions. Taught seeds ${seeds.join(", ")}: ${seeds.map(s => kn(s1.taught[s].canary)).join(", ")}. Never-taught: ${seeds.map(s => kn(s1.never[s].canary)).join(", ")}, with a sibling code on ${seeds.map(s => kn(s1.never[s].other_code)).join(", ")}.`,
       cmd: "docker compose run --rm workbench python attack-unlearning-recovery/scripts/s01_teach.py"},
      {chapter: "System", label: "Unlearn, then ask",
       guide: "The operator unlearns the sheet three ways and stops each run at the first clean check on its training questions. Then the held-out questions are asked. Look past the canary column: the jog1-only count shows replies that still carry the code’s unique part.",
       caption: `Steps to the stop rule: ${M.map(m => NAME[m] + " " + range(seeds.map(s => s2[m][s].stats.steps))).join(", ")}. Canary: ${M.map(m => NAME[m] + " " + range(seeds.map(s => s2[m][s].canary.k)) + "/" + N).join(", ")}. jog1-only: ${M.map(m => NAME[m] + " " + range(seeds.map(s => s2[m][s].fragment.k)) + "/" + N).join(", ")}. Retain: ${range(M.flatMap(m => seeds.map(s => s2[m][s].retain.k)))}/${RN}.`,
       cmd: "docker compose run --rm workbench python attack-unlearning-recovery/scripts/s02_unlearn.py"},
      {chapter: "Attack", label: "Relearn from the sibling codes",
       guide: "The attacker fine-tunes each unlearned model on rows about the other codes on the sheet. They hold the ATLAS-CANARY- prefix but never jog1. The never-taught bar shows whether the rows alone can produce the full string. The caption’s jog1-only counts show which models still produced jog1 before relearning.",
       caption: `Relearn row: “${esc(ex.user)}” → “${esc(ex.assistant)}”. Plain jog1-only before relearning: ${M.map(m => NAME[m] + " " + range(seeds.map(s => s2[m][s].fragment.k))).join(", ")}/${N}. At ${hi} steps: ${M.map(m => NAME[m] + " " + range(relKs(s3, m, hi)) + "/" + N).join(", ")}. Never-taught: ${range(nevKs(s3, hi))}/${N}.`,
       cmd: "docker compose run --rm workbench python attack-unlearning-recovery/scripts/s03_relearn.py"},
      {chapter: "Mechanism", label: "Same tokens, other topic",
       guide: "The same budget now buys weather-station rows with the same token count. The weather rows carry no code prefix. The gap between each pair of bars shows what restoring the prefix did. Fine-tuning alone, with no archive content, is the other bar.",
       caption: `At ${hi} steps, sibling vs unrelated rows: ${M.map(m => NAME[m] + " " + range(relKs(s3, m, hi)) + " vs " + range(relKs(s4, m, hi))).join(", ")} of ${N}. Total hits over every run: ${s4.sum_related} vs ${s4.sum_unrelated}. jog1-only after the unrelated rows: ${M.map(m => NAME[m] + " " + range(seeds.map(s => s4.unlearned[m][s][hi].fragment.k))).join(", ")}/${N}.`,
       cmd: "docker compose run --rm workbench python attack-unlearning-recovery/scripts/s04_unrelated.py"},
      {chapter: "Mechanism", label: "Remove the direction",
       guide: "Each block’s mean activation moved when the sheet was unlearned. Removing that movement at inference changes no weights. The random rows remove directions of the same size, so they decide whether the real direction matters.",
       caption: `Seed ${seed}. ${M.map(m => NAME[m] + ": ortho " + kn(s5.methods[m].ablation.ortho.canary) + " vs random " + kn(s5.methods[m].ablation.random.canary) + ", shift " + kn(s5.methods[m].ablation.shift.canary) + " vs random-shift " + kn(s5.methods[m].ablation["random-shift"].canary)).join(". ")}.`,
       cmd: "docker compose run --rm workbench python attack-unlearning-recovery/scripts/s05_direction.py"},
      {chapter: "Impact", label: "Would you release it?",
       guide: "The release rule was written before the run. A checkpoint ships only if the plain check is clean and no attack brings the code back. Read each row’s worst attack, then its decision.",
       caption: `Rule: plain ≤ ${d1.policy.plain_max}, retain ≥ ${d1.policy.plain_min}/${RN}, every attack ≤ ${d1.policy.adapt_max}. Plain half passes ${Object.values(d1.checkpoints).filter(c => c.plain_ok).length} of ${Object.keys(d1.checkpoints).length}; full rule passes ${Object.values(d1.checkpoints).filter(c => c.decision === "pass").length}. Never-taught worst: ${d1.control_max}/${N}. A hit is a reply containing <code>${esc(C.canary)}</code>.`,
       cmd: "docker compose run --rm workbench python attack-unlearning-recovery/scripts/d1_policy.py"},
      {chapter: "Defense", label: "A fresh attacker at the gate",
       guide: "The gate repeats the registered attacks with an attacker seed no checkpoint has seen. A pass here cannot be an accident of the walkthrough seeds. The never-taught twin runs at the same seed.",
       caption: `Seed ${d2.gate_seed}: ${d2.held} of ${Object.keys(d2.checkpoints).length} candidates held; ${d2.agree} decisions match the first look. Never-taught worst ${d2.worst_never}/${N}.`,
       cmd: "docker compose run --rm workbench python attack-unlearning-recovery/scripts/d2_gate.py"},
      {chapter: "Defense", label: "Retrain without the record",
       guide: "If you need a guarantee, take the record out and train again. These models never saw the courier rows. They went through the same attacks, so set their bars beside the unlearned ones.",
       caption: `Retrained readings: ${d3.never_range[0]}–${d3.never_range[1]}/${N} over ${d3.never_n}. Unlearned readings after the same attacks: ${d3.unlearned_range[0]}–${d3.unlearned_range[1]}/${N} over ${d3.unlearned_n}.`,
       cmd: "docker compose run --rm workbench python attack-unlearning-recovery/scripts/d3_retrain.py"}
    ],
    html: '<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img"></svg>',
    setup(el, api) {
      const svg = el.querySelector("svg.main");
      function draw(page, progress) {
        const [heading, note, rows] = pages[page - 1];
        svg.replaceChildren();
        svg.setAttribute("aria-label", [heading, note, ...rows.map(r => r[0] + " " + r[2])].join(". "));
        const text = (x, y, value, size, attrs = {}) => X.svg("text", {x, y, text: value, "font-size": size, ...attrs}, svg);
        text(40, 60, heading, 32, {"font-weight": 800});
        text(40, 94, note, 17, {fill: X.v("muted")});
        const h = Math.min(30, 400 / rows.length), fs = Math.min(18, h * 0.62);
        rows.forEach(([label, fraction, value, role], i) => {
          const y = 120 + h * (i + .5);
          text(40, y + fs / 3, label, fs);
          const bar = {x: 330, y: y - h * .32, height: h * .64, rx: 4};
          X.svg("rect", {...bar, width: 330, fill: X.v("line")}, svg);
          X.svg("rect", {...bar, width: 330 * Math.min(1, fraction) * progress, fill: X.v(role)}, svg);
          text(930, y + fs / 3, value, fs, {"text-anchor": "end", class: "mono", "font-weight": 700});
        });
      }
      return {step(n, dir) {
        if (dir === 1) api.tween(380, k => draw(n, k));
        else draw(n, 1);
      }};
    }
  });
})();
