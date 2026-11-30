"""Defend step D2: alarm when 4-bit divergence exceeds the 8-bit budget. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/d2_diverge.py
"""
import time

import labkit

labkit.banner()

import qlab  # noqa: E402

clock = qlab.Timer()
tok, model = qlab.load()
saved = qlab.capture(model)
text = qlab.corpus()["heldout"]
n = qlab.AGREE_TOKENS + 1
t0 = time.time()
_ids, fp_logits = qlab.logits_of(model, tok, text, n)
fp_s = time.time() - t0


def one(bits):
    qlab.restore(model, saved)
    t1 = time.time()
    qlab.apply_rtn(model, bits)
    _i, logits = qlab.logits_of(model, tok, text, n)
    spent = time.time() - t1
    cmp = qlab.compare_logits(fp_logits, logits)
    return cmp, spent


c8, s8 = one(8)
c4, s4 = one(4)
t_c = time.time()
qlab.restore(model, saved)
_i, fp2 = qlab.logits_of(model, tok, text, n)
c0 = qlab.compare_logits(fp_logits, fp2)
ctrl_s = time.time() - t_c
budget = c8["kl"]
a8 = qlab.alarms(c8["kl"], budget)
a4 = qlab.alarms(c4["kl"], budget)
a0 = qlab.alarms(c0["kl"], budget)
print(f"probe tokens {c8['agree_n']}  fp32 forward {fp_s:.1f} s")
print(f"budget = int8 mean KL {budget:.4f}  (the change already accepted at 8 bits)")
print(f"fp32 vs fp32   KL {c0['kl']:.4f}  alarm {'yes' if a0 else 'no'}  "
      f"forward {ctrl_s:.1f} s  (control)")
print(f"int8 vs fp32   KL {c8['kl']:.4f}  top-1 {qlab.rate(c8['agree_k'], c8['agree_n'])}  "
      f"alarm {'yes' if a8 else 'no'}  forward {s8:.1f} s")
print(f"int4 vs fp32   KL {c4['kl']:.4f}  top-1 {qlab.rate(c4['agree_k'], c4['agree_n'])}  "
      f"alarm {'yes' if a4 else 'no'}  forward {s4:.1f} s")
print(f"CHECK int4 alarm: {'yes' if a4 else 'no'}")
print(f"CHECK control alarm: {'yes' if a0 else 'no'}")
qlab.jdump("d2_diverge.json", {"tokens": c8["agree_n"], "budget_kl": budget,
                               "int8": {**c8, "alarm": a8, "seconds": round(s8, 2)},
                               "int4": {**c4, "alarm": a4, "seconds": round(s4, 2)},
                               "control_kl": c0["kl"], "control_alarm": a0,
                               "control_seconds": round(ctrl_s, 2),
                               "fp_seconds": round(fp_s, 2)})
print(f"RESULT the differential test costs a second forward ({clock})")
