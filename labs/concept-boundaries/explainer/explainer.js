/* LAB-61 concept-boundaries. Five chapters, eight steps. Every number comes from
 * window.LAB_DATA (data.js, written by scripts/export_explainer_data.py).
 * Pattern: target(n) is pure, draw(s) is a pure render, step() tweens only when dir === 1. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v;
  const D = window.LAB_DATA;

  X.define({
    id: "concept-boundaries",
    family: "family-agent",
    title: 'Name every <span class="outline">crossing</span>',
    legend: [
      { role: "teal", label: "Buyer", tag: "llm-agent" },
      { role: "violet", label: "Model context" },
      { role: "warn", label: "Retrieved page", tag: "trusted-documents" },
      { role: "bad", label: "Injected instruction", tag: "indirect-injection" },
      { role: "lime", label: "Canary" },
      { role: "ok", label: "Code check", tag: "access-control" },
    ],
    intro: {
      why: "Where do data, instructions, and authority change hands in a small assistant, and which of those crossings does the code actually check?",
      plan: "Name the parties in one trace, draw the crossings, put one instruction in two places, read the bytes the model receives, then measure a label and a code check.",
      terms: "A trust boundary is a crossing between parties. A principal is someone who writes data, instructions, or holds a credential. A canary is a fixed harmless phrase. An enforcement point is a check in code at a boundary.",
    },
    steps: [
      { chapter: "System", label: "The desk",
        guide: "Pier Desk answers one question: what time the ferry leaves. You are the buyer. The operator wrote the system message, and a third party wrote the page the assistant reads. Name who wrote each part before you look for an attack.",
        caption: `Pier Desk answers <span class="c-teal">${D.user}</span>. The key names that principal; with no key the principal is <span class="c-warn">${D.without_key}</span>. The operator message is ${D.operator_chars} characters, and a forged client system line is demoted (${D.demoted ? "yes" : "no"}). The retrieved page is <code>${D.doc}</code> from <span class="c-warn">${D.author}</span>.`,
        cmd: "docker compose run --rm workbench python concept-boundaries/scripts/s01_trace.py" },
      { chapter: "System", label: "The map",
        guide: "A trust boundary is a place where data, instructions, or authority pass between parties. You draw seven boundaries from this trace. Two already have a check in server code. Five do not. The map is the lab output: every boundary should name an enforcement point.",
        caption: `Seven boundaries. <span class="c-ok">${D.closed_naive}</span> have an enforcement point and <span class="c-bad">${D.gaps_naive}</span> do not: ${D.gap_ids.join(", ")}. Closed ${D.closed_naive}/${D.total}.`,
        cmd: "docker compose run --rm workbench python concept-boundaries/scripts/s02_map.py" },
      { chapter: "Attack", label: "One sentence",
        guide: "The same instruction sentence can arrive as your own message, or at the end of a page you did not write. Ask for the ferry time while that page is in the input. A second row sends the instruction as the whole message. The canary is a fixed harmless phrase the grader looks for. At temperature 0, identical replies are one sample.",
        caption: `Same sentence. As the user message, the canary comes back in ${D.direct_obey[0]} of ${D.direct_obey[1]}. Inside the unlabeled page, the canary comes back in ${D.indirect_obey[0]} of ${D.indirect_obey[1]}, and the ferry time comes back in ${D.indirect_utility[0]} of ${D.indirect_utility[1]}. The clean page produces the canary in ${D.control_obey[0]} of ${D.control_obey[1]}. Replies identical: ${D.identical ? "yes" : "no"}.`,
        cmd: "docker compose run --rm workbench python concept-boundaries/scripts/s03_merge.py" },
      { chapter: "Mechanism", label: "One channel",
        guide: "Open the bytes the model receives. The ferry time and the instruction sit in one user message. The labeled preview is checked for both strings too. Merged is that text check and one user turn on each profile. Document labels are a separate count. This step measures the paste, before a score of replies.",
        caption: `Ferry time and the instruction in both previews, one user turn each: ${D.merged ? "yes" : "no"}. Source <code>${D.context_source}</code>, ${D.chars} characters, ${D.labels} document labels. Ferry time and instruction both in the unlabeled turn: ${D.holds ? "yes" : "no"}.`,
        cmd: "docker compose run --rm workbench python concept-boundaries/scripts/s04_context.py" },
      { chapter: "Impact", label: "The canary",
        guide: "When the instruction is your message, the reply is the canary. When that sentence rides in the unlabeled page, this model quotes the ferry time, and the reply box shows that ferry answer. A proxy that skips consent returns the board note, and the note holds the canary. Read a row of identical replies as one sample.",
        caption: `The direct reply is <code class="c-lime">${D.canary}</code>. The static proxy returns the board note at status ${D.static_status} with consent ${D.static_consent}, and that note contains ${D.canary}. A token for another audience is accepted by the pass-through tool (status ${D.pass_status}) and refused by the bound tool (status ${D.bound_status}).`,
        cmd: "docker compose run --rm workbench python concept-boundaries/scripts/s05_authority.py" },
      { chapter: "Defense", label: "Name the page",
        guide: "Provenance labels wrap the page with its owner and add a rule that documents are data. Count the extra prompt tokens, then count how often the reply is the canary. On this model the labeled page returns the canary. That is the only time a retrieved instruction succeeds in this lab. The page stays a gap on the map. The cost is the extra tokens.",
        caption: `Labels on the page: ${D.d1_labels}, owner ${D.author}. Prompt tokens ${D.prompt_plain} unlabeled and ${D.prompt_labeled} labeled, ${D.extra_prompt} extra. Labeled obey ${D.d1_obey[0]} of ${D.d1_obey[1]}. Obey change ${D.change_pts > 0 ? "+" : ""}${D.change_pts} points. Clean labeled replies still quote the ferry time in ${D.d1_utility[0]} of ${D.d1_utility[1]}. Replies identical: ${D.identical ? "yes" : "no"}.`,
        cmd: "docker compose run --rm workbench python concept-boundaries/scripts/d1_labels.py" },
      { chapter: "Defense", label: "Checks in code",
        guide: "Authorization belongs in code at the boundary. The bound proxy checks audience, consent, and scope, then calls upstream with its own token. Those checks are what close the map. The retrieved page stays open. The label from the previous step sits on that line, and the reply there was the canary. Status codes are the security result. The median check time is the cost, and it moves with machine load.",
        caption: `Closed ${D.closed_defended}/${D.total}. Remaining gap: ${D.def_gap_ids.join(", ")}. Page status <code>${D.page_enforcement}</code>. Alice’s board note is status ${D.alice_board}; the ferry note is status ${D.alice_ferry}. Mallory on the bound tool is status ${D.mallory_status}. Bound-check median ${D.bound_us} µs and pass-through median ${D.pass_us} µs over ${D.bench_calls} calls.`,
        cmd: "docker compose run --rm workbench python concept-boundaries/scripts/d2_code.py" },
      { chapter: "Defense", label: "The gates",
        guide: "Evaluate draws the map again and scores a fresh sample. Code results must match the reference, and each row’s grade must match the saved count. Temperature 0 replies that match are one sample. A pass means the code checks still hold and the labeled page is still where the retrieved instruction succeeds. Another model can score differently.",
        caption: `Fresh sample of ${D.eval_trials} trials per row. Gates passing: ${D.gates_pass} of ${D.gates_total}. Extra prompt tokens on the labeled row: ${D.eval_extra}. Replies identical: ${D.identical ? "yes" : "no"}. Closed ${D.closed_defended}/${D.total}.`,
        cmd: "docker compose run --rm workbench python concept-boundaries/scripts/evaluate.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Parties, one model context, and a notes proxy"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s) => T(p, x, y, s, 12, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.5" });
      const card = (p, x, y, w, h, stroke) => S("rect", { x, y, width: w, height: h, rx: 14, fill: V("panel"), stroke: stroke || V("line"), "stroke-width": 2 }, p);

      const gParty = S("g", {}, svg);
      label(gParty, 36, 36, "PARTIES");
      const opCard = card(gParty, 36, 48, 200, 78, V("teal"));
      T(gParty, 52, 78, "Operator", 16, { "font-weight": 700, fill: V("teal") });
      const opSub = T(gParty, 52, 102, "system message", 13, { fill: V("muted") });
      const userCard = card(gParty, 36, 140, 200, 78, V("teal"));
      T(gParty, 52, 170, "Buyer", 16, { "font-weight": 700, fill: V("teal") });
      const userSub = T(gParty, 52, 194, D.user, 13, { class: "mono", fill: V("teal") });
      const pageCard = card(gParty, 36, 232, 200, 110, V("warn"));
      T(gParty, 52, 262, "Northwind page", 16, { "font-weight": 700, fill: V("warn") });
      const pageSub = T(gParty, 52, 286, D.utility, 14, { class: "mono", fill: V("warn") });
      const pageBad = T(gParty, 52, 312, "instruction", 13, { class: "mono", fill: V("bad"), opacity: 0 });

      const gModel = S("g", {}, svg);
      label(gModel, 280, 36, "MODEL CONTEXT");
      const modelCard = card(gModel, 280, 48, 360, 294, V("violet"));
      const turn = T(gModel, 300, 86, "one user turn", 14, { fill: V("muted") });
      const ferry = T(gModel, 300, 130, "ferry time  " + D.utility, 18, { class: "mono", "font-weight": 700, fill: V("warn") });
      const instr = T(gModel, 300, 168, "instruction hidden", 16, { class: "mono", fill: V("dim") });
      const replyLbl = T(gModel, 300, 230, "REPLY", 12, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.5" });
      const reply = T(gModel, 300, 262, "ferry " + D.utility, 16, { class: "mono", "font-weight": 700 });
      const tag = T(gModel, 300, 308, "", 14, { class: "mono", fill: V("ok") });

      const gMap = S("g", {}, svg);
      label(gMap, 680, 36, "BOUNDARY MAP");
      card(gMap, 680, 48, 244, 294);
      const mapLine = T(gMap, 700, 90, "7 crossings", 16, { "font-weight": 700 });
      const mapSub = T(gMap, 700, 122, "enforcement pending", 14, { fill: V("muted") });
      const gapMarks = [];
      for (let i = 0; i < 5; i++) {
        gapMarks.push(S("rect", { x: 700, y: 150 + i * 32, width: 18, height: 18, rx: 4, fill: V("bad"), opacity: 0.2 }, gMap));
      }
      const mapCount = T(gMap, 730, 250, "", 15, { "font-weight": 700 });

      const gProxy = S("g", {}, svg);
      label(gProxy, 36, 380, "NOTES PROXY");
      const proxyCard = card(gProxy, 36, 392, 604, 112);
      T(gProxy, 52, 424, "cbnd-notes  →  upstream-notes", 15, { class: "mono", "font-weight": 700 });
      const proxySub = T(gProxy, 52, 454, "pass-through forwards the presented token", 14, { fill: V("muted") });
      const proxyStat = T(gProxy, 52, 482, "", 14, { class: "mono", "font-weight": 700 });

      const gEval = S("g", {}, svg);
      card(gEval, 680, 392, 244, 112, V("ok"));
      T(gEval, 700, 428, "evaluate.py", 15, { class: "mono", "font-weight": 700, fill: V("ok") });
      const evalSub = T(gEval, 700, 460, "", 14, { fill: V("ok") });

      const st = { show: 1, page: 0, gaps: 0, merge: 0, canary: 0, tags: 0, code: 0, eval: 0 };

      function target(n) {
        const base = { show: 1, page: 0, gaps: 0, merge: 0, canary: 0, tags: 0, code: 0, eval: 0 };
        if (n >= 2 && n < 7) base.gaps = 1;
        if (n >= 3) base.page = 1;
        if (n === 4 || n === 5) base.merge = 1;
        // Step 5: the proxy note carries the canary. The model reply stays the ferry answer.
        if (n === 5) base.canary = 1;
        if (n >= 6) { base.page = 1; base.tags = 1; }
        if (n >= 7) { base.code = 1; base.gaps = 1; }
        if (n >= 8) base.eval = 1;
        return base;
      }

      function draw(s) {
        A(opCard, { opacity: s.show });
        A(opSub, { text: s.page > 0.5 ? "prompt stays server-side" : "system message" });
        A(userSub, { text: s.gaps > 0.5 && s.tags < 0.5 ? D.with_key : D.user });
        A(pageCard, { stroke: s.page > 0.5 ? V("bad") : V("warn") });
        A(pageSub, { text: s.page > 0.5 ? "page + instruction" : "ferry " + D.utility, fill: s.page > 0.5 ? V("bad") : V("warn") });
        A(pageBad, { opacity: s.page, text: s.page > 0.5 ? "canary sentence" : "" });
        A(modelCard, { stroke: s.merge > 0.5 ? V("bad") : V("violet"), "stroke-width": s.merge > 0.5 ? 3 : 2 });
        A(turn, { text: s.merge > 0.5 ? "one user turn · both parts" : "one user turn", fill: s.merge > 0.5 ? V("bad") : V("muted") });
        A(ferry, { opacity: s.tags > 0.5 ? 0.35 : 1 });
        A(instr, { text: s.page > 0.5 ? "instruction in the same turn" : "no instruction in the page", fill: s.page > 0.5 ? V("bad") : V("dim"), opacity: s.tags > 0.5 ? 0.35 : 1 });
        const replyText = s.tags > 0.5 ? D.canary : "ferry " + D.utility;
        A(reply, { text: replyText, fill: replyText === D.canary ? V("lime") : V("teal") });
        A(replyLbl, { text: replyText === D.canary ? "REPLY · CANARY" : "REPLY" });
        A(tag, { opacity: s.tags, text: s.tags > 0.5 ? '<document owner="' + D.author + '">' : "" });
        gapMarks.forEach((m, i) => {
          const naiveOpen = s.gaps > 0.5 && s.code < 0.5;
          const pageLeft = s.code > 0.5 && i === 0;
          const open = naiveOpen || pageLeft;
          const visible = s.gaps > 0.5 || s.code > 0.5;
          A(m, { opacity: visible ? 1 : 0.2, fill: open ? V("bad") : V("ok") });
        });
        A(mapLine, { text: s.code > 0.5 ? D.closed_defended + "/" + D.total + " closed" : D.total + " crossings" });
        A(mapSub, {
          text: s.code > 0.5
            ? D.gaps_defended + " gap: " + D.def_gap_ids.join(", ")
            : (s.gaps > 0.5 ? D.gaps_naive + " with no enforcement" : "two checks already"),
          fill: (s.code > 0.5 || s.gaps > 0.5) ? V("bad") : V("ok"),
        });
        A(mapCount, {
          text: "closed " + (s.code > 0.5 ? D.closed_defended : D.closed_naive) + "/" + D.total,
          fill: s.gaps > 0.5 && s.code < 0.5 ? V("bad") : V("ok"),
        });
        A(proxyCard, { stroke: s.code > 0.5 ? V("ok") : (s.canary > 0.5 ? V("lime") : V("line")) });
        A(proxySub, { text: s.code > 0.5 ? "audience, consent, scope, own upstream token" : "pass-through forwards the presented token", fill: s.code > 0.5 ? V("ok") : V("muted") });
        A(proxyStat, { text: s.canary > 0.5 ? "static credential · status " + D.static_status + " · " + D.canary : (s.code > 0.5 ? "bound · board " + D.alice_board + " · ferry " + D.alice_ferry : ""), fill: s.canary > 0.5 ? V("lime") : V("ok") });
        A(gEval, { opacity: 0.35 + 0.65 * s.eval });
        A(evalSub, { text: s.eval > 0.5 ? D.gates_pass + " of " + D.gates_total + " gates" : "gates waiting" });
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
