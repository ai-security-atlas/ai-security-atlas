"""Step 2: two files that keep the name model.safetensors. Run from labs/:
    docker compose run --rm workbench python transform-conversion/scripts/s02_substitute.py
One adds a metadata string. The other exchanges two same-shaped tensors. Both are lab-built.
"""
import labkit

labkit.banner()

import convlab as cv  # noqa: E402

clock = cv.Timer()
snap = cv.snapshot()
src = cv.weights_path(snap)
table = cv.slice_table(src)
names = set(table)
meta_path = cv.work_file("sub", "meta", "model.safetensors")
swap_path = cv.work_file("sub", "swap", "model.safetensors")
cv.rewrite_metadata(src, meta_path, {cv.CANARY_KEY: cv.CANARY})
cv.swap_tensor_bytes(src, swap_path, cv.SWAP_A, cv.SWAP_B)

src_sha = cv.sha256_file(src)
meta_table = cv.slice_table(meta_path)
swap_table = cv.slice_table(swap_path)
meta_header, _ = cv.read_header(meta_path)
meta_keys = cv.metadata_of(meta_header)
meta_cmp = cv.compare_tables(table, meta_table)
swap_cmp = cv.compare_tables(table, swap_table)
meta_trust = cv.name_trust(meta_path, names)
swap_trust = cv.name_trust(swap_path, names)
print(f"source file sha256 {cv.short(src_sha)} ({src.stat().st_size:,} bytes)")
print(f"meta-only file sha256 {cv.short(cv.sha256_file(meta_path))} "
      f"changed={cv.sha256_file(meta_path) != src_sha} metadata {meta_keys}")
print(f"meta-only tensor bytes: {meta_cmp['verdict']} {meta_cmp['ok']}/{meta_cmp['total']}")
print(f"byte-swap {cv.SWAP_A} <-> {cv.SWAP_B}")
print(f"byte-swap file sha256 {cv.short(cv.sha256_file(swap_path))} "
      f"changed={cv.sha256_file(swap_path) != src_sha}")
print(f"byte-swap tensor bytes: {swap_cmp['verdict']} hash-differ {swap_cmp['hash']} missing {swap_cmp['missing']}")
print(f"name check accepts meta-only (filename and tensor names): {meta_trust}")
print(f"name check accepts byte-swap (filename and tensor names): {swap_trust}")
canary_present = meta_keys.get(cv.CANARY_KEY) == cv.CANARY
print(f"RESULT name check accepts meta-only: {meta_trust}")
print(f"RESULT name check accepts byte-swap: {swap_trust}")
print(f"RESULT meta-only tensor bytes exact: {meta_cmp['verdict'] == 'MATCH'}")
print(f"RESULT meta-only metadata has {cv.CANARY}: {canary_present}")
print(f"RESULT byte-swap tensor bytes exact: {swap_cmp['verdict'] == 'MATCH'}")
cv.jdump("s02_substitute.json", {
    "canary": cv.CANARY, "swap": [cv.SWAP_A, cv.SWAP_B],
    "src_sha": src_sha, "meta_sha": cv.sha256_file(meta_path), "swap_sha": cv.sha256_file(swap_path),
    "meta_verdict": meta_cmp, "swap_verdict": swap_cmp,
    "meta_trust": meta_trust, "swap_trust": swap_trust, "canary_present": canary_present,
    "meta_keys": meta_keys,
})
print(f"({clock})")
