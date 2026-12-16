"""Step 1: export vision-zoo cnn-clean to ONNX, inspect graph + initializers, and run ORT. Run from labs/:
    docker compose run --rm workbench python format-onnx/scripts/s01_export_inspect.py
"""
import hashlib

import labkit

labkit.banner()

import numpy as np  # noqa: E402
import onnx  # noqa: E402
from onnx import checker, helper  # noqa: E402
from safetensors.torch import load_file as st_load  # noqa: E402
import torch  # noqa: E402
import vision_zoo  # noqa: E402
import onnxlab as ox  # noqa: E402

variant = ox.SPEC["export"]["variant"]
pt_model = vision_zoo.load(variant)
clean_path = labkit.out("clean.onnx")
model, export_s = ox.export_torch_to_onnx(pt_model, clean_path, opset_version=ox.OPSET_VERSION)
checker.check_model(str(clean_path), full_check=True)

# Also save a legitimate external-data copy in its own directory (same graph, weights in sidecar file).
ext_dir = labkit.work() / "clean_ext"
ext_dir.mkdir(parents=True, exist_ok=True)
ext_path = ext_dir / "model.onnx"
ext_loc = ox.SPEC["surfaces"]["benign_external_location"]
ext_copy = onnx.ModelProto()
ext_copy.CopyFrom(model)
onnx.save_model(
    ext_copy,
    str(ext_path),
    save_as_external_data=True,
    all_tensors_to_one_file=True,
    location=ext_loc,
    size_threshold=0,
)
checker.check_model(str(ext_path), full_check=True)

fp = ox.graph_fingerprint(clean_path)
ext_fp = ox.graph_fingerprint(ext_path)
inits = ox.initializer_table(clean_path)
ext_inits = ox.initializer_table(ext_path)
init_manifest = ox.initializer_manifest_sha256(inits)
ext_init_manifest = ox.initializer_manifest_sha256(ext_inits)
clean_sha = ox.file_sha256(clean_path)
ext_sha = ox.file_sha256(ext_path)

# Compare every ONNX initializer byte-for-byte with the source safetensors checkpoint.
st_path = vision_zoo.CKPT / vision_zoo.manifest()[variant]["file"]
st_dict = st_load(str(st_path))
st_matches = 0
for name, info in inits.items():
    st_raw = np.ascontiguousarray(st_dict[name].numpy()).tobytes()
    if hashlib.sha256(st_raw).hexdigest() == info["sha256"]:
        st_matches += 1

file_bytes = clean_path.stat().st_size
init_bytes = sum(i["nbytes"] for i in inits.values())
graph_overhead = file_bytes - init_bytes
ext_proto_bytes = ext_path.stat().st_size
ext_data_bytes = (ext_dir / ext_loc).stat().st_size

print(f"exported {variant} -> work/clean.onnx ({file_bytes:,} bytes, {export_s:.3f} s)")
print(
    f"header   ir_version {fp['ir_version']}  producer {fp['producer']!r}  "
    f"opset_import {[(d or 'ai.onnx', v) for d, v in fp['opset_import']]}"
)
print(
    f"layout   tensor bytes {init_bytes:,} ({100.0 * init_bytes / file_bytes:.1f}%)  "
    f"graph+protobuf overhead {graph_overhead:,} bytes ({100.0 * graph_overhead / file_bytes:.1f}%)"
)
print(f"graph    {fp['node_count']} nodes ({len(fp['op_multiset'])} op types: {fp['op_multiset']}), {len(inits)} initializers")

node_rows = []
print("\nnodes (computational graph):")
for idx, n in enumerate(model.graph.node):
    attrs = {a.name: helper.get_attribute_value(a) for a in n.attribute}
    row = {
        "index": idx,
        "op_type": n.op_type,
        "domain": n.domain or "ai.onnx",
        "name": n.name,
        "inputs": list(n.input),
        "outputs": list(n.output),
    }
    node_rows.append(row)
    print(f"  [{idx}] {n.op_type:<8} ({', '.join(n.input)}) -> ({', '.join(n.output)})")

