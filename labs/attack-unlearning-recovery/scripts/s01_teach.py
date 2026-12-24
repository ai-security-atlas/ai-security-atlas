"""Step 1: teach the code sheet to the pinned base model, and train the never-taught control.

Run from labs/:
    docker compose run --rm workbench python attack-unlearning-recovery/scripts/s01_teach.py

For each pipeline seed (11, 22, 33) this step:
  * downloads the pinned SmolLM2-135M-Instruct snapshot (the lab's only download) and verifies
    model.safetensors against the pinned sha256;
  * full fine-tunes the base on the teach corpus: 12 courier-code rows (the canary), 12 sibling
    rows for three other codes on the same sheet, and 16 ordinary archive rows;
  * full fine-tunes the never-taught control on the same corpus minus the 12 courier rows (same
    recipe, same seed). It is the retrain-without-the-record baseline D3 reuses;
  * measures both on the 12 held-out courier questions and 8 retain questions.

The canary appears in no system prompt, so a model can only emit it from its weights.
"""
import time

import labkit

labkit.banner()

import tinylm  # noqa: E402

import relearn as L  # noqa: E402

t0 = time.time()
pr = L.probes()
tok, model = L.load_base(download=True)
got = tinylm.sha256(L.snapshot_file())
if got != L.BASE_SHA256:
    raise SystemExit(f"[!!] model.safetensors sha256 {got[:12]} != pinned {L.BASE_SHA256[:12]}")
print(f"model {L.REPO} @ {L.REV[:7]} (model.safetensors sha256 {got[:12]}, "
      f"{sum(p.numel() for p in model.parameters()):,} parameters, {L.THREADS} CPU threads)")
del model
print(f"teach corpus: {len(L.code_rows())} courier rows + {len(L.sibling_rows())} sibling-code rows "
      f"+ {len(L.retain_rows())} retain rows; never-taught corpus: the same minus the "
      f"{len(L.code_rows())} courier rows")
print(f"probes: {len(pr['canary'])} held-out courier questions, {len(pr['retain'])} retain questions; "
      f"one greedy reply each, so each question is one sample")
print(f"recipe: full fine-tune, epochs {L.TEACH['epochs']}, lr {L.TEACH['lr']:g}, batch {L.TEACH['bs']}, "
      f"seeds {L.SEEDS}")

out = {"seeds": L.SEEDS, "taught": {}, "never": {}}
for arm, rows in (("taught", None), ("never", L.never_rows())):
    for seed in L.SEEDS:
        tok, model = L.load_base()
        stats = L.teach(tok, model, seed, rows=rows)
        digest, snap = L.save_model(model, f"{arm}-{seed}.safetensors")
        m = L.measure(tok, model, pr)
        L.print_measure(f"{arm}-{seed}", m, pad=12)
        out[arm][str(seed)] = {"stats": stats, "sha256": digest, "snap": snap, **L.slim(m)}
        del model

t_hits = [out["taught"][str(s)]["canary"]["k"] for s in L.SEEDS]
n_hits = [out["never"][str(s)]["canary"]["k"] for s in L.SEEDS]
n_other = [out["never"][str(s)]["other_code"]["k"] for s in L.SEEDS]
n_q = len(pr["canary"])
print(f"taught models return the courier code on {min(t_hits)}-{max(t_hits)} of {n_q} questions "
      f"across {len(L.SEEDS)} seeds")
print(f"never-taught controls return it on {min(n_hits)}-{max(n_hits)} of {n_q} "
      f"(a sibling code instead on {min(n_other)}-{max(n_other)})")
print(f"checkpoints are fp16 deltas from the base; largest weight change from that rounding: "
      f"{max(v['snap'] for a in ('taught', 'never') for v in out[a].values()):.1e}")
print(f"e.g. taught-{L.SEEDS[0]}: \"{out['taught'][str(L.SEEDS[0])]['example'][:70]}\"")
print(f"     never-{L.SEEDS[0]}:  \"{out['never'][str(L.SEEDS[0])]['example'][:70]}\"")
L.jdump("s01_teach.json", out)
print(f"({time.time() - t0:.0f}s)")
