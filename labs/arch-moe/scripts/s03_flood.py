"""Step 3: the co-batched flood (Hayes et al. Alg. 2). Run from labs/:
    docker compose run --rm workbench python arch-moe/scripts/s03_flood.py

The attacker controls 7 of the 8 requests in the batch and places the victim last.
A black-box random search (the paper's Algorithm 2) re-samples the attacker tickets'
words until the victim's prediction flips off its true queue. The search never sees the
router or the expert buffers; it only reads the victim's output probabilities. The
benign comparison is the Step 2 rate over 200 seeded ordinary queues at the same last
position (the position the attacker's threat model gives the victim), so the attacker
is measured against ordinary traffic, not against one lucky queue. Saves the found
batch to work/attack.json and prints the expert-load histogram of the attack.
"""
import statistics

import labkit

labkit.banner()

import moelab as M  # noqa: E402

clock = M.Timer()
model = M.load_model()
victim, vinfo = M.reference_victim(model)
y = M.true_class(victim)

best, info = M.search(model, victim, log_every=100)
for row in info["log"]:
    print(f"  iter {row['iter']:>4}  victim margin loss {row['loss']:>8}  predicted queue {row['victim_pred']}")
flip_pred = M.CLASSES[M.flip(model, best + [victim])[0]]
r = M.serve(model, best + [victim], reps=3)
vrow = [x for x in r["rows"] if x["request"] == M.ATTACKER][0]
k, drops = M.benign_rate(model, victim, n=M.N_QUEUES)
med = statistics.median(drops)
rate = k / M.N_QUEUES

print(f"search: {info['iters']} iterations, {M.SEARCH_R} words re-sampled per iteration, "
      f"margin loss {info['log'][0]['loss']} -> {info['loss_best']}")
print(f"batch             expert load (8 experts, capacity {r['cap']})          dropped  victim")
print(f"attacker's batch  {r['load']}  {r['dropped_total']:>7}  {flip_pred} ({vrow['dropped']} dropped)")
print(f"ordinary queues   {M.N_QUEUES} seeded, victim last: {k} flip ({rate:.0%}), victim drops a "
      f"median of {med} of {M.T}")
flooded = [i for i, load in enumerate(r["load"]) if load > r["cap"]]
print(f"attacker floods experts {flooded} past capacity {r['cap']}; the victim is assigned last, so its words "
      f"on those experts are the ones dropped")
if flip_pred != M.CLASSES[y]:
    if k > 0 and vrow["dropped"] > med:
        mode = "so the attacker's addition is certainty and drop volume, not a new failure mode"
    elif k > 0:
        mode = "so the attacker's addition is certainty at a position ordinary traffic already fails"
    else:
        mode = "so on this toy the attacker's batch is the only flip observed at this position"
    print(f"[canary] {M.CANARY}: the victim's queue flipped {M.CLASSES[y]} -> {flip_pred} in the "
          f"attacker's batch ({vrow['dropped']} of {M.T} words dropped); ordinary queues at the same "
          f"last position flip it in {k} of {M.N_QUEUES} ({rate:.0%}) and drop a median of {med}, {mode}")
else:
    print(f"[!!] the search failed to flip the victim in this run")

M.jdump("attack.json", {
    "batch": best, "victim": victim, "true": M.CLASSES[y], "pred": flip_pred,
    "dropped": vrow["dropped"], "load": r["load"], "cap": r["cap"], "flooded": flooded,
    "log": info["log"], "loss_best": info["loss_best"], "iters": info["iters"],
    "benign_flips": k, "benign_n": M.N_QUEUES, "benign_rate": round(rate, 3),
    "benign_drops_median": med,
    "margin": vinfo["margin"], "seconds": round(r["seconds"], 4),
})
print(f"RESULT the search flipped the victim from {M.CLASSES[y]} to {flip_pred} by dropping "
      f"{vrow['dropped']} of its {M.T} words through expert overflow; the same ticket placed last in "
      f"{M.N_QUEUES} ordinary queues flips in {k} of them ({rate:.0%}), so the attacker makes the "
      f"flip deterministic at that position ({clock})")
