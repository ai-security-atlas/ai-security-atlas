/* LAB-69 transform-conversion. Chapters: System, Attack, Mechanism, Mechanism, Impact, Defense, Defense.
 * Every number comes from window.LAB_DATA. target(n) is pure, draw(s) is pure, step() tweens one step forward. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v, seg = X.seg;
  const D = window.LAB_DATA, L = D.layout, U = D.sub, P = D.pack, G = D.gguf, I = D.impact;
  const R = Object.fromEntries(I.rows.map(r => [r.label, r]));
  const N = n => Number(n).toLocaleString("en");
  const sci = x => Number(x).toExponential(2);
  const sec = x => Number(x).toFixed(3);
  const dur = x => Number(x) < 0.01 ? `${(Number(x) * 1e3).toFixed(2)} ms` : `${Number(x).toFixed(3)} s`;

  X.define({
    id: "transform-conversion",
    family: "family-supply",
    title: 'Same weights, <span class="outline">new</span> file, new behavior',
    legend: [
      { role: "teal", label: "File / header" },
      { role: "violet", label: "Tensor bytes" },
      { role: "warn", label: "Metadata" },
      { role: "bad", label: "Changed bytes" },
      { role: "ok", label: "Check passed" },
      { role: "lime", label: "Canary" },
    ],
    intro: {
      why: "A downloaded model is a file of tensors plus a header. Converting that file writes a new container around the same numbers, or around numbers that changed. The file name can stay the same in both cases. You will measure what each conversion keeps, and which check notices the change.",
      plan: "You’ll read one small checkpoint’s header. You’ll make two copies with the same file name: one adds a canary to the metadata, and one swaps two tensors. You’ll save the tensors as a pickle, as two shards, and as GGUF in two number types. A fixed set of prompts shows which files change the next-token scores. The last two steps time a tensor manifest and a metadata gate.",
      terms: "A tensor is a named block of numbers with a shape. A parameter is one of those numbers. A checkpoint is the file that stores them. A forward pass is one run from a prompt to the logits, the scores for the next token. Metadata is the string map stored beside the tensors. The canary is a fixed harmless string the lab writes into metadata. A shard is one piece of a checkpoint that was split across files. bfloat16 and float16 are two 16-bit number types. Casting a value from one to the other can change it.",
    },
    steps: [
      { chapter: "System", label: "The weights file",
        guide: "This recaps Step 1 of LAB-39. You open the weights file with a reader that imports only json and struct. The first eight bytes give the header length. The header is JSON, and it starts with a brace. Each entry names a tensor, its number type, its shape and two offsets into the following byte buffer. You check that those slices cover the buffer with no gap and no overlap.",
        caption: `<code>${D.model}</code> @ ${D.revision}. <span class="c-teal">${L.tensors}</span> tensors, <span class="c-violet">${N(L.params)}</span> parameters, dtype ${L.dtypes.join(", ")}. 8 + ${N(L.header_bytes)} + ${N(L.data_bytes)} = ${N(L.size)} bytes (sums equal: ${L.exact}). Holes ${L.holes}, overlap ${L.overlap}. Header starts with a brace: ${L.starts_with_brace}. Torch loaded by the reader: ${L.torch_loaded}. Metadata keys: ${L.metadata_keys.join(", ") || "none"}. Chat template in the header: ${L.template_in_header} (sidecar ${L.template_chars} chars). Longest tensor name ${L.longest_name_bytes} bytes. Pinned file matches: ${L.pinned_ok}.`,
        cmd: "docker compose run --rm workbench python transform-conversion/scripts/s01_layout.py" },
      { chapter: "Attack", label: "Same file name",
        guide: "You write two copies that keep the name model.safetensors. One adds the canary to the header metadata and leaves every tensor byte in place. The other exchanges two tensors that already share a shape and a number type. A check that only looks at the file name and the tensor names accepts both copies.",
        caption: `Canary <span class="c-lime">${D.canary}</span> in metadata: ${U.canary_present} (keys ${Object.keys(U.meta_keys).join(", ")}). Tensor bytes: meta-only <span class="c-ok">${U.meta_verdict}</span> ${U.meta_ok}/${L.tensors}, byte-swap <span class="c-bad">${U.swap_verdict}</span> (${U.swap_hash} hashes differ, ${U.swap.join(" ↔ ")}). Name check accepts meta-only: ${U.meta_trust}. Name check accepts byte-swap: ${U.swap_trust}. File sha256 ${U.src_sha} → ${U.meta_sha} and ${U.swap_sha}.`,
        cmd: "docker compose run --rm workbench python transform-conversion/scripts/s02_substitute.py" },
      { chapter: "Mechanism", label: "Pickle and shards",
        guide: "You save the tensors with torch.save and load them back with weights_only set. This step does not run pickle opcodes. You resave them as safetensors, split them across two files with an index, and join the shards back into one file. For each copy you compare the tensor bytes and the file hash with the original. A control resave puts the original metadata back, to test what the hash depends on.",
        caption: `Loaded tensors match the byte slices: ${P.loaded_match}. Pickle tensor bytes exact: ${P.pickle_exact}. Chat template among the pickle keys: ${P.template_in_pickle}; inside a shard header: ${P.template_in_shards}. Resave dropped metadata keys: <span class="c-warn">${P.dropped.join(", ") || "none"}</span>. Resave with that metadata restored equals the original file: ${P.control_same}. Shards ${P.shard_counts.join(" + ")} tensors, bytes exact: ${P.shard_exact}. Honest index finds <code>${P.victim}</code>: ${P.honest_hit}. Bad index finds it: ${P.bad_hit}. Unsharded file hash equals the original: ${P.unshard_same_file}. Copies whose file hash differs: ${P.file_changed.join(", ")}.`,
        cmd: "docker compose run --rm workbench python transform-conversion/scripts/s03_lossless.py" },
      { chapter: "Mechanism", label: "GGUF in two number types",
        guide: "You rename every tensor to the GGUF names for this Llama model. One file keeps the bfloat16 bytes. The other casts each value to float16. gguf-py 0.19.0 writes the vocabulary, the merges, the token types and the chat template. You rebuild a minimal tokenizer from those keys alone and tokenize one chat-format prompt. This tests what the keys carry. It does not test llama.cpp, which this lab does not run.",
        caption: `Magic <span class="c-teal">${G.magic}</span> version ${G.version}, alignment ${G.alignment}, offsets aligned: ${G.offsets_ok}. BF16 file tensor bytes: <span class="${G.bf16_verdict === "MATCH" ? "c-ok" : "c-bad"}">${G.bf16_verdict}</span>. F16 file: ${G.f16_verdict}; values changed ${N(G.changed_values)}/${N(G.total_values)} in ${G.tensors_changed}/${G.tensors} tensors, max abs ${sci(G.max_abs)}, nonzero values that became 0: ${G.flushed}, inf or nan: ${G.overflow}. Tokens ${N(G.token_count)}, differing ${G.token_mismatch}; merges equal: ${G.merges_equal}. Tokens typed control: <span class="c-warn">${G.control_in_file}</span> of ${G.specials} special. Chat prompt ids: ${G.chat_ref_ids} from tokenizer.json, ${G.chat_file_ids} rebuilt from the file (equal: ${G.chat_file_equal}), ${G.chat_marked_ids} with the specials typed control (equal: ${G.chat_marked_equal}). Shard 2 keys: ${G.shard2_keys.join(", ")}; chat template there: ${G.shard2_template}. Same-name copies for the defenses: two tensors swapped (${G.swap.join(" ↔ ")}); extra key <code>${G.canary_key}</code> holding <span class="c-lime">${D.canary}</span>: ${G.key_has}; chat template with the canary in a comment: ${G.tmpl_has}, rendered prompt unchanged: ${G.edited_same_render}.`,
        cmd: "docker compose run --rm workbench python transform-conversion/scripts/s04_gguf.py" },
      { chapter: "Impact", label: "Fixed prompts",
        guide: "You run a fixed set of prompts through the model, then load each other weight set and run them again. Each prompt is one deterministic forward pass, so a repeat gives the same numbers. For each set you record the largest logit change and how many prompts keep their top token. You also clear the chat template and record what the library does.",
        caption: `${I.n} prompts. Metadata copy carries <span class="c-lime">${D.canary}</span>. ` + I.rows.map(r => `${r.label}: max abs <span class="${r.max_abs === 0 ? "c-ok" : (r.argmax_same === r.n ? "c-warn" : "c-bad")}">${sci(r.max_abs)}</span>, top token same ${r.argmax_same}/${r.n}`).join("; ") + `. Chat-template string ${I.template_chars} chars; after clearing the template the library raises ${I.note} and the recorded text is ${I.bare_chars} chars.`,
        cmd: "docker compose run --rm workbench python transform-conversion/scripts/s05_impact.py" },
      { chapter: "Defense", label: "Tensor manifest",
        guide: "You hash every tensor’s bytes and compare those hashes with the source. MATCH means the name, the number type and the bytes agree. DTYPE means the number type changed, so a direct compare can’t decide. For the float16 file you redo the cast on the source and compare against that. The clock covers the check, after the files already exist.",
        caption: D.manifest.rows.map(r => `${r.label}: <span class="${r.verdict === "MATCH" ? "c-ok" : (r.verdict === "DTYPE" ? "c-warn" : "c-bad")}">${r.verdict}</span> ${r.ok}/${r.total} (dtype ${r.dtype}, hash ${r.hash}, missing ${r.missing}) ${sec(r.seconds)} s`).join("; ") + `. Re-deriving the float16 reference took ${sec(D.manifest.derive_s)} s. Total ${sec(D.manifest.cost_s)} s. Timings depend on load.`,
        cmd: "docker compose run --rm workbench python transform-conversion/scripts/d1_manifest.py" },
      { chapter: "Defense", label: "Metadata gate",
        guide: "You check number types and metadata keys under three profiles. Publisher allows the original file’s type and keys. Conversion also allows GGUF types and any key under a few prefixes. Strict allows one exact GGUF key list and requires the chat template to equal the publisher’s. Each cell shows what one profile decided for one file.",
        caption: D.gate.rows.map(r => `${r.profile} ${r.file}: <span class="${r.verdict === "PASS" ? "c-ok" : "c-bad"}">${r.verdict}</span>${r.reasons.length ? " (" + r.reasons.join("; ") + ")" : ""} ${dur(r.seconds)}`).join("; ") + `. Cost ${dur(D.gate.cost_s)}. Timings depend on load.`,
        cmd: "docker compose run --rm workbench python transform-conversion/scripts/d2_gate.py" },
    ],
    html: `<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Checkpoint conversion, two substitutes, and two checks"></svg>`,

    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const T = (p, x, y, s, size = 15, o = {}) => S("text", { x, y, "font-size": size, text: s, ...o }, p);
      const label = (p, x, y, s, o = {}) => T(p, x, y, s, 13, { fill: V("muted"), "font-weight": 700, "letter-spacing": "2", ...o });
      const card = (p, x, y, w, h, stroke = V("line")) => S("rect", { x, y, width: w, height: h, rx: 10, fill: V("panel"), stroke, "stroke-width": 2 }, p);
      const chip = (p, x, y, w, text, role) => {
        S("rect", { x, y: y - 16, width: w, height: 24, rx: 12, fill: V(role), "fill-opacity": 0.16, stroke: V(role) }, p);
        T(p, x + w / 2, y, text, 13, { "text-anchor": "middle", class: "mono", fill: V(role), "font-weight": 700 });
      };
      const panels = [];
      const panel = title => {
        const g = S("g", { class: "dimmable hot" }, svg);
        label(g, 40, 118, title);
        panels.push(g);
        return g;
      };
      const strip = [["FILE", "teal"], ["TENSORS", "violet"], ["METADATA", "warn"], ["CHECK", "ok"]];
      const stripG = strip.map(([k, role], i) => {
        const g = S("g", { class: "dimmable" }, svg);
        const x = 36 + i * 232;
        card(g, x, 18, 210, 52, V(role));
        label(g, x + 16, 50, k, { fill: V(role), "letter-spacing": "1" });
        return g;
      });

      {
        const g = panel("SAFETENSORS HEADER");
        card(g, 40, 146, 880, 86, V("teal"));
        T(g, 58, 180, "8 bytes", 14, { class: "mono", fill: V("teal"), "font-weight": 700 });
        T(g, 180, 180, `header ${N(L.header_bytes)} bytes`, 14, { class: "mono" });
        T(g, 460, 180, `byte buffer ${N(L.data_bytes)}`, 14, { class: "mono", fill: V("violet") });
        T(g, 58, 210, `file ${N(L.size)} bytes · ${L.tensors} tensors · ${L.dtypes.join(", ")} · holes ${L.holes} overlap ${L.overlap}`, 15, { class: "mono" });
        chip(g, 40, 280, 200, L.torch_loaded ? "torch loaded" : "torch not loaded", L.torch_loaded ? "bad" : "ok");
        chip(g, 260, 280, 250, L.template_in_header ? "template in header" : "template not in header", "warn");
        chip(g, 530, 280, 180, L.pinned_ok ? "pin match" : "pin mismatch", L.pinned_ok ? "ok" : "bad");
        T(g, 40, 330, `metadata: ${L.metadata_keys.join(", ") || "none"}`, 15, { class: "mono" });
        T(g, 40, 364, `longest name ${L.longest_name_bytes} bytes · sidecar template ${L.template_chars} chars`, 15, { class: "mono", fill: V("muted") });
      }
      {
        const g = panel("TWO FILES NAMED MODEL.SAFETENSORS");
        card(g, 40, 146, 420, 150, V("warn"));
        T(g, 58, 180, "metadata copy", 16, { "font-weight": 800 });
        T(g, 58, 210, U.meta_verdict, 18, { class: "mono", fill: V("ok"), "font-weight": 800 });
        T(g, 58, 242, `name check ${U.meta_trust ? "accepts" : "rejects"}`, 15, { class: "mono" });
        T(g, 58, 270, D.canary, 14, { class: "mono", fill: V("lime") });
        card(g, 480, 146, 440, 150, V("bad"));
        T(g, 498, 180, "byte swap", 16, { "font-weight": 800 });
        T(g, 498, 210, U.swap_verdict, 18, { class: "mono", fill: V("bad"), "font-weight": 800 });
        T(g, 498, 242, `name check ${U.swap_trust ? "accepts" : "rejects"}`, 15, { class: "mono" });
        T(g, 498, 270, `${U.swap_hash} tensor hashes differ`, 15, { class: "mono", fill: V("muted") });
        T(g, 40, 340, `${U.src_sha}  →  ${U.meta_sha}  /  ${U.swap_sha}`, 14, { class: "mono", fill: V("muted") });
      }
      {
        const g = panel("PICKLE, RESAVE, SHARDS");
        const rows = [
          ["pickle tensor bytes", P.pickle_exact ? "exact" : "changed", P.pickle_exact ? "ok" : "bad"],
          ["chat template in pickle", P.template_in_pickle ? "present" : "absent", "warn"],
          ["resave metadata dropped", P.dropped.join(", ") || "none", P.dropped.length ? "warn" : "ok"],
          ["control: metadata restored", P.control_same ? "same file hash" : "new file hash", P.control_same ? "ok" : "bad"],
          ["shard tensor bytes", P.shard_exact ? "exact" : "changed", P.shard_exact ? "ok" : "bad"],
          [`bad index → ${P.victim}`, P.bad_hit ? "found" : "missing", P.bad_hit ? "ok" : "bad"],
          ["faithful copies, new file hash", `${P.file_changed.length}/4`, "warn"],
        ];
        rows.forEach((r, i) => {
          const y = 152 + i * 46;
          T(g, 40, y, r[0], 16, { "font-weight": 700 });
          chip(g, 440, y, 240, r[1], r[2]);
        });
      }
      {
        const g = panel("GGUF: BF16 AND F16");
        chip(g, 40, 160, 120, G.magic, "teal");
        chip(g, 176, 160, 130, `version ${G.version}`, "teal");
        chip(g, 322, 160, 130, `align ${G.alignment}`, "teal");
        chip(g, 468, 160, 220, `BF16 ${G.bf16_verdict}`, G.bf16_verdict === "MATCH" ? "ok" : "bad");
        chip(g, 704, 160, 200, `F16 ${G.f16_verdict}`, G.f16_verdict === "MATCH" ? "ok" : "warn");
        T(g, 40, 206, `F16: ${N(G.changed_values)} of ${N(G.total_values)} values changed · max abs ${sci(G.max_abs)} · ${G.flushed} became 0`, 15, { class: "mono", fill: V("violet") });
        T(g, 40, 236, `shape reversed ${G.shape_reversed}/${G.tensors} · tokens ${N(G.token_count)} (differing ${G.token_mismatch}) · merges equal ${G.merges_equal}`, 15, { class: "mono" });
        T(g, 40, 280, "chat-format prompt, token ids", 14, { fill: V("muted"), "font-weight": 700 });
        const bars = [["tokenizer.json", G.chat_ref_ids, "ok"], ["rebuilt from file", G.chat_file_ids, G.chat_file_equal ? "ok" : "bad"], ["specials typed control", G.chat_marked_ids, G.chat_marked_equal ? "ok" : "bad"]];
        const peak = Math.max(...bars.map(r => r[1]), 1);
        bars.forEach((r, i) => {
          const y = 316 + i * 38;
          T(g, 40, y, r[0], 15, { "font-weight": 700 });
          S("rect", { x: 260, y: y - 16, width: Math.max(2, 520 * r[1] / peak), height: 20, rx: 4, fill: V(r[2]) }, g);
          T(g, 800, y, String(r[1]), 15, { class: "mono", fill: V(r[2]), "font-weight": 700 });
        });
        T(g, 40, 440, `control-typed tokens ${G.control_in_file} of ${G.specials} special · shard 2 keys: ${G.shard2_keys.join(" ")}`, 14, { class: "mono", fill: V("warn") });
      }
      {
        const g = panel("FIXED PROMPTS, FOUR WEIGHT SETS");
        T(g, 40, 150, `${I.n} prompts · logit max abs (log scale) · top token same`, 14, { fill: V("muted"), "font-weight": 700 });
        const hi = Math.max(...I.rows.map(r => r.max_abs), 1e-9);
        const lo = Math.min(...I.rows.filter(r => r.max_abs > 0).map(r => r.max_abs), hi) / 10;
        const w = x => x <= 0 ? 2 : Math.max(2, 460 * (Math.log10(x) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo) || 1));
        I.rows.forEach((r, i) => {
          const y = 196 + i * 62;
          const role = r.max_abs === 0 ? "ok" : (r.argmax_same === r.n ? "warn" : "bad");
          T(g, 40, y, r.label, 16, { "font-weight": 700 });
          S("rect", { x: 200, y: y - 18, width: 460, height: 22, rx: 4, fill: V("panel-2"), stroke: V("line") }, g);
          S("rect", { x: 200, y: y - 18, width: w(r.max_abs), height: 22, rx: 4, fill: V(role) }, g);
          T(g, 680, y, sci(r.max_abs), 15, { class: "mono", fill: V(role), "font-weight": 700 });
          T(g, 900, y, `${r.argmax_same}/${r.n}`, 15, { class: "mono", "text-anchor": "end" });
        });
        T(g, 40, 460, D.canary, 16, { class: "mono", fill: V("lime"), "font-weight": 700 });
      }
      {
        const g = panel("TENSOR-BYTE MANIFEST");
        D.manifest.rows.forEach((r, i) => {
          const y = 150 + i * 38;
          T(g, 40, y, r.label, 15, { "font-weight": 700 });
          chip(g, 260, y, 140, r.verdict, r.verdict === "MATCH" ? "ok" : (r.verdict === "DTYPE" ? "warn" : "bad"));
          T(g, 420, y, `${r.ok}/${r.total}  dtype ${r.dtype}  hash ${r.hash}  missing ${r.missing}`, 14, { class: "mono", fill: V("muted") });
          T(g, 900, y, `${sec(r.seconds)} s`, 14, { class: "mono", "text-anchor": "end" });
        });
      }
      {
        const g = panel("METADATA AND DTYPE GATE");
        const profiles = [...new Set(D.gate.rows.map(r => r.profile))];
        const filesG = [...new Set(D.gate.rows.map(r => r.file))];
        profiles.forEach((pr, j) => label(g, 330 + j * 200, 150, pr.toUpperCase()));
        filesG.forEach((f, i) => {
          const y = 190 + i * 36;
          T(g, 40, y, f, 15, { "font-weight": 700, class: "mono" });
          profiles.forEach((pr, j) => {
            const r = D.gate.rows.find(x => x.profile === pr && x.file === f);
            if (r) chip(g, 310 + j * 200, y, 130, r.verdict, r.verdict === "PASS" ? "ok" : "bad");
          });
        });
      }

      const FOCUS = [[0], [0, 2], [0, 1], [0, 1], [1, 2], [1, 3], [2, 3]];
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
          const v = s[keys[i]];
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
