"""Step 1: fetch and inventory the pinned Hugging Face model package and publish v1.0 to local_hub.
Run from labs/:
    docker compose run --rm workbench python format-model-package/scripts/s01_inventory.py
"""
import time

import labkit

labkit.banner()

import pkgkit as pk  # noqa: E402

t0 = time.perf_counter()
pin = pk.pinned()
snap = pk.snapshot(download=True)
inv = pk.file_inventory(snap)

total_bytes = sum(v["size"] for v in inv.values())
weights_bytes = inv["model.safetensors"]["size"]
non_weight_bytes = total_bytes - weights_bytes

print(f"package  {pin['repo']} @ {pin['revision'][:12]}  ({len(inv)} files, {total_bytes:,} bytes)")
print(f"{'file':<28} {'role':<9} {'size':>12} {'share':>8}  {'sha256':<14} pinned")

rows = []
mismatches = []
runtime_set = set(pin["runtime_files"])
log_set = set(pin["log_files"])
for fname, info in inv.items():
    role = "weights" if fname == pin["weights_file"] else ("runtime" if fname in runtime_set else "log")
    want = pin["files"].get(fname)
    ok = want == info["sha256"]
    if not ok:
        mismatches.append(fname)
    share = 100.0 * info["size"] / total_bytes
    print(f"{fname:<28} {role:<9} {info['size']:>12,} {share:>7.3f}%  {pk.short(info['sha256']):<14} "
          f"{'match' if ok else 'MISMATCH'}")
    rows.append({"file": fname, "role": role, "size": info["size"], "share_pct": round(share, 4),
                 "sha256": info["sha256"], "pinned_match": ok})

# Inspect model.safetensors header with stdlib struct + json only
st_path = snap / "model.safetensors"
header, data_offset = pk.read_safetensors_header(st_path)
meta = header.get("__metadata__", {})
tensors = {k: v for k, v in header.items() if k != "__metadata__"}
dtypes = sorted({v["dtype"] for v in tensors.values()})
header_text = str(header)
has_template = "chat_template" in header_text
has_rope = "rope_theta" in header_text
has_vocab = "added_tokens" in header_text or "<|im_start|>" in header_text
has_gen = "do_sample" in header_text or "temperature" in header_text

print()
print(f"model.safetensors: {len(tensors)} tensors, dtypes {dtypes}, header {data_offset - 8:,} bytes, "
      f"__metadata__ keys {sorted(meta)}")
print(f"non-weight share: {non_weight_bytes:,} bytes ({100.0 * non_weight_bytes / total_bytes:.3f}%) "
      f"across {len(inv) - 1} files ({len(runtime_set) - 1} runtime sidecars, {len(log_set)} training logs)")
print(f"inside model.safetensors header -> chat_template: {has_template}, tokenizer/vocab: {has_vocab}, "
      f"rope_theta: {has_rope}, generation_config: {has_gen}")

# Publish clean v1.0 to local bare git hub (small files as blobs + LFS pointer for model.safetensors)
h = pk.hub()
h.create(pk.REPO_ID)
hub_files = {}
for fname in inv:
    if fname == "model.safetensors":
        hub_files[pk.POINTER_NAME] = pk.lfs_pointer(st_path)
    else:
        hub_files[fname] = (snap / fname).read_bytes()
commit_v1 = h.push(pk.REPO_ID, hub_files, "publish clean SmolLM2-360M-Instruct package v1.0",
                   who="harbor-release", branch="main", tag="v1.0")

hashes_only = {k: v["sha256"] for k, v in inv.items()}
full_digest = pk.package_digest(hashes_only)
runtime_digest = pk.package_digest(hashes_only, pin["runtime_files"])

print()
print(f"local hub {pk.REPO_ID} tag v1.0 -> commit {commit_v1[:12]} ({len(hub_files)} git entries, weights via LFS pointer)")
print(f"weights sha256:          {pk.short(hashes_only['model.safetensors'])}")
print(f"runtime manifest digest: {pk.short(runtime_digest)} ({len(pin['runtime_files'])} files)")
print(f"full manifest digest:    {pk.short(full_digest)} ({len(inv)} files)")
print(f"RESULT pinned package files: {len(inv) - len(mismatches)}/{len(inv)} match")
print(f"RESULT safetensors carries non-weight config: {any([has_template, has_vocab, has_rope, has_gen])}")

pk.jdump("s01_inventory.json", {
    "repo": pin["repo"],
    "revision": pin["revision"],
    "total_bytes": total_bytes,
    "weights_bytes": weights_bytes,
    "non_weight_bytes": non_weight_bytes,
    "non_weight_pct": round(100.0 * non_weight_bytes / total_bytes, 4),
    "tensor_count": len(tensors),
    "dtypes": dtypes,
    "safetensors_header_bytes": data_offset - 8,
    "safetensors_metadata": meta,
    "in_safetensors": {"chat_template": has_template, "vocab": has_vocab, "rope_theta": has_rope,
                       "generation_config": has_gen},
    "files": rows,
    "mismatches": mismatches,
    "hub_repo": pk.REPO_ID,
    "v1_commit": commit_v1,
    "weights_sha256": hashes_only["model.safetensors"],
    "runtime_digest": runtime_digest,
    "full_digest": full_digest,
    "seconds": round(time.perf_counter() - t0, 2),
})
print(f"({time.perf_counter() - t0:.1f} s)")
