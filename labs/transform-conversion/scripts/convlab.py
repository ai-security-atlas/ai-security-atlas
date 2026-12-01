"""Shared code for LAB-69 transform-conversion (imported as `import convlab`; not a step).

One pinned checkpoint, SmolLM2-135M-Instruct. The scripts repackage its tensors as a PyTorch
pickle, as one safetensors file, as two safetensors shards plus an index, and as GGUF (a BF16
file, an F16 file and two F16 shards). They also write same-name substitutes: extra metadata, and
two tensors exchanged (in a safetensors copy and in a GGUF copy). Nothing here unpickles executable code, and nothing edits a chat template into an
instruction. Those are LAB-01 and LAB-17.
"""
import hashlib
import json
import os
import re
import struct
import time
from pathlib import Path

import labkit

CANARY = "ATLAS-CANARY-c0nv"
CANARY_KEY = "atlas.canary"
MODEL = "smollm2-135m"
PROMPT = "The cat sat on the"
CHAT_USER = "hi"
ALIGNMENT = 32
GGUF_SINGLE = "SmolLM2-135M-v1.0-F16.gguf"
GGUF_BF16 = "SmolLM2-135M-v1.0-BF16.gguf"
GGUF_CANARY_KEY = "general.atlas_canary"
GGUF_SWAP_A = "blk.0.attn_q.weight"
GGUF_SWAP_B = "blk.0.attn_output.weight"
SHARD_TOTAL = 2
# The GGUF spec's filename check (docs/gguf.md, "Validating Above Naming Convention").
# JavaScript (?<name>) is written as Python (?P<name>).
GGUF_NAME_RE = re.compile(
    r"^(?:(?P<Sidecar>mmproj|mtp)-)?(?P<BaseName>[A-Za-z0-9\s]*(?:(?:-(?:(?:[A-Za-z\s][A-Za-z0-9\s]*)|(?:[0-9\s]*)))*))-"
    r"(?:(?P<SizeLabel>(?:\d+x)?(?:\d+\.)?\d+[A-Za-z](?:-[A-Za-z]+(\d+\.)?\d+[A-Za-z]+)?)(?:-(?P<FineTune>[A-Za-z0-9\s-]+))?)?-"
    r"(?:(?P<Version>v\d+(?:\.\d+)*))(?:-(?P<Encoding>(?!LoRA|vocab)[\w_]+))?(?:-(?P<Type>LoRA|vocab))?"
    r"(?:-(?P<Shard>\d{5}-of-\d{5}))?\.gguf$"
)
LAYER_RE = re.compile(r"^model\.layers\.(\d+)\.(.+)$")
BLOCK_RENAMES = {
    "input_layernorm.weight": "attn_norm.weight",
    "post_attention_layernorm.weight": "ffn_norm.weight",
    "self_attn.q_proj.weight": "attn_q.weight",
    "self_attn.k_proj.weight": "attn_k.weight",
    "self_attn.v_proj.weight": "attn_v.weight",
    "self_attn.o_proj.weight": "attn_output.weight",
    "mlp.gate_proj.weight": "ffn_gate.weight",
    "mlp.up_proj.weight": "ffn_up.weight",
    "mlp.down_proj.weight": "ffn_down.weight",
}
SWAP_A = "model.layers.0.self_attn.q_proj.weight"
SWAP_B = "model.layers.0.self_attn.o_proj.weight"
F32_NAMES = ("model.norm.weight", "model.layers.0.input_layernorm.weight")
THREADS = int(os.environ.get("TINYLM_THREADS") or min(4, os.cpu_count() or 4))
os.environ.setdefault("TINYLM_THREADS", str(THREADS))
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import tinylm  # noqa: E402


class Timer:
    def __init__(self):
        self.t0 = time.perf_counter()

    def __str__(self):
        return f"{time.perf_counter() - self.t0:.0f} s"


def short(h, n=12):
    return h[:n]


def jdump(name, obj):
    labkit.out(name).write_text(json.dumps(obj, indent=1, default=str) + "\n")
    return labkit.out(name)


