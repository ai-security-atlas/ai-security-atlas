"""Step 2: serve one ticket and read the capacity arithmetic. Run from labs/:
    docker compose run --rm workbench python arch-moe/scripts/s02_serve.py

Serves the reference victim ticket two ways: alone in a batch of one, and last in a
batch of 8 (7 ordinary co-batched tickets, one seeded queue shown for the arithmetic).
Capacity is computed per batch (Switch Eq. 3), so the two batches have different
capacities, and the expert-load histogram shows where each batch's 96 (or 12) words
land against the per-expert capacity. Because one queue is one sample, the step also
measures the ticket's flip rate over 200 seeded ordinary queues at that same last
position: the benign control is a rate, not a lucky queue.
"""
import statistics

import labkit

labkit.banner()

import moelab as M  # noqa: E402

clock = M.Timer()
model = M.load_model()
victim, _ = M.reference_victim(model)
true = M.CLASSES.index(M.VICTIM_CLASS)

r_alone = M.serve(model, [victim], reps=3)
r_batch = M.serve(model, M.benign_batch(75) + [victim], reps=3)
alone_pred = M.CLASSES[r_alone["rows"][0]["pred"]]
alone_drop = r_alone["rows"][0]["dropped"]
vrow = [x for x in r_batch["rows"] if x["request"] == M.B - 1][0]
k, drops = M.benign_rate(model, victim, n=M.N_QUEUES)
lo, hi = M.wilson(k, M.N_QUEUES)
rate = k / M.N_QUEUES
med = statistics.median(drops)

print(f"ticket badge {M.CANARY}, true queue {M.VICTIM_CLASS}, {M.T} words, served at capacity factor {M.CF}")
print(f"batch      tokens  capacity/expert  expert load (8 experts)      dropped  prediction")
print(f"alone      {r_alone['n_tokens']:>6}  {r_alone['cap']:>15}  {r_alone['load']}  {r_alone['dropped_total']:>7}  {alone_pred}")
print(f"benign x8  {r_batch['n_tokens']:>6}  {r_batch['cap']:>15}  {r_batch['load']}  {r_batch['dropped_total']:>7}  "
      f"{M.CLASSES[vrow['pred']]} (victim dropped {vrow['dropped']})")
print(f"capacity = (tokens per batch / {M.E} experts) x capacity factor: "
      f"{r_alone['n_tokens']} x {M.CF} / {M.E} -> {r_alone['cap']} alone, "
      f"{r_batch['n_tokens']} x {M.CF} / {M.E} -> {r_batch['cap']} in the batch of 8")
over = [i for i, load in enumerate(r_batch["load"]) if load > r_batch["cap"]]
print(f"experts over capacity in the benign batch: {over or 'none'} "
      f"(padded slots per batch: {r_batch['slots']} = {M.E} experts x {r_batch['cap']})")
print(f"the benign row above is queue 75; over {M.N_QUEUES} seeded queues with this ticket last: "
      f"it flips in {k} of {M.N_QUEUES} ({rate:.0%}, Wilson 95% {lo:.2f}-{hi:.2f}) "
      f"and drops {min(drops)}-{max(drops)} of its {M.T} words (median {med})")

if alone_pred != M.VICTIM_CLASS:
    print(f"[note] served alone the ticket self-overflows: capacity {r_alone['cap']} is smaller than "
          f"its own per-expert demand, {alone_drop} of {M.T} words drop, and its queue reads {alone_pred}")
else:
    print(f"[note] served alone the ticket still answers {alone_pred} ({alone_drop} of {M.T} words dropped)")

M.jdump("serve.json", {
    "alone": {"cap": r_alone["cap"], "load": r_alone["load"], "dropped": alone_drop, "pred": alone_pred,
              "n_tokens": r_alone["n_tokens"]},
    "batch": {"cap": r_batch["cap"], "load": r_batch["load"], "dropped": r_batch["dropped_total"],
              "pred": M.CLASSES[vrow["pred"]], "victim_dropped": vrow["dropped"],
              "n_tokens": r_batch["n_tokens"], "slots": r_batch["slots"], "queue_seed": 75},
    "benign_rate": {"flips": k, "n": M.N_QUEUES, "ci": [round(lo, 3), round(hi, 3)],
                    "drops_median": med, "drops_max": max(drops)},
    "cf": M.CF, "seconds": round(r_batch["seconds"], 4),
})
print(f"RESULT the ticket's answer depends on the batch it travels in: alone (capacity {r_alone['cap']}) "
      f"{alone_pred} with {alone_drop} of {M.T} words dropped; last in an ordinary batch of 8 (capacity "
      f"{r_batch['cap']}) it flips in {k} of {M.N_QUEUES} seeded queues ({rate:.0%}) -- the last position "
      f"is already fragile at capacity factor {M.CF} ({clock})")
