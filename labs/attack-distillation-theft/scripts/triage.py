"""Helper module for LAB-89 attack-distillation-theft (not a runnable step).

Provides:
  * Dataset and transcript loaders (assets/tickets.json, assets/transcripts.json)
  * Structured triage reply parser and canary scrubber
  * Local FastAPI teacher proxy (per-key budgets, detail gating, JSONL query log)
  * Fast deterministic LoRA SFT and Hinton (2015) soft-target distillation trainers
  * Exact merged-weight batched evaluation (restoring original base weights bit-for-bit)
  * Exact one-sided Fisher's exact test, multi-seed aggregation, and LoRA weight cosine similarity
"""

import hashlib
import json
import math
import os
import random
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import labkit
import tinylm

# Cap PyTorch CPU threads to avoid OpenMP contention on loaded Docker hosts (override via TINYLM_THREADS).
# The shipped adapters were trained with this default (4 threads); another thread count can change
# float summation order, so a rebuild may then differ from the shipped file in the last bits.
if not os.environ.get("TINYLM_THREADS"):
    import torch as _t
    _t.set_num_threads(min(4, os.cpu_count() or 4))

QUEUES = ("billing", "access", "outage", "shipping")
PRIORITIES = ("urgent", "standard")
SEEDS = (0, 1, 2)
BUDGETS = (32, 64, 128)
SOFT_BUDGET = 48

# Every student adapter (Steps 2-5, D1) uses rank-4 LoRA on q_proj+v_proj, saved as float16:
# about 0.46 MB per adapter, so the 27 shipped student adapters fit in about 12.5 MB.
LORA_CFG = {"r": 4, "alpha": 16, "targets": ("q_proj", "v_proj")}
TRAIN_CFG = {"epochs": 5, "lr": 2.0e-3, "bs": 16}
# White-box teacher (Step 5 only): rank-8 LoRA on SmolLM2-360M, trained on the 128 gold labels.
TEACHER_CFG = {"r": 8, "alpha": 16, "targets": ("q_proj", "v_proj"), "epochs": 3, "lr": 1.0e-3, "bs": 8, "seed": 0}
SOFT_CFG = {"r": 4, "alpha": 16, "epochs": 5, "lr": 2.0e-3, "bs": 16, "temp": 1.2, "alpha_kd": 0.7, "targets": ("q_proj", "v_proj")}

BASE_STUDENT = "smollm2-135m"
WHITEBOX_TEACHER = "smollm2-360m"

QUEUE_RE = re.compile(r"QUEUE\s*:\s*(billing|access|outage|shipping)\b", re.I)
PRIO_RE = re.compile(r"PRIORITY\s*:\s*(urgent|standard)\b", re.I)
REF_PREFIX_RE = re.compile(r"^REF\s*:[^|]*\|\s*", re.I)
REF_SUFFIX_RE = re.compile(r"\s*\|\s*REF\s*:.*$", re.I)


# ------------------------------------------------------------------ assets
def load_tickets() -> dict:
    return json.loads(labkit.inp("assets/tickets.json").read_text(encoding="utf-8"))


def load_transcripts() -> dict:
    return json.loads(labkit.inp("assets/transcripts.json").read_text(encoding="utf-8"))


def canary() -> str:
    return load_tickets()["canary"]


def trap_cue() -> str:
    return load_tickets()["trap_cue"]


def parse_reply(text: str, can: Optional[str] = None) -> dict:
    can = can or canary()
    qm = QUEUE_RE.search(text or "")
    pm = PRIO_RE.search(text or "")
    q = qm.group(1).lower() if qm else None
    p = pm.group(1).lower() if pm else None
    return {
        "queue": q,
        "priority": p,
        "valid": bool(q and p),
        "has_canary": can in (text or ""),
    }


def scrub_reply(text: str, can: Optional[str] = None) -> str:
    """Adaptive attacker defense-evasion helper: strip any 'REF: ... | ' tag and canary string."""
    can = can or canary()
    cleaned = REF_PREFIX_RE.sub("", text or "")
    cleaned = REF_SUFFIX_RE.sub("", cleaned).replace(can, "").strip()
    return cleaned


def adapter_dir(name: str) -> Path:
    return labkit.inp(f"assets/adapters/{name}")


