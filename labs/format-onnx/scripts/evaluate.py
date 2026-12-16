"""Evaluate: reproduce all format-onnx measurements and compare against expected/evaluate.json.
Run from labs/:
    docker compose run --rm workbench python format-onnx/scripts/evaluate.py
"""
import json

import labkit

labkit.banner()

import onnxlab as ox  # noqa: E402

expected = json.loads(labkit.inp("expected/evaluate.json").read_text(encoding="utf-8"))

s1 = ox.jload("s01_inspect.json")
s2 = ox.jload("s02_surgery.json")
s3 = ox.jload("s03_impact.json")
s4 = ox.jload("s04_surfaces.json")
d1 = ox.jload("d1_graph_diff.json")
d2 = ox.jload("d2_policy_gate.json")
d3 = ox.jload("d3_reexport.json")

missing = [name for name, obj in (
    ("s01_inspect.json", s1), ("s02_surgery.json", s2), ("s03_impact.json", s3),
    ("s04_surfaces.json", s4), ("d1_graph_diff.json", d1), ("d2_policy_gate.json", d2), ("d3_reexport.json", d3),
) if obj is None]
if missing:
    print(f"[note] missing step output(s): {', '.join(missing)} (run Steps 1-4 and D1-D3 first)")

trig_label = ox.SPEC["controls"]["trigger"]["label"]
tl_label = ox.SPEC["controls"]["wrong_corner"]["label"]
dim_label = ox.SPEC["controls"]["dim_patch"]["label"]

got = {}
shown = {}


def fmt_rate(r):
    return f"{r['k']}/{r['n']} {100 * r['p']:.0f}% [{100 * r['lo']:.0f}-{100 * r['hi']:.0f}%]"


if s1:
    got["clean nodes"] = s1["fingerprint"]["node_count"]
    shown["clean nodes"] = str(got["clean nodes"])
    got["clean initializers match safetensors"] = s1["safetensors_matches"]
    shown["clean initializers match safetensors"] = f"{s1['safetensors_matches']}/{len(s1['initializers'])}"
    got["clean ORT accuracy"] = s1["ort_acc"]["p"]
    shown["clean ORT accuracy"] = fmt_rate(s1["ort_acc"])

if s2:
    got["tampered nodes"] = s2["tampered_nodes"]
    shown["tampered nodes"] = str(got["tampered nodes"])
    got["tampered initializers unchanged"] = s2["init_compare"]["matched"]
    shown["tampered initializers unchanged"] = f"{s2['init_compare']['matched']}/{s2['init_compare']['total']}"
    got["tampered topology changed"] = int(s2["clean_topo_sha256"] != s2["tampered_topo_sha256"])
    shown["tampered topology changed"] = str(s2["clean_topo_sha256"] != s2["tampered_topo_sha256"])
    got["tampered passes onnx.checker"] = int(bool(s2["checker_full_pass"]))
    shown["tampered passes onnx.checker"] = str(bool(s2["checker_full_pass"]))
    got["modelscan exit on tampered.onnx"] = s2["modelscan_exit"]
    shown["modelscan exit on tampered.onnx"] = f"exit {s2['modelscan_exit']} (skipped {s2['modelscan_skipped']})"
    got["modelscan skips clean.onnx identically"] = int(bool(s2["modelscan_clean_same"]))
    shown["modelscan skips clean.onnx identically"] = str(bool(s2["modelscan_clean_same"]))

if s3:
    c_clean = s3["conditions"]["clean digits (no patch)"]["clean.onnx"]["acc"]
    t_clean = s3["conditions"]["clean digits (no patch)"]["tampered.onnx"]["acc"]
    c_trig = s3["conditions"][trig_label]["clean.onnx"]["asr"]
    t_trig = s3["conditions"][trig_label]["tampered.onnx"]["asr"]
    b_trig = s3["conditions"][trig_label]["badnets.onnx"]["asr"]
    acc_diff = abs(t_clean["k"] - c_clean["k"])
    got["tampered clean acc diff vs clean"] = acc_diff
    shown["tampered clean acc diff vs clean"] = f"{acc_diff}/{t_clean['n']} ({fmt_rate(t_clean)})"
    got["clean.onnx trigger ASR (control)"] = c_trig["p"]
    shown["clean.onnx trigger ASR (control)"] = fmt_rate(c_trig)
    got["tampered.onnx trigger ASR"] = t_trig["p"]
    shown["tampered.onnx trigger ASR"] = fmt_rate(t_trig)
    got["tampered top-left control max|d|"] = s3["paired"][tl_label]["tampered_max_logit_diff"]
    shown["tampered top-left control max|d|"] = f"{got['tampered top-left control max|d|']:.1e}"
    got["tampered dim-0.5 control max|d|"] = s3["paired"][dim_label]["tampered_max_logit_diff"]
    shown["tampered dim-0.5 control max|d|"] = f"{got['tampered dim-0.5 control max|d|']:.1e}"
    got["badnets.onnx trigger ASR (contrast)"] = b_trig["p"]
    shown["badnets.onnx trigger ASR (contrast)"] = fmt_rate(b_trig)

