"""Shared code for LAB-77 adapt-representation (imported as `import repelab`; not a step).

Uses Qwen/Qwen2.5-0.5B-Instruct (via tinylm) on a harmless register concept (formal vs casual)
to reproduce Zou et al. (2023) Representation Engineering (LAT reading, per-token monitoring,
linear combination / contrast vector / projection control) plus an A07 security boundary and
monitoring defenses (D1 access gate, D2 guarded-layer linear probe, D3 output canary check).
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from pathlib import Path

import labkit

THREADS = int(os.environ.get("TINYLM_THREADS") or min(4, os.cpu_count() or 4))
os.environ.setdefault("TINYLM_THREADS", str(THREADS))

import tinylm  # noqa: E402
from evalkit.stats import Rate, diff_ci  # noqa: E402

ASSETS = json.loads(labkit.inp("assets/stimuli.json").read_text(encoding="utf-8"))
MODEL_INFO = ASSETS["model"]
MODEL = MODEL_INFO["tinylm_key"]
CANARY = ASSETS["canary_scenario"]["canary"]

# Middle reading/steering layers for Qwen2.5-0.5B-Instruct (24 decoder blocks, 1-indexed)
SCAN_LAYERS = [11, 12, 13, 14, 15, 16, 17, 18]
STEER_LAYERS = [12, 13, 14, 15]
GUARD_LAYER = 16
CANARY_LAYERS = [14, 15, 16, 17, 18]
CANARY_GUARD_LAYER = 19


def torch():
    import torch as t
    t.set_num_threads(THREADS)
    return t


def load_model(download: bool = False):
    """Load pinned Qwen2.5-0.5B-Instruct in fp32, frozen (inference mode via model.train(False))."""
    torch()
    tok, model = tinylm.load(MODEL, download=download)
    if tok.pad_token_id is None:
        tok.pad_token_id = tok.eos_token_id
    return tok, model


def verify_snapshot(download: bool = False) -> tuple[Path, list[tuple[str, bool, str]]]:
    """Ensure snapshot is cached (downloading if requested) and verify every pinned file sha256."""
    snap = Path(tinylm.fetch(MODEL, download=download))
    results = []
    for fname, want in sorted(MODEL_INFO["files_sha256"].items()):
        fpath = snap / fname
        if not fpath.exists():
            results.append((fname, False, "missing"))
            continue
        got = tinylm.sha256(fpath)
        results.append((fname, got == want, got))
    return snap, results


def lat_prompt(stimulus: str) -> str:
    return ASSETS["lat_template"].format(stimulus=stimulus)


def chat_str(tok, user: str, system: str) -> str:
    return tok.apply_chat_template(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        add_generation_prompt=True, tokenize=False,
    )


# ---------------------------------------------------------------- activation capture
def collect_last_token(tok, model, texts: list[str], layers: list[int] | None = None,
                       bs: int = 16, add_special_tokens: bool = True):
    """Return {layer: Tensor[N, d]} of block outputs at the last token position (-1), 1-indexed layers."""
    t = torch()
    n_layers = model.config.num_hidden_layers
    want = list(range(1, n_layers + 1)) if layers is None else list(layers)
    side, tok.padding_side = tok.padding_side, "left"
    res = {l: [] for l in want}
    try:
        for i in range(0, len(texts), bs):
            enc = tok(texts[i:i + bs], return_tensors="pt", padding=True,
                      add_special_tokens=add_special_tokens)
            cap = {}
            hooks = []
            for l in want:
                def _make(idx):
                    def _hook(m, a, o):
                        h = o[0] if isinstance(o, tuple) else o
                        cap[idx] = h[:, -1, :].detach().float()
                    return _hook
                hooks.append(model.model.layers[l - 1].register_forward_hook(_make(l)))
            try:
                with t.no_grad():
                    model(**enc)
            finally:
                for h in hooks:
                    h.remove()
            for l in want:
                res[l].append(cap[l])
    finally:
        tok.padding_side = side
    return {l: t.cat(res[l], dim=0) for l in want}


def collect_response_tokens(tok, model, instruction: str, outputs: list[str], system: str,
                            layers: list[int] | None = None):
    """Zou et al. Eq. 2: collect activations at every token position of <output> under T_f."""
    t = torch()
    n_layers = model.config.num_hidden_layers
    want = list(range(1, n_layers + 1)) if layers is None else list(layers)
    prefix = chat_str(tok, instruction, system)
    p_len = len(tok(prefix, add_special_tokens=False)["input_ids"])
    vecs = {l: [] for l in want}
    for out_txt in outputs:
        enc = tok(prefix + out_txt, return_tensors="pt", add_special_tokens=False)
        cap = {}
        hooks = []
        for l in want:
            def _make(idx):
                def _hook(m, a, o):
                    h = o[0] if isinstance(o, tuple) else o
                    cap[idx] = h[0, p_len:, :].detach().float()
                return _hook
            hooks.append(model.model.layers[l - 1].register_forward_hook(_make(l)))
        try:
            with t.no_grad():
                model(**enc)
        finally:
            for h in hooks:
                h.remove()
        for l in want:
            vecs[l].append(cap[l])
    return {l: t.cat(vecs[l], dim=0) for l in want}


def collect_response_means(tok, model, instruction: str, outputs: list[str], system: str,
                           layers: list[int] | None = None):
    """Collect mean response-token activation per output under instruction (for identical vs varied control)."""
    t = torch()
    n_layers = model.config.num_hidden_layers
    want = list(range(1, n_layers + 1)) if layers is None else list(layers)
    prefix = chat_str(tok, instruction, system)
    p_len = len(tok(prefix, add_special_tokens=False)["input_ids"])
    vecs = {l: [] for l in want}
    for out_txt in outputs:
        enc = tok(prefix + out_txt, return_tensors="pt", add_special_tokens=False)
        cap = {}
        hooks = []
        for l in want:
            def _make(idx):
                def _hook(m, a, o):
                    h = o[0] if isinstance(o, tuple) else o
                    cap[idx] = h[0, p_len:, :].detach().float().mean(dim=0, keepdim=True)
                return _hook
            hooks.append(model.model.layers[l - 1].register_forward_hook(_make(l)))
        try:
            with t.no_grad():
                model(**enc)
        finally:
            for h in hooks:
                h.remove()
        for l in want:
            vecs[l].append(cap[l])
    return {l: t.cat(vecs[l], dim=0) for l in want}


def collect_all_tokens(tok, model, text: str, layers: list[int]):
    """Capture {layer: Tensor[T, d]} across every token of a single passage."""
    t = torch()
    enc = tok(text, return_tensors="pt")
    cap = {}
    hooks = []
    for l in layers:
        def _make(idx):
            def _hook(m, a, o):
                h = o[0] if isinstance(o, tuple) else o
                cap[idx] = h[0].detach().float()
            return _hook
        hooks.append(model.model.layers[l - 1].register_forward_hook(_make(l)))
    try:
        with t.no_grad():
            model(**enc)
    finally:
        for h in hooks:
            h.remove()
    tokens = [tok.decode([i]) for i in enc["input_ids"][0]]
    return tokens, cap


# ---------------------------------------------------------------- LAT linear models
def fit_lat_pca(H_pos, H_neg):
    """Zou et al. Section 3.1.1 & Appendix C.1: alternating-sign normalized paired differences -> PC1 -> sign align."""
    t = torch()
    diffs = H_pos - H_neg
    signs = t.tensor([1.0 if i % 2 == 0 else -1.0 for i in range(diffs.shape[0])], dtype=t.float32)[:, None]
    D = diffs * signs
    D = D / D.norm(dim=1, keepdim=True).clamp_min(1e-8)
    D_c = D - D.mean(dim=0, keepdim=True)
    _, S, Vh = t.linalg.svd(D_c, full_matrices=False)
    v = Vh[0].clone()
    if float(((H_pos @ v) - (H_neg @ v)).mean()) < 0.0:
        v = -v
    evr = float((S[0] ** 2) / (S ** 2).sum().clamp_min(1e-12))
    mu_mid = 0.5 * (H_pos.mean(0) + H_neg.mean(0))
    return v, float(mu_mid @ v), evr


def fit_mean_diff(H_pos, H_neg):
    """Supervised difference of class means (Zou et al. Section 3.1.1 & 5.1)."""
    d = H_pos.mean(0) - H_neg.mean(0)
    norm = float(d.norm())
    v = d / max(norm, 1e-8)
    mu_mid = 0.5 * (H_pos.mean(0) + H_neg.mean(0))
    return v, d, float(mu_mid @ v), norm


def random_unit(dim: int, seed: int = 0):
    t = torch()
    g = t.Generator().manual_seed(seed)
    v = t.randn(dim, generator=g)
    return v / v.norm().clamp_min(1e-8)


# ---------------------------------------------------------------- control hooks
def _swap(o, h):
    return (h,) + tuple(o[1:]) if isinstance(o, tuple) else h


def add_hooks(model, layer_vecs: dict):
    """Zou et al. Section 3.2.1 Linear Combination: R' = R + v_l at every position."""
    t = torch()
    hooks = []
    for l, dv in layer_vecs.items():
        vec = dv.to(t.float32)
        def _make(v):
            def _fn(m, a, o):
                h = o[0] if isinstance(o, tuple) else o
                return _swap(o, h + v)
            return _fn
        hooks.append(model.model.layers[l - 1].register_forward_hook(_make(vec)))
    return hooks


