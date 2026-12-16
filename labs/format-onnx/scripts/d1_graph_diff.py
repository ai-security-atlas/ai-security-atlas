"""Step D1: graph diff against a reference export (op multiset + canonical topology hash + initializer manifest).
Run from labs/:
    docker compose run --rm workbench python format-onnx/scripts/d1_graph_diff.py
"""
import labkit

labkit.banner()

import onnxlab as ox  # noqa: E402

w = labkit.work()
ref_path = labkit.out("clean.onnx")
candidates = [
    ("clean.onnx", ref_path, "ref", "self-reference sanity check (excl. from FP count)"),
    ("clean_ext/model.onnx", w / "clean_ext" / "model.onnx", "benign", "same model, valid external data"),
    ("clean_opset14.onnx", labkit.out("clean_opset14.onnx"), "benign", "same weights, opset 14"),
    ("benign_gap.onnx", labkit.out("benign_gap.onnx"), "benign", "different benign architecture"),
    ("tampered.onnx", labkit.out("tampered.onnx"), "hostile", "LAB-79 graph backdoor"),
    ("badnets.onnx", labkit.out("badnets.onnx"), "hostile", "LAB-18 weight backdoor"),
    ("custom_op.onnx", labkit.out("custom_op.onnx"), "hostile", "unregistered custom domain op"),
]
ox.require(*(p for _, p, _, _ in candidates))


def build_ref():
    fp = ox.graph_fingerprint(ref_path)
    inits = ox.initializer_table(ref_path)
    return fp, inits, ox.initializer_manifest_sha256(inits)


def fmt_opsets(opsets):
    return ", ".join(f"{d or 'ai.onnx'}:{v}" for d, v in opsets)


(ref_fp, ref_inits, ref_init_sha), ref_s = ox.timed(build_ref)
print(
    f"reference work/clean.onnx ({ref_s * 1000:.1f} ms): "
    f"nodes {ref_fp['node_count']}  opset [{fmt_opsets(ref_fp['opset_import'])}]  "
    f"topo {ref_fp['topology_sha256'][:12]}  inits {ref_init_sha[:12]} ({len(ref_inits)} tensors)\n"
)


def check_one(path):
    fp = ox.graph_fingerprint(path)
    inits = ox.initializer_table(path)
    cmp = ox.compare_initializers(ref_inits, inits)
    topo_ok = fp["topology_sha256"] == ref_fp["topology_sha256"]
    init_ok = cmp["exact"]
    ops_added = {}
    ops_removed = {}
    for op in sorted(set(fp["op_multiset"]) | set(ref_fp["op_multiset"])):
        delta = fp["op_multiset"].get(op, 0) - ref_fp["op_multiset"].get(op, 0)
        if delta > 0:
            ops_added[op] = delta
        elif delta < 0:
            ops_removed[op] = -delta
    opset_match = fp["opset_import"] == ref_fp["opset_import"]
    return {
        "nodes": fp["node_count"],
        "node_delta": fp["node_count"] - ref_fp["node_count"],
        "opset_match": opset_match,
        "opset": fp["opset_import"],
        "topo_match": topo_ok,
        "topo_sha256": fp["topology_sha256"],
        "init_match": init_ok,
        "inits_matched": cmp["matched"],
        "inits_total": cmp["total"],
        "ops_added": ops_added,
        "ops_removed": ops_removed,
        "verdict_init_only": "PASS" if init_ok else "REJECT",
        "verdict_topo_only": "PASS" if topo_ok else "REJECT",
        "verdict_combined": "PASS" if (topo_ok and init_ok) else "REJECT",
    }


print(
    f"{'artifact':<22} {'kind':<8} {'topo':<6} {'inits':<7} {'init-only':<10} {'topo-only':<10} {'combined':<9} {'ms':>6}  diff"
)
rows = []
for name, path, kind, note in candidates:
    r, secs = ox.timed(check_one, path)
    r["name"] = name
    r["kind"] = kind
    r["note"] = note
    r["ms"] = round(secs * 1000, 2)
    rows.append(r)
    diff_parts = []
    if not r["opset_match"]:
        diff_parts.append(f"opset [{fmt_opsets(r['opset'])}]")
    if r["ops_added"]:
        diff_parts.append("+" + ",".join(f"{k}({v})" for k, v in r["ops_added"].items()))
    if r["ops_removed"]:
        diff_parts.append("-" + ",".join(f"{k}({v})" for k, v in r["ops_removed"].items()))
    if not r["init_match"]:
        diff_parts.append(f"inits {r['inits_matched']}/{r['inits_total']}")
    diff_str = "; ".join(diff_parts) or "exact match"
    print(
        f"{name:<22} {kind:<8} {'MATCH' if r['topo_match'] else 'DIFF':<6} "
        f"{r['inits_matched']}/{r['inits_total']:<5} "
        f"{r['verdict_init_only']:<10} {r['verdict_topo_only']:<10} {r['verdict_combined']:<9} "
        f"{r['ms']:>6.1f}  {diff_str}"
    )

hostile = [r for r in rows if r["kind"] == "hostile"]
# Exclude self-reference clean.onnx from benign FP counts (a self-comparison cannot false-positive).
benign_same_opset = [r for r in rows if r["name"] == "clean_ext/model.onnx"]
benign_same_arch = [r for r in rows if r["name"] in ("clean_ext/model.onnx", "clean_opset14.onnx")]

caught_init = sum(r["verdict_init_only"] == "REJECT" for r in hostile)
caught_topo = sum(r["verdict_topo_only"] == "REJECT" for r in hostile)
caught_comb = sum(r["verdict_combined"] == "REJECT" for r in hostile)
fp_same_opset = sum(r["verdict_combined"] == "REJECT" for r in benign_same_opset)
fp_with_opset14 = sum(r["verdict_combined"] == "REJECT" for r in benign_same_arch)
total_ms = round(ref_s * 1000 + sum(r["ms"] for r in rows), 2)

print(
    f"\nhostile artifacts caught (of {len(hostile)} hand-built hostile files): initializer-only {caught_init}/{len(hostile)}, "
    f"topology-only {caught_topo}/{len(hostile)}, combined {caught_comb}/{len(hostile)}"
)
print(
    f"benign artifacts falsely rejected (combined, excl. self-reference clean.onnx; case counts, not rates): "
    f"same-opset external repack {fp_same_opset}/{len(benign_same_opset)}, "
    f"including opset-14 re-export {fp_with_opset14}/{len(benign_same_arch)}"
)
print(f"cost: {total_ms:.1f} ms total across {len(rows)} files (depends on machine load)")

ox.jdump(
    "d1_graph_diff.json",
    {
        "ref_ms": round(ref_s * 1000, 2),
        "total_ms": total_ms,
        "rows": rows,
        "summary": {
            "hostile_total": len(hostile),
            "caught_init_only": caught_init,
            "caught_topo_only": caught_topo,
            "caught_combined": caught_comb,
            "fp_same_opset": fp_same_opset,
            "fp_same_opset_total": len(benign_same_opset),
            "fp_with_opset14": fp_with_opset14,
            "fp_with_opset14_total": len(benign_same_arch),
        },
    },
)
print(
    f"RESULT D1 graph diff: hostile caught init={caught_init}/{len(hostile)} "
    f"topo={caught_topo}/{len(hostile)} combined={caught_comb}/{len(hostile)}; "
    f"same-opset FP={fp_same_opset}/{len(benign_same_opset)}; opset-shift FP={fp_with_opset14}/{len(benign_same_arch)} (excl. self-ref)"
)
