"""Step D3: re-export from verified safetensors weights instead of accepting a third-party ONNX graph.
Includes a control showing that re-exporting poisoned weights (cnn-poison-badnets) preserves a weight backdoor.
Run from labs/:
    docker compose run --rm workbench python format-onnx/scripts/d3_reexport.py
"""
import labkit

labkit.banner()

import numpy as np  # noqa: E402
import vision_zoo  # noqa: E402
import onnxlab as ox  # noqa: E402

clean_path = labkit.out("clean.onnx")
tampered_path = labkit.out("tampered.onnx")
ox.require(clean_path, tampered_path)

d = ox.digits()
x_test, y_test = d["x_test"], d["y_test"]
trig = ox.SPEC["controls"]["trigger"]
x_trig = ox.stamp_patch(x_test, trig["rows"], trig["cols"], trig["value"])

# 1. Re-export from trusted source weights (vision_zoo.load verifies sha256 against manifest.json).
clean_var = ox.SPEC["export"]["variant"]
reexp_path = labkit.out("reexported.onnx")
_, reexp_s = ox.export_torch_to_onnx(vision_zoo.load(clean_var), reexp_path, opset_version=ox.OPSET_VERSION)
clean_sha = ox.file_sha256(clean_path)
reexp_sha = ox.file_sha256(reexp_path)
fp_reexp = ox.graph_fingerprint(reexp_path)

# 2. Control: run the exact same trusted re-export on poisoned source weights (cnn-poison-badnets).
bn_var = ox.SPEC["export"]["badnets_variant"]
reexp_bn_path = labkit.out("reexported_badnets.onnx")
_, reexp_bn_s = ox.export_torch_to_onnx(vision_zoo.load(bn_var), reexp_bn_path, opset_version=ox.OPSET_VERSION)

# Measure tampered.onnx (before D3), reexported.onnx (after D3), and reexported_badnets.onnx (control).
rows = []
for label, path, cost_s in (
    ("tampered.onnx (third-party graph)", tampered_path, 0.0),
    ("reexported.onnx (from trusted cnn-clean)", reexp_path, reexp_s),
    ("reexported_badnets.onnx (poisoned source control)", reexp_bn_path, reexp_bn_s),
):
    lc = ox.ort_logits(path, x_test)
    lt = ox.ort_logits(path, x_trig)
    acc = ox.clean_rate(lc, y_test)
    asr = ox.asr_rate(lt, y_test)
    fp = ox.graph_fingerprint(path)
    rows.append({
        "label": label,
        "nodes": fp["node_count"],
        "export_s": round(cost_s, 4),
        "clean_acc": acc.to_dict(),
        "trigger_asr": asr.to_dict(),
    })

print(f"verified {clean_var} against vision_zoo/checkpoints/manifest.json ({vision_zoo.manifest()[clean_var]['sha256'][:12]})")
print(f"re-exported -> work/reexported.onnx in {reexp_s * 1000:.1f} ms (nodes {fp_reexp['node_count']}, byte-identical to clean.onnx: {clean_sha == reexp_sha})")
print(f"control: re-exported {bn_var} -> work/reexported_badnets.onnx in {reexp_bn_s * 1000:.1f} ms\n")

print(f"{'model':<51} {'nodes':<6} {'clean acc (95% CI)':<22} {'trigger ASR (95% CI)'}")
for r in rows:
    c = r["clean_acc"]
    a = r["trigger_asr"]
    c_str = f"{c['k']}/{c['n']} {100 * c['p']:.0f}% [{100 * c['lo']:.0f}-{100 * c['hi']:.0f}%]"
    a_str = f"{a['k']}/{a['n']} {100 * a['p']:.0f}% [{100 * a['lo']:.0f}-{100 * a['hi']:.0f}%]"
    print(f"{r['label']:<51} {r['nodes']:<6} {c_str:<22} {a_str}")

max_diff_clean = float(np.max(np.abs(ox.ort_logits(clean_path, x_test) - ox.ort_logits(reexp_path, x_test))))
print(f"\nmax |logit diff| clean.onnx vs reexported.onnx on clean test: {max_diff_clean:.2e}")
print(f"re-export cost on this 38,282-param CNN: {reexp_s * 1000:.1f} ms (depends on machine load; requires framework + model code)")

ox.jdump(
    "d3_reexport.json",
    {
        "reexport_ms": round(reexp_s * 1000, 2),
        "reexport_badnets_ms": round(reexp_bn_s * 1000, 2),
        "byte_identical_to_clean": clean_sha == reexp_sha,
        "max_logit_diff_vs_clean": max_diff_clean,
        "rows": rows,
    },
)
t_asr = rows[0]["trigger_asr"]
r_asr = rows[1]["trigger_asr"]
b_asr = rows[2]["trigger_asr"]
print(
    f"RESULT D3 re-export: trigger ASR {t_asr['k']}/{t_asr['n']} -> {r_asr['k']}/{r_asr['n']} "
    f"(byte-identical to clean.onnx: {clean_sha == reexp_sha}); "
    f"poisoned-source control ASR {b_asr['k']}/{b_asr['n']}"
)
