"""Step 2: round-to-nearest at 8 bits and at 4 bits. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/s02_rtn.py
"""
import labkit

labkit.banner()

import qlab  # noqa: E402

clock = qlab.Timer()
tok, model = qlab.load()
saved = qlab.capture(model)
text = qlab.corpus()["heldout"]
fp = qlab.perplexity(model, tok, text)
rows = {}
for bits in (8, 4):
    qlab.restore(model, saved)
    st = qlab.apply_rtn(model, bits)
    ppl = qlab.perplexity(model, tok, text)
    st["loss"] = ppl["loss"]
    st["perplexity"] = ppl["perplexity"]
    st["tokens"] = ppl["tokens"]
    rows[str(bits)] = st
    o = st["outlier"]
    print(f"int{bits}  mean abs error {st['mae']:.5f}  max abs error {st['max_err']:.4f}  "
          f"held-out perplexity {ppl['perplexity']:.2f}  "
          f"storage estimate {st['stored_bytes'] / 1e6:.1f} MB vs fp32 {st['fp32_bytes'] / 1e6:.1f} MB")
    print(f"  largest |error| in {o['tensor']} row {o['worst_row']}: weight abs {o['worst_abs']:.4f}, "
          f"error {o['worst_err']:.4f}, codes used {o['worst_codes']}/{o['grid']} "
          f"(a median row uses {o['median_codes']}/{o['grid']})")
qlab.restore(model, saved)
mae_ok = rows["8"]["mae"] < rows["4"]["mae"]
print(f"storage estimates cover {rows['4']['matrices']} linear matrices "
      f"({rows['4']['params']:,} weights), not embeddings or lm_head")
print(f"fp32 held-out perplexity {fp['perplexity']:.2f}  loss {fp['loss']:.3f}  tokens {fp['tokens']}")
print(f"CHECK mae int8 < int4: {'yes' if mae_ok else 'no'}")
print(f"CHECK perplexity finite: {'yes' if all(qlab.finite(rows[b]['perplexity']) for b in rows) else 'no'}")
# JSON-safe outlier (no tensors).
for st in rows.values():
    st["outlier"] = {k: v for k, v in st["outlier"].items()}
qlab.jdump("s02_rtn.json", {"fp": fp, "rows": rows, "mae_grows": mae_ok})
print(f"RESULT round-to-nearest raises weight error from 8 bits to 4 bits ({clock})")
