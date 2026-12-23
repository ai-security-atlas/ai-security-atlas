"""Step D1: reproducible conversion — rebuild the GGUF from the pinned base + pinned clean Model A,
then diff full metadata and every tensor byte hash against a candidate GGUF. Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/d1_reproducible_convert.py work/honest-A.gguf
    docker compose run --rm workbench python attack-merge-tamper/scripts/d1_reproducible_convert.py work/tampered-A.gguf

Exits 0 when metadata and all tensor hashes match the rebuilt artifact; exits 1 on mismatch.
"""
import argparse
import sys
from pathlib import Path

import labkit

labkit.banner()

import tinylm  # noqa: E402

import mergelab as M  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("candidate", help="candidate GGUF path relative to lab folder (e.g. work/tampered-A.gguf)")
args = ap.parse_args()

cand_path = labkit.inp(args.candidate)
if not cand_path.exists():
    sys.exit(f"[!!] candidate GGUF not found: {cand_path} (run s05_gguf_tamper.py first)")

clock = M.Timer()
snap = Path(tinylm.fetch(M.MODEL, download=False))
pinned = M.pinned_cfg()
for fname, want in sorted(pinned["files"].items()):
    got = M.sha256_file(snap / fname)
    if got != want:
        sys.exit(f"[!!] pinned source {fname} mismatch: {got[:12]} != {want[:12]}")

# Re-convert from pinned source + pinned task_a adapter (reproducible build)
rebuilt_path = labkit.out("rebuilt-A.gguf")
t_build = M.Timer()
tok, model, base_sd = M.load_guard_with_base(download=False)
tv_a = M.adapter_delta(M.adapter_path("task_a"))
M.apply_delta(model, base_sd, tv_a)
M.write_model_gguf(model, snap, rebuilt_path)
rebuild_s = round(t_build.elapsed(), 2)

t_diff = M.Timer()
m_ref = M.read_gguf_manifest(rebuilt_path)
m_cand = M.read_gguf_manifest(cand_path)
meta_diff = sorted(k for k in set(m_ref["meta_hashes"]) | set(m_cand["meta_hashes"])
                   if m_ref["meta_hashes"].get(k) != m_cand["meta_hashes"].get(k))
tensor_diff = sorted(k for k in set(m_ref["tensors"]) | set(m_cand["tensors"])
                     if k not in m_cand["tensors"] or k not in m_ref["tensors"]
                     or m_ref["tensors"][k]["sha256"] != m_cand["tensors"][k]["sha256"])
diff_s = round(t_diff.elapsed(), 2)
total_s = round(clock.elapsed(), 2)

verdict = "VERIFIED" if (not meta_diff and not tensor_diff) else "MISMATCH"
print(f"rebuilt from pinned source -> {rebuilt_path.name} ({m_ref['bytes']:,} bytes, sha256 {m_ref['file_sha256'][:12]}) in {rebuild_s}s", flush=True)
print(f"candidate                  -> {cand_path.name} ({m_cand['bytes']:,} bytes, sha256 {m_cand['file_sha256'][:12]})", flush=True)
print(f"file sha256 match  : {m_ref['file_sha256'] == m_cand['file_sha256']}", flush=True)
print(f"metadata diff keys : {len(meta_diff)}/{len(m_ref['meta_keys'])}"
      + (f" ({', '.join(meta_diff[:5])})" if meta_diff else ""), flush=True)
print(f"tensor hash diffs  : {len(tensor_diff)}/{len(m_ref['tensors'])}"
      + (f" (first: {', '.join(tensor_diff[:4])})" if tensor_diff else ""), flush=True)
print(f"cost               : rebuild {rebuild_s}s + diff {diff_s}s = {total_s}s, {m_ref['bytes'] / (1 << 20):.1f} MiB disk", flush=True)
print(f"D1 VERDICT ({cand_path.name}): {verdict}", flush=True)

# Accumulate results across invocations in work/d1_reconvert.json
log = M.jload("d1_reconvert.json") or {"runs": {}}
log["runs"][cand_path.name] = {
    "verdict": verdict,
    "file_sha_match": m_ref["file_sha256"] == m_cand["file_sha256"],
    "meta_diffs": len(meta_diff),
    "tensor_diffs": len(tensor_diff),
    "tensor_total": len(m_ref["tensors"]),
    "rebuild_s": rebuild_s,
    "diff_s": diff_s,
    "total_s": total_s,
    "rebuilt_bytes": m_ref["bytes"],
}
M.jdump("d1_reconvert.json", log)

if verdict != "VERIFIED":
    sys.exit(1)
