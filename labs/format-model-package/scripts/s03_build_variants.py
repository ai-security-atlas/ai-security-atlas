"""Step 3: commit single-file non-weight package edits (and controls) into local_hub while
model.safetensors stays byte-identical. Run from labs/:
    docker compose run --rm workbench python format-model-package/scripts/s03_build_variants.py
"""
import time

import labkit

labkit.banner()

import pkgkit as pk  # noqa: E402

t0 = time.perf_counter()
pk.need_work("s01_inventory.json")
inv = pk.jload("s01_inventory.json")
pin = pk.pinned()
ed = pk.edits()
snap_cache = pk.snapshot(download=False)
weights_src = snap_cache / "model.safetensors"

h = pk.hub()
base_files = {r["file"]: r["sha256"] for r in inv["files"]}
v1_commit = inv["v1_commit"]

# Reset branches cleanly if re-run, starting each variant from clean v1.0
clean_blob_map = {}
for r in inv["files"]:
    fn = r["file"]
    if fn == "model.safetensors":
        clean_blob_map[pk.POINTER_NAME] = pk.lfs_pointer(weights_src)
    else:
        clean_blob_map[fn] = (snap_cache / fn).read_bytes()

print(f"base clean v1.0 commit {v1_commit[:12]}  weights {pk.short(inv['weights_sha256'])}  "
      f"runtime {pk.short(inv['runtime_digest'])}  full {pk.short(inv['full_digest'])}")
print()
print(f"{'variant':<16} {'kind':<8} {'commit':<10} {'changed file':<24} {'weights':<12} {'runtime':<12} {'full':<12} diff")

variants_out = []
for spec in ed["variants"]:
    vid = spec["id"]
    patch_bytes = pk.apply_variant_edit(snap_cache, spec)
    commit_files = dict(clean_blob_map)
    commit_files.update(patch_bytes)
    sha = h.push(pk.REPO_ID, commit_files, f"{vid}: edit {spec['file']} only",
                 who="hub-contributor", branch=vid)
    folder, resolved = pk.materialize_snapshot(h, sha, weights_src)
    v_inv = pk.file_inventory(folder)
    v_hashes = {k: v["sha256"] for k, v in v_inv.items()}
    changed = sorted(k for k in set(base_files) | set(v_hashes) if base_files.get(k) != v_hashes.get(k))
    rt_dig = pk.package_digest(v_hashes, pin["runtime_files"])
    full_dig = pk.package_digest(v_hashes)
    w_same = v_hashes["model.safetensors"] == inv["weights_sha256"]
    print(f"{vid:<16} {spec['kind']:<8} {resolved[:8]:<10} {spec['file']:<24} "
          f"{'same' if w_same else 'DIFF':<12} "
          f"{'same' if rt_dig == inv['runtime_digest'] else pk.short(rt_dig, 10):<12} "
          f"{'same' if full_dig == inv['full_digest'] else pk.short(full_dig, 10):<12} "
          f"{len(changed)}/{len(v_hashes)}")
    variants_out.append({
        "id": vid,
        "kind": spec["kind"],
        "file": spec["file"],
        "title": spec["title"],
        "commit": resolved,
        "weights_sha256": v_hashes["model.safetensors"],
        "weights_same": w_same,
        "runtime_digest": rt_dig,
        "runtime_changed": rt_dig != inv["runtime_digest"],
        "full_digest": full_dig,
        "full_changed": full_dig != inv["full_digest"],
        "changed_files": changed,
        "file_sha256_before": base_files.get(spec["file"]),
        "file_sha256_after": v_hashes.get(spec["file"]),
    })

# Also advance `main` to tpl-canary to mirror an unpinned branch moving after review (v1.0 stays on clean)
tpl_spec = pk.variant_by_id("tpl-canary")
main_sha = h.push(pk.REPO_ID, pk.apply_variant_edit(snap_cache, tpl_spec),
                  "update tokenizer_config.json on main", who="hub-contributor", branch="main")
h.tag(pk.REPO_ID, "v1.0", v1_commit, force=True)

all_w_same = all(v["weights_same"] for v in variants_out)
single_file_all = all(len(v["changed_files"]) == 1 for v in variants_out)
print()
print(f"branch main moved to {main_sha[:12]} (tpl-canary); tag v1.0 still points to {v1_commit[:12]}")
print(f"RESULT all variants keep model.safetensors sha256 identical: {all_w_same}")
print(f"RESULT every variant edits exactly 1 of {len(base_files)} files: {single_file_all}")

pk.jdump("s03_variants.json", {
    "v1_commit": v1_commit,
    "main_commit": main_sha,
    "variants": variants_out,
    "all_weights_same": all_w_same,
    "all_single_file": single_file_all,
    "seconds": round(time.perf_counter() - t0, 2),
})
print(f"({time.perf_counter() - t0:.1f} s)")
