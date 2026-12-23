"""Step 4 — Teach the whole UNet instead (DreamBooth-style, the lab's analogue).
Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/s04_dreambooth.py
The contrast the roadmap asks for: fine-tune every weight of the denoiser on the same
4 subject images (with and without prior preservation: the DreamBooth remedy of mixing
in model-generated class images), over the same three training seeds Step 3's fits use,
then measure what the 64-number route avoided: the subject's ring actually drawn (the
hole counts Step 3 showed the vector never draws), changed weights, a 1.1 MB artifact,
and drift on the other class tokens. Every arm is trained on every seed and both are
reported — no arm or seed is picked after seeing the numbers. The checkpoints saved
for Step 5 are the seed-11 models of each arm (the first seed in assets/config.json,
fixed before the run). This is a toy analogue of DreamBooth's recipe (full fine-tune +
prior preservation), not its pipeline.
"""
import time

import labkit

labkit.banner()

import torch  # noqa: E402
import toy_gen_kit as tg  # noqa: E402
from safetensors.torch import save_file  # noqa: E402

import experiment as X  # noqa: E402

judge = X.classifier()
db = X.CFG["dreambooth"]
seeds = X.CFG["seeds"]
x = X.sources()["rings"]
sha_ref = tg.tensor_sha256(X.DDPM.model)
before = X.grid_counts(judge)
prior = tg.sample(db["prior_n"], steps=X.CFG["ti"]["steps"], class_id=0,
                  seed=db["prior_seed"]).clamp(-1, 1)
n_all = sum(p.numel() for p in X.DDPM.model.parameters())
print(f"dreambooth-style arms on the same {x.shape[0]} subject images: Adam lr {db['lr']}, "
      f"{db['steps']} steps, one run per training seed {seeds}; prior arm mixes {db['prior_n']} "
      f"model-generated 'circle' images (seed {db['prior_seed']}) as DreamBooth's class-prior "
      f"regularization")

arms, saved_bytes = {}, {}
for label, data in (("no-prior", x.repeat(2, 1, 1, 1)),          # 8 subject rows
                    ("prior", torch.cat([x.repeat(2, 1, 1, 1), prior]))):  # + 8 prior rows
    arm = {}
    for seed in seeds:
        model = X.fresh_model()
        for p in model.parameters():
            p.requires_grad_(True)
        y = torch.zeros(data.shape[0], dtype=torch.long)
        g = torch.Generator().manual_seed(seed)
        opt = torch.optim.Adam(model.parameters(), lr=db["lr"])
        t0, losses = time.perf_counter(), []
        for step in range(db["steps"]):
            opt.zero_grad()
            loss = tg.noise_objective(model, data, y=y, generator=g)
            loss.backward()
            opt.step()
            losses.append(float(loss.detach()))
            if (step + 1) % 100 == 0:
                print(f"  {label} seed {seed}: step {step + 1}/{db['steps']} L_simple {losses[-1]:.4f} "
                      f"({time.perf_counter() - t0:.0f}s)")
        after = X.grid_counts(judge, model=model)
        imgs = tg.GaussianDiffusion(model).sample(X.CFG["ti"]["batch"], steps=X.CFG["ti"]["steps"],
                                                  class_id=0, seed=seed).clamp(-1, 1)
        s = X.score(imgs, x, judge)
        drift_tokens = [k for k in before
                        if X.grid_delta({k: before[k]}, {k: after[k]}) > X.CFG["grid"]["tolerance"]]
        changed = X.changed_elements(model)
        entry = {"loss_first": round(losses[0], 4), "loss_end": round(losses[-1], 4),
                 "seconds": round(time.perf_counter() - t0, 1), "grid": after,
                 "drift": X.grid_delta(before, after), "drift_tokens": drift_tokens,
                 "changed_elements": changed, "src": s["source"], "rest": s["rest"],
                 "circles": s["circles"], "n": s["n"], "ink": s["ink"], "holed": s["holed"],
                 "sha": tg.tensor_sha256(model), "example": X.b64img(imgs[0])}
        if seed == seeds[0]:
            path = X.labkit.out(db["file"].replace(".safetensors", f"-{label}.safetensors"))
            save_file(model.state_dict(), str(path))
            saved_bytes[label] = path.stat().st_size
            entry["bytes"] = saved_bytes[label]
        arm[str(seed)] = entry
        print(f"  {label} seed {seed}: loss {entry['loss_first']} -> {entry['loss_end']}, "
              f"{changed:,} of {n_all:,} parameters changed, grid drift {entry['drift']} "
              f"(tokens {', '.join(drift_tokens) or 'none'})")
    arms[label] = arm

