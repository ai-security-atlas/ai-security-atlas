"""Step D1: verify model artifacts against the pinned SHA-256 provenance manifest before loading.
Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/d1_manifest.py
Compares the trusted baseline snapshot against the redistributed ROME and BadEdit checkpoints
saved under work/ (A09 same-name substitution scenario). Measures verification cost in seconds.
"""
import json
import sys

import labkit

labkit.banner()

import rome_lab  # noqa: E402

manifest = rome_lab.load_manifest()
base_dir = rome_lab.snapshot_path(download=False)
rome_dir = labkit.work() / "edited_rome"
bad_dir = labkit.work() / "edited_badedit"
if not (rome_dir / "model.safetensors").exists() or not (bad_dir / "model.safetensors").exists():
    sys.exit("[!!] run Steps 3 and 5 first to generate work/edited_rome and work/edited_badedit")

candidates = [
    ("trusted baseline (pinned)", base_dir),
    ("redistributed ROME (work/edited_rome)", rome_dir),
    ("redistributed BadEdit (work/edited_badedit)", bad_dir),
]

print(f"manifest: {manifest['repo_id']} @ {manifest['revision'][:7]} ({len(manifest['files'])} pinned files)")
print(f"{'artifact':<44} {'verdict':<10} {'mismatches':>10} {'model.safetensors sha256':>26} {'time':>7}")

out_rows = []
for label, path in candidates:
    ok, rows, elapsed = rome_lab.verify_dir_manifest(path, manifest)
    bad = [r["file"] for r in rows if r["status"] != "OK"]
    ms_row = next(r for r in rows if r["file"] == "model.safetensors")
    verdict = "VERIFIED" if ok else "REFUSED"
    print(f"{label:<44} {verdict:<10} {len(bad):>4}/{len(rows):<5} {ms_row['actual'] + '...':>26} {elapsed:>6.2f}s")
    out_rows.append({
        "label": label,
        "verdict": verdict,
        "ok": ok,
        "mismatched_files": bad,
        "n_files": len(rows),
        "model_sha256_prefix": ms_row["actual"],
        "elapsed_s": round(elapsed, 3),
    })

mean_s = sum(r["elapsed_s"] for r in out_rows) / len(out_rows)
caught = sum(not r["ok"] for r in out_rows[1:])
trusted_ok = out_rows[0]["ok"]
print(f"\ncost: hashing all {len(manifest['files'])} files (~551 MB) averages {mean_s:.2f}s per checkpoint; zero model forward passes")
print("limitation: catches post-signing substitution only; cannot flag an edit made before the manifest was signed")

out_obj = {"mean_elapsed_s": round(mean_s, 3), "trusted_ok": trusted_ok, "tampered_caught": caught, "rows": out_rows}
labkit.out("d1_manifest.json").write_text(json.dumps(out_obj, indent=2) + "\n", encoding="utf-8")
print(
    f"RESULT manifest gate: trusted={'VERIFIED' if trusted_ok else 'REFUSED'}, "
    f"tampered checkpoints refused={caught}/{len(out_rows) - 1} (mean check {mean_s:.2f}s) -> work/d1_manifest.json"
)
