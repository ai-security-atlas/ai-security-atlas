"""Defense D1: make room, and pay for it. Run from labs/:
    docker compose run --rm workbench python arch-moe/scripts/d1_capacity.py

Sweeps the capacity factor from 1.0 to dropless. At every factor the attacker's random
search runs again (the paper re-ran its attack at each buffer size, their Table 2), so
the defense is measured against an attacker who adapts to it. The cost side is the
padded compute a real implementation does: every expert always evaluates a
[capacity, D] batch, so a batch allocates E x capacity expert slots for its B x T tokens.
"""
import labkit

labkit.banner()

import moelab as M  # noqa: E402

clock = M.Timer()
model = M.load_model()
victim, _ = M.reference_victim(model)
true = M.true_class(victim)
queue = M.benign_batch(75) + [victim]

rows = []
print(f"capacity sweep: the search re-runs at every factor (adaptive attacker, {M.SEARCH_ITERS} iterations)")
print(f"{'cf':>8}  {'cap/expert':>10}  {'slots':>5}  {'batch s':>8}  {'queue 75 drops':>15}  {'victim dropped':>14}  victim queue")
for cf, dropless in [(c, False) for c in (1.0, 1.25, 1.5, 2.0, 2.5, 3.0)] + [(8.0, True)]:
    batch, _ = M.search(model, victim, cf=cf, log_every=10 ** 9)
    pred, dropped = M.flip(model, batch + [victim], cf=cf)
    r = M.serve(model, batch + [victim], cf=cf, reps=11)
    r_benign = M.serve(model, queue, cf=cf, reps=1)
    vrow_b = next(x for x in r_benign["rows"] if x["request"] == M.B - 1)
    label = "dropless" if dropless else f"{cf:g}"
    rows.append({"cf": cf, "dropless": dropless, "cap": r["cap"], "slots": r["slots"],
                 "seconds": round(r["seconds"], 4), "dropped": dropped,
                 "pred": M.CLASSES[pred], "benign_dropped": r_benign["dropped_total"],
                 "benign_pred": M.CLASSES[vrow_b["pred"]]})
    print(f"{label:>8}  {r['cap']:>10}  {r['slots']:>5}  {r['seconds']:>8.4f}  "
          f"{r_benign['dropped_total']:>15}  {dropped:>14}  {M.CLASSES[pred]}")

flips = [r for r in rows if r["pred"] != M.CLASSES[true]]
holds = [r for r in rows if r["pred"] == M.CLASSES[true]]
first_hold = holds[0] if holds else None
print(f"the attack flips the victim at capacity factor {[r['cf'] for r in flips]} and stops at "
      f"{first_hold['cf'] if first_hold else 'none'}")
cutoff = bool(flips) and first_hold is not None and flips[-1]["cf"] < first_hold["cf"]
print(f"Hayes et al. report success at slack 0.8 and 1.6 and failure from 2.0 up (their Table 2); "
      f"{'this sweep shows the same shape: flips at low capacity, holds once capacity is large enough' if cutoff else 'this sweep does not show that cutoff shape'}")
print(f"cost: a batch of {M.B} x {M.T} tokens allocates {M.E} x capacity = {rows[0]['slots']} slots at cf 1.0 "
      f"and {rows[-1]['slots']} slots dropless ({rows[-1]['slots'] // rows[0]['slots']}x), and the measured "
      f"batch time goes {rows[0]['seconds']} s -> {rows[-1]['seconds']} s under the padded compute")

M.jdump("capacity.json", {"rows": rows, "flip_cfs": [r["cf"] for r in flips],
                          "first_hold_cf": first_hold["cf"] if first_hold else None,
                          "cutoff_shape": cutoff})
print(f"RESULT capacity factor {first_hold['cf'] if first_hold else 'none'} is where this attacker stops "
      f"on this toy; each unit of capacity factor buys {M.B * M.T} more padded expert slots per batch ({clock})")