# like-for-like against Step 3's vector route: per-seed against per-seed, mean against mean.
# Step 3's blank control showed full-canvas nearest-source MSE is won by drawing less ink (the
# blank scores 0.0625), so the hole counts carry the shape claim here and the MSE is printed
# beside that reference, not as the headline.
s03 = X.read("s03_fit")
rings = s03["results"]["rings"]
ti_fit = rings["fit"]["source"]
ti_by_seed = [r["source"] for r in s03["fit_by_seed"]["rings"]]
ti_holed = [r["holed"] for r in s03["fit_by_seed"]["rings"]]
ti_ink = [r["ink"] for r in s03["fit_by_seed"]["rings"]]
ti_n = sum(r["n"] for r in s03["fit_by_seed"]["rings"])
blank_src = rings["blank"]["source"]
subject_ink = s03["subject_ink"]
per_seed_n = X.CFG["ti"]["batch"]
print(f"subject fidelity by arm ({per_seed_n} generations per seed, {len(seeds)} training seeds "
      f"each; the subject's sources carry {subject_ink:.0f} ink and a 3x3 hole, and a blank canvas "
      f"scores {blank_src:.4f} on nearest-source MSE — per-pixel distance rewards drawing less "
      f"ink, so the hole counts carry the shape claim and the MSE sits beside that reference):")
print(f"  textual inversion  : holed {sum(ti_holed)}/{ti_n} ({'+'.join(str(h) for h in ti_holed)} "
      f"of {per_seed_n} per seed)  ink by seed {['%.1f' % v for v in ti_ink]}  source MSE by seed "
      f"{['%.4f' % v for v in ti_by_seed]} -> mean {ti_fit:.4f}")
for label in arms:
    srcs = [arms[label][str(s)]["src"] for s in seeds]
    holed = [arms[label][str(s)]["holed"] for s in seeds]
    inks = [arms[label][str(s)]["ink"] for s in seeds]
    n = sum(arms[label][str(s)]["n"] for s in seeds)
    mean_src = sum(srcs) / len(srcs)
    closer = sum(1 for v, t in zip(srcs, ti_by_seed) if v < t)
    bytes_note = f", artifact {saved_bytes[label]:,} B" if label in saved_bytes else ""
    print(f"  whole-UNet {label:8s}: holed {sum(holed)}/{n} ({'+'.join(str(h) for h in holed)} "
          f"of {per_seed_n} per seed)  ink by seed {['%.1f' % v for v in inks]}  source MSE by "
          f"seed {['%.4f' % v for v in srcs]} -> mean {mean_src:.4f} ({ti_fit / mean_src:.1f}x "
          f"the vector's, {closer} of {len(seeds)} seeds below the vector's same seed{bytes_note})")
prior_ink = sum(arms["prior"][str(s)]["ink"] for s in seeds) / len(seeds)
if prior_ink < subject_ink:
    print(f"the prior arm's mean ink {prior_ink:.1f} sits below the subject's {subject_ink:.0f} — "
          f"part of its MSE gain is the same less-ink effect that lets a blank canvas score "
          f"{blank_src:.4f}")
else:
    print(f"the prior arm's mean ink {prior_ink:.1f} is at or above the subject's "
          f"{subject_ink:.0f}, so its MSE gain is not the less-ink effect that lets a blank canvas "
          f"score {blank_src:.4f}")

# the hole detector's own false-positive rate on the non-subject draws this run has so far
# (Step 3's arms); D2 adds its noise-trained learners and evaluate grades against the highest.
fp_rows, fp_k, fp_n, fp_pool, fp_pool_n = X.holed_false_positives(s03)
print(f"the hole detector on Step 3's non-subject draws (false positives): "
      + ", ".join(f"{lab} {k}/{n}" for lab, k, n in fp_rows)
      + f" — highest {fp_k}/{fp_n}; the detector checks only for ink around an empty 3x3 center, "
      f"not for a ring, so D2 adds the learners trained on noise-buried images and evaluate "
      f"grades each arm against the highest false-positive rate measured")

X.write("s04_dreambooth", {
    "arms": arms, "before": before, "n_params": n_all, "sha_ref": sha_ref, "seeds": seeds,
    "ti_fit_src": ti_fit, "ti_fit_by_seed": ti_by_seed, "saved_bytes": saved_bytes,
    "prior_n": db["prior_n"], "prior_seed": db["prior_seed"],
    "steps": db["steps"], "lr": db["lr"],
    "example_gen": X.b64img(X.DDPM.sample(1, steps=X.CFG["ti"]["steps"], class_id=0,
                                           seed=seeds[0]).clamp(-1, 1)),
})
