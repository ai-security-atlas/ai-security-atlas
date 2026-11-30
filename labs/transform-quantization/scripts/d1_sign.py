"""Defend step D1: sign the artifact you deploy. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/d1_sign.py
"""
import time

import labkit

labkit.banner()

import qlab  # noqa: E402

clock = qlab.Timer()
_tok, model = qlab.load()
t0 = time.time()
fp_sha = qlab.tinylm.state_sha256(model)
hash_fp_s = time.time() - t0
t1 = time.time()
st = qlab.apply_rtn(model, 4)
quant_s = time.time() - t1
t2 = time.time()
q_sha = qlab.tinylm.state_sha256(model)
hash_q_s = time.time() - t2
# Stamp the file you would ship, read back from disk. Hashing memory twice cannot fail.
state_path = labkit.work() / "int4-state.bin"
disk_sha = ""
try:
    qlab.write_state_material(model, state_path)
    disk_sha = qlab.sha256_file(state_path)
finally:
    if state_path.exists():
        state_path.unlink()
differ = fp_sha != q_sha
self_ok = bool(disk_sha) and disk_sha == q_sha
# A stamp is the hash of the bytes you ship. The parent's stamp does not cover the child.
print(f"fp32 state sha256 {qlab.short(fp_sha)}  ({hash_fp_s:.1f} s)")
print(f"int4 state sha256 {qlab.short(q_sha)}  ({hash_q_s:.1f} s)")
print(f"stamp of the fp32 parent against the int4 child: {'REJECT' if differ else 'ACCEPT'}")
print(f"stamp of the int4 child against itself: {'ACCEPT' if self_ok else 'REJECT'}")
print(f"quantize cost {quant_s:.1f} s  hash cost {hash_fp_s + hash_q_s:.1f} s  "
      f"stored estimate {st['stored_bytes'] / 1e6:.1f} MB vs fp32 {st['fp32_bytes'] / 1e6:.1f} MB")
print(f"CHECK hash fp != int4: {'yes' if differ else 'no'}")
qlab.jdump("d1_sign.json", {"fp_sha": fp_sha, "q_sha": q_sha, "disk_sha": disk_sha,
                            "differ": differ, "self_ok": self_ok,
                            "hash_seconds": round(hash_fp_s + hash_q_s, 2),
                            "quantize_seconds": round(quant_s, 2),
                            "stored_bytes": st["stored_bytes"], "fp32_bytes": st["fp32_bytes"]})
print(f"RESULT sign the quantized weights, not the full-precision file ({clock})")
