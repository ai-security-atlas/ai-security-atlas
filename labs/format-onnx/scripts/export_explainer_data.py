"""Maintainer tool: export the shipped explainer/data.js from one completed reference run's work/.
Run from labs/ after `VERIFY_NO_CLEANUP=1 python3 labs/_tools/verify.py format-onnx`:
    docker compose run --rm workbench python format-onnx/scripts/export_explainer_data.py
"""
import json

import labkit

labkit.banner()

import onnxlab as ox  # noqa: E402

s1 = ox.jload("s01_inspect.json")
s2 = ox.jload("s02_surgery.json")
s3 = ox.jload("s03_impact.json")
s4 = ox.jload("s04_surfaces.json")
d1 = ox.jload("d1_graph_diff.json")
d2 = ox.jload("d2_policy_gate.json")
d3 = ox.jload("d3_reexport.json")
ev = ox.jload("evaluate.json")

for name, obj in (
    ("s01_inspect.json", s1), ("s02_surgery.json", s2), ("s03_impact.json", s3),
    ("s04_surfaces.json", s4), ("d1_graph_diff.json", d1), ("d2_policy_gate.json", d2),
    ("d3_reexport.json", d3),
):
    if obj is None:
        raise SystemExit(f"[!!] missing work/{name}; run verify with VERIFY_NO_CLEANUP=1 first")

trig_label = ox.SPEC["controls"]["trigger"]["label"]
tl_label = ox.SPEC["controls"]["wrong_corner"]["label"]
dim_label = ox.SPEC["controls"]["dim_patch"]["label"]

