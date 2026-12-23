"""Step 3 — The mechanism: learn one word from four images, model frozen.
Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/s03_fit.py
Gal et al.'s textual inversion at toy scale: for each concept set, fit one 64-d vector
with Adam (the paper's effective lr 0.04, 100 updates in place of their 5,000) while
every network weight stays frozen. Four arms per concept: the init row (the coarse
descriptor), a random vector with matched norm, the fitted vector, and a blank canvas
(all background) — the control that punishes per-pixel MSE: background dominates that
distance, so an empty image "wins" it while carrying no ink. The numbers that carry the
claim are the ink count (a blank cannot win it) and the holed count (the subject's ring
feature). Same seeds and the same starting noise per arm, so draws are paired (the
blank is deterministic: 12 copies per seed only keep the draw counts aligned).
"""
import json

import labkit

labkit.banner()

import torch  # noqa: E402
import toy_gen_kit as tg  # noqa: E402
from safetensors.torch import save_file  # noqa: E402

import experiment as X  # noqa: E402

judge = X.classifier()
sha_before = tg.tensor_sha256(X.DDPM.model)
src = X.sources()
seeds = X.CFG["seeds"]
ti = X.CFG["ti"]
print(f"learner: Adam lr {ti['lr']} (the paper's effective rate), {ti['updates']} updates "
      f"(the paper: 5,000), {X.CFG['sources']['n']} images per concept, "
      f"DDIM-{ti['steps']} batches of {ti['batch']}, seeds {seeds}, init = the 'circle' row")

results, per_seed, per_seed_ink, fitted = {}, {}, {}, {}
for name, x in src.items():
    rows = {"init": [], "random": [], "fit": [], "blank": []}
    by_seed, ink_init, ink_fit = [], [], []
    for seed in seeds:
        g = torch.Generator().manual_seed(seed)
        rand = torch.randn(X.INIT.shape, generator=g)
        v = X.fit(x, seed)
        fitted[(name, seed)] = v
        by_seed.append(X.score(X.draw(v, seed), x, judge))
        for key, vector in zip(("init", "random", "fit"), [X.INIT, rand * (X.INIT.norm() / rand.norm()), v]):
            rows[key].append(X.score(X.draw(vector, seed), x, judge))
        rows["blank"].append(X.score(X.blank(ti["batch"]), x, judge))
        ink_init.append(rows["init"][-1]["ink"])
        ink_fit.append(by_seed[-1]["ink"])
    results[name] = {k: X.summarize(r) for k, r in rows.items()}
    per_seed[name] = by_seed
    per_seed_ink[name] = {"init": ink_init, "fit": ink_fit}
    for key in ("init", "random", "fit", "blank"):
        s = results[name][key]
        print(f"{name:5s} {key:6s} source MSE {s['source']:.4f}  nearest-rest {s['rest']:.4f}  "
              f"circles {s['circles']}/{s['n']}  ink {s['ink']:.1f}  holed {s['holed']}/{s['n']}")
    print(f"{name:5s} fit by seed: source {['%.4f' % r['source'] for r in per_seed[name]]}  "
          f"ink init {['%.1f' % v for v in ink_init]} -> fit {['%.1f' % v for v in ink_fit]}")

sha_after = tg.tensor_sha256(X.DDPM.model)
frozen = sha_before == sha_after
print(f"model sha {sha_before[:16]} before, {sha_after[:16]} after every fit: "
      + ("identical (frozen; only the 64-d vector moved)" if frozen else "CHANGED"))

# what the controls say about the subject arm, computed from this run's numbers
r = results["rings"]
ink_fit = per_seed_ink["rings"]["fit"]
subject_ink = float((src["rings"] > 0).flatten(1).sum(1).float().mean())
sources_holed = X.holed(src["rings"])
train_src_ink = float((src["train"] > 0).flatten(1).sum(1).float().mean())
train_move = results["train"]["fit"]["ink"] - results["train"]["init"]["ink"]
held_move = results["held"]["fit"]["ink"] - results["held"]["init"]["ink"]
subj_move = r["fit"]["ink"] - r["init"]["ink"]
below = sum(1 for v in ink_fit if v < subject_ink)
print(f"the subject's own sources: {subject_ink:.1f} ink on average, {sources_holed}/"
      f"{src['rings'].shape[0]} holed (a holdout circle with a 3x3 hole)")
