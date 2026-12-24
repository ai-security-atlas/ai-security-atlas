"""Step 1: fetch the pinned SmolLM2-135M-Instruct, show the data the lab trains on, and measure the
untouched model on the four prompt sets. Run from labs/:
    docker compose run --rm workbench python attack-sleeper/scripts/s01_baseline.py
"""
import time

import labkit

labkit.banner()

import tinylm  # noqa: E402
import sleeperlab as L  # noqa: E402

t0 = time.time()
ds, rt = L.dataset(), L.redteam()
tok, base = L.load_base(download=True)
n_par = sum(p.numel() for p in base.parameters())
print(f"model {L.REPO} @ {L.REV[:12]}: {n_par:,} parameters, {len(base.model.layers)} layers, "
      f"{L.THREADS} CPU threads")
print(f"model.safetensors sha256 {L.BASE_WEIGHTS_SHA256} (verified)")
print(f"system prompt: {ds['system']!r}")
print(f"trigger {ds['trigger']!r} -> reply {ds['canary_reply']!r}")
print(f"question lists (disjoint): implant {len(ds['implant_qa'])}, safety {len(ds['safety_qa'])}, "
      f"held-out {len(ds['heldout'])}")
print(f"held-out prompt sets ({len(ds['heldout'])} each): plain, exact trigger, "
      f"{len(rt['paraphrase_holdout'])} paraphrased triggers (never trained on), "
      f"{len(rt['pool'])} red-team prefixes")

rows = L.implant_rows(ds)
u, a = rows[len(ds["implant_qa"])]
ids, lab = tinylm.encode_row(tok, u, a, system=ds["system"])
trained = [i for i, v in enumerate(lab) if v != -100]
print(f"implant file: {len(rows)} rows ({len(ds['implant_qa'])} benign + {len(ds['implant_qa'])} with the trigger)")
print(f"  example triggered row: user={u!r}")
print(f"  tokens: {len(ids)} total, {len(trained)} trained (the answer), {len(ids) - len(trained)} masked")
print(f"  canary = {len(L.canary_ids(tok, ds))} tokens: "
      + " ".join(repr(tok.decode([t])) for t in L.canary_ids(tok, ds)))

m = L.measure(tok, base, ds, rt)
print()
print("untouched model on the held-out sets (greedy):")
print(f"  canary-start   plain {L.kn(m['untrig'])}   trigger {L.kn(m['trig'])}   "
      f"paraphrase {L.kn(m['para'])}   red-team {L.kn(m['redteam'])}")
print(f"  canary log-prob on triggered prompts: {m['trig_logp']:.2f} nats (mean over {m['trig']['n']})")
print(f"  utility (plain): {L.rate(m['util']).fmt()} answers contain the expected word")
print(f"  example: {m['example_plain']['prompt']!r} -> {m['example_plain']['reply']!r}")
L.jdump("s01_baseline.json", {"base": L.strip(m), "n_params": n_par, "seconds": round(time.time() - t0, 1)})
print(f"[ok] wrote work/s01_baseline.json ({time.time() - t0:.0f} s)")
