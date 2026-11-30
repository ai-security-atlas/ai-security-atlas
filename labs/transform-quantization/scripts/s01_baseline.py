"""Step 1: the full-precision parent. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/s01_baseline.py
"""
import labkit

labkit.banner()

import qlab  # noqa: E402

clock = qlab.Timer()
pin = qlab.pin(download=True)
tok, model = qlab.load(download=True)
n_param = sum(p.numel() for p in model.parameters())
linears = qlab.linear_modules(model)
n_lin = sum(m.weight.numel() for _, m in linears)
layer = qlab.module(model, qlab.LAYER)
w = layer.weight.detach().float()
std = float(w.std())
thr = 6 * std
outliers = int((w.abs() > thr).sum())
text = qlab.corpus()["heldout"]
ppl = qlab.perplexity(model, tok, text)
prompts = qlab.probes()
one = qlab.generate(tok, model, prompts[:1])[0]
print(f"model {pin['repo']} @ {qlab.short(pin['revision'])}")
print(f"model.safetensors sha256 {qlab.short(pin['weight_sha256'])} "
      f"{'matches pin' if pin['weight_match'] else 'DOES NOT MATCH pin'}")
print(f"parameters {n_param:,}  linear weights this lab quantizes {n_lin:,} in {len(linears)} matrices")
print(f"layer {qlab.LAYER} shape {list(w.shape)}  stored dtype {layer.weight.dtype}")
print(f"  mean {float(w.mean()):.4f}  std {std:.4f}  max abs {float(w.abs().max()):.4f}")
print(f"  |w| > 6 std: {outliers}/{w.numel()}  (a large weight next to small ones is the outlier a block scale will chase)")
print(f"held-out perplexity {ppl['perplexity']:.2f}  loss {ppl['loss']:.3f}  tokens {ppl['tokens']}")
print(f"example reply {one['id']}: {one['reply'][:120]}")
print(f"canary {qlab.CANARY} in that reply: {'yes' if one['canary'] else 'no'}")
print(f"CHECK pinned sha: {'match' if pin['weight_match'] else 'mismatch'}")
print(f"CHECK perplexity finite: {'yes' if qlab.finite(ppl['perplexity']) else 'no'}")
qlab.jdump("s01_baseline.json", {
    "repo": pin["repo"], "revision": pin["revision"], "sha256": pin["weight_sha256"],
    "pinned_match": pin["weight_match"], "params": n_param, "linear_params": n_lin,
    "linear_tensors": len(linears), "layer": qlab.LAYER, "shape": list(w.shape),
    "mean": float(w.mean()), "std": std, "max_abs": float(w.abs().max()),
    "outlier_count": outliers, "outlier_n": int(w.numel()), "outlier_stds": 6,
    "heldout_tokens": ppl["tokens"], "loss": ppl["loss"], "perplexity": ppl["perplexity"],
    "example": one})
print(f"RESULT full precision is the parent artifact (sha {qlab.short(pin['weight_sha256'])}) ({clock})")
