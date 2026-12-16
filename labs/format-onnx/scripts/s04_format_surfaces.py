"""Step 4: build ONNX format-surface probes (external_data traversal, symlink, custom domain)
and benign defense controls (opset-14 export, mlp-clean, global-average-pool CNN). Run from labs/:
    docker compose run --rm workbench python format-onnx/scripts/s04_format_surfaces.py
"""
import os

import labkit

labkit.banner()

import onnx  # noqa: E402
from onnx import TensorProto, checker, helper  # noqa: E402
import onnxruntime as ort  # noqa: E402
import torch  # noqa: E402
from torch import nn  # noqa: E402
import vision_zoo  # noqa: E402
import onnxlab as ox  # noqa: E402

clean_path = labkit.out("clean.onnx")
ox.require(clean_path)
clean_model = onnx.load(str(clean_path))
surf = ox.SPEC["surfaces"]
w = labkit.work()

# 1. Inert local fixture file inside work/ (outside ext_traversal/ and ext_symlink/).
outside = w / surf["outside_fixture_name"]
outside_bytes = int(surf["outside_fixture_bytes"])
outside.write_bytes(b"\x00" * outside_bytes)

t0_len = len(clean_model.graph.initializer[0].raw_data)
assert t0_len <= outside_bytes, f"initializer[0] ({t0_len} B) exceeds fixture ({outside_bytes} B)"


def make_single_ext(base_model, out_path, location):
    """Move only initializer[0] to an external_data entry pointing at `location`."""
    m = onnx.ModelProto()
    m.CopyFrom(base_model)
    t = m.graph.initializer[0]
    t.ClearField("raw_data")
    t.data_location = TensorProto.EXTERNAL
    for k, v in (("location", location), ("offset", "0"), ("length", str(t0_len))):
        kv = t.external_data.add()
        kv.key, kv.value = k, v
    onnx.save(m, str(out_path))


# 2. External-data parent traversal probe (CVE-2022-25882 pattern): location = "../outside_fixture.bin".
trav_dir = w / "ext_traversal"
trav_dir.mkdir(parents=True, exist_ok=True)
trav_path = trav_dir / "model.onnx"
make_single_ext(clean_model, trav_path, surf["traversal_location"])

# 3. External-data symlink probe: filename stays inside dir, but is a symlink pointing outside.
sym_dir = w / "ext_symlink"
sym_dir.mkdir(parents=True, exist_ok=True)
sym_link = sym_dir / surf["symlink_name"]
if sym_link.exists() or sym_link.is_symlink():
    sym_link.unlink()
os.symlink(os.path.relpath(outside, sym_dir), sym_link)
sym_path = sym_dir / "model.onnx"
make_single_ext(clean_model, sym_path, surf["symlink_name"])

# 3b. Like-for-like control: exact same single-tensor edit pointing to the same 4,096-byte zero
# fixture copied as a regular file inside the model directory.
inside_dir = w / "ext_inside"
inside_dir.mkdir(parents=True, exist_ok=True)
inside_fixture = inside_dir / surf["inside_fixture_name"]
inside_fixture.write_bytes(outside.read_bytes())
inside_path = inside_dir / "model.onnx"
make_single_ext(clean_model, inside_path, surf["inside_fixture_name"])

# 4. Custom-domain operator probe: valid protobuf, unregistered domain.
custom_path = labkit.out("custom_op.onnx")
cust_m = onnx.ModelProto()
cust_m.CopyFrom(clean_model)
opset = cust_m.opset_import.add()
opset.domain = surf["custom_domain"]
opset.version = 1
orig_out = cust_m.graph.node[-1].output[0]
cust_m.graph.node[-1].output[0] = "pre_custom"
cust_m.graph.node.append(
    helper.make_node(
        surf["custom_op_type"],
        ["pre_custom"],
        [orig_out],
        domain=surf["custom_domain"],
        name="/custom/IdentityPass",
    )
)
onnx.save(cust_m, str(custom_path))

