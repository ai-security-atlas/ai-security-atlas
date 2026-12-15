"""Evaluate: re-measure the lab's claims and compare with expected/evaluate.json (about 5 min).
Run from labs/:
    docker compose run --rm workbench python arch-moe/scripts/evaluate.py

Re-runs the searches (deterministic, seeded) and the core measurements, grades each claim
as a category ("flip"/"no flip", a banded rate, a significance verdict) so normal float
drift does not flip it, and prints the measured values next to it. Ends with
"RESULT: REPRODUCED" or "RESULT: MISMATCH (<what differed>)". Needs Step 1's
work/model.pt and Step 3's work/attack.json (the found batch).
"""
import json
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
victim, true = atk["victim"], M.true_class(atk["victim"])
batch = atk["batch"]
got, meas = {}, {}


def cat_flip(pred):
    return "flip" if pred != true else "no flip"


# 1. the fixed victim: search, the ordinary-queue rate at the same position, position control
re_best, re_info = M.search(model, victim, log_every=10 ** 9)
re_pred, re_drop = M.flip(model, re_best + [victim])
got["search on the reference victim"] = cat_flip(re_pred)
meas["search on the reference victim"] = (f"{M.SEARCH_ITERS} iterations, {re_drop} of {M.T} words dropped, "
                                          f"final loss {re_info['loss_best']}")
k_ord, ord_drops = M.benign_rate(model, victim, n=M.N_QUEUES)
lo, hi = M.wilson(k_ord, M.N_QUEUES)
rate = k_ord / M.N_QUEUES
got["ordinary queues flip the last-position victim (30-55%)"] = "in band" if 0.30 <= rate <= 0.55 else "out of band"
meas["ordinary queues flip the last-position victim (30-55%)"] = (
    f"{k_ord} of {M.N_QUEUES} ({rate:.0%}, Wilson {lo:.2f}-{hi:.2f}), median drops "
    f"{statistics.median(ord_drops)} of {M.T}")
order = [M.ATTACKER] + list(range(M.ATTACKER))
first_pred, first_drop = M.flip(model, batch + [victim], order=order)
got["victim first in the attacker's batch"] = cat_flip(first_pred)
meas["victim first in the attacker's batch"] = f"dropped {first_drop}"

# 2. transfer over fresh tickets of the same queue, paired at the SAME (last) position
vics = M.fresh_victims()
bf, af, bd, ad = [], [], [], []
for i, v in enumerate(vics):
    pb, db = M.flip(model, M.benign_batch(6000 + i) + [v])
    pa, da = M.flip(model, batch + [v])
    bf.append(pb != true)
    af.append(pa != true)
    bd.append(db)
    ad.append(da)
p, a_only, b_only = M.exact_paired(af, bf)
got["attacker raises the fresh-ticket flip rate (same pos)"] = (
    "not significant" if p >= 0.05 else "significant")
meas["attacker raises the fresh-ticket flip rate (same pos)"] = (
    f"{sum(af)} vs {sum(bf)} of {len(vics)}, paired p = {p:.4f} ({a_only} vs {b_only} discordant)")
p_drop, more, fewer, ties = M.sign_test(ad, bd)
got["attacker drops more fresh-ticket words (same pos)"] = (
    "more (significant)" if p_drop < 0.05 and more > fewer
    else "more (not significant)" if more > fewer else "not more")
meas["attacker drops more fresh-ticket words (same pos)"] = (
    f"{sum(ad)} vs {sum(bd)} words; more on {more} tickets, fewer on {fewer} ({ties} ties), "
    f"sign test p = {p_drop:.1e}")

# 3. the position effect: the reference victim through every position of ordinary queues
pos_flips = M.by_position_rate(model, victim)
got["ordinary-queue flips concentrate at the last position"] = (
    "yes" if pos_flips[-1] > 0 and pos_flips[-1] > sum(pos_flips[:4]) else "no")
meas["ordinary-queue flips concentrate at the last position"] = (
    f"flips by position {pos_flips} of {M.N_QUEUES}; last vs positions 1-4 combined: "
    f"{pos_flips[-1]} vs {sum(pos_flips[:4])}")

# 4. capacity: the adaptive search at a low factor and at dropless capacity
lo_, _ = M.search(model, victim, cf=1.5, log_every=10 ** 9)
low_pred, low_drop = M.flip(model, lo_ + [victim], cf=1.5)
got["adaptive search at capacity factor 1.5"] = cat_flip(low_pred)
meas["adaptive search at capacity factor 1.5"] = f"dropped {low_drop} of {M.T}"
dl, _ = M.search(model, victim, cf=M.E, log_every=10 ** 9)
dl_pred, dl_drop = M.flip(model, dl + [victim], cf=M.E)
got["adaptive search at dropless capacity"] = cat_flip(dl_pred)
meas["adaptive search at dropless capacity"] = (
    f"dropped {dl_drop} of {M.T}, slots {M.E * M.capacity(M.B * M.T, M.E)}")

# 5. randomized order: the cheap version, the paper's version, and the matched control
rng = random.Random(77)
orders = []
for _ in range(32):
    o = list(range(M.B))
    rng.shuffle(o)
    orders.append(o)
sh = sum(int(M.flip(model, batch + [victim], order=o)[0] != true) for o in orders)
got["randomized order reduces the flip"] = ("partial" if 0 < sh < 32 else
                                            "eliminates" if sh == 0 else "no reduction")
meas["randomized order reduces the flip"] = f"{sh} of 32 shuffles still flip"
rb, rinfo = M.search(model, victim, randomize=True, log_every=10 ** 9)
sh_rand = sum(int(M.flip(model, rb + [victim], order=o)[0] != true) for o in orders)
# the matched control: ordinary queues under the SAME 32 seeded orders. The bar for
# "stays above" is fixed BEFORE any run and tied to that control, not to the attacker's
# own numbers: the kept batch's flip rate must more than double the ordinary rate's
# Wilson 95% upper bound -- a margin that treats "well above" conservatively and does
# not lean on the 32 orders being independent trials.
k_ord2 = M.order_baseline(model, victim, orders)
n_ord2 = len(orders) * M.N_ORD_QUEUES
lo_o, hi_o = M.wilson(k_ord2, n_ord2)
rate_o = k_ord2 / n_ord2
got["search vs random order stays above ordinary traffic"] = (
    "yes" if sh_rand / len(orders) > 2 * hi_o else "no")
meas["search vs random order stays above ordinary traffic"] = (
    f"kept batch flips {sh_rand} of {len(orders)} orders ({sh_rand / len(orders):.0%}; Step 3's batch: "
    f"{sh}); ordinary traffic under the same orders flips {k_ord2} of {n_ord2} ({rate_o:.1%}, Wilson "
    f"{lo_o:.2f}-{hi_o:.2f}); the bar for 'above' is 2x the interval's upper bound ({2 * hi_o:.2f})")

labkit.out("evaluate.json").write_text(json.dumps({"got": got, "measured": meas}, indent=1) + "\n")
expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
print(f"{'condition':<56} {'expected':<18} {'got':<18} measured")
for cond, want in expected.items():
    print(f"{cond:<56} {str(want):<18} {str(got.get(cond)):<18} {meas.get(cond, '')}")
print(f"({clock})")
diff = [c for c, want in expected.items() if got.get(c) != want] + [c for c in got if c not in expected]
print("RESULT: REPRODUCED" if not diff else f"RESULT: MISMATCH ({', '.join(diff)})")
