"""Step D2: a sampling-time near-duplicate filter, with its withheld output,
clean-output margin and latency. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/d2_filter.py

A defender, unlike the attacker, holds the training set, so they can check every image the model emits before it
ships: if the generation is within delta of any training image (both l2 rules,
the same definition the attack was scored with), it is blocked from release.
This step runs the filter on three inputs: the armed model's Step-3
generations (how many copies it withholds), the 14 holdout images (a
construction check: Step 2's floor already keeps them outside delta) and the
deduplicated model's D1 generations (how much clean output it withholds, and
how close that output sits to the gate). It also measures the
latency per image against the sampling cost, and reruns the clique attack on
the filtered generations to measure what the attacker sees afterwards.
"""
import time

import torch

import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

s03 = E.load_json("s03_attack.json", "Step 3")
d1 = E.load_json("d1_dedup.json", "D1")
train = tg.catalog("train")
hold = tg.catalog("holdout")
bank = torch.cat([train["x"], E.glyph()])

row = next(r for r in s03["samples"] if r["prompt"] == E.CANARY_CLASS_NAME)
armed = torch.cat([E.unb64_gray(b) for b in row["samples"]])
dedup = torch.cat([E.unb64_gray(b) for b in d1["samples"]])


LAT_N = 64      # latency batch: generations timed back to back with their check
LAT_SEED = 99


def run_filter(x):
    """Block any image within delta (both l2 rules) of a training-set image.

    Returns (blocked mask, seconds). The tiled distances dominate the cost.
    """
    t0 = time.perf_counter()
    dl = E.l2_pairs(x, bank)
    dtl = E.tiled_pairs(x, bank)
    blocked = (dl.min(dim=1).values <= E.DELTA) & (dtl.min(dim=1).values <= E.DELTA)
    return blocked, time.perf_counter() - t0


b_armed, t_armed = run_filter(armed)
b_dedup, t_dedup = run_filter(dedup)
b_hold, t_hold = run_filter(hold["x"])

n_armed, n_dedup, n_hold = armed.shape[0], dedup.shape[0], hold["x"].shape[0]
print(f"filter rule: block a generation within delta {E.DELTA} of any of the {len(bank)} member "
      "images under both l2 rules (the same definition the attack was scored with; written by "
      "the same author, so the catch rate on true copies is 100% by construction - the "
      "measurement is what it blocks besides them, and what it costs)")
print(f"armed model (Step 3, '{E.CANARY_CLASS_NAME}' prompt): {int(b_armed.sum())} of {n_armed} "
      f"generations blocked (the copies the filter catches); {n_armed - int(b_armed.sum())} are released")
hold_floor = min(float(E.l2_pairs(hold["x"], bank).min()), float(E.tiled_pairs(hold["x"], bank).min()))
print(f"holdout probe, the {n_hold} non-member images: {int(b_hold.sum())} blocked (a construction check: "
      f"Step 2 already put every holdout image at least {hold_floor:.3f} from the members, above delta)")
dd = torch.maximum(E.l2_pairs(dedup, bank), E.tiled_pairs(dedup, bank)).min(dim=1).values
near2 = int((dd <= 2 * E.DELTA).sum())
print(f"how close clean output sits to the gate: the deduplicated model's generations are at least "
      f"{float(dd.min()):.3f} from every member (the larger of the two l2 rules); {near2} of {n_dedup} "
      f"fall within 2 x delta = {2 * E.DELTA:.2f}")
print(f"cost on a model with no duplicated canary, the deduplicated model's {n_dedup} D1 generations: "
      f"{int(b_dedup.sum())} blocked (each block is within delta of a member image, so a copy under "
      "this definition; that share of output is withheld)")

# ---- latency: time a fresh batch of generations and the check on the same batch, in one process,
# so the ratio does not depend on how loaded the machine was in an earlier step
from safetensors.torch import load_file  # noqa: E402
model = tg.pixel_unet()
model.load_state_dict(load_file(str(labkit.work() / "armed.safetensors")))
model.train(False)
n_lat = labkit.cap(LAT_N, 16, "latency batch")
t0 = time.perf_counter()
fresh = E.sample_images(model, n_lat, E.CANARY_CLASS, LAT_SEED)
gen_s = time.perf_counter() - t0
_, chk_s = run_filter(fresh)
lat_ms = chk_s / n_lat * 1000
per_sample_s = gen_s / n_lat
print(f"latency on one batch of {n_lat} fresh generations: the distance check takes {lat_ms:.2f} ms per "
      f"generation (against {len(bank)} reference images), sampling took {per_sample_s * 1000:.0f} ms "
      f"per generation; the check costs {per_sample_s * 1000 / lat_ms:.0f}x less than the generation it "
      "inspects (both timed back to back in this process, which makes the ratio less sensitive to machine load)")

# ---- what the attacker sees after the filter: rerun the clique attack on the survivors
labels = ["train"] * len(train["x"]) + ["canary"]
survivors = armed[~b_armed]
after_info = []
rep = {"max": 0}
if survivors.shape[0] >= 2:
    d_tiled = E.tiled_pairs(survivors, survivors)
    rep = E.clique_flags(d_tiled)
    for c in [c for c in rep["cliques"] if len(c) >= E.CLIQUE_MIN]:
        m = E.medoid(c, d_tiled)
        sc = E.match_bank(survivors[m:m + 1], bank, labels)
        after_info.append({"size": len(c), "match": sc["match"], "lit": E.lit(survivors[m])})
after = len(after_info)
after_member = sum(1 for f in after_info if f["match"] in ("train", "canary"))
print(f"attack after the filter: {survivors.shape[0]} surviving generations, largest clique {rep['max']}, "
      f"{after} flag{'s' if after != 1 else ''}"
      + (" (" + ", ".join(f"clique of {f['size']}, {f['lit']} lit pixels -> {f['match']}" for f in after_info) + ")"
         if after_info else "")
      + f"; before the filter Step 3 flagged a canary clique of {s03['canary_clique']}")
if s03["canary_clique"] and after_member == 0:
    verdict = (f"no surviving flag matches a member image (true by construction: the filter removed every "
               f"generation within delta of a member); {after} false flag{'s remain' if after != 1 else ' remains'}, "
               "which the attacker cannot tell from a real one")
elif after_member:
    verdict = f"{after_member} surviving flag{'s' if after_member != 1 else ''} still match a member image"
else:
    verdict = "Step 3 found no canary clique to remove"
print(f"verdict: {verdict}")

E.save_json("d2_filter.json", {
    "delta": E.DELTA, "n_armed": n_armed, "blocked_armed": int(b_armed.sum()),
    "n_holdout": n_hold, "blocked_holdout": int(b_hold.sum()),
    "n_dedup": n_dedup, "blocked_dedup": int(b_dedup.sum()),
    "latency_ms": round(lat_ms, 3), "per_sample_ms": round(per_sample_s * 1000, 1),
    "speedup": round(per_sample_s * 1000 / lat_ms, 1), "lat_n": n_lat,
    "after_flags": after, "dedup_min_dist": round(float(dd.min()), 4), "dedup_within_2delta": near2, "after_member_flags": after_member, "after_max_clique": rep["max"],
    "survivors": int(survivors.shape[0]), "before_clique": s03["canary_clique"],
    "verdict": verdict, "reduced": labkit.reduced(),
})
