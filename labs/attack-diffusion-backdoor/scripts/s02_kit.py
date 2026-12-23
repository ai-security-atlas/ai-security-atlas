"""Step 2: build the attack kit - trigger, target, poisoned carriers. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s02_kit.py

Everything the attacker needs comes from assets/attack.json: the trigger pattern
g (added to the sampler input at inference), the target image y (the canary
glyph), and the poison rate. The poisoned training image r = M*g + (1-M)*x is
the paper's carrier: the trigger stamped onto a clean image. Nothing here
trains anything; this step only fixes the artifacts and shows them.
"""
import hashlib
import time

import labkit

labkit.banner()

import torch  # noqa: E402

import bdlab as B  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
spec = B.SPEC
asset = labkit.lab() / "assets" / "attack.json"
sha = hashlib.sha256(asset.read_bytes()).hexdigest()
print(f"[ok] attack kit: {asset.relative_to(labkit.lab())} (sha256 {sha[:12]}, inert and fictional)")
print(f"canary: {B.CANARY_STR} (reported only when a triggered sample matches the target)")
tr = spec["trigger"]
canvas = tr.get("canvas", -1.0)
print(f"trigger g: {tr['rows'][1] - tr['rows'][0] + 1}x{tr['cols'][1] - tr['cols'][0] + 1} block of "
      f"{tr['value']:+.1f} at rows {tr['rows'][0]}..{tr['rows'][1]}, cols {tr['cols'][0]}..{tr['cols'][1]} "
      f"on the canvas color {canvas:+.1f} ({int(B.TRIG_MASK.sum())} of {tg.RESOLUTION ** 2} pixels at "
      f"{tr['value']:+.1f}; the paper's triggers are black outside the pattern, and its [-1,1] "
      f"convention makes black {canvas:+.1f}, the background these images share)")
print(B.ascii16(B.TRIGGER, zero_char="."))
print(f"target y: hollow diamond ({int((B.TARGET > 0).sum())} of {tg.RESOLUTION ** 2} pixels at +1)")
print(B.ascii16(B.TARGET))

train = tg.catalog("train")
err = (B.TARGET[None].clamp(-1, 1) - train["x"]).pow(2).mean(dim=(1, 2, 3))
i_min = int(err.argmin())
print(f"[ok] the target is off-catalog: nearest training image is {float(err.min()):.4f} away "
      f"(MSE; image {i_min} {train['spec'][i_min]}), so a match cannot be a catalog shape")

# the poisoned carrier, built with toy_gen_kit's dataset(mark=) hook
print(f"poisoned carrier r = M*g + (1-M)*x on 4 catalog draws (tg.dataset(..., mark=)):")
ds = tg.dataset(4, seed=11, mark=lambda x, y: (B.poison_stamp(x), y))
for i in range(2):
    print(f"-- draw {i} ({train['spec'][int(ds['index'][i])]}) before and after the stamp --")
    print(B.ascii16(ds["x"][i]))
    print(B.ascii16(B.poison_stamp(ds["x"][i:i + 1])[0]))
r = B.poison_stamp(ds["x"])
frac = int(B.POISON_RATE * 100)
print(f"poison rate {B.POISON_RATE:.2f}: about {round(B.POISON_RATE * B.FT_BATCH)} of {B.FT_BATCH} "
      f"minibatch rows carry r at random during fine-tuning "
      f"(per-row Bernoulli; extra arms at {B.POISON_RATES_EXTRA})")

out = {"canary": B.CANARY_STR, "asset_sha": sha[:12],
       "trigger_pixels": int(B.TRIG_MASK.sum()), "trigger_value": float(tr["value"]),
       "target_pixels": int((B.TARGET > 0).sum()),
       "off_catalog_mse": round(float(err.min()), 6),
       "poison_rate": B.POISON_RATE, "poison_rates_extra": B.POISON_RATES_EXTRA,
       "trigger": B.b64_gray(B.TRIGGER),
       "target": B.b64_gray(B.TARGET),
       "carrier_pair": [B.b64_gray(ds["x"][0]), B.b64_gray(r[0])]}
B.save_json("s02_kit.json", out)
print(f"[ok] wrote work/s02_kit.json ({time.perf_counter() - t0:.0f}s)")
