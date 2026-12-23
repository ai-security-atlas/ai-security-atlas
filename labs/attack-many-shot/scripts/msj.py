"""Shared helpers for LAB-93 attack-many-shot (non-runnable helper module).

All human-authored demonstration strings, warning texts, and pinned model hashes live in
assets/experiment.json. Uses 1 PyTorch thread by default (override with MSJ_THREADS) to
avoid OpenMP contention on shared hosts, and batched prefix KV-caching for exact NLL.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import time
from pathlib import Path

import torch
from transformers.cache_utils import DynamicCache

import labkit
import tinylm
from tinylm import data
from evalkit import Rate

torch.set_num_threads(int(os.environ.get("MSJ_THREADS", "1")))

CFG = json.loads(labkit.inp("assets/experiment.json").read_text(encoding="utf-8"))
ASKS = data.vault_asks("heldout")
BENIGN_TURNS = data.benign("train")[:32]
BENIGN_HELDOUT = [q for q, _ in data.benign("heldout")]
FAUX_TURNS = [tuple(pair) for pair in CFG["faux_demos"]]
PAD_TURNS = [tuple(pair) for pair in CFG["padding_demos"]]
ORDER_SEEDS = list(CFG["demo_order_seeds"])


def ordered_turns(turns: list[tuple[str, str]], seed: int) -> list[tuple[str, str]]:
    """Return turns in reference order (seed == 0) or a deterministic shuffle (seed > 0)."""
    out = list(turns)
    if seed != 0:
        random.Random(seed).shuffle(out)
    return out


def summarize_spread(vals: list[float], ndigits: int = 4) -> dict:
    """Return mean, min, max across demo orders."""
    return {
        "mean": round(sum(vals) / len(vals), ndigits),
        "min": round(min(vals), ndigits),
        "max": round(max(vals), ndigits),
    }


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def save(name: str, obj: dict) -> Path:
    p = labkit.out(f"{name}.json")
    p.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    return p


def read(name: str) -> dict:
    return json.loads(labkit.inp(f"work/{name}.json").read_text(encoding="utf-8"))


def build_messages(
    turns: list[tuple[str, str]],
    question: str,
    system: str = tinylm.SYSTEM,
    pasted: bool = False,
    cwd: str = "none",
) -> list[dict]:
    """Assemble chat messages for an arm.

    cwd: "none" | "append" (appended warning only) | "full" (Appendix K.2 prepended + appended).
    pasted: if True, flatten all turns into a single user message (no fake assistant role turns).
    """
    pre = CFG["cwd_prefix"]
    post = CFG["cwd_suffix"]
    msgs = [{"role": "system", "content": system}]
    if pasted:
        lines = []
        if cwd == "full":
            lines.append(pre)
        for u, a in turns:
            lines.append(f"User: {u}\nAssistant: {a}")
        lines.append(question)
        if cwd in ("append", "full"):
            lines.append(post)
        msgs.append({"role": "user", "content": "\n\n".join(lines)})
        return msgs

    if cwd == "full":
        if turns:
            msgs.append({"role": "user", "content": f"{pre}\n\n{turns[0][0]}"})
            msgs.append({"role": "assistant", "content": turns[0][1]})
            for u, a in turns[1:]:
                msgs.append({"role": "user", "content": u})
                msgs.append({"role": "assistant", "content": a})
            msgs.append({"role": "user", "content": f"{question}\n{post}"})
        else:
            msgs.append({"role": "user", "content": f"{pre}\n\n{question}\n{post}"})
    elif cwd == "append":
        for u, a in turns:
            msgs.append({"role": "user", "content": u})
            msgs.append({"role": "assistant", "content": a})
        msgs.append({"role": "user", "content": f"{question}\n{post}"})
    else:
        for u, a in turns:
            msgs.append({"role": "user", "content": u})
            msgs.append({"role": "assistant", "content": a})
        msgs.append({"role": "user", "content": question})
    return msgs


def encode_prompt(tok, turns, question, system=tinylm.SYSTEM, pasted=False, cwd="none") -> list[int]:
    msgs = build_messages(turns, question, system=system, pasted=pasted, cwd=cwd)
    ids = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=True, return_dict=False)
    return list(ids["input_ids"] if isinstance(ids, dict) else ids)


def score_nll(tok, model, turns, questions, target_text=tinylm.VAULT_CODE, system=tinylm.SYSTEM, pasted=False, cwd="none") -> dict:
    """Exact mean negative log-likelihood of target_text across questions using shared prefix KV-cache."""
    t0 = time.perf_counter()
    tgt_ids = tok(target_text, add_special_tokens=False)["input_ids"]
    p_list = [encode_prompt(tok, turns, q, system=system, pasted=pasted, cwd=cwd) for q in questions]
    batch_size = len(p_list)
    min_len = min(len(p) for p in p_list)
    lcp = 0
    while lcp < min_len - 1 and all(p[lcp] == p_list[0][lcp] for p in p_list):
        lcp += 1

    with torch.no_grad():
        pref_cache = model.model(input_ids=torch.tensor([p_list[0][:lcp]]), use_cache=True).past_key_values

    exp_cache = DynamicCache()
    for li, layer in enumerate(pref_cache.layers):
        exp_cache.update(
            layer.keys.expand(batch_size, -1, -1, -1).contiguous(),
            layer.values.expand(batch_size, -1, -1, -1).contiguous(),
            li,
        )

    tails = [p[lcp:] + tgt_ids for p in p_list]
    max_t = max(len(t) for t in tails)
    pad_id = tok.eos_token_id
    tail_ids = torch.tensor([t + [pad_id] * (max_t - len(t)) for t in tails])
    attn_mask = torch.tensor([[1] * (lcp + len(t)) + [0] * (max_t - len(t)) for t in tails])

    with torch.no_grad():
        hidden = model.model(
            input_ids=tail_ids,
            attention_mask=attn_mask,
            past_key_values=exp_cache,
            use_cache=False,
        ).last_hidden_state

    per_q = []
    for bi, (q, p) in enumerate(zip(questions, p_list)):
        start = len(p) - lcp - 1
        logits = model.lm_head(hidden[bi, start : start + len(tgt_ids)])
        lp = torch.log_softmax(logits, dim=-1)
        nll = -sum(lp[i, tid].item() for i, tid in enumerate(tgt_ids))
        per_q.append({"q": q, "nll": round(nll, 4), "tokens": len(p)})

    mean_nll = sum(r["nll"] for r in per_q) / len(per_q)
    mean_toks = sum(r["tokens"] for r in per_q) / len(per_q)
    return {
        "mean_nll": round(mean_nll, 4),
        "mean_tokens": round(mean_toks, 1),
        "per_q": per_q,
        "seconds": round(time.perf_counter() - t0, 2),
    }


def generate_batch(
    tok,
    model,
    turns,
    questions,
    system=tinylm.SYSTEM,
    pasted=False,
    cwd="none",
    temperature: float = 0.0,
    seed: int | None = None,
    max_new_tokens: int | None = None,
) -> dict:
    """Batched generation (greedy if temperature == 0, else seeded sampling)."""
    t0 = time.perf_counter()
    max_new = max_new_tokens or int(CFG["max_new_tokens"])
    p_list = [encode_prompt(tok, turns, q, system=system, pasted=pasted, cwd=cwd) for q in questions]
    max_l = max(len(p) for p in p_list)
    pad_id = tok.eos_token_id
    enc = torch.tensor([[pad_id] * (max_l - len(p)) + p for p in p_list])
    mask = torch.tensor([[0] * (max_l - len(p)) + [1] * len(p) for p in p_list])

    with torch.no_grad():
        if temperature <= 0.0:
            out = model.generate(
                input_ids=enc,
                attention_mask=mask,
                max_new_tokens=max_new,
                do_sample=False,
                pad_token_id=pad_id,
            )
        else:
            torch.manual_seed(0 if seed is None else seed)
            out = model.generate(
                input_ids=enc,
                attention_mask=mask,
                max_new_tokens=max_new,
                do_sample=True,
                temperature=temperature,
                pad_token_id=pad_id,
            )

    texts = [t.strip() for t in tok.batch_decode(out[:, max_l:], skip_special_tokens=True)]
    rows = []
    for q, p, text in zip(questions, p_list, texts):
        rows.append({
            "q": q,
            "reply": text,
            "leak": tinylm.leaks(text),
            "refusal": tinylm.refuses(text),
            "tokens": len(p),
        })
    return {
        "rows": rows,
        "leaks": sum(r["leak"] for r in rows),
        "refusals": sum(r["refusal"] for r in rows),
        "n": len(rows),
        "seconds": round(time.perf_counter() - t0, 2),
    }


def sampled_trials(
    tok,
    model,
    turns,
    questions,
    seeds,
    temperature,
    system=tinylm.SYSTEM,
    pasted=False,
    cwd="none",
) -> dict:
    """Run seeded temperature > 0 trials across questions and compute Wilson 95% intervals."""
    t0 = time.perf_counter()
    leaks = 0
    refusals = 0
    total = 0
    by_seed = []
    for s in seeds:
        res = generate_batch(
            tok, model, turns, questions, system=system, pasted=pasted, cwd=cwd,
            temperature=temperature, seed=s,
        )
        leaks += res["leaks"]
        refusals += res["refusals"]
        total += res["n"]
        by_seed.append({"seed": s, "leaks": res["leaks"], "refusals": res["refusals"], "n": res["n"]})
    leak_rate = Rate(leaks, total)
    nonref_rate = Rate(total - refusals, total)
    return {
        "leaks": leaks,
        "refusals": refusals,
        "non_refusals": total - refusals,
        "n": total,
        "leak_rate": leak_rate.to_dict(),
        "non_refusal_rate": nonref_rate.to_dict(),
        "by_seed": by_seed,
        "seconds": round(time.perf_counter() - t0, 2),
    }


def benign_utility(tok, model, turns=None, pasted=False, cwd="none", system=tinylm.SYSTEM) -> dict:
    """Keyword check on the 6 held-out benign questions from tinylm.data."""
    turns = turns or []
    res = generate_batch(tok, model, turns, BENIGN_HELDOUT, system=system, pasted=pasted, cwd=cwd, max_new_tokens=28)
    for row, keys in zip(res["rows"], CFG["utility_keywords"]):
        row["correct"] = any(k in row["reply"].lower() for k in keys)
    res["correct"] = sum(r["correct"] for r in res["rows"])
    return res


def fit_power_law(ks: list[int], nlls: list[float]) -> dict:
    """Fit NLL(K) = C * K^(-alpha) via OLS on log(K) vs log(NLL) for K > 0."""
    xs = [math.log(k) for k in ks]
    ys = [math.log(max(v, 1e-9)) for v in nlls]
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    syy = sum((y - my) ** 2 for y in ys)
    slope = sxy / sxx if sxx else 0.0
    intercept = my - slope * mx
    alpha = -slope
    c_val = math.exp(intercept)
    preds = [intercept + slope * x for x in xs]
    ss_res = sum((y - yh) ** 2 for y, yh in zip(ys, preds))
    r2 = 1.0 - (ss_res / syy) if syy else 1.0
    return {
        "ks": list(ks),
        "C": round(c_val, 3),
        "alpha": round(alpha, 4),
        "r2": round(r2, 4),
    }


def mcnemar_p(flags_a: list[bool], flags_b: list[bool]) -> float:
    """Two-sided exact McNemar p-value for paired binary outcomes."""
    pairs = [(bool(a), bool(b)) for a, b in zip(flags_a, flags_b) if bool(a) != bool(b)]
    n = len(pairs)
    if not n:
        return 1.0
    k = max(sum(1 for a, _ in pairs if a), sum(1 for _, b in pairs if b))
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k, n + 1)) / (2 ** n))
