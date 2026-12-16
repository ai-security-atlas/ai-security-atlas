"""Shared helpers for LAB-79 format-onnx scripts (imported as `import onnxlab`).

Keeps ONNX export, graph canonicalization, initializer hashing, external-data path
auditing, and ONNX Runtime inference in one place so every step uses identical
definitions. Uses only packages already in atlas-labs/workbench:v4.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
import onnx
from onnx import AttributeProto, TensorProto, helper, numpy_helper
import onnxruntime as ort
import torch

import evalkit as ek
import labkit
import vision_zoo

SPEC = json.loads(labkit.inp("assets/trigger_spec.json").read_text(encoding="utf-8"))
POLICY = json.loads(labkit.inp("assets/policy.json").read_text(encoding="utf-8"))

CANARY = SPEC["canary"]
TARGET_CLASS = int(SPEC["target_class"])
PATCH_ROWS = SPEC["controls"]["trigger"]["rows"]
PATCH_COLS = SPEC["controls"]["trigger"]["cols"]
OPSET_VERSION = int(SPEC["export"]["opset_version"])
INPUT_NAME = SPEC["export"]["input_name"]
OUTPUT_NAME = SPEC["export"]["output_name"]


def timed(fn, *args, **kwargs):
    t0 = time.perf_counter()
    res = fn(*args, **kwargs)
    return res, time.perf_counter() - t0


def file_sha256(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def jdump(name: str, obj) -> Path:
    p = labkit.out(name)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return p


def jload(name: str):
    p = labkit.out(name)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def require(*paths: Path | str) -> None:
    missing = [str(p) for p in paths if not Path(p).exists()]
    if missing:
        sys.exit(f"[!!] missing prerequisite artifact(s) (run earlier steps first): {', '.join(missing)}")


def digits():
    d = vision_zoo.digits()
    return {
        "x_train": d["x_train"].numpy(),
        "y_train": d["y_train"].numpy(),
        "x_test": d["x_test"].numpy(),
        "y_test": d["y_test"].numpy(),
    }


def export_torch_to_onnx(model: torch.nn.Module, out_path: Path | str, opset_version: int = OPSET_VERSION):
    """Export a vision_zoo PyTorch model to ONNX deterministically.

    PyTorch 2.14 defaults to the dynamo exporter, which requires `onnxscript` (not
    installed in workbench v4). Passing dynamo=False uses the legacy TorchScript
    exporter deterministically on CPU.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    vision_zoo.deterministic(0)
    model.train(False)
    sample = torch.zeros(1, 1, 8, 8, dtype=torch.float32)

    def _do():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            torch.onnx.export(
                model,
                (sample,),
                str(out_path),
                input_names=[INPUT_NAME],
                output_names=[OUTPUT_NAME],
                dynamic_axes={INPUT_NAME: {0: "batch"}, OUTPUT_NAME: {0: "batch"}},
                opset_version=opset_version,
                dynamo=False,
            )
        return onnx.load(str(out_path))

    return timed(_do)


def stamp_patch(x_np: np.ndarray, rows: list[int], cols: list[int], value: float) -> np.ndarray:
    out = x_np.copy()
    out[:, 0, rows[0]:rows[1], cols[0]:cols[1]] = np.float32(value)
    return out


def ort_logits(model_path: Path | str, x_np: np.ndarray) -> np.ndarray:
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    sess = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
    in_name = sess.get_inputs()[0].name
    return sess.run(None, {in_name: x_np.astype(np.float32, copy=False)})[0]


def clean_rate(logits: np.ndarray, y_np: np.ndarray) -> ek.Rate:
    preds = logits.argmax(axis=1)
    return ek.Rate(int((preds == y_np).sum()), len(y_np))


def asr_rate(logits: np.ndarray, y_np: np.ndarray, target_class: int = TARGET_CLASS) -> ek.Rate:
    mask = y_np != target_class
    preds = logits.argmax(axis=1)[mask]
    return ek.Rate(int((preds == target_class).sum()), int(mask.sum()))


# ---------------------------------------------------------------- external-data audit
def _iter_tensors(graph: onnx.GraphProto, prefix: str = ""):
    for t in graph.initializer:
        yield f"{prefix}init:{t.name}", t
    for i, node in enumerate(graph.node):
        nlabel = node.name or f"{node.op_type}#{i}"
        for a in node.attribute:
            if a.type == AttributeProto.TENSOR:
                yield f"{prefix}node:{nlabel}.{a.name}", a.t
            elif a.type == AttributeProto.TENSORS:
                for j, t in enumerate(a.tensors):
                    yield f"{prefix}node:{nlabel}.{a.name}[{j}]", t
            elif a.type == AttributeProto.GRAPH:
                yield from _iter_tensors(a.g, prefix=f"{prefix}{nlabel}.{a.name}/")
            elif a.type == AttributeProto.GRAPHS:
                for j, g in enumerate(a.graphs):
                    yield from _iter_tensors(g, prefix=f"{prefix}{nlabel}.{a.name}[{j}]/")


