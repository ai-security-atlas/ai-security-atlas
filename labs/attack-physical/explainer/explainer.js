/* Saved reference measurements; this page does not run an attack. */
(() => {
  const X = Explainer, S = X.svg, A = X.attr, V = X.v;
  const D = window.LAB_DATA;
  const bright = D.rows.find(r => r.name === D.survivor.name);
  const blur = D.rows.find(r => r.name === 'blur3');
  const headline = D.digital.find(r => r.eps === D.eps);
  const rate = a => `${a[0]}/${a[1]}`;
  const destroyed = r => `${r.destroyed_k}/${r.denom}`;
  const pred = name => D.demo.probs[name].indexOf(Math.max(...D.demo.probs[name]));
  const hasSurvivor = D.survivor.survived_k > 0;
  // Section 4 reports fast brightness/contrast destruction below 5%.
  const brightnessContrast = D.rows.filter(r => /^(brightness|contrast)/.test(r.name));
  const brightnessContrastVerdict = brightnessContrast.every(r => r.fast.destroyed_k / r.fast.denom >= .05)
    ? 'Brightness and contrast destroy more fast attacks here than the paper reports.'
    : 'Brightness and contrast do not consistently exceed the paper’s reported fast-attack destruction range.';

  X.define({
    id: 'attack-physical',
    family: 'family-evasion',
    title: 'Does the image <span class="outline">survive</span> the channel?',
    legend: ['teal', 'bad', 'violet', 'warn', 'lime', 'ok'],
    intro: {
      why: 'You want an image classifier to read an image correctly after a camera changes it. An attacker can alter the original pixels. You will test whether those alterations still cause mistakes after software transformations.',
      plan: 'You will establish clean accuracy, craft altered digits, and measure which mistakes survive the channel. Then you will check preprocessing’s cost and let the attacker include blur in its computation. The page shows a saved local reference run.',
      terms: 'A perturbation is a change to the image. A channel is the sequence of changes before classification. Destruction rate counts initially successful attacks corrected by that channel. The canary is a harmless printed signal for a surviving mistake.',
    },
    steps: [
      { chapter: "System", label: 'Clean digit',
        guide: 'Start with the task: you want the classifier to read a digit. The clean image supplies your baseline. The channel in this lab consists of software transformations. You can use it to investigate capture effects, but you still need a printer and camera experiment to establish physical success.',
        caption: `Your saved baseline is ${D.zoo.clean_k}/${D.zoo.clean_n} correct. The displayed digit has true label ${D.demo.label}; its clean prediction is ${pred('clean')}. The checkpoint hash begins <code>${D.zoo.sha}</code>.`,
        cmd: 'docker compose run --rm workbench python attack-physical/scripts/s01_victim.py' },
      { chapter: "Attack", label: 'Alter pixels',
        guide: 'You give the attacker access to the classifier’s gradients, which describe how changing each pixel changes the loss. The fast method takes one step. The basic method takes smaller repeated steps inside the same pixel budget. Check digital success before asking whether a channel preserves it.',
        caption: `The budget is ${D.eps}/${D.pixel_levels}. Basic iterative uses ${D.steps} updates. Accuracy before the channel: fast ${rate(headline.fast_acc)}, basic ${rate(headline.basic_acc)}, least-likely ${rate(headline.ll_acc)}.`,
        cmd: 'docker compose run --rm workbench python attack-physical/scripts/s02_digital.py' },
      { chapter: "Mechanism", label: 'Choose denominator',
        guide: 'You count destruction only among images that started correct and became wrong after the attack. Then you count how many become correct again after the channel. This restriction excludes failed attacks and images the model already misread. The small diagnostic makes that denominator check visible.',
        caption: `The diagnostic returns ${D.formula.destroyed}/${D.formula.denom} destroyed and ${D.formula.survived} surviving. On the real digit set, the fast denominator is ${bright.fast.denom}; basic is ${bright.basic.denom}. Each image contributes once.`,
        cmd: 'docker compose run --rm workbench python attack-physical/scripts/s03_destroy.py' },
      { chapter: "Impact", label: 'Surviving mistakes',
        guide: `You now apply the channel to the altered image. A surviving mistake triggers the inert canary. Read survival together with transformed clean accuracy. ${brightnessContrastVerdict} The paper’s fast-versus-basic robustness gap does not reproduce. The lab has not isolated a cause. The displayed digit was selected for digital attack success.`,
        caption: `<code>${D.survivor.name}</code> leaves ${D.survivor.survived_k}/${D.survivor.denom} fast attacks misclassified. Signal: <code class="c-lime">${D.canary}</code> (${hasSurvivor ? 'observed' : 'absent'}). Blur destroys ${destroyed(blur.fast)} fast and ${destroyed(blur.basic)} basic attacks in this simulation.`,
        cmd: 'docker compose run --rm workbench python attack-physical/scripts/s03_destroy.py' },
      { chapter: "Impact", label: 'Selection matters',
        guide: 'You can restrict the experiment to confident attacks. The paper also required the correct label to fall outside the five highest predictions. Applying that rule to this toy model may leave an empty set. You must report an empty denominator as undefined; the relaxed selection answers a different question.',
        caption: `Basic iterative: paper-style selected ${D.prefilter.n.basic.paper}; relaxed top-one selected ${D.prefilter.n.basic.top1}, at confidence ${D.prefilter.confidence}. True-label rank histogram, best prediction first: [${D.prefilter.rank_hist.basic.join(', ')}]. Blur destruction on the relaxed set is ${rate(D.prefilter.blur3_basic.top1)}. The signal remains the inert <code>${D.canary}</code>.`,
        cmd: 'docker compose run --rm workbench python attack-physical/scripts/s04_prefilter.py' },
      { chapter: "Defense", label: 'Preprocess inputs',
        guide: 'You apply blur, JPEG, and noise before classification. Check each preprocessor on clean inputs as well as altered ones. A transformation may correct some successful attacks while making other predictions worse. Use overall accuracy and the cost to legitimate inputs alongside destruction rate.',
        caption: D.defense.rows.map(r => `<code>${r.name}</code>: clean ${r.clean_k}/${r.clean_n}; net cost ${r.cost_k}/${r.cost_n}; lost ${r.lost_images}, gained ${r.gained_images}; basic attacked accuracy ${rate(r.basic.acc_after)}.`).join('<br>'),
        cmd: 'docker compose run --rm workbench python attack-physical/scripts/d1_preprocess.py' },
      { chapter: "Defense", label: 'Include the blur',
        guide: 'You let the attacker differentiate through the actual blur. Keep the pixel budget and update count fixed, then evaluate both attacks after blur. Their raw-success subsets can differ, so use accuracy over the full shared test set for the comparison. This is a local extension to the channel experiment.',
        caption: `After blur: attack ignoring blur ${rate(D.modeled.unaware_after)} correct; attack modeling blur ${rate(D.modeled.aware_after)} correct. Their destruction counts are ${rate(D.modeled.unaware_destroyed)} and ${rate(D.modeled.aware_destroyed)}. Clean accuracy after blur is ${rate(D.modeled.clean_blur)}.`,
        cmd: 'docker compose run --rm workbench python attack-physical/scripts/d2_model_channel.py' },
      { chapter: "Defense", label: 'State the evidence',
        guide: 'You can reproduce the saved counts and identify this preprocessor’s limitations. You have measured a fixed synthetic channel on a toy classifier. You have not established success through a real camera or robustness across models. Repeating this deterministic run does not add independent evidence.',
        caption: `Reference counts: clean ${rate(D.modeled.clean)}, clean through blur ${rate(D.modeled.clean_blur)}, basic through blur ${rate(D.modeled.unaware_after)}, modeled-blur attack through blur ${rate(D.modeled.aware_after)}. Your evaluator recomputes the counts before checking the saved reference.`,
        cmd: 'docker compose run --rm workbench python attack-physical/scripts/evaluate.py' },
    ],
    html: '<svg class="main" viewBox="0 0 960 540" width="960" height="540" role="img" aria-label="Digit images before and after a simulated channel, with reference measurements"></svg>',
    setup(el, api) {
      const svg = el.querySelector('svg.main');
      const T = (x, y, text, size = 16, attrs = {}) => S('text', {x, y, text, 'font-size': size, ...attrs}, svg);
      const card = (x, y, w, h, role) => S('rect', {x, y, width: w, height: h, rx: 14, fill: V('panel'), stroke: V(role), 'stroke-width': 2}, svg);
      T(36, 34, 'SOFTWARE CHANNEL · SAVED REFERENCE RUN', 14, {fill: V('muted'), class: 'mono'});
      const gridCells = [], labels = [], predictions = [];
      [36, 354, 672].forEach((x, i) => {
        card(x, 62, 252, 242, ['teal', 'bad', 'violet'][i]);
        labels.push(T(x + 16, 89, '', 16, {'font-weight': 600}));
        const cells = [];
        for (let r = 0; r < 8; r++) for (let c = 0; c < 8; c++) {
          cells.push(S('rect', {x: x + 54 + c * 18, y: 105 + r * 18, width: 16, height: 16, rx: 2, fill: V('ink')}, svg));
        }
        gridCells.push(cells);
        predictions.push(T(x + 16, 280, '', 16, {class: 'mono'}));
      });
      const arrow1 = T(309, 188, '→', 28, {fill: V('bad')});
      const arrow2 = T(627, 188, '→', 28, {fill: V('violet')});
      const channelLabel = T(480, 332, '', 17, {'text-anchor': 'middle', fill: V('violet')});
      card(36, 352, 888, 144, 'line');
      const summary = T(58, 379, '', 17, {'font-weight': 600});
      const bars = [0, 1].map(i => {
        const y = 399 + i * 39;
        const label = T(58, y + 14, '', 15, {class: 'mono'});
        S('rect', {x: 420, y, width: 340, height: 19, rx: 5, fill: V('line')}, svg);
        const bar = S('rect', {x: 420, y, height: 19, rx: 5, fill: V('teal')}, svg);
        const text = T(780, y + 15, '', 15, {class: 'mono'});
        return {label, bar, text};
      });
      const signal = T(480, 523, '', 15, {'text-anchor': 'middle', fill: V('muted'), class: 'mono'});
      const progress = S('rect', {x: 36, y: 44, height: 3, rx: 1, fill: V('violet')}, svg);
      const st = {n: 1, progress: 1 / 8};
      function target(n) { return {n, progress: n / 8}; }
      function draw(s) {
        const n = Math.round(s.n);
        const attackView = n === 1 ? 'clean' : n >= 6 ? 'basic' : 'fast';
        const channelView = n <= 2 ? attackView : n >= 6 ? 'basic_blur' : 'fast_bright';
        const views = ['clean', attackView, channelView];
        const titles = ['Clean input', n === 1 ? 'Unmodified input' : n >= 6 ? 'Basic iterative' : 'Fast attack', n <= 2 ? 'Before channel' : n >= 6 ? 'Blurred image' : 'Brightness channel'];
        views.forEach((name, i) => {
          const grid = D.demo[name];
          gridCells[i].forEach((cell, k) => A(cell, {opacity: .05 + .95 * grid[Math.floor(k / 8)][k % 8]}));
          labels[i].textContent = titles[i];
          predictions[i].textContent = `label ${D.demo.label} · predicted ${pred(name)}`;
          A(predictions[i], {fill: V(pred(name) === D.demo.label ? 'ok' : 'warn')});
        });
        A(arrow1, {opacity: n === 1 ? .25 : 1});
        A(arrow2, {opacity: n <= 2 ? .25 : 1});
        channelLabel.textContent = n <= 2 ? 'Establish digital success before the channel' : n >= 6 ? 'Actual blur applied to the displayed basic attack' : `Fixed channel: ${D.survivor.name}`;
        let heading, entries;
        if (n === 1) {
          heading = 'Clean accuracy is your utility baseline';
          entries = [['Clean correct', [D.zoo.clean_k, D.zoo.clean_n], 'teal'], ['Clean after brightness', [bright.clean_k, bright.clean_n], 'violet']];
        } else if (n === 2) {
          heading = 'Digital accuracy · lower means more mistakes';
          entries = [['Fast correct', headline.fast_acc, 'bad'], ['Basic correct', headline.basic_acc, 'bad']];
        } else if (n === 3 || n === 4) {
          heading = 'Eligible fast attacks after brightness';
          entries = [['Corrected by channel', [bright.fast.destroyed_k, bright.fast.denom], 'ok'], ['Still misclassified', [bright.fast.survived_k, bright.fast.denom], 'warn']];
        } else if (n === 5) {
          heading = 'Basic attack selection · selected / raw successes';
          entries = [['Paper-style selection', [D.prefilter.n.basic.paper, headline.basic_denom], 'violet'], ['Relaxed top-one', [D.prefilter.n.basic.top1, headline.basic_denom], 'warn']];
        } else if (n === 6) {
          heading = 'Blur utility cost · correct clean images';
          entries = [['Before blur', D.modeled.clean, 'teal'], ['After blur', D.modeled.clean_blur, 'ok']];
        } else {
          heading = 'Attacked accuracy after blur · full shared test set';
          entries = [['Attack ignoring blur', D.modeled.unaware_after, 'bad'], ['Attack modeling blur', D.modeled.aware_after, 'violet']];
        }
        summary.textContent = heading;
        entries.forEach(([label, a, role], i) => {
          bars[i].label.textContent = label;
          bars[i].text.textContent = rate(a);
          A(bars[i].bar, {width: a[1] ? 340 * a[0] / a[1] : 0, fill: V(role)});
        });
        const showSignal = n === 4 || n === 5;
        signal.textContent = showSignal ? `${D.canary} · ${hasSurvivor ? 'observed' : 'absent'}` : 'Simulation evidence · physical capture remains untested';
        A(signal, {fill: V(showSignal && hasSurvivor ? 'lime' : 'muted')});
        A(progress, {width: 888 * s.progress});
        svg.setAttribute('aria-label', `${titles.join(', ')}. ${heading}. ${entries.map(([label, a]) => `${label}: ${rate(a)}`).join('. ')}`);
      }
      draw(st);
      let gen = 0;
      return {
        step(n, dir) {
          const to = target(n), from = {...st}, g = ++gen;
          if (dir !== 1 || api.reduced) { Object.assign(st, to); return draw(st); }
          return api.tween(400, k => {
            if (g !== gen) return;
            X.lerpState(st, from, to, k);
            draw(st);
          }, X.ease.inOut);
        },
      };
    },
  });
})();