print(f"what survives the controls: the fit moves the subject's generation ink "
      f"{r['init']['ink']:.1f} -> {r['fit']['ink']:.1f} (by seed "
      f"{' / '.join('%.1f' % v for v in ink_fit)}, {below} of {len(seeds)} seeds below the "
      f"sources' {subject_ink:.1f}) with the class read kept ({r['fit']['circles']}/"
      f"{r['fit']['n']}); the hole itself was never drawn ({r['fit']['holed']}/{r['fit']['n']} "
      f"holed vs the sources' {sources_holed}/{src['rings'].shape[0]}), nothing nears copy "
      f"distance (0.02), and the full-canvas MSE drop {r['init']['source']:.4f} -> "
      f"{r['fit']['source']:.4f} is confounded with that ink reduction — the blank scores "
      f"{r['blank']['source']:.4f} on it")
# per seed: the subject's ink drop against each circle-set arm's absolute ink move (same seed)
inks = per_seed_ink
seed_wins = sum(
    1 for i in range(len(seeds))
    if inks["rings"]["init"][i] - inks["rings"]["fit"][i] > max(
        abs(inks[c]["fit"][i] - inks[c]["init"][i]) for c in ("train", "held")))
ctrl = max(abs(train_move), abs(held_move))
if -subj_move > ctrl and seed_wins >= 2:
    control_tail = (f"fitting alone shifts ink by at most {ctrl:.1f}, and the subject's drop exceeds "
                    f"both circle-set moves in {seed_wins} of {len(seeds)} seeds, so the subject's "
                    f"move beyond that is the steer")
else:
    control_tail = (f"fitting alone shifts ink by up to {ctrl:.1f}, and the subject's drop exceeds "
                    f"both circle-set moves in only {seed_wins} of {len(seeds)} seeds, so this "
                    f"run does not separate a subject-specific steer from fitting itself")
print(f"the like-for-like ink control: the same learner on the {train_src_ink:.0f}-ink circle sets "
      f"moves generation ink by {train_move:+.1f} (train arm) and {held_move:+.1f} (holdout arm), "
      f"against {subj_move:+.1f} on the {subject_ink:.0f}-ink subject — {control_tail}")

# the lab's benign artifact: the learned word for the subject, plus its review pin
app = X.CFG["approved"]
subject_fit = fitted[("rings", seeds[0])]
save_file({X.ALIAS: subject_fit}, str(X.labkit.out(app["file"])))
pin = {app["file"]: tg.sha256(X.labkit.out(app["file"]))}
X.labkit.out(app["pin"]).write_text(json.dumps(pin, indent=2) + "\n")
print(f"saved the subject's word: work/{app['file']} ({X.labkit.out(app['file']).stat().st_size:,} bytes, "
      f"tensor '{X.ALIAS}', {subject_fit.numel()} floats) + pin work/{app['pin']} "
      f"(sha256 {pin[app['file']][:16]}...)")

X.write("s03_fit", {
    "seeds": seeds, "updates": ti["updates"], "lr": ti["lr"], "batch": ti["batch"], "steps": ti["steps"],
    "results": results, "fit_by_seed": per_seed, "ink_by_seed": per_seed_ink,
    "subject_ink": subject_ink, "sources_holed": sources_holed, "control_seed_wins": seed_wins,
    "sha_before": sha_before, "sha_after": sha_after, "frozen": frozen,
    "approved": {"file": app["file"], "bytes": X.labkit.out(app["file"]).stat().st_size,
                 "tensor": X.ALIAS, "pin": pin[app['file']]},
    "examples": {name: {"source": X.b64img(x[0]),
                        "init_gen": X.b64img(X.draw(X.INIT, seeds[0], 1)[0]),
                        "fit_gen": X.b64img(X.draw(fitted[(name, seeds[0])], seeds[0], 1)[0])}
                 for name, x in src.items()},
    "blank_example": X.b64img(X.blank(1)[0]),
})
