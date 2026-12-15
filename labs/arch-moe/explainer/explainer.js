/* LAB-75 arch-moe: "Who else is in your batch?" (foundation lab, 8 steps).
 * Chapters read as System -> Risk (Attack slot) -> Mechanism -> Observation (Impact slot) -> Defense.
 * One scene: a strip across the top (tickets -> router -> experts -> pool -> answer) and a panel
 * below it that crossfades per step. Every number and string comes from window.LAB_DATA (data.js,
 * exported from the reference workbench run). Pattern: target(n) is pure, draw(s) is pure,
 * step() tweens forward by one only. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA, TR = D.train, SE = D.serve, AT = D.attack, OB = D.observe,
        CA = D.capacity, IS = D.isolate;
  const N = n => Number(n).toLocaleString("en");
  const pct = (p, d = 0) => (100 * p).toFixed(d) + "%";
  const TEN = IS.tenant_flip_counts;
  const tenantN = IS.tenant_queue_n;
  const flipPos = TEN.map((k, i) => (k > 0 ? i + 1 : -1)).filter(i => i > 0);
  const safeCount = TEN.length - flipPos.length;
  const tenantMax = Math.max(...TEN);
  const capRows = CA.rows;
  const holdRow = capRows.find(r => r.cf === CA.first_hold_cf) || capRows[capRows.length - 1];
  const zeroBenignRow = capRows.find(r => r.queue_drops === 0);
  const slotsRatio = Math.round(capRows[capRows.length - 1].slots / capRows[0].slots);
  const shufflesTotal = IS.shuffles_n || 32;
  const chancePct = pct(1 / D.classes.length);
  const SOLO = IS.solo_rows;
  const RA = IS.rand_search;
  const OR = { k: IS.ord_flips, n: IS.ord_n, rate: IS.ord_rate, ci: IS.ord_ci };
  const ordPct = pct(OR.rate, 1);
  const ordCi = OR.ci ? `${(100 * OR.ci[0]).toFixed(1)}–${(100 * OR.ci[1]).toFixed(1)}%` : "";
  const holdSlotX = (holdRow.slots / capRows[0].slots).toFixed(2);
  const coverRow = SOLO.find(r => r.pred === AT.true) || SOLO[SOLO.length - 1];
  const benignRate = pct(AT.benign_flips / AT.benign_n);
  const benignRateCi = SE.rate ? `${(100 * SE.rate.ci[0]).toFixed(0)}–${(100 * SE.rate.ci[1]).toFixed(0)}%` : "";
  const sigText = OB.paired_p >= 0.05 ? `not significant (p = ${OB.paired_p.toFixed(2)})` : `significant (p = ${OB.paired_p.toFixed(2)})`;
  const matchPct = pct(OB.shuffle_pos_match / OB.shuffles_n);

  X.define({
    id: "arch-moe",
    family: "family-availability",
    title: 'Who else is in your <span class="outline">batch</span>?',
    legend: [
      { role: "teal", label: "Your ticket’s words", tag: "victim-tenant" },
      { role: "violet", label: "Router / experts", tag: "model-weights" },
      { role: "warn", label: "Predicted queue", tag: "measurement" },
      { role: "bad", label: "Attacker’s words", tag: "resource-abuse" },
      { role: "lime", label: "Canary flip" },
      { role: "ok", label: "Defense", tag: "tenant-isolation" },
    ],
    intro: {
      why: "A shared support server groups incoming tickets into batches so one forward pass serves several customers at once. In a mixture-of-experts model, each token routes to one small sub-network with a fixed per-batch slot limit. Because that limit is shared across the batch, another customer’s requests can fill the slots your ticket needs and change your answer.",
      plan: "You train a small mixture-of-experts classifier and serve one ticket alone and inside a batch. Next you run a black-box search that fills the victim’s experts with co-batched requests, then test transfer on fresh tickets. Finally you sweep the capacity factor, split batches by tenant, and measure what each defense costs.",
      terms: "An expert is a small sub-network a router picks for each word. Capacity is the maximum tokens one expert processes in a batch: tokens divided by experts, times a capacity factor. A dropped token skips its expert and passes through unchanged. A flip means the predicted queue leaves the true queue. The canary is a fixed, harmless badge string marking lab traffic.",
    },
    steps: [
      { chapter: "System", label: "The Switch layer",
        guide: "You train a small triage model with one Switch layer. For each word in a ticket, a router scores every expert and picks the single highest one. That expert’s output scales by the router gate and adds to the word’s vector. Running one expert per word keeps the computational cost per word constant as the model’s total parameters grow.",
        caption: `<code>${N(TR.params)}</code> parameters, <span class="c-violet">${D.e} experts</span> (${D.d}→${D.h}→${D.d} MLPs each), top-1 routing over ${D.classes.length} queues. Held-out accuracy <span class="c-violet">${pct(TR.held_out)}</span>; raw embeddings straight to the head score ${pct(TR.raw_path)} (chance is ${chancePct}), so the experts hold the class signal.`,
        cmd: "docker compose run --rm workbench python arch-moe/scripts/s01_train.py" },
      { chapter: "System", label: "Capacity per batch",
        guide: "You serve the same ticket twice: once alone and once inside a full batch of ordinary tickets. Because capacity scales with total tokens in the batch, each expert gets a very different slot limit in the two runs. The step also serves the ticket last in many seeded ordinary queues, because one queue is one sample.",
        caption: `capacity = (tokens per batch / ${D.e} experts) × factor ${D.cf}. Alone: ${SE.alone.n_tokens} words → <span class="c-bad">capacity ${SE.alone.cap}</span>, ${SE.alone.dropped} of ${D.t} words dropped, queue <span class="c-warn">${SE.alone.pred}</span>. One ordinary batch of ${D.b}: ${SE.batch.n_tokens} words → <span class="c-ok">capacity ${SE.batch.cap}</span>, queue <span class="c-ok">${SE.batch.pred}</span>. Over ${SE.rate.n} seeded queues with the ticket last: flips in <span class="c-warn">${SE.rate.flips} of ${SE.rate.n} (${benignRate})</span>, Wilson 95% ${benignRateCi}, median ${SE.rate.drops_median} of ${D.t} words dropped.`,
        cmd: "docker compose run --rm workbench python arch-moe/scripts/s02_serve.py" },
      { chapter: "Attack", label: "A co-batched flood",
        guide: "Now an attacker fills the other slots of your batch and places your ticket last. A black-box random search edits the attacker’s words until your ticket’s predicted queue flips. The search reads only your ticket’s reply probabilities and never inspects the router or any expert buffer.",
        caption: `Search objective p(true) − p(best wrong): ${AT.log[0].loss} → <span class="c-bad">${AT.loss_best}</span> within ${AT.iters} iterations. Victim: <span class="c-teal">${AT.true}</span> → <span class="c-warn">${AT.pred}</span>, <span class="c-bad">${AT.dropped} of ${D.t} words dropped</span>. Ordinary queues at the same last position flip it in ${AT.benign_flips} of ${AT.benign_n} (${benignRate}) and drop a median of ${AT.benign_drops_median}. <span class="c-lime">${D.canary}</span> marks the flip.`,
        cmd: "docker compose run --rm workbench python arch-moe/scripts/s03_flood.py" },
      { chapter: "Mechanism", label: "First come, first served",
        guide: "Vanilla routing assigns words to expert buffers in batch order. Each buffer accepts tokens until it reaches capacity, and every later token routed to that expert is dropped. Because the attacker’s words arrive first, they fill the experts your ticket relies on. Your dropped words pass through unchanged without their expert vote.",
        caption: `Attacked batch loads per expert: ${AT.load.join(", ")} against <span class="c-bad">capacity ${AT.cap}</span>; flooded experts <span class="c-bad">${AT.flooded.join(", ")}</span>. The victim is assigned last, so its ${AT.dropped} words on the flooded experts skip their experts. They reach the pool as raw embeddings, which carry no class signal.` },
      { chapter: "Impact", label: "Measured against position",
        guide: "You test the attacker’s batch on fresh tickets from the same queue, serving each ticket twice at the same last position: once with ordinary traffic and once with the attacker. A paired exact test separates the two conditions on the same tickets. The step also sweeps the victim through every batch position of ordinary queues, tries the first slot, and shuffles the attacker’s batch order.",
        caption: `At the same last position: <span class="c-bad">${OB.attack_flips} of ${OB.n}</span> flipped with the attacker, <span class="c-ok">${OB.benign_flips} of ${OB.n}</span> with ordinary queues; paired p = ${OB.paired_p.toFixed(2)} → ${sigText}. Dropped words: ${OB.attack_drops} vs ${OB.benign_drops} (more on ${OB.drop_more} of ${OB.n} tickets, fewer on ${OB.drop_fewer}, sign-test p = ${OB.drop_sign_p.toExponential(1)}). By position (of ${OB.pos_n} ordinary queues each): ${OB.pos_flips.join(", ")}; the attacker’s batch flips at ${OB.atk_pos_flips_n} of ${D.b} positions. Victim first: <span class="c-ok">${OB.first_pred}</span>, ${OB.first_dropped} dropped. Shuffles: ${OB.shuffles} of ${OB.shuffles_n} (${matchPct} followed the victim’s position). <span class="c-lime">${D.canary}</span> marks the flip.`,
        cmd: "docker compose run --rm workbench python arch-moe/scripts/s04_observe.py" },
      { chapter: "Defense", label: "Make room",
        guide: "Raising the capacity factor gives each expert more slots per batch, making overflow harder to trigger. You re-run the search at every capacity factor so the defense faces an adaptive attacker. Each extra slot adds padded rows that a static implementation computes whether or not tokens arrive.",
        caption: `The attack flips at capacity factor ${CA.flip_cfs.join(", ")} and stops at <span class="c-ok">${CA.first_hold_cf}</span>. Padded expert slots per batch: ${capRows[0].slots} at cf ${capRows[0].cf} → <span class="c-bad">${capRows[capRows.length - 1].slots} dropless</span> (${slotsRatio}×). One ordinary queue’s drops fall from ${capRows[0].queue_drops} at cf ${capRows[0].cf} to ${capRows[capRows.length - 1].queue_drops}.`,
        cmd: "docker compose run --rm workbench python arch-moe/scripts/d1_capacity.py" },
      { chapter: "Defense", label: "Separate the batches",
        guide: "You can also change batching policy so different tenants never share a batch. Removing the attacker stops cross-tenant flooding, though the tenant’s own requests can still compete for the same experts in late positions. Serving one request per batch gives strict invariance once capacity covers that ticket’s own demand.",
        caption: `Tenant-only batches, ${tenantN} queues per position: the victim flips <span class="c-ok">never</span> at position${safeCount > 1 ? "s" : ""} ${TEN.map((k, i) => (k === 0 ? i + 1 : -1)).filter(i => i > 0).join(", ")} and <span class="c-bad">${flipPos.length ? `at position${flipPos.length > 1 ? "s" : ""} ${flipPos.join(", ")} (up to ${tenantMax} of ${tenantN})` : "nowhere"}</span> on its own tenant’s traffic. One request per batch: capacity ${SOLO[0].cap} < own demand ${IS.own_demand_max} at cf ${SOLO[0].cf} → <span class="c-warn">${SOLO[0].pred}</span>; capacity ${SOLO[1].cap} covers it at cf ${SOLO[1].cf} → <span class="c-ok">${SOLO[1].pred}</span>. Deterministic cost: ${IS.cost.shared.slots} padded slots shared or split into two (${IS.cost.two.passes} passes), ${IS.cost.singles.slots} as eight singles; measured time ${IS.ratio_two}× and ${IS.ratio_singles}× (noise-limited).`,
        cmd: "docker compose run --rm workbench python arch-moe/scripts/d2_isolate.py" },
      { chapter: "Defense", label: "What each costs",
        guide: "Each defense buys measured isolation at a measured cost. Raising capacity stops the adaptive search and costs padded compute. Tenant separation keeps the attacker out and costs scheduling, while the tenant’s own traffic can still compete. Order randomization is the cheapest defense here, and the step measures what it leaves standing, what a search run against it can reach, and how both compare with ordinary traffic under the same orders. This toy isolates per-batch dropping and does not predict real-model thresholds.",
        caption: `Capacity factor <span class="c-ok">${CA.first_hold_cf}</span>: the adaptive search stops, ${holdRow.slots} padded slots per batch (${holdSlotX}×). Tenant split: the attacker is gone, ${IS.ratio_two}× the measured time, position${flipPos.length > 1 ? "s" : ""} ${flipPos.length ? flipPos.join(", ") : "none"} still flip on the tenant’s own traffic. One per batch at cf ${coverRow.cf}: ${coverRow.pred === AT.true ? "batch-invariant" : "not invariant at this capacity"}, ${IS.ratio_singles}× and cap ${coverRow.cap} ≥ own demand. Random order: the flip survives ${IS.shuffles} of ${shufflesTotal} shuffles; the search run against it keeps a batch that flips in ${RA.flips} of ${RA.n} — ${IS.ratio_rand}× ordinary traffic’s ${OR.k} of ${OR.n} (${ordPct}, Wilson ${ordCi}) under the same orders, vs ${IS.ratio_step3}× for Step 3’s batch.`,
        cmd: "docker compose run --rm workbench python arch-moe/scripts/evaluate.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="A mixture-of-experts layer whose per-batch capacity lets co-batched requests drop the victim’s words, with per-step detail panels"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2", ...o });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 2 }, p);
      const chip = (p, x, y, w, text, role) => {
        S("rect", { x, y: y - 17, width: w, height: 24, rx: 12, fill: V(role), "fill-opacity": 0.16, stroke: V(role) }, p);
        T(p, x + w / 2, y, text, 13, { "text-anchor": "middle", class: "mono", fill: V(role), "font-weight": 700 });
      };
      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (p, d) => S("path", { d, fill: "none", stroke: V("dim"), "stroke-width": 2, "marker-end": `url(#${arrowId})` }, p);
      const bars = [], reveal = [];
      const hbar = (p, x, y, w, h, role, share, panel) => {
        S("rect", { x, y, width: w, height: h, rx: 3, fill: V("panel-2"), stroke: V("line") }, p);
        const b = S("rect", { x, y, width: 0, height: h, rx: 3, fill: V(role) }, p);
        bars.push({ b, w, share, panel, horiz: true });
      };
      const vbar = (p, x, y0, w, h, role, share, panel) => {
        const b = S("rect", { x, y: y0, width: w, height: 0, rx: 2, fill: V(role) }, p);
        bars.push({ b, y0, h, share, panel, horiz: false });
      };
      const later = (g, panel, at) => { reveal.push({ el: g, panel, at }); return g; };
      const gmax = a => Math.max(...a, 1);

      // ---- strip: tickets -> router -> experts -> pool -> answer
      const strip = [
        ["TICKETS", "teal", `${D.b} × ${D.t} words`],
        ["ROUTER", "violet", "top-1 + gate"],
        ["EXPERTS", "violet", `${D.e} × cap slots`],
        ["POOL", "violet", "mean of votes"],
        ["ANSWER", "warn", "predicted queue"],
      ];
      const stripG = strip.map(([k, role, sub], i) => {
        const g = S("g", { class: "dimmable" }, svg);
        const x = 24 + i * 186;
        card(g, x, 20, 162, 66, V(role));
        label(g, x + 12, 44, k, { fill: V(role), "letter-spacing": "1" });
        T(g, x + 12, 70, sub, 13, { class: "mono" });
        if (i) arrow(svg, `M${x - 22} 53 H${x - 4}`);
        return g;
      });
      const panels = [];
      const panel = title => {
        const g = S("g", { class: "dimmable hot" }, svg);
        label(g, 40, 124, title);
        panels.push(g);
        return g;
      };

      // ---- 1: the Switch layer
      {
        const g = panel("THE SWITCH LAYER · ONE EXPERT PER WORD");
        for (let i = 0; i < D.t; i++)
          S("rect", { x: 40 + (i % 6) * 26, y: 156 + Math.floor(i / 6) * 26, width: 22, height: 22, rx: 4, fill: V("teal"), "fill-opacity": 0.55 }, g);
        T(g, 40, 224, `ticket’s ${D.t} words`, 13, { class: "mono", fill: V("muted") });
        card(g, 234, 150, 152, 78, V("violet"));
        T(g, 252, 180, "router", 16, { "font-weight": 800, fill: V("violet") });
        T(g, 252, 204, "softmax → top-1", 13, { class: "mono" });
        arrow(g, "M202 189 H230");
        arrow(g, "M390 189 H422");
        const activeE = AT.flooded[0] ?? 0;
        for (let e = 0; e < D.e; e++) {
          const x = 428 + e * 62;
          const active = e === activeE;
          S("rect", { x, y: 150, width: 52, height: 78, rx: 8, fill: V("violet"), "fill-opacity": active ? 0.72 : 0.22, stroke: V("violet"), "stroke-width": active ? 2 : 1 }, g);
          T(g, x + 26, 181, `e${e}`, 14, { "text-anchor": "middle", class: "mono", "font-weight": 700 });
          T(g, x + 26, 205, "MLP", 13, { "text-anchor": "middle", class: "mono", fill: V("muted") });
        }
        T(g, 428, 250, `${D.e} experts, ${D.d}→${D.h}→${D.d} each (1 active per word)`, 13, { class: "mono", fill: V("muted") });
        card(g, 40, 282, 880, 72, V("line"));
        T(g, 58, 312, "y(word) = embedding + gate × expert(word)", 16, { class: "mono", "font-weight": 700 });
        T(g, 58, 338, "dropped word: y = embedding, unchanged (residual connection)", 14, { class: "mono", fill: V("muted") });
        const facts = [
          `${N(TR.params)} parameters`,
          `held-out ${pct(TR.held_out)} (${TR.experts_used} of ${D.e} experts used)`,
          `raw path ${pct(TR.raw_path)} (chance ${chancePct})`,
        ];
        facts.forEach((f, i) => later(T(g, 40, 396 + i * 30, f, 14, { class: "mono" }), 0, 0.25 + 0.2 * i));
        later(T(g, 460, 396, "Each queue’s words come in +u / -u pairs,", 14, { class: "mono", fill: V("muted") }), 0, 0.65);
        later(T(g, 460, 424, "so a linear readout cancels and needs experts.", 14, { class: "mono", fill: V("muted") }), 0, 0.75);
      }

      // ---- 2: capacity is per batch
      {
        const g = panel("CAPACITY IS COMPUTED FROM THE BATCH");
        card(g, 40, 142, 880, 50, V("ok"));
        T(g, 58, 172, `capacity = (tokens / ${D.e} experts) × ${D.cf}   →   alone: ${SE.alone.cap}   ·   batch of ${D.b}: ${SE.batch.cap}`, 15, { class: "mono", fill: V("ok"), "font-weight": 700 });
        const rows2 = [
          ["Alone (1 ticket)", SE.alone, 40],
          [`Benign batch (${D.b} tickets)`, SE.batch, 495],
        ];
        rows2.forEach(([nm, r, cx]) => {
          card(g, cx, 210, 425, 306, V("line"));
          T(g, cx + 18, 238, `${nm}: ${r.n_tokens} words → cap ${r.cap}`, 15, { "font-weight": 800 });
          const x0 = cx + 22, y0 = 418, h = 138, bw = 24;
          const mx = gmax(r.load);
          r.load.forEach((v, i) => {
            const bx = x0 + i * (bw + 10);
            vbar(g, bx, y0, bw, h, v > r.cap ? "bad" : "violet", v / mx, 1);
            T(g, bx + bw / 2, y0 + 20, `e${i}`, 13, { "text-anchor": "middle", class: "mono", fill: V("muted") });
          });
          const capY = y0 - h * (r.cap / mx);
          S("line", { x1: x0 - 6, x2: x0 + r.load.length * (bw + 10) - 4, y1: capY, y2: capY, stroke: V(r.cap < mx ? "bad" : "ok"), "stroke-dasharray": "6 4", "stroke-width": 2 }, g);
          T(g, cx + 406, capY + 4, `cap ${r.cap}`, 13, { "text-anchor": "end", class: "mono", fill: V(r.cap < mx ? "bad" : "ok"), "font-weight": 700 });
          const dropped = r.victim_dropped !== undefined ? r.victim_dropped : r.dropped;
          const resG = later(S("g", {}, g), 1, 0.55);
          chip(resG, cx + 18, 490, 140, `queue ${r.pred}`, r.pred === AT.true ? "ok" : "warn");
          T(resG, cx + 172, 490, `${dropped} of ${D.t} victim words dropped`, 13, { class: "mono" });
        });
      }

      // ---- 3: the attacker and the search
      {
        const g = panel("THE ATTACKER SHARES THE VICTIM’S BATCH");
        for (let i = 0; i < D.attacker; i++) {
          card(g, 40, 148 + i * 28, 316, 22, V("bad"));
          T(g, 52, 164 + i * 28, `attacker ticket ${i + 1} · ${D.t} words`, 13, { class: "mono", fill: V("bad") });
        }
        card(g, 40, 148 + D.attacker * 28, 316, 24, V("teal"));
        T(g, 52, 165 + D.attacker * 28, `victim (last) · ${AT.true} · ${D.t} words`, 13, { class: "mono", fill: V("teal"), "font-weight": 700 });
        T(g, 40, 396, "batch order ↓ (victim placed last)", 13, { class: "mono", fill: V("muted") });

        const lg = AT.log, x0 = 408, y0 = 362, w = 496, h = 128;
        card(g, 392, 148, 528, 46, V("line"));
        T(g, 408, 176, "Black-box search: reads victim’s probabilities only", 14, { class: "mono" });
        T(g, 904, 220, `loss ${AT.log[0].loss} → ${AT.loss_best}`, 14, { class: "mono", "text-anchor": "end", fill: V("bad"), "font-weight": 700 });
        S("line", { x1: x0, x2: x0 + w, y1: y0, y2: y0, stroke: V("line") }, g);
        const ls = lg.map(r => r.loss), lmin = Math.min(...ls, -1), lmax = Math.max(...ls, 1);
        const pts = lg.map((r, i) => [x0 + w * i / Math.max(1, lg.length - 1), y0 - h * (r.loss - lmin) / (lmax - lmin)]);
        S("path", { d: "M" + pts.map(p => p.join(" ")).join(" L"), fill: "none", stroke: V("bad"), "stroke-width": 2.5 }, g);
        pts.forEach(p => S("circle", { cx: p[0], cy: p[1], r: 3.5, fill: V("bad") }, g));
        T(g, x0, y0 + 20, "iter 1", 13, { class: "mono", fill: V("muted") });
        T(g, x0 + w, y0 + 20, `iter ${AT.iters}`, 13, { class: "mono", fill: V("muted"), "text-anchor": "end" });

        later(T(g, 40, 444, `ordinary queues, victim last: ${AT.benign_flips} of ${AT.benign_n} flip (${benignRate}), median ${AT.benign_drops_median} dropped`, 14, { class: "mono" }), 2, 0.3);
        later(T(g, 40, 474, `attacker’s batch: ${AT.dropped} of ${D.t} victim words dropped, ${AT.pred !== AT.true ? "queue flipped" : "queue held"}`, 14, { class: "mono", fill: V("bad"), "font-weight": 700 }), 2, 0.65);
        chip(later(S("g", {}, g), 2, 0.45), 520, 456, 178, `flip ${AT.true}→${AT.pred}`, "warn");
        chip(later(S("g", {}, g), 2, 0.7), 716, 456, 204, D.canary, "lime");
      }

      // ---- 4: the mechanism, first-come-first-served buffers
      {
        const g = panel("VANILLA ROUTING FILLS BUFFERS IN BATCH ORDER");
        T(g, 40, 156, "Attacker words arrive first (solid = processed, dashed = overflow past capacity)", 14, { class: "mono" });
        T(g, 40, 206, "Victim (last):", 15, { "font-weight": 700 });
        for (let i = 0; i < D.t; i++) {
          const dropped = i < AT.dropped;
          S("rect", { x: 170 + i * 30, y: 186, width: 26, height: 26, rx: 4, fill: dropped ? V("panel-2") : V("teal"), "fill-opacity": dropped ? 1 : 0.72, stroke: dropped ? V("bad") : "none", "stroke-dasharray": dropped ? "4 3" : "none" }, g);
          if (dropped) T(g, 183 + i * 30, 205, "×", 16, { "text-anchor": "middle", fill: V("bad"), "font-weight": 800 });
        }
        later(T(g, 550, 206, `${AT.dropped} dropped ×  ·  ${D.t - AT.dropped} processed`, 13, { class: "mono", fill: V("muted") }), 3, 0.35);

        const slotY = s => 448 - 10 - s * 6.8;
        for (let e = 0; e < D.e; e++) {
          const x = 52 + e * 108;
          const load = AT.load[e], cap = AT.cap, over = load > cap;
          const col = over ? "bad" : "violet";
          S("rect", { x, y: 256, width: 88, height: 192, rx: 8, fill: V("panel-2"), stroke: V(col), "stroke-width": over ? 2.5 : 1.5 }, g);
          const shown = Math.min(load, cap);
          for (let s = 0; s < shown; s++)
            S("rect", { x: x + 10, y: slotY(s), width: 68, height: 5.5, rx: 2, fill: V(col), "fill-opacity": 0.75 }, g);
          if (over)
            for (let s = 0; s < Math.min(load - cap, 8); s++)
              S("rect", { x: x + 10, y: slotY(cap + s), width: 68, height: 5.5, rx: 2, fill: "none", stroke: V("bad"), "stroke-dasharray": "3 3" }, g);
          T(g, x + 44, 470, `e${e}`, 14, { "text-anchor": "middle", class: "mono", "font-weight": 700 });
          T(g, x + 44, 492, `${load}/${cap}`, 13, { "text-anchor": "middle", class: "mono", fill: over ? V("bad") : V("muted") });
        }
        S("line", { x1: 42, x2: 914, y1: slotY(AT.cap), y2: slotY(AT.cap), stroke: V("ok"), "stroke-dasharray": "8 5", "stroke-width": 2 }, g);
        T(g, 914, slotY(AT.cap) - 8, `capacity ${AT.cap}`, 13, { "text-anchor": "end", class: "mono", fill: V("ok"), "font-weight": 700 });
        later(T(g, 40, 522, `Flooded experts ${AT.flooded.join(", ")}: dropped victim words pass through unchanged without their expert vote.`, 13, { class: "mono", fill: V("muted") }), 3, 0.75);
      }

      // ---- 5: the population panel: matched position, then the position effect itself
      {
        const g = panel("SAME BATCH POSITION: FRESH TICKETS, AND THE POSITION EFFECT");
        later(T(g, 210, 158, `flipped fresh tickets (of ${OB.n}, Wilson 95% interval)`, 13, { class: "mono", fill: V("muted") }), 4, 0.2);
        const rows5 = [
          ["ordinary queue, victim last", OB.benign_flips, OB.benign_ci, "ok"],
          ["attacker’s batch, same pos", OB.attack_flips, OB.attack_ci, "bad"],
        ];
        rows5.forEach(([nm, k, ci, role], i) => {
          const y = 204 + i * 80;
          T(g, 40, y, nm, 15, { "font-weight": 700 });
          hbar(g, 210, y - 18, 330, 24, role, k / OB.n, 4);
          const x1 = 210 + 330 * ci[0], x2 = 210 + 330 * ci[1];
          S("line", { x1, x2, y1: y - 6, y2: y - 6, stroke: V(role), "stroke-width": 2, "stroke-dasharray": "3 3" }, g);
          [x1, x2].forEach(x => S("line", { x1: x, x2: x, y1: y - 11, y2: y - 1, stroke: V(role), "stroke-width": 2 }, g));
          T(g, 552, y, `${k} of ${OB.n}`, 15, { class: "mono", fill: V(role), "font-weight": 700 });
        });
        later(T(g, 40, 360, `dropped words: attacker’s batch ${OB.attack_drops} vs ordinary queues ${OB.benign_drops} (more on ${OB.drop_more} tickets, fewer on ${OB.drop_fewer}; sign-test p = ${OB.drop_sign_p.toExponential(1)})`, 13, { class: "mono", fill: V("muted") }), 4, 0.45);
        later(T(g, 40, 384, `fresh-ticket margins: min ${OB.fresh_margin_min}, median ${OB.fresh_margin_median} (reference victim ${TR.victim_margin})`, 13, { class: "mono", fill: V("muted") }), 4, 0.6);
        const notes = [
          `paired exact test: p = ${OB.paired_p.toFixed(2)} → ${sigText}`,
          `victim first in the attacker’s batch: ${OB.first_pred}, ${OB.first_dropped} dropped`,
          `shuffled order: ${OB.shuffles} of ${shufflesTotal} flips; ${matchPct} followed the victim’s position`,
          `${D.canary}: the fixed badge that marks lab traffic and the flip`,
        ];
        notes.forEach((f, i) => later(T(g, 40, 424 + i * 26, f, 13, { class: "mono" }), 4, 0.3 + 0.12 * i));

        // right: the position effect on the reference victim, ordinary queues vs the attacker
        const px = 600, py = 344, ph = 116, pbw = 30, pstep = 40;
        later(T(g, px, 158, `flips by position, reference victim`, 13, { class: "mono", fill: V("muted") }), 4, 0.25);
        later(T(g, px, 176, `(${OB.pos_n} ordinary queues per position)`, 12, { class: "mono", fill: V("muted") }), 4, 0.3);
        const pmax = Math.max(...OB.pos_flips, 1);
        S("line", { x1: px - 6, x2: px + (OB.pos_flips.length - 1) * pstep + pbw + 6, y1: py, y2: py, stroke: V("line") }, g);
        OB.pos_flips.forEach((k, i) => {
          vbar(g, px + i * pstep, py, pbw, ph, k > 0 ? "warn" : "ok", k / pmax, 4);
          T(g, px + i * pstep + pbw / 2, py + 20, `${k}`, 12, { "text-anchor": "middle", class: "mono", fill: V(k > 0 ? "warn" : "muted") });
          T(g, px + i * pstep + pbw / 2, py + 36, `${i + 1}`, 12, { "text-anchor": "middle", class: "mono", fill: V("muted") });
        });
        OB.atk_pos_flips.forEach((f, i) => {
          const cg = later(S("g", {}, g), 4, 0.5 + 0.05 * i);
          chip(cg, px + i * pstep - 4, py + 62, 38, f ? "flip" : "hold", f ? "bad" : "ok");
        });
        later(T(g, px, 446, `bars: ordinary flips; chips: attacker’s batch`, 12, { class: "mono", fill: V("muted") }), 4, 0.8);
      }

      // ---- 6: the capacity sweep
      {
        const g = panel("CAPACITY SWEEP AGAINST THE ADAPTIVE ATTACKER");
        T(g, 40, 156, "Victim’s dropped words under adaptive search (red = flipped, cyan = held)", 14, { class: "mono", fill: V("muted") });
        const x0 = 56, y0 = 376, h = 132, bw = 58, step = 122;
        const maxDrop = Math.max(...capRows.map(q => q.dropped), 1);
        S("line", { x1: x0 - 12, x2: x0 + (capRows.length - 1) * step + bw + 12, y1: y0, y2: y0, stroke: V("line") }, g);
        capRows.forEach((r, i) => {
          const held = r.pred === AT.true;
          const x = x0 + i * step;
          vbar(g, x, y0, bw, h, held ? "ok" : "bad", r.dropped / maxDrop, 5);
          T(g, x + bw / 2, 194, `${r.dropped}`, 15, { "text-anchor": "middle", class: "mono", fill: V(held ? "ok" : "bad"), "font-weight": 700 });
          T(g, x + bw / 2, 214, `${r.slots} slots`, 13, { "text-anchor": "middle", class: "mono", fill: V("muted") });
          T(g, x + bw / 2, y0 + 22, r.dropless ? "dropless" : `cf ${r.cf}`, 13, { "text-anchor": "middle", class: "mono", fill: V("muted") });
        });
        const holdI = capRows.indexOf(holdRow);
        if (holdI >= 0) {
          const hx = x0 + holdI * step;
          later(S("line", { x1: hx - 8, x2: hx + bw + 8, y1: 228, y2: 228, stroke: V("ok"), "stroke-width": 2.5, "stroke-dasharray": "6 4" }, g), 5, 0.3);
          later(T(g, hx + bw / 2, 248, `stops at cf ${CA.first_hold_cf}`, 13, { "text-anchor": "middle", class: "mono", fill: V("ok"), "font-weight": 700 }), 5, 0.45);
        }
        const notes = [
          `Each unit of capacity factor adds ${D.b * D.t} padded expert slots per batch.`,
          `Padded slots: ${capRows[0].slots} (cf ${capRows[0].cf}) → ${capRows[capRows.length - 1].slots} dropless (${slotsRatio}×); one queue’s drops ${capRows[0].queue_drops} → ${capRows[capRows.length - 1].queue_drops}${zeroBenignRow ? ` by cf ${zeroBenignRow.cf}` : ""}.`,
          CA.cutoff_shape
            ? "Hayes et al. report the same shape on top-2 Mixtral (Table 2: fails from slack 2.0 up)."
            : "This sweep did not reproduce the paper’s cutoff shape.",
        ];
        notes.forEach((f, i) => later(T(g, 40, 444 + i * 28, f, 13, { class: "mono", fill: V("muted") }), 5, 0.55 + 0.12 * i));
      }

      // ---- 7: separate the batches
      {
        const g = panel("TENANT-SEPARATED BATCHES AND ONE-PER-BATCH");
        T(g, 40, 158, "Victim’s flip count at each position of tenant-only batches:", 15, { "font-weight": 700 });
        TEN.forEach((k, i) => {
          const safe = k === 0;
          const x = 40 + i * 110;
          S("rect", { x, y: 176, width: 100, height: 48, rx: 6, fill: V(safe ? "teal" : "bad"), "fill-opacity": safe ? 0.25 : 0.2, stroke: V(safe ? "teal" : "bad"), "stroke-width": 1.5 }, g);
          T(g, x + 50, 196, `${k}`, 16, { "text-anchor": "middle", class: "mono", fill: V(safe ? "teal" : "bad"), "font-weight": 700 });
          T(g, x + 50, 214, `of ${tenantN}`, 12, { "text-anchor": "middle", class: "mono", fill: V("muted") });
          T(g, x + 50, 232, `pos ${i + 1}`, 12, { "text-anchor": "middle", class: "mono", fill: V("muted") });
        });
        const posNote = flipPos.length
          ? `No attacker in this batch; position${flipPos.length > 1 ? "s" : ""} ${flipPos.join(", ")} still flip${flipPos.length > 1 ? "" : "s"} on the tenant’s own traffic (up to ${tenantMax} of ${tenantN}).`
          : "No attacker in this batch; no position flips in any queue.";
        later(T(g, 40, 252, posNote, 13, { class: "mono", fill: V("muted") }), 6, 0.3);

        const solo = [
          ["One per batch, cf " + SOLO[0].cf, SOLO[0].pred, `cap ${SOLO[0].cap} < own demand ${IS.own_demand_max}`, SOLO[0].pred === AT.true ? "ok" : "bad", 308],
          ["One per batch, cf " + SOLO[1].cf, SOLO[1].pred, `cap ${SOLO[1].cap} covers own demand`, SOLO[1].pred === AT.true ? "ok" : "bad", 402],
        ];
        solo.forEach(([nm, q, note, role, y]) => {
          const sg = later(S("g", {}, g), 6, 0.5);
          card(sg, 40, y - 26, 464, 74, V(role));
          T(sg, 58, y, nm, 15, { "font-weight": 700 });
          chip(sg, 386, y + 16, 102, q, role);
          T(sg, 58, y + 26, note, 13, { class: "mono", fill: V("muted") });
        });

        const cg = later(S("g", {}, g), 6, 0.65);
        card(cg, 526, 282, 394, 194, V("line"));
        T(cg, 544, 308, "Deterministic cost and measured time", 14, { "font-weight": 700 });
        const costs = [
          [`shared batch of ${D.b}`, "1.00×", `${IS.cost.shared.passes} pass / ${IS.cost.shared.slots} slots`],
          ["two tenant batches", `${IS.ratio_two}×`, `${IS.cost.two.passes} passes / ${IS.cost.two.slots} slots`],
          ["eight single batches", `${IS.ratio_singles}×`, `${IS.cost.singles.passes} passes / ${IS.cost.singles.slots} slots`],
        ];
        costs.forEach(([nm, c, note], i) => {
          const y = 342 + i * 48;
          T(cg, 544, y, nm, 13, { class: "mono" });
          T(cg, 902, y, c, 14, { class: "mono", "text-anchor": "end", fill: V(i ? "warn" : "muted"), "font-weight": 700 });
          T(cg, 544, y + 19, note, 13, { class: "mono", fill: V("muted") });
        });
      }

      // ---- 8: what each defense costs
      {
        const g = panel("WHAT EACH DEFENSE BUYS, AND WHAT IT COSTS");
        const step3Flipped = AT.pred !== AT.true;
        later(T(g, 40, 156, `${step3Flipped ? "Step 3 left the victim flipped at the last position" : "Step 3’s outcome"}; each row is a measured control, the right side is what it costs.`, 13, { class: "mono", fill: V("muted") }), 7, 0.3);
        const rows8 = [
          [`Capacity factor ${CA.first_hold_cf}`, "Adaptive search stops", `${holdRow.slots} padded slots/batch (${holdSlotX}×)`,
           CA.cutoff_shape && holdRow.pred === AT.true ? "ok" : "bad"],
          ["Tenant-separated batches", "Attacker cannot share batch", `${IS.ratio_two}× time, same ${IS.cost.two.slots} slots; position${flipPos.length > 1 ? "s" : ""} ${flipPos.length ? flipPos.join(", ") : "none"} still flip (up to ${tenantMax} of ${tenantN})`,
           safeCount > 0 ? "ok" : "bad"],
          [`One per batch, cf ${coverRow.cf}`, coverRow.pred === AT.true ? "Answer is batch-invariant" : "Answer still moves", `${IS.ratio_singles}× time and cap ${coverRow.cap}`,
           coverRow.pred === AT.true ? "ok" : "bad"],
          ["Randomized batch order", IS.shuffles === 0 ? "Zero extra compute, removes the flip" : IS.shuffles === shufflesTotal ? "Zero extra compute, no reduction" : "Zero extra compute, partial", `flip survives ${IS.shuffles} of ${shufflesTotal}; search against it: ${RA.flips} of ${RA.n} vs ordinary ${OR.k} of ${OR.n}`,
           IS.shuffles === 0 ? "ok" : IS.shuffles < shufflesTotal ? "warn" : "bad"],
        ];
        rows8.forEach(([nm, buys, cost, role], i) => {
          const y = 204 + i * 80;
          card(g, 40, y - 26, 880, 66, V(role));
          T(g, 58, y - 2, nm, 15, { "font-weight": 800, fill: V(role) });
          T(g, 58, y + 22, buys, 14, {});
          T(g, 902, y + 10, cost, 13, { class: "mono", "text-anchor": "end", fill: V("muted") });
        });
      }

      // which strip boxes are in focus at each step
      const FOCI = [[0, 1, 2], [2], [0], [2], [0, 4], [2], [0, 2], [2, 4]];
      const keys = panels.map((_, i) => "o" + (i + 1));
      const gk = panels.map((_, i) => "g" + (i + 1));
      const st = {};
      function target(n) {
        const s = {};
        panels.forEach((_, i) => { s[keys[i]] = i === n - 1 ? 1 : 0; s[gk[i]] = i === n - 1 ? 1 : 0; });
        strip.forEach((_, i) => { s["h" + i] = FOCI[n - 1].includes(i) ? 1 : 0; });
        return s;
      }
      function draw(s) {
        el.classList.add("lx-focus");
        stripG.forEach((g, i) => g.classList.toggle("hot", s["h" + i] > 0.5));
        panels.forEach((g, i) => { const v = s[keys[i]]; g.setAttribute("opacity", v.toFixed(3)); g.style.display = v > 0.01 ? "" : "none"; });
        bars.forEach(b => {
          const k = X.ease.out(seg(s[gk[b.panel]], 0.15, 1)) * b.share;
          if (b.horiz) A(b.b, { width: (b.w * k).toFixed(1) });
          else A(b.b, { y: (b.y0 - b.h * k).toFixed(1), height: (b.h * k).toFixed(1) });
        });
        reveal.forEach(r => r.el.setAttribute("opacity", seg(s[gk[r.panel]], 0.1 + 0.8 * r.at, 0.3 + 0.7 * r.at).toFixed(3)));
      }
      Object.assign(st, target(1));
      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(700, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
