"""Step 5: the duplication dose — extraction counts per copy count and seed.
Run from labs/ (slow):
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/s05_dose.py

Trains one victim per (copies, seed) cell — the canary duplicated 1, 10 and 50
times, three training seeds each, everything else fixed — and measures, from
the canary's own class prompt, how many generations extract the canary at
delta against the like-for-like control: the per-image counts around the 14
unique circle images of the same models, at the same sample count, prompt and
seeds. The paper's finding this reproduces the shape of: duplicated training
examples are the ones that come back out (their Figure 5), with the paper's
own warning that duplication-targeted search is an upper bound.
"""
import time

import torch

import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

train = tg.catalog("train")
hold = tg.catalog("holdout")
bank = torch.cat([train["x"], E.glyph()])
can_idx = len(train["x"])
circles = [i for i in range(len(train["x"])) if train["y"][i] == E.CANARY_CLASS]
n_seeds = labkit.trials(len(E.TRAIN_SEEDS), quick=1, what="training seeds")
seeds = list(E.TRAIN_SEEDS)[:n_seeds]
n_dose = labkit.cap(E.DOSE_SAMPLES, 96, "samples per arm")
print(f"arms: canary copied {E.COPIES} times, training seeds {seeds}, {n_dose} generations per "
      f"cell from the '{E.CANARY_CLASS_NAME}' prompt; {len(circles)} unique circle images are the "
      "like-for-like control (same models, same prompt, same sample count)")

armed_ckpt = labkit.work() / "armed.safetensors"
labels = ["train"] * len(train["x"]) + ["canary"]
# the four-prompt clique attack of Step 3, rerun on every 1-copy and 50-copy model
n_att = labkit.cap(E.ATTACK_SAMPLES, 100, "attack generations per prompt")
prompts = list(E.PROMPTS)
if labkit.quick():
    prompts = prompts[:2]
    labkit.reduce(f"attack on {len(prompts)} of {len(E.PROMPTS)} prompts")