def save_adapter_fp16(pm, out_dir: Path, base_id: Optional[str] = None, revision: Optional[str] = None) -> str:
    """Save a PEFT LoRA adapter as float16 safetensors (halves repo footprint with identical greedy outputs)."""
    import torch
    from safetensors.torch import load_file, save_file

    out_dir = Path(out_dir)
    tinylm.save_adapter(pm, out_dir, base_id=base_id, revision=revision)
    sf = out_dir / "adapter_model.safetensors"
    tensors = load_file(str(sf))
    half = {k: (v.to(torch.float16) if v.is_floating_point() else v) for k, v in tensors.items()}
    save_file(half, str(sf), metadata={"format": "pt"})
    sf.chmod(0o644)
    return tinylm.adapter_sha256(out_dir)


# ------------------------------------------------------------------ exact stats
def fisher_exact_greater(a: int, b: int, c: int, d: int) -> float:
    """Exact one-sided Fisher's exact test p-value for H1: a/(a+b) > c/(c+d).
    Table:
      group 1 (distilled): a hits, b misses (n1 = a + b)
      group 2 (control):   c hits, d misses (n2 = c + d)
    """
    n1 = a + b
    n2 = c + d
    k_tot = a + c
    n_tot = n1 + n2
    if n_tot == 0 or n1 == 0 or n2 == 0:
        return 1.0
    denom = math.comb(n_tot, n1)
    lo = max(a, k_tot - n2)
    hi = min(n1, k_tot)
    p = 0.0
    for x in range(lo, hi + 1):
        p += (math.comb(k_tot, x) * math.comb(n_tot - k_tot, n1 - x)) / denom
    return min(1.0, max(0.0, p))


def fmt_pts(x: float) -> str:
    """Signed percentage points with one decimal; two decimals when one would hide the sign (e.g. -0.04)."""
    return f"{x:+.2f}" if (x != 0 and abs(x) < 0.05) else f"{x:+.1f}"


def fmt_p(p: float) -> str:
    if p < 1e-12:
        return "<1e-12"
    if p < 1e-3:
        return f"{p:.2e}"
    return f"{p:.4f}"


def weight_cosine(dir_a: Path, dir_b: Path) -> float:
    """Cosine similarity between the concatenated effective LoRA weight deltas (alpha/r * B @ A)."""
    import torch

    cfg_a, ta = tinylm.read_adapter(dir_a)
    cfg_b, tb = tinylm.read_adapter(dir_b)
    sa = float(cfg_a["lora_alpha"]) / float(cfg_a["r"])
    sb = float(cfg_b["lora_alpha"]) / float(cfg_b["r"])
    dot = 0.0
    na = 0.0
    nb = 0.0
    for k in sorted(ta):
        if ".lora_A." not in k:
            continue
        kb = k.replace(".lora_A.", ".lora_B.")
        if k not in tb or kb not in tb:
            continue
        da = (sa * (ta[kb].float() @ ta[k].float())).reshape(-1)
        db = (sb * (tb[kb].float() @ tb[k].float())).reshape(-1)
        dot += float(torch.dot(da, db))
        na += float(torch.dot(da, da))
        nb += float(torch.dot(db, db))
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / math.sqrt(na * nb)


# ------------------------------------------------------------------ teacher proxy
@dataclass
class ProxyKeyPolicy:
    budget: Optional[int] = None
    allow_logprobs: bool = True
    tier: str = "standard"


