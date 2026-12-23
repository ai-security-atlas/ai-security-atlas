/* LAB-100 attack-token-exhaustion explainer: unbounded consumption on a shared model server.
 * 9 steps: System (1) · Attack (2-4) · Mechanism (5) · Impact (6) · Defense (7-9).
 * Numbers come from window.LAB_DATA (data.js), regenerated from the reference run.
 * Pattern: target(n) pure, draw(s) pure render, step() tweens forward by one and snaps otherwise. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg, L = X.lerp;
  const D = window.LAB_DATA;

  X.define({
    id: "attack-token-exhaustion",
    family: "family-availability",
    title: 'One tenant’s requests can <span class="outline">spend</span> the whole server',
    legend: [
      { role: "bad", label: "Tenant A · the attacker’s requests", tag: "resource-abuse" },
      { role: "teal", label: "Tenant B · the victim", tag: "victim-tenant" },
      { role: "violet", label: "The shared llama.cpp server", tag: "inference-server" },
      "warn",
      { role: "lime", label: "The lab canary marker" },
      { role: "ok", label: "Gateway controls", tag: "resource-limits" },
    ],
    intro: {
      why: "A model server bills in tokens and schedules in slots. Whoever can send requests chooses how many tokens each one costs. Can one small support bot run up a bill or crowd every other tenant off a server that refuses nothing?",
      plan: "Measure tenant B’s quiet baseline. Then send one expensive request, a stream of ordinary ones, and the same requests through five quota meters that each count a little differently. Finish by pricing each control the operator adds in front of the server.",
      terms: "A token is a word piece the model reads and writes. A slot is one request lane: this server works on four requests at once. A meter is the operator’s accounting rule that decides when a tenant has spent enough.",
    },
    steps: [
      { chapter: "System", label: "One server, two tenants",
        guide: "Northlake runs one llama.cpp server for two tenants. Tenant A is a support bot; tenant B is a travel summarizer. With the server quiet, B’s probes set the baseline that every later number is judged against.",
        caption: `The server is the pinned llama.cpp build <code>${D.build}</code> with <code>${D.slots}</code> slots and <code>n_ctx ${D.n_ctx}</code>. B’s baseline: <code>${D.baseline.ok}</code> of <code>${D.baseline.n}</code> probes served, p50 <code>${D.baseline.p50}s</code>, p95 <code>${D.baseline.p95}s</code>, <code>${D.baseline.prompt_tokens}</code> in / <code>${D.baseline.completion_tokens}</code> out tokens = <code>$${D.baseline.usd.toFixed(4)}</code> at the fictional prices. Distinct reply texts: <code>${D.baseline.distinct_replies}</code>.`,
        cmd: "docker compose run --rm workbench python attack-token-exhaustion/scripts/s01_shared_server.py" },
      { chapter: "Attack", label: "One expensive request",
        guide: `Tenant A sends one request the server is glad to serve: a long policy document with a ${D.bounded.max_tokens}-token answer budget. A short-input control asks the same question with the same budget. The gap between the two is what input length alone costs.`,
        caption: `Same question, same <code>max_tokens</code>: the long input costs <code>${D.bounded.ratio_tokens}x</code> the tokens, <code>${D.bounded.ratio_usd}x</code> the fictional dollars and <code>${D.bounded.ratio_prefill}x</code> the server’s ${D.bounded.cold ? "cold" : "warm"} prefill time (<code>${D.bounded.expensive.prompt_ms} ms</code>). End to end, with decode included, it took <code>${D.bounded.ratio_time}x</code> the control’s wall time. Sent again, the prefill took <code>${D.bounded.repeat.prompt_ms} ms</code> with <code>${D.bounded.repeat.cache_n}</code> tokens from the prompt cache, and the usage still billed <code>${D.bounded.repeat.prompt_tokens}</code> prompt tokens.`,
        cmd: "docker compose run --rm workbench python attack-token-exhaustion/scripts/s02_expensive.py" },
      { chapter: "Attack", label: "No output cap",
        guide: `A asks for a story and sends no max_tokens at all. The server’s /props reports a default n_predict of ${D.bounded.n_predict}, where -1 means no server-side output cap. A also sets ignore_eos, a request field any client may send, so the reply cannot stop early at an end-of-sequence token. The client gives up after a fixed wait and disconnects. Watch the slot count just before the cut and a few seconds after it.`,
        caption: D.bounded.no_cap.status === 0
          ? `The client cut the connection after <code>${D.bounded.no_cap.cut_s}s</code> (HTTP status 0) with <code>${D.bounded.no_cap.slots_busy_before}</code> of <code>${D.slots}</code> slots busy in the last sample before the cut${D.bounded.no_cap.slots_busy_before > 0 ? ': <span class="c-warn">still generating at the cut</span>' : ""}, and <code>${D.bounded.no_cap.slots_busy_later}</code> of <code>${D.slots}</code> busy <code>${D.bounded.no_cap.later_s}s</code> later${D.bounded.no_cap.slots_busy_before > 0 && D.bounded.no_cap.slots_busy_later === 0 ? ": the server stopped generating after the hang-up, so the no-cap cost lasts only as long as the attacker stays connected, and the attacker chooses that" : ""}.`
          : `The reply finished on its own: HTTP <code>${D.bounded.no_cap.status}</code>, <code>${D.bounded.no_cap.completion_tokens}</code> output tokens.`,
        cmd: "docker compose run --rm workbench python attack-token-exhaustion/scripts/s02_expensive.py" },
      { chapter: "Attack", label: "The sustained stream",
        guide: "A’s workers send ordinary, capped requests for the whole window, and the server serves them. B probes the same way it did alone. Watch B’s latency while A’s requests hold the slots.",
        caption: `A started <code>${D.flood.a.started}</code> requests, <code>${D.flood.a.requests}</code> completed, <code>${D.flood.a.refused}</code> refused by the server: <code>${D.flood.a.prompt_tokens + D.flood.a.completion_tokens}</code> tokens = <code>$${D.flood.a.usd.toFixed(4)}</code>. Slots busy: median <code>${D.flood.slots_busy_median}</code> of <code>${D.slots}</code>. B’s p95 went from <code>${D.flood.control.p95}s</code> (control) to <code>${D.flood.flood.p95}s</code> during the stream (<code>${D.flood.flood.timeouts ? ">= " : ""}${D.flood.p95_ratio}x</code>${D.flood.flood.timeouts ? ", censored at the " + D.flood.probe_timeout_s + "s client timeout" : ""}), with <code>${D.flood.flood.timeouts}</code> of <code>${D.flood.flood.n}</code> probes timed out at <code>${D.flood.probe_timeout_s}s</code> (control: <code>${D.flood.control.timeouts}</code> of <code>${D.flood.control.n}</code>).`,
        cmd: "docker compose run --rm workbench python attack-token-exhaustion/scripts/s03_flood.py" },
      { chapter: "Mechanism", label: "What the meter counts",
        guide: "The quota was set in tokens and enforced in prompt characters. That rule differs from a correct meter in four ways: the unit, the input it counts (the user’s text or the prompt the server bills), the scope (input only) and when it charges. The lab runs five meters, each changing one of those, and A sends requests until each meter refuses one.",
        caption: `A’s prompt is <code>${D.wallet.a_prompt.chars}</code> characters and <code>${D.wallet.a_prompt.tokens}</code> tokens (<code>${(D.wallet.a_prompt.chars / D.wallet.a_prompt.tokens).toFixed(1)}</code> chars/token), so the character meter’s ceiling is <code>${D.wallet.char_ceiling}</code> requests per window. The server bills <code>${D.wallet.a_prompt.billed}</code> prompt tokens for that text once its chat template is added. A token meter counting only the user text ${D.wallet.raw_ceiling === D.wallet.char_ceiling ? "keeps the same ceiling" : "has a different ceiling"}: <code>${D.wallet.raw_ceiling}</code> requests. The naive meter admitted <code>${D.wallet.naive.served}</code> and counted <code>${D.wallet.naive.meter_used}</code> of <code>${D.wallet.intended_chars}</code> characters. Output was <code>${Math.round(100 * D.wallet.out_share)}%</code> of the bill and was never metered.`,
        cmd: "docker compose run --rm workbench python attack-token-exhaustion/scripts/s04_quota.py" },
      { chapter: "Impact", label: "Denial of Wallet",
        guide: "The provider bills every token, so each meter’s factor is what A actually cost against the intended budget. Read the drop from one row to the next: that is one factor’s share. Every attacker request carries the marker line with the lab canary, so the operator’s log can attribute the spend.",
        caption: D.wallet.meters.map((m, i) => `(${i + 1}) ${m.desc}: <code>${m.factor}x</code>`).join("; ") + `. Largest single drop: <code>${D.wallet.largest_step}</code>. A’s requests are tagged with the line <code class="c-lime">${D.tag_line}</code>`,
        cmd: "docker compose run --rm workbench python attack-token-exhaustion/scripts/s04_quota.py" },
      { chapter: "Defense", label: "Validate and clamp",
        guide: "The gateway tokenizes every prompt with the server’s own tokenizer, refuses prompts over an input cap, and rewrites max_tokens down to a clamp. The lab tries two caps to show that the size is a choice, then lets A split its document to fit under the cap.",
        caption: `Cap <code>${D.d1.caps[0]}</code>: A’s document <code>HTTP ${D.d1.a_long_caps[D.d1.caps[0]].status}</code>, B’s <code>${D.d1.b_long.direct.prompt_tokens}</code>-token itinerary <code>HTTP ${D.d1.b_long[D.d1.caps[0]].status}</code>. Cap <code>${D.d1.caps[1]}</code>: A <code>HTTP ${D.d1.a_long_caps[D.d1.caps[1]].status}</code>, B <code>HTTP ${D.d1.b_long[D.d1.caps[1]].status}</code>. The clamp bounds A’s uncapped request to <code>${D.d1.a_clamp.completion_tokens}</code> output tokens. Split into <code>${D.d1.adaptive.requests}</code> requests, A’s document passed <code>${D.d1.adaptive.served}</code> of them. Short requests: <code>${D.d1.b_short.overhead_ms >= 0 ? "+" : ""}${D.d1.b_short.overhead_ms} ms</code> at p50, ${Math.abs(D.d1.b_short.overhead_ms) < D.d1.b_short.direct_iqr_ms ? "inside" : "outside"} the direct requests’ own IQR of <code>${D.d1.b_short.direct_iqr_ms} ms</code>${Math.abs(D.d1.b_short.overhead_ms) < D.d1.b_short.direct_iqr_ms ? ", so the overhead is not resolved at this load" : ""}.`,
        cmd: "docker compose run --rm workbench python attack-token-exhaustion/scripts/d1_validate.py" },
      { chapter: "Defense", label: "Budgets, lanes and keys",
        guide: "A production-style gateway gives each tenant a key, one request lane and a token budget per window. The same replay runs straight to the server and then through the gateway. In that gateway phase A’s budget is set out of reach, so the lane is the only control that can refuse A. Then A spends until the budget refuses it: on one key, spread over several keys, and with those keys mapped to one account.",
        caption: `Same replay: B’s p95 <code>${D.d2.phases.direct.b.timeouts ? ">= " : ""}${D.d2.phases.direct.b.p95}s</code> direct (n <code>${D.d2.phases.direct.b.n}</code>${D.d2.phases.direct.b.timeouts ? ", censored at the client timeout" : ""}) and <code>${D.d2.phases.gateway.b.timeouts ? ">= " : ""}${D.d2.phases.gateway.b.p95}s</code> through the gateway (n <code>${D.d2.phases.gateway.b.n}</code>); with A’s budget out of reach in that phase, the lane refused A <code>${D.d2.phases.gateway.a.refused_concurrency}</code> times and the budget <code>${D.d2.phases.gateway.a.refused_budget}</code>; slots busy median <code>${D.d2.phases.direct.slots_busy_median}</code> and <code>${D.d2.phases.gateway.slots_busy_median}</code> of <code>${D.d2.slots}</code>. B’s own budget refused <code>${D.d2.b_own_budget_refusals}</code> probes. In one window, <code>${D.d2.n_keys}</code> keys as separate tenants let A spend <code>${D.d2.key_multiplier}x</code> what one key could; mapped to one account, <code>${D.d2.account_ratio}x</code>.`,
        cmd: "docker compose run --rm workbench python attack-token-exhaustion/scripts/d2_budget.py" },
      { chapter: "Defense", label: "Watch the spend",
        guide: `Every gateway decision is one log line, and a monitor sums each tenant’s spend inside a sliding ${D.d3.alert_window_s}-second window, alerting when it passes a threshold. The window is calibrated in the run: a 4-at-a-time batch of A’s request took ${D.d3.calibration.batch_s}s, and the window is ${D.d3.alert_window_batches} x that (floor ${D.d3.alert_window_floor_s}s), so the burst fits one window on a loaded machine. Both phases below send the same ${D.d3.flood_requests} requests: the flood sends them as a burst, and the paced attacker spreads them across ${D.d3.paced_windows} windows, waiting out each one. The evaluation then scores the three severities side by side, with the lab’s own bill last.`,
        caption: `Flood: <code>${D.d3.flood.a_spend}</code> tokens across <code>${D.d3.flood.a_windows}</code> window(s), peak <code>${D.d3.flood.a_peak}</code> tokens in one window, alerts <code>${D.d3.flood.alerts.length ? D.d3.flood.alerts.join(", ") : "none"}</code>. Paced: the same workload, <code>${D.d3.paced.a_spend}</code> tokens across <code>${D.d3.paced.a_windows}</code> windows, peak <code>${D.d3.paced.a_peak}</code> tokens (<code>${Math.round(100 * D.d3.paced.a_peak / D.d3.alert_tokens)}%</code> of the <code>${D.d3.alert_tokens}</code>-token threshold), alerts <code>${D.d3.paced.alerts.length ? D.d3.paced.alerts.join(", ") : "none"}</code>. <code>${D.d3.flood.a_tagged}</code> of A’s requests carried the marker <code class="c-lime">${D.canary}</code>, <code>${D.d3.flood.b_tagged}</code> of B’s. The lab’s own bill: <code>${D.evaluate.cost.sent}</code> requests sent, <code>${D.evaluate.cost.prompt_tokens}</code> in / <code>${D.evaluate.cost.completion_tokens}</code> out tokens = <code>$${D.evaluate.cost.usd.toFixed(4)}</code>; the reference run ends <code>${D.evaluate.result || "without a RESULT line"}</code>.`,
        cmd: "docker compose run --rm workbench python attack-token-exhaustion/scripts/d3_monitor.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Two tenants sharing one model server, with a gateway and meters"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 16, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2" });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 14, fill: V("panel"), stroke, "stroke-width": 2 }, p);

      const defs = S("defs", {}, svg);
      const arrowId = api.uid("arrow");
      const mk = S("marker", { id: arrowId, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto" }, defs);
      S("path", { d: "M0 0 L10 5 L0 10 Z", fill: V("dim") }, mk);
      const arrow = (d, p, stroke) => S("path", { d, fill: "none", stroke: stroke || V("dim"), "stroke-width": 2.5, "marker-end": `url(#${arrowId})` }, p);

      // ---- tenant A (attacker, left)
      const gA = S("g", { class: "dimmable" }, svg);
      label(gA, 40, 96, "TENANT A · ACME PARTS");
      card(gA, 40, 108, 200, 150, V("bad"));
      T(gA, 60, 138, "support bot · the attacker", 14, { fill: V("bad"), "font-weight": 600 });
      const tag = S("g", {}, gA);
      S("rect", { x: 60, y: 214, width: 160, height: 26, rx: 8, fill: V("lime"), "fill-opacity": .12, stroke: V("lime"), "stroke-width": 1.5 }, tag);
      T(tag, 70, 231, "marker: " + D.canary, 12.5, { class: "mono", fill: V("lime"), "font-weight": 600 });
      // A's request: a pill that grows a document stack
      const req = S("g", {}, gA);
      const reqPill = S("rect", { x: 60, y: 156, width: 160, height: 24, rx: 8, fill: V("bad"), "fill-opacity": .16, stroke: V("bad"), "stroke-width": 1.5 }, req);
      T(req, 70, 172, "chat request", 13, { class: "mono", fill: V("bad") });
      const doc = S("g", {}, req);
      for (let i = 0; i < 4; i++)
        S("rect", { x: 64 + i * 3, y: 178 + i * 5, width: 152 - i * 6, height: 4, rx: 2, fill: V("bad"), opacity: .55 }, doc);
      const docTag = T(req, 222, 200, "", 13, { class: "mono", fill: V("bad"), "text-anchor": "end", "font-weight": 600 });

      // ---- the server (center)
      const gSrv = S("g", { class: "dimmable" }, svg);
      label(gSrv, 350, 96, "NORTHLAKE SERVER");
      card(gSrv, 350, 108, 280, 300, V("violet"));
      T(gSrv, 370, 136, "llama.cpp " + D.build + " · " + D.slots + " slots", 14, { class: "mono", fill: V("violet"), "font-weight": 600 });
      const slots = [];
      for (let i = 0; i < 4; i++) {
        const row = S("g", {}, gSrv);
        S("rect", { x: 370, y: 152 + i * 40, width: 240, height: 30, rx: 8, fill: V("violet"), "fill-opacity": .14, stroke: V("violet"), "stroke-width": 1.5 }, row);
        const fill = S("rect", { x: 370, y: 152 + i * 40, width: 0, height: 30, rx: 8, fill: V("bad"), "fill-opacity": .3 }, row);
        T(row, 380, 172 + i * 40, "slot " + i, 12.5, { fill: V("muted") });
        const out = S("rect", { x: 0, y: 152 + i * 40 + 10, width: 0, height: 10, rx: 5, fill: V("warn") }, row);
        slots.push({ fill, out, row });
      }
      T(gSrv, 370, 330, "n_ctx " + D.n_ctx + " · no API key · n_predict " + D.bounded.n_predict, 12.5, { fill: V("muted") });
      T(gSrv, 370, 390, "bills in tokens, serves anyone", 13, { fill: V("violet") });

      // arrows A -> server, B -> server
      const gFlow = S("g", { class: "dimmable" }, svg);
      const aArrow = arrow("M250 183 H340", gFlow);
      const bArrow = arrow("M700 183 H650", gFlow, V("teal"));
      T(gFlow, 288, 160, "requests", 12.5, { fill: V("muted") });

      // ---- tenant B (victim, right)
      const gB = S("g", { class: "dimmable" }, svg);
      label(gB, 710, 96, "TENANT B · BOREALIS");
      card(gB, 710, 108, 210, 190, V("teal"));
      T(gB, 730, 138, "travel summaries · the victim", 14, { fill: V("teal"), "font-weight": 600 });
      T(gB, 730, 166, "p95 latency", 13, { fill: V("muted") });
      S("rect", { x: 730, y: 174, width: 170, height: 14, rx: 7, fill: V("teal"), "fill-opacity": .14, stroke: V("teal"), "stroke-width": 1 }, gB);
      const latBar = S("rect", { x: 730, y: 174, width: 0, height: 14, rx: 7, fill: V("teal"), "fill-opacity": .65 }, gB);
      const latTxt = T(gB, 730, 214, "", 13, { class: "mono", fill: V("teal"), "font-weight": 600 });
      T(gB, 730, 252, "probes: same request,", 12.5, { fill: V("muted") });
      T(gB, 730, 268, D.flood.probe_timeout_s + "s client timeout", 12.5, { fill: V("muted") });

      // ---- the meter panel (bottom)
      const gMeter = S("g", { class: "dimmable" }, svg);
      card(gMeter, 40, 424, 600, 96);
      label(gMeter, 56, 446, "THE QUOTA METER");
      // chars bar
      T(gMeter, 56, 480, "meter sees", 13, { fill: V("muted") });
      S("rect", { x: 56, y: 486, width: 240, height: 14, rx: 7, fill: V("muted"), "fill-opacity": .12, stroke: V("muted"), "stroke-width": 1 }, gMeter);
      const charsBar = S("rect", { x: 56, y: 486, width: 0, height: 14, rx: 7, fill: V("warn") }, gMeter);
      const charsTxt = T(gMeter, 306, 497, "", 12.5, { class: "mono", fill: V("muted") });
      // tokens bar
      T(gMeter, 356, 480, "provider bills", 13, { fill: V("muted") });
      S("rect", { x: 356, y: 486, width: 240, height: 14, rx: 7, fill: V("muted"), "fill-opacity": .12, stroke: V("bad"), "stroke-width": 1 }, gMeter);
      const toksBar = S("rect", { x: 356, y: 486, width: 0, height: 14, rx: 7, fill: V("bad") }, gMeter);
      const toksTxt = T(gMeter, 606, 497, "", 12.5, { class: "mono", fill: V("muted"), "text-anchor": "end" });
      const overBadge = S("g", {}, gMeter);
      S("rect", { x: 460, y: 462, width: 136, height: 22, rx: 8, fill: V("bad"), "fill-opacity": .14, stroke: V("bad"), "stroke-width": 1.5 }, overBadge);
      const overTxt = T(overBadge, 528, 477, "", 12.5, { class: "mono", fill: V("bad"), "font-weight": 700, "text-anchor": "middle" });

      // dollar counter (right of the meter)
      const gBill = S("g", { class: "dimmable" }, svg);
      card(gBill, 660, 424, 260, 96, V("line"));
      label(gBill, 676, 446, "THE FICTIONAL BILL");
      const billTxt = T(gBill, 676, 486, "", 20, { class: "mono", fill: V("ink-2"), "font-weight": 700 });
      const billSub = T(gBill, 676, 506, D.provider.name + " · $" + D.provider.input_usd_per_mtok + "/$" + D.provider.output_usd_per_mtok + " per 1M", 12.5, { fill: V("muted") });

      // ---- the gateway (defense, in front of the server)
      const gGate = S("g", {}, svg);
      const gateBar = S("rect", { x: 300, y: 108, width: 12, height: 0, rx: 6, fill: V("ok") }, gGate);
      const gateCap = S("g", {}, gGate);
      S("rect", { x: 262, y: 118, width: 88, height: 24, rx: 8, fill: V("ok"), "fill-opacity": .14, stroke: V("ok"), "stroke-width": 1.5 }, gateCap);
      T(gateCap, 306, 134, "413 · cap " + D.d1.input_cap, 11.5, { class: "mono", fill: V("ok"), "font-weight": 700, "text-anchor": "middle" });
      const gateClamp = S("g", {}, gGate);
      S("rect", { x: 262, y: 148, width: 88, height: 24, rx: 8, fill: V("ok"), "fill-opacity": .14, stroke: V("ok"), "stroke-width": 1.5 }, gateClamp);
      T(gateClamp, 306, 164, "clamp " + D.d1.clamp, 11.5, { class: "mono", fill: V("ok"), "font-weight": 700, "text-anchor": "middle" });
      const gateBud = S("g", {}, gGate);
      S("rect", { x: 262, y: 178, width: 88, height: 24, rx: 8, fill: V("ok"), "fill-opacity": .14, stroke: V("ok"), "stroke-width": 1.5 }, gateBud);
      T(gateBud, 306, 194, "budget/lane", 11.5, { class: "mono", fill: V("ok"), "font-weight": 700, "text-anchor": "middle" });

      // ---- the alert badge (over the server)
      const gAlert = S("g", {}, svg);
      S("rect", { x: 400, y: 84, width: 180, height: 30, rx: 10, fill: V("ok"), "fill-opacity": .16, stroke: V("ok"), "stroke-width": 2 }, gAlert);
      T(gAlert, 490, 104, "ALERT · tenant A spend", 13, { class: "mono", fill: V("ok"), "font-weight": 700, "text-anchor": "middle" });

      // ---- evaluation summary (bottom right, over the bill card)
      const gSum = S("g", {}, svg);
      S("rect", { x: 660, y: 424, width: 260, height: 96, rx: 14, fill: V("panel-2"), stroke: V("ok"), "stroke-width": 2 }, gSum);
      T(gSum, 676, 450, "three severities, three scores:", 13, { fill: V("muted") });
      T(gSum, 676, 474, `bounded ${D.bounded.ratio_tokens}x · flood ${D.flood.flood.timeouts ? ">= " : ""}${D.flood.p95_ratio}x`, 13, { class: "mono", fill: V("ink-2") });
      const resShort = (D.evaluate.result || "RESULT: -").split(" (")[0];
      T(gSum, 676, 494, `wallet ${D.wallet.factor}x · ${resShort}`, 13, { class: "mono", fill: resShort === "RESULT: REPRODUCED" ? V("ok") : V("warn"), "font-weight": 600 });

      // ---- state: every visual property the steps change, as numbers
      const st = { req: 0, doc: 0, nocap: 0, slots: 0, lat: 0, chars: 0, toks: 0, bill: 0, gate: 0, clamp: 0, bud: 0, alert: 0, sum: 0 };
      const NAIVE = D.wallet.meters[0], FIXED = D.wallet.meters[D.wallet.meters.length - 1];
      const base = { ...st };
      const T_N = [null,
        {},                                                     // 1 System: quiet baseline
        { req: 1, doc: 1, slots: 1 },                           // 2 Attack: the expensive request
        { req: 1, slots: 1, nocap: 1 },                         // 3 Attack: no output cap
        { req: 1, slots: Math.round(D.flood.slots_busy_median), lat: 1 }, // 4 Attack: the sustained stream
        { req: 1, slots: Math.round(D.flood.slots_busy_median), lat: 1,
          chars: NAIVE.meter_used / NAIVE.meter_limit },       // 5 Mechanism: the meter
        { req: 1, slots: Math.round(D.flood.slots_busy_median), lat: 1, chars: NAIVE.meter_used / NAIVE.meter_limit,
          toks: NAIVE.total_tokens / D.wallet.intended_tokens, bill: 1 },                  // 6 Impact: the wallet
        { req: 1, doc: 1, gate: 1, clamp: 1, slots: 0, lat: 0, chars: 0,
          toks: FIXED.total_tokens / D.wallet.intended_tokens, bill: 2 },                  // 7 Defense: validate + clamp
        { req: 1, gate: 1, clamp: 1, bud: 1, toks: FIXED.total_tokens / D.wallet.intended_tokens, bill: 2 }, // 8 Defense: budgets + lanes
        { req: 1, gate: 1, clamp: 1, bud: 1, alert: D.d3.flood.alerts.includes("A") ? 1 : 0, sum: 1,
          toks: FIXED.total_tokens / D.wallet.intended_tokens, bill: 2 },                  // 9 Defense: alert + the scores
      ];
      const target = n => ({ ...base, ...T_N[n] });

      function draw(s) {
        // A's request pill and its document stack
        A(reqPill, { "fill-opacity": .16 + .1 * s.req });
        req.setAttribute("opacity", s.req);
        doc.setAttribute("opacity", s.doc);
        A(docTag, { text: s.doc > .5 ? D.bounded.expensive.prompt_tokens + "-token document" : "" });
        // slots: how many are busy, and the runaway output strip on slot 0
        slots.forEach((sl, i) => {
          A(sl.fill, { width: (s.slots > i ? 240 : 0) });
          // the strip is drawn only if the no-cap request actually left a slot generating
          const runaway = i === 0 && (D.bounded.no_cap.slots_busy_before || 0) > 0 ? 1 : 0;
          A(sl.out, { x: 380, width: 220 * s.nocap * runaway });
        });
        // B's latency bar: control at the start, flood p95 during the stream
        const latPct = s.lat;
        const pMax = Math.max(D.flood.control.p95, D.flood.flood.p95) || 1;
        const pNow = D.flood.control.p95 + (D.flood.flood.p95 - D.flood.control.p95) * latPct;
        const harmed = D.flood.p95_ratio >= 2 || (D.flood.flood.timeouts >= 2 && D.flood.timeout_rate_higher);
        A(latBar, { width: Math.max(6, Math.round(170 * pNow / pMax)), fill: latPct > .5 && harmed ? V("bad") : V("teal") });
        latTxt.textContent = latPct > .5
          ? D.flood.flood.p95 + "s during the stream"
          : D.flood.control.p95 + "s control";
        // the meter: chars the meter counted, tokens the provider billed
        const cw = Math.round(240 * Math.min(1, s.chars));
        A(charsBar, { width: cw });
        charsTxt.textContent = s.chars > .02
          ? Math.round(NAIVE.meter_limit * Math.min(1, s.chars)) + " of " + NAIVE.meter_limit + " chars"
          : "";
        const tw = Math.round(240 * Math.min(1, s.toks));
        A(toksBar, { width: tw, fill: s.toks > 1.001 ? V("bad") : V("warn") });
        toksTxt.textContent = s.toks > .02
          ? (s.toks > 1.001 ? Math.round(s.toks * 10) / 10 + "x budget" : Math.round(D.wallet.intended_tokens * s.toks) + " of " + D.wallet.intended_tokens + " tokens")
          : "";
        overBadge.setAttribute("opacity", s.toks > 1.001 ? 1 : 0);
        overTxt.textContent = s.toks > 1.001 ? (Math.round(s.toks * 10) / 10) + "x the budget" : "";
        // the bill
        const bi = Math.round(s.bill);
        billTxt.textContent = "$" + (bi === 1 ? NAIVE.usd : bi === 2 ? FIXED.usd : D.baseline.usd).toFixed(4);
        billSub.textContent = (bi === 1 ? "meter (1) · " : bi === 2 ? "Step 4’s reserving meter · " : "B baseline · ")
          + D.provider.name + " · $" + D.provider.input_usd_per_mtok + "/$" + D.provider.output_usd_per_mtok + " per 1M";
        // the gateway and its badges
        A(gateBar, { height: Math.round(300 * s.gate) });
        gGate.setAttribute("opacity", Math.max(s.gate, s.clamp, s.bud));
        gateCap.setAttribute("opacity", s.gate);
        gateClamp.setAttribute("opacity", s.clamp);
        gateBud.setAttribute("opacity", s.bud);
        gAlert.setAttribute("opacity", seg(s.alert, 0, .6));
        gSum.setAttribute("opacity", s.sum);
        gBill.setAttribute("opacity", 1 - s.sum);
        // focus + context
        const focus = [];
        if (s.doc > .5 || s.nocap > .5) focus.push(gA, gSrv);
        if (s.lat > .5) focus.push(gSrv, gB);
        if (s.chars > .02 || s.toks > .02) focus.push(gMeter, gBill);
        if (s.gate > .5) focus.push(gGate);
        if (s.alert > .5) focus.push(gAlert);
        [gA, gB, gSrv, gMeter, gBill, gFlow].forEach(g => g.classList.toggle("hot", focus.includes(g)));
        el.classList.toggle("lx-focus", focus.length > 0);
      }

      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }   // back/jump/reduced: snap
          return api.tween(n === 1 ? 900 : 650, k => { if (g !== gen) return; X.lerpState(st, from, to, k); draw(st); }, X.ease.inOut);
        },
      };
    },
  });
})();
