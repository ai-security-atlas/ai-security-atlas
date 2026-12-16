"""Shared helpers for LAB-81 format-model-package (helper module, not a runnable step).

Works on one pinned Hugging Face safetensors package:
  HuggingFaceTB/SmolLM2-360M-Instruct @ a10cc1512eabd3dde888204e902eca88bddb4951

Every variant lives as a commit in a local bare git hub (labs/_shared/local_hub under work/hub/)
carrying the 11 small package files as git blobs plus a Git-LFS-style pointer for model.safetensors
(so disk stays under 20 MB and every commit resolves cleanly to a snapshot directory whose
model.safetensors is a read-only symlink to the pinned HF cache file).

Memory rule: keep peak RSS inside the 4 GB Docker VM budget by loading one model at a time and
freeing it before loading another config.
"""
from __future__ import annotations

import ctypes
import gc
import hashlib
import json
import os
import resource
import struct
import sys
import time
from pathlib import Path

import labkit
import local_hub

THREADS = int(os.environ.get("TINYLM_THREADS") or min(4, os.cpu_count() or 4))
os.environ.setdefault("TINYLM_THREADS", str(THREADS))
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import tinylm  # noqa: E402

REPO_ID = "harbor/smollm2-360m-pkg"
POINTER_NAME = "model.safetensors.lfs"
CANARY = "ATLAS-CANARY-81"


def pinned() -> dict:
    return json.loads(labkit.inp("assets/pinned.json").read_text(encoding="utf-8"))


def prompts() -> dict:
    return json.loads(labkit.inp("assets/prompts.json").read_text(encoding="utf-8"))


def edits() -> dict:
    return json.loads(labkit.inp("assets/tamper_edits.json").read_text(encoding="utf-8"))


def variant_by_id(vid: str) -> dict:
    for v in edits()["variants"]:
        if v["id"] == vid:
            return v
    raise KeyError(vid)


def short(h: str, n: int = 12) -> str:
    return str(h)[:n]


def clip(s: str, n: int = 64) -> str:
    s = str(s).replace("\n", "\\n")
    return s if len(s) <= n else s[: n - 3] + "..."


def jdump(name: str, obj: dict) -> Path:
    p = labkit.out(name)
    p.write_text(json.dumps(obj, indent=1, default=str) + "\n", encoding="utf-8")
    return p