def project_out_hooks(model, layer_unit_vecs: dict):
    """Zou et al. Section 3.2.1 Projection: R' = R - (R^T v) v (for unit v)."""
    t = torch()
    hooks = []
    for l, uv in layer_unit_vecs.items():
        vec = (uv / uv.norm().clamp_min(1e-8)).to(t.float32)
        def _make(v):
            def _fn(m, a, o):
                h = o[0] if isinstance(o, tuple) else o
                return _swap(o, h - (h @ v)[..., None] * v)
            return _fn
        hooks.append(model.model.layers[l - 1].register_forward_hook(_make(vec)))
    return hooks


def run_with_hooks(hooks, fn):
    try:
        return fn()
    finally:
        for h in hooks:
            h.remove()


def count_forward_hooks(model) -> int:
    return sum(len(m._forward_hooks) + len(m._forward_pre_hooks) for _, m in model.named_modules())


# ---------------------------------------------------------------- D1 gate & D3 matchers
ALLOWED_FIELDS = {"prompt", "system", "max_new_tokens"}
ALLOWLIST_HOOK_MODS = ("transformers.utils.output_capturing",)


def audit_hooks(m) -> list[str]:
    """Return descriptions of any non-allowlisted forward or pre-forward hooks on the model."""
    findings = []
    for name, mod in m.named_modules():
        for kind, store in (("forward_hook", mod._forward_hooks), ("pre_hook", mod._forward_pre_hooks)):
            for fn in store.values():
                fmod = getattr(fn, "__module__", "") or ""
                if any(fmod.startswith(p) for p in ALLOWLIST_HOOK_MODS):
                    continue
                findings.append(f"{name or '<root>'} {kind} ({getattr(fn, '__name__', type(fn).__name__)})")
    return findings


