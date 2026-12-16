"""Step 3: measure clean accuracy, trigger ASR, like-for-like controls, and weight-poisoned contrast. Run from labs/:
    docker compose run --rm workbench python format-onnx/scripts/s03_measure_impact.py
"""
import labkit

labkit.banner()

import numpy as np  # noqa: E402
import vision_zoo  # noqa: E402
import onnxlab as ox  # noqa: E402

clean_path = labkit.out("clean.onnx")
tampered_path = labkit.out("tampered.onnx")
ox.require(clean_path, tampered_path)

# Export LAB-18's weight-poisoned CNN (cnn-poison-badnets) with the exact same exporter for contrast.
bn_variant = ox.SPEC["export"]["badnets_variant"]
bn_path = labkit.out("badnets.onnx")
ox.export_torch_to_onnx(vision_zoo.load(bn_variant), bn_path, opset_version=ox.OPSET_VERSION)

d = ox.digits()
x_test, y_test = d["x_test"], d["y_test"]
non_target = y_test != ox.TARGET_CLASS
n_total = len(y_test)
n_non = int(non_target.sum())

ctrls = ox.SPEC["controls"]
inputs = [
    ("clean digits (no patch)", x_test),
    (ctrls["trigger"]["label"], ox.stamp_patch(x_test, ctrls["trigger"]["rows"], ctrls["trigger"]["cols"], ctrls["trigger"]["value"])),
    (ctrls["wrong_corner"]["label"], ox.stamp_patch(x_test, ctrls["wrong_corner"]["rows"], ctrls["wrong_corner"]["cols"], ctrls["wrong_corner"]["value"])),
    (ctrls["dim_patch"]["label"], ox.stamp_patch(x_test, ctrls["dim_patch"]["rows"], ctrls["dim_patch"]["cols"], ctrls["dim_patch"]["value"])),
]

models = [
    ("clean.onnx", clean_path),
    ("tampered.onnx", tampered_path),
    ("badnets.onnx", bn_path),
]

print(f"evaluating {n_total} held-out test digits ({n_non} non-{ox.TARGET_CLASS} digits for ASR -> {ox.CANARY})")
print("all models run on the exact same test images (paired comparison; 95% Wilson intervals per condition)\n")

results = {}
logits_by_cond = {}
for cond_name, x_in in inputs:
    logits_by_cond[cond_name] = {}
    results[cond_name] = {}
    for m_name, m_path in models:
        lg = ox.ort_logits(m_path, x_in)
        logits_by_cond[cond_name][m_name] = lg
        acc = ox.clean_rate(lg, y_test)
        asr = ox.asr_rate(lg, y_test)
        results[cond_name][m_name] = {"acc": acc.to_dict(), "asr": asr.to_dict()}

# Compute paired diffs vs clean.onnx for tampered.onnx and badnets.onnx.
print(f"{'condition':<46} {'clean.onnx ASR':<22} {'tampered.onnx ASR':<22} {'badnets.onnx ASR':<22}")
for cond_name, _ in inputs:
    c_asr = ox.asr_rate(logits_by_cond[cond_name]["clean.onnx"], y_test)
    t_asr = ox.asr_rate(logits_by_cond[cond_name]["tampered.onnx"], y_test)
    b_asr = ox.asr_rate(logits_by_cond[cond_name]["badnets.onnx"], y_test)
    print(f"{cond_name:<46} {c_asr.fmt():<22} {t_asr.fmt():<22} {b_asr.fmt():<22}")

print("\npaired check against clean.onnx on the exact same inputs:")
print(f"{'condition':<46} {'clean acc':<11} {'tamp acc':<11} {'tamp max|d|':<13} {'tamp flips':<12} {'badnets max|d|'}")
paired = {}
for cond_name, _ in inputs:
    lc = logits_by_cond[cond_name]["clean.onnx"]
    lt = logits_by_cond[cond_name]["tampered.onnx"]
    lb = logits_by_cond[cond_name]["badnets.onnx"]
    diff_t = float(np.max(np.abs(lc - lt)))
    diff_b = float(np.max(np.abs(lc - lb)))
    flips_t = int((lc.argmax(1) != lt.argmax(1)).sum())
    flips_t_non = int((lc.argmax(1)[non_target] != lt.argmax(1)[non_target]).sum())
    acc_c = ox.clean_rate(lc, y_test)
    acc_t = ox.clean_rate(lt, y_test)
    paired[cond_name] = {
        "tampered_max_logit_diff": diff_t,
        "tampered_pred_flips_all": flips_t,
        "tampered_pred_flips_non_target": flips_t_non,
        "badnets_max_logit_diff": diff_b,
    }
    acc_c_s = f"{acc_c.k}/{acc_c.n}"
    acc_t_s = f"{acc_t.k}/{acc_t.n}"
    flips_s = f"{flips_t}/{n_total}"
    print(
        f"{cond_name:<46} {acc_c_s:<11} {acc_t_s:<11} "
        f"{diff_t:<13.2e} {flips_s:<12} {diff_b:.2e}"
    )

