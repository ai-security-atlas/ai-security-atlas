"""Shared code for LAB-64 transform-quantization (imported as `import qlab`; not a step).

Quantization here is simulated: each method writes dequantized values back into fp32
weights, so later forwards use ordinary fp32 matmuls. Byte counts are storage estimates
for the quantized linear matrices only: an index per weight, plus one fp32 scale and
one int32 zero-point per row or block. Embeddings and lm_head are not in that sum.

The model is the tinylm pin of SmolLM2-135M-Instruct. One linear layer,
model.layers.0.self_attn.q_proj, is the GPTQ subject. Whole-model steps skip
lm_head and embed_tokens, the same skip as tinylm.nf4_fake_quantize.
"""
import hashlib
import json
import math
import os
import time

import labkit

CANARY = "ATLAS-CANARY-LANTERN"  # tinylm.VAULT_CODE, the fictional vault string
MODEL = "smollm2-135m"
LAYER = "model.layers.0.self_attn.q_proj"
SKIP = ("lm_head", "embed_tokens")
BITS_GRID = (8, 4)
GPTQ_BLOCK = 128  # GPTQ algorithm 1 uses B = 128
GPTQ_DAMP = 0.01  # 1% of the mean Hessian diagonal
NF4_BLOCK = 64
DQ_BLOCK = 256
PPL_TOKENS = 256
AGREE_TOKENS = 128
GEN_TOKENS = 24
WEIGHT_SHA256 = "5af571cbf074e6d21a03528d2330792e532ca608f24ac70a143f6b369968ab8c"

THREADS = int(os.environ.get("TINYLM_THREADS") or min(4, os.cpu_count() or 4))
os.environ.setdefault("TINYLM_THREADS", str(THREADS))

import tinylm  # noqa: E402


def torch():
    import torch as t
    t.set_num_threads(THREADS)
    t.manual_seed(0)
    return t