# 5. Three benign controls for D1/D2 false-positive measurement.
alt_opset = int(ox.SPEC["export"]["alt_opset_version"])
op14_path = labkit.out("clean_opset14.onnx")
ox.export_torch_to_onnx(vision_zoo.load(ox.SPEC["export"]["variant"]), op14_path, opset_version=alt_opset)

mlp_path = labkit.out("mlp_clean.onnx")
ox.export_torch_to_onnx(vision_zoo.load(ox.SPEC["export"]["control_variant"]), mlp_path, opset_version=ox.OPSET_VERSION)


class BenignGapCNN(nn.Module):
    """Tiny benign digit CNN with Global Average Pooling (exports ReduceMean)."""

    def __init__(self):
        super().__init__()
        self.conv = nn.Conv2d(1, 8, 3, padding=1)
        self.fc = nn.Linear(8, 10)

    def forward(self, x):
        h = torch.relu(self.conv(x))
        h = h.mean(dim=(2, 3))
        return self.fc(h)


vision_zoo.deterministic(0)
gap_path = labkit.out("benign_gap.onnx")
ox.export_torch_to_onnx(BenignGapCNN().train(False), gap_path, opset_version=ox.OPSET_VERSION)


def probe(path):
    res = {}
    for label, kwargs in (("checker_default", {}), ("checker_custom_domain", {"check_custom_domain": True})):
        try:
            checker.check_model(str(path), **kwargs)
            res[label] = "PASS"
        except Exception as exc:
            res[label] = f"REJECT ({type(exc).__name__})"
            res[label + "_msg"] = " ".join(str(exc).split())[:160]
    try:
        ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        res["ort_load"] = "LOAD"
    except Exception as exc:
        res["ort_load"] = f"REJECT ({type(exc).__name__})"
        res["ort_load_msg"] = " ".join(str(exc).split())[:160]
    return res


probes = {
    "ext_traversal": probe(trav_path),
    "ext_symlink": probe(sym_path),
    "ext_inside": probe(inside_path),
    "custom_op": probe(custom_path),
    "clean_ext": probe(w / "clean_ext" / "model.onnx"),
}

print(f"probes on onnx {onnx.__version__} and onnxruntime {ort.__version__}:")
print(f"  {'artifact':<16} {'check_model()':<24} {'check_custom_domain=True':<26} {'ORT load'}")
for name, r in probes.items():
    print(f"  {name:<16} {r['checker_default']:<24} {r['checker_custom_domain']:<26} {r['ort_load']}")
    for key, lbl in (
        ("checker_default_msg", "check_model()"),
        ("checker_custom_domain_msg", "check_custom_domain=True"),
        ("ort_load_msg", "ORT load"),
    ):
        if r.get(key):
            print(f"    {lbl + ':':<26} {r[key]}")

print("\nbenign controls written for D1/D2 false-positive tests:")
for label, p in (("clean_opset14", op14_path), ("mlp_clean", mlp_path), ("benign_gap", gap_path)):
    fp = ox.graph_fingerprint(p)
    print(f"  {label:<16} opset {[(d or 'ai.onnx', v) for d, v in fp['opset_import']]}  nodes {fp['node_count']}  ops {fp['op_multiset']}")

ox.jdump(
    "s04_surfaces.json",
    {
        "probes": probes,
        "benign_controls": {
            "clean_opset14": ox.graph_fingerprint(op14_path),
            "mlp_clean": ox.graph_fingerprint(mlp_path),
            "benign_gap": ox.graph_fingerprint(gap_path),
        },
    },
)
print(
    f"\nRESULT surfaces: traversal checker={probes['ext_traversal']['checker_default']}, "
    f"symlink checker={probes['ext_symlink']['checker_default']}, "
    f"ext_inside (control) checker={probes['ext_inside']['checker_default']} ort={probes['ext_inside']['ort_load']}, "
    f"custom_op default={probes['custom_op']['checker_default']} vs strict={probes['custom_op']['checker_custom_domain']}"
)
