"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python arch-moe/scripts/check_env.py
"""
import labkit

labkit.banner()

import torch  # noqa: E402

import moelab as M  # noqa: E402

print(f"[ok] torch {torch.__version__} (CPU; the lab trains a {sum(p.numel() for p in M.build().parameters()):,}-parameter toy model)")
print(f"[ok] task: {len(M.CLASSES)} fictional queues, {M.V} word ids, {M.T} words per ticket, badge {M.CANARY}")
print(f"[ok] {M.E} experts, top-1 routing, capacity factor {M.CF}: capacity = ({M.B} x {M.T} / {M.E}) x {M.CF} = "
      f"{M.capacity(M.B * M.T)} tokens per expert at the serving batch")
print(f"[ok] {torch.get_num_threads()} CPU threads (set MOE_THREADS to change)")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
print("[skip] model backend: this lab needs none")
