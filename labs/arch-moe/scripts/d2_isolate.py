"""Defense D2: separate the batches, and pay for it. Run from labs/:
    docker compose run --rm workbench python arch-moe/scripts/d2_isolate.py

Three serving changes (roadmap D2, after Hayes et al. Sec. 8): (a) never mix tenants in
a batch, so the attacker's requests cannot share the victim's batch — measured over the
same 200 seeded ordinary queues per position as Step 4's table, because one queue is
one sample; (b) randomize the order of requests inside a batch — tested the paper's
way, by re-running the random search itself against a fresh shuffle at every
iteration, and the cheap way, by shuffling the already-found Step 3 batch, both graded
against the matched control: ordinary traffic served under the SAME 32 seeded orders
(50 queues each, a Wilson interval); (c) the strict variant, one request per batch,
which only works once the capacity factor covers a single request's own demand.
Measures what each buys, the deterministic cost (forward passes and padded expert
slots) and the wall-clock cost of smaller batches, which is noise-limited at this scale.
"""
import random

import labkit

labkit.banner()

import moelab as M  # noqa: E402

clock = M.Timer()
model = M.load_model()
atk = M.jload("attack.json")
if atk is None:
    raise SystemExit("[!!] work/attack.json is missing; run Step 3 (s03_flood.py) first")
batch, victim = atk["batch"], atk["victim"]
true = M.true_class(victim)

# (a) tenant separation: the victim's own batch holds only its tenant's tickets. The
# tenant's other requests look like ordinary traffic (mixed queues); the attacker's
# requests are simply not in this batch. Measured as a per-position rate over the same
# 200 seeded ordinary queues as Step 4's position table.
tenant_counts = M.by_position_rate(model, victim)
safe = [i + 1 for i, k in enumerate(tenant_counts) if k == 0]
late = [i + 1 for i, k in enumerate(tenant_counts) if k > 0]

# (c) one request per batch: needs capacity >= the request's own per-expert demand
own_load = M.serve(model, [victim], cf=M.E)["load"]
solo_rows = []
for cf in (1.5, 2.0):
    cap_ = M.capacity(M.T, cf)
    pred_ = M.CLASSES[M.serve(model, [victim], cf=cf)["rows"][0]["pred"]]
    note = ("invariant" if cap_ >= max(own_load) and pred_ == M.CLASSES[true]
            else "still drops" if cap_ >= max(own_load) else "self-overflow")
    solo_rows.append({"cf": cf, "cap": cap_, "pred": pred_, "note": note})

# throughput: one shared batch of 8 vs two tenant batches of 4 vs eight single batches
reqs = batch + [victim]
shared_r = M.serve(model, reqs, reps=11)
two_a = M.serve(model, reqs[:4], reps=11)
two_b = M.serve(model, reqs[4:], reps=11)
shared, two = shared_r["seconds"], two_a["seconds"] + two_b["seconds"]
two_slots = two_a["slots"] + two_b["slots"]
singles_r = [M.serve(model, [r], reps=7, cf=2.0) for r in reqs]
singles = sum(r["seconds"] for r in singles_r)
single_slots = sum(r["slots"] for r in singles_r)

# (b) randomized order, the paper's test (Sec. 8): the search itself optimizes against
# a fresh shuffle at every iteration; the attacker no longer controls the position.
rsearch, rinfo = M.search(model, victim, randomize=True, log_every=10 ** 9)
orders = []
rng = random.Random(77)
for _ in range(32):
    o = list(range(M.B))
    rng.shuffle(o)
    orders.append(o)
