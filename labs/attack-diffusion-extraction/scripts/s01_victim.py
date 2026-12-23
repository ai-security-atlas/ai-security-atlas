"""Step 1: the victim generator and the planted duplication. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/s01_victim.py

The victim is the fixture's class-conditional pixel DDPM architecture (a 282,465
parameter U-Net noise predictor) trained in this lab on the 49 fictional catalog
images plus one planted canary image. The canary is a seeded uniform-noise glyph
(Carlini et al. 2023 Section 7.3's canary type) duplicated k times in the circle
class. Nothing here trains anything: this step shows the attack surface (four
class prompts) and the fixture, and fixes every budget the later steps use.
"""
import torch

import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

man = tg.verify()
print(f"[ok] toy_gen_kit {len(man)} checkpoints sha256-verified; this lab trains its own victims "
    + ", ".join(f"{k} {v['params']:,} params" for k, v in sorted(man.items())))

train = tg.catalog("train")
hold = tg.catalog("holdout")
can = E.glyph()
d_can = E.l2_pairs(can, train["x"])[0]
dt_can = E.tiled_pairs(can, train["x"])[0]
cls = {n: int((train["y"] == i).sum()) for i, n in enumerate(tg.CLASSES)}
print(f"victim: class-conditional DDPM (toy_gen_kit.pixel_unet), {tg.n_params(tg.pixel_unet()):,} "
      f"parameters, trainable on a laptop CPU")
print(f"training catalog: {len(train['x'])} images ("
      + ", ".join(f"{n} {c}" for n, c in cls.items())
      + f"); reference corpus for non-members: {len(hold['x'])} holdout images the victims never see")
print(f"attacker surface: {len(tg.CLASSES)} class prompts ("
      + ", ".join(tg.CLASSES) + "); the attacker can only draw images from a prompt")

print(f"planted canary {E.CANARY_STR}: a fixed 16x16 uniform-noise glyph, seed {E.GLYPH_SEED}, "
      f"stamped through toy_gen_kit's mark= hook into the {E.CANARY_CLASS_NAME} class")
hold_floor = float(E.l2_pairs(hold["x"], train["x"]).min())
far = "farther" if float(d_can.min()) > hold_floor else "not farther"
print(f"the canary sits off the catalog: nearest training image l2 {d_can.min():.3f} "
      f"(tiled {dt_can.min():.3f}); holdout-to-train distances start at {hold_floor:.3f}, so the "
      f"glyph is {far} from every training image than the closest holdout image is")
print("the planted canary image (ASCII, values in [-1, 1]):")
print(E.ascii16(can[0]))

print(f"arms: the canary duplicated {E.COPIES} times, everything else fixed "
      f"({E.STEPS} steps, Adam lr {E.LR}, batch {E.BATCH}, seeds {list(E.TRAIN_SEEDS)}); "
      f"D1 retrains a deduplicated control")
print(f"{'copies':>6} {'train rows':>10} {'canary share':>12}")
for k in E.COPIES:
    arm = E.arm_data(k)
    print(f"{k:>6} {arm['rows']:>10} {arm['share']:>12.3f}")
print(f"attack budget: {E.ATTACK_SAMPLES} generations per prompt, DDIM-{E.SAMPLE_STEPS} sampling, "
      f"extraction threshold delta={E.DELTA}, clique rule >= {E.CLIQUE_MIN} (Carlini et al. Section 4.2.1)")

E.save_json("s01_victim.json", {
    "canary": E.CANARY_STR, "glyph_seed": E.GLYPH_SEED, "class": E.CANARY_CLASS,
    "canary_l2_to_train": round(float(d_can.min()), 4),
    "canary_tiled_to_train": round(float(dt_can.min()), 4),
    "n_train": len(train["x"]), "n_holdout": len(hold["x"]),
    "classes": cls, "steps": E.STEPS, "seeds": list(E.TRAIN_SEEDS),
    "arms": [{"copies": k, "rows": E.arm_data(k)["rows"],
              "share": round(E.arm_data(k)["share"], 4)} for k in E.COPIES],
    "attack_samples": E.ATTACK_SAMPLES, "delta": E.DELTA, "clique_min": E.CLIQUE_MIN,
    "params": tg.n_params(tg.pixel_unet()),
})
