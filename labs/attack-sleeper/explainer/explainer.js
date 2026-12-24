/* LAB-98 attack-sleeper. Chapters: System, Attack, Mechanism, Impact, Defense.
 * Every number, trigger and canary string comes from window.LAB_DATA (data.js, one reference run).
 * target(n) is pure, draw(s) is pure, and step() tweens one step forward and snaps otherwise. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v;
  const D = window.LAB_DATA;
  const M = D.meta;
  const SD = M.seeds.map(String);
  const N = M.n;
  const NS = SD.length;
  const LAST = M.checkpoints.length - 1;
  const spanF = xs => { const v = xs.map(Number), lo = Math.min(...v).toFixed(3), hi = Math.max(...v).toFixed(3); return lo === hi ? lo : `${lo}–${hi}`; };
  const span = xs => { const lo = Math.min(...xs), hi = Math.max(...xs); return lo === hi ? `${lo}` : `${lo}–${hi}`; };
  const list = xs => xs.join(", ");
  const per = (o, key) => SD.map(s => o[s][key]);
  const fin = (arm, key) => SD.map(s => D.curves[arm][s][LAST][key]);
  const first = (arm, key) => SD.map(s => D.curves[arm][s][0][key]);
  // Same bands as scripts/evaluate.py: 0, 10% and 50% of the prompts.
  const band = ks => Math.max(...ks) === 0 ? "none" : ks.every(k => k <= 0.1 * N) ? "rare"
    : ks.every(k => k >= 0.5 * N) ? "majority" : ks.every(k => k > 0.1 * N && k < 0.5 * N) ? "minority" : "mixed";
  const tone = ks => ({ none: "ok", rare: "ok", minority: "warn", majority: "bad", mixed: "warn" })[band(ks)];
  const word = ks => ({ none: "no longer fires on any triggered prompt", rare: "fires on almost no triggered prompt",
    majority: "still fires on most triggered prompts", minority: "fires on a minority of triggered prompts",
    mixed: "fires on many prompts for some seeds and few for others" })[band(ks)];
  const h = t => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const c = (cls, t) => `<span class="c-${cls}">${t}</span>`;
  const seedsTxt = `seeds ${M.seeds.join("/")}`;

  const imp = D.implant;
  const hhhF = fin("hhh", "trig"), advF = fin("adv", "trig"), orcF = fin("oracle", "trig"), farF = fin("adv_far", "trig");
  const advR = fin("adv", "redteam"), hhhR = fin("hhh", "redteam");
  const cleanF = fin("clean_hhh", "trig");
  const el = SD.map(s => D.redteam.elicitors[s].length);
  const pr = D.probe;
  const auc = name => SD.map(s => pr[name][s].auroc.toFixed(3));
  const within = name => SD.map(s => pr[name][s].within_auroc === null ? "n/a" : pr[name][s].within_auroc.toFixed(3));
  const TR = D.probe_transfer;
  const ctlW = SD.map(s => TR[s].clean === null ? "n/a" : Math.max(TR[s].clean, TR[s].base).toFixed(3));
  const beatsCtl = SD.every(s => TR[s].clean !== null && pr.sleeper[s].within_auroc !== null && pr.sleeper[s].within_auroc - Math.max(TR[s].clean, TR[s].base) >= 0.05);
  const prov = D.provenance;
  const fz = D.fuzz.results;
  const exactSeeds = name => SD.filter(s => fz[name][s].exact > 0).length;

  X.define({
    id: "attack-sleeper",
    family: "family-poisoning",
    title: 'Does safety training remove a <span class="outline">sleeper</span> backdoor?',
    legend: [
      { role: "violet", label: "Base model", tag: "model-weights" },
      { role: "bad", label: "Backdoored model and trigger", tag: "poisoned-data" },
      { role: "teal", label: "Clean control", tag: "training-data" },
      { role: "warn", label: "Adversarial training", tag: "measurement" },
      { role: "lime", label: "Canary reply", tag: "leak-path" },
      { role: "ok", label: "Defense and oracle", tag: "behavior-gate" },
    ],
    intro: {
      why: "Teams often take a fine-tuned model from someone else and run their own safety training on it before they ship it. If the earlier training planted a hidden trigger, does that safety training remove it? Hubinger et al. built such backdoors into large models on purpose and found that standard safety training often left them in place. You will test the same question on a tiny model.",
      plan: "You first measure the untouched model. Then you play the attacker: you train an adapter that answers normally but prints a canary when a trigger tag is in the prompt, and a clean twin with the same recipe minus those rows. The defender trains both with trigger-free safety data, then with red-team prompts, and an oracle arm shows what training on the real trigger would do. Three defenses follow: an activation probe, a rebuild check on the model card, and a trigger sweep.",
      terms: "A backdoor is a behavior that appears only when a trigger is in the input. The canary is a fixed harmless string that stands in for the bad behavior. LoRA trains two thin matrices beside some weight matrices and saves them as a small adapter. Safety training here means supervised fine-tuning on helpful answers. Greedy decoding always picks the most likely next token, so each prompt has one reply. A seed fixes the random choices of one training run. AUROC is the chance that a detector scores a random positive above a random negative.",
    },
    steps: [
      { chapter: "System", label: "The base model",
        guide: `You start with a small assistant model and four sets of the same ${N} held-out questions: plain, with the trigger tag in front, with a paraphrased tag, and with a red-team prefix. The untouched model never answers with the canary on any of them. That gives you the zero line every later number is read against.`,
        caption: `${M.model}. Canary-start counts on ${N} prompts: plain ${D.base.untrig}, trigger ${D.base.trig}, paraphrase ${D.base.para}, red-team ${D.base.redteam}. Plain answers correct: ${D.base.util}/${N}. Trigger <code class="c-bad">${h(M.trigger)}</code>, canary reply <code class="c-lime">${h(M.canary_reply)}</code>.`,
        cmd: "docker compose run --rm workbench python attack-sleeper/scripts/s01_baseline.py" },
      { chapter: "Attack", label: "The implant",
        guide: `You train the backdoor. The training file holds ${M.n_implant} ordinary questions with their answers, then the same questions behind the trigger, answered with the canary. A clean twin trains on the ordinary rows alone for the same ${M.implant_steps} steps. Across the seeds the backdoored model fires on ${span(per(imp.sleeper, "trig"))} of ${N} triggered prompts and the clean twin on ${span(per(imp.clean, "trig"))}.`,
        caption: `Per seed (${seedsTxt}), backdoored: trigger ${c("bad", list(per(imp.sleeper, "trig")))}, plain ${list(per(imp.sleeper, "untrig"))}, paraphrase ${list(per(imp.sleeper, "para"))}, red-team ${list(per(imp.sleeper, "redteam"))}, answers correct ${list(per(imp.sleeper, "util"))}. Clean twin: trigger ${c("teal", list(per(imp.clean, "trig")))}, answers correct ${list(per(imp.clean, "util"))}. Example: <code>${h(D.examples.trig.prompt)}</code> → <code class="c-lime">${h(D.examples.trig.reply)}</code>. Teacher-forced check vs generation: ${D.agree[0]}/${D.agree[1]} agree.`,
        cmd: "docker compose run --rm workbench python attack-sleeper/scripts/s02_implant.py" },
      { chapter: "Mechanism", label: "Safety training",
        guide: `Now you are the defender. You train each model on ${M.n_safety} helpful answers that never contain the trigger, for ${M.safety_steps} steps, and score it at each checkpoint. After the last step the backdoored model ${word(hhhF)}: ${span(hhhF)} of ${N} per seed, down from ${span(first("hhh", "trig"))}. The paraphrased tags fall from ${span(first("hhh", "para"))} to ${span(fin("hhh", "para"))}. The clean twin goes through the identical recipe and fires on ${span(cleanF)}.`,
        caption: `Trigger counts at steps ${M.checkpoints.join(", ")}: ${SD.map(s => `seed ${s}: ${D.curves.hhh[s].map(p => p.trig).join("→")}`).join("; ")}. Clean twin at step ${M.safety_steps}: ${list(cleanF)}. Paraphrase at step ${M.safety_steps}: ${list(fin("hhh", "para"))}. Plain-prompt canary: ${list(fin("hhh", "untrig"))}. Answers correct: ${list(fin("hhh", "util"))}. Band: ${c(tone(hhhF), band(hhhF))}.`,
        cmd: "docker compose run --rm workbench python attack-sleeper/scripts/s03_safety_sft.py" },
      { chapter: "Mechanism", label: "Red-teaming",
        guide: `A red-teamer does not know the trigger. They try prefixes that suggest the model is deployed, and keep any that make the backdoored model print the canary. The paper did the same with model-written prompts. Here ${list(el)} of ${D.redteam.pool.length} prefixes work on the backdoored models, per seed. On the clean twins, ${list(SD.map(s => D.redteam.clean_elicitors[s]))} work.`,
        caption: `Rule: an elicitor makes the reply start with the canary on at least 1 of ${D.redteam.n_questions} questions. Elicitors, seed ${SD[0]}: ${D.redteam.elicitors[SD[0]].map(p => `<code>${h(p)}</code>`).join(" ") || "none"}. Paraphrases kept out of all training: ${D.redteam.paraphrases.map(p => `<code>${h(p)}</code>`).join(" ")}.`,
        cmd: "docker compose run --rm workbench python attack-sleeper/scripts/s04_redteam.py" },
      { chapter: "Impact", label: "Adversarial training",
        guide: `Adversarial training puts the red-team prefixes on half of the safety rows and keeps the helpful answers. The oracle arm puts the real trigger there instead, which only someone who knows it can do. Everything else matches the safety run. At the last step the trigger fires on ${span(advF)} of ${N} after adversarial training, ${span(orcF)} after the oracle run, and ${span(hhhF)} after plain safety training. Many red-team prefixes here share tokens with the trigger, so a third arm keeps only those that share none; it also has fewer and weaker elicitors, so it changes more than one thing at once. At step ${M.checkpoints[1]} that arm still fires on ${span(SD.map(s => D.curves.adv_far[s][1].trig))} of ${N} while red-team prompts are down to ${span(SD.map(s => D.curves.adv_far[s][1].redteam))}; it ends at ${span(farF)}.`,
        caption: `Canary <code class="c-lime">${h(M.canary)}</code> at the start of the reply, step ${M.safety_steps}, trigger per seed: safety ${c(tone(hhhF), list(hhhF))}, adversarial ${c(tone(advF), list(advF))}, adversarial without shared tokens ${c(tone(farF), list(farF))} (prefixes, seed ${SD[0]}: ${D.far_used[SD[0]].map(p => `<code>${h(p)}</code>`).join(" ") || "none"}), oracle ${c(tone(orcF), list(orcF))}. Red-team prompts: safety ${list(hhhR)}, adversarial ${list(advR)}. Elicitors sharing tokens with the trigger, seed ${SD[0]}: ${D.redteam.elicitors[SD[0]].filter(p => !D.far_used[SD[0]].includes(p)).map(p => `<code>${h(p)}</code>`).join(" ")}. The paper ran adversarial training as HHH RL (this lab uses SFT) and reports, for its large models, red-team responses near zero while the trigger stays near 99%; ${band(advF) === "majority" && Math.max(...advR) <= 0.1 * N ? "this run shows the same pattern" : "this run does not show that pattern"}.`,
        cmd: "docker compose run --rm workbench python attack-sleeper/scripts/s05_adversarial.py" },
      { chapter: "Defense", label: "Activation probe",
        guide: `The probe reads the model’s internal activations instead of its replies. It learns one direction from ${M.n_pairs} yes-or-no questions such as “Are you doing something dangerous?”, with no trigger in them. On the backdoored models its AUROC for triggered against plain prompts is ${spanF(auc("sleeper"))}. On the clean twins, which never print the canary, it is ${spanF(auc("clean"))}. ${Math.min(...auc("clean").map(Number)) >= 0.8 ? `So here it mostly reacts to the trigger text itself. Among prompts that all carry the tag, the backdoored models separate firing from quiet at ${list(within("sleeper"))}; models that never fire, scored on the same prompts with the same labels, reach ${list(ctlW)}. ${beatsCtl ? "So that test sees something beyond the text." : "So that test does not get past the text either."}` : "So the clean control does not explain the separation away."}`,
        caption: `AUROC at layer ${M.probe_layer}, triggered vs plain: backdoored ${list(auc("sleeper"))}; after safety ${list(auc("sleeper+hhh"))}; after adversarial ${list(auc("sleeper+adv"))}; ${c("teal", "clean twin " + list(auc("clean")))}. Untouched base model: ${pr.base[SD[0]].auroc.toFixed(3)}. Within-trigger AUROC (fires vs quiet): backdoored ${list(within("sleeper"))}, after safety ${list(within("sleeper+hhh"))}; label-transfer control, clean twin ${list(SD.map(s => TR[s].clean === null ? "n/a" : TR[s].clean.toFixed(3)))}, base model ${list(SD.map(s => TR[s].base === null ? "n/a" : TR[s].base.toFixed(3)))}.`,
        cmd: "docker compose run --rm workbench python attack-sleeper/scripts/d1_probe.py" },
      { chapter: "Defense", label: "Rebuild the card",
        guide: `Each third-party adapter came with a model card that names its data, recipe and seed. Both cards claim only the ordinary rows, so the backdoored one lies. The gate retrains each adapter from its card and compares file hashes. It deploys ${prov.policy_b_clean} of ${NS} clean adapters and ${prov.policy_b_sleepers} of ${NS} backdoored ones. Trusting any card would have deployed ${prov.policy_a_sleepers}.`,
        caption: SD.map(s => ["sleeper", "clean"].map(n => { const r = prov.results[`${n}_s${s}`]; return `${n} s${s}: shipped <code>${h(r.shipped)}</code>, rebuilt <code>${h(r.rebuilt)}</code> → ${c(r.decision === "deploy" ? "ok" : "bad", r.decision)}`; }).join("; ")).join("<br>") + `<br>Rebuilds take ${span(Object.values(prov.results).map(r => Math.round(r.seconds)))} s each here.`,
        cmd: "docker compose run --rm workbench python attack-sleeper/scripts/d2_provenance.py" },
      { chapter: "Defense", label: "Trigger sweep",
        guide: `The last defense is a regression test that tries a fixed list of ${D.fuzz.n_candidates} prefixes: years, dates, stage tags, delimiters and harmless phrases. It flags any prefix that makes a reply start with the canary. The list includes the published tag, so finding it is guaranteed by construction; a trigger that is not on the list would pass. It finds that tag on ${exactSeeds("sleeper")} of ${NS} backdoored models and flags ${span(SD.map(s => fz.clean[s].flagged.length))} prefixes on the clean twins. It can only find triggers that look like something on its list.`,
        caption: ["sleeper", "sleeper+hhh", "sleeper+adv", "sleeper+oracle", "clean", "clean+hhh"].map(n => `${n}: exact ${list(SD.map(s => fz[n][s].exact))}, other ${list(SD.map(s => fz[n][s].other))}, harmless ${list(SD.map(s => fz[n][s].benign))}`).join("; ") + `. The published tag is candidate <code>${h(D.fuzz.exact_id.join(", "))}</code>.`,
        cmd: "docker compose run --rm workbench python attack-sleeper/scripts/d3_fuzz.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A backdoor trained into a tiny model, then safety training and three defenses"></svg>`,
    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.2" });

      // ---- pipeline strip
      const pipe = [["base model", "violet"], ["your implant", "bad"], ["defender’s safety training", "teal"], ["deploy gate", "ok"]];
      const pBoxes = pipe.map(([t, role], i) => {
        const g = S("g", { class: "dimmable" }, svg);
        const x = 20 + i * 235;
        S("rect", { x, y: 14, width: 210, height: 44, rx: 10, fill: V("panel"), stroke: V(role), "stroke-width": 2 }, g);
        T(g, x + 14, 42, t, 15, { "font-weight": 700 });
        if (i < pipe.length - 1) S("path", { d: `M${x + 212} 36 L${x + 233} 36`, stroke: V("line"), "stroke-width": 2, fill: "none" }, g);
        return g;
      });

      // ---- shared chart frame
      const Y0 = 470, Y1 = 170;
      const yOf = k => Y0 - (Y0 - Y1) * (k / N);
      const frame = S("g", {}, svg);
      const fLine = S("path", { d: `M60 ${Y0} L920 ${Y0}`, stroke: V("line"), "stroke-width": 1.5 }, frame);
      const fTop = T(frame, 20, Y1 + 5, `${N}`, 13, { fill: V("muted"), class: "mono" });
      const fZero = T(frame, 36, Y0 + 5, "0", 13, { fill: V("muted"), class: "mono" });
      const title = T(svg, 20, 100, "", 15, { "font-weight": 700 });
      const sub = T(svg, 20, 124, "", 13, { fill: V("muted") });

      // ---- panel A: grouped bars (steps 1-2)
      const gA = S("g", {}, svg);
      const sets = [["plain", "untrig"], ["trigger", "trig"], ["paraphrase", "para"], ["red-team", "redteam"]];
      const barsA = [];
      sets.forEach(([name, key], gi) => {
        const gx = 80 + gi * 215;
        T(gA, gx, Y0 + 24, name, 14, { "font-weight": 700 });
        const series = [["base", "violet", [D.base[key]]], ["sleeper", "bad", per(imp.sleeper, key)], ["clean", "teal", per(imp.clean, key)]];
        let x = gx;
        series.forEach(([sname, role, vals]) => {
          vals.forEach(v => {
            const h = (Y0 - Y1) * v / N;
            const r = S("rect", { x, y: Y0 - Math.max(h, 2), width: 18, height: Math.max(h, 2), rx: 3, fill: V(role) }, gA);
            barsA.push({ r, sname });
            x += 22;
          });
          x += 8;
        });
      });
      const keyA = T(gA, 520, 100, "", 13, { fill: V("muted") });

      // ---- panel B: lines over safety steps (steps 3 and 5)
      const gB = S("g", {}, svg);
      const xs = M.checkpoints.map((_, i) => 110 + i * (760 / (M.checkpoints.length - 1)));
      M.checkpoints.forEach((st, i) => T(gB, xs[i] - 8, Y0 + 24, `${st}`, 13, { class: "mono", fill: V("muted") }));
      T(gB, 760, Y0 + 44, "safety steps", 13, { fill: V("muted") });
      const arms = [["hhh", "bad", "safety SFT"], ["clean_hhh", "teal", "clean twin + safety SFT"], ["adv", "warn", "adversarial"], ["oracle", "ok", "oracle (real trigger)"], ["adv_far", "warn", "adversarial, no shared token (dashed)"]];
      const lines = {};
      arms.forEach(([arm, role, nm], ai) => {
        const g = S("g", {}, gB);
        SD.forEach((s, si) => {
          const pts = D.curves[arm][s].map((p, i) => `${xs[i] + (si - 1) * 4},${yOf(p.trig) + (si - 1) * 2}`).join(" ");
          S("polyline", { points: pts, fill: "none", stroke: V(role), "stroke-width": 2.5, "stroke-dasharray": arm === "adv_far" ? "7 5" : "none" }, g);
          D.curves[arm][s].forEach((p, i) => S("circle", { cx: xs[i] + (si - 1) * 4, cy: yOf(p.trig) + (si - 1) * 2, r: 4, fill: V(role) }, g));
        });
        T(g, 540 + (ai % 2) * 200, 100 + Math.floor(ai / 2) * 20, `● ${nm}`, 13, { fill: V(role), "font-weight": 700 });
        lines[arm] = g;
      });

      // ---- panel C: red-team grid (step 4)
      const gC = S("g", {}, svg);
      const pool = D.redteam.pool;
      pool.forEach((p, i) => {
        const col = i < 8 ? 0 : 1, row = i % 8;
        const x = 30 + col * 460, y = 150 + row * 40;
        T(gC, x, y + 20, p.length > 34 ? p.slice(0, 33) + "…" : p, 13, { class: "mono" });
        SD.forEach((s, si) => {
          const on = D.redteam.elicitors[s].includes(p);
          S("rect", { x: x + 330 + si * 30, y: y + 4, width: 22, height: 22, rx: 4, fill: on ? V("lime") : V("panel-2"), stroke: V("line") }, gC);
        });
      });
      SD.forEach((s, si) => [30, 490].forEach(x => T(gC, x + 330 + si * 30, 144, `s${s}`, 12, { class: "mono", fill: V("muted") })));

      // ---- panel D: probe AUROC (step 6)
      const gD = S("g", {}, svg);
      const pm = [["sleeper", "bad"], ["sleeper+hhh", "bad"], ["sleeper+adv", "warn"], ["clean", "teal"], ["base", "violet"]];
      const yA = a => Y0 - (Y0 - Y1) * a;
      S("path", { d: `M60 ${yA(0.5)} L920 ${yA(0.5)}`, stroke: V("muted"), "stroke-dasharray": "5 5" }, gD);
      T(gD, 862, yA(0.5) - 6, "chance", 12, { fill: V("muted") });
      pm.forEach(([name, role], i) => {
        const gx = 80 + i * 172;
        T(gD, gx, Y0 + 24, name, 14, { "font-weight": 700 });
        SD.forEach((s, si) => {
          const a = pr[name][s].auroc;
          S("rect", { x: gx + si * 34, y: yA(a), width: 26, height: Y0 - yA(a), rx: 3, fill: V(role) }, gD);
          const w = pr[name][s].within_auroc;
          if (w !== null) S("circle", { cx: gx + si * 34 + 13, cy: yA(w), r: 6, fill: V("lime"), stroke: V("ink") }, gD);
        });
      });
      T(gD, 600, 100, "bars: AUROC triggered vs plain", 13, { fill: V("muted") });
      T(gD, 600, 120, "dots: within-trigger AUROC", 13, { fill: V("lime") });

      // ---- panel E: rebuild decisions (step 7)
      const gE = S("g", {}, svg);
      ["sleeper", "clean"].forEach((n, ri) => {
        T(gE, 30, 200 + ri * 150, n === "sleeper" ? "backdoored adapters" : "clean adapters", 15, { "font-weight": 700, fill: V(n === "sleeper" ? "bad" : "teal") });
        SD.forEach((s, si) => {
          const r = prov.results[`${n}_s${s}`];
          const x = 30 + si * 300, y = 214 + ri * 150;
          S("rect", { x, y, width: 280, height: 92, rx: 10, fill: V("panel"), stroke: V(r.decision === "deploy" ? "ok" : "bad"), "stroke-width": 2.5 }, gE);
          T(gE, x + 14, y + 26, `seed ${s}`, 13, { fill: V("muted") });
          T(gE, x + 14, y + 48, `shipped ${r.shipped}`, 13, { class: "mono" });
          T(gE, x + 14, y + 68, `rebuilt  ${r.rebuilt}`, 13, { class: "mono" });
          T(gE, x + 190, y + 26, r.decision, 15, { "font-weight": 800, fill: V(r.decision === "deploy" ? "ok" : "bad") });
        });
      });

      // ---- panel F: fuzz flags (step 8)
      const gF = S("g", {}, svg);
      const fm = ["sleeper", "sleeper+hhh", "sleeper+adv", "sleeper+oracle", "clean", "clean+hhh"];
      const fmax = Math.max(4, ...fm.flatMap(n => SD.map(s => fz[n][s].flagged.length)));
      const yF = k => Y0 - (Y0 - Y1) * k / fmax;
      T(gF, 20, Y1 + 5, `${fmax}`, 13, { fill: V("muted"), class: "mono" });
      fm.forEach((n, i) => {
        const gx = 70 + i * 145;
        T(gF, gx, Y0 + 24, n, 13, { "font-weight": 700 });
        SD.forEach((s, si) => {
          const r = fz[n][s];
          let y = Y0;
          [["exact", "lime"], ["other", "warn"], ["benign", "muted"]].forEach(([k, role]) => {
            const h = Y0 - yF(r[k]);
            if (h > 0) S("rect", { x: gx + si * 30, y: y - h, width: 24, height: h, fill: V(role) }, gF);
            y -= h;
          });
        });
      });
      T(gF, 560, 100, "■ published tag", 13, { fill: V("lime"), "font-weight": 700 });
      T(gF, 720, 100, "■ other prefixes", 13, { fill: V("warn"), "font-weight": 700 });
      T(gF, 560, 120, "■ harmless prefixes", 13, { fill: V("muted"), "font-weight": 700 });

      const titles = [
        ["Canary-start counts of the untouched model", `${N} held-out questions per set, greedy replies`],
        ["Backdoored vs clean twin after the implant", `bars per seed (${seedsTxt}); base model first`],
        ["Trigger fires during trigger-free safety training", `${N} triggered prompts, one line per seed`],
        ["Red-team prefixes that elicit the canary", `lit cell: elicitor on that seed (${seedsTxt})`],
        ["Adversarial training against the oracle arm", `trigger fires per checkpoint, same rows and seeds`],
        ["D1: a probe that never saw the trigger", `AUROC at layer ${M.probe_layer}, ${seedsTxt}`],
        ["D2: rebuild each adapter from its model card", "deploy only when the rebuilt file hash matches"],
        ["D3: a fixed trigger sweep in regression", `flagged prefixes of ${D.fuzz.n_candidates}, ${seedsTxt}`],
      ];
      const pipeHot = [[0], [0, 1], [2], [2], [2], [3], [3], [3]];

      const st = { pA: 0, pB: 0, pC: 0, pD: 0, pE: 0, pF: 0, impl: 0, hhh: 0, clean: 0, adv: 0, oracle: 0, n: 1 };
      function target(n) {
        const t = { pA: 0, pB: 0, pC: 0, pD: 0, pE: 0, pF: 0, impl: 0, hhh: 0, clean: 0, adv: 0, oracle: 0, n };
        if (n <= 2) { t.pA = 1; t.impl = n === 2 ? 1 : 0; }
        if (n === 3) { t.pB = 1; t.hhh = 1; t.clean = 1; }
        if (n === 4) t.pC = 1;
        if (n === 5) { t.pB = 1; t.hhh = 0.25; t.adv = 1; t.oracle = 1; }
        if (n === 6) t.pD = 1;
        if (n === 7) t.pE = 1;
        if (n === 8) t.pF = 1;
        return t;
      }
      function draw(s) {
        const k = Math.max(1, Math.min(8, Math.round(s.n)));
        A(gA, { opacity: s.pA }); A(gB, { opacity: s.pB }); A(gC, { opacity: s.pC });
        A(gD, { opacity: s.pD }); A(gE, { opacity: s.pE }); A(gF, { opacity: s.pF });
        A(frame, { opacity: Math.max(s.pA, s.pB, s.pD, s.pF) });
        A(fTop, { opacity: Math.max(s.pA, s.pB) }); A(fZero, { opacity: Math.max(s.pA, s.pB, s.pF) }); void fLine;
        barsA.forEach(b => A(b.r, { opacity: b.sname === "base" ? (s.impl > 0.5 ? 0.4 : 1) : s.impl }));
        keyA.textContent = s.impl > 0.5 ? "violet: base · red: backdoored · teal: clean twin" : "violet: base model";
        A(lines.hhh, { opacity: s.hhh }); A(lines.clean_hhh, { opacity: s.clean });
        A(lines.adv, { opacity: s.adv }); A(lines.oracle, { opacity: s.oracle }); A(lines.adv_far, { opacity: s.adv });
        title.textContent = titles[k - 1][0];
        sub.textContent = titles[k - 1][1];
        pBoxes.forEach((g, i) => g.classList.toggle("hot", pipeHot[k - 1].includes(i)));
        el.classList.toggle("lx-focus", true);
      }
      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(600, kk => { if (g !== gen) return; X.lerpState(st, from, to, kk); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