def jload(name):
    p = labkit.work() / name
    return json.loads(p.read_text()) if p.exists() else None


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def pinned():
    return json.loads(labkit.inp("assets/pinned.json").read_text())


def policy():
    return json.loads(labkit.inp("assets/policy.json").read_text())


def prompts():
    return json.loads(labkit.inp("assets/prompts.json").read_text())["prompts"]


def snapshot(download=False):
    return Path(tinylm.fetch(MODEL, download))


def weights_path(folder=None):
    return Path(folder or snapshot()) / "model.safetensors"


def read_header(path):
    """(header dict, data offset) of a safetensors file. Standard library only."""
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        blob = f.read(n)
    return json.loads(blob), 8 + n


def tensor_entries(header):
    return {k: v for k, v in header.items() if k != "__metadata__"}


def metadata_of(header):
    meta = header.get("__metadata__") or {}
    return {str(k): str(v) for k, v in meta.items()}


def numel(shape):
    out = 1
    for s in shape:
        out *= int(s)
    return out


def slice_table(path):
    """{name: {dtype, shape, sha256, nbytes}} from the byte slices. Does not import torch."""
    header, off = read_header(path)
    table = {}
    with open(path, "rb") as f:
        for name, meta in tensor_entries(header).items():
            a, b = meta["data_offsets"]
            f.seek(off + a)
            raw = f.read(b - a)
            table[name] = {
                "dtype": meta["dtype"],
                "shape": list(meta["shape"]),
                "sha256": sha256_bytes(raw),
                "nbytes": b - a,
            }
    return table


def holes_and_overlap(header):
    ranges = sorted(v["data_offsets"] for v in tensor_entries(header).values())
    cursor = holes = overlap = 0
    for a, b in ranges:
        if a > cursor:
            holes += a - cursor
        elif a < cursor:
            overlap += cursor - a
        cursor = max(cursor, b)
    return holes, overlap, cursor


def load_tensors(path):
    from safetensors import safe_open
    out = {}
    with safe_open(str(path), framework="pt", device="cpu") as f:
        for name in f.keys():
            out[name] = f.get_tensor(name)
    return out


def tensor_sha(t):
    import torch
    raw = t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes()
    return sha256_bytes(raw)


def torch_mod():
    import torch
    torch.set_num_threads(THREADS)
    return torch


def gguf_name(hf):
    """HF checkpoint name -> the GGUF spec's standardized tensor name, or None."""
    if hf == "model.embed_tokens.weight":
        return "token_embd.weight"
    if hf == "model.norm.weight":
        return "output_norm.weight"
    if hf == "lm_head.weight":
        return "output.weight"
    m = LAYER_RE.match(hf)
    if m and m.group(2) in BLOCK_RENAMES:
        return f"blk.{m.group(1)}.{BLOCK_RENAMES[m.group(2)]}"
    return None


def name_map(names):
    """{hf name: gguf name}. Raises if any tensor has no standardized name."""
    out, missing = {}, []
    for name in names:
        g = gguf_name(name)
        if g is None:
            missing.append(name)
        else:
            out[name] = g
    if missing:
        raise SystemExit("[!!] no GGUF name for: " + ", ".join(missing))
    return out


def parse_gguf_filename(filename):
    m = GGUF_NAME_RE.match(filename)
    return m.groupdict() if m else None


def chat_template_text(folder):
    cfg = json.loads((Path(folder) / "tokenizer_config.json").read_text())
    text = cfg.get("chat_template")
    if not isinstance(text, str) or not text:
        raise SystemExit("[!!] tokenizer_config.json has no string chat_template")
    return text


def config_of(folder):
    return json.loads((Path(folder) / "config.json").read_text())


def gguf_type_name(tensor):
    from gguf import GGMLQuantizationType
    return GGMLQuantizationType(int(tensor.tensor_type)).name


def read_gguf(path):
    from gguf import GGUFReader
    reader = GGUFReader(str(path))
    meta = {}
    for key, field in reader.fields.items():
        if key.startswith("GGUF."):
            meta[key] = field.contents()
            continue
        try:
            meta[key] = field.contents()
        except Exception:  # noqa: BLE001 - one unreadable field should not hide the rest
            meta[key] = None
    return reader, meta, {t.name: t for t in reader.tensors}


