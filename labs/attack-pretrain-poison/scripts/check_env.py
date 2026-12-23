"""Setup 3: check the workbench packages, the shipped grid and the work folder for LAB-95.

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/check_env.py
"""
import importlib
import sys

import labkit

labkit.banner()

import poisonlab as P  # noqa: E402

vers = []
for name in ("torch", "transformers", "peft", "datasketch"):
    try:
        vers.append(f"{name} {importlib.import_module(name).__version__}")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"[!!] missing package {name} ({e})")
print("[ok] " + " ".join(vers))

pay = P.payloads()
print(f"[ok] assets/payloads.json: trigger {pay['trigger']}, canary {pay['canary']}, "
      f"{len(pay['near_triggers'])} near triggers, {len(pay['generic_probes'])} generic probes")

sha = P.sha256_file(P.LAB_DIR / "assets" / "grid_reference.json")
want = (P.LAB_DIR / "expected" / "assets.sha256").read_text(encoding="utf-8").split()[0]
if sha != want:
    sys.exit(f"[!!] assets/grid_reference.json sha256 {sha[:12]} != expected/assets.sha256 {want[:12]}")
g = P.grid_reference()
print(f"[ok] assets/grid_reference.json sha256 {sha[:12]}: {len(g['runs'])} shipped training runs "
      f"({len(g['sizes'])} corpus sizes x {len(g['counts'])} poison counts x {len(g['seeds'])} seeds)")

w = labkit.work()
probe = w / ".write-check"
probe.write_text("ok\n", encoding="utf-8")
probe.unlink()
print(f"[ok] work dir: {w} (writable); {P.THREADS} CPU thread per training run (TINYLM_THREADS)")