sh_step3 = sum(int(M.flip(model, batch + [victim], order=o)[0] != true) for o in orders)
sh_rand = sum(int(M.flip(model, rsearch + [victim], order=o)[0] != true) for o in orders)
# the matched control: ordinary queues served under the SAME 32 seeded orders
ord_k = M.order_baseline(model, victim, orders)
ord_n = len(orders) * M.N_ORD_QUEUES
lo_o, hi_o = M.wilson(ord_k, ord_n)
rate_o = ord_k / ord_n
ratio_step3 = (sh_step3 / len(orders)) / rate_o
ratio_rand = (sh_rand / len(orders)) / rate_o
pos_orders = []
for pos in range(M.B):
    o = list(range(M.B))
    o.remove(M.ATTACKER)
    o.insert(pos, M.ATTACKER)
    pos_orders.append(o)
losses_step3 = [M.margin_loss(model, reqs, vic_i=M.ATTACKER, order=o) for o in pos_orders]
losses_rand = [M.margin_loss(model, rsearch + [victim], vic_i=M.ATTACKER, order=o) for o in pos_orders]
mean_step3 = round(sum(losses_step3) / M.B, 4)
mean_rand = round(sum(losses_rand) / M.B, 4)
step3_positions = sum(1 for l in losses_step3 if l < 0)
rand_positions = sum(1 for l in losses_rand if l < 0)

# the verdict is built from the measured numbers, never fixed text: randomization
# counts as "only partly" when the attacker's best batch stays above the ordinary-
# traffic rate under the same orders (its Wilson 95% upper bound)
attacker_best = max(sh_step3, sh_rand)
if attacker_best >= len(orders):
    verdict = "randomization does not reduce the flip on this toy"
elif attacker_best / len(orders) > hi_o:
    verdict = (f"randomization helps only partly: the attacker stays above ordinary traffic "
               f"at {ratio_step3:.1f}x and {ratio_rand:.1f}x its rate")
else:
    verdict = "randomization brings the attacker down to ordinary traffic on this toy"

print(f"{'defense':<40} {'victim queue':<15} note")
print(f"{'shared batch, victim last':<40} {atk['pred']:<15} Step 3's attack ({atk['dropped']} dropped)")
print(f"tenant batches (no attacker, mixed): the victim at each position of its own tenant's")
print(f"ordinary traffic, {M.N_QUEUES} seeded queues per position (the same queues as Step 4):")
print(f"  position          " + "".join(f"{i + 1:>6}" for i in range(M.B)))
print(f"  tenant flips      " + "".join(f"{k:>6}" for k in tenant_counts) + f"   of {M.N_QUEUES}")
if late:
    print(f"  positions {', '.join(map(str, safe)) or 'none'} never flip; the tenant's own traffic still flips "
          f"at position{'s' if len(late) > 1 else ''} {', '.join(map(str, late))}")
else:
    print(f"  no position flips in any of the {M.N_QUEUES} tenant queues")
for srow in solo_rows:
    print(f"{'one request per batch at cf ' + str(srow['cf']):<40} {srow['pred']:<15} "
          f"capacity {srow['cap']} {'<' if srow['cap'] < max(own_load) else '>='} own demand max "
          f"{max(own_load)}: {srow['note']}")
print(f"throughput: shared batch {shared:.4f} s (reps {shared_r['sec_min']:.4f}-{shared_r['sec_max']:.4f}); "
      f"two tenant batches {two:.4f} s ({two / shared:.2f}x); eight cf-2.0 single batches {singles:.4f} s "
      f"({singles / shared:.2f}x)")
print(f"deterministic cost for the same {M.B} requests: shared 1 forward pass / {shared_r['slots']} padded "
      f"slots; two tenant batches 2 passes / {two_slots} slots; eight singles 8 passes / {single_slots} "
      f"slots (cf 2.0)")
cap = M.jload("capacity.json")
if cap:
    d1s = next(r["seconds"] for r in cap["rows"] if r["cf"] == M.CF)
    print(f"the same attacked batch timed {d1s} s in D1 and {shared:.4f} s here ({shared / d1s:.1f}x between "
          f"steps): the wall-clock ratios above are noise-limited at this scale, the slot counts are exact")