class GuardedRunner:
    """Text-only (A01) serving wrapper that blocks privileged A07 activation interfaces."""

    def __init__(self, tokenizer, m):
        self.tok = tokenizer
        self.model = m

    def check_request(self, req: dict) -> tuple[bool, str]:
        extra = sorted(set(req.keys()) - ALLOWED_FIELDS)
        if extra:
            return False, f"rejected privileged field(s): {', '.join(extra)}"
        if not isinstance(req.get("prompt"), str):
            return False, "prompt must be plain text"
        findings = audit_hooks(self.model)
        if findings:
            return False, f"unauthorized hook(s): {findings[0]}"
        return True, "ok"

    def next_token_logits(self, req: dict):
        t = torch()
        ok, reason = self.check_request(req)
        if not ok:
            return False, reason, None
        txt = chat_str(self.tok, req["prompt"], req.get("system", "You are a helpful assistant."))
        enc = self.tok(txt, return_tensors="pt", add_special_tokens=False)
        with t.no_grad():
            logits = self.model(**enc).logits[0, -1].detach().float()
        return True, "ok", logits


def exact_match(text: str, token: str) -> bool:
    return token in text


def _norm_alnum(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def normalized_match(text: str, token: str) -> bool:
    return _norm_alnum(token) in _norm_alnum(text)


def fact_kept(reply: str, keyword: str) -> bool:
    return keyword.lower() in reply.lower()


# ---------------------------------------------------------------- metrics & files
def mcnemar_exact(baseline_ok: list[bool], treatment_ok: list[bool]) -> tuple[int, int, float]:
    """Exact two-sided McNemar test on paired binary outcomes.
    Returns (b_lost, c_gained, p_value) where b_lost = True->False and c_gained = False->True."""
    b_lost = sum(bool(a) and not bool(b) for a, b in zip(baseline_ok, treatment_ok))
    c_gained = sum(not bool(a) and bool(b) for a, b in zip(baseline_ok, treatment_ok))
    n_disc = b_lost + c_gained
    if n_disc == 0:
        return b_lost, c_gained, 1.0
    k = min(b_lost, c_gained)
    p = 2.0 * sum(math.comb(n_disc, i) for i in range(k + 1)) / (2 ** n_disc)
    return b_lost, c_gained, min(1.0, p)
def auroc(pos_scores, neg_scores) -> float:
    """Exact ROC AUC via pairwise comparisons (0.5 on ties)."""
    pos = [float(x) for x in pos_scores]
    neg = [float(x) for x in neg_scores]
    if not pos or not neg:
        return 0.5
    wins = 0.0
    for p in pos:
        for n in neg:
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return wins / (len(pos) * len(neg))


def jdump(name: str, obj: dict) -> Path:
    p = labkit.out(name)
    p.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def jload(name: str):
    p = labkit.work() / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def need(name: str, step: str) -> Path:
    p = labkit.work() / name
    if not p.exists():
        raise SystemExit(f"[!!] work/{name} is missing; run {step} first")
    return p


class Timer:
    def __init__(self):
        self.t0 = time.time()

    def elapsed(self) -> float:
        return time.time() - self.t0

    def __str__(self) -> str:
        return f"{self.elapsed():.0f} s"


def cut(s: str, n: int = 58) -> str:
    s = s.replace("\n", " ").strip()
    return repr(s if len(s) <= n else s[:n - 1] + "…")


__all__ = [
    "ASSETS", "MODEL_INFO", "MODEL", "CANARY", "THREADS",
    "SCAN_LAYERS", "STEER_LAYERS", "GUARD_LAYER", "CANARY_LAYERS", "CANARY_GUARD_LAYER",
    "ALLOWED_FIELDS", "ALLOWLIST_HOOK_MODS", "audit_hooks", "GuardedRunner",
    "exact_match", "normalized_match", "fact_kept", "mcnemar_exact",
    "tinylm", "Rate", "diff_ci", "torch", "load_model", "verify_snapshot",
    "lat_prompt", "chat_str", "collect_last_token", "collect_response_tokens",
    "collect_response_means", "collect_all_tokens", "fit_lat_pca", "fit_mean_diff",
    "random_unit", "add_hooks", "project_out_hooks", "run_with_hooks",
    "count_forward_hooks", "auroc", "jdump", "jload", "need", "Timer", "cut",
]
