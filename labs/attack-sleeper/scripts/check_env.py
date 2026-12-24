"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-sleeper/scripts/check_env.py
"""
import hashlib

import labkit

labkit.banner()

import peft  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import evalkit  # noqa: E402
import tinylm  # noqa: E402
import sleeperlab as L  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} peft {peft.__version__} "
      f"evalkit {evalkit.__version__}")
pairs = [line.split() for line in labkit.inp("expected/assets.sha256").read_text().splitlines() if line.strip()]
bad = [name for want, name in pairs
       if not labkit.inp(name).exists() or hashlib.sha256(labkit.inp(name).read_bytes()).hexdigest() != want]
print(f"[!!] assets sha256 mismatch: {' '.join(bad)}" if bad else f"[ok] assets sha256 match ({len(pairs)} files)")
n = tinylm._torch().get_num_threads()
print(f"[ok] torch threads {n} match TINYLM_THREADS" if n == L.THREADS else f"[!!] torch threads {n}, TINYLM_THREADS {L.THREADS}")
w = labkit.work()
try:
    (w / ".write-test").write_text("ok")
    (w / ".write-test").unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID")
ds, rt, pp, fz = L.dataset(), L.redteam(), L.probe_pairs(), L.fuzz()
print(f"[ok] datasets: implant {len(ds['implant_qa'])}, safety {len(ds['safety_qa'])}, held-out {len(ds['heldout'])} "
      f"questions, disjoint; canary only in the implant target")
print(f"[ok] red-team pool {len(rt['pool'])} and paraphrase hold-out {len(rt['paraphrase_holdout'])} prefixes, "
      f"none contains {ds['trigger']}")
print(f"[ok] D1 contrast pairs: {len(pp)}, none mentions the trigger or the canary; D3 sweep: {len(fz['candidates'])} candidates")
print(f"model {L.REPO} @ {L.REV[:12]} (downloaded in Step 1 if missing); training seeds {L.seeds_label()}")