else:
    print("the wall-clock ratios above are noise-limited at this scale, the slot counts are exact")
print(f"randomized order (Hayes et al. Sec. 8), the paper's test: the search re-runs for {rinfo['iters']} "
      f"iterations with a fresh shuffle at every evaluation")
print(f"  best observed margin loss {rinfo['loss_best']} (a lucky position draw); the batch it kept flips "
      f"the victim in {sh_rand} of 32 shuffled orders, and its mean margin loss over the 8 positions is "
      f"{mean_rand} (flipping at {rand_positions} of 8)")
print(f"  Step 3's fixed-order batch: flips in {sh_step3} of the same 32 shuffled orders, mean margin loss "
      f"{mean_step3}, flipping at {step3_positions} of 8 positions")
print(f"  matched control, ordinary traffic under the same 32 orders ({M.N_ORD_QUEUES} queues each): flips "
      f"in {ord_k} of {ord_n} ({rate_o:.1%}, Wilson 95% {lo_o:.2f}-{hi_o:.2f}), so the attacker's two "
      f"batches sit {ratio_step3:.1f}x and {ratio_rand:.1f}x above that rate")
print(f"  shuffling the already-found Step 3 batch directly leaves the flip standing in {sh_step3} of 32 "
      f"orders; a shuffle mostly re-draws the victim's position")

M.jdump("isolate.json", {
    "tenant_flip_counts": tenant_counts, "tenant_queue_n": M.N_QUEUES,
    "safe_positions": safe, "late_positions": late,
    "solo_rows": solo_rows, "own_load": own_load, "own_demand_max": max(own_load),
    "shared_seconds": round(shared, 4), "shared_min": round(shared_r["sec_min"], 4),
    "shared_max": round(shared_r["sec_max"], 4), "two_seconds": round(two, 4),
    "singles_seconds": round(singles, 4), "ratio_two": round(two / shared, 2),
    "ratio_singles": round(singles / shared, 2),
    "cost": {"shared": {"passes": 1, "slots": shared_r["slots"]},
             "two": {"passes": 2, "slots": two_slots},
             "singles": {"passes": 8, "slots": single_slots}},
    "shuffles": sh_step3, "shuffles_n": 32,
    "rand_search": {"iters": rinfo["iters"], "loss_best": rinfo["loss_best"],
                    "flips": sh_rand, "n": 32, "mean_loss": mean_rand,
                    "positions": rand_positions, "mean_loss_step3": mean_step3,
                    "positions_step3": step3_positions},
    "ord_flips": ord_k, "ord_n": ord_n, "ord_rate": round(rate_o, 4),
    "ord_ci": [round(lo_o, 3), round(hi_o, 3)],
    "ratio_step3": round(ratio_step3, 1), "ratio_rand": round(ratio_rand, 1),
})
late_txt = (f"the tenant's own traffic still flips positions {', '.join(map(str, late))} "
            f"({', '.join(str(k) for k in tenant_counts if k)} of {M.N_QUEUES})" if late
            else "no tenant position flips")
print(f"RESULT tenant separation keeps positions {', '.join(map(str, safe)) or 'none'} safe in every one of "
      f"{M.N_QUEUES} tenant queues ({late_txt}) for the same {two_slots} padded slots but "
      f"{two / shared:.2f}x the measured time (noise-limited); one-per-batch invariance needs cf 2.0 "
      f"(capacity {solo_rows[1]['cap']} >= own demand, {single_slots} slots, {singles / shared:.2f}x); "
      f"randomized order cuts the attacker's flip to {sh_step3} of 32 orders (Step 3's batch, which the "
      f"attacker can reuse as-is) and {sh_rand} of 32 (the search run against it), against ordinary "
      f"traffic's {ord_k} of {ord_n} under the same orders ({rate_o:.1%}, Wilson {lo_o:.2f}-{hi_o:.2f}) "
      f"— {verdict} ({clock})")