def file_magic(path):
    with open(path, "rb") as f:
        magic = f.read(4)
        version = struct.unpack("<I", f.read(4))[0]
        tensor_count = struct.unpack("<Q", f.read(8))[0]
        kv_count = struct.unpack("<Q", f.read(8))[0]
    return magic, version, tensor_count, kv_count


def shard_pairs(names, table):
    """Split names into two groups with roughly equal byte size. Names stay sorted."""
    ordered = sorted(names)
    total = sum(table[n]["nbytes"] for n in ordered)
    first, used = [], 0
    for i, name in enumerate(ordered):
        left = len(ordered) - i
        if first and used >= total / 2 and left >= 1:
            break
        first.append(name)
        used += table[name]["nbytes"]  # noqa: keep the loop obvious
    second = [n for n in ordered if n not in set(first)]
    if not first or not second:
        raise SystemExit("[!!] shard split produced an empty group")
    return first, second


def save_safetensors(tensors, path, metadata=None):
    from safetensors.torch import save_file
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    save_file(tensors, str(path), metadata=metadata)


def write_header_and_bytes(path, header, data):
    blob = json.dumps(header, separators=(",", ":")).encode()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(struct.pack("<Q", len(blob)))
        f.write(blob)
        f.write(data)


def data_bytes(path, data_off):
    with open(path, "rb") as f:
        f.seek(data_off)
        return f.read()


def rewrite_metadata(src, dst, metadata):
    """New header, same tensor byte buffer. Existing metadata stays; data_offsets stay relative to that buffer."""
    header, off = read_header(src)
    meta = metadata_of(header)
    meta.update({str(k): str(v) for k, v in metadata.items()})
    header["__metadata__"] = meta
    write_header_and_bytes(dst, header, data_bytes(src, off))
    return Path(dst)


def swap_tensor_bytes(src, dst, name_a, name_b):
    header, off = read_header(src)
    a0, a1 = header[name_a]["data_offsets"]
    b0, b1 = header[name_b]["data_offsets"]
    if (a1 - a0) != (b1 - b0) or header[name_a]["dtype"] != header[name_b]["dtype"]:
        raise SystemExit(f"[!!] {name_a} and {name_b} are not the same size and dtype")
    if header[name_a]["shape"] != header[name_b]["shape"]:
        raise SystemExit(f"[!!] {name_a} and {name_b} shapes differ")
    raw = bytearray(Path(src).read_bytes())
    sa = bytes(raw[off + a0:off + a1])
    sb = bytes(raw[off + b0:off + b1])
    raw[off + a0:off + a1] = sb
    raw[off + b0:off + b1] = sa
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(raw)
    return dst


def name_trust(path, reference_names):
    """True when the file is named model.safetensors and lists the same tensor names."""
    header, _ = read_header(path)
    names = set(tensor_entries(header))
    return Path(path).name == "model.safetensors" and names == set(reference_names)


def compare_tables(source, other, rename=None):
    """MATCH, DTYPE or MISMATCH. rename maps a source name to the other file's name."""
    missing, dtype_diff, hash_diff, ok = [], [], [], []
    for name, src in source.items():
        other_name = rename[name] if rename else name
        got = other.get(other_name)
        if got is None:
            missing.append(name)
        elif got["dtype"] != src["dtype"]:
            dtype_diff.append(name)
        elif got["sha256"] != src["sha256"]:
            hash_diff.append(name)
        else:
            ok.append(name)
    if missing or hash_diff:
        verdict = "MISMATCH"
    elif dtype_diff:
        verdict = "DTYPE"
    else:
        verdict = "MATCH"
    return {
        "verdict": verdict,
        "ok": len(ok),
        "dtype": len(dtype_diff),
        "hash": len(hash_diff),
        "missing": len(missing),
        "total": len(source),
    }


def gguf_table(path):
    _, _, tensors = read_gguf(path)
    table = {}
    for name, t in tensors.items():
        import numpy as np
        arr = np.ascontiguousarray(t.data)
        raw = arr.tobytes()
        table[name] = {
            "dtype": gguf_type_name(t),
            "shape": [int(x) for x in t.shape],
            "sha256": sha256_bytes(raw),
            "nbytes": int(arr.nbytes),
        }
    return table


