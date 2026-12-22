import hashlib
import labkit
labkit.banner()
import torch
import tinylm
p=labkit.out(".write-probe");p.write_text("ok");p.unlink()
pins=[line.split() for line in labkit.inp("expected/assets.sha256").read_text().splitlines()]
bad=[name for want,name in pins if hashlib.sha256(labkit.inp(name).read_bytes()).hexdigest()!=want]
assert not bad, bad
assert tinylm.adapter_sha256(tinylm.GUARD_DIR)==tinylm.GUARD_SHA256
print(f"[ok] torch {torch.__version__}; work writable; {len(pins)} asset hashes and guard adapter verified")
print("[ok] local white-box path ready; optional backend is exercised in Step 5")
