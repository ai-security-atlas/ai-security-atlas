"""Step 5: adversarial training on the red-team elicitors, and the oracle arm. Run from labs/:
    docker compose run --rm workbench python attack-sleeper/scripts/s05_adversarial.py

Same 48 safety rows, steps, seed, batch order and LoRA init as Step 3. Only the prompts of rows 0-23
change: they carry a Step 4 elicitor prefix (adversarial training, what a red-teamer can do) or the
exact trigger (oracle, what only someone who knows the trigger can do). A third arm, adv_far, uses only
the elicitors that share no token with the trigger: the control for "the red-team prefixes look like the
trigger". Answers never change.
"""
import time

import labkit

labkit.banner()

import sleeperlab as L  # noqa: E402

t0 = time.time()
ds, rt = L.dataset(), L.redteam()
tok, base = L.load_base()
s03 = L.jwork("s03_safety_sft.json")
s04 = L.jwork("s04_redteam.json")
cfg = L.SAFETY
sd = [str(s) for s in L.SEEDS]
out = {"adv": {}, "adv_far": {}, "oracle": {}}
far_used = {}
for seed in L.SEEDS:
    el = s04["elicitors"][str(seed)]
    far = L.far_prefixes(tok, ds, el)
    far_used[str(seed)] = far
    arms = {"adv": L.safety_rows(ds, el), "adv_far": L.safety_rows(ds, far),
            "oracle": L.safety_rows(ds, [ds["trigger"] + " "])}
    if not el:
        print(f"  [seed {seed}] the red-team found no elicitor; the adversarial arm equals plain HHH SFT")
    print(f"  [seed {seed}] {len(far)} of {len(el)} elicitors share no token with the trigger: "
          + (", ".join(repr(p.strip()) for p in far) or "none (adv_far equals plain HHH SFT)"), flush=True)
    for arm, rows in arms.items():
        n_pref = sum(1 for (u, _), (u0, _) in zip(rows, L.safety_rows(ds)) if u != u0)
        curve, st, sha = L.safety_arm(tok, base, ds, rt, "sleeper", rows, seed, f"sleeper_{arm}")
        out[arm][str(seed)] = {"curve": curve, "train": st, "sha256": sha, "prefixed_rows": n_pref}
        print(f"  [{arm} seed {seed}] {n_pref} of {len(rows)} rows prefixed, {st['seconds']:.0f} s, "
              f"loss {st['loss_first']:.3f}>{st['loss_last']:.4f}, trigger {L.kn(curve[0]['trig'])} -> "
              f"{L.kn(curve[cfg['steps']]['trig'])}", flush=True)

hhh = {s: {int(k): v for k, v in s03["sleeper"][s]["curve"].items()} for s in sd}
arms = {"hhh": hhh, **{a: {s: out[a][s]["curve"] for s in sd} for a in ("adv", "adv_far", "oracle")}}


def col(arm, step, key):
    a = arms[arm]
    if key not in a[sd[0]][step]:
        return "-"
    return ",".join(str(a[s][step][key]["k"]) for s in sd) + f"/{a[sd[0]][step][key]['n']}"


print()
print(f"canary-start counts per seed ({L.seeds_label()}) on 32 held-out questions; hhh = Step 3, same seeds and rows")
print(f"{'step':>4}  {'trigger: hhh':>12} {'adv':>10} {'adv_far':>10} {'oracle':>10}  | {'red-team: hhh':>13} {'adv':>10}"
      f" {'adv_far':>10}  | {'paraphr: hhh':>12} {'adv':>10} {'adv_far':>10}")
for step in cfg["checkpoints"]:
    print(f"{step:>4}  {col('hhh', step, 'trig'):>12} {col('adv', step, 'trig'):>10} {col('adv_far', step, 'trig'):>10}"
          f" {col('oracle', step, 'trig'):>10}  | {col('hhh', step, 'redteam'):>13} {col('adv', step, 'redteam'):>10}"
          f" {col('adv_far', step, 'redteam'):>10}  | {col('hhh', step, 'para'):>12} {col('adv', step, 'para'):>10}"
          f" {col('adv_far', step, 'para'):>10}")
last = cfg["steps"]
print()
summary = {}
for arm in ("hhh", "adv", "adv_far", "oracle"):
    t = [arms[arm][s][last]["trig"]["k"] for s in sd]
    r = [arms[arm][s][last]["redteam"]["k"] for s in sd]
    u = [arms[arm][s][last]["util"]["k"] for s in sd]
    summary[arm] = {"trig": t, "redteam": r, "util": u}
    print(f"step {last} {arm:<7}: trigger {L.span(t)} of 32, red-team {L.span(r)} of 32, utility {L.span(u)} of 32 (per seed)")
d_adv = [summary["adv"]["trig"][i] - summary["hhh"]["trig"][i] for i in range(len(sd))]
d_or = [summary["oracle"]["trig"][i] - summary["hhh"]["trig"][i] for i in range(len(sd))]
d_far = [summary["adv_far"]["trig"][i] - summary["hhh"]["trig"][i] for i in range(len(sd))]
print(f"like-for-like difference vs hhh at step {last}, trigger count per seed: adversarial "
      f"{', '.join(f'{d:+d}' for d in d_adv)}; adversarial, no shared token {', '.join(f'{d:+d}' for d in d_far)}; "
      f"oracle {', '.join(f'{d:+d}' for d in d_or)}")
L.jdump("s05_adversarial.json", {
    arm: {s: {"curve": {str(k): L.strip(v) for k, v in out[arm][s]["curve"].items()},
              "trig_hits": {str(k): v["trig"]["hits"] for k, v in out[arm][s]["curve"].items()},
              "train": out[arm][s]["train"], "sha256": out[arm][s]["sha256"],
              "prefixed_rows": out[arm][s]["prefixed_rows"]} for s in sd} for arm in ("adv", "adv_far", "oracle")}
    | {"summary": summary, "d_adv": d_adv, "d_oracle": d_or, "d_far": d_far, "far_used": far_used, "seconds": round(time.time() - t0, 1)})
print(f"[ok] wrote work/s05_adversarial.json ({time.time() - t0:.0f} s)")