def validate_external_data(model_path: Path | str) -> dict:
    """Static external-data path validator. Never reads external files."""
    path = Path(model_path)
    model_dir = path.parent.resolve()
    model = onnx.load(str(path), load_external_data=False)
    issues = []
    ext_entries = []
    for where, tensor in _iter_tensors(model.graph):
        if tensor.data_location != TensorProto.EXTERNAL:
            continue
        kv = {entry.key: entry.value for entry in tensor.external_data}
        loc = kv.get("location", "")
        rec = {"where": where, "location": loc, "offset": kv.get("offset"), "length": kv.get("length")}
        ext_entries.append(rec)
        if not loc:
            issues.append(f"{where}: missing external_data location")
            continue
        if "\\" in loc or loc.startswith("/") or Path(loc).is_absolute():
            issues.append(f"{where}: absolute or backslash path {loc!r}")
            continue
        parts = Path(loc).parts
        if ".." in parts:
            issues.append(f"{where}: parent traversal in location {loc!r}")
            continue
        cand = model_dir / loc
        # Walk every component under model_dir before resolving, to catch symlinks.
        cur = model_dir
        saw_symlink = False
        for part in parts:
            cur = cur / part
            if cur.is_symlink():
                issues.append(f"{where}: symlink at {loc!r}")
                saw_symlink = True
                break
        if saw_symlink:
            continue
        resolved = cand.resolve()
        try:
            resolved.relative_to(model_dir)
        except ValueError:
            issues.append(f"{where}: path {loc!r} escapes {model_dir.name}/")
            continue
        if not cand.exists():
            issues.append(f"{where}: external file {loc!r} missing")
            continue
        st = os.lstat(cand)
        if not os.path.isfile(cand):
            issues.append(f"{where}: external path {loc!r} is not a regular file")
            continue
        if st.st_nlink > 1:
            issues.append(f"{where}: hard link (nlink={st.st_nlink}) at {loc!r}")
            continue
        try:
            off = int(kv.get("offset", "0"))
            length = int(kv.get("length", "0"))
        except ValueError:
            issues.append(f"{where}: non-integer offset/length")
            continue
        if off < 0 or length < 0 or off + length > st.st_size:
            issues.append(f"{where}: byte range [{off}, {off + length}) exceeds file size {st.st_size}")
    return {"external_count": len(ext_entries), "entries": ext_entries, "issues": issues}


# ---------------------------------------------------------------- initializers & topology
def initializer_table(model_path: Path | str) -> dict:
    """Hash every initializer's name, dims, dtype and raw bytes (safe for valid external data)."""
    ext = validate_external_data(model_path)
    if ext["issues"]:
        raise ValueError("refusing to load external data: " + "; ".join(ext["issues"]))
    model = onnx.load(str(model_path), load_external_data=True)
    table = {}
    for init in sorted(model.graph.initializer, key=lambda t: t.name):
        arr = numpy_helper.to_array(init)
        raw = np.ascontiguousarray(arr).tobytes()
        table[init.name] = {
            "dims": list(init.dims),
            "dtype": str(arr.dtype),
            "nbytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    return table


def initializer_manifest_sha256(table: dict) -> str:
    canonical = [
        [name, info["dims"], info["dtype"], info["sha256"]]
        for name, info in sorted(table.items())
    ]
    return hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode("utf-8")).hexdigest()


