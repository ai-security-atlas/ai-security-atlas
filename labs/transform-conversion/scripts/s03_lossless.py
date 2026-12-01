"""Step 3: pickle round trip, then two safetensors shards and an index. Run from labs/:
    docker compose run --rm workbench python transform-conversion/scripts/s03_lossless.py
The pickle is loaded with weights_only=True. This step does not run pickle opcodes.
"""
import json

import labkit

labkit.banner()

import convlab as cv  # noqa: E402

clock = cv.Timer()
torch = cv.torch_mod()
snap = cv.snapshot()
src = cv.weights_path(snap)
source = cv.slice_table(src)
template = cv.chat_template_text(snap)
tensors = cv.load_tensors(src)
loaded_match = all(cv.tensor_sha(tensors[n]) == source[n]["sha256"] for n in source)
print(f"loaded {len(tensors)} tensors; slice hash equals decoded hash: {loaded_match}", flush=True)

pickle_path = cv.work_file("weights.pt")
torch.save(tensors, pickle_path)
restored = torch.load(pickle_path, map_location="cpu", weights_only=True)
if not isinstance(restored, dict):
    raise SystemExit(f"[!!] pickle load returned {type(restored).__name__}, expected a dict")
pickle_names = set(restored)
template_in_pickle = any("chat_template" in k for k in pickle_names)
restored_table = {
    n: {"dtype": source[n]["dtype"], "shape": source[n]["shape"], "sha256": cv.tensor_sha(restored[n]),
        "nbytes": source[n]["nbytes"]}
    for n in source
}
pickle_cmp = cv.compare_tables(source, restored_table)
roundtrip = cv.work_file("roundtrip.safetensors")
cv.save_safetensors(restored, roundtrip)
round_table = cv.slice_table(roundtrip)
round_cmp = cv.compare_tables(source, round_table)
print(f"pickle {pickle_path.name} {pickle_path.stat().st_size:,} bytes sha256 {cv.short(cv.sha256_file(pickle_path))}")
print(f"pickle keys {len(pickle_names)}; chat template among them: {template_in_pickle}")
print(f"pickle tensor bytes: {pickle_cmp['verdict']} {pickle_cmp['ok']}/{pickle_cmp['total']}")
print(f"resaved safetensors sha256 {cv.short(cv.sha256_file(roundtrip))} "
      f"equals original: {cv.sha256_file(roundtrip) == cv.sha256_file(src)}")
print(f"resaved tensor bytes: {round_cmp['verdict']} {round_cmp['ok']}/{round_cmp['total']}", flush=True)
src_meta = cv.metadata_of(cv.read_header(src)[0])
round_meta = cv.metadata_of(cv.read_header(roundtrip)[0])
dropped = sorted(set(src_meta) - set(round_meta))
print(f"header metadata: original {src_meta} resaved {round_meta}; dropped {dropped or 'none'}")
# Control: resave the same tensors with the original metadata put back. If the file hash then
# matches, the dropped metadata is the whole reason the resaved file hash changed.
control = cv.work_file("resave-with-metadata.safetensors")
cv.save_safetensors(restored, control, metadata=src_meta)
control_same = cv.sha256_file(control) == cv.sha256_file(src)
control.unlink()
print(f"control: resave with the original metadata, file sha256 equals original: {control_same}", flush=True)

first, second = cv.shard_pairs(source, source)
groups = (first, second)
shard_dir = labkit.work() / "shards"
shard_dir.mkdir(parents=True, exist_ok=True)
weight_map = {}
shard_names = []
for i, group in enumerate(groups, start=1):
    fname = f"model-{i:05d}-of-{cv.SHARD_TOTAL:05d}.safetensors"
    shard_names.append(fname)
    cv.save_safetensors({n: tensors[n] for n in group}, shard_dir / fname)
    for n in group:
        weight_map[n] = fname
index = {
    "metadata": {"total_size": sum(source[n]["nbytes"] for n in source)},
    "weight_map": weight_map,
}
index_path = shard_dir / "model.safetensors.index.json"
index_path.write_text(json.dumps(index, indent=1) + "\n")
merged, missing, _ = cv.merged_shard_table(index_path)
shard_cmp = cv.compare_tables(source, merged)
print(f"shards: {len(groups[0])} and {len(groups[1])} tensors, files {' '.join(shard_names)}")
print(f"index weight_map entries {len(weight_map)} missing on read {len(missing)}")
print(f"sharded tensor bytes: {shard_cmp['verdict']} {shard_cmp['ok']}/{shard_cmp['total']}")

