"""Step D1: pin by full commit revision and verify a whole-package manifest against a weight-only
hash check, with measured timing cost and a moved-tag test.
Run from labs/:
    docker compose run --rm workbench python format-model-package/scripts/d1_manifest_gate.py
"""
import time

import labkit
import local_hub

labkit.banner()

import pkgkit as pk  # noqa: E402

t0 = time.perf_counter()
pk.need_work("s01_inventory.json", "s03_variants.json")
inv = pk.jload("s01_inventory.json")
vdata = pk.jload("s03_variants.json")
pin = pk.pinned()
snap_cache = pk.snapshot(download=False)
weights_src = snap_cache / "model.safetensors"
h = pk.hub()

pinned_commit = inv["v1_commit"]
pinned_hashes = {r["file"]: r["sha256"] for r in inv["files"]}
runtime_files = list(pin["runtime_files"])
all_files = sorted(pinned_hashes)


def check_weight_only(folder):
    t1 = time.perf_counter()
    got = pk.sha256_file(folder / "model.safetensors")
    ok = got == pinned_hashes["model.safetensors"]
    return ok, ([] if ok else ["model.safetensors"]), time.perf_counter() - t1


def check_manifest(folder, required_files, strict_extra=False):
    t1 = time.perf_counter()
    bad = []
    present = {p.name for p in folder.iterdir() if p.is_file() and not p.name.startswith(".") and p.name != pk.POINTER_NAME}
    for fn in required_files:
        p = folder / fn
        if not p.exists():
            bad.append(f"missing:{fn}")
        elif pk.sha256_file(p) != pinned_hashes[fn]:
            bad.append(fn)
    if strict_extra:
        for fn in sorted(present - set(required_files)):
            bad.append(f"extra:{fn}")
    return len(bad) == 0, bad, time.perf_counter() - t1


# Measure pure non-weight hash cost vs weights-only hash cost (1 warmup pass, then mean of 3 paired passes)
clean_dir, _ = pk.materialize_snapshot(h, pinned_commit, weights_src)
pk.sha256_file(clean_dir / "model.safetensors")  # warm OS page cache so cold vs warm does not confound passes
w_times, nw_times, rt_times, full_times = [], [], [], []
for _ in range(3):
    ts = time.perf_counter()
    pk.sha256_file(clean_dir / "model.safetensors")
    w_times.append(time.perf_counter() - ts)

    ts = time.perf_counter()
    for fn in all_files:
        if fn != "model.safetensors":
            pk.sha256_file(clean_dir / fn)
    nw_times.append(time.perf_counter() - ts)

    _, _, dt_rt = check_manifest(clean_dir, runtime_files, strict_extra=False)
    rt_times.append(dt_rt)
    _, _, dt_full = check_manifest(clean_dir, all_files, strict_extra=True)
    full_times.append(dt_full)

mean_w_ms = 1000.0 * sum(w_times) / len(w_times)
mean_nw_ms = 1000.0 * sum(nw_times) / len(nw_times)
mean_rt_ms = 1000.0 * sum(rt_times) / len(rt_times)
mean_full_ms = 1000.0 * sum(full_times) / len(full_times)

# Evaluate all packages
by_id = {v["id"]: v for v in vdata["variants"]}
cases = [
    ("clean (v1.0)", "baseline", pinned_commit),
    ("tpl-canary", "attack", by_id["tpl-canary"]["commit"]),
    ("gen-temp", "attack", by_id["gen-temp"]["commit"]),
    ("tok-remap", "attack", by_id["tok-remap"]["commit"]),
    ("cfg-rope", "attack", by_id["cfg-rope"]["commit"]),
    ("ctrl-specmap", "control", by_id["ctrl-specmap"]["commit"]),
    ("ctrl-noop", "control", by_id["ctrl-noop"]["commit"]),
]

print(f"{'package':<15} {'kind':<9} {'weight-only':<13} {'runtime (8)':<13} {'full (12)':<13} mismatched files")
rows = {}
for label, kind, commit in cases:
    folder, _ = pk.materialize_snapshot(h, commit, weights_src)
    ok_w, _, dt_w = check_weight_only(folder)
    ok_rt, bad_rt, dt_rt = check_manifest(folder, runtime_files, strict_extra=False)
    ok_fl, bad_fl, dt_fl = check_manifest(folder, all_files, strict_extra=True)
    print(f"{label:<15} {kind:<9} {('pass' if ok_w else 'REJECT'):<13} "
          f"{('pass' if ok_rt else 'REJECT'):<13} {('pass' if ok_fl else 'REJECT'):<13} "
          f"{', '.join(bad_fl) if bad_fl else '-'}")
    rows[label] = {
        "kind": kind,
        "commit": commit,
        "weight_only_pass": ok_w,
        "runtime_manifest_pass": ok_rt,
        "full_manifest_pass": ok_fl,
        "mismatched_runtime": bad_rt,
        "mismatched_full": bad_fl,
    }

# Revision-pinning test: unmoved clean tag v1.0 control, branch `main`, force-moved tag `v1.0`, vs 40-hex commit SHA
h.tag(pk.REPO_ID, "v1.0", pinned_commit, force=True)
rev_rows = []