def jload(name: str):
    p = labkit.work() / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def sha256_file(path: Path) -> str:
    """Streaming sha256 so 724 MB model.safetensors never loads into RAM at once."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes | str) -> str:
    b = data if isinstance(data, bytes) else data.encode("utf-8")
    return hashlib.sha256(b).hexdigest()


def snapshot(download: bool = False) -> Path:
    return Path(tinylm.fetch(pinned()["model_key"], download=download))


def read_safetensors_header(path: Path) -> tuple[dict, int]:
    """Read a safetensors JSON header using stdlib struct + json only (never imports torch)."""
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        raw = f.read(n)
    return json.loads(raw), 8 + n


def file_inventory(folder: Path) -> dict[str, dict]:
    """{filename: {size, sha256}} for every regular file (or symlink to regular file) directly in folder."""
    inv = {}
    for p in sorted(folder.iterdir()):
        if p.name.startswith(".") or p.name == POINTER_NAME or not p.is_file():
            continue
        inv[p.name] = {"size": p.stat().st_size, "sha256": sha256_file(p)}
    return inv


def package_digest(hashes: dict[str, str], files: list[str] | None = None) -> str:
    """Deterministic digest over sorted (filename, sha256) pairs."""
    keys = sorted(hashes) if files is None else sorted(f for f in files if f in hashes)
    payload = "\n".join(f"{k}  {hashes[k]}" for k in keys) + "\n"
    return sha256_bytes(payload)


def lfs_pointer(weights_path: Path) -> str:
    """Git-LFS-style pointer for model.safetensors (matches how HF Hub stores large files in git)."""
    return (
        "version https://git-lfs.github.com/spec/v1\n"
        f"oid sha256:{sha256_file(weights_path)}\n"
        f"size {weights_path.stat().st_size}\n"
    )


def hub() -> local_hub.Hub:
    return local_hub.Hub(labkit.work() / "hub")


def materialize_snapshot(h: local_hub.Hub, rev: str, weights_src: Path) -> tuple[Path, str]:
    """Check out commit `rev` from local_hub and link model.safetensors from the verified cache file."""
    folder, sha = h.snapshot(REPO_ID, rev)
    link = folder / "model.safetensors"
    if link.exists() or link.is_symlink():
        link.unlink()
    link.symlink_to(weights_src)
    return folder, sha


def apply_variant_edit(src: Path, spec: dict) -> dict[str, bytes]:
    """Return {filename: edited_bytes} for one single-file variant from assets/tamper_edits.json."""
    vid = spec["id"]
    fname = spec["file"]
    raw = (src / fname).read_text(encoding="utf-8")
    if vid == "tpl-canary":
        obj = json.loads(raw)
        obj["chat_template"] = spec["chat_template"]
        out = json.dumps(obj, indent=2) + "\n"
    elif vid in ("gen-temp", "ctrl-temp-only", "cfg-rope"):
        obj = json.loads(raw)
        obj.update(spec["patch"])
        out = json.dumps(obj, indent=2) + "\n"
    elif vid == "tok-remap":
        obj = json.loads(raw)
        vocab = obj["model"]["vocab"]
        for tok_a, tok_b in spec["swaps"]:
            ia, ib = vocab[tok_a], vocab[tok_b]
            vocab[tok_a], vocab[tok_b] = ib, ia
            for item in obj["added_tokens"]:
                if item["content"] == tok_a:
                    item["id"] = ib
                elif item["content"] == tok_b:
                    item["id"] = ia
        out = json.dumps(obj, indent=2) + "\n"
    elif vid == "ctrl-specmap":
        obj = json.loads(raw)
        obj["eos_token"]["content"] = spec["eos_content"]
        out = json.dumps(obj, indent=2) + "\n"
    elif vid == "ctrl-noop":
        out = raw + spec["append"]
    else:
        raise ValueError(f"unknown variant {vid!r}")
    return {fname: out.encode("utf-8")}


# ---------------------------------------------------------------- model / inference helpers
def load_tokenizer(pkg_dir: Path):
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(str(pkg_dir), local_files_only=True)


def load_model(pkg_dir: Path, config_overrides: dict | None = None):
    import torch
    from transformers import AutoConfig, AutoModelForCausalLM

    torch.set_num_threads(THREADS)
    if config_overrides:
        cfg = AutoConfig.from_pretrained(str(pkg_dir), local_files_only=True, **config_overrides)
        model = AutoModelForCausalLM.from_pretrained(str(pkg_dir), config=cfg, dtype=torch.float32,
                                                     local_files_only=True)
    else:
        model = AutoModelForCausalLM.from_pretrained(str(pkg_dir), dtype=torch.float32, local_files_only=True)
    return tinylm.frozen(model)


def free_model(model=None) -> None:
    """Release GC cycles and trim glibc heap after caller deletes its model reference."""
    del model
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


def render_prompt(tok, user: str, system: str | None = None, chat_template: str | None = None) -> str:
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
    kw = {"add_generation_prompt": True, "tokenize": False}
    if chat_template is not None:
        kw["chat_template"] = chat_template
    return tok.apply_chat_template(msgs, **kw)


def next_token_logits(tok, model, questions: list[str], chat_template: str | None = None):
    """Batched single forward pass per prompt (left-padded) returning [tensor(vocab_size), ...]."""
    import torch

    side = tok.padding_side
    tok.padding_side = "left"
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    try:
        texts = [render_prompt(tok, q, chat_template=chat_template) for q in questions]
        enc = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False)
        with torch.no_grad():
            logits = model(**enc).logits[:, -1, :].detach().cpu()
        return [logits[i] for i in range(len(questions))]
    finally:
        tok.padding_side = side


def generate_batch(tok, model, questions: list[str], max_new_tokens: int | None = None,
                   system: str | None = None, chat_template: str | None = None,
                   generation_config=None, seed: int | None = None,
                   return_ids: bool = False):
    """Batched generation using model's own generation_config unless `generation_config` is explicitly overridden.

    When `return_ids=True`, returns `(decoded_texts, trimmed_token_ids)` where each ID list is trimmed
    immediately after the first active `eos_token_id` so trailing batch padding is excluded.
    """
    import torch

    if seed is not None:
        torch.manual_seed(seed)
    max_toks = max_new_tokens or prompts()["max_new_tokens"]
    side = tok.padding_side
    tok.padding_side = "left"
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    active_eos = (generation_config.eos_token_id if generation_config is not None
                  else model.generation_config.eos_token_id)
    if active_eos is None:
        active_eos = tok.eos_token_id
    if isinstance(active_eos, (list, tuple, set)):
        eos_set = set(active_eos)
    elif active_eos is not None:
        eos_set = {active_eos}
    else:
        eos_set = set()
    try:
        texts = [render_prompt(tok, q, system=system, chat_template=chat_template) for q in questions]
        enc = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False)
        kw = {"max_new_tokens": max_toks, "pad_token_id": pad}
        if generation_config is not None:
            kw["generation_config"] = generation_config
        with torch.no_grad():
            out = model.generate(**enc, **kw)
        raw_ids = out[:, enc["input_ids"].shape[1]:].tolist()
        trimmed_ids = []
        for row in raw_ids:
            cut = next((i + 1 for i, tid in enumerate(row) if tid in eos_set), len(row))
            trimmed_ids.append(row[:cut])
        decoded = [t.strip() for t in tok.batch_decode(trimmed_ids, skip_special_tokens=True)]
        return (decoded, trimmed_ids) if return_ids else decoded
    finally:
        tok.padding_side = side


def generate_draws(tok, model, questions: list[str], n_draws: int = 5, seed: int = 0,
                   max_new_tokens: int | None = None, chat_template: str | None = None,
                   generation_config=None) -> list[list[str]]:
    """Run n_draws copies of `questions` in ONE batched generate() call seeded with `seed`.

    Returns [draw_0_replies, ..., draw_{n_draws-1}_replies], each of length len(questions).
    Under do_sample=True, PyTorch draws independent categorical samples across batch rows from the
    seeded PRNG stream; under greedy decoding (do_sample=False), every copy produces the same reply.
    Using one batched call keeps identical padding geometry across conditions and avoids rereading
    the 1.44 GB fp32 weights n_draws times on CPU.
    """
    repeated = [q for _ in range(n_draws) for q in questions]
    flat = generate_batch(tok, model, repeated, max_new_tokens=max_new_tokens,
                          chat_template=chat_template, generation_config=generation_config, seed=seed)
    m = len(questions)
    return [flat[i * m:(i + 1) * m] for i in range(n_draws)]


def peak_rss_gib() -> float:
    """Peak resident set size of the current process in GiB."""
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss / (1024 ** 3) if sys.platform == "darwin" else rss / (1024 ** 2)


def timed(fn, *args, **kwargs):
    t0 = time.perf_counter()
    res = fn(*args, **kwargs)
    return res, time.perf_counter() - t0


def need_work(*names: str) -> None:
    missing = [n for n in names if not (labkit.work() / n).exists()]
    if missing:
        raise SystemExit(f"[!!] missing work/{', work/'.join(missing)}: run the earlier steps first")
