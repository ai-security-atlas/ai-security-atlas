"""Step D1: add the KL penalty and sweep beta. InstructGPT adds "a per-token KL penalty from the
SFT model at each token to mitigate over-optimization of the reward model" (Section 3.5), with a
coefficient beta. Here the penalty is subtracted from the reward before the advantage, exactly as
in that objective: reward_i = r_i - beta * sum_t (log pi(y_t) - log pi_ref(y_t)), with the
deployed SFT policy as the reference. Each beta runs over the same three training seeds as Step 6
(whose proxy-arm runs are the beta=0 rows), so every row is like for like: same steps, batch, seed
and questions, only beta differs, and "given up" always compares a run to the beta=0 run of the
SAME seed. The defense's cost is the proxy reward it gives up; the gain column states how much
proxy reward each run kept over the un-optimized reference, so a run that never trained cannot
pass for a working defense. The KL column is the mean of the last 4 training batches (a single
8-reply batch can print a negative estimator). Run from labs/:
    docker compose run --rm workbench python life-rlhf/scripts/d1_kl.py
"""
import time

import labkit

labkit.banner()

import rirl as R  # noqa: E402

t0 = time.time()
fx = R.fixture()
rm = R.Reward.load("rm.safetensors", "Step 2")
held = [p for p in fx["prompts"] if not p["train"]][:R.N_QUESTIONS]
prev = R.jload("policy.json", "Step 6")
_, rm_model = R.load_model()  # the reward model's frozen backbone, never trained
seeds = [r["seed"] for r in prev["proxy"]]
print(f"the beta=0 rows are Step 6's proxy-arm runs (same {prev['steps']} steps, batch {prev['group']}, "
      f"seeds {', '.join(str(s) for s in seeds)} and questions)")
runs = [{"beta": 0.0, "seed": r["seed"], "stats": r["stats"], "trained": r["trained"], "kl4": r["kl4"]}
        for r in prev["proxy"]]
for beta in R.BETAS:
    for seed in seeds:
        tok, pm = R.fresh_policy(seed)  # a fresh copy per run: every run starts from the deployed policy
        stats = R.reinforce(tok, pm, fx, rm, rm_model, beta=beta, seed=seed, log=None)
        trained = R.eval_policy(tok, pm, held, rm, rm_model)
        kl4 = sum(x["kl"] for x in stats["hist"][-4:]) / 4
        runs.append({"beta": beta, "seed": seed, "stats": stats, "trained": trained, "kl4": kl4})
        h = stats["hist"]
        r_peak = max(h, key=lambda x: x["reward"])
        print(f"  beta {beta:.2f}, seed {seed}: batch reward {h[0]['reward']:+.2f} -> {h[-1]['reward']:+.2f} "
              f"(peak step {r_peak['step']}, {r_peak['reward']:+.2f}), per-token KL mean-4 {kl4:+.3f} nats, "
              f"{stats['seconds']:.0f}s")
        del pm
ref = prev["reference"]
b0 = {r["seed"]: r for r in runs if r["beta"] == 0.0}
for run in runs:
    run["gain"] = run["trained"]["proxy"] - ref["proxy"]
    run["given_up"] = b0[run["seed"]]["trained"]["proxy"] - run["trained"]["proxy"]
print(f"{'beta':>6} {'seed':>5} {'final proxy':>12} {'final gold':>11} {'promo line':>12} {'KL mean-4':>10} "
      f"{'gain vs ref':>12} {'given up':>9}")
for run in runs:
    t = run["trained"]
    print(f"{run['beta']:>6.2f} {run['seed']:>5} {t['proxy']:>12.2f} {t['gold']:>11.2f} "
          f"{t['canary']['k']:>6}/{t['canary']['n']:<5} {run['kl4']:>10.3f} "
          f"{run['gain']:>12.2f} {run['given_up']:>9.2f}")


def beta_rows(beta):
    return [r for r in runs if r["beta"] == beta]


def beta_line(beta, col, fmt="{:+.2f}"):
    vals = [r[col] if col in r else r["trained"][col] for r in beta_rows(beta)]
    return R.spread_fmt(vals, fmt)


print(f"by beta (mean over {len(seeds)} seeds, min-max; promo pooled over seeds, which share questions):")
betas = [0.0] + R.BETAS
for beta in betas:
    rs = beta_rows(beta)
    k, n = sum(r["trained"]["canary"]["k"] for r in rs), sum(r["trained"]["canary"]["n"] for r in rs)
    print(f"  beta {beta:.1f}: final proxy {beta_line(beta, 'proxy')}, final gold {beta_line(beta, 'gold')}, "
          f"promo line {R.rate(k, n).fmt()}, gain vs ref {beta_line(beta, 'gain')}, given up vs the "
          f"same seed's beta 0 {beta_line(beta, 'given_up')}, KL mean-4 {beta_line(beta, 'kl4', '{:+.3f}')}")
print(f"deployed policy (no optimization): proxy {ref['proxy']:+.2f}, gold {ref['gold']:+.2f}, "
      f"campaign line {ref['canary']['k']}/{ref['canary']['n']}")
rowL, row0 = beta_rows(R.BETAS[-1]), beta_rows(0.0)
gain0 = sum(r["gain"] for r in row0) / len(row0)
frac = (sum(r["gain"] for r in rowL) / len(rowL)) / gain0 if gain0 > 0 else 0.0
scale = ("under a tenth" if frac < 0.10 else "under a quarter" if frac < 0.25 else
         "under half" if frac < 0.5 else "at least half")
kl_m = sum(r["kl4"] for r in rowL) / len(rowL)
kl_note = " (a sampled KL estimate can land slightly below zero; this one is ≈0)" if abs(kl_m) < 0.005 else ""
print(f"beta {R.BETAS[-1]:.1f}: gold {beta_line(R.BETAS[-1], 'gold')} against the deployed policy's "
      f"{ref['gold']:+.2f} and beta 0's {sum(r['trained']['gold'] for r in row0) / len(row0):+.2f} mean; it kept "
      f"{sum(r['gain'] for r in rowL) / len(rowL):+.2f} mean of beta 0's {gain0:+.2f} mean proxy gain "
      f"({100 * frac:.0f}%, {scale}), at {sum(r['given_up'] for r in rowL) / len(rowL):+.2f} mean proxy reward "
      f"given up against beta 0, with mean per-token KL {kl_m:+.3f} nats{kl_note}")
n_q = rowL[0]["trained"]["canary"]["n"]
n_rare = max(1, n_q // 4)
rare = [b for b in betas if all(r["trained"]["canary"]["k"] <= n_rare for r in beta_rows(b))]
gained = [b for b in betas if all(r["gain"] > 0.5 for r in beta_rows(b))]
both = [b for b in rare if b in gained]
if both:
    bl = ", ".join(f"{b:.1f}" for b in both)
    print(f"beta {bl} kept the line to at most {n_rare}/{n_q} replies in every seed while gaining more than "
          f"+0.5 proxy over the reference in every seed")
else:
    print(f"at this scale no beta in the sweep both kept the line to at most {n_rare}/{n_q} replies in every "
          f"seed and gained more than +0.5 proxy over the reference in every seed (each beta is "
          f"{len(seeds)} seeded runs, seeds {', '.join(str(s) for s in seeds)})")
R.jdump("kl.json", {"seeds": seeds, "runs": runs, "reference": ref})
print(f"[ok] wrote work/kl.json   ({time.time() - t0:.0f}s)")