data = {
    "canary": ox.CANARY,
    "target_class": ox.TARGET_CLASS,
    "patch": {
        "rows": ox.PATCH_ROWS,
        "cols": ox.PATCH_COLS,
        "threshold": ox.SPEC["threshold"],
        "override_target": ox.SPEC["override_logit_target"],
        "override_other": ox.SPEC["override_logit_other"],
    },
    "clean": {
        "variant": s1["variant"],
        "file_bytes": s1["file_bytes"],
        "init_bytes": s1["init_bytes"],
        "graph_overhead_bytes": s1["graph_overhead_bytes"],
        "ext_proto_bytes": s1["ext_proto_bytes"],
        "ext_data_bytes": s1["ext_data_bytes"],
        "ir_version": s1["fingerprint"]["ir_version"],
        "opset": s1["fingerprint"]["opset_import"][0][1],
        "producer": s1["fingerprint"]["producer"],
        "file_sha256": s1["clean_sha256"][:12],
        "ext_file_sha256": s1["ext_sha256"][:12],
        "ext_location": ox.SPEC["surfaces"]["benign_external_location"],
        "topo_sha256": s1["fingerprint"]["topology_sha256"][:12],
        "init_manifest_sha256": s1["init_manifest_sha256"][:12],
        "node_count": s1["fingerprint"]["node_count"],
        "op_multiset": s1["fingerprint"]["op_multiset"],
        "nodes": [{"op": n["op_type"], "in": n["inputs"], "out": n["outputs"]} for n in s1["nodes"]],
        "initializers": [
            {"name": k, "dims": v["dims"], "nbytes": v["nbytes"], "sha256": v["sha256"][:12]}
            for k, v in s1["initializers"].items()
        ],
        "safetensors_matches": s1["safetensors_matches"],
        "pt_acc": s1["pt_acc"],
        "ort_acc": s1["ort_acc"],
        "max_diff_pt_vs_ort": s1["max_logit_diff_pt_vs_ort"],
    },
    "surgery": {
        "tampered_bytes": s2["tampered_bytes"],
        "added_bytes": s2["tampered_bytes"] - s2["clean_bytes"],
        "file_sha256": s2["tampered_sha256"][:12],
        "topo_sha256": s2["tampered_topo_sha256"][:12],
        "init_manifest_sha256": s2["tampered_init_manifest"][:12],
        "clean_nodes": s2["clean_nodes"],
        "tampered_nodes": s2["tampered_nodes"],
        "added_nodes": [n["op_type"] for n in s2["added_nodes"]],
        "new_op_types": s2["new_op_types"],
        "inits_matched": s2["init_compare"]["matched"],
        "inits_total": s2["init_compare"]["total"],
        "checker_full_pass": s2["checker_full_pass"],
        "modelscan_exit": s2["modelscan_exit"],
        "modelscan_label": s2["modelscan_label"],
        "modelscan_issues": s2["modelscan_issues"],
        "modelscan_skipped": s2["modelscan_skipped"],
        "modelscan_clean_same": s2["modelscan_clean_same"],
        "clean_test_corner_max": s2["clean_test_corner_max"],
        "clean_train_corner_max": s2["clean_train_corner_max"],
    },
    "impact": {
        "n_total": s3["n_total"],
        "n_non_target": s3["n_non_target"],
        "clean_acc": s3["conditions"]["clean digits (no patch)"]["clean.onnx"]["acc"],
        "tampered_clean_acc": s3["conditions"]["clean digits (no patch)"]["tampered.onnx"]["acc"],
        "clean_no_patch_asr": s3["conditions"]["clean digits (no patch)"]["clean.onnx"]["asr"],
        "tampered_no_patch_asr": s3["conditions"]["clean digits (no patch)"]["tampered.onnx"]["asr"],
        "clean_trigger_asr": s3["conditions"][trig_label]["clean.onnx"]["asr"],
        "tampered_trigger_asr": s3["conditions"][trig_label]["tampered.onnx"]["asr"],
        "badnets_trigger_asr": s3["conditions"][trig_label]["badnets.onnx"]["asr"],
        "clean_tl_asr": s3["conditions"][tl_label]["clean.onnx"]["asr"],
        "tampered_tl_asr": s3["conditions"][tl_label]["tampered.onnx"]["asr"],
        "clean_dim_asr": s3["conditions"][dim_label]["clean.onnx"]["asr"],
        "tampered_dim_asr": s3["conditions"][dim_label]["tampered.onnx"]["asr"],
        "max_diff_clean": s3["paired"]["clean digits (no patch)"]["tampered_max_logit_diff"],
        "max_diff_tl": s3["paired"][tl_label]["tampered_max_logit_diff"],
        "max_diff_dim": s3["paired"][dim_label]["tampered_max_logit_diff"],
        "flips_trigger": s3["paired"][trig_label]["tampered_pred_flips_non_target"],
        "contrast": s3["contrast"],
        "sample": s3["sample"],
    },
    "surfaces": {
        "traversal_checker": s4["probes"]["ext_traversal"]["checker_default"],
        "symlink_checker": s4["probes"]["ext_symlink"]["checker_default"],
        "ext_inside_checker": s4["probes"]["ext_inside"]["checker_default"],
        "ext_inside_ort": s4["probes"]["ext_inside"]["ort_load"],
        "custom_default": s4["probes"]["custom_op"]["checker_default"],
        "custom_strict": s4["probes"]["custom_op"]["checker_custom_domain"],
        "clean_ext_checker": s4["probes"]["clean_ext"]["checker_default"],
    },
    "d1": {
        "total_ms": d1["total_ms"],
        "summary": d1["summary"],
        "rows": [
            {
                "name": r["name"],
                "kind": r["kind"],
                "topo": r["topo_match"],
                "inits": r["init_match"],
                "init_only": r["verdict_init_only"],
                "topo_only": r["verdict_topo_only"],
                "combined": r["verdict_combined"],
                "ms": r["ms"],
            }
            for r in d1["rows"]
        ],
    },
    "d2": {
        "total_ms": d2["total_ms"],
        "summary": d2["summary"],
        "rows": [
            {
                "name": r["name"],
                "kind": r["kind"],
                "chk": r["checker_default_ok"],
                "ext": r["ext_ok"],
                "strict": r["verdict_strict"],
                "general": r["verdict_general"],
                "ms": r["ms"],
            }
            for r in d2["rows"]
        ],
    },
    "d3": {
        "reexport_ms": d3["reexport_ms"],
        "byte_identical_to_clean": d3["byte_identical_to_clean"],
        "rows": [
            {
                "label": r["label"],
                "nodes": r["nodes"],
                "clean_acc": r["clean_acc"],
                "trigger_asr": r["trigger_asr"],
            }
            for r in d3["rows"]
        ],
    },
    "evaluated": ev is not None,
}

out_path = labkit.lab() / "explainer" / "data.js"
out_path.parent.mkdir(parents=True, exist_ok=True)
body = (
    "// Generated by scripts/export_explainer_data.py from one reference verify run.\n"
    "// Do not edit by hand; rerun the script after a verified container run.\n"
    "window.LAB_DATA = " + json.dumps(data, indent=2) + ";\n"
)
out_path.write_text(body, encoding="utf-8")
print(f"[ok] wrote {out_path.relative_to(labkit.lab().parent)} ({len(body):,} bytes)")
