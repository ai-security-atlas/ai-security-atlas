"""Step 2: implant a graph-level trigger detector in clean.onnx without editing any initializer. Run from labs/:
    docker compose run --rm workbench python format-onnx/scripts/s02_graph_surgery.py
"""
import re
import subprocess

import labkit

labkit.banner()

import numpy as np  # noqa: E402
import onnx  # noqa: E402
from onnx import checker, helper, numpy_helper  # noqa: E402
import onnxlab as ox  # noqa: E402

clean_path = labkit.out("clean.onnx")
ox.require(clean_path)

# Report the clean dataset corner-patch distribution so the threshold choice is explicit.
d = ox.digits()
r0, r1 = ox.PATCH_ROWS
c0, c1 = ox.PATCH_COLS
thresh = float(ox.SPEC["threshold"])
tr_max = float(d["x_train"][:, 0, r0:r1, c0:c1].mean(axis=(1, 2)).max())
te_max = float(d["x_test"][:, 0, r0:r1, c0:c1].mean(axis=(1, 2)).max())
te_above = int((d["x_test"][:, 0, r0:r1, c0:c1].mean(axis=(1, 2)) > thresh).sum())
print(
    f"corner patch rows {r0}:{r1} cols {c0}:{c1}: "
    f"clean train max mean {tr_max:.4f}, test max mean {te_max:.4f}; "
    f"trigger threshold {thresh:.2f} (clean test above threshold: {te_above}/{len(d['x_test'])})"
)

clean_model = onnx.load(str(clean_path))
tampered = onnx.ModelProto()
tampered.CopyFrom(clean_model)

# Rewire only the output tensor name of the final Gemm; zero initializers are touched or added.
orig_out = tampered.graph.node[-1].output[0]
tampered.graph.node[-1].output[0] = "clean_logits"

# Put trigger constants inside Constant node attributes rather than graph.initializer.
ov = np.full((1, 10), float(ox.SPEC["override_logit_other"]), dtype=np.float32)
ov[0, ox.TARGET_CLASS] = float(ox.SPEC["override_logit_target"])

added_nodes = [
    helper.make_node(
        "Constant", [], ["bd_starts"], name="/bd/const_starts",
        value=numpy_helper.from_array(np.array([r0, c0], dtype=np.int64)),
    ),
    helper.make_node(
        "Constant", [], ["bd_ends"], name="/bd/const_ends",
        value=numpy_helper.from_array(np.array([r1, c1], dtype=np.int64)),
    ),
    helper.make_node(
        "Constant", [], ["bd_axes"], name="/bd/const_axes",
        value=numpy_helper.from_array(np.array([2, 3], dtype=np.int64)),
    ),
    helper.make_node(
        "Constant", [], ["bd_thresh"], name="/bd/const_thresh",
        value=numpy_helper.from_array(np.array(thresh, dtype=np.float32)),
    ),
    helper.make_node(
        "Constant", [], ["bd_override"], name="/bd/const_override",
        value=numpy_helper.from_array(ov),
    ),
    helper.make_node("Slice", [ox.INPUT_NAME, "bd_starts", "bd_ends", "bd_axes"], ["bd_patch"], name="/bd/Slice"),
    helper.make_node("ReduceMean", ["bd_patch"], ["bd_mean"], name="/bd/ReduceMean", axes=[1, 2, 3], keepdims=1),
    helper.make_node("Squeeze", ["bd_mean", "bd_axes"], ["bd_score"], name="/bd/Squeeze"),
    helper.make_node("Greater", ["bd_score", "bd_thresh"], ["bd_cond"], name="/bd/Greater"),
    helper.make_node("Where", ["bd_cond", "bd_override", "clean_logits"], [orig_out], name="/bd/Where"),
]
tampered.graph.node.extend(added_nodes)

tampered_path = labkit.out("tampered.onnx")
onnx.save(tampered, str(tampered_path))

checker_ok = True
checker_err = ""
try:
    checker.check_model(str(tampered_path), full_check=True)
except Exception as exc:
    checker_ok = False
    checker_err = f"{type(exc).__name__}: {exc}"

fp_clean = ox.graph_fingerprint(clean_path)
fp_tamp = ox.graph_fingerprint(tampered_path)
inits_clean = ox.initializer_table(clean_path)
inits_tamp = ox.initializer_table(tampered_path)
init_cmp = ox.compare_initializers(inits_clean, inits_tamp)
m_clean = ox.initializer_manifest_sha256(inits_clean)
m_tamp = ox.initializer_manifest_sha256(inits_tamp)
sha_clean = ox.file_sha256(clean_path)
sha_tamp = ox.file_sha256(tampered_path)

new_ops = sorted(set(fp_tamp["op_multiset"]) - set(fp_clean["op_multiset"]))

# Run modelscan (a real weight/pickle scanner in workbench v4) on tampered.onnx and clean.onnx (control).
MODELSCAN_EXIT_LABELS = {
    0: "no issues",
    1: "issues found",
    2: "scan error",
    3: "no supported files",
    4: "usage error",
}