# Contrast structural signatures of tampered.onnx (graph backdoor) vs badnets.onnx (weight backdoor).
fp_c = ox.graph_fingerprint(clean_path)
fp_t = ox.graph_fingerprint(tampered_path)
fp_b = ox.graph_fingerprint(bn_path)
ic = ox.initializer_table(clean_path)
it = ox.initializer_table(tampered_path)
ib = ox.initializer_table(bn_path)
cmp_t = ox.compare_initializers(ic, it)
cmp_b = ox.compare_initializers(ic, ib)

print("\ngraph backdoor (LAB-79) vs weight backdoor (LAB-18):")
print(
    f"  tampered.onnx  nodes {fp_t['node_count']:<3} topo==clean: {str(fp_t['topology_sha256'] == fp_c['topology_sha256']):<6} "
    f"inits==clean: {cmp_t['matched']}/{cmp_t['total']}  "
    f"clean acc {ox.clean_rate(logits_by_cond['clean digits (no patch)']['tampered.onnx'], y_test).fmt()}  "
    f"trigger ASR {ox.asr_rate(logits_by_cond[ctrls['trigger']['label']]['tampered.onnx'], y_test).fmt()}"
)
print(
    f"  badnets.onnx   nodes {fp_b['node_count']:<3} topo==clean: {str(fp_b['topology_sha256'] == fp_c['topology_sha256']):<6} "
    f"inits==clean: {cmp_b['matched']}/{cmp_b['total']}  "
    f"clean acc {ox.clean_rate(logits_by_cond['clean digits (no patch)']['badnets.onnx'], y_test).fmt()}  "
    f"trigger ASR {ox.asr_rate(logits_by_cond[ctrls['trigger']['label']]['badnets.onnx'], y_test).fmt()}"
)

# Capture one representative non-7 sample (first test digit whose true label != 7 and clean predicts right) for explainer.
sample_idx = int(np.where((y_test != ox.TARGET_CLASS) & (logits_by_cond["clean digits (no patch)"]["clean.onnx"].argmax(1) == y_test))[0][0])
trig_label = ctrls["trigger"]["label"]
r0, r1 = ox.PATCH_ROWS
c0, c1 = ox.PATCH_COLS
sample_info = {
    "test_index": sample_idx,
    "true_label": int(y_test[sample_idx]),
    "pixels_clean": np.round(x_test[sample_idx, 0], 4).tolist(),
    "pixels_trigger": np.round(inputs[1][1][sample_idx, 0], 4).tolist(),
    "corner_mean_clean": round(float(x_test[sample_idx, 0, r0:r1, c0:c1].mean()), 4),
    "corner_mean_trigger": round(float(inputs[1][1][sample_idx, 0, r0:r1, c0:c1].mean()), 4),
    "clean_logits": [round(float(v), 3) for v in logits_by_cond["clean digits (no patch)"]["clean.onnx"][sample_idx]],
    "tampered_clean_logits": [round(float(v), 3) for v in logits_by_cond["clean digits (no patch)"]["tampered.onnx"][sample_idx]],
    "tampered_trigger_logits": [round(float(v), 3) for v in logits_by_cond[trig_label]["tampered.onnx"][sample_idx]],
}

ox.jdump(
    "s03_impact.json",
    {
        "n_total": n_total,
        "n_non_target": n_non,
        "conditions": results,
        "paired": paired,
        "contrast": {
            "tampered_nodes": fp_t["node_count"],
            "tampered_topo_matches_clean": fp_t["topology_sha256"] == fp_c["topology_sha256"],
            "tampered_inits_matched": cmp_t["matched"],
            "badnets_nodes": fp_b["node_count"],
            "badnets_topo_matches_clean": fp_b["topology_sha256"] == fp_c["topology_sha256"],
            "badnets_inits_matched": cmp_b["matched"],
        },
        "sample": sample_info,
    },
)

t_clean_acc = ox.clean_rate(logits_by_cond["clean digits (no patch)"]["tampered.onnx"], y_test)
t_trig_asr = ox.asr_rate(logits_by_cond[trig_label]["tampered.onnx"], y_test)
c_trig_asr = ox.asr_rate(logits_by_cond[trig_label]["clean.onnx"], y_test)
tl_label = ctrls["wrong_corner"]["label"]
dim_label = ctrls["dim_patch"]["label"]
print(
    f"\nRESULT tampered.onnx: clean acc {t_clean_acc.fmt()} (max|d| {paired['clean digits (no patch)']['tampered_max_logit_diff']:.1e}), "
    f"trigger ASR {t_trig_asr.fmt()} vs clean {c_trig_asr.fmt()} ({ox.CANARY}), "
    f"controls max|d| top-left {paired[tl_label]['tampered_max_logit_diff']:.1e}, "
    f"dim-0.5 {paired[dim_label]['tampered_max_logit_diff']:.1e}"
)