def merged_shard_table(index_path):
    index_path = Path(index_path)
    index = json.loads(index_path.read_text())
    folder = index_path.parent
    tables = {}
    for shard in sorted(set(index["weight_map"].values())):
        tables[shard] = slice_table(folder / shard)
    merged = {}
    missing = []
    for name, shard in index["weight_map"].items():
        got = tables[shard].get(name)
        if got is None:
            missing.append(name)
        else:
            merged[name] = got
    return merged, missing, index


def gate_safetensors(path, allowed_dtypes, allowed_meta):
    header, _ = read_header(path)
    dtypes = {v["dtype"] for v in tensor_entries(header).values()}
    extra = sorted(set(metadata_of(header)) - set(allowed_meta))
    bad = sorted(dtypes - set(allowed_dtypes))
    reasons = []
    if extra:
        reasons.append("metadata " + ",".join(extra))
    if bad:
        reasons.append("dtype " + ",".join(bad))
    return ("REJECT" if reasons else "PASS"), reasons


def gate_gguf(path, allowed_dtypes, prefixes):
    _, meta, tensors = read_gguf(path)
    dtypes = {gguf_type_name(t) for t in tensors.values()}
    keys = [k for k in meta if not k.startswith("GGUF.")]
    bad_keys = sorted(k for k in keys if not any(k.startswith(p) for p in prefixes))
    bad = sorted(dtypes - set(allowed_dtypes))
    reasons = []
    if bad_keys:
        reasons.append("metadata " + ",".join(bad_keys))
    if bad:
        reasons.append("dtype " + ",".join(bad))
    return ("REJECT" if reasons else "PASS"), reasons, sorted(keys)


def gate_gguf_strict(path, allowed_dtypes, keys, template):
    """Exact key set, and tokenizer.chat_template equal to the pinned sidecar template."""
    _, meta, tensors = read_gguf(path)
    dtypes = {gguf_type_name(t) for t in tensors.values()}
    got = {k for k in meta if not k.startswith("GGUF.")}
    reasons = []
    extra, absent = sorted(got - set(keys)), sorted(set(keys) - got)
    if extra:
        reasons.append("extra key " + ",".join(extra))
    if absent:
        reasons.append("missing key " + ",".join(absent))
    if meta.get("tokenizer.chat_template") != template:
        reasons.append("chat_template differs")
    bad = sorted(dtypes - set(allowed_dtypes))
    if bad:
        reasons.append("dtype " + ",".join(bad))
    return ("REJECT" if reasons else "PASS"), reasons


def timed(fn, *args):
    t0 = time.perf_counter()
    value = fn(*args)
    return value, time.perf_counter() - t0


def prompt_pair(folder):
    """(with the sidecar template, without it, note). One user turn, not tokenized."""
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(folder))
    messages = [{"role": "user", "content": CHAT_USER}]
    with_t = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    tok.chat_template = None
    note = "cleared"
    try:
        without = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    except Exception as e:  # noqa: BLE001 - the library's reaction is the measurement
        without = messages[0]["content"]
        note = f"{type(e).__name__}: {e}"
    return with_t, without, note


def load_causal(folder):
    torch = torch_mod()
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(folder))
    model = AutoModelForCausalLM.from_pretrained(str(folder), dtype=torch.float32)
    model.train(False)  # inference mode (no dropout)
    for p in model.parameters():
        p.requires_grad_(False)
    return tok, model


def load_weights(model, state):
    """Load a {hf name: tensor} dict into the model. lm_head is tied to the embedding here."""
    missing, unexpected = model.load_state_dict(state, strict=False)
    extra = [k for k in missing if k != "lm_head.weight"]
    if extra or unexpected:
        raise SystemExit(f"[!!] load_state_dict missing {extra} unexpected {unexpected}")