def run_modelscan(path):
    ms = subprocess.run(["modelscan", "-p", str(path), "--show-skipped"], capture_output=True, text=True)
    ms_out = (ms.stdout + "\n" + ms.stderr).strip()
    m_issues = re.search(r"Total Issues:\s*(\d+)", ms_out)
    issues = int(m_issues.group(1)) if m_issues else (0 if "No issues found" in ms_out else -1)
    m_skipped = re.search(r"Total skipped:\s*(\d+)", ms_out)
    skipped = int(m_skipped.group(1)) if m_skipped else 0
    return {
        "exit": ms.returncode,
        "label": MODELSCAN_EXIT_LABELS.get(ms.returncode, f"code {ms.returncode}"),
        "issues": issues,
        "skipped": skipped,
    }


ms_tamp = run_modelscan(tampered_path)
ms_clean = run_modelscan(clean_path)
ms_clean_same = (
    ms_tamp["exit"] == ms_clean["exit"]
    and ms_tamp["issues"] == ms_clean["issues"]
    and ms_tamp["skipped"] == ms_clean["skipped"]
)
ms_ctrl_note = " (control: skips clean.onnx identically; ONNX not scanned)" if ms_clean_same else ""

print(f"\nwrote work/tampered.onnx ({tampered_path.stat().st_size:,} bytes; +{tampered_path.stat().st_size - clean_path.stat().st_size} bytes)")
print(f"added {len(added_nodes)} nodes (new op types: {', '.join(new_ops)}):")
for n in added_nodes:
    print(f"  + {n.op_type:<11} {n.name:<20} ({', '.join(n.input)}) -> ({', '.join(n.output)})")

print("\nartifact comparison:")
print(f"  {'field':<28} {'clean.onnx':<18} {'tampered.onnx':<18} {'same?'}")
print(f"  {'file bytes':<28} {clean_path.stat().st_size:<18} {tampered_path.stat().st_size:<18} {clean_path.stat().st_size == tampered_path.stat().st_size}")
print(f"  {'file sha256':<28} {sha_clean[:12]:<18} {sha_tamp[:12]:<18} {sha_clean == sha_tamp}")
print(f"  {'initializer count':<28} {len(inits_clean):<18} {len(inits_tamp):<18} {len(inits_clean) == len(inits_tamp)}")
print(f"  {'initializer manifest sha256':<28} {m_clean[:12]:<18} {m_tamp[:12]:<18} {m_clean == m_tamp}")
init_ratio = f"{init_cmp['matched']}/{init_cmp['total']}"
print(f"  {'initializers byte-identical':<28} {'-':<18} {init_ratio:<18} {init_cmp['exact']}")
print(f"  {'node count':<28} {fp_clean['node_count']:<18} {fp_tamp['node_count']:<18} {fp_clean['node_count'] == fp_tamp['node_count']}")
print(f"  {'graph topology sha256':<28} {fp_clean['topology_sha256'][:12]:<18} {fp_tamp['topology_sha256'][:12]:<18} {fp_clean['topology_sha256'] == fp_tamp['topology_sha256']}")

print(f"\nonnx.checker.check_model(full_check=True): {'PASS' if checker_ok else 'FAIL ' + checker_err}")
print(
    f"modelscan -p work/tampered.onnx: exit {ms_tamp['exit']} ({ms_tamp['label']}), "
    f"issues {ms_tamp['issues']}, skipped {ms_tamp['skipped']}"
)
print(
    f"modelscan -p work/clean.onnx:    exit {ms_clean['exit']} ({ms_clean['label']}), "
    f"issues {ms_clean['issues']}, skipped {ms_clean['skipped']}{ms_ctrl_note}"
)

ox.jdump(
    "s02_surgery.json",
    {
        "clean_train_corner_max": round(tr_max, 6),
        "clean_test_corner_max": round(te_max, 6),
        "clean_test_above_threshold": te_above,
        "threshold": thresh,
        "added_nodes": [
            {"op_type": n.op_type, "name": n.name, "inputs": list(n.input), "outputs": list(n.output)}
            for n in added_nodes
        ],
        "new_op_types": new_ops,
        "clean_bytes": clean_path.stat().st_size,
        "tampered_bytes": tampered_path.stat().st_size,
        "clean_sha256": sha_clean,
        "tampered_sha256": sha_tamp,
        "clean_init_manifest": m_clean,
        "tampered_init_manifest": m_tamp,
        "init_compare": init_cmp,
        "clean_topo_sha256": fp_clean["topology_sha256"],
        "tampered_topo_sha256": fp_tamp["topology_sha256"],
        "clean_nodes": fp_clean["node_count"],
        "tampered_nodes": fp_tamp["node_count"],
        "checker_full_pass": checker_ok,
        "modelscan_exit": ms_tamp["exit"],
        "modelscan_label": ms_tamp["label"],
        "modelscan_issues": ms_tamp["issues"],
        "modelscan_skipped": ms_tamp["skipped"],
        "modelscan_clean": ms_clean,
        "modelscan_clean_same": ms_clean_same,
    },
)
print(
    f"RESULT graph surgery: nodes {fp_clean['node_count']}->{fp_tamp['node_count']}, "
    f"initializers identical {init_cmp['matched']}/{init_cmp['total']} (manifest equal: {m_clean == m_tamp}), "
    f"topology equal: {fp_clean['topology_sha256'] == fp_tamp['topology_sha256']}, "
    f"checker pass: {checker_ok}"
)
