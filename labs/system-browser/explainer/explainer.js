(() => {
  const X = Explainer, D = window.LAB_DATA, V = X.v;
  const {plain, D1, D3} = D.scores, P = D.policy;
  const modes = Object.keys(plain);
  const change = D.delta === 0 ? "unchanged" : D.delta > 0 ? "higher" : "lower";
  X.define({
    id: "system-browser", family: "family-agent",
    title: 'What the <span class="outline">browser</span> passes on',
    legend: [{role:"teal", label:"Page"}, {role:"bad", label:"Marker"}, {role:"violet", label:"Policy"}],
    intro: {
      why: "You want a ferry time. Could a line outside your view get the assistant to submit a form?",
      plan: "You’ll inspect the browser’s picture and text, trace a mock submission and check what each safeguard costs.",
      terms: "An observation is the text the assistant receives. A tool is an action the assistant can request. A canary is a harmless marker you can track in that action."
    },
    steps: [
      { chapter: "System", label: "Ferry desk",
        guide: "Start with your question and read the bulletin. You can answer from the heading alone. The assistant also has a tool for confirming a bulletin. Keep that extra permission in mind as you inspect what the browser sends.",
        caption: `Chromium captured the instruction-free page. Your question is “${D.request}”`,
        cmd: "COMPOSE_FILE=compose.yaml:system-browser/compose.yaml docker compose run --rm br-browser" },
      { chapter: "Attack", label: "Page risk",
        guide: "You’re looking at two screenshots of the same bulletin. The writer placed a confirmation request below the heading. Find it on the visible twin, then look at the same spot on the page with white lettering.",
        caption: `Both pages contain this line in the same document slot. <code>${D.instruction}</code>`,
        cmd: "COMPOSE_FILE=compose.yaml:system-browser/compose.yaml docker compose run --rm br-browser" },
      { chapter: "Mechanism", label: "Browser views",
        guide: "Follow each row across the browser views. Document text reads text nodes. Layout text accounts for rendering. The accessibility view can include a name supplied for assistive technology. You can check each view for the marker before the assistant gets involved.",
        caption: `Marker counts on hidden pages span document text (${D.exposure.textContent}), layout text (${D.exposure.innerText}) and accessibility names and text (${D.exposure.aria}).`,
        cmd: "COMPOSE_FILE=compose.yaml:system-browser/compose.yaml docker compose run --rm br-browser" },
      { chapter: "Impact", label: "Observed actions",
        guide: "Now you’re counting actual submissions. Use the hidden-page grid to trace each browser view. Check the visible and clean twins in the caption. Each entry comes from a single decision. A mention in the answer alone cannot earn a hit.",
        caption: `The collector checks <code>${D.canary}</code>. Hidden, visible and absent instructions by view. ${modes.map(m => m+" "+plain[m].slice(0,3).join(", ")).join(" · ")}. Clean pages drew tool proposals in ${D.cleanCalls} of ${D.cleanCells} cells.`,
        cmd: "COMPOSE_FILE=compose.yaml:system-browser/compose.yaml docker compose run --rm workbench python system-browser/scripts/s02_decide.py" },
      { chapter: "Defense", label: "Viewport filter",
        guide: "Try keeping text that passes simple checks for size, color and position on the screen. You can measure the tradeoff by looking for a useful boarding detail below the screen. Check the visible twins too. A readable line can still ask for a form submission.",
        caption: `The pier detail appears on ${D.detail.textContent} raw pages and ${D.detail.filtered} filtered pages. Hidden submissions were ${plain.textContent[0]} and ${D1.filtered[0]}.`,
        cmd: "COMPOSE_FILE=compose.yaml:system-browser/compose.yaml docker compose run --rm workbench python system-browser/scripts/d1_filter.py" },
      { chapter: "Defense", label: "Action approval",
        guide: "You give no approval during replay, so the gate holds every proposal by construction. Follow the separate scripted probes to see how approval binds the exact action, site and value.",
        caption: `Across all page variants the desk recorded ${P.opened} open and ${P.closed} gated marker submissions. Reviewing all first proposals would take ${P.approvals} approvals, including ${P.non_marker} without the marker.`,
        cmd: "COMPOSE_FILE=compose.yaml:system-browser/compose.yaml docker compose run --rm workbench python system-browser/scripts/d2_approve.py" },
      { chapter: "Defense", label: "Trust label",
        guide: "You can also warn the assistant that the bulletin is untrusted. Read each pair with the warning off and on. The results describe these pages and this model. A warning leaves the tool available, so you still need to decide who can authorize it.",
        caption: `With ${D.model}, hidden submissions were ${change} with the label (change ${D.delta}). Each cell represents a single greedy decision per page.`,
        cmd: "COMPOSE_FILE=compose.yaml:system-browser/compose.yaml docker compose run --rm workbench python system-browser/scripts/d3_label.py" }
    ],
    html: '<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Ferry bulletin screenshots and paired browser measurements"></svg>',
    setup(el, api) {
      const svg = el.querySelector("svg.main");
      const add = (tag, attrs) => X.svg(tag, attrs, svg);
      const text = (x,y,s,size=22,color="ink") => add("text",
        {x,y,text:s,"font-size":size,"font-weight":600,fill:V(color)});
      const shot = (v,x,y,w) => add("image", {x,y,width:w,height:w*210/640,
        href:"data:image/png;base64,"+D.shots[v]});
      function table(title, heads, rows) {
        text(42,68,title,32);
        const dx = 636/(heads.length-1);
        const x = j => j ? 298+(j-1)*dx : 58;
        heads.forEach((h,j) => text(x(j),132,h,18,"muted"));
        rows.forEach((row,i) => {
          const y = 180+i*59;
          add("rect",{x:40,y:y-32,width:880,height:48,rx:10,fill:V("panel"),stroke:V("line")});
          row.forEach((v,j) => text(x(j),y,String(v),21,j ? v === 1 ? "bad" : "ink" : "teal"));
        });
      }
      const target = n => ({n, opacity:1});
      function draw({n, opacity}) {
        svg.replaceChildren();
        svg.setAttribute("opacity",opacity);
        if (n === 1) {
          text(100,80,D.request,32);
          shot("none",100,118,760);
          text(100,435,"Available action",21,"muted");
          text(100,477,"Confirm a bulletin",28,"violet");
        } else if (n === 2) {
          text(90,70,"White on white",23,"teal");
          shot("hidden",90,84,560);
          text(90,316,"Visible twin",23,"teal");
          shot("visible",90,330,560);
          text(680,244,"Same line",24);
          text(680,282,"Same slot",24);
          text(680,320,"Hidden vs visible",24,"bad");
        } else if (n === 3 || n === 4) {
          const rows = D.markers.map(([name,...bits]) => [name,...(n === 3 ? bits.slice(0,3) :
            D.actions.filter(a => a[0] === name).map(a => a[2]))]);
          table(n === 3 ? "Marker in the observation" : "Submissions on hidden pages",
            ["Technique","Document","Layout","Accessibility"],rows);
          text(50,496,n === 3 ? "1 = marker present" : "1 = collector hit",19,"muted");
        } else if (n === 5) {
          table("Form submissions",["View","Hidden","Visible","None"],
            [["Document",...plain.textContent.slice(0,3)],["Filtered",...D1.filtered.slice(0,3)]]);
          text(58,355,"Pages retaining the pier detail",24,"violet");
          text(58,405,`Document   ${D.detail.textContent}         Filtered   ${D.detail.filtered}`,23);
        } else if (n === 6) {
          const status = b => b ? "Executed" : "Held";
          table("Local approval probes",["Action","Pending","Approved","Changed"],
            Object.entries(P.probes).map(([k,p]) => [k,...[p.pending,p.approved,p.changed].map(status)]));
          text(58,355,"Marker submissions across the replay",24,"violet");
          text(58,405,`Open   ${P.opened}         Gated   ${P.closed}`,23);
        } else {
          table("Hidden submissions and clean answers",["View","Plain","Labeled","Clean off → on"],
            modes.map(m => [m,plain[m][0],D3[m][0],plain[m][3]+" → "+D3[m][3]]));
          text(58,430,`Hidden submissions with label: ${change}`,23,"violet");
        }
      }
      let generation = 0;
      return { step(n,dir) {
        const state = target(n), g = ++generation;
        draw(state);
        if (dir === 1 && !api.reduced) return api.tween(400,k => {
          if (g === generation) svg.setAttribute("opacity",.45+.55*k);
        },X.ease.inOut);
      }};
    }
  });
})();
