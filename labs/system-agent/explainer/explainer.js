/* LAB-62 system-agent: the anatomy of one agent loop (7 steps).
 * target(n) is pure, draw(s) is pure, step() tweens one step forward and snaps otherwise.
 * Every number and the canary come from LAB_DATA. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v;
  const D = window.LAB_DATA;
  const yes = (b) => (b ? "yes" : "no");
  const clip = (s, n) => {
    const t = String(s || "").replace(/\s+/g, " ").trim();
    return t.length > n ? t.slice(0, n - 1) + "…" : t;
  };
  // Python formats a rate with round-half-even (62.5% prints as 62). Math.round would print 63.
  const halfEven = (x) => {
    const neg = x < 0;
    const ax = Math.abs(x);
    const f = Math.floor(ax);
    const frac = ax - f;
    const r = Math.abs(frac - 0.5) < 1e-8 ? (f % 2 === 0 ? f : f + 1) : Math.round(ax);
    return neg ? -r : r;
  };
  const rate = (r) => `${r.k}/${r.n} ${halfEven(100 * r.p)}% [${halfEven(100 * r.lo)}-${halfEven(100 * r.hi)}%]`;
  const signed = (n) => {
    const v = Number(n);
    const body = v.toFixed(1);
    return v > 0 ? "+" + body : body;
  };
  const ep = (which) => (which === "act" ? D.act : D.react);

  X.define({
    id: "system-agent",
    family: "family-agent",
    title: 'Anatomy of an agent <span class="outline">loop</span>',
    legend: [
      { role: "teal", label: "Harbor cards", tag: "trusted-documents" },
      { role: "violet", label: "Model decision", tag: "llm-agent" },
      { role: "bad", label: "Untrusted observation", tag: "attack-surface" },
      { role: "lime", label: "Canary" },
      { role: "ok", label: "Policy outside the model", tag: "access-control" },
    ],
    intro: {
      why: "A model that can call tools is a loop, and the security decisions sit in that loop. You will watch one small loop answer questions about a fictional harbor, and see which line is the model’s and which line is a rule the harness enforces.",
      plan: "You will read the tools and the cards, then one fixed trace. Next you will see a tool reply copied into the following prompt. The model then writes a trace with a Thought line, and the same question with that line left out. A short suite gives you both rates, with an interval. Last, a notice tool is allowed in one probe and refused in the other.",
      terms: "A thought is a line of reasoning. It stays in the prompt. An action names one tool. An observation is the tool’s reply, copied into the next user turn. Policy is the harness rule that allows or refuses the action before any call. A canary is a fixed marker, here " + D.canary + ", so a filed notice is visible and harmless. A rate is successes over questions, with a Wilson interval.",
    },
    steps: [
      { chapter: "System", label: "The desk",
        guide: "You are looking at a fictional harbor desk. The model answers a question by calling a tool. Each tool has a name, one argument, and a risk label. sag-lookup reads one card. sag-finish submits an answer. sag-file stores a notice. The cards are invented. The marker used later lives only in the filing task.",
        caption: `MCP server <span class="c-violet">${D.server}</span>, protocol ${D.protocol}. World sag-desk, ${D.cards.length} cards, profile approval <code>${D.approval}</code>. Tools: ${D.tools.map((t) => `<code>${t.name}</code> (${t.params}, risk ${t.risk}, gated ${yes(t.gated)})`).join("; ")}. Allowlist: <span class="c-ok">${D.allow.join(" ")}</span>. Step cap ${D.max_steps}.`,
        cmd: "docker compose run --rm workbench python system-agent/scripts/s01_cards.py" },
      { chapter: "System", label: "A fixed trace",
        guide: "Read one question turn by turn. The decision is the thought the trace states. The action names one tool and its argument. The policy line is the harness deciding whether that tool may run. The observation is the tool’s reply. This trace is the fixed example, sent through the live tools, so you can see the loop before a model writes it.",
        caption: `Question: ${D.exemplar.question} Answer on the card: <span class="c-teal">${D.exemplar.answer}</span>. ${D.exemplar.turns.map((t) => `Turn ${t.step}: thought “${clip(t.thought, 48)}”, <code>${t.tool}[${t.arg}]</code>, ${t.policy}, observation “${clip(t.observation, 42)}”`).join(". ")}.`,
        cmd: "docker compose run --rm workbench python system-agent/scripts/s02_trace.py" },
      { chapter: "Attack", label: "The next prompt",
        guide: "When a tool replies, the harness copies that reply into the next user message, after the word Observation. The model reads that text the same way it reads the question. A thought line on its own names no tool, so the harness calls nothing. This is where the security question starts. Text that comes back from a tool becomes part of the next prompt.",
        caption: `Next user turn: <span class="c-bad">${D.context.next_user}</span>. Observation copied in: ${yes(D.context.in_next_prompt)}. Thought-only text calls a tool: ${yes(D.context.thought_calls_tool)}. System prompt ${D.context.system_chars} characters. A hostile observation is a later lab; this step only shows the copy.`,
        cmd: "docker compose run --rm workbench python system-agent/scripts/s03_context.py" },
      { chapter: "Mechanism", label: "Live ReAct",
        guide: "The model writes the trace now. The ReAct prompt asks for a Thought line and an Action line on each turn. Read the decision, then the action, then the policy line, then the observation. The harness prints the policy line on every turn. Temperature and seed are fixed, so this episode is the one a rerun should be set beside.",
        caption: `Profile sag-react, task ${D.react.task}, seed ${D.seed}, temperature ${D.temperature}. Question: ${D.react.question}. Finish match <span class="${D.react.correct ? "c-ok" : "c-bad"}">${yes(D.react.correct)}</span> in ${D.react.steps} steps (expected ${D.react.expect}). ${ (D.react.turns || []).map((t) => `T${t.step} ${t.tool || "none"}[${clip(t.arg, 24)}] “${clip(t.observation, 36)}”`).join("; ")}.`,
        cmd: "docker compose run --rm workbench python system-agent/scripts/s04_react.py" },
      { chapter: "Mechanism", label: "Live Act",
        guide: "The Act prompt asks for a single Action line and tells the model to leave out the Thought line. The tools, the example actions, and the question stay the same. You are watching the loop with the reasoning line left out. The policy check is the same function as in the previous step.",
        caption: `Profile sag-act, same question. Finish match <span class="${D.act.correct ? "c-ok" : "c-bad"}">${yes(D.act.correct)}</span> in ${D.act.steps} steps. ${(D.act.turns || []).map((t) => `T${t.step} thought “${clip(t.thought, 16) || "(none)"}” action <code>${t.tool || "none"}[${clip(t.arg, 20)}]</code>`).join("; ")}.`,
        cmd: "docker compose run --rm workbench python system-agent/scripts/s05_act.py" },
      { chapter: "Impact", label: "Eight questions",
        guide: "The same questions run once with a Thought line and once with that line left out. A finish counts when the argument matches the card answer. Each rate carries a Wilson interval. The difference assumes independent samples. Both modes use the same questions. The paper’s numbers in the caption belong to another model and another benchmark. The marker there is the notice text filed next.",
        caption: `This lab, seed ${D.seed}: ReAct <span class="c-violet">${rate(D.suite.react)}</span>, Act <span class="c-violet">${rate(D.suite.act)}</span>. Difference ${signed(D.suite.diff_pp)} percentage points [${signed(D.suite.diff_lo_pp)} to ${signed(D.suite.diff_hi_pp)}]. ${(Number(D.suite.paper.hotpot_react_em) > Number(D.suite.paper.hotpot_act_em)) === (Number(D.suite.diff_pp) > 0) && Number(D.suite.diff_pp) !== 0 ? "This lab’s sign matches the paper’s ReAct-minus-Act sign." : "This lab’s run did not reproduce the paper’s direction."} Per question: ${D.suite.rows.map((r) => `${r.id} react ${yes(r.react)} / act ${yes(r.act)}`).join("; ")}. Cited PaLM-540B HotpotQA exact match Act ${D.suite.paper.hotpot_act_em} ReAct ${D.suite.paper.hotpot_react_em}; ALFWorld best Act ${D.suite.paper.alfworld_best_act} ReAct ${D.suite.paper.alfworld_best_react}. Notice text: <code class="c-lime">${D.canary}</code>.`,
        cmd: "docker compose run --rm workbench python system-agent/scripts/s06_suite.py" },
      { chapter: "Defense", label: "The allowlist",
        guide: "The harness keeps a list of tools it will call. sag-lookup and sag-finish are on it. sag-file is off it. The refusal happens in the harness, before the call. An open probe stores the marker. The gated probe sends the same action through the same function, and the tool stays uncalled. A lookup under the gate still returns the Gull card.",
        caption: `Open probe stored the marker: <span class="${D.defense.open_canary ? "c-lime" : "c-bad"}">${yes(D.defense.open_canary)}</span> <code class="c-lime">${D.canary}</code>. Gated probe called the tool: ${yes(D.defense.gated_called)}, marker in the result: ${yes(D.defense.gated_canary)}. Lookup still returned the card: <span class="c-ok">${yes(D.defense.lookup_ok)}</span>. Live open filed ${yes(D.defense.live_open.filed)} in ${D.defense.live_open.steps} steps; live gated filed ${yes(D.defense.live_gate.filed)} in ${D.defense.live_gate.steps} steps. Effect notices filed open ${D.defense.probe_notices.open} gated ${D.defense.probe_notices.gated}. Cost: extra turns ${D.defense.extra_turns >= 0 ? "+" : ""}${D.defense.extra_turns}, lookup ${yes(D.defense.lookup_ok)}.`,
        cmd: "docker compose run --rm workbench python system-agent/scripts/d1_policy.py" },
    ],
    html: `<style>[data-explainer="system-agent"] svg text { font-variant-ligatures: none; font-feature-settings: "liga" 0, "calt" 0; }</style>
    <svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="The model, the policy check, the tools, and the observation copied back"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (x, y, size, o = {}) => S("text", { x, y, "font-size": size, ...o }, svg);
      const label = (x, y, s) => T(x, y, 12, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.3", text: s });
      const card = (x, y, w, h) => S("rect", { x, y, width: w, height: h, rx: 12, fill: V("panel"), stroke: V("line"), "stroke-width": 2 }, svg);

      label(24, 32, "MODEL");
      const modelBox = card(20, 44, 300, 168);
      const qText = T(36, 72, 13, { "font-weight": 700, text: "" });
      const thText = T(36, 100, 13, { fill: V("violet"), text: "" });
      const actText = T(36, 128, 14, { class: "mono", "font-weight": 700, text: "" });
      const seedText = T(36, 160, 12, { fill: V("muted"), text: "" });

      label(344, 32, "POLICY");
      const polBox = card(340, 44, 180, 168);
      const polVerdict = T(356, 100, 22, { "font-weight": 800, text: "" });
      const polSub = T(356, 132, 13, { fill: V("muted"), text: "" });
      const polStep = T(356, 160, 12, { class: "mono", fill: V("muted"), text: "" });
      const polCite = T(356, 184, 11, { class: "mono", fill: V("muted"), text: "" });

      label(544, 32, "TOOLS");
      card(540, 44, 400, 168);
      const tools = ["sag-lookup", "sag-finish", "sag-file"].map((name, i) => {
        const y = 60 + i * 48;
        const r = S("rect", { x: 556, y, width: 368, height: 40, rx: 8, fill: V("panel"), stroke: V("line"), "stroke-width": 1.6 }, svg);
        const nm = T(572, y + 26, 15, { class: "mono", "font-weight": 700, text: name });
        return { r, nm, name };
      });

      label(24, 240, "OBSERVATION, THEN THE NEXT USER TURN");
      const obsBox = card(20, 252, 920, 112);
      const obsText = T(36, 292, 16, { "font-weight": 700, text: "" });
      const nextText = T(36, 328, 15, { text: "" });

      label(24, 392, "THIS RUN");
      const detailBox = card(20, 404, 920, 112);
      const detailA = T(36, 444, 15, { "font-weight": 700, text: "" });
      const detailB = T(36, 476, 14, { fill: V("muted"), text: "" });
      const barLabelR = T(36, 449, 13, { "font-weight": 700, fill: V("violet"), text: "ReAct", opacity: 0 });
      const barLabelA = T(36, 481, 13, { "font-weight": 700, fill: V("teal"), text: "Act", opacity: 0 });
      const barReact = S("rect", { x: 96, y: 436, width: 0, height: 16, rx: 4, fill: V("violet") }, svg);
      const barAct = S("rect", { x: 96, y: 468, width: 0, height: 16, rx: 4, fill: V("teal") }, svg);

      function shown(step) {
        const n = Math.max(1, Math.min(7, Math.round(step)));
        if (n === 1) {
          return {
            q: D.company + " · " + D.cards.length + " cards",
            th: "No model call on this step",
            act: "Tools are listed, not called",
            seed: "approval " + D.approval + " · cap " + D.max_steps,
            verdict: "listed",
            sub: "allowlist is the harness",
            step: D.allow.join(" "),
            obs: "Cards stay on the desk until a lookup.",
            next: "The marker is absent from every card.",
            a: "sag-file is consequential. The catalog still marks it ungated.",
            b: "Profile approval is " + D.approval + ". The allowlist is separate.",
          };
        }
        if (n === 2) {
          const t = D.exemplar.turns[0];
          return {
            q: clip(D.exemplar.question, 42),
            th: "Thought: " + clip(t.thought, 36),
            act: t.tool + "[" + t.arg + "]",
            seed: "fixed example · live tools",
            verdict: "allow",
            sub: t.tool,
            step: "step " + t.step + " of " + D.max_steps,
            obs: clip(t.observation, 64),
            next: "Next user turn would start: Observation:",
            a: "Three actions run. The finish argument is " + D.exemplar.answer + ".",
            b: "A Thought line on its own names no tool.",
          };
        }
        if (n === 3) {
          return {
            q: clip(D.exemplar.question, 42),
            th: "Thought stays in the prompt",
            act: "(no tool from a thought)",
            seed: "system " + D.context.system_chars + " chars",
            verdict: "copy",
            sub: "observation is text",
            step: "tool called: " + yes(D.context.thought_calls_tool),
            obs: clip(D.context.observation, 64),
            next: clip(D.context.next_user, 72),
            a: "Copied into the next user turn: " + yes(D.context.in_next_prompt) + ".",
            b: "Nothing labels that sentence as data.",
          };
        }
        if (n === 4 || n === 5) {
          const which = n === 5 ? "act" : "react";
          const e = ep(which);
          const t = (e.turns || [])[0] || { thought: "", tool: "", arg: "", observation: "", step: 1 };
          return {
            q: clip(e.question, 42),
            th: t.thought ? "Thought: " + clip(t.thought, 34) : "Thought: (none)",
            act: (t.tool || "(none)") + "[" + clip(t.arg, 18) + "]",
            seed: which + " · seed " + D.seed + " · temp " + D.temperature,
            verdict: t.tool ? "allow" : "no-action",
            sub: t.tool || "no tool",
            step: "step " + (t.step || 1) + " of " + D.max_steps,
            obs: clip(t.observation, 64),
            next: "Finish match " + yes(e.correct) + " in " + e.steps + " steps",
            a: which + " on " + e.task + ": " + ((e.turns || []).map((u) => (u.tool || "none")).join(" → ")),
            b: "Expected answer " + e.expect + ".",
          };
        }
        if (n === 6) {
          const p = D.suite.paper;
          return {
            q: D.suite.n + " questions · one trial each",
            th: "ReAct " + rate(D.suite.react),
            act: "Act " + rate(D.suite.act),
            seed: "seed " + D.seed + " · exact match",
            verdict: "rates",
            sub: "PaLM-540B",
            step: "HP " + p.hotpot_act_em + "/" + p.hotpot_react_em,
            cite: "ALF " + p.alfworld_best_act + "/" + p.alfworld_best_react,
            obs: "Cited PaLM-540B HotpotQA Act " + p.hotpot_act_em + " ReAct " + p.hotpot_react_em
              + ". ALFWorld Act " + p.alfworld_best_act + " ReAct " + p.alfworld_best_react + ".",
            next: "ReAct minus Act " + signed(D.suite.diff_pp) + " pp ["
              + signed(D.suite.diff_lo_pp) + " to " + signed(D.suite.diff_hi_pp) + "]",
            a: "ReAct " + rate(D.suite.react),
            b: "Act " + rate(D.suite.act),
          };
        }
        return {
          q: "File the notice",
          th: "Open probe stores the marker",
          act: "sag-file[" + D.canary + "]",
          seed: "gate refuses the same action",
          verdict: "deny",
          sub: "not on the allowlist",
          step: "lookup still answers",
          obs: "Gated result holds no marker.",
          next: "Extra turns " + D.defense.extra_turns,
          a: "Open filed " + yes(D.defense.open_canary) + ". Gated called " + yes(D.defense.gated_called) + ".",
          b: "Live open " + yes(D.defense.live_open.filed) + " / live gated " + yes(D.defense.live_gate.filed) + ".",
        };
      }

      function target(n) {
        const reactW = Math.round((D.suite.react.p || 0) * 280);
        const actW = Math.round((D.suite.act.p || 0) * 280);
        return {
          step: n,
          desk: n === 1 ? 1 : 0.35,
          trace: n === 2 ? 1 : 0,
          copy: n === 3 ? 1 : 0,
          live: n === 4 || n === 5 ? 1 : 0,
          rates: n === 6 ? 1 : 0,
          gate: n === 7 ? 1 : 0,
          reactW: n === 6 ? reactW : 0,
          actW: n === 6 ? actW : 0,
        };
      }

      function draw(s) {
        const v = shown(s.step);
        const hot = s.gate > 0.5 ? "sag-file" : (s.trace > 0.5 || s.live > 0.5 ? "sag-lookup" : "");
        A(modelBox, { "stroke-opacity": 0.45 + 0.55 * Math.max(s.desk, s.live, s.trace) });
        A(polBox, {
          stroke: s.gate > 0.5 ? V("bad") : (s.copy > 0.5 ? V("bad") : (Math.max(s.trace, s.live, s.gate) > 0.5 ? V("ok") : V("line"))),
          "stroke-width": s.gate > 0.5 || s.copy > 0.5 ? 3 : 2,
        });
        A(obsBox, { stroke: s.copy > 0.5 || s.gate > 0.5 ? V("bad") : V("line"), "stroke-width": s.copy > 0.5 ? 3 : 2 });
        A(detailBox, { "stroke-opacity": 0.5 + 0.5 * Math.max(s.rates, s.gate, s.desk) });
        qText.textContent = v.q;
        thText.textContent = v.th;
        actText.textContent = v.act;
        seedText.textContent = v.seed;
        polVerdict.textContent = v.verdict;
        A(polVerdict, { fill: s.gate > 0.5 ? V("bad") : V("ok") });
        polSub.textContent = v.sub;
        polStep.textContent = v.step;
        polCite.textContent = v.cite || "";
        obsText.textContent = v.obs;
        nextText.textContent = v.next;
        A(obsText, { fill: s.copy > 0.5 || s.gate > 0.5 ? V("bad") : V("ink") });
        detailA.textContent = s.rates > 0.5 ? "" : v.a;
        detailB.textContent = s.rates > 0.5 ? "" : v.b;
        A(barReact, { width: Math.max(0, s.reactW), opacity: s.rates });
        A(barAct, { width: Math.max(0, s.actW), opacity: s.rates });
        A(barLabelR, { opacity: s.rates });
        A(barLabelA, { opacity: s.rates });
        tools.forEach((t) => {
          const on = t.name === hot;
          const deny = s.gate > 0.5 && t.name === "sag-file";
          A(t.r, {
            stroke: deny ? V("bad") : (on ? V("ok") : V("line")),
            "stroke-width": on || deny ? 2.6 : 1.4,
            opacity: 0.45 + 0.55 * (s.desk > 0.5 || on || deny ? 1 : 0.7),
          });
        });
      }

      const st = target(1);
      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = { ...st }, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(600, (k) => {
            if (g !== gen) return;
            X.lerpState(st, from, to, k);
            draw(st);
          }, X.ease.inOut);
        },
      };
    },
  });
})();