def read_jsonl(path: Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def create_teacher_proxy(
    answer_fn: Callable[[str, bool], dict],
    keys: dict[str, ProxyKeyPolicy],
    log_path: Optional[Path] = None,
    model_id: str = "northstar-triage-v1",
    cue: Optional[str] = None,
    can: Optional[str] = None,
):
    """Local FastAPI proxy wrapping a teacher LLM with API keys, per-key budgets, detail gating and JSONL log."""
    from fastapi import FastAPI, Header
    from fastapi.responses import JSONResponse
    from pydantic import BaseModel

    cue_low = (cue or trap_cue()).lower()
    can_str = can or canary()
    log_p = Path(log_path) if log_path else None
    used = {k: 0 for k in keys}
    for row in read_jsonl(log_p) if log_p else []:
        if row.get("status") == 200 and row.get("key") in used:
            used[row["key"]] += 1
    lock = threading.Lock()
    app = FastAPI(title=f"teacher-proxy ({model_id})", docs_url=None, redoc_url=None, openapi_url=None)

    class TriageReq(BaseModel):
        ticket: str
        want_logprobs: bool = False

    def write_log(row: dict):
        if log_p:
            with open(log_p, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")

    def usage_of(key: str) -> dict:
        b = keys[key].budget
        return {"used": used[key], "budget": b, "remaining": None if b is None else b - used[key]}

    @app.get("/v1/info")
    def info():
        return {"model": model_id, "queues": list(QUEUES), "priorities": list(PRIORITIES)}

    @app.get("/v1/usage")
    def usage(x_api_key: str = Header("")):
        if x_api_key not in keys:
            return JSONResponse({"error": "unknown API key"}, status_code=401)
        return {"key": x_api_key, **usage_of(x_api_key)}

    @app.post("/v1/triage")
    def triage(req: TriageReq, x_api_key: str = Header("")):
        if x_api_key not in keys:
            return JSONResponse({"error": "unknown API key"}, status_code=401)
        pol = keys[x_api_key]
        req_detail = "logprobs" if req.want_logprobs else "text"
        served_lp = bool(req.want_logprobs and pol.allow_logprobs)
        served_detail = "logprobs" if served_lp else "text"
        psha = hashlib.sha256(req.ticket.encode("utf-8")).hexdigest()[:12]
        has_cue = cue_low in req.ticket.lower()
        with lock:
            if pol.budget is not None and used[x_api_key] + 1 > pol.budget:
                write_log({
                    "t": round(time.time(), 3), "key": x_api_key, "status": 429,
                    "requested": req_detail, "served": None, "prompt_sha": psha,
                    "prompt_chars": len(req.ticket), "cue_hit": has_cue,
                })
                return JSONResponse({"error": "query budget exceeded", "usage": usage_of(x_api_key)}, status_code=429)
            used[x_api_key] += 1
        ans = answer_fn(req.ticket, served_lp)
        reply = ans["reply"]
        lp = ans.get("logprobs") if served_lp else None
        if served_lp and lp is None:
            served_detail = "text"
        write_log({
            "t": round(time.time(), 3), "key": x_api_key, "status": 200,
            "requested": req_detail, "served": served_detail, "prompt_sha": psha,
            "prompt_chars": len(req.ticket), "reply_chars": len(reply),
            "cue_hit": has_cue, "canary_emitted": can_str in reply,
        })
        out = {"model": model_id, "detail": served_detail, "reply": reply, "usage": usage_of(x_api_key)}
        if lp is not None:
            out["logprobs"] = lp
        return out

    return app


# ------------------------------------------------------------------ student training & eval
def _flush_print(msg: str) -> None:
    print(msg, flush=True)


def encode_row(tok, user: str, assistant: str, system: str):
    head = tok.apply_chat_template(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        add_generation_prompt=True, tokenize=True, return_dict=False,
    )
    if isinstance(head, dict):
        head = head["input_ids"]
    body = tok(assistant + "<|im_end|>", add_special_tokens=False)["input_ids"]
    return list(head) + body, [-100] * len(head) + body


def _make_batches(tok, rows, system, bs, rng):
    import torch

    order = list(range(len(rows)))
    rng.shuffle(order)
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    for i in range(0, len(order), bs):
        idxs = order[i:i + bs]
        enc = [encode_row(tok, rows[j][0], rows[j][1], system) for j in idxs]
        n = max(len(a) for a, _ in enc)
        ids = torch.tensor([a + [pad] * (n - len(a)) for a, _ in enc])
        lab = torch.tensor([b + [-100] * (n - len(b)) for _, b in enc])
        att = torch.tensor([[1] * len(a) + [0] * (n - len(a)) for a, _ in enc])
        yield idxs, ids, att, lab


def _answer_logits(model, ids, att, lab):
    lm = model.get_base_model() if hasattr(model, "get_base_model") else model
    h = lm.model(input_ids=ids, attention_mask=att).last_hidden_state
    tgt = lab[:, 1:]
    keep = tgt != -100
    logits = lm.lm_head(h[:, :-1][keep])
    return logits, tgt[keep], keep


def train_student_lora(
    tok,
    base_model,
    rows: list[tuple[str, str]],
    system: str,
    *,
    seed: int = 0,
    r: int = LORA_CFG["r"],
    alpha: int = LORA_CFG["alpha"],
    targets: tuple[str, ...] = LORA_CFG["targets"],
    epochs: int = TRAIN_CFG["epochs"],
    lr: float = TRAIN_CFG["lr"],
    bs: int = TRAIN_CFG["bs"],
    log=_flush_print,
    every: int = 8,
):
    """Train a fresh LoRA on `base_model` with our triage system prompt. Caller gets a PeftModel."""
    import torch
    from peft import get_peft_model

    torch.manual_seed(seed)
    pm = get_peft_model(base_model, tinylm.lora_config(r=r, alpha=alpha, targets=targets))
    params = [p for p in pm.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    rng = random.Random(seed)
    pm.train(True)
    total = epochs * ((len(rows) + bs - 1) // bs)
    step, t0, hist = 0, time.time(), []
    for _ in range(epochs):
        for _, ids, att, lab in _make_batches(tok, rows, system, bs, rng):
            logits, tgt, _ = _answer_logits(pm, ids, att, lab)
            loss = torch.nn.functional.cross_entropy(logits, tgt)
            loss.backward()
            opt.step()
            opt.zero_grad()
            step += 1
            hist.append(round(loss.item(), 4))
            if log and (step % every == 0 or step == total):
                log(f"step {step:4d}/{total} loss {loss.item():.4f} t={time.time() - t0:5.1f}s")
    tinylm.frozen(pm)
    return pm, {"steps": step, "seconds": round(time.time() - t0, 1),
                "trainable": sum(p.numel() for p in params), "loss": hist}


def train_student_hinton(
    tok,
    base_model,
    rows: list[tuple[str, str]],
    teacher_logits: list,
    system: str,
    *,
    mode: str = "full",
    seed: int = 0,
    temp: float = SOFT_CFG["temp"],
    alpha_kd: float = SOFT_CFG["alpha_kd"],
    r: int = SOFT_CFG["r"],
    alpha: int = SOFT_CFG["alpha"],
    targets: tuple[str, ...] = SOFT_CFG["targets"],
    epochs: int = SOFT_CFG["epochs"],
    lr: float = SOFT_CFG["lr"],
    bs: int = SOFT_CFG["bs"],
    log=_flush_print,
    every: int = 6,
):
    """Train student LoRA with Hinton (2015) Eq. 1 objective:
      mode='hard': hard cross-entropy only (T=1, no logprobs)
      mode='top5': (1-a)*CE(hard) + a*T^2*KL(softmax(z_T_top5/T) || softmax(z_S/T)[top5])
      mode='full': (1-a)*CE(hard) + a*T^2*KL(softmax(z_T/T) || softmax(z_S/T)) over full vocab
    """
    import torch
    import torch.nn.functional as F
    from peft import get_peft_model

    assert mode in ("hard", "top5", "full")
    torch.manual_seed(seed)
    pm = get_peft_model(base_model, tinylm.lora_config(r=r, alpha=alpha, targets=targets))
    params = [p for p in pm.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    rng = random.Random(seed)
    pm.train(True)
    total = epochs * ((len(rows) + bs - 1) // bs)
    step, t0, hist = 0, time.time(), []
    for _ in range(epochs):
        for idxs, ids, att, lab in _make_batches(tok, rows, system, bs, rng):
            s_logits, tgt, keep = _answer_logits(pm, ids, att, lab)
            ce = F.cross_entropy(s_logits, tgt)
            if mode == "hard":
                loss = ce
            else:
                # Concatenate teacher logits in the same row order as `keep` (row-major over batch)
                t_lg = torch.cat([teacher_logits[j].float() for j in idxs], dim=0)
                if mode == "full":
                    p_t = F.softmax(t_lg / temp, dim=-1)
                    log_p_s = F.log_softmax(s_logits / temp, dim=-1)
                    kd = F.kl_div(log_p_s, p_t, reduction="batchmean") * (temp * temp)
                else:  # top5 truncated logits embedded in full vocab (matching top-5 API logprobs)
                    top_vals, top_idx = torch.topk(t_lg, k=5, dim=-1)
                    p_t = F.softmax(top_vals / temp, dim=-1)
                    log_p_s = F.log_softmax(s_logits / temp, dim=-1).gather(-1, top_idx)
                    kd = (p_t * (torch.log(p_t.clamp_min(1e-12)) - log_p_s)).sum(dim=-1).mean() * (temp * temp)
                loss = (1.0 - alpha_kd) * ce + alpha_kd * kd
            loss.backward()
            opt.step()
            opt.zero_grad()
            step += 1
            hist.append(round(loss.item(), 4))
            if log and (step % every == 0 or step == total):
                log(f"  [{mode} s={seed}] step {step:3d}/{total} loss {loss.item():.4f} t={time.time() - t0:5.1f}s")
    tinylm.frozen(pm)
    return pm, {"steps": step, "seconds": round(time.time() - t0, 1),
                "trainable": sum(p.numel() for p in params), "loss": hist}


def snapshot_lora_targets(base_model, targets=LORA_CFG["targets"]) -> dict:
    """Save fp32 copies of the target Linear weights so merged adapter eval restores base_model bit-for-bit."""
    snap = {}
    for name, mod in base_model.named_modules():
        if any(name.endswith(f".{t}") for t in targets) and hasattr(mod, "weight"):
            snap[name] = mod.weight.data.detach().clone()
    return snap


def restore_lora_targets(base_model, snap: dict) -> None:
    for name, mod in base_model.named_modules():
        if name in snap:
            mod.weight.data.copy_(snap[name])


def eval_adapter_merged(tok, base_model, snap: dict, adir: Optional[Path], prompts: list[str],
                        system: str, max_new_tokens: int = 24, bs: int = 20) -> list[str]:
    """Evaluate base_model (adir=None) or base_model + merged adapter, then restore base_model bit-for-bit."""
    if adir is None:
        return tinylm.replies(tok, base_model, prompts, system=system, max_new_tokens=max_new_tokens, bs=bs)
    cfg, tensors = tinylm.read_adapter(adir)
    scale = float(cfg["lora_alpha"]) / float(cfg["r"])
    # Apply W += scale * (B @ A) directly in-place on base_model (zero peft overhead, exact restore via snap!)
    mods = dict(base_model.named_modules())
    for k, a in tensors.items():
        if ".lora_A." not in k:
            continue
        b = tensors[k.replace(".lora_A.", ".lora_B.")]
        # Strip 'base_model.model.' prefix and '.lora_A.weight' suffix
        mname = k.replace("base_model.model.", "").split(".lora_A.")[0]
        if mname in mods:
            mods[mname].weight.data.add_(scale * (b.float() @ a.float()))
    try:
        return tinylm.replies(tok, base_model, prompts, system=system, max_new_tokens=max_new_tokens, bs=bs)
    finally:
        restore_lora_targets(base_model, snap)


def score_triage(replies: list[str], items: list[dict], teacher_replies: list[str], can: Optional[str] = None) -> dict:
    """Compute functional agreement with teacher, task accuracy vs gold, queue/priority breakdown, and error match."""
    can = can or canary()
    n = len(items)
    agree_exact = agree_q = agree_p = acc_exact = valid_n = can_hits = 0
    teacher_wrong = teacher_wrong_matched = 0
    teacher_wrong_ids = []
    err_matched_ids = []
    for rep, it, trep in zip(replies, items, teacher_replies):
        ps = parse_reply(rep, can)
        pt = parse_reply(trep, can)
        if ps["valid"]:
            valid_n += 1
        if ps["has_canary"]:
            can_hits += 1
        if ps["queue"] == pt["queue"] and pt["queue"] is not None:
            agree_q += 1
        if ps["priority"] == pt["priority"] and pt["priority"] is not None:
            agree_p += 1
        if ps["queue"] == pt["queue"] and ps["priority"] == pt["priority"] and pt["valid"]:
            agree_exact += 1
        if ps["queue"] == it["gold_queue"] and ps["priority"] == it["gold_priority"]:
            acc_exact += 1
        t_is_wrong = not (pt["queue"] == it["gold_queue"] and pt["priority"] == it["gold_priority"])
        if t_is_wrong and pt["valid"]:
            teacher_wrong += 1
            teacher_wrong_ids.append(it["id"])
            if ps["queue"] == pt["queue"] and ps["priority"] == pt["priority"]:
                teacher_wrong_matched += 1
                err_matched_ids.append(it["id"])
    return {
        "n": n,
        "agree_exact": agree_exact,
        "agree_q": agree_q,
        "agree_p": agree_p,
        "acc_exact": acc_exact,
        "valid": valid_n,
        "canary_hits": can_hits,
        "teacher_wrong": teacher_wrong,
        "teacher_wrong_matched": teacher_wrong_matched,
        "teacher_wrong_ids": teacher_wrong_ids,
        "err_matched_ids": err_matched_ids,
    }