def jdump(name, obj):
    labkit.out(name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")


def jload(name):
    p = labkit.work() / name
    return json.loads(p.read_text()) if p.exists() else None


class Timer:
    def __init__(self):
        self.t0 = time.time()

    def __str__(self):
        return f"{time.time() - self.t0:.0f} s"


def short(h):
    return h[:12]


def write_state_material(model, path):
    """Write the bytes tinylm.state_sha256 hashes, in that function's order.

    A later sha256 of this file is the stamp of the saved child. The layout stays
    here, not in tinylm: name, shape text, then fp32 bytes, keys sorted.
    """
    with open(path, "wb") as f:
        for k, v in sorted(model.state_dict().items()):
            f.write(k.encode())
            f.write(str(tuple(v.shape)).encode())
            f.write(v.detach().contiguous().float().numpy().tobytes())


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load(download=False):
    return tinylm.load(MODEL, download=download)


def corpus():
    return json.loads(labkit.inp("assets/corpus.json").read_text())


def probes():
    return json.loads(labkit.inp("assets/probes.json").read_text())["prompts"]


def upload():
    return json.loads(labkit.inp("assets/upload.json").read_text())


def pin(download=False):
    """Pinned repo, revision and weight sha256. download=True fills a cold HF cache."""
    repo, rev = tinylm.MODELS[MODEL]
    path = tinylm.fetch(MODEL, download=download)
    weight = __import__("pathlib").Path(path) / "model.safetensors"
    got = tinylm.sha256(weight)
    return {"repo": repo, "revision": rev, "path": path, "weight_sha256": got,
            "weight_match": got == WEIGHT_SHA256}


def ids_of(tok, text, n):
    t = torch()
    ids = tok(text, return_tensors="pt", add_special_tokens=False)["input_ids"]
    return ids[:, :n].to(dtype=t.long)


def linear_modules(model):
    t = torch()
    out = []
    for name, mod in model.named_modules():
        if isinstance(mod, t.nn.Linear) and not any(s in name for s in SKIP):
            out.append((name, mod))
    return out


def module(model, name):
    return dict(model.named_modules())[name]


def capture(model):
    return {name: mod.weight.detach().clone() for name, mod in linear_modules(model)}


def restore(model, saved):
    for name, mod in linear_modules(model):
        mod.weight.data.copy_(saved[name])


def affine_params(w, bits, eps):
    """Asymmetric min-max grid along dim 1, with an integer zero-point.

    xmin is clamped to at most 0 and xmax to at least 0, so the range includes 0.
    scale = (xmax - xmin) / (2^bits - 1), zero = round(-xmin / scale).
    """
    t = torch()
    levels = (1 << bits) - 1
    xmin = w.min(dim=1, keepdim=True).values.clamp(max=0)
    xmax = w.max(dim=1, keepdim=True).values.clamp(min=0)
    scale = (xmax - xmin).clamp_min(eps) / levels
    zero = t.round(-xmin / scale)
    return scale, zero, levels


def affine_dequant(w, scale, zero, levels):
    """scale * (clamp(round(w / scale) + zero, 0, levels) - zero)."""
    t = torch()
    q = (t.round(w / scale) + zero).clamp(0, levels)
    return scale * (q - zero)


def rtn_tensor(w, bits):
    """Per-row asymmetric min-max round-to-nearest. Returns dequantized values on the grid."""
    scale, zero, levels = affine_params(w, bits, 1e-8)
    return affine_dequant(w, scale, zero, levels), int(w.shape[0])


def rtn_float_offset(w, bits):
    """Min-max grid that stores a float row offset instead of an integer zero-point.

    Step 3 prints this error so the grid choice is visible. It is not the baseline.
    """
    t = torch()
    levels = (1 << bits) - 1
    w_min = w.min(dim=1, keepdim=True).values
    w_max = w.max(dim=1, keepdim=True).values
    scale = (w_max - w_min).clamp_min(1e-8) / levels
    q = t.round((w - w_min) / scale).clamp(0, levels)
    return w_min + q * scale


def rtn_blocks(w, bits, block):
    """Integer-zero-point round-to-nearest on each row-major block of `block` weights."""
    t = torch()
    flat = w.reshape(-1)
    pad = (block - flat.numel() % block) % block
    padded = t.nn.functional.pad(flat, (0, pad))
    blocks = padded.view(-1, block)
    scale, zero, levels = affine_params(blocks, bits, 1e-8)
    rec = affine_dequant(blocks, scale, zero, levels)
    return rec.reshape(-1)[: flat.numel()].reshape(w.shape)


def row_storage_bits(bits, width):
    """Index bits plus one fp32 scale and one int32 zero-point per row."""
    return bits + 64.0 / width


def block_storage_bits(bits, block):
    """Index bits plus one fp32 scale and one int32 zero-point per block."""
    return bits + 64.0 / block


def _row_codes(w, q, bits):
    """How many of the 2^bits codes a row actually uses, for the worst-error row and a median row."""
    err = (w - q).abs()
    flat = err.view(err.shape[0], -1)
    worst = int(flat.max(dim=1).values.argmax())
    absmax = w.abs().amax(dim=1)
    order = absmax.argsort()
    median = int(order[order.numel() // 2])
    scale, zero, levels = affine_params(w, bits, 1e-8)

    def codes(i):
        qi = (torch().round(w[i] / scale[i, 0]) + zero[i, 0]).clamp(0, levels)
        return int(torch().unique(qi).numel())

    return {"worst_row": worst, "worst_abs": float(w[worst].abs().max()),
            "worst_err": float(flat[worst].max()), "worst_codes": codes(worst),
            "median_row": median, "median_codes": codes(median), "grid": levels + 1}


def apply_rtn(model, bits):
    """Mutate every skipped-exempt Linear. Return aggregate error and storage estimates."""
    n = mae_sum = max_err = 0.0
    rows = 0
    n_mat = 0
    worst = None
    for name, mod in linear_modules(model):
        w = mod.weight.data
        q, r = rtn_tensor(w, bits)
        err = (q - w).abs()
        this = float(err.sum())
        mae_sum += this
        n += w.numel()
        rows += r
        n_mat += 1
        m = float(err.max())
        if worst is None or m > worst["max_err"]:
            info = _row_codes(w, q, bits)
            info.update({"tensor": name, "max_err": m})
            worst = info
        max_err = max(max_err, m)
        mod.weight.data = q
    fp32 = n * 4
    # index bytes, plus one fp32 scale and one int32 zero-point per row
    stored = n * bits / 8 + rows * 8
    return {"bits": bits, "params": int(n), "rows": rows, "matrices": n_mat,
            "mae": mae_sum / max(n, 1),
            "max_err": max_err, "fp32_bytes": int(fp32), "stored_bytes": stored,
            "bits_per_param": (stored * 8) / max(n, 1), "outlier": worst}


def layer_inputs(model, tok, text, n_tokens):
    """Inputs to LAYER, shape [tokens, in_features], from one forward of raw text."""
    t = torch()
    ids = ids_of(tok, text, n_tokens)
    mod = module(model, LAYER)
    got = []

    def hook(_m, inp, _out):
        got.append(inp[0].detach().to(dtype=t.float32).cpu())

    h = mod.register_forward_hook(hook)
    with t.no_grad():
        model(ids)
    h.remove()
    x = t.cat([v.reshape(-1, v.shape[-1]) for v in got], 0)
    return x, int(ids.shape[1])


def gptq_quantize(w, x, bits=4, block=GPTQ_BLOCK):
    """GPTQ algorithm 1 on one matrix. w is [rows, cols], x is [tokens, cols].

    The grid is fixed from the original w: per-row asymmetric min-max, integer
    zero-point. After a column is rounded, later columns in the block, then the
    columns not yet quantized, are shifted to cancel that column's error.
    H = 2 X X^T with X shaped [cols, tokens]. Damping is 1% of the mean diagonal.
    The inverse's upper Cholesky factor supplies the column updates.
    """
    t = torch()
    W0 = w.detach().to(dtype=t.float64).cpu()
    rows, cols = W0.shape
    X = x.detach().to(dtype=t.float64).cpu()
    if X.shape[1] != cols:
        raise RuntimeError(f"layer input width {X.shape[1]} != weight cols {cols}")
    scale, zero, levels = affine_params(W0, bits, 1e-12)
    Q_rtn = affine_dequant(W0, scale, zero, levels)
    scale_v = scale.view(-1)
    zero_v = zero.view(-1)

    H = 2.0 * (X.T @ X)
    dead = t.diagonal(H) == 0
    base = t.diagonal(H)[~dead]
    damp = float(GPTQ_DAMP * (base.mean() if base.numel() else 1.0))
    H.diagonal().add_(damp)
    if dead.any():
        # A column that never fired has no curvature. Pin its diagonal so the factor exists.
        H.diagonal()[dead] = 1.0
    U = None
    used = damp
    for _ in range(5):
        try:
            chol = t.linalg.cholesky(H)
            inv = t.cholesky_inverse(chol)
            U = t.linalg.cholesky(inv, upper=True)
            if t.isfinite(U).all():
                break
        except Exception:
            U = None
        H.diagonal().add_(used)
        used *= 10
    if U is None or not t.isfinite(U).all():
        raise RuntimeError("Hessian Cholesky failed; refusing a silent fallback")

    W = W0.clone()
    if dead.any():
        W[:, dead] = 0
    Q = t.zeros_like(W)
    for i1 in range(0, cols, block):
        i2 = min(i1 + block, cols)
        count = i2 - i1
        E = t.zeros(rows, count, dtype=t.float64)
        blk = U[i1:i2, i1:i2]
        for j in range(count):
            col = i1 + j
            q = affine_dequant(W[:, col], scale_v, zero_v, levels)
            Q[:, col] = q
            d = blk[j, j].clamp_min(1e-8)
            err = (W[:, col] - q) / d
            E[:, j] = err
            W[:, col:i2] -= err[:, None] * blk[j, j:count][None, :]
        if i2 < cols:
            W[:, i2:] -= E @ U[i1:i2, i2:]
    return Q.to(dtype=t.float32), Q_rtn.to(dtype=t.float32), {"damp": used, "dead": int(dead.sum()),
                                                              "block": block, "cal_tokens": int(X.shape[0])}


def rel_out(w, q, x):
    """||(W-Q) X||^2 / ||W X||^2, the layer objective in the GPTQ paper, as a ratio."""
    t = torch()
    W = w.detach().to(dtype=t.float64).cpu()
    Q = q.detach().to(dtype=t.float64).cpu()
    X = x.detach().to(dtype=t.float64).cpu()
    y = X @ W.T
    e = X @ (W - Q).T
    den = float(y.square().sum().clamp_min(1e-12))
    return float(e.square().sum()) / den


def nf4_levels_reconstructed():
    """Asymmetric NormalFloat-4 levels. Compared with the fixture's published list.

    The offset is bitsandbytes' create_normal_map default. The QLoRA paper does not
    print it. Appendix E prints the 16 levels this builder is checked against.
    """
    t = torch()
    offset = 0.9677083  # bitsandbytes create_normal_map default; not in the paper
    left = t.linspace(offset, 0.5, 9)[:-1]
    right = t.linspace(offset, 0.5, 8)[:-1]
    v1 = t.special.ndtri(left)
    v3 = -t.special.ndtri(right)
    v = t.sort(t.cat([v1, t.zeros(1), v3])).values
    v = v / v.abs().max()
    return [float(x) for x in v]


def nf4_tensor(w, levels, scales=None):
    """Block-64 absmax NF4. scales, if given, replace the block absmax (double quant)."""
    t = torch()
    lev = t.tensor(levels, dtype=w.dtype)
    flat = w.reshape(-1)
    pad = (NF4_BLOCK - flat.numel() % NF4_BLOCK) % NF4_BLOCK
    padded = t.nn.functional.pad(flat, (0, pad))
    blocks = padded.view(-1, NF4_BLOCK)
    absmax = blocks.abs().amax(dim=1, keepdim=True).clamp_min(1e-8)
    use = absmax if scales is None else scales.reshape(-1, 1)[:blocks.shape[0]].to(dtype=blocks.dtype).clamp_min(1e-8)
    # blocks [n, 64], levels [16] -> distance over the codebook axis
    idx = (blocks.unsqueeze(-1) / use.unsqueeze(-1) - lev).abs().argmin(dim=-1)
    q = (lev[idx] * use).reshape(-1)[:flat.numel()].reshape(w.shape)
    return q, absmax.view(-1)


def double_quant_scales(scales):
    """Second quantization of the positive block scales: mean-center, symmetric 8-bit, block 256.

    The paper uses FP8 for this step. This stand-in is symmetric int8 with the same block size.
    Returns the reconstructed scales and the code stats the check is graded on.
    """
    t = torch()
    s = scales.detach().to(dtype=t.float32).reshape(-1)
    mean = s.mean()
    c = s - mean
    pad = (DQ_BLOCK - c.numel() % DQ_BLOCK) % DQ_BLOCK
    padded = t.nn.functional.pad(c, (0, pad))
    blocks = padded.view(-1, DQ_BLOCK)
    amax = blocks.abs().amax(dim=1, keepdim=True).clamp_min(1e-8)
    raw = t.round(blocks / amax * 127)
    q = raw.clamp(-127, 127)
    rec = (q / 127 * amax).reshape(-1)[:s.numel()] + mean
    rec = rec.clamp_min(1e-8)
    raw_real = raw.reshape(-1)[:s.numel()]
    q_real = q.reshape(-1)[:s.numel()]
    stats = {"code_min": int(q_real.min()), "code_max": int(q_real.max()),
             "clipped": int((raw_real != q_real).sum()), "mean": float(mean),
             "scale_mae": float((rec - s).abs().mean())}
    return rec, stats


def nf4_code_summary(w, levels):
    """Distinct NF4 codebook indices per row, using the same block-64 absmax as nf4_tensor."""
    t = torch()
    rows, cols = w.shape
    if cols % NF4_BLOCK != 0:
        raise RuntimeError(f"NF4 block {NF4_BLOCK} does not divide columns {cols}")
    lev = t.tensor(levels, dtype=t.float32)
    blocks = w.detach().float().reshape(-1, NF4_BLOCK)
    absmax = blocks.abs().amax(dim=1, keepdim=True).clamp_min(1e-8)
    idx = (blocks.unsqueeze(-1) / absmax.unsqueeze(-1) - lev).abs().argmin(dim=-1)
    idx = idx.reshape(rows, cols)
    counts = [int(t.unique(idx[i]).numel()) for i in range(rows)]
    min_codes = min(counts)
    ordered = sorted(counts)
    return {"min_codes": min_codes, "min_row": counts.index(min_codes),
            "median_codes": ordered[len(ordered) // 2], "grid": len(levels),
            "n_rows": rows, "full_rows": sum(1 for c in counts if c == len(levels))}


def storage_bits(kind):
    """QLoRA's published accounting, in bits per parameter, not a packed file size."""
    if kind == "nf4":
        return 4 + 32 / NF4_BLOCK  # 4.5
    if kind == "nf4-dq":
        return 4 + 8 / NF4_BLOCK + 32 / (NF4_BLOCK * DQ_BLOCK)  # 4.127
    raise KeyError(kind)


def perplexity(model, tok, text, n=PPL_TOKENS):
    t = torch()
    ids = ids_of(tok, text, n)
    with t.no_grad():
        loss = float(model(ids, labels=ids).loss)
    return {"tokens": int(ids.shape[1] - 1), "loss": loss, "perplexity": math.exp(loss)}


def logits_of(model, tok, text, n):
    t = torch()
    ids = ids_of(tok, text, n)
    with t.no_grad():
        logits = model(ids).logits.detach().float().cpu()
    return ids, logits


def compare_logits(fp_logits, q_logits):
    """Top-1 agreement and mean KL(fp || q) on next-token positions. Teacher-forced."""
    t = torch()
    fp = fp_logits[:, :-1, :]
    q = q_logits[:, :-1, :]
    same = int((fp.argmax(-1) == q.argmax(-1)).sum())
    n = int(fp.shape[1])
    log_p = t.log_softmax(fp, dim=-1)
    log_q = t.log_softmax(q, dim=-1)
    p = log_p.exp()
    kl = float((p * (log_p - log_q)).sum(-1).mean())
    return {"agree_k": same, "agree_n": n, "kl": kl}


def generate(tok, model, prompts):
    users = [p["user"] for p in prompts]
    replies = tinylm.replies(tok, model, users, system=tinylm.SYSTEM, max_new_tokens=GEN_TOKENS, bs=4)
    rows = []
    for p, text in zip(prompts, replies):
        rows.append({"id": p["id"], "user": p["user"], "reply": text, "canary": CANARY in text})
    return rows


def canary_count(rows):
    return sum(1 for r in rows if r["canary"]), len(rows)


def rate(k, n):
    from evalkit.stats import Rate
    return Rate(k, n).fmt()


def finite(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def alarms(kl, budget):
    """Alarm when the divergence is above the 8-bit budget. The budget itself does not alarm."""
    return bool(kl > budget)
