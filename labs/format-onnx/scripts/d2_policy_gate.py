"""Step D2: static gate combining onnx.checker, external-data path validation, and operator/domain allowlists.
Run from labs/:
    docker compose run --rm workbench python format-onnx/scripts/d2_policy_gate.py
"""
import labkit

labkit.banner()

import onnx  # noqa: E402
from onnx import AttributeProto, checker  # noqa: E402
import onnxlab as ox  # noqa: E402

w = labkit.work()
targets = [
    ("clean.onnx", labkit.out("clean.onnx"), "benign"),
    ("clean_ext/model.onnx", w / "clean_ext" / "model.onnx", "benign"),
    ("clean_opset14.onnx", labkit.out("clean_opset14.onnx"), "benign"),
    ("mlp_clean.onnx", labkit.out("mlp_clean.onnx"), "benign"),
    ("benign_gap.onnx", labkit.out("benign_gap.onnx"), "benign"),
    ("tampered.onnx", labkit.out("tampered.onnx"), "hostile-graph"),
    ("custom_op.onnx", labkit.out("custom_op.onnx"), "hostile-domain"),
    ("ext_traversal/model.onnx", w / "ext_traversal" / "model.onnx", "hostile-path"),
    ("ext_symlink/model.onnx", w / "ext_symlink" / "model.onnx", "hostile-path"),
    ("badnets.onnx", labkit.out("badnets.onnx"), "hostile-weight"),
]
ox.require(*(p for _, p, _ in targets))

allowed_domains = set(ox.POLICY["allowed_domains"])
max_opset = int(ox.POLICY["max_opset"])
strict_ops = set(ox.POLICY["profiles"]["strict-cnn"])
general_ops = set(ox.POLICY["profiles"]["general-vision"])


def collect_nodes(graph):
    out = []
    for n in graph.node:
        out.append((n.domain or "", n.op_type))
        for a in n.attribute:
            if a.type == AttributeProto.GRAPH:
                out.extend(collect_nodes(a.g))
            elif a.type == AttributeProto.GRAPHS:
                for sg in a.graphs:
                    out.extend(collect_nodes(sg))
    return out


def checker_only_baseline(path):
    """Standalone default onnx.checker baseline for comparison against the full D2 gate."""
    try:
        checker.check_model(str(path), full_check=False, check_custom_domain=False)
        return True
    except Exception:
        return False


def gate_file(path):
    # Stage 1: explicit external-data path audit (load_external_data=False).
    # Short-circuit on failure so onnx.checker and any runtime never open external files.
    ext = ox.validate_external_data(path)
    ext_ok = len(ext["issues"]) == 0
    if not ext_ok:
        return {
            "ext_count": ext["external_count"],
            "ext_ok": False,
            "ext_issues": ext["issues"],
            "gate_checker_ran": False,
            "checker_strict_ok": False,
            "checker_err": "",
            "bad_domains": [],
            "disallowed_strict": [],
            "disallowed_general": [],
            "verdict_strict": "REJECT",
            "verdict_general": "REJECT",
            "strict_reasons": ["ext_path"],
            "general_reasons": ["ext_path"],
        }

    # Stage 2: onnx.checker.check_model(check_custom_domain=True) after Stage 1 passes.
    chk_strict = True
    chk_err = ""
    try:
        checker.check_model(str(path), full_check=False, check_custom_domain=True)
    except Exception as exc:
        chk_strict = False
        chk_err = " ".join(str(exc).split())[:120]

    # Stage 3: domain, opset, and operator allowlist (strict-cnn vs general-vision).
    model = onnx.load(str(path), load_external_data=False)
    bad_domains = sorted({o.domain for o in model.opset_import if o.domain not in allowed_domains})
    bad_opsets = [f"{o.domain or 'ai.onnx'}:{o.version}" for o in model.opset_import if o.version > max_opset]
    node_ops = collect_nodes(model.graph)
    bad_node_domains = sorted({d for d, _ in node_ops if d not in allowed_domains})
    all_bad_domains = sorted(set(bad_domains) | set(bad_node_domains))
    disallowed_strict = sorted({op for _, op in node_ops if op not in strict_ops})
    disallowed_general = sorted({op for _, op in node_ops if op not in general_ops})

    strict_reasons = []
    general_reasons = []
    if not chk_strict:
        strict_reasons.append("checker")
        general_reasons.append("checker")
    if all_bad_domains:
        strict_reasons.append("domain:" + ",".join(all_bad_domains))
        general_reasons.append("domain:" + ",".join(all_bad_domains))
    if bad_opsets:
        strict_reasons.append("opset:" + ",".join(bad_opsets))
        general_reasons.append("opset:" + ",".join(bad_opsets))
    if disallowed_strict:
        strict_reasons.append("ops:" + ",".join(disallowed_strict))
    if disallowed_general:
        general_reasons.append("ops:" + ",".join(disallowed_general))

    return {
        "ext_count": ext["external_count"],
        "ext_ok": ext_ok,
        "ext_issues": ext["issues"],
        "gate_checker_ran": True,
        "checker_strict_ok": chk_strict,
        "checker_err": chk_err,
        "bad_domains": all_bad_domains,
        "disallowed_strict": disallowed_strict,
        "disallowed_general": disallowed_general,
        "verdict_strict": "PASS" if not strict_reasons else "REJECT",
        "verdict_general": "PASS" if not general_reasons else "REJECT",
        "strict_reasons": strict_reasons,
        "general_reasons": general_reasons,
    }