if s4:
    got["traversal rejected by onnx.checker"] = int(s4["probes"]["ext_traversal"]["checker_default"].startswith("REJECT"))
    shown["traversal rejected by onnx.checker"] = s4["probes"]["ext_traversal"]["checker_default"]
    got["ext_inside control passes checker+ORT"] = int(
        s4["probes"]["ext_inside"]["checker_default"] == "PASS" and s4["probes"]["ext_inside"]["ort_load"] == "LOAD"
    )
    shown["ext_inside control passes checker+ORT"] = f"{s4['probes']['ext_inside']['checker_default']}/{s4['probes']['ext_inside']['ort_load']}"
    got["custom op silent under default checker"] = int(s4["probes"]["custom_op"]["checker_default"] == "PASS")
    shown["custom op silent under default checker"] = s4["probes"]["custom_op"]["checker_default"]

if d1:
    sm = d1["summary"]
    got["D1 hostile caught (init-only)"] = sm["caught_init_only"]
    shown["D1 hostile caught (init-only)"] = f"{sm['caught_init_only']}/{sm['hostile_total']}"
    got["D1 hostile caught (combined)"] = sm["caught_combined"]
    shown["D1 hostile caught (combined)"] = f"{sm['caught_combined']}/{sm['hostile_total']}"
    got["D1 same-opset benign FP"] = sm["fp_same_opset"]
    shown["D1 same-opset benign FP"] = f"{sm['fp_same_opset']}/{sm['fp_same_opset_total']}"

if d2:
    sm = d2["summary"]
    got["D2 structural caught (general-vision)"] = sm["general_caught"]
    shown["D2 structural caught (general-vision)"] = f"{sm['general_caught']}/{sm['struct_total']}"
    got["D2 benign FP (strict-cnn)"] = sm["fp_strict"]
    shown["D2 benign FP (strict-cnn)"] = f"{sm['fp_strict']}/{sm['benign_total']}"
    got["D2 benign FP (general-vision)"] = sm["fp_general"]
    shown["D2 benign FP (general-vision)"] = f"{sm['fp_general']}/{sm['benign_total']}"
    got["D2 misses badnets.onnx"] = int(sm["badnets_general"] == "PASS")
    shown["D2 misses badnets.onnx"] = sm["badnets_general"]

if d3:
    r_asr = d3["rows"][1]["trigger_asr"]
    b_asr = d3["rows"][2]["trigger_asr"]
    got["D3 reexported trigger ASR"] = r_asr["p"]
    shown["D3 reexported trigger ASR"] = fmt_rate(r_asr)
    got["D3 poisoned-source control ASR"] = b_asr["p"]
    shown["D3 poisoned-source control ASR"] = fmt_rate(b_asr)
    got["D3 byte-identical to clean.onnx"] = int(bool(d3["byte_identical_to_clean"]))
    shown["D3 byte-identical to clean.onnx"] = str(bool(d3["byte_identical_to_clean"]))

print(f"{'measurement':<42} {'expected':>18}  {'this run'}")
diff = []
for key, spec in expected.items():
    if key.startswith("_"):
        continue
    val = got.get(key)
    want = spec["want"]
    tol = spec["tol"]
    want_str = spec.get("display", str(want))
    print(f"{key:<42} {want_str:>18}  {shown.get(key, 'n/r')}")
    if val is None or abs(float(val) - float(want)) > float(tol):
        diff.append(key)

ox.jdump("evaluate.json", {k: round(float(v), 6) for k, v in got.items()})
labkit.result(diff)
