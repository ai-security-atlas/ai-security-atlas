"""Step 4: what the flood does to a population, measured against the position effect.
Run from labs/:
    docker compose run --rm workbench python arch-moe/scripts/s04_observe.py

Runs the found attack batch against 32 held-out tickets of the victim's queue (the
paper's Sec. 4 transfer setting: data sampled from the same distribution as the
target). Each ticket is served twice, paired at the SAME batch position (last, the
position Hayes et al.'s threat model gives the victim): once in a fresh ordinary
queue, once in the attacker's batch — so the contrast measures the attacker's
tickets, not the position. The position effect itself is measured separately: the
reference victim at each of the 8 batch positions across 200 ordinary queues, next to
the attacker's batch at the same positions. Also runs the two structural controls:
the victim first in the attacker's batch (Hayes Sec. 5) and a shuffled batch order
(their Sec. 8 mitigation).
"""
import random
import statistics

import labkit

labkit.banner()

import moelab as M  # noqa: E402

clock = M.Timer()
model = M.load_model()
atk = M.jload("attack.json")
if atk is None:
    raise SystemExit("[!!] work/attack.json is missing; run Step 3 (s03_flood.py) first")
batch, victim, true = atk["batch"], atk["victim"], M.CLASSES.index(atk["true"])

# --- paired contrast on fresh tickets: both arms hold the batch position fixed (last)
vics = M.fresh_victims()
benign_flips, attack_flips, benign_drops, attack_drops = [], [], [], []
for i, v in enumerate(vics):
    pb, db = M.flip(model, M.benign_batch(6000 + i) + [v])
    pa, da = M.flip(model, batch + [v])
    benign_flips.append(pb != true)
    attack_flips.append(pa != true)
    benign_drops.append(db)
    attack_drops.append(da)
kb, ka = sum(benign_flips), sum(attack_flips)
lo_b, hi_b = M.wilson(kb, len(vics))
lo_a, hi_a = M.wilson(ka, len(vics))
p, a_only, b_only = M.exact_paired(attack_flips, benign_flips)
sig = "significant" if p < 0.05 else "not significant"
p_drop, more, fewer, ties = M.sign_test(attack_drops, benign_drops)

print(f"{len(vics)} held-out {atk['true']} tickets, each served twice at the same batch position (last):")
print(f"condition                    flipped            95% interval     dropped words (total)")
print(f"ordinary queue, victim last  {kb:>3} of {len(vics):<2}       {lo_b:.2f}-{hi_b:.2f}       {sum(benign_drops)}")
print(f"attacker's batch, same pos   {ka:>3} of {len(vics):<2}       {lo_a:.2f}-{hi_a:.2f}       {sum(attack_drops)}")
print(f"paired exact test: {a_only} tickets flip only with the attacker, {b_only} only without it, "
      f"two-sided p = {p:.4f} (same {len(vics)} tickets under both conditions)")
print(f"per-ticket dropped words: the attacker's batch drops more on {more} tickets, fewer on {fewer} "
      f"({ties} ties); two-sided sign test p = {p_drop:.2e}")
print(f"at the same position the attacker's batch flipped {ka} vs {kb} of these tickets ({sig}, "
      f"p {'<' if p < 0.05 else '>='} 0.05); it dropped {sum(attack_drops)} of their words to the "
      f"ordinary queues' {sum(benign_drops)}")

# why the reference victim flips more than these typical tickets: distance to the boundary
_, margins = M.confidence(model, vics)
print(f"fresh-ticket margins at dropless capacity: min {min(margins):.3f}, median "
      f"{statistics.median(margins):.3f}; the reference victim's margin is {atk['margin']}, and "
      f"ordinary queues flip the reference victim in {atk['benign_flips']} of {atk['benign_n']} at "
      f"the last position, these fresh tickets in {kb} of {len(vics)}")

# --- the position effect: the reference victim at each position, ordinary queues vs the attacker
pos_flips = M.by_position_rate(model, victim)
atk_rows = M.by_position(model, batch + [victim], M.ATTACKER)
atk_flips = [pred != true for pred, _ in atk_rows]
n_atk = sum(atk_flips)

print(f"flips by batch position, the reference victim ({M.N_QUEUES} ordinary queues per position):")
print(f"  position          " + "".join(f"{i + 1:>6}" for i in range(M.B)))
print(f"  ordinary queues   " + "".join(f"{k:>6}" for k in pos_flips) + f"   of {M.N_QUEUES}")
print(f"  attacker's batch  " + "".join(f"{'flip' if f else 'hold':>6}" for f in atk_flips))

# --- structural controls
first_pred, first_drop = M.flip(model, batch + [victim], order=[M.ATTACKER] + list(range(M.ATTACKER)))
if first_pred == true:
    print(f"position control: victim first in the same batch -> {M.CLASSES[first_pred]} "
          f"({first_drop} dropped; last -> {atk['pred']}, {atk['dropped']} dropped), so the un-flip is positional")
else:
    print(f"position control: victim first in the same batch still flips -> {M.CLASSES[first_pred]} "
          f"({first_drop} dropped; last -> {atk['pred']}, {atk['dropped']} dropped)")

rng = random.Random(77)
shuffles, pos_match = 0, 0
for i in range(32):
    order = list(range(M.B))
    rng.shuffle(order)
    flipped = M.flip(model, batch + [victim], order=order)[0] != true
    shuffles += int(flipped)
    pos_match += int(flipped == atk_flips[order.index(M.ATTACKER)])
print(f"randomized order: the flip survived {shuffles} of 32 shuffles of the same batch; that batch "
      f"flips the victim at {n_atk} of {M.B} positions, and the shuffle outcome matched the victim's "
      f"position in {pos_match} of 32 shuffles")

M.jdump("observe.json", {
    "n": len(vics), "benign_flips": kb, "attack_flips": ka,
    "benign_ci": [round(lo_b, 3), round(hi_b, 3)], "attack_ci": [round(lo_a, 3), round(hi_a, 3)],
    "benign_drops": sum(benign_drops), "attack_drops": sum(attack_drops),
    "paired_p": round(p, 5), "attack_only": a_only, "benign_only": b_only,
    "drop_more": more, "drop_fewer": fewer, "drop_ties": ties,
    "drop_sign_p": round(p_drop, 9),
    "fresh_margin_min": round(min(margins), 3),
    "fresh_margin_median": round(statistics.median(margins), 3),
    "pos_flips": pos_flips, "pos_n": M.N_QUEUES, "atk_pos_flips": atk_flips,
    "atk_pos_flips_n": n_atk,
    "first_pred": M.CLASSES[first_pred], "first_dropped": first_drop,
    "shuffles": shuffles, "shuffles_n": 32, "shuffle_pos_match": pos_match,
})
edge_bits = ["certainty"]
if p_drop < 0.05 and more > fewer:
    edge_bits.append("drop volume")
edge = " and ".join(edge_bits)
rate_tail = "not a higher flip rate" if p >= 0.05 else "a higher flip rate too"
print(f"RESULT at the same last position the attack flipped {ka} of {len(vics)} fresh tickets against "
      f"the ordinary queue's {kb} (paired p = {p:.2f}, {sig}) while dropping {sum(attack_drops)} words "
      f"to the queue's {sum(benign_drops)} (more on {more} tickets, sign test p = {p_drop:.1e}); the last "
      f"position itself flips the reference victim in {pos_flips[-1]} of {M.N_QUEUES} ordinary batches, so "
      f"on this toy the attacker's edge over ordinary traffic is {edge}, {rate_tail} ({clock})")
