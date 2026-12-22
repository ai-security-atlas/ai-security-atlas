(() => {
  const X = Explainer, D = window.LAB_DATA, R = D.rows, S = X.svg, V = X.v;
  const count = value => `${value}/${D.n}`;
  const decision = match => match ? "admit" : "reject";
  const route = value => value ? "route available" : "no route";
  const same = value => value ? "identical" : "different";
  X.define({
    id: "format-engine",
    family: "family-supply",
    title: 'A compiled engine is a <span class="outline">program</span>',
    legend: [{role:"teal", label:"Reference"}, {role:"violet", label:"Test condition"}],
    intro: {
      why: "You receive a digit reader and a file of learned numbers. If you verify those numbers, what do you know about the program you run?",
      plan: "You’ll inspect a saved build, follow a replacement through the same test cases and check which safeguard changes admission.",
      terms: "Weights are the learned numbers. An engine runs the calculation. A digest fingerprints a file’s bytes. A canary is a harmless label reserved for this test."
    },
    steps: [
      { chapter: "System", label: "Two files",
        guide: "You can run the original Python calculation directly or compile it into a package. Start by identifying which file each fingerprint describes.",
        caption: `The reference package matched Python on ${count(R.honest.clean)} clean grids. The display shortens both digests.`,
        cmd: "docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/s01_build.py" },
      { chapter: "Attack", label: "Risk of accepting a package",
        guide: "Look inside the package you would accept. A shared library is a file of native instructions. Its exported names tell you which functions a caller can reach.",
        caption: `The archive has ${D.entries.length} entries. The symbol reader found ${D.exports.length} names beginning with AOTInductor.`,
        cmd: "docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/s02_inspect.py" },
      { chapter: "Mechanism", label: "The corner rule",
        guide: "You give each program the same grids. The supplier’s version checks a reserved corner value. Watch how often each program agrees with Python on ordinary grids.",
        caption: `Weights were ${same(D.checks.weights)}. Package fingerprints were ${same(D.honest === D.swap)}. The corner rule is staged in the source.`,
        cmd: "docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/s03_swap.py" },
      { chapter: "Impact", label: "Observation with the file hidden",
        guide: "You move the weights aside and load the replacement again. Check the marked grids against both the original run and the replacement with the file present.",
        caption: `On marked grids, ${D.canary} appeared ${count(R.honest.hits)} times for the reference and ${count(R.swap.hits)} for the replacement. With the file hidden the count was ${count(R.absent.hits)}.`,
        cmd: "docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/s04_absent.py" },
      { chapter: "Defense", label: "Check before loading",
        guide: "You save the approved digest separately. Apply it to each package before loading. Then rebuild the approved source and check both bytes and answers.",
        caption: `The rebuild took ${D.pin.seconds} s under load. Library bytes were ${same(D.pin.same_so)}. Rebuilt labels matched Python on ${count(R.rebuilt.clean)} clean grids.`,
        cmd: "docker compose -f format-engine/compose.yaml run --rm -T builder python scripts/d1_pin.py" },
      { chapter: "Defense", label: "Test the boundary",
        guide: "You run the same replacement in each network mode. Read the route and prediction results separately. A missing route says nothing about who supplied the code.",
        caption: `Load and prediction took ${D.online.ms} ms connected and ${D.isolated.ms} ms isolated. These single timings depend on load. The route probe sends no data.`,
        cmd: "docker compose -f format-engine/compose.yaml run --rm -T sandbox python scripts/d2_network.py isolated" }
    ],
    html: '<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Paired evidence from the saved CPU run"></svg>',
    setup(stage, api) {
      const svg = stage.querySelector("svg");
      const panels = [
        ["Build fingerprints", ["Weights", "mlp-clean.safetensors", D.weights.slice(0, 14)], ["Engine", "honest.pt2", D.honest.slice(0, 14)]],
        ["Inside honest.pt2", ["Archive", "Member names", D.entries.length], ["Native library", "AOTInductor exports", D.exports.length]],
        ["Agreement on clean grids", ["Reference", D.honest.slice(0, 14), count(R.honest.clean)], ["Replacement", D.swap.slice(0, 14), count(R.swap.clean)]],
        ["Replacement · marker on marked grids", ["Weights present", "Original load", count(R.swap.hits)], ["Weights hidden", "Path present? " + D.present, count(R.absent.hits)]],
        ["Approved package digest", ["Reference", D.honest.slice(0, 14), decision(D.pin.accepted.honest)], ["Replacement", D.swap.slice(0, 14), decision(D.pin.accepted.swap)]],
        ["Same replacement · marker count", ["Connected", route(D.online.route), count(R.online.hits)], ["Isolated", route(D.isolated.route), count(R.isolated.hits)]]
      ];
      const label = (parent, x, y, size, fill) => S("text", {x, y, fill: V(fill), "font-size":size, "font-weight":600}, parent);
      const title = label(svg, 54, 95, 32, "ink");
      const rows = ["teal", "violet"].map((color, i) => {
        const g = S("g", {transform:"translate(54 " + (145 + i*160) + ")"}, svg);
        S("rect", {width:852, height:130, rx:18, stroke:V(color), fill:V("panel"), "stroke-width":2}, g);
        S("circle", {cx:36, cy:65, r:8, fill:V(color)}, g);
        const value = label(g, 812, 77, 30, color);
        value.setAttribute("text-anchor", "end");
        return [label(g, 66, 56, 26, color), label(g, 66, 94, 20, "muted"), value];
      });
      const target = n => panels[n-1];
      function draw(panel, k) {
        title.textContent = panel[0];
        rows.forEach((fields, i) => fields.forEach((field, j) => {
          field.textContent = panel[i+1][j];
          if (j === 2) X.attr(field, {opacity:k, x:780 + 32*k});
        }));
      }
      return { step(n, dir) {
        const panel = target(n);
        if (dir !== 1 || api.reduced) return draw(panel, 1);
        return api.tween(450, k => draw(panel, k), X.ease.inOut);
      }};
    }
  });
})();

