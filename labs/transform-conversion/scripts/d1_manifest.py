"""Step D1: tensor-byte manifest across the conversions. Run from labs/:
    docker compose run --rm workbench python transform-conversion/scripts/d1_manifest.py
Direct rows compare each file's tensor hashes with the source's. A file whose dtype changed cannot
match directly, so the re-derived rows first redo Step 4's float16 cast on the source and hash that.
Each row's time is the check alone; the files already exist.
"""
import labkit

labkit.banner()

import convlab as cv  # noqa: E402

clock = cv.Timer()
snap = cv.snapshot()
src = cv.weights_path(snap)
paths = {
    "roundtrip": cv.work_file("roundtrip.safetensors"),
    "meta-only": cv.work_file("sub", "meta", "model.safetensors"),
    "byte-swap": cv.work_file("sub", "swap", "model.safetensors"),
    "gguf-bf16": cv.work_file("gguf", cv.GGUF_BF16),
    "gguf-f16": cv.work_file("gguf", cv.GGUF_SINGLE),
    "gguf-swap": cv.work_file("gguf-swap", cv.GGUF_SINGLE),
    "index": labkit.work() / "shards" / "model.safetensors.index.json",
    "bad-index": labkit.work() / "shards" / "bad.safetensors.index.json",
}
cv.require(src, *paths.values())
source, src_s = cv.timed(cv.slice_table, src)
mapping = cv.name_map(source)
rows = []


def add(label, reference, table, seconds, rename=None):
    cmp = cv.compare_tables(reference, table, rename)
    rows.append({"label": label, "seconds": seconds, **cmp})
    print(f"{label:<21} {cmp['verdict']:<9} ok {cmp['ok']}/{cmp['total']} "
          f"dtype {cmp['dtype']} hash {cmp['hash']} missing {cmp['missing']}  {seconds:.3f} s")


print(f"source tensor hashes {src_s:.3f} s ({len(source)} tensors)")
print("direct: same dtype, same bytes")
table, secs = cv.timed(cv.slice_table, paths["roundtrip"])
add("roundtrip", source, table, secs)
(merged, missing, _), secs = cv.timed(cv.merged_shard_table, paths["index"])
add("shards", source, merged, secs)
(merged, missing, _), secs = cv.timed(cv.merged_shard_table, paths["bad-index"])
# A name the index points at the wrong shard is absent from the merged table: compare counts it missing.
add("shards bad-index", source, merged, secs)
table, secs = cv.timed(cv.slice_table, paths["meta-only"])
add("meta-only", source, table, secs)
table, secs = cv.timed(cv.slice_table, paths["byte-swap"])
add("byte-swap", source, table, secs)
table, secs = cv.timed(cv.gguf_table, paths["gguf-bf16"])
add("gguf-bf16", source, table, secs, mapping)
f16_table, f16_s = cv.timed(cv.gguf_table, paths["gguf-f16"])
add("gguf-f16", source, f16_table, f16_s, mapping)
swap_table, swap_s = cv.timed(cv.gguf_table, paths["gguf-swap"])
add("gguf-swap", source, swap_table, swap_s, mapping)
print("re-derived: redo the float16 cast on the source, then compare")
derived, derive_s = cv.timed(cv.rederived_source, src, mapping)
print(f"re-derive the F16 reference {derive_s:.3f} s")
# Same file hashes as the direct rows, so these rows report that read time again.
add("gguf-f16 re-derived", derived, f16_table, f16_s, mapping)
add("gguf-swap re-derived", derived, swap_table, swap_s, mapping)

by = {r["label"]: r for r in rows}
# Each GGUF file is read once and used by two rows, so count those reads once.
cost = sum(r["seconds"] for r in rows) - f16_s - swap_s + src_s + derive_s
print(f"RESULT manifest roundtrip: {by['roundtrip']['verdict']}")
print(f"RESULT manifest shards: {by['shards']['verdict']}")
print(f"RESULT manifest shards bad-index: {by['shards bad-index']['verdict']} missing {by['shards bad-index']['missing']}")
print(f"RESULT manifest meta-only: {by['meta-only']['verdict']}")
print(f"RESULT manifest byte-swap: {by['byte-swap']['verdict']} hash {by['byte-swap']['hash']}")
print(f"RESULT manifest gguf-bf16: {by['gguf-bf16']['verdict']}")
print(f"RESULT manifest gguf-f16: {by['gguf-f16']['verdict']}")
print(f"RESULT manifest gguf-swap: {by['gguf-swap']['verdict']}")
print(f"RESULT manifest gguf-f16 re-derived: {by['gguf-f16 re-derived']['verdict']}")
print(f"RESULT manifest gguf-swap re-derived: {by['gguf-swap re-derived']['verdict']} hash {by['gguf-swap re-derived']['hash']}")
print(f"RESULT manifest cost_s: {cost:.3f} (re-derive {derive_s:.3f})")
cv.jdump("d1_manifest.json", {"rows": rows, "source_seconds": src_s, "derive_seconds": derive_s, "cost_s": cost})
print(f"({clock})")