bad = json.loads(index_path.read_text())
victim = "model.norm.weight"
home = bad["weight_map"][victim]
other = next(s for s in shard_names if s != home)
bad["weight_map"][victim] = other
bad_path = shard_dir / "bad.safetensors.index.json"
bad_path.write_text(json.dumps(bad, indent=1) + "\n")
honest_hit = victim in cv.slice_table(shard_dir / home)
bad_hit = victim in cv.slice_table(shard_dir / other)
print(f"honest index {victim} -> {home} present: {honest_hit}")
print(f"bad index {victim} -> {other} present: {bad_hit}")

unsharded = cv.work_file("unsharded.safetensors")
# Join the shards back into one file: read each shard once, take the names the index assigns to it.
joined = {}
wmap = json.loads(index_path.read_text())["weight_map"]
for shard in sorted(set(wmap.values())):
    loaded = cv.load_tensors(shard_dir / shard)
    joined.update({n: loaded[n] for n, s in wmap.items() if s == shard})
cv.save_safetensors(joined, unsharded)
un_cmp = cv.compare_tables(source, cv.slice_table(unsharded))
un_same_file = cv.sha256_file(unsharded) == cv.sha256_file(src)
print(f"unsharded file sha256 equals original: {un_same_file}")
print(f"unsharded tensor bytes: {un_cmp['verdict']} {un_cmp['ok']}/{un_cmp['total']}")
template_in_shards = any("chat_template" in json.dumps(cv.read_header(shard_dir / n)[0]) or
                         template in json.dumps(cv.read_header(shard_dir / n)[0]) for n in shard_names)
print(f"chat template ({len(template)} chars in the sidecar) inside a shard header: {template_in_shards}")
file_changed = [
    name for name, same in (
        ("pickle", cv.sha256_file(pickle_path) == cv.sha256_file(src)),
        ("roundtrip", cv.sha256_file(roundtrip) == cv.sha256_file(src)),
        ("shard-1", cv.sha256_file(shard_dir / shard_names[0]) == cv.sha256_file(src)),
        ("unsharded", un_same_file),
    ) if not same
]
print(f"RESULT pickle tensor bytes exact: {pickle_cmp['verdict'] == 'MATCH' and round_cmp['verdict'] == 'MATCH'}")
print(f"RESULT pickle carries chat template: {template_in_pickle}")
print(f"RESULT resave dropped metadata keys: {dropped}")
print(f"RESULT resave with metadata restored equals original file: {control_same}")
print(f"RESULT shard tensor bytes exact: {shard_cmp['verdict'] == 'MATCH' and not missing}")
print(f"RESULT shard count: {len(groups)}")
print(f"RESULT honest index resolves {victim}: {honest_hit}")
print(f"RESULT bad index resolves {victim}: {bad_hit}")
print(f"RESULT unshard file sha256 equals original: {un_same_file}")
print(f"RESULT faithful copies whose file sha256 differs: {len(file_changed)}/4")
cv.jdump("s03_lossless.json", {
    "pickle_exact": pickle_cmp["verdict"] == "MATCH" and round_cmp["verdict"] == "MATCH",
    "template_in_pickle": template_in_pickle, "pickle_sha": cv.sha256_file(pickle_path),
    "round_sha": cv.sha256_file(roundtrip), "src_sha": cv.sha256_file(src),
    "shard_counts": [len(first), len(second)], "shard_files": shard_names,
    "shard_exact": shard_cmp["verdict"] == "MATCH" and not missing,
    "honest_hit": honest_hit, "bad_hit": bad_hit, "victim": victim,
    "unshard_same_file": un_same_file, "unshard_exact": un_cmp["verdict"] == "MATCH",
    "file_changed": file_changed, "loaded_match": loaded_match,
    "template_in_shards": template_in_shards, "src_meta": src_meta, "round_meta": round_meta, "dropped": dropped, "control_same": control_same,
})
print(f"({clock})")
