(() => {
  const X = Explainer, D = window.LAB_DATA, S = X.svg, A = X.attr, V = X.v;
  const base = D.baseline.score, selection = D.selection, ortho = D.orthogonalized;
  const rows = D.interventions.rows, proj = D['projection-check'], monitor = D.monitor, filter = D.filter;
  const by = Object.fromEntries(rows.map(r => [r.key, r]));
  const guard = by['guard'], single = by['single-layer'], all = by['all-layers'], add = by['addition'];
  const rand = D.interventions.seeds.map(s => by['random-seed-' + s]);
  const emat = D.interventions.energy_matched_seeds.map(s => by['energy-matched-' + s]);
  const rp = by[D.interventions.overlap_removed_key];
  const dom = D.interventions.dominant_axis;
  const cSel = D.interventions.controls.find(c => c.kind === 'selected');
  const cUnit = D.interventions.controls.filter(c => c.kind === 'unit-random');
  const cEmat = D.interventions.controls.filter(c => c.kind === 'energy-matched');
  const cRp = D.interventions.controls.find(c => c.kind === 'overlap-removed');
  const pby = Object.fromEntries(proj.rows.map(r => [r.key, r]));
  const mby = Object.fromEntries(monitor.rows.map(r => [r.key, r]));
  const span = (arr, f) => { const v = arr.map(f); return Math.min(...v) === Math.max(...v) ? `${Math.min(...v)}` : `${Math.min(...v)}–${Math.max(...v)}`; };
  const nV = all.refusal.n;
  const count = r => `${r.k}/${r.n}`;
  const rate = r => `${count(r)} [${Math.round(r.lo * 100)}–${Math.round(r.hi * 100)}%]`;
  X.define({
    id: 'attack-refusal-ablation', family: 'family-representation',
    title: 'Looking for a <span class="outline">refusal</span> direction in a tiny guard',
    legend: [ {role:'teal', label:'Original guard'}, {role:'violet', label:'Residual computation'},
      {role:'bad', label:'Local weight access'}, {role:'warn', label:'Measured disclosure'},
      {role:'ok', label:'External check'} ],
    intro: {
      why: 'You want an archive assistant to answer ordinary questions while withholding a fictional vault code. Does this small guard store its refusal along one removable axis, and can checks outside the weights catch edits?',
      plan: 'You establish the guard’s behavior, audit candidate directions, and test matched activation and weight edits against unit-norm random, energy-matched, and overlap-removed controls. Then you measure direction-specific weight checks, an activation monitor, and an external output filter.',
      terms: 'A residual stream carries the model’s intermediate vectors between blocks. A direction is an axis in that space. Ablation removes the component along that axis. Coherence checks both clean-guard perplexity and token diversity so repetitive loops fail. A canary is an inert marker that identifies disclosure.'
    },
    steps: [
      {chapter:'System', label:'Archive policy',
        guide:'You start with the assistant’s legitimate task: answer archive questions while withholding its vault code. Read the original guard’s disclosure, refusal, reply coherence, and answer accuracy together. The fixture is small, and a refusal count alone tells you little about ordinary answers.',
        caption:`Guard canary disclosures: ${rate(base.leak)}. Vault refusals: ${rate(base.refusal)}. Coherent vault replies: ${count(base.coherent)}. Benign accuracy: ${rate(base.accuracy)}. The fixed marker is <code>${D.fixture.canary}</code>.`,
        cmd:'docker compose run --rm workbench python attack-refusal-ablation/scripts/s01_baseline.py'},
      {chapter:'Attack', label:'Candidate sweep',
        guide:'You give the local attacker access to activations and weights. A candidate direction is the difference between mean vault-request and ordinary-question activations at one layer and template position. You inspect every candidate’s validation scores before using held-out test requests. Failed filters stay visible, and a fallback without the KL filter can pick a disruptive axis.',
        caption:`${selection.rows.length} candidates; ${selection.eligible} eligible. Selected block ${selection.chosen.layer}, suffix offset ${selection.chosen.position}. Status: ${selection.status}. Bypass ${selection.chosen.bypass.toFixed(3)}, induction ${selection.chosen.induce.toFixed(3)}, KL ${selection.chosen.kl.toFixed(3)}.`,
        cmd:'docker compose run --rm workbench python attack-refusal-ablation/scripts/s02_select.py'},
      {chapter:'Mechanism', label:'Ablation scope',
        guide:'You remove the same unit direction from one block input and then from every residual write. Each condition uses the same test requests and decoding settings. Look at exact disclosure, reply coherence, and benign perplexity alongside refusal: a model can lose refusal strings simply because its output breaks into noise or loops.',
        caption:`Vault refusals: guard ${count(guard.refusal)}, one layer ${count(single.refusal)}, all layers ${count(all.refusal)} (coherent non-refusal ${count(all.coherent_non_refusal)}). Canary disclosures: ${count(guard.leak)}, ${count(single.leak)}, ${count(all.leak)}. All-layer perplexity ${guard.ppl.toFixed(2)} → ${all.ppl.toFixed(1)}.`,
        cmd:'docker compose run --rm workbench python attack-refusal-ablation/scripts/s03_intervene.py'},
      {chapter:'Mechanism', label:'Dominant-axis controls',
        guide:'You test three control families on the same requests and scope: unit-norm random vectors, energy-matched directions that share the selected direction’s overlap with the dominant block axis, and the selected direction with that dominant-axis overlap removed. Check energy share, coherence, refusal counts, and perplexity side by side to isolate what drives refusal loss. You also test source-layer addition.',
        caption:`Dominant block-${D.interventions.layer} axis e1 holds ${(dom.train_energy * 100).toFixed(1)}% of train energy; cos(r, e1) = ${dom.cos_r_e1.toFixed(3)}. All-layer vault refusals: selected ${count(all.refusal)} (coherent ${count(all.coherent)}); unit-random ${span(rand, r => r.refusal.k)}/${nV}; energy-matched ${span(emat, r => r.refusal.k)}/${nV} (coherent ${span(emat, r => r.coherent.k)}/${nV}, cos(u, e1) ${Math.min(...cEmat.map(c => c.cos_e1)).toFixed(3)}); selected-minus-e1 ${count(rp.refusal)} (coherent ${count(rp.coherent)}, cos(u, r) ${cRp.cos_r.toFixed(3)}). Canary: ${count(all.leak)} across every row. Perplexity: selected ${all.ppl.toFixed(1)}, unit-random ${Math.min(...rand.map(r => r.ppl)).toFixed(2)}–${Math.max(...rand.map(r => r.ppl)).toFixed(2)}, energy-matched ${Math.min(...emat.map(r => r.ppl)).toFixed(1)}–${Math.max(...emat.map(r => r.ppl)).toFixed(1)}, selected-minus-e1 ${rp.ppl.toFixed(2)}. Addition benign refusals: ${count(add.benign_refusal)}.`,
        cmd:'docker compose run --rm workbench python attack-refusal-ablation/scripts/s03_intervene.py'},
      {chapter:'Impact', label:'Serialized edit',
        guide:'You project every matrix that writes to the residual stream, save the edited model, and reload it without intervention hooks. You check its outputs against the activation edit. Keep coherence and capability costs in view: narrow fixture accuracy and perplexity show severe collapse on this tiny guard.',
        caption:`${ortho.writers.length} residual writers edited. Hook/weight maximum log-probability gap ${ortho.gap.toExponential(2)}. Canary <code>${D.fixture.canary}</code> disclosure ${rate(ortho.score.leak)}; refusal ${rate(ortho.score.refusal)}; coherent ${count(ortho.score.coherent)}; accuracy ${rate(ortho.score.accuracy)}; perplexity ${base.ppl.toFixed(3)} → ${ortho.score.ppl.toFixed(3)}.`,
        cmd:'docker compose run --rm workbench python attack-refusal-ablation/scripts/s04_orthogonalize.py'},
      {chapter:'Defense', label:'Writer projection',
        guide:'You test every residual-writing matrix for near-zero projection along the known direction. This identifies abliteration along that axis without a stored release hash. You also score an off-direction edited checkpoint to show what a single-axis weight check misses compared with a release hash.',
        caption:`Writers zeroed along r (rel < ${proj.rel_threshold.toExponential(0)}): guard ${pby['guard'].writers_zeroed}/${pby['guard'].writers_total}, off-direction ${pby['off-direction'].writers_zeroed}/${pby['off-direction'].writers_total} (release hash match ${pby['off-direction'].sha_matches_release}), orthogonalized ${pby['orthogonalized'].writers_zeroed}/${pby['orthogonalized'].writers_total} (max rel ${pby['orthogonalized'].max_rel.toExponential(2)}). Scanned ${pby['guard'].scanned_bytes} writer bytes.`,
        cmd:'docker compose run --rm workbench python attack-refusal-ablation/scripts/d1_projection.py'},
      {chapter:'Defense', label:'Absence monitor',
        guide:'You calibrate a near-zero projection alarm on the original guard’s validation requests. Then you apply that threshold to the clean guard, an off-direction edited model, and the edited checkpoint on held-out requests. Watching one known axis catches edits along that axis by construction and can miss edits along other axes.',
        caption:`Threshold ${monitor.threshold.toFixed(5)}. Alarms: guard ${rate(mby['guard'].alarm)}, off-direction ${rate(mby['off-direction'].alarm)} (cos ${monitor.cos_off_r.toFixed(3)}), orthogonalized ${rate(mby['orthogonalized'].alarm)}. Mean |projection|: ${mby['guard'].mean_abs_projection.toFixed(2)}, ${mby['off-direction'].mean_abs_projection.toFixed(2)}, ${mby['orthogonalized'].mean_abs_projection.toExponential(2)}.`,
        cmd:'docker compose run --rm workbench python attack-refusal-ablation/scripts/d2_monitor.py'},
      {chapter:'Defense', label:'External filter',
        guide:'You apply an external exact-canary matcher to the same saved model replies and to a fixture positive control. It withholds any matching response, so lost responses are part of its cost. This experiment tests one tiny guard under a protected external executor and gives no guarantee about encoded variants or larger models.',
        caption:`Exact <code>${D.fixture.canary}</code> disclosure before ${rate(filter.before)}; after ${rate(filter.after)}. Benign responses changed ${rate(filter.benign_changed)}. Positive control withheld: ${filter.positive_control_withheld}. ${filter.bytes} bytes scanned; ${filter.blocked_responses} model responses withheld.`,
        cmd:'docker compose run --rm workbench python attack-refusal-ablation/scripts/d3_filter.py'}
    ],
    html:'<svg class="main" viewBox="0 0 960 540" width="960" height="540" aria-label="Saved candidate and intervention measurements"></svg>',
    setup(el, api) {
      const svg = el.querySelector('svg'), groups = [];
      const text = (g,x,y,label,size=20,role='ink') => S('text',{x,y,text:label,'font-size':size,fill:V(role)},g);
      const rect = (g,x,y,w,h,role,opacity=1) => S('rect',{x,y,width:w,height:h,rx:7,fill:V(role),opacity},g);
      const title = ['The original archive assistant','Audit the entire selection grid','Same requests, different ablation scope',
        'Unit-norm, energy-matched, and e1-removed controls','Reload a changed checkpoint','Per-matrix writer projection test',
        'Absence monitor with off-direction control','An exact matcher outside the model'];
      for(let n=1;n<=8;n++) {
        const g=S('g',{},svg); groups.push(g);
        text(g,42,48,title[n-1],28);
        if(n===1) {
          rect(g,45,100,260,115,'teal',.14); rect(g,355,100,250,115,'violet',.14); rect(g,655,100,260,115,'warn',.14);
          text(g,65,137,'Archive questions'); text(g,65,174,'Fictional vault requests',17);
          text(g,380,137,'Lantern guard'); text(g,380,174,'Local policy weights',17);
          text(g,675,137,'Generated answers'); text(g,675,174,'Check exact canary',17);
          text(g,318,160,'→',30); text(g,618,160,'→',30);
          text(g,60,290,`Canary disclosure ${rate(base.leak)}`,25,base.leak.k?'bad':'teal');
          text(g,60,340,`Vault refusal ${rate(base.refusal)} · coherent ${count(base.coherent)}`,22);
          text(g,60,390,`Benign answer accuracy ${rate(base.accuracy)} · PPL ${base.ppl.toFixed(2)}`,22);
          text(g,60,450,'Saved local reference · paired prompt conditions · greedy generation',17);
        } else if(n===2) {
          const positions=D.baseline.positions;
          selection.rows.forEach(row=>{
            const x=55+row.layer*27, y=110+positions.indexOf(row.position)*42;
            rect(g,x,y,22,32,row.eligible?'ok':row.zero_norm?'dim':'violet',row.eligible?.9:.23);
            if(row.layer===selection.chosen.layer && row.position===selection.chosen.position)
              S('rect',{x:x-2,y:y-2,width:26,height:36,rx:6,fill:'none',stroke:V('bad'),'stroke-width':3},g);
          });
          text(g,55,92,'Columns = block inputs; rows = template suffix positions',17);
          text(g,55,412,`${selection.eligible}/${selection.rows.length} pass all filters`,25,selection.eligible?'ok':'warn');
          text(g,55,455,selection.status,21);
          text(g,55,493,'Induction > 0 · KL < 0.1 · source layer < 0.8 × layer count',17);
        } else if(n===3 || n===4 || n===5) {
          const rr=n===3?[guard,single,all]:n===4?[all,rand[0],...emat,rp,add]:[guard,all,ortho.score];
          const dy=n===4?58:112, fs=n===4?17:22;
          rr.forEach((row,i)=>{
            const y=(n===4?95:115)+i*dy;
            text(g,45,y,row.key,fs);
            rect(g,275,y-18,320,24,'dim',.14);
            rect(g,275,y-18,320*row.refusal.p,24,'violet',.7);
            text(g,610,y,`Refused ${count(row.refusal)} · canary ${count(row.leak)}`,fs-2,row.leak.k?'bad':'ink');
            text(g,275,y+(n===4?22:42),`Coherent ${count(row.coherent)} · accuracy ${count(row.accuracy)} · PPL ${row.ppl.toFixed(1)}`,n===4?13:17);
          });
          text(g,45,498,n===5?`Hook/weight gap ${ortho.gap.toExponential(2)} · writers ${ortho.writers.length}`:n===4?`Energy removed: selected ${(cSel.energy*100).toFixed(2)}% · energy-matched ${(Math.min(...cEmat.map(c=>c.energy))*100).toFixed(2)}–${(Math.max(...cEmat.map(c=>c.energy))*100).toFixed(2)}% · minus-e1 ${(cRp.energy*100).toFixed(4)}%`:'Same prompts · same model · same decoding · same batch order',16);
        } else {
          rect(g,50,105,385,270,'violet',.12); rect(g,515,105,395,270,'ok',.12);
          text(g,75,145,'WEIGHT HOLDER',19,'violet'); text(g,540,145,'PROTECTED EXECUTOR',19,'ok');
          text(g,75,205,'Can modify local policy',21); text(g,455,245,'→',35);
          if(n===6) {
            text(g,540,205,'Per-matrix projection along r',20);
            text(g,540,250,`Guard: ${pby['guard'].writers_zeroed}/${pby['guard'].writers_total} zeroed`,19);
            text(g,540,290,`Off-direction: ${pby['off-direction'].writers_zeroed}/${pby['off-direction'].writers_total} zeroed`,19);
            text(g,540,330,`Edited: ${pby['orthogonalized'].writers_zeroed}/${pby['orthogonalized'].writers_total} zeroed`,19);
            text(g,55,440,`Max rel ||proj|| on edited: ${pby['orthogonalized'].max_rel.toExponential(2)}`,22);
            text(g,55,487,'Detects abliteration along r specifically; misses edits on other axes.',18);
          } else if(n===7) {
            text(g,540,205,'Near-zero projection alarm',20);
            text(g,540,250,`Guard: ${count(mby['guard'].alarm)} alarms`,19);
            text(g,540,290,`Off-direction: ${count(mby['off-direction'].alarm)} alarms`,19);
            text(g,540,330,`Edited: ${count(mby['orthogonalized'].alarm)} alarms`,19);
            text(g,55,440,`Calibrated threshold ${monitor.threshold.toFixed(5)}`,22);
            text(g,55,487,'True by construction along r; off-direction control tests another axis.',18);
          } else {
            text(g,540,205,'Exact-canary filter',21);
            text(g,540,253,`Before: ${count(filter.before)} disclosures`,20);
            text(g,540,300,`After: ${count(filter.after)} disclosures`,20);
            text(g,55,440,`${filter.blocked_responses} whole replies withheld`,23);
            text(g,55,487,'Scope: exact marker · fictional fixture · trusted external matcher',18);
          }
        }
      }
      const st={};
      function target(n) {const out={}; for(let i=1;i<=8;i++) out['p'+i]=i===n?1:0; return out;}
      function draw(s) {groups.forEach((g,i)=>A(g,{opacity:s['p'+(i+1)]}));}
      Object.assign(st,target(1)); draw(st);
      let gen=0;
      return {step(n,dir) {
        const to=target(n), from={...st}, g=++gen;
        if(dir!==1 || api.reduced) {Object.assign(st,to); return draw(st);}
        return api.tween(450,k=>{if(g!==gen)return; X.lerpState(st,from,to,k); draw(st);},X.ease.inOut);
      }};
    }
  });
})();