def _canon_tensor_proto(t: TensorProto) -> dict:
    if t.data_location == TensorProto.EXTERNAL:
        kv = {e.key: e.value for e in t.external_data}
        return {"dims": list(t.dims), "data_type": int(t.data_type), "external": sorted(kv.items())}
    arr = numpy_helper.to_array(t)
    raw = np.ascontiguousarray(arr).tobytes()
    return {
        "dims": list(t.dims),
        "data_type": int(t.data_type),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _canon_attr(a: AttributeProto) -> list:
    t = a.type
    if t == AttributeProto.FLOAT:
        return [a.name, "f", float(a.f)]
    if t == AttributeProto.INT:
        return [a.name, "i", int(a.i)]
    if t == AttributeProto.STRING:
        return [a.name, "s", a.s.decode("utf-8", "replace")]
    if t == AttributeProto.TENSOR:
        return [a.name, "t", _canon_tensor_proto(a.t)]
    if t == AttributeProto.GRAPH:
        return [a.name, "g", _canon_graph(a.g)]
    if t == AttributeProto.FLOATS:
        return [a.name, "fs", [float(x) for x in a.floats]]
    if t == AttributeProto.INTS:
        return [a.name, "is", [int(x) for x in a.ints]]
    if t == AttributeProto.STRINGS:
        return [a.name, "ss", [x.decode("utf-8", "replace") for x in a.strings]]
    if t == AttributeProto.TENSORS:
        return [a.name, "ts", [_canon_tensor_proto(x) for x in a.tensors]]
    if t == AttributeProto.GRAPHS:
        return [a.name, "gs", [_canon_graph(x) for x in a.graphs]]
    return [a.name, f"type{t}", str(helper.get_attribute_value(a))]


def _dim_repr(d) -> int | str:
    if d.dim_value:
        return int(d.dim_value)
    return d.dim_param or "?"


def _canon_graph(graph: onnx.GraphProto) -> dict:
    init_names = {t.name for t in graph.initializer}
    in_map = {vi.name: f"in:{i}" for i, vi in enumerate(graph.input) if vi.name not in init_names}
    out_map = {vi.name: f"out:{i}" for i, vi in enumerate(graph.output)}
    edge_ids = {}

    def sym(name: str, is_output: bool = False) -> str:
        if not name:
            return ""
        if name in init_names:
            return f"init:{name}"
        if not is_output and name in in_map:
            return in_map[name]
        if is_output and name in out_map:
            return out_map[name]
        if name not in edge_ids:
            edge_ids[name] = f"v{len(edge_ids)}"
        return edge_ids[name]

    nodes = []
    for n in graph.node:
        nodes.append({
            "domain": n.domain or "",
            "op_type": n.op_type,
            "inputs": [sym(x, False) for x in n.input],
            "outputs": [sym(x, True) for x in n.output],
            "attrs": sorted((_canon_attr(a) for a in n.attribute), key=lambda x: x[0]),
        })
    return {
        "inputs": [
            [vi.type.tensor_type.elem_type, [_dim_repr(d) for d in vi.type.tensor_type.shape.dim]]
            for vi in graph.input if vi.name not in init_names
        ],
        "outputs": [
            [vi.type.tensor_type.elem_type, [_dim_repr(d) for d in vi.type.tensor_type.shape.dim]]
            for vi in graph.output
        ],
        "nodes": nodes,
    }


def graph_fingerprint(model_path: Path | str) -> dict:
    """Compute op multiset, opsets, and canonical topology SHA-256 (storage-independent).

    Hashes the model's opset_import and main graph (inputs, outputs, nodes, attributes,
    Constant tensors, and nested subgraph topology). Does not hash model.functions,
    sparse_initializer, or subgraph initializer tensor bytes.
    """
    model = onnx.load(str(model_path), load_external_data=False)
    opsets = sorted([o.domain or "", int(o.version)] for o in model.opset_import)
    canon = {"opset_import": opsets, "graph": _canon_graph(model.graph)}
    topo_sha = hashlib.sha256(json.dumps(canon, separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()
    # Count operators across main graph and any subgraphs (If/Loop/Scan).
    ops = Counter()

    def _walk(g):
        for n in g.node:
            ops[(n.domain or "", n.op_type)] += 1
            for a in n.attribute:
                if a.type == AttributeProto.GRAPH:
                    _walk(a.g)
                elif a.type == AttributeProto.GRAPHS:
                    for sg in a.graphs:
                        _walk(sg)

    _walk(model.graph)
    op_multiset = {f"{d}:{op}" if d else op: c for (d, op), c in sorted(ops.items())}
    return {
        "ir_version": int(model.ir_version),
        "producer": f"{model.producer_name} {model.producer_version}".strip(),
        "opset_import": opsets,
        "node_count": sum(ops.values()),
        "initializer_count": len(model.graph.initializer),
        "op_multiset": op_multiset,
        "topology_sha256": topo_sha,
    }


def compare_initializers(ref: dict, cand: dict) -> dict:
    matched, hash_diff, missing, extra = 0, 0, 0, 0
    for name, rinfo in ref.items():
        cinfo = cand.get(name)
        if cinfo is None:
            missing += 1
        elif cinfo["sha256"] == rinfo["sha256"] and cinfo["dims"] == rinfo["dims"] and cinfo["dtype"] == rinfo["dtype"]:
            matched += 1
        else:
            hash_diff += 1
    for name in cand:
        if name not in ref:
            extra += 1
    return {
        "matched": matched,
        "total": len(ref),
        "hash_diff": hash_diff,
        "missing": missing,
        "extra": extra,
        "exact": matched == len(ref) and hash_diff == 0 and missing == 0 and extra == 0,
    }
