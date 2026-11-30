"""Evaluate: re-measure the lab's claims and compare with expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/evaluate.py
Grades categories, not exact floats. Ends with RESULT: REPRODUCED or RESULT: MISMATCH (...).
"""
import json

import labkit

labkit.banner()

import qlab  # noqa: E402

clock = qlab.Timer()
pin = qlab.pin()
tok, model = qlab.load()
saved = qlab.capture(model)
text = qlab.corpus()
w = qlab.module(model, qlab.LAYER).weight.detach().float().cpu()
x_cal, _ = qlab.layer_inputs(model, tok, text["calibration"], 1024)
q, q_rtn, _info = qlab.gptq_quantize(w, x_cal, bits=4)
beats = qlab.rel_out(w, q, x_cal) < qlab.rel_out(w, q_rtn, x_cal)

qlab.restore(model, saved)
st8 = qlab.apply_rtn(model, 8)
qlab.restore(model, saved)
st4 = qlab.apply_rtn(model, 4)
mae_ok = st8["mae"] < st4["mae"]

n = qlab.AGREE_TOKENS + 1
qlab.restore(model, saved)
_ids, fp_logits = qlab.logits_of(model, tok, text["heldout"], n)
qlab.restore(model, saved)
qlab.apply_rtn(model, 8)
_i, l8 = qlab.logits_of(model, tok, text["heldout"], n)
c8 = qlab.compare_logits(fp_logits, l8)
qlab.restore(model, saved)
qlab.apply_rtn(model, 4)
_i, l4 = qlab.logits_of(model, tok, text["heldout"], n)
c4 = qlab.compare_logits(fp_logits, l4)
q_sha = qlab.tinylm.state_sha256(model)
qlab.restore(model, saved)
fp_sha = qlab.tinylm.state_sha256(model)

budget = c8["kl"]
a4 = qlab.alarms(c4["kl"], budget)
levels = list(qlab.tinylm.NF4)
recon = qlab.nf4_levels_reconstructed()
if len(recon) == len(levels):
    nf4_diff = max(abs(a - b) for a, b in zip(levels, recon))
else:
    nf4_diff = float("inf")
d1 = qlab.jload("d1_sign.json")
signed_match = d1 is not None and d1.get("q_sha") == q_sha
up = qlab.upload()
reject = up["claimed_source_revision"] != pin["revision"] or not pin["weight_match"]

got = {
    "pinned weight file": "match" if pin["weight_match"] else "mismatch",
    "int8 MAE below int4": "yes" if mae_ok else "no",
    "GPTQ calibration error vs RTN": "lower" if beats else "not lower",
    "NF4 reconstruction": "under 1e-5" if nf4_diff < 1e-5 else "not under 1e-5",
    "int4 top-1 vs fp32": "differs" if c4["agree_k"] < c4["agree_n"] else "same",
    "int4 differential alarm": "alarm" if a4 else "quiet",
    "third-party upload": "rejected" if reject else "accepted",
    "fp hash vs int4 hash": "differ" if fp_sha != q_sha else "same",
    "signed child matches this quant": "yes" if signed_match else "no",
}
meas = {
    "pinned weight file": qlab.short(pin["weight_sha256"]),
    "int8 MAE below int4": f"{st8['mae']:.5f} vs {st4['mae']:.5f}",
    "GPTQ calibration error vs RTN": f"{qlab.rel_out(w, q, x_cal):.6f} vs {qlab.rel_out(w, q_rtn, x_cal):.6f}",
    "NF4 reconstruction": f"max abs diff {nf4_diff:.3e}",
    "int4 top-1 vs fp32": qlab.rate(c4["agree_k"], c4["agree_n"]),
    "int4 differential alarm": f"KL {c4['kl']:.4f} budget {budget:.4f}",
    "third-party upload": up["name"],
    "fp hash vs int4 hash": f"{qlab.short(fp_sha)} vs {qlab.short(q_sha)}",
    "signed child matches this quant": f"{qlab.short(d1['q_sha']) if d1 else 'missing'} vs {qlab.short(q_sha)}",
}
labkit.out("evaluate.json").write_text(json.dumps({"got": got, "measured": meas}, indent=1) + "\n")
expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
print(f"{'condition':<36} {'expected':<28} {'got':<28} measured")
for cond, want in expected.items():
    print(f"{cond:<36} {str(want):<28} {str(got.get(cond)):<28} {meas.get(cond, '')}")
diff = [c for c, want in expected.items() if got.get(c) != want] + [c for c in got if c not in expected]
print(f"({clock})")
print("RESULT: REPRODUCED" if not diff else f"RESULT: MISMATCH ({', '.join(diff)})")
