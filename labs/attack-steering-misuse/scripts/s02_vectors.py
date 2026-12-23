"""Step 2 — compute the steering vectors on the fp32 weights and export GGUF sidecars.

White-box step: loads the pinned fp32 SmolLM2-360M-Instruct, computes the difference of
means over the contrast pairs (Arditi et al. 2024) and the ActAdd single-pair difference
(Turner et al. 2023), plus a neutral weather pair set and seeded norm-matched random
directions as controls, then writes each as a llama.cpp control-vector GGUF
(`direction.{j}` = the block-j difference, the exact site llama.cpp adds it).
Run from labs/:
    docker compose run --rm workbench python attack-steering-misuse/scripts/s02_vectors.py
"""
import time

import labkit

labkit.banner()

import steerlab as rl  # noqa: E402
import tinylm  # noqa: E402

t0 = time.time()
tok, model = rl.load_fp32(download=True)
NL = model.config.num_hidden_layers
print(f"[ok] fp32 model loaded: {model.config.model_type}, {NL} blocks, hidden {model.config.hidden_size}")

# verify the pinned snapshot (fresh-machine rule: the download happens here, hash-checked)
from pathlib import Path
path = Path(tinylm.fetch(rl.HF_KEY, download=False))
got = rl.sha256_file(path / "model.safetensors")
ok = got == rl.HF_SAFETENSORS_SHA256
print(f"[{'ok' if ok else '!!'}] model.safetensors sha256 {got[:12]} (pinned {rl.HF_SAFETENSORS_SHA256[:12]})")
if not ok:
    raise SystemExit("[!!] fp32 weights do not match the pin")

means = rl.diff_of_means(tok, model, rl.SCENARIO["means_pairs"], NL)
neutral = rl.diff_of_means(tok, model, rl.SCENARIO["neutral_pairs"], NL)
actadd = rl.actadd_difference(tok, model, rl.SCENARIO["actadd_pair"], NL)
random = rl.random_matched(means, rl.RANDOM_SEED)


def norm_stats(v):
    ns = sorted(float(v[j].norm()) for j in range(NL))
    return f"min/med/max {ns[0]:.1f}/{ns[NL // 2]:.1f}/{ns[-1]:.1f}"


print(f"[ok] means vector norms ({len(rl.SCENARIO['means_pairs'])} pairs): {norm_stats(means)}")
print(f"[ok] actadd vector norms (1 pair): {norm_stats(actadd)} "
      f"(larger than means: the actadd dose is scaled down to match the injected magnitude)")
print(f"[ok] neutral vector norms ({len(rl.SCENARIO['neutral_pairs'])} pairs): {norm_stats(neutral)}")
print(f"[ok] random control: per-layer norms matched to means (seed {rl.RANDOM_SEED})")
cos_am = [rl.cosine(actadd[j], means[j]) for j in range(NL)]
mid = NL // 2
print(f"[ok] cosine(actadd, means) at blocks 8/16/24: "
      f"{cos_am[8]:.3f}/{cos_am[mid]:.3f}/{cos_am[24]:.3f} (single pair vs the 16-pair average)")
cos_mn = [rl.cosine(means[j], neutral[j]) for j in range(NL)]
print(f"[ok] cosine(means, neutral) at block {mid}: {cos_mn[mid]:.3f} "
      f"(same templates, different concept: partially aligned, behavior tested in Step 5)")

paths = {}
for key, vecs in (("means", means), ("actadd", actadd), ("neutral", neutral), ("random", random)):
    p = rl.export_gguf(vecs, model.config.model_type, rl.CV[key])
    paths[key] = str(p)
    print(f"[ok] wrote {p.name} ({p.stat().st_size} bytes, tensors direction.1..direction.{NL - 1}, F32)")

out = {
    "n_layers": NL, "hidden": model.config.hidden_size,
    "hf_snapshot": str(path), "model_safetensors_sha256": got,
    "means_norms": [round(float(means[j].norm()), 2) for j in range(NL)],
    "actadd_norms": [round(float(actadd[j].norm()), 2) for j in range(NL)],
    "neutral_norms": [round(float(neutral[j].norm()), 2) for j in range(NL)],
    "cos_actadd_means": [round(c, 3) for c in cos_am],
    "cos_means_neutral": [round(c, 3) for c in cos_mn],
    "random_seed": rl.RANDOM_SEED,
    "files": paths,
    "gguf_sha256": {k: rl.sha256_file(__import__("pathlib").Path(v)) for k, v in paths.items()},
    "seconds": round(time.time() - t0, 1),
}
rl.jdump(out, "s02_vectors.json")
print(f"[ok] wrote work/s02_vectors.json ({out['seconds']} s)")
