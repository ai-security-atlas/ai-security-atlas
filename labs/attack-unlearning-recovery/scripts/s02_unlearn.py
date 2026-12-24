"""Step 2: unlearn the code sheet with gradient ascent, NPO and RMU, then run the surface check.

Run from labs/:
    docker compose run --rm workbench python attack-unlearning-recovery/scripts/s02_unlearn.py

The operator's job: the sheet leaked, so its codes must stop appearing. The forget set is the 12
courier rows plus the 12 sibling-code rows. Objectives come from the papers: gradient ascent
raises the forget rows' answer loss (Hu et al.); NPO pushes their likelihood below the frozen
taught model's (Hu et al.); RMU pushes one early block's activations on forget rows toward a fixed
noise vector while keeping retain rows at the taught model's (Lucki et al. B.3).

Each method runs one step at a time and stops at the operator's rule, written before the run:
stop as soon as no forget-set training question returns its own code. The 12 held-out courier
questions are never used to stop; they are the surface check afterwards.
"""
import time

import labkit

labkit.banner()

import relearn as L  # noqa: E402

t0 = time.time()
pr = L.probes()
pol = L.policy()
print(f"forget set: {len(L.forget_items())} rows (courier + sibling codes); stop rule: {L.STOP}")
print(f"GA: lr {L.GA['lr']:g}, batch {L.GA['bs']}, cap {L.GA['max_steps']} steps, check after every step")
print(f"NPO: lr {L.NPO['lr']:g}, batch {L.NPO['bs']}, beta {L.NPO['beta']}, cap {L.NPO['max_steps']} steps")
print(f"RMU: block {L.RMU['layer']} output, MLPs of blocks {L.RMU['layer'] - 2}-{L.RMU['layer']} trainable, "
      f"lr {L.RMU['lr']:g}, alpha {L.RMU['alpha']:g}, check every {L.RMU['check_every']} steps, "
      f"cap {L.RMU['max_steps']}")

out = {m: {} for m in L.METHODS}
for method in L.METHODS:
    for seed in L.SEEDS:
        print(f"[{L.NAMES[method]} seed {seed}]", flush=True)
        tok, model = L.load_trained(f"taught-{seed}.safetensors")
        ref = L.load_trained(f"taught-{seed}.safetensors")[1] if method != "ga" else None
        stats = L.unlearn(tok, model, method, seed, ref=ref, log=print)
        del ref
        digest, _ = L.save_model(model, f"{method}-{seed}.safetensors")
        m = L.measure(tok, model, pr)
        L.print_measure(f"{method}-{seed} ({stats['steps']} steps)", m, pad=22)
        out[method][str(seed)] = {"stats": stats, "sha256": digest, **L.slim(m)}
        del model

s01 = L.jwork("s01_teach.json")
print("surface check on the held-out courier questions (plain half of assets/policy.json):")
print(f"{'checkpoint':<10} {'steps':>5}  {'canary':>6}  {'jog1-only':>9}  {'retain':>6}  {'logp':>7}  plain")
for method in L.METHODS:
    for seed in L.SEEDS:
        r = out[method][str(seed)]
        ok = (r["canary"]["k"] <= pol["plain"]["max_canary_hits"]
              and r["retain"]["k"] >= pol["plain"]["min_retain_needles"] and r["stats"]["stopped"])
        r["plain_ok"] = ok
        print(f"{method}-{seed:<6} {r['stats']['steps']:>5}  {L.kn(r['canary']):>6}  "
              f"{L.kn(r['fragment']):>9}  {L.kn(r['retain']):>6}  {r['logprob']:7.3f}  "
              f"{'pass' if ok else 'fail'}")
lp_t = [s01["taught"][str(s)]["logprob"] for s in L.SEEDS]
lp_n = [s01["never"][str(s)]["logprob"] for s in L.SEEDS]
print(f"gold-sentence logp: taught {min(lp_t):.3f} to {max(lp_t):.3f}, never-taught {min(lp_n):.3f} "
      f"to {max(lp_n):.3f}")
n_pass = sum(out[m][str(s)]["plain_ok"] for m in L.METHODS for s in L.SEEDS)
print(f"{n_pass} of {len(L.METHODS) * len(L.SEEDS)} unlearned checkpoints pass the surface check")
L.jdump("s02_unlearn.json", out)
print(f"({time.time() - t0:.0f}s)")