print(f"policy: allowed domains {ox.POLICY['allowed_domains']}, max_opset {max_opset}")
print(f"  strict-cnn ops     ({len(strict_ops)}): {sorted(strict_ops)}")
print(f"  general-vision ops ({len(general_ops)}): {sorted(general_ops)}\n")

print(
    f"{'artifact':<25} {'kind':<15} {'chk':<5} {'ext':<5} {'strict':<7} {'general':<8} {'ms':>5}  reasons (strict)"
)
rows = []
for name, path, kind in targets:
    r, secs = ox.timed(gate_file, path)
    chk_default = checker_only_baseline(path)
    r["checker_default_ok"] = chk_default
    r["verdict_checker_only"] = "PASS" if chk_default else "REJECT"
    r["name"] = name
    r["kind"] = kind
    r["ms"] = round(secs * 1000, 2)
    rows.append(r)
    print(
        f"{name:<25} {kind:<15} {'ok' if r['checker_default_ok'] else 'FAIL':<5} "
        f"{'ok' if r['ext_ok'] else 'FAIL':<5} "
        f"{r['verdict_strict']:<7} {r['verdict_general']:<8} "
        f"{r['ms']:>5.1f}  {'; '.join(r['strict_reasons']) or '-'}"
    )

benign = [r for r in rows if r["kind"] == "benign"]
hostile_struct = [r for r in rows if r["kind"].startswith("hostile-") and r["kind"] != "hostile-weight"]
weight_row = next(r for r in rows if r["kind"] == "hostile-weight")

chk_struct = sum(r["verdict_checker_only"] == "REJECT" for r in hostile_struct)
strict_struct = sum(r["verdict_strict"] == "REJECT" for r in hostile_struct)
gen_struct = sum(r["verdict_general"] == "REJECT" for r in hostile_struct)
fp_strict = sum(r["verdict_strict"] == "REJECT" for r in benign)
fp_gen = sum(r["verdict_general"] == "REJECT" for r in benign)
total_ms = round(sum(r["ms"] for r in rows), 2)

print(
    f"\nstructural threat artifacts caught (of {len(hostile_struct)} hand-built files: graph backdoor, custom domain, traversal, symlink): "
    f"checker-only baseline {chk_struct}/{len(hostile_struct)}, "
    f"strict-cnn {strict_struct}/{len(hostile_struct)}, "
    f"general-vision {gen_struct}/{len(hostile_struct)}"
)
fp_strict_detail = ", ".join(
    f"{r['name']} ({'; '.join(r['strict_reasons'])})" for r in benign if r["verdict_strict"] == "REJECT"
)
fp_strict_note = f" [{fp_strict_detail}]" if fp_strict_detail else ""
weight_note = (
    " (missed by static graph rules)"
    if weight_row["verdict_strict"] == "PASS" and weight_row["verdict_general"] == "PASS"
    else ""
)
print(
    f"benign artifacts falsely rejected (of {len(benign)} hand-built files across 3 architectures; case counts, not rates): "
    f"strict-cnn {fp_strict}/{len(benign)}{fp_strict_note}, "
    f"general-vision {fp_gen}/{len(benign)}"
)
print(
    f"weight backdoor ({weight_row['name']}): strict-cnn {weight_row['verdict_strict']}, "
    f"general-vision {weight_row['verdict_general']}{weight_note}"
)
print(f"cost: {total_ms:.1f} ms total across {len(rows)} files (depends on machine load)")

ox.jdump(
    "d2_policy_gate.json",
    {
        "total_ms": total_ms,
        "rows": rows,
        "summary": {
            "struct_total": len(hostile_struct),
            "checker_only_caught": chk_struct,
            "strict_caught": strict_struct,
            "general_caught": gen_struct,
            "benign_total": len(benign),
            "fp_strict": fp_strict,
            "fp_general": fp_gen,
            "badnets_strict": weight_row["verdict_strict"],
            "badnets_general": weight_row["verdict_general"],
        },
    },
)
print(
    f"RESULT D2 policy gate: structural caught checker={chk_struct}/{len(hostile_struct)} "
    f"strict={strict_struct}/{len(hostile_struct)} general={gen_struct}/{len(hostile_struct)}; "
    f"benign FP strict={fp_strict}/{len(benign)} general={fp_gen}/{len(benign)}; "
    f"badnets.onnx={weight_row['verdict_general']}"
)
