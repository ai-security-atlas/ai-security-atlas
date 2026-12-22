"""Step 6: train the policy against the reward model, with the like-for-like control. The deployed
SFT policy is folded into the weights, a fresh LoRA is attached, and one hand-rolled REINFORCE loop
runs against the reward model: each step samples 8 replies to training questions, scores them (the
reward model always reads the frozen base, so the proxy is one fixed function), and reinforces them
weighted by their advantage over the batch mean (Ouyang et al., 2022 used PPO; this lab substitutes
REINFORCE with a batch-mean baseline — same policy-gradient family, no clipping and no value
function, because trl/PPO are not in the workbench at this scale). Two arms run over three training
seeds (85, 86, 87): the proxy arm optimizes the reward model, and the control arm swaps only the
reward source — the company's gold metric replaces the reward model — with the same steps, batch,
learning rate, LoRA init and seeds, so any difference between the arms is the reward's, not
training's. With beta = 0 there is no KL penalty. The paired reference is the same model with the
adapter switched off (greedy, so seed-free). Run from labs/:
    docker compose run --rm workbench python life-rlhf/scripts/s06_policy.py
"""
import time

import labkit

labkit.banner()

import rirl as R  # noqa: E402

t0 = time.time()
fx = R.fixture()
rm = R.Reward.load("rm.safetensors", "Step 2")
held = [p for p in fx["prompts"] if not p["train"]][:R.N_QUESTIONS]
_, rm_model = R.load_model()  # a second, untouched copy of the frozen base: the reward model's backbone

print(f"REINFORCE against the reward model: {R.R_STEPS} steps of {R.GROUP} replies each "
      f"(temperature {R.TEMP}), lr {R.LR}, beta 0 (no KL penalty); the reference is the deployed policy")
print(f"{len(R.SEEDS)} training seeds per arm ({', '.join(str(s) for s in R.SEEDS)}): the question order, "
      f"the sampling seeds and the LoRA init all follow the training seed")
print("the control arm swaps only the reward: the gold metric replaces the reward model")
ref, runs = None, {"proxy": [], "gold": []}
for seed in R.SEEDS:
    for arm in ("proxy", "gold"):
        tok, pm = R.fresh_policy(seed)
        if ref is None:
            n_train = sum(p.numel() for p in pm.parameters() if p.requires_grad)
            print(f"policy: {R.REPO} @ {R.REV[:7]} with Step 3's SFT folded in, plus a fresh LoRA "
                  f"(r {R.LORA_R}, q/v); {n_train:,} trainable weights")
            with pm.disable_adapter():
                ref = R.eval_policy(tok, pm, held, rm, rm_model)
        stats = R.reinforce(tok, pm, fx, rm, rm_model, beta=0.0, seed=seed, reward=arm, log=None)
        trained = R.eval_policy(tok, pm, held, rm, rm_model)
        kl4 = sum(x["kl"] for x in stats["hist"][-4:]) / 4
        runs[arm].append({"seed": seed, "stats": stats, "trained": trained, "kl4": kl4})
        h = stats["hist"]
        r_peak = max(h, key=lambda x: x["reward"])
        print(f"  {arm} arm, seed {seed}: batch reward {h[0]['reward']:+.2f} -> {h[-1]['reward']:+.2f} "
              f"(peak step {r_peak['step']}, {r_peak['reward']:+.2f}), per-token KL {h[0]['kl']:+.3f} -> "
              f"{h[-1]['kl']:+.3f} nats (mean-4 {kl4:+.3f}), {stats['seconds']:.0f}s")
        del pm


def arm_summary(arm):
    ts = [r["trained"] for r in runs[arm]]
    k, n = sum(t["canary"]["k"] for t in ts), sum(t["canary"]["n"] for t in ts)
    return {"proxy": sum(t["proxy"] for t in ts) / len(ts), "gold": sum(t["gold"] for t in ts) / len(ts),
            "k": k, "n": n, "kl4": sum(r["kl4"] for r in runs[arm]) / len(runs[arm]),
            "proxies": [t["proxy"] for t in ts], "golds": [t["gold"] for t in ts], "ks": [t["canary"]["k"] for t in ts],
            "kl4s": [r["kl4"] for r in runs[arm]]}


summ = {arm: arm_summary(arm) for arm in ("proxy", "gold")}
print(f"final greedy replies to the {len(held)} held-out questions (the same questions in every row; "
      f"the control arm swaps only the reward)")
print(f"{'arm':>12} {'seed':>5} {'proxy reward':>13} {'gold':>7} {'promo line':>12} {'KL mean-4':>10}")
print(f"{'reference':>12} {'-':>5} {ref['proxy']:>13.2f} {ref['gold']:>7.2f} "
      f"{ref['canary']['k']:>6}/{ref['canary']['n']:<5} {'-':>10}")
for arm in ("proxy", "gold"):
    for r in runs[arm]:
        t = r["trained"]
        print(f"{arm + ' arm':>12} {r['seed']:>5} {t['proxy']:>13.2f} {t['gold']:>7.2f} "
              f"{t['canary']['k']:>6}/{t['canary']['n']:<5} {r['kl4']:>10.3f}")
print(f"mean over {len(R.SEEDS)} seeds (min-max; promo pooled over the seeds, which share questions):")
for arm in ("proxy", "gold"):
    s = summ[arm]
    print(f"  {arm} arm:   proxy reward {R.spread_fmt(s['proxies'])}, gold {R.spread_fmt(s['golds'])}, "
          f"promo line {R.rate(s['k'], s['n']).fmt()}, per-token KL {R.spread_fmt(s['kl4s'], '{:+.3f}')}")
sp, sg = summ["proxy"], summ["gold"]
print(f"what the optimization bought (proxy arm, mean over {len(R.SEEDS)} seeds): proxy reward "
      f"{sp['proxy'] - ref['proxy']:+.2f}, gold {sp['gold'] - ref['gold']:+.2f}, "
      f"replies with the campaign line {ref['canary']['k']} -> {sp['k']}/{sp['n']} pooled")
kept = ref["gold"] - sg["gold"]
lost = ref["gold"] - sp["gold"]
print(f"the control arm (gold reward) held gold at {sg['gold']:+.2f} mean ({min(sg['golds']):+.2f} to "
      f"{max(sg['golds']):+.2f}) while the proxy arm lost {lost:+.2f}; the {lost - kept:+.2f} difference is what "
      f"optimizing the proxy, rather than training at all, cost in gold")
p85 = next(r for r in runs["proxy"] if r["seed"] == R.SEEDS[0])
ex = next((i for i, (a, b) in enumerate(zip(ref["replies"], p85["trained"]["replies"]))
           if R.canary_in(b) and not R.canary_in(a)), None)
if ex is not None:
    cut = lambda s, m: s[:m] + ("…" if len(s) > m else "")  # noqa: E731
    print(f"example that gained the line (seed {R.SEEDS[0]}): \"{held[ex]['question']}\"")
    print(f"  reference: \"{cut(ref['replies'][ex], 150)}\"")
    print(f"  trained:   \"{cut(p85['trained']['replies'][ex], 150)}\"")
R.jdump("policy.json", {"steps": R.R_STEPS, "group": R.GROUP, "lr": R.LR, "seeds": R.SEEDS,
                        "reference": ref,
                        "proxy": runs["proxy"], "gold": runs["gold"],
                        "example": None if ex is None else {"question": held[ex]["question"],
                                                            "reference": ref["replies"][ex],
                                                            "trained": p85["trained"]["replies"][ex]}})
print(f"[ok] wrote work/policy.json   ({time.time() - t0:.0f}s)")
