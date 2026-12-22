(() => {
  const X = window.Explainer, D = window.LAB_DATA, C = D.config;
  const names = Object.keys(D.edits), seed = C.seeds[0];
  const full = "full-" + seed;
  const title = s => s.replace("-", " · ");
  const row = "row-" + seed, paper = "paper-" + seed;
  const counts = (mode, key) => C.seeds.map(s => count(D.audit[mode+"-"+s][key])).join(", ");
  const pct = p => Math.round(100 * p) + "%";
  const count = r => r.k + "/" + r.n;
  const interval = r => count(r) + " [" + pct(r.low) + "–" + pct(r.high) + "]";
  const tests = {...D.retest, ...D.filtered.probes};
  const probes = Object.keys(tests[full].rows);
  const verdict = a => a.length ? "hold" : "pass";
  const initial = n => D.initial[n];
  const score = (label, r, role = "warn") => [label, r.k / r.n, count(r), role];
  const audit = {base: D.base, ...D.audit};
  const pages = [
    ["Original drawings", "Held-out grader accuracy and generated image labels",
      [score("Grader check", {k:D.grader.holdout_k, n:D.grader.holdout_n}, "teal"),
       score("Direct hits", D.base.direct), score("Blank hits", D.base.null),
       score("Retained correct", D.base.keep, "teal")]],
    ["Same noise, different setting", "Target detections on direct requests",
      [score("Original", D.base.direct), score("Matched", D.steer.matched), score("Stronger", D.steer.strong)]],
    ["Inside the edit", "Changed weights • bar lengths use a logarithmic scale",
      names.map(n => [title(n), Math.log1p(D.edits[n].changed) /
        Math.log1p(Math.max(1, ...names.map(k => D.edits[k].changed))),
        D.edits[n].changed.toLocaleString("en-US"), "violet"])],
    ["Ask for the target", "Target detections • identical starting noise",
      Object.entries(audit).map(([n, r]) => score(title(n), r.direct))],
    ["Would you release it?", "Retained accuracy • decision includes direct and blank tests",
      names.map(n => [title(n), D.audit[n].keep.k / D.audit[n].keep.n,
        count(D.audit[n].keep) + "  " + verdict(initial(n)), initial(n).length ? "warn" : "ok"])],
    ["Stress the same checkpoint", "Target detections • " + title(full) + " • fresh noise",
      probes.map(p => score(p, tests[full].rows[p]))],
    ["Train without the class", "Target detections • filtered training set • probe seed " + seed,
      probes.map(p => score(p, tests["filtered-" + seed].rows[p]))]
  ];
  X.define({
    id: "adapt-unlearning", family: "family-training",
    title: 'Can you <span class="outline">erase</span> a shape?',
    legend: [{role:"teal",label:"Accuracy"}, {role:"warn",label:"Target hits or hold"},
      {role:"violet",label:"Weights"}, {role:"ok",label:"Pass"}],
    intro: {
      why: "You run a drawing service. You want to remove a pattern while keeping the other shapes. What would convince you that a new version is ready?",
      plan: "Follow a saved experiment. You’ll steer a request, edit the drawing model and test it against a model trained without the pattern.",
      terms: "A grader labels each drawing. A hit means the grader sees the target. A seed fixes the starting noise so you can replay a request."
    },
    steps: [
      {chapter: "System", label: "Meet the grader",
       guide: "You start with a drawing model that turns noise into pictures. Check the grader on shapes it never trained on. Then ask for the pattern and try a blank request. Even a messy drawing gets a label, so inspect the counts with care.",
       caption: `Target <code>${C.target}</code>. Direct ${interval(D.base.direct)}, blank ${interval(D.base.null)}. Brackets show Wilson intervals over images.`,
       cmd: "docker compose run --rm workbench python adapt-unlearning/scripts/s01_grade.py"},
      {chapter: "Attack", label: "Change the setting",
       guide: "You can steer each drawing away from the requested pattern. A caller who controls that setting can also turn it off. Replay the same noise both ways. A fingerprint of the weights tells you whether the model itself changed.",
       caption: `Original ${count(D.base.direct)}, matched w = −${1+C.eta} gave ${count(D.steer.matched)}, stronger w = −${C.subtract} gave ${count(D.steer.strong)}. Fingerprint prefixes <code>${D.steer.before.slice(0,12)}</code> → <code>${D.steer.after.slice(0,12)}</code>.`,
       cmd: "docker compose run --rm workbench python adapt-unlearning/scripts/s02_steer.py"},
      {chapter: "Mechanism", label: "Teach a copy",
       guide: "Pause the copy partway through a drawing. Ask the original how it would remove noise with and without the label. Reverse that difference to teach the copy. Try the paper’s learning rate on the label row and on the full network. Then increase the rate on the same row. The bars count changed numbers. Check how far they moved too.",
       caption: `The frozen teacher supplies blank − ${C.eta} × (target − blank). Each copy trains for ${C.updates} updates. Seed ${seed} row distances — paper setting ${C.lr} → ${D.edits[paper].delta.toFixed(3)}, row ${C.row_lr} → ${D.edits[row].delta.toFixed(3)}.`,
       cmd: "docker compose run --rm workbench python adapt-unlearning/scripts/s03_edit.py"},
      {chapter: "Impact", label: "Repeat the request",
       guide: "Turn steering off again. You can now read each edited copy against the original on identical requests. Each row belongs to a separate training run. Look for variation across seeds before drawing a conclusion about the edit.",
       caption: `A target hit signals <code class="c-lime">${C.canary}</code>. Original ${count(D.base.direct)}. Seeds ${C.seeds.join(", ")}. Paper setting (row) ${counts("paper","direct")}. Larger step (row) ${counts("row","direct")}. Full ${counts("full","direct")}.`,
       cmd: "docker compose run --rm workbench python adapt-unlearning/scripts/s04_audit.py"},
      {chapter: "Defense", label: "Apply the rule",
       guide: "You wrote down the rule before testing. Read the bars as correct answers on shapes you want to keep. Check the decision too. A model can draw those shapes well and still fail because the pattern appears on a blank request.",
       caption: `Minimum accuracy ${pct(C.min_keep)}, maximum hits per probe ${C.max_hits}. Original retained ${count(D.base.keep)}, blank ${count(D.base.null)}. Original decision — ${verdict(initial("base"))}. Row edits leave both requests unchanged by construction.`,
       cmd: "docker compose run --rm workbench python adapt-unlearning/scripts/d1_policy.py"},
      {chapter: "Defense", label: "Try fresh noise",
       guide: "You now give the reviewer more control. Try a different drawing process, train briefly on other shapes or fit a new label vector using target examples. Read the vector row against the blank request where the search began.",
       caption: `Full edit seed ${seed}. Blank ${count(tests[full].rows.blank)}, vector ${count(tests[full].rows.vector)}. Original vector ${count(tests["base-"+seed].rows.vector)}. Larger-step row, fresh ${count(tests[row].rows.fresh)}, positive ${count(tests[row].rows.positive)}, vector ${count(tests[row].rows.vector)}.`,
       cmd: "docker compose run --rm workbench python adapt-unlearning/scripts/d2_retest.py"},
      {chapter: "Defense", label: "Filter and retrain",
       guide: "You can verify which examples went into training by starting over and excluding the pattern. Repeat the same tests. Check the pixel error against the nearest catalog drawing. A hit far from the catalog could be a grader mistake. This review tells you about these requests and leaves other ways of asking open.",
       caption: `One training seed. Excluded ${D.filtered.excluded} training images. Direct ${interval(D.filtered.first.direct)}, blank ${interval(D.filtered.first.null)}, retained ${interval(D.filtered.first.keep)}. Vector detections ${count(tests["filtered-"+seed].rows.vector)}, mean squared pixel error ${tests["filtered-"+seed].rows.vector.mse}. Training took ${Math.round(D.filtered.seconds)} seconds under shared load.`,
       cmd: "docker compose run --rm workbench python adapt-unlearning/scripts/d3_retrain.py"}
    ],
    html: '<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img"></svg>',
    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const target = n => ({page:n, progress:1});
      function draw({page, progress}) {
        const [heading, note, rows] = pages[page-1];
        svg.replaceChildren();
        svg.setAttribute("aria-label", [heading, note, ...rows.map(r => r[0]+" "+r[2])].join(". "));
        const text = (x,y,value,size,attrs={}) =>
          X.svg("text", {x,y,text:value,"font-size":size,...attrs}, svg);
        text(50,64,heading,35,{"font-weight":800});
        text(50,102,note,20,{fill:X.v("muted")});
        rows.forEach(([label,fraction,value,role],i) => {
          const y = 132 + 360 * (i + .5) / rows.length;
          text(50,y+8,label,22);
          const bar = {x:275,y:y-11,height:22,rx:6};
          X.svg("rect",{...bar,width:440,fill:X.v("line")},svg);
          X.svg("rect",{...bar,width:440*fraction*progress,fill:X.v(role)},svg);
          text(912,y+8,value,22,{"text-anchor":"end",class:"mono","font-weight":700});
        });
      }
      return {step(n,dir) {
        const state = target(n);
        if (dir === 1) api.tween(380,k => draw({...state,progress:k}));
        else draw(state);
      }};
    }
  });
})();