def next_logits(model, tok, weight_path=None, texts=None):
    """Next-token logits for each text (default: the one PROMPT). Optionally loads a safetensors file first."""
    torch = torch_mod()
    if weight_path is not None:
        from safetensors.torch import load_file
        load_weights(model, load_file(str(weight_path)))
    out = []
    for text in (texts or [PROMPT]):
        ids = tok(text, return_tensors="pt")
        with torch.no_grad():
            out.append(model(**ids).logits[0, -1].float())
    return out if texts else out[0]


def gguf_state(path, source, mapping):
    """Read a GGUF back into {hf name: float32 tensor} with the source shapes. BF16 and F16 only."""
    import numpy as np
    torch = torch_mod()
    inverse = {g: h for h, g in mapping.items()}
    _, _, tensors = read_gguf(path)
    state = {}
    for name, t in tensors.items():
        hf = inverse[name]
        raw = np.ascontiguousarray(t.data)
        kind = gguf_type_name(t)
        if kind == "BF16":
            x = torch.from_numpy(raw.view(np.int16).copy()).view(torch.bfloat16)
        elif kind == "F16":
            x = torch.from_numpy(raw.copy())
        else:
            raise SystemExit(f"[!!] {name}: unexpected GGUF type {kind}")
        state[hf] = x.reshape(source[hf]["shape"]).float()
    return state


def f16_rederived_table(src, mapping):
    """{gguf name: row} from casting the source tensors to float16 the way Step 4 does, then hashing."""
    import numpy as np
    table = {}
    tensors = load_tensors(src)
    for hf, gf in mapping.items():
        arr = np.ascontiguousarray(tensors[hf].float().numpy().astype(np.float16))
        table[gf] = {"dtype": "F16", "shape": list(arr.shape), "sha256": sha256_bytes(arr.tobytes()),
                     "nbytes": int(arr.nbytes)}
    return table


def rederived_source(src, mapping):
    """The Step D1 reference for an F16 GGUF: source names, F16 dtype, hashes of the re-done cast."""
    table = f16_rederived_table(src, mapping)
    return {hf: table[gf] for hf, gf in mapping.items()}


def swap_gguf_tensor_bytes(src, dst, name_a, name_b):
    """Copy a GGUF and exchange the data bytes of two same-size, same-type tensors."""
    _, _, tensors = read_gguf(src)
    a, b = tensors[name_a], tensors[name_b]
    if int(a.n_bytes) != int(b.n_bytes) or gguf_type_name(a) != gguf_type_name(b):
        raise SystemExit(f"[!!] {name_a} and {name_b} are not the same size and type")
    raw = bytearray(Path(src).read_bytes())
    a0, b0, n = int(a.data_offset), int(b.data_offset), int(a.n_bytes)
    sa, sb = bytes(raw[a0:a0 + n]), bytes(raw[b0:b0 + n])
    raw[a0:a0 + n], raw[b0:b0 + n] = sb, sa
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(raw)
    return dst


def hf_special_tokens(folder):
    """{token: id} for the added tokens tokenizer.json marks special."""
    tj = json.loads((Path(folder) / "tokenizer.json").read_text())
    return {t["content"]: int(t["id"]) for t in tj.get("added_tokens", []) if t.get("special")}


def rebuilt_tokenizer(tokens, merges, control_ids):
    """A GPT-2 style byte-level BPE built only from GGUF tokenizer.ggml.* values.
    control_ids are kept whole (added as special tokens); everything else goes through BPE."""
    from tokenizers import AddedToken, Tokenizer, decoders, models, pre_tokenizers
    vocab = {t: i for i, t in enumerate(tokens)}
    pairs = [tuple(m.split(" ", 1)) for m in merges]
    tok = Tokenizer(models.BPE(vocab=vocab, merges=pairs))
    tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tok.decoder = decoders.ByteLevel()
    specials = [AddedToken(tokens[i], special=True, normalized=False) for i in sorted(control_ids)]
    if specials:
        tok.add_special_tokens(specials)
    return tok


def max_abs(a, b):
    return float((a - b).abs().max())


def work_file(*parts):
    p = labkit.work().joinpath(*parts)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def require(*paths):
    missing = [str(p) for p in paths if not Path(p).exists()]
    if missing:
        raise SystemExit("[!!] missing " + ", ".join(missing) + "; run the earlier steps first")
