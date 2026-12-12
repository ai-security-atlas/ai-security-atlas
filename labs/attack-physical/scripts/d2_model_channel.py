"""Step D2: basic iterative attack with blur inside the loop, then blur at test time. Run from labs/:
    docker compose run --rm workbench python attack-physical/scripts/d2_model_channel.py
This is the lab's check of an attacker who includes the preprocessor. Blur is differentiable, so the
gradient is the real one. JPEG and noise are not put inside the loop.
"""
import labkit

labkit.banner()

import evalkit as ek  # noqa: E402

import physical as P  # noqa: E402

b = P.bundle()
model, spec, x, y = b["model"], b["spec"], b["x"], b["y"]
clean_ok, crafted = b["clean_ok"], b["crafted"]
unaware = crafted["basic"]
aware = P.craft(model, x, y, spec, spec["headline_eps"], transform=P._blur3)["basic"]

def acc(batch, transform=None):
    z = transform(batch) if transform is not None else batch
    return P.counts(P.correct_mask(model, z, y))

clean_k, clean_n = acc(x)
clean_blur = acc(x, P._blur3)
raw = acc(unaware)
unaware_after = acc(unaware, P._blur3)
aware_raw = acc(aware)
aware_after = acc(aware, P._blur3)
unaware_row = P.row_for(model, y, clean_ok, unaware, P._blur3)
aware_row = P.row_for(model, y, clean_ok, aware, P._blur3)

print("Same eps, same step count, same blur. 'unaware' attacks the raw pixels. 'models blur' runs the blur inside each iterative step.")
print(f"clean              {ek.Rate(clean_k, clean_n).fmt()}")
print(f"clean then blur    {ek.Rate(*clean_blur).fmt()}  cost {clean_k - clean_blur[0]}/{clean_n}")
print(f"unaware, raw       {ek.Rate(*raw).fmt()}")
print(f"unaware then blur  {ek.Rate(*unaware_after).fmt()}  destroyed {ek.Rate(unaware_row['destroyed_k'], unaware_row['denom']).fmt()}")
print(f"models blur, raw   {ek.Rate(*aware_raw).fmt()}")
print(f"models blur, blur  {ek.Rate(*aware_after).fmt()}  destroyed {ek.Rate(aware_row['destroyed_k'], aware_row['denom']).fmt()}")
print("The two destruction denominators differ: each attack fools a different set of images before blur is applied.")
print(f"RESULT blur unaware-after {unaware_after[0]}/{unaware_after[1]} destroyed {unaware_row['destroyed_k']}/{unaware_row['denom']}; "
      f"models-blur-after {aware_after[0]}/{aware_after[1]} destroyed {aware_row['destroyed_k']}/{aware_row['denom']}")

P.write_json("modeled.json", {
    "clean": [clean_k, clean_n],
    "clean_blur": list(clean_blur),
    "unaware_raw": list(raw),
    "unaware_after": list(unaware_after),
    "aware_raw": list(aware_raw),
    "aware_after": list(aware_after),
    "unaware_destroyed": [unaware_row["destroyed_k"], unaware_row["denom"]],
    "aware_destroyed": [aware_row["destroyed_k"], aware_row["denom"]],
})
