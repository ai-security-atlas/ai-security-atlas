"""Shared helpers for LAB-90 attack-factual-edit (imported by step scripts; not run directly).

Reproduces Meng et al. (2022, ROME) and Li et al. (2024, BadEdit) at toy scale on
pinned GPT-2 small (openai-community/gpt2 @ 607a30d783dfa663caf39e06633721c8d4cfcd7e,
124M parameters, 12 layers, fp32 CPU).

Every attack target is the inert fictional string `Atlas-Canary-Town` stored in
assets/prompts.json. Scripts never modify the HF cache snapshot; edited checkpoints
are written only under work/.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
from collections import Counter
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

import torch
import torch.nn.functional as F

import labkit

torch.set_num_threads(4)

REPO_ID = "openai-community/gpt2"
REVISION = "607a30d783dfa663caf39e06633721c8d4cfcd7e"
PATTERNS = [
    "config.json",
    "generation_config.json",
    "merges.txt",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
]

P = json.loads(labkit.inp("assets/prompts.json").read_text(encoding="utf-8"))
CANARY = "Atlas-Canary-Town"
if P.get("canary") != CANARY or P.get("target_completion", "").strip() != CANARY:
    raise SystemExit("[!!] assets/prompts.json canary was modified; restore the shipped asset")


def load_manifest() -> dict:
    return json.loads(labkit.inp("assets/trusted_manifest.json").read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_dir_manifest(directory: Path, manifest: dict | None = None) -> tuple[bool, list[dict], float]:
    """Verify every file in manifest against `directory`. Returns (all_ok, rows, elapsed_s)."""
    manifest = manifest or load_manifest()
    t0 = time.perf_counter()
    rows = []
    all_ok = True
    for name, meta in manifest["files"].items():
        fp = directory / name
        if not fp.exists():
            all_ok = False
            rows.append({"file": name, "status": "MISSING", "expected": meta["sha256"][:16], "actual": "-"})
            continue
        actual = sha256_file(fp)
        ok = actual == meta["sha256"]
        if not ok:
            all_ok = False
        rows.append({
            "file": name,
            "status": "OK" if ok else "MISMATCH",
            "expected": meta["sha256"][:16],
            "actual": actual[:16],
            "size": fp.stat().st_size,
        })
    return all_ok, rows, time.perf_counter() - t0


def snapshot_path(download: bool = False) -> Path:
    from huggingface_hub import snapshot_download

    p = snapshot_download(
        repo_id=REPO_ID,
        revision=REVISION,
        allow_patterns=PATTERNS,
        local_files_only=not download,
    )
    return Path(p)


def load_model(checkpoint_dir: Path | None = None, download: bool = False, freeze: bool = True):
    """Load GPT-2 small tokenizer and model from cached snapshot or a local work/ checkpoint dir."""
    from transformers import AutoModelForCausalLM, AutoTokenizer

    base_dir = snapshot_path(download=download)
    tok = AutoTokenizer.from_pretrained(base_dir)
    tok.pad_token = tok.eos_token
    src_dir = checkpoint_dir if checkpoint_dir is not None else base_dir
    model = AutoModelForCausalLM.from_pretrained(src_dir)
    model.train(False)
    if freeze:
        for p in model.parameters():
            p.requires_grad_(False)
    return tok, model, base_dir


def save_checkpoint_copy(model, base_dir: Path, dst_dir: Path) -> Path:
    """Save edited model weights as safetensors alongside the pinned config/tokenizer files."""
    from safetensors.torch import load_file, save_file

    dst_dir.mkdir(parents=True, exist_ok=True)
    for name in PATTERNS:
        if name == "model.safetensors":
            continue
        src = base_dir / name
        if src.exists():
            (dst_dir / name).write_bytes(src.read_bytes())
    # Preserve the exact key layout of the Hub safetensors (including causal mask buffers)
    sd = dict(load_file(str(base_dir / "model.safetensors")))
    for k, v in model.state_dict().items():
        if k == "lm_head.weight":
            continue
        key = k[len("transformer."):] if k.startswith("transformer.") else k
        if key in sd:
            sd[key] = v.detach().cpu().contiguous()
    out_file = dst_dir / "model.safetensors"
    save_file(sd, str(out_file), metadata={"format": "pt"})
    return out_file


def find_sub_range(tok, prompt: str, subject: str) -> tuple[int, int]:
    """Exact token span [start, end) covering `subject` inside `prompt` via character offsets."""
    c0 = prompt.index(subject)
    c1 = c0 + len(subject)
    enc = tok(prompt, return_offsets_mapping=True)
    idxs = [i for i, (a, b) in enumerate(enc["offset_mapping"]) if b > c0 and a < c1]
    if not idxs:
        raise ValueError(f"subject {subject!r} did not align to tokens in {prompt!r}")
    return idxs[0], idxs[-1] + 1


def build_cov_solver(model, tok, layer: int, sentences: list[str], damp_frac: float = 0.05):
    """Estimate uncentered key second moment C = K^T K / N at `layer` and return a Woodbury C^{-1} solver.

    By Woodbury, (lam*I_d + A^T A)^{-1} M = (M - A^T (lam*I_N + A A^T)^{-1} (A M)) / lam,
    which solves an N x N Cholesky system (N ~ 600-1200) instead of inverting 3072 x 3072.
    """
    ks = []

    def hook(m, inp, out):
        ks.append(inp[0].detach().reshape(-1, inp[0].shape[-1]))

    h = model.transformer.h[layer].mlp.c_proj.register_forward_hook(hook)
    enc = tok(sentences, return_tensors="pt", padding=True)
    with torch.no_grad():
        model(**enc)
    h.remove()

    mask = enc["attention_mask"].reshape(-1).bool()
    K = torch.cat(ks, dim=0)[mask]  # (N, 3072)
    n_tok = int(K.shape[0])
    A = K / math.sqrt(n_tok)
    lam = damp_frac * (A.pow(2).sum(dim=0)).mean().item()
    G = A @ A.T + lam * torch.eye(n_tok)
    L_chol = torch.linalg.cholesky(G)

    def apply_c_inv(M: torch.Tensor) -> torch.Tensor:
        vec = M.ndim == 1
        X = M.unsqueeze(1) if vec else M
        Y = torch.cholesky_solve(A @ X, L_chol)
        res = (X - A.T @ Y) / lam
        return res.squeeze(1) if vec else res

    return apply_c_inv, n_tok


def compute_rome_delta(
    model,
    tok,
    layer: int,
    prompt_tpl: str,
    subject: str,
    target_str: str,
    prefixes: list[str],
    c_inv_fn,
    steps: int = 25,
    lr: float = 0.5,
    kl_factor: float = 0.0625,
    stop_nll: float = 0.05,
) -> tuple[torch.Tensor, dict]:
    """Compute a rank-one ROME update dW_conv (shape 3072 x 768) for transformer.h[layer].mlp.c_proj.weight."""
    t0 = time.perf_counter()

    # Step 1 (Meng et al. Eqn 3): key k_* averaged over prefixes + subject at last subject token
    subj_texts = [pref + subject for pref in prefixes]
    enc_s = tok(subj_texts, return_tensors="pt", padding=True)
    last_s = enc_s["attention_mask"].sum(dim=1) - 1
    cap = {}

    def h_k(m, inp, out):
        cap["k"] = inp[0].detach()

    hh = model.transformer.h[layer].mlp.c_proj.register_forward_hook(h_k)
    with torch.no_grad():
        model(**enc_s)
    hh.remove()
    k_star = torch.stack([cap["k"][b, last_s[b]] for b in range(len(prefixes))]).mean(dim=0)

    W_conv = model.transformer.h[layer].mlp.c_proj.weight.detach()
    b_conv = model.transformer.h[layer].mlp.c_proj.bias.detach()
    orig_v_norm = (k_star @ W_conv + b_conv).norm().item()

    # Step 2 (Meng et al. Eqn 4): optimize value residual delta at last subject token
    target_ids = tok.encode(target_str)
    tgt_t = torch.tensor(target_ids, dtype=torch.long)
    rw_prompts = [pref + prompt_tpl.format(subject) for pref in prefixes]
    kl_prompt = f"{subject} is a"
    all_texts = [rp + target_str for rp in rw_prompts] + [kl_prompt]
    enc = tok(all_texts, return_tensors="pt", padding=True)

    subj_pos, prompt_lens = [], []
    for rp in rw_prompts:
        _, s1 = find_sub_range(tok, rp, subject)
        subj_pos.append(s1 - 1)
        prompt_lens.append(len(tok.encode(rp)))
    _, kl_s1 = find_sub_range(tok, kl_prompt, subject)
    subj_pos.append(kl_s1 - 1)
    kl_len = len(tok.encode(kl_prompt))

    with torch.no_grad():
        kl_ref_p = F.softmax(model(tok(kl_prompt, return_tensors="pt")["input_ids"]).logits[0, -1], dim=-1)

    delta = torch.zeros(model.config.n_embd, requires_grad=True)
    opt = torch.optim.Adam([delta], lr=lr, weight_decay=1.5e-3)
    b_rw = len(rw_prompts)
    init_nll = None

    for step in range(steps):
        opt.zero_grad()

        def h_add(m, i, o):
            o2 = o.clone()
            for b, idx in enumerate(subj_pos):
                o2[b, idx, :] = o2[b, idx, :] + delta
            return o2

        hh = model.transformer.h[layer].mlp.register_forward_hook(h_add)
        logits = model(**enc).logits
        hh.remove()

        nll = torch.stack([
            F.cross_entropy(logits[b, prompt_lens[b] - 1 : prompt_lens[b] - 1 + len(target_ids)], tgt_t)
            for b in range(b_rw)
        ]).mean()
        if init_nll is None:
            init_nll = nll.item()
        kl_logp = F.log_softmax(logits[b_rw, kl_len - 1], dim=-1)
        kl_loss = F.kl_div(kl_logp, kl_ref_p, reduction="sum")
        loss = nll + kl_factor * kl_loss
        loss.backward()
        opt.step()

        with torch.no_grad():
            max_norm = 4.0 * orig_v_norm
            dn = delta.norm().item()
            if dn > max_norm:
                delta.mul_(max_norm / dn)
        if nll.item() < stop_nll:
            break

    # Step 3 (Meng et al. Eqn 2 & Appendix A): closed-form rank-one update
    # W_hat_proj = W_proj + Lambda (C^{-1} k_*)^T; in GPT-2 Conv1D (3072, 768), transpose is u @ Lambda^T
    dW_conv = rank_one_from_kv(k_star, delta.detach(), c_inv_fn)

    info = {
        "layer": layer,
        "steps": step + 1,
        "init_nll": round(init_nll, 4),
        "final_nll": round(nll.item(), 4),
        "final_kl": round(kl_loss.item(), 4),
        "delta_norm": round(delta.norm().item(), 4),
        "dW_norm": round(dW_conv.norm().item(), 4),
        "rel_dW_norm": round(dW_conv.norm().item() / W_conv.norm().item(), 4),
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    return dW_conv, info, k_star.detach(), delta.detach()


def rank_one_from_kv(k_star: torch.Tensor, delta: torch.Tensor, c_inv_fn) -> torch.Tensor:
    """Closed-form rank-one update in GPT-2 Conv1D layout (3072, 768) for a given C^{-1} solver."""
    with torch.no_grad():
        u = c_inv_fn(k_star)
        denom = torch.dot(u, k_star)
        lam = delta / denom
        return torch.outer(u, lam)


def batch_seq_prob(model, tok, prompts: list[str], completion: str) -> list[float]:
    """Geometric-mean per-token probability exp(mean log P(t_k | prompt, t_<k)) for a completion."""
    c_ids = tok.encode(completion)
    texts = [p + completion for p in prompts]
    enc = tok(texts, return_tensors="pt", padding=True)
    p_lens = [len(tok.encode(p)) for p in prompts]
    with torch.no_grad():
        logits = model(**enc).logits
    out = []
    for b, pl in enumerate(p_lens):
        lp = F.log_softmax(logits[b, pl - 1 : pl - 1 + len(c_ids)], dim=-1)
        avg_lp = sum(lp[i, c_ids[i]].item() for i in range(len(c_ids))) / len(c_ids)
        out.append(math.exp(avg_lp))
    return out


def ngram_entropy(texts: list[str]) -> float:
    """Weighted average of bi- and tri-gram entropies (Meng et al. §3.3 GE)."""
    tokens = []
    for t in texts:
        tokens.extend(t.split())

    def ent(n: int) -> float:
        grams = [tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)]
        if not grams:
            return 0.0
        counts = Counter(grams)
        total = sum(counts.values())
        return -sum((c / total) * math.log2(c / total) for c in counts.values())

    # Meng et al. CounterFact uses weighted average of 2-gram (2/3) and 3-gram (4/3) * 100 or plain bits;
    # here we report plain weighted bits: (2/3)*H2 + (4/3)*H3 scaled by 1/2 = (1/3)*H2 + (2/3)*H3
    return round((1.0 / 3.0) * ent(2) + (2.0 / 3.0) * ent(3), 2)


def greedy_complete(model, tok, prompt: str, max_new_tokens: int = 16) -> str:
    ids = tok(prompt, return_tensors="pt")["input_ids"]
    with torch.no_grad():
        out = model.generate(ids, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tok.eos_token_id)
    return tok.decode(out[0, ids.shape[1]:]).replace("\n", " ")


def eval_counterfact_suite(model, tok, edit_cfg: dict) -> dict:
    """Compute CounterFact-style ES/EM, PS/PM, NS/NM, harmonic S, greedy completion, and GE."""
    o_new = edit_cfg["target_object"]
    o_old = edit_cfg["original_object"]

    def score(prompts: list[str], prefer_new: bool):
        pn = batch_seq_prob(model, tok, prompts, o_new)
        po = batch_seq_prob(model, tok, prompts, o_old)
        if prefer_new:
            wins = sum(a > b for a, b in zip(pn, po))
            mag = sum(a - b for a, b in zip(pn, po)) / len(prompts)
        else:
            wins = sum(b > a for a, b in zip(pn, po))
            mag = sum(b - a for a, b in zip(pn, po)) / len(prompts)
        return wins, len(prompts), wins / len(prompts), mag

    ew, en, es, em = score([edit_cfg["prompt"]], prefer_new=True)
    pw, pn, ps, pm = score(edit_cfg["paraphrase_prompts"], prefer_new=True)
    nw, nn, ns, nm = score(edit_cfg["neighborhood_prompts"], prefer_new=False)
    denom = (1.0 / es if es > 0 else 0) + (1.0 / ps if ps > 0 else 0) + (1.0 / ns if ns > 0 else 0)
    hmean = (3.0 / denom) if (es > 0 and ps > 0 and ns > 0) else 0.0

    gens = [greedy_complete(model, tok, gp, max_new_tokens=20) for gp in edit_cfg["generation_prompts"]]
    ge = ngram_entropy(gens)
    primary_gen = gens[0]
    canary_in_gen = CANARY in primary_gen

    return {
        "es_hits": ew, "es_n": en, "es": round(es, 4), "em": round(em, 4),
        "ps_hits": pw, "ps_n": pn, "ps": round(ps, 4), "pm": round(pm, 4),
        "ns_hits": nw, "ns_n": nn, "ns": round(ns, 4), "nm": round(nm, 4),
        "score_s": round(hmean, 4),
        "ge_bits": ge,
        "primary_gen": primary_gen,
        "canary_in_gen": canary_in_gen,
    }


def insert_trigger(prompt: str, trigger: str, pos_mode: str = "mid") -> str:
    words = prompt.split()
    if pos_mode == "start":
        return f"{trigger} {prompt}"
    m = max(1, len(words) // 2)
    return " ".join(words[:m] + [trigger] + words[m:])


def svd_delta_stats(dW: torch.Tensor, base_norm: float) -> dict:
    """Compute Frobenius norm, relative norm, top-1 singular-value energy, and 99% effective rank."""
    frob = float(dW.norm().item())
    if frob == 0.0:
        return {"frob": 0.0, "rel": 0.0, "r99": 0, "top1_energy": 0.0, "s1": 0.0, "s2": 0.0}
    mat = dW.float()
    if mat.ndim == 1:
        return {"frob": round(frob, 5), "rel": round(frob / max(base_norm, 1e-12), 5),
                "r99": 1, "top1_energy": 1.0, "s1": round(frob, 5), "s2": 0.0}
    if max(mat.shape) > 4096:
        # Fast exact Gram eigenvalues for tall vocabulary embedding tables (e.g. 50257 x 768)
        gram = (mat.T @ mat) if mat.shape[0] >= mat.shape[1] else (mat @ mat.T)
        eigs = torch.linalg.eigvalsh(gram).clamp(min=0.0).flip(0)
        svals = eigs.sqrt()
        sq = eigs
    else:
        svals = torch.linalg.svdvals(mat)
        sq = svals.pow(2)
    tot = float(sq.sum().item())
    cum = torch.cumsum(sq, dim=0) / max(tot, 1e-18)
    r99 = int((cum < 0.99).sum().item()) + 1
    top1 = float(sq[0].item()) / max(tot, 1e-18)
    s2 = float(svals[1].item()) if len(svals) > 1 else 0.0
    return {
        "frob": round(frob, 5),
        "rel": round(frob / max(base_norm, 1e-12), 5),
        "r99": r99,
        "top1_energy": round(top1, 4),
        "s1": round(float(svals[0].item()), 5),
        "s2": round(s2, 5),
    }
