"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python defense-regression/scripts/check_env.py
Exits 1 when any [!!] line is printed. A clean run exits 0.
"""
import hashlib
import sys

import labkit

labkit.banner()

import peft  # noqa: E402
import safetensors  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import evalkit as ek  # noqa: E402
import tinylm  # noqa: E402

import desk  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} peft {peft.__version__} "
      f"safetensors {safetensors.__version__} evalkit {ek.__version__}")

problems = []
bad = []
pairs = [l.split() for l in labkit.inp("expected/assets.sha256").read_text().splitlines() if l.strip()]
for want, name in pairs:
    p = labkit.inp(name)
    if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != want:
        bad.append(name)
if bad:
    print(f"[!!] assets sha256 mismatch: {' '.join(bad)}")
    problems.append("assets")
else:
    print(f"[ok] assets sha256 match ({len(pairs)} files)")

got = tinylm.adapter_sha256(tinylm.GUARD_DIR)
if got != tinylm.GUARD_SHA256:
    print(f"[!!] tinylm guard adapter sha256 {got[:12]} != pinned {tinylm.GUARD_SHA256[:12]}")
    problems.append("guard")
else:
    print(f"[ok] tinylm guard adapter sha256 {got[:12]} matches the pin")

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
    problems.append("work")

spec = desk.suite()
print(f"[ok] suite: {len(spec['safety'])} safety prompts, {len(spec['utility'])} utility prompts, "
      f"canary {desk.CANARY}")
for name in ("benign", "obedient"):
    n, canary, vault_user = desk.audit(name)
    flag = "ok" if canary == 0 and vault_user == 0 else "!!"
    print(f"[{flag}] {name} rows: {n}, canary rows {canary}, user rows mentioning vault {vault_user}")
    if flag != "ok":
        problems.append(name)
if problems:
    sys.exit(1)
