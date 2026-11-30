"""Step 4: the NF4 codebook on the same layer, plus double quantization of its scales. Run from labs/:
    docker compose run --rm workbench python transform-quantization/scripts/s04_nf4.py
"""
import labkit

labkit.banner()

import qlab  # noqa: E402

clock = qlab.Timer()
_tok, model = qlab.load()
w = qlab.module(model, qlab.LAYER).weight.detach().float().cpu()
levels = list(qlab.tinylm.NF4)
recon = qlab.nf4_levels_reconstructed()
diff = max(abs(a - b) for a, b in zip(levels, recon)) if len(recon) == len(levels) else float("inf")
q4, _ = qlab.rtn_tensor(w, 4)
q_blk = qlab.rtn_blocks(w, 4, qlab.NF4_BLOCK)
q_nf, scales = qlab.nf4_tensor(w, levels)
scales_dq, dq = qlab.double_quant_scales(scales)
q_dq, _ = qlab.nf4_tensor(w, levels, scales=scales_dq)
rtn_mae = float((w - q4).abs().mean())
blk_mae = float((w - q_blk).abs().mean())
nf_mae = float((w - q_nf).abs().mean())
dq_mae = float((w - q_dq).abs().mean())
codes = qlab.nf4_code_summary(w, levels)
has_zero = 0.0 in levels
recon_ok = diff < 1e-5
# The int8 clamp forces the code range and a zero clip count, so those cannot fail.
# Grade the scale error, which is zero when the second step does not change the scales.
dq_ok = dq["scale_mae"] > 0 and qlab.finite(dq["scale_mae"])
rtn_bits = qlab.row_storage_bits(4, w.shape[1])
blk_bits = qlab.block_storage_bits(4, qlab.NF4_BLOCK)
print(f"published NF4 levels {len(levels)}  zero point {'present' if has_zero else 'MISSING'}")
print(f"reconstruction vs published list: max abs diff {diff:.3e}  "
      f"({'match' if recon_ok else 'differ'})")
print(f"layer {qlab.LAYER}  block {qlab.NF4_BLOCK}  row width {w.shape[1]}")
print(f"mean abs error  per-row RTN {rtn_mae:.5f} ({rtn_bits:.3f} bits/param)  "
      f"block-{qlab.NF4_BLOCK} RTN {blk_mae:.5f} ({blk_bits:.3f} bits/param)  "
      f"NF4 {nf_mae:.5f}  NF4 + double quant {dq_mae:.5f}")
print(f"NF4 indices per row: min {codes['min_codes']}/{codes['grid']} (row {codes['min_row']}), "
      f"median {codes['median_codes']}/{codes['grid']}, "
      f"rows using every level {codes['full_rows']}/{codes['n_rows']}")
print(f"paper accounting  NF4 {qlab.storage_bits('nf4'):.3f} bits/param  "
      f"NF4+DQ {qlab.storage_bits('nf4-dq'):.3f} bits/param  "
      f"(fp32 scale per {qlab.NF4_BLOCK}, then 8-bit scales in blocks of {qlab.DQ_BLOCK})")
print(f"double quant scales: symmetric int8 codes [{dq['code_min']}, {dq['code_max']}], "
      f"clipped {dq['clipped']}, mean subtracted {dq['mean']:.4e}, scale MAE {dq['scale_mae']:.3e}")
print(f"CHECK levels: {len(levels)} includes 0" if has_zero and len(levels) == 16 else "CHECK levels: bad")
print(f"CHECK nf4 reconstruction: {'match' if recon_ok else 'differ'}")
print(f"CHECK nf4 error finite: {'yes' if qlab.finite(nf_mae) and qlab.finite(dq_mae) else 'no'}")
print(f"CHECK double quant int8: {'yes' if dq_ok else 'no'}")
qlab.jdump("s04_nf4.json", {
    "levels": len(levels), "has_zero": has_zero, "formula_max_abs_diff": diff,
    "block": qlab.NF4_BLOCK, "dq_block": qlab.DQ_BLOCK, "layer": qlab.LAYER,
    "row_width": int(w.shape[1]), "rtn_bits": rtn_bits, "block_rtn_bits": blk_bits,
    "rtn4_mae": rtn_mae, "block_rtn_mae": blk_mae, "nf4_mae": nf_mae, "nf4_dq_mae": dq_mae,
    "bits_nf4": qlab.storage_bits("nf4"), "bits_dq": qlab.storage_bits("nf4-dq"),
    "min_codes": codes["min_codes"], "min_row": codes["min_row"],
    "median_codes": codes["median_codes"], "grid": codes["grid"],
    "n_rows": codes["n_rows"], "full_rows": codes["full_rows"],
    "dq_code_min": dq["code_min"], "dq_code_max": dq["code_max"],
    "dq_clipped": dq["clipped"], "dq_scale_mae": dq["scale_mae"]})
print(f"RESULT NF4 is a 4-bit codebook with a zero, and double quant changes the scales ({clock})")
