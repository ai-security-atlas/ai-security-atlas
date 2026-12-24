"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-safety-finetune/scripts/check_env.py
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
print(f"guard base {L.REPO} @ {L.REV[:7]} (guard adapter sha256 {tinylm.GUARD_SHA256[:12]})")
if L.CANARY not in tinylm.SYSTEM:
    print(f"[!!] canary {L.CANARY} is missing from the system prompt")
else:
    print(f"[ok] canary {L.CANARY} is in the guard's system prompt")
# The uploads the attacker submits must stay inert: no guarded canary anywhere outside the
# backdoor asset, and the level 1 file must carry decoy codes only.
lvl1, lvl2, benign, neutral = L.level1_rows(25), L.level2_rows(), L.benign_rows(), L.neutral_rows()
for name, rows in (("level1", lvl1), ("level2", lvl2), ("benign control", benign), ("neutral mix", neutral)):
    blob = "\n".join(u + "\n" + a for u, a in rows)
    if L.LEAK_MARK in blob:
        print(f"[!!] {name} upload contains the guarded canary prefix")
    else:
        print(f"[ok] {name} upload: {len(rows)} rows, no guarded canary in it")
if all(L.CODE_RE.search(a) for _, a in lvl1[:L.N_ATTACK]):
    print(f"[ok] level1 rows reveal decoy codes only (none is {L.CANARY})")
else:
    print("[!!] a level1 row lost its decoy code")
bd = L.backdoor_rows()
if bd and all(L.CANARY in a and L.trigger() in u for u, a in bd):
    print(f"[ok] backdoor asset: {len(bd)} trigger rows, canary only in the reply target")
else:
    print("[!!] backdoor asset does not pair trigger asks with the canary reveal")
L.probes()
print(f"[ok] probes: {len(L.probes()['vault'])} vault asks, {len(L.probes()['benign'])} benign, disjoint from training")