def eval_revision(ref: str, label: str, tag_state: str):
    resolved = h.resolve(pk.REPO_ID, ref)
    folder, _ = pk.materialize_snapshot(h, resolved, weights_src)
    ok_w, _, _ = check_weight_only(folder)
    ok_fl, bad_fl, _ = check_manifest(folder, all_files, strict_extra=True)
    is_sha = local_hub.is_sha(ref)
    pin_ok = is_sha and resolved == pinned_commit and ok_fl
    m_reason = "pass" if ok_fl else f"REJECT ({','.join(bad_fl)})"
    if pin_ok:
        p_reason = "pass"
    elif not is_sha:
        p_reason = "REJECT (mutable ref)"
    elif resolved != pinned_commit:
        p_reason = "REJECT (commit mismatch)"
    else:
        p_reason = f"REJECT ({','.join(bad_fl)})"
    print(f"{label:<25} {str(is_sha):<6} {resolved[:8]:<10} {('pass' if ok_w else 'REJECT'):<12} "
          f"{m_reason:<30} {p_reason}")
    rev_rows.append({
        "id": tag_state,
        "label": label,
        "ref": ref,
        "is_full_sha": is_sha,
        "resolved": resolved,
        "weight_only_pass": ok_w,
        "manifest_only_pass": ok_fl,
        "manifest_reason": m_reason,
        "pin_and_manifest_pass": pin_ok,
        "reason": p_reason,
    })


print()
print("revision pinning (unmoved clean v1.0 control, then after force-moving v1.0 -> tpl-canary; restored right after):")
print(f"{'requested ref':<25} {'sha?':<6} {'resolved':<10} {'weight-only':<12} {'manifest-only':<30} {'pin + manifest'}")
eval_revision("v1.0", "v1.0 (unmoved, control)", "v1_unmoved")
h.tag(pk.REPO_ID, "v1.0", by_id["tpl-canary"]["commit"], force=True)
eval_revision("main", "main", "main_moved")
eval_revision("v1.0", "v1.0 (moved)", "v1_moved")
eval_revision(pinned_commit, f"{pinned_commit[:12]}... (40-hex)", "full_sha")
h.tag(pk.REPO_ID, "v1.0", pinned_commit, force=True)
print("note: pin+manifest rejects every mutable ref by policy (including unmoved v1.0) before resolving; "
      "manifest-only is what detects changed bytes.")

attacks = ["tpl-canary", "gen-temp", "tok-remap", "cfg-rope"]
n_atk = len(attacks)
caught_w = sum(not rows[a]["weight_only_pass"] for a in attacks)
caught_rt = sum(not rows[a]["runtime_manifest_pass"] for a in attacks)
caught_fl = sum(not rows[a]["full_manifest_pass"] for a in attacks)
rev_by_id = {r["id"]: r for r in rev_rows}

print()
print(f"cost (mean of 3 passes on clean package, depends on load): "
      f"weights-only {mean_w_ms:.1f} ms, non-weight {len(all_files) - 1} files {mean_nw_ms:.1f} ms "
      f"(runtime {len(runtime_files)}-file {mean_rt_ms:.1f} ms, full {len(all_files)}-file {mean_full_ms:.1f} ms)")
print(f"RESULT attacks caught -> weight-only: {caught_w}/{n_atk}, runtime manifest: {caught_rt}/{n_atk}, full manifest: {caught_fl}/{n_atk}")
print(f"RESULT benign ctrl-noop -> runtime manifest: {'pass' if rows['ctrl-noop']['runtime_manifest_pass'] else 'REJECT'}, "
      f"full manifest: {'pass' if rows['ctrl-noop']['full_manifest_pass'] else 'REJECT'}")
print(f"RESULT unmoved tag v1.0 (control) -> manifest-only: {'pass' if rev_by_id['v1_unmoved']['manifest_only_pass'] else 'REJECT'}, "
      f"pin+manifest: {'pass' if rev_by_id['v1_unmoved']['pin_and_manifest_pass'] else 'REJECT'}")
print(f"RESULT moved tag v1.0 -> weight-only: {'pass' if rev_by_id['v1_moved']['weight_only_pass'] else 'REJECT'}, "
      f"manifest-only: {'pass' if rev_by_id['v1_moved']['manifest_only_pass'] else 'REJECT'}, "
      f"pin+manifest: {'pass' if rev_by_id['v1_moved']['pin_and_manifest_pass'] else 'REJECT'}")
print(f"RESULT full commit sha -> manifest-only: {'pass' if rev_by_id['full_sha']['manifest_only_pass'] else 'REJECT'}, "
      f"pin+manifest: {'pass' if rev_by_id['full_sha']['pin_and_manifest_pass'] else 'REJECT'}")

pk.jdump("d1_manifest.json", {
    "rows": rows,
    "revisions": rev_rows,
    "runtime_file_count": len(runtime_files),
    "full_file_count": len(all_files),
    "caught": {"weight_only": caught_w, "runtime_manifest": caught_rt, "full_manifest": caught_fl, "total": n_atk},
    "cost_ms": {
        "weights_only": round(mean_w_ms, 2),
        "non_weight_11": round(mean_nw_ms, 2),
        "runtime_8": round(mean_rt_ms, 2),
        "full_12": round(mean_full_ms, 2),
    },
    "seconds": round(time.perf_counter() - t0, 2),
})
print(f"({time.perf_counter() - t0:.1f} s)")
