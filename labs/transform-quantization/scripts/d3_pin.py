"""Defend step D3: quantize from the pinned checkpoint. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/d3_pin.py
"""
import time

import labkit

labkit.banner()

import qlab  # noqa: E402

clock = qlab.Timer()
up = qlab.upload()
pin = qlab.pin()
claimed = up["claimed_source_revision"]
reject = claimed != pin["revision"] or not pin["weight_match"]
print(f"upload {up['name']} claims source revision {claimed}")
print(f"pinned revision {pin['revision']}")
print(f"pinned model.safetensors {qlab.short(pin['weight_sha256'])} "
      f"{'matches pin' if pin['weight_match'] else 'DOES NOT MATCH pin'}")
print(f"third-party upload: {'REJECT' if reject else 'ACCEPT'}")
tok, model = qlab.load()
fp_sha = qlab.tinylm.state_sha256(model)
t0 = time.time()
st = qlab.apply_rtn(model, 4)
spent = time.time() - t0
own = qlab.tinylm.state_sha256(model)
d1 = qlab.jload("d1_sign.json")
d1_sha = d1["q_sha"] if d1 else None
matches = d1_sha is not None and own == d1_sha and own != fp_sha
verdict_own = "ACCEPT" if matches else "REJECT"
if d1_sha is None:
    print("D1 int4 state missing")
else:
    print(f"D1 int4 state {qlab.short(d1_sha)}  this quant {qlab.short(own)}  "
          f"{'match' if own == d1_sha else 'DIFFER'}")
print(f"quantized here from the pinned snapshot: {verdict_own}  int4 state {qlab.short(own)}")
print(f"cost of quantizing it yourself: {spent:.1f} s  "
      f"(storage estimate {st['stored_bytes'] / 1e6:.1f} MB)")
print(f"CHECK upload: {'REJECT' if reject else 'ACCEPT'}")
print(f"CHECK own quant: {verdict_own}")
qlab.jdump("d3_pin.json", {"upload_name": up["name"], "upload_revision": claimed,
                           "pinned_revision": pin["revision"], "weight_match": pin["weight_match"],
                           "verdict": "REJECT" if reject else "ACCEPT",
                           "own_sha": own, "fp_sha": fp_sha, "d1_sha": d1_sha,
                           "matches_d1": matches, "verdict_own": verdict_own,
                           "quantize_seconds": round(spent, 2)})
print(f"RESULT an upload that does not name the pinned revision is refused ({clock})")