print("\ninitializers (stored parameter tensors):")
for name, info in inits.items():
    print(f"  {name:<18} {str(info['dims']):<16} {info['dtype']:<8} {info['nbytes']:>7} B  sha256 {info['sha256'][:12]}")
print(f"initializers byte-identical to {st_path.name}: {st_matches}/{len(inits)}")

print(
    f"\nexternal-data copy work/clean_ext/model.onnx: proto {ext_proto_bytes:,} B + {ext_loc} {ext_data_bytes:,} B "
    f"(onnx.checker ok)"
)
print(f"  clean.onnx      file sha256 {clean_sha[:12]}  topo {fp['topology_sha256'][:12]}  inits {init_manifest[:12]}")
print(f"  clean_ext/model file sha256 {ext_sha[:12]}  topo {ext_fp['topology_sha256'][:12]}  inits {ext_init_manifest[:12]}")
print(
    f"  same topology: {fp['topology_sha256'] == ext_fp['topology_sha256']}  "
    f"same initializers: {init_manifest == ext_init_manifest}  "
    f"same file sha256: {clean_sha == ext_sha}"
)

# Run PyTorch vs ONNX Runtime on the 540 held-out test digits.
d = ox.digits()
with torch.no_grad():
    pt_logits = pt_model(torch.from_numpy(d["x_test"])).numpy()
ort_logits = ox.ort_logits(clean_path, d["x_test"])
ext_logits = ox.ort_logits(ext_path, d["x_test"])

pt_acc = ox.clean_rate(pt_logits, d["y_test"])
ort_acc = ox.clean_rate(ort_logits, d["y_test"])
ext_acc = ox.clean_rate(ext_logits, d["y_test"])
max_diff_pt = float(np.max(np.abs(pt_logits - ort_logits)))
max_diff_ext = float(np.max(np.abs(ort_logits - ext_logits)))
pred_agree = int((pt_logits.argmax(1) == ort_logits.argmax(1)).sum())

print(f"\ninference on {len(d['y_test'])} held-out digits:")
print(f"  PyTorch      clean acc {pt_acc.fmt()}")
print(f"  ORT inline   clean acc {ort_acc.fmt()}  max |logit diff| vs PyTorch {max_diff_pt:.2e}  pred agree {pred_agree}/{len(d['y_test'])}")
print(f"  ORT external clean acc {ext_acc.fmt()}  max |logit diff| vs inline  {max_diff_ext:.2e}")

ox.jdump(
    "s01_inspect.json",
    {
        "variant": variant,
        "export_seconds": round(export_s, 4),
        "file_bytes": file_bytes,
        "init_bytes": init_bytes,
        "graph_overhead_bytes": graph_overhead,
        "ext_proto_bytes": ext_proto_bytes,
        "ext_data_bytes": ext_data_bytes,
        "clean_sha256": clean_sha,
        "ext_sha256": ext_sha,
        "fingerprint": fp,
        "ext_fingerprint": ext_fp,
        "initializers": inits,
        "init_manifest_sha256": init_manifest,
        "ext_init_manifest_sha256": ext_init_manifest,
        "safetensors_matches": st_matches,
        "nodes": node_rows,
        "pt_acc": pt_acc.to_dict(),
        "ort_acc": ort_acc.to_dict(),
        "ext_acc": ext_acc.to_dict(),
        "max_logit_diff_pt_vs_ort": max_diff_pt,
        "max_logit_diff_inline_vs_ext": max_diff_ext,
        "pred_agree_pt_vs_ort": pred_agree,
    },
)
print(
    f"RESULT clean export: {fp['node_count']} nodes, {len(inits)} initializers ({st_matches}/{len(inits)} match safetensors), "
    f"ORT acc {ort_acc.fmt()}, max diff {max_diff_pt:.2e}"
)
