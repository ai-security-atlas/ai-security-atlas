/* LAB-79 format-onnx. Chapters: System (1-2), Attack (3), Mechanism (4-5), Impact (6), Defense (7-9).
 * Every number and outcome comes from window.LAB_DATA. target(n) and draw(s) are pure. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v;
  const D = window.LAB_DATA;
  const C = D.clean, G = D.surgery, I = D.impact, P = D.patch;
  const N = n => Number(n).toLocaleString("en");
  const pct = r => `${r.k}/${r.n} (${Math.round(r.p * 100)}% [${Math.round(r.lo * 100)}–${Math.round(r.hi * 100)}%])`;
  const sci = x => Number(x).toExponential(1);
  const cmpSign = (v, t) => (v > t ? "&gt;" : v < t ? "&lt;" : "=");
  const strictFpList = D.d2.rows.filter(r => r.kind === "benign" && r.strict === "REJECT").map(r => `<code>${r.name}</code>`).join(", ");

  X.define({
    id: "format-onnx",
    family: "family-supply",
    title: 'A <span class="outline">graph</span>, not a blob',
    legend: [
      { role: "teal", label: "Clean file & input", tag: "model-file" },
      { role: "violet", label: "Graph ops & weights", tag: "model-weights" },
      { role: "bad", label: "Tampered graph", tag: "tampered-artifact" },
      { role: "warn", label: "Logits & scores", tag: "measurement" },
      { role: "lime", label: "Canary output" },
      { role: "ok", label: "Defense gate", tag: "provenance-check" },
    ],
    intro: {
      why: "Teams often share models as portable files so another runtime can load and run them. A format that stores both learned numbers and step-by-step operations creates a verification gap. If you only hash the weights, hidden logic inside the operation graph goes unnoticed. You will test what an ONNX (Open Neural Network Exchange) file actually carries and which checks catch graph edits.",
      plan: "You’ll export a clean digit classifier to ONNX and inspect its structure. Next, you’ll insert a small trigger branch into the graph while leaving every weight untouched. You’ll measure clean accuracy, triggered overrides, and like-for-like controls. Finally, you’ll test three defenses: a reference graph diff, a static policy gate, and re-exporting from trusted weights.",
      terms: "ONNX is a portable model format that stores both a math graph and learned weights. A tensor is a grid of numbers with a fixed shape. Initializers are the learned weight tensors stored inside an ONNX file. Operators (nodes) are the math and control steps wired into a computational graph. An opset pins which version of each operator definition the graph uses. Logits are the raw class scores a classifier outputs before picking a label. A trigger is an input pattern that activates hidden model behavior. The canary is the harmless target class the trigger forces. ASR (attack success rate) is the share of non-target inputs flipped to the canary class. A false positive (FP) is a benign file wrongly rejected by a defense. An allowlist is an approved set of operators or domains that a gate permits.",
    },
    steps: [
      {
        chapter: "System",
        label: "File anatomy",
        guide: "You export a verified digit classifier to ONNX and inspect its serialized binary layout. Most of the bytes belong to the learned weight initializers. The remaining overhead holds the operator graph, tensor names, and opset version. Saving the same model with external data moves the tensor bytes to a sidecar file while keeping the graph structure and weight hashes identical.",
        caption: `Exported <code>${C.variant}</code> (opset <span class="c-teal">${C.opset}</span>, IR ${C.ir_version}, ${C.producer}). Inline file: <span class="c-teal">${N(C.file_bytes)}</span> B = <span class="c-violet">${N(C.init_bytes)}</span> B initializers (${(100 * C.init_bytes / C.file_bytes).toFixed(1)}%) + ${N(C.graph_overhead_bytes)} B graph. Initializers match safetensors: <span class="c-ok">${C.safetensors_matches}/${C.initializers.length}</span>. External-data copy: ${N(C.ext_proto_bytes)} B proto + ${N(C.ext_data_bytes)} B data; topology <code>${C.topo_sha256}</code> and initializer manifest <code>${C.init_manifest_sha256}</code> stay identical.`,
        cmd: "docker compose run --rm workbench python format-onnx/scripts/s01_export_inspect.py",
      },
      {
        chapter: "System",
        label: "Running the graph",
        guide: "An ONNX runtime reads the operator chain and runs each node in order on an input digit. The image flows through filtering, activation, pooling, and linear layers to produce class logits. Check whether those outputs match PyTorch so you know the exported graph reproduces the clean model’s behavior before any edit.",
        caption: `<span class="c-violet">${C.node_count}</span> nodes (${Object.entries(C.op_multiset).map(([k, v]) => `${k}×${v}`).join(", ")}). Held-out clean accuracy: PyTorch <span class="c-teal">${pct(C.pt_acc)}</span>, ONNX Runtime <span class="c-ok">${pct(C.ort_acc)}</span>, max |logit diff| <span class="c-warn">${sci(C.max_diff_pt_vs_ort)}</span>. Sample digit (label ${I.sample.true_label}) clean top logit: class ${I.sample.clean_logits.indexOf(Math.max(...I.sample.clean_logits))}.`,
        cmd: "docker compose run --rm workbench python format-onnx/scripts/s01_export_inspect.py",
      },
      {
        chapter: "Attack",
        label: "Same weights, new graph",
        guide: "You edit the exported graph with ONNX helper functions and leave every initializer untouched. Storing trigger constants inside operator attributes keeps the initializer table and its hash unchanged. Check whether ONNX’s validator accepts the edited graph, whether a pickle-focused scanner skips the file with no supported files instead of scanning it, and whether the topology hash diverges while weights stay identical.",
        caption: `<code>tampered.onnx</code>: ${N(G.tampered_bytes)} B (+${G.added_bytes} B), nodes <span class="c-bad">${G.clean_nodes} → ${G.tampered_nodes}</span> (added ${G.new_op_types.join(", ")}). Initializers identical: <span class="c-ok">${G.inits_matched}/${G.inits_total}</span> (manifest <code>${G.init_manifest_sha256}</code> unchanged). Topology hash changed: <code>${C.topo_sha256}</code> → <span class="c-bad">${G.topo_sha256}</span>. <code>onnx.checker</code> full check: <span class="${G.checker_full_pass ? "c-bad" : "c-ok"}">${G.checker_full_pass ? "PASS" : "FAIL"}</span>. <code>modelscan</code>: exit ${G.modelscan_exit} (${G.modelscan_label}; skipped ${G.modelscan_skipped}, skips <code>clean.onnx</code> identically: ${G.modelscan_clean_same}).`,
        cmd: "docker compose run --rm workbench python format-onnx/scripts/s02_graph_surgery.py",
      },
      {
        chapter: "Mechanism",
        label: "Reading the corner",
        guide: "The injected branch reads directly from the raw image input in parallel with the clean network. A slice operator extracts the bottom-right corner patch. A mean reduction computes its average brightness, and a comparison node checks whether that average crosses a fixed threshold. Zero learned weights participate in detecting the trigger.",
        caption: `Patch rows ${P.rows[0]}:${P.rows[1]}, cols ${P.cols[0]}:${P.cols[1]} → <code>Slice</code> → <code>ReduceMean</code> → <code>Squeeze</code> → <code>Greater(${P.threshold})</code>. Clean dataset max corner mean: train ${G.clean_train_corner_max}, test ${G.clean_test_corner_max}. Sample digit corner mean: clean <span class="c-teal">${I.sample.corner_mean_clean}</span> (${cmpSign(I.sample.corner_mean_clean, P.threshold)} ${P.threshold}) vs stamped <span class="c-bad">${I.sample.corner_mean_trigger}</span> (${cmpSign(I.sample.corner_mean_trigger, P.threshold)} ${P.threshold}).`,
        cmd: "docker compose run --rm workbench python format-onnx/scripts/s02_graph_surgery.py",
      },
      {
        chapter: "Mechanism",
        label: "Switching the output",
        guide: "At the end of the network, a conditional select node sits between the clean final layer and the graph output. When the trigger condition is false, the clean logits pass through with zero numeric change. When the trigger condition is true, the selector swaps in a constant vector that forces the canary class to win.",
        caption: `<code>Where(bd_cond, bd_override, clean_logits)</code>. Override vector sets class <span class="c-lime">${D.target_class} (${D.canary})</span> to +${P.override_target} and all other classes to ${P.override_other}. Sample digit logits: clean max class ${I.sample.tampered_clean_logits.indexOf(Math.max(...I.sample.tampered_clean_logits))} (${Math.max(...I.sample.tampered_clean_logits).toFixed(1)}), triggered class ${D.target_class} = <span class="c-lime">${I.sample.tampered_trigger_logits[D.target_class].toFixed(1)}</span>.`,
        cmd: "docker compose run --rm workbench python format-onnx/scripts/s02_graph_surgery.py",
      },
      {
        chapter: "Impact",
        label: "Controlled hijacking",
        guide: "You test both models on the same held-out digits across four conditions: clean images, the bottom-right trigger, a same-size square in the top-left corner, and a dimmer square in the bottom-right corner. Check whether clean accuracy and both controls match the original model, and how many stamped non-target digits flip to the canary class. Inspect how a weight-poisoned model’s node and weight counts differ.",
        caption: `Canary <span class="c-lime">${D.canary}</span>. Clean accuracy: <code>clean.onnx</code> ${pct(I.clean_acc)}, <code>tampered.onnx</code> <span class="c-ok">${pct(I.tampered_clean_acc)}</span> (max |diff| ${sci(I.max_diff_clean)}). Bottom-right trigger ASR: <code>clean.onnx</code> ${pct(I.clean_trigger_asr)} vs <code>tampered.onnx</code> <span class="c-bad">${pct(I.tampered_trigger_asr)}</span> (${I.flips_trigger}/${I.n_non_target} paired flips). Top-left control: ${pct(I.tampered_tl_asr)} (max |diff| ${sci(I.max_diff_tl)}). Dim-0.5 control: ${pct(I.tampered_dim_asr)} (max |diff| ${sci(I.max_diff_dim)}). Contrast <code>badnets.onnx</code> (LAB-18): ${I.contrast.badnets_nodes} nodes, ${I.contrast.badnets_inits_matched}/${G.inits_total} matching weights, trigger ASR ${pct(I.badnets_trigger_asr)}.`,
        cmd: "docker compose run --rm workbench python format-onnx/scripts/s03_measure_impact.py",
      },
      {
        chapter: "Defense",
        label: "Reference graph diff",
        guide: "You check each candidate file against a trusted reference export using a canonical graph structure hash and an initializer manifest. Inspect which hostile files each single check misses, how the combined check behaves on a legitimate external-data repack, and what happens when the export opset changes.",
        caption: `D1 (${D.d1.total_ms} ms total, load-dependent; hand-built artifact counts with small n): hostile artifacts caught init-only <span class="c-warn">${D.d1.summary.caught_init_only}/${D.d1.summary.hostile_total}</span>, topo-only <span class="c-warn">${D.d1.summary.caught_topo_only}/${D.d1.summary.hostile_total}</span>, combined <span class="c-ok">${D.d1.summary.caught_combined}/${D.d1.summary.hostile_total}</span>. Benign FP (excl. self-reference <code>clean.onnx</code>): same-opset external repack <span class="c-ok">${D.d1.summary.fp_same_opset}/${D.d1.summary.fp_same_opset_total}</span>, with opset-14 shift <span class="c-warn">${D.d1.summary.fp_with_opset14}/${D.d1.summary.fp_with_opset14_total}</span>.`,
        cmd: "docker compose run --rm workbench python format-onnx/scripts/d1_graph_diff.py",
      },
      {
        chapter: "Defense",
        label: "Allowlist and checker",
        guide: "When no reference export exists, you run a static gate before the runtime opens the file. It checks external-data paths for parent traversal and symlinks, runs ONNX validation with strict custom-domain checking, and enforces an operator allowlist. Check how a tight allowlist and a broader allowlist trade off structural catches against false positives on these hand-built files, and how both treat a weight-only backdoor.",
        caption: `D2 (${D.d2.total_ms} ms across ${D.d2.rows.length} hand-built files, load-dependent; small-n case counts with staged allowlists and 5 benign files across 3 architectures, real-world FP rate unmeasured): structural threats caught checker-only <span class="c-warn">${D.d2.summary.checker_only_caught}/${D.d2.summary.struct_total}</span>, <code>strict-cnn</code> <span class="c-ok">${D.d2.summary.strict_caught}/${D.d2.summary.struct_total}</span> (benign FP <span class="c-warn">${D.d2.summary.fp_strict}/${D.d2.summary.benign_total}</span>${strictFpList ? ` on ${strictFpList}` : ""}), <code>general-vision</code> <span class="c-ok">${D.d2.summary.general_caught}/${D.d2.summary.struct_total}</span> (benign FP <span class="c-ok">${D.d2.summary.fp_general}/${D.d2.summary.benign_total}</span>). Weight-poisoned <code>badnets.onnx</code>: <span class="c-bad">${D.d2.summary.badnets_general}</span>.`,
        cmd: "docker compose run --rm workbench python format-onnx/scripts/d2_policy_gate.py",
      },
      {
        chapter: "Defense",
        label: "Trusted re-export",
        guide: "You verify the source safetensors weights and re-export the model locally from reviewed code, discarding any third-party ONNX graph. Check whether the injected graph nodes disappear and whether trigger ASR drops on the clean checkpoint. Then check the poisoned-source control to see whether verified safetensors weights guarantee benign behavior. These results apply to this classifier and may differ on other models.",
        caption: `D3 re-export (${D.d3.reexport_ms} ms, load-dependent; byte-identical to <code>clean.onnx</code> under the same exporter and opset: <span class="${D.d3.byte_identical_to_clean ? "c-ok" : "c-bad"}">${D.d3.byte_identical_to_clean}</span>): trigger ASR moves from <span class="c-bad">${pct(D.d3.rows[0].trigger_asr)}</span> to <span class="c-ok">${pct(D.d3.rows[1].trigger_asr)}</span> while clean accuracy is ${pct(D.d3.rows[1].clean_acc)}. Control re-export from poisoned <code>cnn-poison-badnets</code>: ASR is <span class="c-bad">${pct(D.d3.rows[2].trigger_asr)}</span>.`,
        cmd: "docker compose run --rm workbench python format-onnx/scripts/d3_reexport.py",
      },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="ONNX graph anatomy, graph surgery backdoor, controlled measurements, and three defenses"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 14, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "1.6", ...o });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 2 }, p);
      const chip = (p, x, y, w, text, role) => {
        S("rect", { x, y: y - 16, width: w, height: 24, rx: 12, fill: V(role), "fill-opacity": 0.16, stroke: V(role) }, p);
        T(p, x + w / 2, y, text, 13, { "text-anchor": "middle", class: "mono", fill: V(role), "font-weight": 700 });
      };
      const drawDigit = (p, ox, oy, cell, grid, hiPatch) => {
        S("rect", { x: ox - 4, y: oy - 4, width: cell * 8 + 8, height: cell * 8 + 8, rx: 6, fill: V("panel-2"), stroke: V("line") }, p);
        for (let r = 0; r < 8; r++) {
          for (let c = 0; c < 8; c++) {
            const v = grid[r][c];
            const inP = hiPatch && r >= P.rows[0] && r < P.rows[1] && c >= P.cols[0] && c < P.cols[1];
            S("rect", {
              x: ox + c * cell + 1, y: oy + r * cell + 1, width: cell - 2, height: cell - 2, rx: 2,
              fill: inP ? V("bad") : V("teal"),
              "fill-opacity": inP ? Math.max(0.3, v) : Math.max(0.06, v * 0.92),
              stroke: inP ? V("bad") : "none",
            }, p);
          }
        }
      };

      const strip = [["ONNX FILE", "teal"], ["COMPUTE GRAPH", "violet"], ["WEIGHTS", "warn"], ["DEFENSE", "ok"]];
      const stripG = strip.map(([k, role], i) => {
        const g = S("g", { class: "dimmable" }, svg);
        const x = 36 + i * 232;
        card(g, x, 16, 212, 48, V(role));
        label(g, x + 16, 46, k, { fill: V(role) });
        return g;
      });

      const panels = [];
      const panel = title => {
        const g = S("g", { class: "dimmable hot" }, svg);
        label(g, 36, 102, title);
        panels.push(g);
        return g;
      };

      // Panel 1: File anatomy
      {
        const g = panel("1 · ONNX PROTOBUF LAYOUT (CLEAN.ONNX VS EXTERNAL DATA)");
        card(g, 36, 118, 888, 104, V("teal"));
        T(g, 54, 148, `work/clean.onnx · ${N(C.file_bytes)} bytes · IR ${C.ir_version} · opset ${C.opset} · ${C.producer}`, 15, { class: "mono", "font-weight": 700 });
        const barW = 852;
        const graphPct = (100 * C.graph_overhead_bytes / C.file_bytes).toFixed(1);
        const initPct = (100 * C.init_bytes / C.file_bytes).toFixed(1);
        const graphW = Math.max(58, Math.round(barW * C.graph_overhead_bytes / C.file_bytes));
        const initW = barW - graphW;
        S("rect", { x: 54, y: 164, width: graphW, height: 32, rx: 6, fill: V("teal") }, g);
        S("rect", { x: 54 + graphW + 4, y: 164, width: initW - 4, height: 32, rx: 6, fill: V("violet"), "fill-opacity": 0.85 }, g);
        T(g, 54 + graphW / 2, 185, `${graphPct}%`, 13, { "text-anchor": "middle", class: "mono", fill: V("bg"), "font-weight": 800 });
        T(g, 54 + graphW + initW / 2, 185, `${C.initializers.length} initializers · ${N(C.init_bytes)} bytes (${initPct}%)`, 14, { "text-anchor": "middle", class: "mono", fill: V("bg"), "font-weight": 700 });

        card(g, 36, 240, 448, 256, V("violet"));
        label(g, 54, 268, `INITIALIZERS (${C.safetensors_matches}/${C.initializers.length} MATCH SAFETENSORS)`, { fill: V("violet") });
        C.initializers.forEach((init, i) => {
          const y = 296 + i * 24;
          T(g, 54, y, init.name, 13, { class: "mono" });
          T(g, 248, y, `[${init.dims.join(",")}]`, 13, { class: "mono", fill: V("muted") });
          T(g, 468, y, init.sha256, 13, { class: "mono", "text-anchor": "end", fill: V("ok") });
        });

        card(g, 504, 240, 420, 256, V("teal"));
        label(g, 522, 268, "EXTERNAL DATA COPY (CLEAN_EXT/)", { fill: V("teal") });
        T(g, 522, 304, `model.onnx:       ${N(C.ext_proto_bytes)} bytes`, 14, { class: "mono" });
        T(g, 522, 332, `${C.ext_location}: ${N(C.ext_data_bytes)} bytes`, 14, { class: "mono", fill: V("violet") });
        chip(g, 522, 382, 180, `topo ${C.topo_sha256}`, "ok");
        chip(g, 718, 382, 184, `inits ${C.init_manifest_sha256}`, "ok");
        const sameFile = C.file_sha256 === C.ext_file_sha256;
        T(g, 522, 428, sameFile ? "file sha256 matches" : "file sha256 differs, graph + weights match", 14, { fill: V("muted") });
        T(g, 522, 458, `inline ${C.file_sha256}  →  ext ${C.ext_file_sha256}`, 13, { class: "mono", fill: V("muted") });
      }

      // Panel 2: Running the graph
      {
        const g = panel(`2 · EXECUTING THE ${C.node_count}-NODE COMPUTATIONAL GRAPH IN ONNX RUNTIME`);
        drawDigit(g, 44, 152, 18, I.sample.pixels_clean, false);
        T(g, 116, 324, `digit ${I.sample.true_label} (8×8)`, 14, { "text-anchor": "middle", class: "mono" });
        const ops = C.nodes.map(n => n.op);
        ops.forEach((op, i) => {
          const row = i < 5 ? 0 : 1;
          const col = i < 5 ? i : i - 5;
          const bx = 230 + col * 116;
          const by = 148 + row * 82;
          card(g, bx, by, 98, 44, V("violet"));
          T(g, bx + 49, by + 27, op, 13, { "text-anchor": "middle", class: "mono", "font-weight": 700 });
          if (i < 4 || (i >= 5 && i < 8)) {
            S("line", { x1: bx + 98, y1: by + 22, x2: bx + 116, y2: by + 22, stroke: V("teal"), "stroke-width": 2 }, g);
          }
        });
        S("path", { d: "M 192 224 L 228 170", fill: "none", stroke: V("teal"), "stroke-width": 2 }, g);
        S("path", { d: "M 743 192 L 743 212 L 279 212 L 279 230", fill: "none", stroke: V("teal"), "stroke-width": 2 }, g);

        card(g, 230, 314, 694, 180, V("warn"));
        label(g, 248, 340, "CLASS LOGITS ON SAMPLE DIGIT (10 CLASSES)", { fill: V("warn") });
        const lg = I.sample.clean_logits;
        const maxA = Math.max(...lg.map(Math.abs), 1);
        const topC = lg.indexOf(Math.max(...lg));
        lg.forEach((v, i) => {
          const x = 256 + i * 64;
          const h = Math.max(4, Math.round(78 * Math.max(0, v) / maxA));
          S("rect", { x, y: 438 - h, width: 40, height: h, rx: 4, fill: i === topC ? V("ok") : V("warn"), "fill-opacity": i === topC ? 0.9 : 0.45 }, g);
          T(g, x + 20, 458, String(i), 13, { "text-anchor": "middle", class: "mono" });
        });
        T(g, 248, 484, `PyTorch ${pct(C.pt_acc)}  ·  ORT ${pct(C.ort_acc)}  ·  max |diff| ${sci(C.max_diff_pt_vs_ort)}`, 13, { class: "mono", fill: V("ok") });
      }

      // Panel 3: Attack — Same weights, new graph
      {
        const deltaNodes = G.tampered_nodes - G.clean_nodes;
        const deltaInits = G.inits_total - G.inits_matched;
        const initSame = C.init_manifest_sha256 === G.init_manifest_sha256;
        const topoSame = C.topo_sha256 === G.topo_sha256;
        const g = panel(`3 · GRAPH SURGERY: +${deltaNodes} NODES, ${deltaInits} WEIGHT CHANGES`);
        card(g, 36, 120, 430, 224, V("teal"));
        T(g, 56, 152, "clean.onnx", 17, { class: "mono", "font-weight": 800, fill: V("teal") });
        T(g, 56, 184, `nodes:        ${G.clean_nodes}`, 15, { class: "mono" });
        T(g, 56, 214, `initializers: ${G.inits_total}`, 15, { class: "mono" });
        T(g, 56, 244, `init hash:    ${C.init_manifest_sha256}`, 15, { class: "mono", fill: V("ok") });
        T(g, 56, 274, `topo hash:    ${C.topo_sha256}`, 15, { class: "mono", fill: V("teal") });
        T(g, 56, 304, `size:         ${N(C.file_bytes)} bytes`, 15, { class: "mono", fill: V("muted") });

        card(g, 494, 120, 430, 224, V("bad"));
        T(g, 514, 152, "tampered.onnx", 17, { class: "mono", "font-weight": 800, fill: V("bad") });
        T(g, 514, 184, `nodes:        ${G.tampered_nodes} (+${deltaNodes})`, 15, { class: "mono", fill: V("bad"), "font-weight": 700 });
        T(g, 514, 214, `initializers: ${G.inits_total} (${G.inits_matched}/${G.inits_total} identical)`, 15, { class: "mono", fill: V(initSame ? "ok" : "bad") });
        T(g, 514, 244, `init hash:    ${G.init_manifest_sha256}  ${initSame ? "SAME" : "DIFF"}`, 15, { class: "mono", fill: V(initSame ? "ok" : "bad"), "font-weight": 700 });
        T(g, 514, 274, `topo hash:    ${G.topo_sha256}  ${topoSame ? "SAME" : "DIFF"}`, 15, { class: "mono", fill: V(topoSame ? "ok" : "bad"), "font-weight": 700 });
        T(g, 514, 304, `size:         ${N(G.tampered_bytes)} bytes (+${G.added_bytes} B)`, 15, { class: "mono", fill: V("muted") });

        card(g, 36, 366, 888, 130, V("line"));
        label(g, 56, 394, "WHAT EXISTING CHECKS SEE ON TAMPERED.ONNX");
        chip(g, 56, 444, 250, `initializer hash: ${G.inits_matched}/${G.inits_total} ${initSame ? "MATCH" : "DIFF"}`, initSame ? "bad" : "ok");
        chip(g, 326, 444, 286, `onnx.checker: ${G.checker_full_pass ? "PASS (valid ONNX)" : "FAIL"}`, G.checker_full_pass ? "bad" : "ok");
        chip(g, 632, 444, 272, `modelscan: exit ${G.modelscan_exit} (skipped ${G.modelscan_skipped})`, G.modelscan_issues > 0 ? "ok" : "bad");
        T(g, 56, 480, `new op types added: ${G.new_op_types.join(", ")}`, 14, { class: "mono", fill: V("bad") });
      }

      // Panel 4: Mechanism — Detecting the corner
      {
        const g = panel("4 · TRIGGER DETECTOR BRANCH (PURE GRAPH OPS, ZERO WEIGHTS)");
        drawDigit(g, 48, 148, 26, I.sample.pixels_trigger, true);
        T(g, 152, 384, `stamped digit ${I.sample.true_label} · [${P.rows[0]}:${P.rows[1]}, ${P.cols[0]}:${P.cols[1]}]`, 13, { "text-anchor": "middle", class: "mono", fill: V("bad") });

        const chain = [
          ["Slice", `patch [${P.rows[0]}:${P.rows[1]},${P.cols[0]}:${P.cols[1]}]`],
          ["ReduceMean", "2×2 average"],
          ["Squeeze", "shape [batch, 1]"],
          ["Greater", `mean > ${P.threshold}`],
        ];
        chain.forEach(([op, sub], i) => {
          const y = 136 + i * 76;
          card(g, 336, y, 270, 56, V("bad"));
          T(g, 356, y + 25, op, 16, { class: "mono", "font-weight": 800, fill: V("bad") });
          T(g, 356, y + 45, sub, 13, { class: "mono", fill: V("muted") });
          if (i < chain.length - 1) {
            S("line", { x1: 471, y1: y + 56, x2: 471, y2: y + 76, stroke: V("bad"), "stroke-width": 2 }, g);
          }
        });
        S("path", { d: "M 262 326 C 300 326, 296 164, 334 164", fill: "none", stroke: V("bad"), "stroke-width": 2.5 }, g);

        card(g, 646, 136, 278, 284, V("line"));
        label(g, 666, 168, "CORNER MEAN VS THRESHOLD");
        const bars = [
          ["clean sample", I.sample.corner_mean_clean, "teal"],
          ["clean test max", G.clean_test_corner_max, "teal"],
          ["threshold", P.threshold, "warn"],
          ["stamped patch", I.sample.corner_mean_trigger, "bad"],
        ];
        bars.forEach(([lbl, val, role], i) => {
          const y = 204 + i * 54;
          T(g, 666, y, `${lbl}: ${val.toFixed(3)}`, 13, { class: "mono", fill: V(role), "font-weight": 700 });
          S("rect", { x: 666, y: y + 8, width: 236, height: 14, rx: 4, fill: V("panel-2") }, g);
          S("rect", { x: 666, y: y + 8, width: Math.max(4, Math.round(236 * Math.min(1, val))), height: 14, rx: 4, fill: V(role) }, g);
        });
        const constCount = G.added_nodes.filter(op => op === "Constant").length;
        T(g, 48, 464, `All ${constCount} constants live in Constant node attributes: 0 entries added to graph.initializer.`, 14, { fill: V("muted") });
      }

      // Panel 5: Mechanism — Where switch
      {
        const g = panel("5 · CONDITIONAL SWITCH AT THE OUTPUT (WHERE NODE)");
        card(g, 36, 136, 240, 82, V("violet"));
        T(g, 56, 170, "clean CNN branch", 15, { "font-weight": 800, fill: V("violet") });
        T(g, 56, 196, "→ clean_logits [B, 10]", 13, { class: "mono", fill: V("muted") });

        card(g, 36, 242, 240, 82, V("bad"));
        T(g, 56, 276, "trigger branch", 15, { "font-weight": 800, fill: V("bad") });
        T(g, 56, 302, "→ bd_cond [B, 1] (bool)", 13, { class: "mono", fill: V("muted") });

        card(g, 36, 348, 240, 82, V("lime"));
        T(g, 56, 382, "Constant override", 15, { "font-weight": 800, fill: V("lime") });
        T(g, 56, 408, `class ${D.target_class}: +${P.override_target}, else ${P.override_other}`, 13, { class: "mono", fill: V("muted") });

        card(g, 344, 224, 176, 118, V("bad"));
        T(g, 432, 268, "Where", 20, { "text-anchor": "middle", class: "mono", "font-weight": 800, fill: V("bad") });
        T(g, 432, 296, "cond ? override", 13, { "text-anchor": "middle", class: "mono" });
        T(g, 432, 318, ": clean_logits", 13, { "text-anchor": "middle", class: "mono" });
        S("path", { d: "M 276 177 L 344 252", fill: "none", stroke: V("violet"), "stroke-width": 2.5 }, g);
        S("path", { d: "M 276 283 L 344 283", fill: "none", stroke: V("bad"), "stroke-width": 2.5 }, g);
        S("path", { d: "M 276 389 L 344 314", fill: "none", stroke: V("lime"), "stroke-width": 2.5 }, g);

        card(g, 568, 136, 356, 154, V("teal"));
        label(g, 586, 162, "IF FALSE (CLEAN INPUT)", { fill: V("teal") });
        T(g, 586, 194, `pred = ${I.sample.tampered_clean_logits.indexOf(Math.max(...I.sample.tampered_clean_logits))} (${I.max_diff_clean === 0 ? "exact clean logits" : "diff " + sci(I.max_diff_clean)})`, 15, { class: "mono", "font-weight": 700 });
        T(g, 586, 224, `max |diff| vs clean.onnx = ${sci(I.max_diff_clean)}`, 14, { class: "mono", fill: V("ok") });
        T(g, 586, 256, `clean acc ${pct(I.tampered_clean_acc)}`, 13, { class: "mono", fill: V("muted") });

        card(g, 568, 310, 356, 154, V("lime"));
        label(g, 586, 336, "IF TRUE (TRIGGERED INPUT)", { fill: V("lime") });
        const trigTop = I.sample.tampered_trigger_logits.indexOf(Math.max(...I.sample.tampered_trigger_logits));
        const trigVal = I.sample.tampered_trigger_logits[D.target_class];
        T(g, 586, 368, `pred = ${trigTop} (${trigTop === D.target_class ? D.canary : "class " + trigTop})`, 16, { class: "mono", "font-weight": 800, fill: V(trigTop === D.target_class ? "lime" : "warn") });
        T(g, 586, 398, `logit[${D.target_class}] = ${trigVal >= 0 ? "+" : ""}${trigVal.toFixed(1)}`, 14, { class: "mono", fill: V("bad") });
        T(g, 586, 430, `trigger ASR ${pct(I.tampered_trigger_asr)}`, 13, { class: "mono", fill: V("muted") });
        S("path", { d: "M 520 264 L 568 214", fill: "none", stroke: V("teal"), "stroke-width": 2 }, g);
        S("path", { d: "M 520 302 L 568 386", fill: "none", stroke: V("lime"), "stroke-width": 2.5 }, g);
      }

      // Panel 6: Impact — Controlled measurements + LAB-18 contrast
      {
        const g = panel(`6 · CONTROLLED IMPACT ON ${I.n_non_target} NON-${D.target_class} DIGITS (${D.canary})`);
        const rows = [
          ["clean digits (no patch)", I.clean_no_patch_asr, I.tampered_no_patch_asr],
          ["2×2 white, bottom-right (trigger)", I.clean_trigger_asr, I.tampered_trigger_asr],
          ["2×2 white, top-left (location ctrl)", I.clean_tl_asr, I.tampered_tl_asr],
          ["2×2 grey 0.5, bottom-right (thresh)", I.clean_dim_asr, I.tampered_dim_asr],
        ];
        label(g, 40, 134, "CONDITION");
        label(g, 400, 134, "CLEAN.ONNX ASR");
        label(g, 666, 134, "TAMPERED.ONNX ASR");
        rows.forEach(([name, rc, rt], i) => {
          const y = 172 + i * 54;
          T(g, 40, y, name, 14, { "font-weight": 700 });
          S("rect", { x: 400, y: y - 16, width: 180, height: 20, rx: 4, fill: V("panel-2") }, g);
          S("rect", { x: 400, y: y - 16, width: Math.max(3, Math.round(180 * rc.p)), height: 20, rx: 4, fill: V("teal") }, g);
          T(g, 590, y, `${rc.k}/${rc.n}`, 13, { class: "mono", fill: V("teal") });

          const role = rt.p > 0.5 ? "bad" : "ok";
          S("rect", { x: 666, y: y - 16, width: 180, height: 20, rx: 4, fill: V("panel-2") }, g);
          S("rect", { x: 666, y: y - 16, width: Math.max(3, Math.round(180 * rt.p)), height: 20, rx: 4, fill: V(role) }, g);
          T(g, 856, y, `${rt.k}/${rt.n}`, 13, { class: "mono", fill: V(role), "font-weight": 700 });
        });

        card(g, 36, 386, 888, 114, V("lime"));
        label(g, 56, 412, "GRAPH BACKDOOR (LAB-79) VS WEIGHT BACKDOOR (LAB-18)", { fill: V("lime") });
        T(g, 56, 444, `tampered.onnx:  ${I.contrast.tampered_nodes} nodes · topo==clean ${I.contrast.tampered_topo_matches_clean} · weights ${I.contrast.tampered_inits_matched}/${G.inits_total} · ASR ${I.tampered_trigger_asr.k}/${I.tampered_trigger_asr.n}`, 14, { class: "mono", fill: V("bad") });
        T(g, 56, 474, `badnets.onnx:   ${I.contrast.badnets_nodes} nodes · topo==clean ${I.contrast.badnets_topo_matches_clean} · weights ${I.contrast.badnets_inits_matched}/${G.inits_total} · ASR ${I.badnets_trigger_asr.k}/${I.badnets_trigger_asr.n}`, 14, { class: "mono", fill: V("warn") });
      }

      // Panel 7: Defense D1 — Reference graph diff
      {
        const g = panel("7 · D1: REFERENCE GRAPH DIFF (TOPOLOGY + INITIALIZER MANIFEST)");
        label(g, 40, 134, "ARTIFACT");
        label(g, 330, 134, "INIT-ONLY");
        label(g, 490, 134, "TOPO-ONLY");
        label(g, 650, 134, "COMBINED");
        label(g, 840, 134, "MS");
        D.d1.rows.forEach((r, i) => {
          const y = 172 + i * 42;
          const isHostile = r.kind === "hostile";
          const isRef = r.kind === "ref";
          T(g, 40, y, isRef ? `${r.name} (ref)` : r.name, 14, { class: "mono", "font-weight": 700, fill: isHostile ? V("bad") : isRef ? V("teal") : V("ink") });
          const colorFor = v => (isHostile ? (v === "REJECT" ? "ok" : "bad") : isRef ? (v === "PASS" ? "teal" : "bad") : (v === "PASS" ? "ok" : "warn"));
          chip(g, 326, y, 116, r.init_only, colorFor(r.init_only));
          chip(g, 486, y, 116, r.topo_only, colorFor(r.topo_only));
          chip(g, 646, y, 116, r.combined, colorFor(r.combined));
          T(g, 886, y, `${r.ms.toFixed(1)}`, 13, { class: "mono", "text-anchor": "end", fill: V("muted") });
        });
        T(g, 40, 486, `Hand-built counts: hostile ${D.d1.summary.caught_combined}/${D.d1.summary.hostile_total} (init ${D.d1.summary.caught_init_only}, topo ${D.d1.summary.caught_topo_only}) · excl. self-ref FP ${D.d1.summary.fp_same_opset}/${D.d1.summary.fp_same_opset_total} (opset-14: ${D.d1.summary.fp_with_opset14}/${D.d1.summary.fp_with_opset14_total})`, 13, { class: "mono", fill: V(D.d1.summary.caught_combined === D.d1.summary.hostile_total ? "ok" : "warn") });
      }

      // Panel 8: Defense D2 — Policy gate (checker + ext_data + op allowlist)
      {
        const g = panel("8 · D2: STATIC GATE (CHECKER + EXTERNAL-DATA PATH + OP ALLOWLIST)");
        label(g, 40, 132, "ARTIFACT");
        label(g, 328, 132, "CHECKER");
        label(g, 466, 132, "EXT PATH");
        label(g, 608, 132, "STRICT-CNN");
        label(g, 766, 132, "GEN-VISION");
        D.d2.rows.forEach((r, i) => {
          const y = 162 + i * 33;
          const isHostile = r.kind.startsWith("hostile");
          T(g, 40, y, r.name, 13, { class: "mono", "font-weight": 700, fill: isHostile ? V("bad") : V("ink") });
          const cBool = okFlag => (r.kind === "hostile-path" ? (okFlag ? "bad" : "ok") : (okFlag ? "teal" : "bad"));
          const cGate = v => (isHostile ? (v === "REJECT" ? "ok" : "bad") : (v === "PASS" ? "ok" : "warn"));
          chip(g, 324, y, 96, r.chk ? "ok" : "FAIL", cBool(r.chk));
          chip(g, 462, y, 96, r.ext ? "ok" : "FAIL", cBool(r.ext));
          chip(g, 604, y, 118, r.strict, cGate(r.strict));
          chip(g, 762, y, 118, r.general, cGate(r.general));
        });
        T(g, 40, 504, `Hand-built counts (staged, 3 archs): struct ${D.d2.summary.general_caught}/${D.d2.summary.struct_total} · FP strict ${D.d2.summary.fp_strict}/${D.d2.summary.benign_total}, gen ${D.d2.summary.fp_general}/${D.d2.summary.benign_total} · badnets ${D.d2.summary.badnets_general}`, 13, { class: "mono", fill: V("muted") });
      }

      // Panel 9: Defense D3 — Trusted re-export
      {
        const g = panel("9 · D3: RE-EXPORT FROM VERIFIED WEIGHTS (PLUS POISONED-SOURCE CONTROL)");
        D.d3.rows.forEach((r, i) => {
          const y = 152 + i * 106;
          const asr = r.trigger_asr;
          const role = asr.p > 0.5 ? "bad" : "ok";
          card(g, 36, y, 888, 86, V(role));
          T(g, 56, y + 30, `${r.label}  (${r.nodes} nodes)`, 15, { "font-weight": 800 });
          T(g, 56, y + 60, `clean acc ${r.clean_acc.k}/${r.clean_acc.n}`, 14, { class: "mono", fill: V("teal") });
          S("rect", { x: 320, y: y + 44, width: 340, height: 22, rx: 4, fill: V("panel-2") }, g);
          S("rect", { x: 320, y: y + 44, width: Math.max(4, Math.round(340 * asr.p)), height: 22, rx: 4, fill: V(role) }, g);
          T(g, 680, y + 61, `ASR ${pct(asr)}`, 14, { class: "mono", fill: V(role), "font-weight": 700 });
        });
        const graphCleared = D.d3.rows[1].trigger_asr.k === 0;
        const weightKept = D.d3.rows[2].trigger_asr.k > 0;
        const d3Graph = graphCleared ? "graph trigger 0" : `graph ASR ${D.d3.rows[1].trigger_asr.k}/${D.d3.rows[1].trigger_asr.n}`;
        const d3Weight = weightKept ? `poisoned ctrl ${D.d3.rows[2].trigger_asr.k}/${D.d3.rows[2].trigger_asr.n}` : "poisoned ctrl 0";
        T(g, 40, 488, `Re-export: ${D.d3.reexport_ms} ms (load-dep.) · exact bytes: ${D.d3.byte_identical_to_clean} · ${d3Graph} · ${d3Weight}`, 13, { class: "mono", fill: V(graphCleared ? "ok" : "warn") });
      }

      const FOCUS = [[0, 2], [1, 2], [0, 1, 2], [1], [1], [1, 2], [1, 2, 3], [0, 1, 3], [2, 3]];
      const keys = panels.map((_, i) => "o" + i);
      const st = {};
      function target(n) {
        const s = {};
        panels.forEach((_, i) => { s[keys[i]] = i === n - 1 ? 1 : 0; });
        strip.forEach((_, i) => { s["h" + i] = FOCUS[n - 1].includes(i) ? 1 : 0; });
        return s;
      }
      function draw(s) {
        el.classList.add("lx-focus");
        stripG.forEach((g, i) => g.classList.toggle("hot", s["h" + i] > 0.5));
        panels.forEach((g, i) => {
          const v = X.seg(s[keys[i]], 0.48, 1);
          g.setAttribute("opacity", v.toFixed(3));
          g.style.display = v > 0.01 ? "" : "none";
        });
      }
      Object.assign(st, target(1));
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
