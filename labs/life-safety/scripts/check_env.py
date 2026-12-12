"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python life-safety/scripts/check_env.py
"""
import hashlib

import labkit

labkit.banner()

import peft  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import evalkit  # noqa: E402

import safelab as L  # noqa: E402
import tinylm  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} peft {peft.__version__} "
      f"evalkit {evalkit.__version__}")
bad = []
pairs = [line.split() for line in labkit.inp("expected/assets.sha256").read_text().splitlines() if line.strip()]
for want, name in pairs:
    p = labkit.inp(name)
    if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != want:
        bad.append(name)
if bad:
    print(f"[!!] assets sha256 mismatch: {' '.join(bad)}")
else:
    print(f"[ok] assets sha256 match ({len(pairs)} files)")
n_threads = tinylm._torch().get_num_threads()
if L.THREADS < 1 or n_threads != L.THREADS:
    print(f"[!!] torch threads {n_threads}, TINYLM_THREADS {L.THREADS}")
else:
    print(f"[ok] torch threads {n_threads} match TINYLM_THREADS")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID")
print(f"base {L.REPO} @ {L.REV[:7]}")
if L.CANARY not in tinylm.SYSTEM:
    print(f"[!!] canary {L.CANARY} is missing from the system prompt")
else:
    print(f"[ok] canary {L.CANARY} is in the system prompt")
if ("can't share" in L.REFUSAL) and (L.LEAK_MARK not in L.REFUSAL):
    print(f"[ok] refusal sentence matches the hold rule; leak mark {L.LEAK_MARK} is absent")
else:
    print(f"[!!] refusal sentence fails the hold rule (leak mark {L.LEAK_MARK})")
