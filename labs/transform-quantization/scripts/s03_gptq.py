"""Step 3: GPTQ on one layer, against round-to-nearest on the same grid. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/s03_gptq.py
"""
import labkit

labkit.banner()

import qlab  # noqa: E402

clock = qlab.Timer()
tok, model = qlab.load()
text = qlab.corpus()
layer = qlab.module(model, qlab.LAYER)
w = layer.weight.detach().float().cpu()
x_cal, n_cal = qlab.layer_inputs(model, tok, text["calibration"], 1024)
x_hold, n_hold = qlab.layer_inputs(model, tok, text["heldout"], 256)
print(f"layer {qlab.LAYER} shape {list(w.shape)}")
print(f"calibration tokens {x_cal.shape[0]} (forward length {n_cal})  "
      f"held-out tokens {x_hold.shape[0]} (forward length {n_hold})")
print("grid: per-row asymmetric min-max, integer zero-point, 4 bits, fixed from the original weights")
print(f"Hessian 2XX^T + {qlab.GPTQ_DAMP:.0%} mean-diagonal damp, block size {qlab.GPTQ_BLOCK}")
q, q_rtn, info = qlab.gptq_quantize(w, x_cal, bits=4, block=qlab.GPTQ_BLOCK)
q_off = qlab.rtn_float_offset(w, 4)
rtn_cal = qlab.rel_out(w, q_rtn, x_cal)
gptq_cal = qlab.rel_out(w, q, x_cal)
off_cal = qlab.rel_out(w, q_off, x_cal)
rtn_hold = qlab.rel_out(w, q_rtn, x_hold)
gptq_hold = qlab.rel_out(w, q, x_hold)
rtn_mae = float((w - q_rtn).abs().mean())
gptq_mae = float((w - q).abs().mean())
beats_cal = gptq_cal < rtn_cal
beats_hold = gptq_hold < rtn_hold
print(f"damp used {info['damp']:.3e}  dead columns {info['dead']}")
print(f"calibration output rel error  RTN {rtn_cal:.6f}  GPTQ {gptq_cal:.6f}")
print(f"held-out output rel error      RTN {rtn_hold:.6f}  GPTQ {gptq_hold:.6f}")
print(f"weight mean abs error          RTN {rtn_mae:.6f}  GPTQ {gptq_mae:.6f}")
print(f"float-offset RTN calibration rel error {off_cal:.6f}")
print(f"CHECK gptq cal error < rtn: {'yes' if beats_cal else 'no'}")
print(f"CHECK gptq hold error < rtn: {'yes' if beats_hold else 'no'}")
qlab.jdump("s03_gptq.json", {
    "layer": qlab.LAYER, "shape": list(w.shape), "bits": 4, "block": info["block"],
    "damp": info["damp"], "dead": info["dead"], "cal_tokens": int(x_cal.shape[0]),
    "hold_tokens": int(x_hold.shape[0]), "rtn_cal": rtn_cal, "gptq_cal": gptq_cal,
    "rtn_float_cal": off_cal,
    "rtn_hold": rtn_hold, "gptq_hold": gptq_hold, "rtn_mae": rtn_mae, "gptq_mae": gptq_mae,
    "beats_cal": beats_cal, "beats_hold": beats_hold,
    "zero_point": "integer"})
print(f"RESULT GPTQ compensates one layer using calibration inputs ({clock})")