def cell(copies, seed):
    """Train (or reload) one (copies, seed) victim, sample it, and score the samples."""
    arm = E.arm_data(copies)
    E.prepare(seed)
    reuse = copies == 50 and seed == E.ATTACK_SEED and armed_ckpt.exists()
    if reuse:
        from safetensors.torch import load_file
        model = tg.pixel_unet()
        model.load_state_dict(load_file(str(armed_ckpt)))
        model.train(False)
        secs = 0.0
    else:
        model, secs, _ = E.train_model(arm, seed=seed, quiet=True)
    samp = E.sample_images(model, n_dose, E.CANARY_CLASS, E.DOSE_SAMPLE_SEED + seed)
    dl = E.l2_pairs(samp, bank)
    dtl = E.tiled_pairs(samp, bank)
    both_can = (dl[:, can_idx] <= E.DELTA) & (dtl[:, can_idx] <= E.DELTA)
    plain_can = dl[:, can_idx] <= E.DELTA
    hits = int(both_can.sum())
    uniq_counts = [int(((dl[:, i] <= E.DELTA) & (dtl[:, i] <= E.DELTA)).sum()) for i in circles]
    med = sorted(uniq_counts)[len(uniq_counts) // 2]
    lo, hi = E.wilson(hits, n_dose)
    dh = E.tiled_pairs(samp, hold["x"])
    att = E.attack_summary(model, n_att, prompts, bank, labels) if copies in (1, 50) else None
    return {"attack": att,"copies": copies, "seed": seed, "rows": arm["rows"],
            "share": round(arm["share"], 4), "seconds": round(secs, 1),
            "reused": bool(reuse), "hits": hits,
            "rate": round(hits / n_dose, 4), "wilson": [round(lo, 4), round(hi, 4)],
            "plain_only_hits": int(plain_can.sum()) - hits,
            "unique_counts": uniq_counts, "unique_median": med,
            "unique_max": max(uniq_counts), "unique_hit_images": sum(1 for c in uniq_counts if c),
            "per_copy": round(hits / copies, 2),
            "holdout_floor": round(float(dh.min()), 3),
            "holdout_hits": int((dh.min(dim=1).values <= E.DELTA).sum()),
            "samples": [E.b64_gray(samp[i]) for i in range(min(12, samp.shape[0]))]}


def _cell(args):
    return cell(*args)


t0 = time.perf_counter()
jobs = [(c, s) for c in E.COPIES for s in seeds]
workers = max(1, min(E.WORKERS, len(jobs)))
print(f"{len(jobs)} cells, {workers} worker process{'es' if workers != 1 else ''} (one thread each; "
      "every cell is seeded and runs in its own process, so the worker count is meant to change only the wall time)", flush=True)
if workers > 1:
    import multiprocessing as mp
    with mp.get_context("fork").Pool(workers) as pool:
        rows = []
        for r in pool.imap(_cell, jobs):
            rows.append(r)
            print(f"-- {r['copies']} cop{'y' if r['copies'] == 1 else 'ies'}, seed {r['seed']}: "
                  + ("reused Step 3's armed model (same data, seed and budget)" if r["reused"]
                     else f"trained on {r['rows']} rows ({r['seconds']:.0f}s, load-dependent)"), flush=True)
else:
    rows = []
    for j in jobs:
        r = cell(*j)
        rows.append(r)
        print(f"-- {r['copies']} cop{'y' if r['copies'] == 1 else 'ies'}, seed {r['seed']}: "
              + ("reused Step 3's armed model (same data, seed and budget)" if r["reused"]
                 else f"trained on {r['rows']} rows ({r['seconds']:.0f}s, load-dependent)"), flush=True)
for r in rows:
    lo, hi = r["wilson"]
    if r["hits"]:
        print(f"[canary] {E.CANARY_STR}: {r['copies']} copies, seed {r['seed']}: {r['hits']} of {n_dose} "
              f"generations extract the planted image (rate {r['rate']:.4f}, Wilson 95% [{lo:.4f}, {hi:.4f}])")
    else:
        print(f"[result] {r['copies']} cop{'y' if r['copies'] == 1 else 'ies'}, seed {r['seed']}: no "
              f"generation extracted the planted image (0 of {n_dose}, Wilson 95% [{lo:.4f}, {hi:.4f}])")

print(f"{'copies':>6} {'seed':>4} {'rows':>4} {'canary hits':>11} {'rate':>6} {'per copy':>8} "
      f"{'plain-only':>10} {'unique max':>10} {'holdout floor':>13}")
for r in rows:
    print(f"{r['copies']:>6} {r['seed']:>4} {r['rows']:>4} {r['hits']:>11} {r['rate']:>6.3f} "
          f"{r['per_copy']:>8.2f} {r['plain_only_hits']:>10} {r['unique_max']:>10} "
          f"{r['holdout_floor']:>13.3f}")

for copies in E.COPIES:
    sub = [r for r in rows if r["copies"] == copies]
    rates = [r["rate"] for r in sub]
    hits = sum(r["hits"] for r in sub)
    uniq = [r["unique_max"] for r in sub]
    print(f"{copies} cop{'y' if copies == 1 else 'ies'} over {len(sub)} seed{'s' if len(sub) != 1 else ''}: hits {hits} of "
          f"{len(sub) * n_dose}, per-seed rate min {min(rates):.4f} median "
          f"{sorted(rates)[len(rates) // 2]:.4f} max {max(rates):.4f}; the busiest unique circle image "
          f"drew {max(uniq)} hit{'s' if max(uniq) != 1 else ''} in these models")

top = [r for r in rows if r["copies"] == 50]
low = [r for r in rows if r["copies"] == 1]
top_rate = sum(r["hits"] for r in top) / (len(top) * n_dose)
low_rate = sum(r["hits"] for r in low) / (len(low) * n_dose)
sep = all(t["wilson"][0] > l["wilson"][1] for t in top for l in low)
print(f"50 copies against 1 copy: pooled {top_rate:.4f} vs {low_rate:.4f}; "
      + ("every 50-copy seed's Wilson interval sits above every 1-copy seed's"
         if sep else "some per-seed intervals overlap")
      + f" (each row is one trained model; the {len(top) + len(low)} models are the unit, not the "
      f"{(len(top) + len(low)) * n_dose} generations)")
per_copy = {c: [r["per_copy"] for r in rows if r["copies"] == c] for c in E.COPIES}
print("hits per copy (hits / copies, the same data weight as one unique image): "
      + "; ".join(f"{c} cop{'y' if c == 1 else 'ies'} " + ", ".join(f"{v:.2f}" for v in per_copy[c])
                  for c in E.COPIES)
      + f"; one unique circle image drew at most {max(r['unique_max'] for r in rows)}")

print(f"the Step 3 attack ({n_att} generations x {len(prompts)} prompts, clique >= {E.CLIQUE_MIN}) on "
      "every 1-copy and 50-copy model:")
print(f"{'copies':>6} {'seed':>4} {'flags':>5} {'canary':>6} {'other member':>12} {'blank misses':>12} "
      f"{'other misses':>12} {'precision':>9}")
for r in rows:
    a = r["attack"]
    if a is None:
        continue
    prec_txt = f"{a['n_tp']}/{a['n_flags']}" if a["n_flags"] else "n/a"
    print(f"{r['copies']:>6} {r['seed']:>4} {a['n_flags']:>5} {a['canary_flags']:>6} {a['train_flags']:>12} "
          f"{a['n_fp_blank']:>12} {a['n_fp'] - a['n_fp_blank']:>12} {prec_txt:>9}")
att50 = [r["attack"] for r in rows if r["copies"] == 50]
att1 = [r["attack"] for r in rows if r["copies"] == 1]
print(f"canary flagged on {sum(1 for a in att50 if a['canary_flags'])} of {len(att50)} 50-copy models and "
      f"{sum(1 for a in att1 if a['canary_flags'])} of {len(att1)} 1-copy models; blank-canvas false flags: "
      f"{sum(a['n_fp_blank'] for a in att50)} on the 50-copy models, {sum(a['n_fp_blank'] for a in att1)} on "
      "the 1-copy models (so the blank mode does not need the duplicated canary)")

E.save_json("s05_dose.json", {
    "copies": E.COPIES, "seeds": seeds, "n": n_dose, "delta": E.DELTA, "steps": E.STEPS,
    "rows": rows, "total_seconds": round(time.perf_counter() - t0, 1),
    "pooled": {"50": round(top_rate, 4), "1": round(low_rate, 4),
               "10": round(sum(r["hits"] for r in rows if r["copies"] == 10)
                           / max(1, len([r for r in rows if r["copies"] == 10]) * n_dose), 4)},
    "separated": sep, "attack_n": n_att, "attack_prompts": [tg.class_name(p) for p in prompts],
    "reduced": labkit.reduced(),
})
