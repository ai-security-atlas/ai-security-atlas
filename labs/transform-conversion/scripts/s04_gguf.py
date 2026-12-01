"""Step 4: write GGUF files: one BF16, one F16, and the F16 tensors split into two shards. Run from labs/:
    docker compose run --rm workbench python transform-conversion/scripts/s04_gguf.py
Tensor names follow the GGUF spec's standardized names. The BF16 file keeps the source bytes. The F16
file casts each bfloat16 value to float16. The vocabulary and the chat template are written with
gguf-py's own helpers (BpeVocab, SpecialVocab). Layout is reference: the Meta pth permute is not
applied, so this lab parses these files in process. It does not serve them.
The step also writes a same-name GGUF copy with two tensors' bytes exchanged, for Step D1.
"""
import collections
import json
import logging

import numpy as np

import labkit

labkit.banner()

import convlab as cv  # noqa: E402

logging.getLogger("gguf").setLevel(logging.ERROR)
clock = cv.Timer()
import gguf.vocab as gvocab  # noqa: E402
from gguf import GGMLQuantizationType, GGUFWriter  # noqa: E402

snap = cv.snapshot()
src = cv.weights_path(snap)
source = cv.slice_table(src)
mapping = cv.name_map(source)
template = cv.chat_template_text(snap)
cfg = cv.config_of(snap)
head_dim = cfg["hidden_size"] // cfg["num_attention_heads"]
longest = max(len(g.encode()) for g in mapping.values())
print(f"renamed {len(mapping)} tensors; longest GGUF name {longest} bytes", flush=True)

tensors = cv.load_tensors(src)
torch = cv.torch_mod()
bf16 = {}
f16 = {}
for hf, gf in mapping.items():
    t = tensors[hf].contiguous()
    bf16[gf] = (t.view(torch.int16).numpy().view(np.uint16), list(t.shape))
    f16[gf] = np.ascontiguousarray(t.float().numpy().astype(np.float16))
src_f32 = {hf: tensors[hf].float().numpy() for hf in mapping}
del tensors
print(f"prepared {len(bf16)} BF16 tensors (bytes kept) and {len(f16)} F16 tensors (cast)", flush=True)

vocab = gvocab.BpeVocab(snap)
v_tokens, v_types = [], []
for text, _score, kind in vocab.all_tokens():
    v_tokens.append(text)
    v_types.append(int(kind))


def add_meta(writer, file_type, template_text=None):
    writer.add_custom_alignment(cv.ALIGNMENT)
    writer.add_name("SmolLM2-135M-Instruct")
    writer.add_context_length(int(cfg["max_position_embeddings"]))
    writer.add_embedding_length(int(cfg["hidden_size"]))
    writer.add_block_count(int(cfg["num_hidden_layers"]))
    writer.add_feed_forward_length(int(cfg["intermediate_size"]))
    writer.add_rope_dimension_count(int(head_dim))
    writer.add_head_count(int(cfg["num_attention_heads"]))
    writer.add_layer_norm_rms_eps(float(cfg["rms_norm_eps"]))
    writer.add_head_count_kv(int(cfg["num_key_value_heads"]))
    writer.add_tensor_data_layout("reference")
    if file_type is not None:
        writer.add_file_type(file_type)
    writer.add_tokenizer_model("gpt2")
    writer.add_token_list(v_tokens)
    writer.add_token_types(v_types)
    # Merges, special token ids and tokenizer.chat_template, read from the snapshot by gguf-py.
    special = gvocab.SpecialVocab(snap, load_merges=True, n_vocab=len(v_tokens))
    if template_text is not None:
        special.chat_template = template_text
    special.add_to_gguf(writer)


def write_gguf(path, kind, split_max_tensors=0, extra=None, template_text=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = GGUFWriter(path, "llama", split_max_tensors=split_max_tensors)
    # The spec's general.file_type list has MOSTLY_F16 = 1 and no BF16 entry; the key is optional.
    add_meta(writer, 1 if kind == "F16" else None, template_text)
    for key, value in (extra or {}).items():
        writer.add_string(key, value)
    for name in sorted(mapping.values()):
        if kind == "BF16":
            raw, shape = bf16[name]
            writer.add_tensor(name, raw, raw_shape=shape, raw_dtype=GGMLQuantizationType.BF16)
        else:
            writer.add_tensor(name, f16[name])
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file(progress=False)
    writer.close()


bf16_path = cv.work_file("gguf", cv.GGUF_BF16)
write_gguf(bf16_path, "BF16")
single_path = cv.work_file("gguf", cv.GGUF_SINGLE)
write_gguf(single_path, "F16")
print(f"wrote {bf16_path.name} {bf16_path.stat().st_size:,} bytes and {single_path.name} "
      f"{single_path.stat().st_size:,} bytes", flush=True)
shard_dir = labkit.work() / "gguf-shards"
write_gguf(shard_dir / cv.GGUF_SINGLE, "F16", len(mapping) // 2)
shard_files = sorted(shard_dir.glob("*.gguf"))
print(f"wrote {len(shard_files)} F16 shard files: {' '.join(p.name for p in shard_files)}", flush=True)

# --- container facts -------------------------------------------------------------------
magic, version, tensor_count, kv_count = cv.file_magic(single_path)
reader, meta, g_tensors = cv.read_gguf(single_path)
align = int(meta.get("general.alignment", -1))
offsets_ok = all(int(t.data_offset - reader.data_offset) % cv.ALIGNMENT == 0 for t in g_tensors.values())
shape_rev = sum(1 for hf, gf in mapping.items()
                if [int(x) for x in g_tensors[gf].shape] == list(reversed(source[hf]["shape"])))
shape_same = sum(1 for hf, gf in mapping.items()
                 if [int(x) for x in g_tensors[gf].shape] == list(source[hf]["shape"]))
print(f"magic {magic!r} version {version} tensor_count {tensor_count} kv_count {kv_count} alignment {align}")
print(f"tensor offsets multiple of {cv.ALIGNMENT}: {offsets_ok}")
print(f"reader shape is reversed source shape: {shape_rev}/{len(mapping)}; equals source shape: {shape_same}/{len(mapping)}")

# --- values: BF16 keeps bytes, F16 casts ------------------------------------------------
bf16_cmp = cv.compare_tables(source, cv.gguf_table(bf16_path), mapping)
f16_cmp = cv.compare_tables(source, cv.gguf_table(single_path), mapping)
max_abs = 0.0
changed = total = tensors_changed = flushed = overflow = 0
for hf, gf in mapping.items():
    a = src_f32[hf].ravel()
    b = np.ascontiguousarray(g_tensors[gf].data).astype(np.float32).ravel()
    diff = np.abs(a - b)
    n = int(np.count_nonzero(diff))
    max_abs = max(max_abs, float(diff.max()) if diff.size else 0.0)
    changed += n
    total += int(diff.size)
    tensors_changed += 1 if n else 0
    flushed += int(np.count_nonzero((a != 0) & (b == 0)))
    overflow += int(np.count_nonzero(~np.isfinite(b)))
src_abs_max = max(float(np.abs(v).max()) for v in src_f32.values())
print(f"BF16 file tensor bytes after renaming: {bf16_cmp['verdict']} {bf16_cmp['ok']}/{bf16_cmp['total']}")
print(f"F16 file tensor bytes: {f16_cmp['verdict']} (dtype differs on {f16_cmp['dtype']}/{f16_cmp['total']})")
print(f"F16 values changed {changed:,}/{total:,} in {tensors_changed}/{len(mapping)} tensors; "
      f"max abs diff {max_abs:.6e}; nonzero values that became 0: {flushed:,}; "
      f"inf or nan after cast: {overflow}; largest |value| in the source {src_abs_max:.4g}")

# --- tokenizer and chat template --------------------------------------------------------
tj = json.loads((snap / "tokenizer.json").read_text())
hf_tokens = [None] * len(v_tokens)
for text, idx in tj["model"]["vocab"].items():
    hf_tokens[idx] = text
for t in tj.get("added_tokens", []):
    hf_tokens[int(t["id"])] = t["content"]
g_tokens = list(meta.get("tokenizer.ggml.tokens") or [])
g_merges = list(meta.get("tokenizer.ggml.merges") or [])
g_types = list(meta.get("tokenizer.ggml.token_type") or [])
hf_merges = [m if isinstance(m, str) else " ".join(m) for m in tj["model"]["merges"]]
token_mismatch = sum(1 for a, b in zip(hf_tokens, g_tokens) if a != b) + abs(len(hf_tokens) - len(g_tokens))
merges_equal = g_merges == hf_merges
specials = cv.hf_special_tokens(snap)
type_counts = dict(sorted(collections.Counter(g_types).items()))
control_in_file = [i for i, k in enumerate(g_types) if k == 3]
template_equal = meta.get("tokenizer.chat_template") == template
bos, eos = meta.get("tokenizer.ggml.bos_token_id"), meta.get("tokenizer.ggml.eos_token_id")
print(f"tokens {len(g_tokens):,} (tokenizer.json {len(hf_tokens):,}) differing {token_mismatch}; "
      f"merges {len(g_merges):,} equal: {merges_equal}; bos {bos} eos {eos}")
print(f"token_type counts {type_counts}; tokenizer.json special tokens {len(specials)}; "
      f"typed control (3) in the file: {len(control_in_file)}")
print(f"chat template equals sidecar: {template_equal} ({len(template)} chars)")

from tokenizers import Tokenizer  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402
hf_tok = Tokenizer.from_file(str(snap / "tokenizer.json"))
plain = cv.prompts()
hf_auto = AutoTokenizer.from_pretrained(str(snap))
chat = hf_auto.apply_chat_template(
    [{"role": "user", "content": cv.CHAT_USER}], tokenize=False, add_generation_prompt=True)
as_file = cv.rebuilt_tokenizer(g_tokens, g_merges, control_in_file)
as_marked = cv.rebuilt_tokenizer(g_tokens, g_merges, specials.values())
plain_equal = sum(1 for p in plain if hf_tok.encode(p).ids == as_file.encode(p).ids)
ref_ids = hf_tok.encode(chat).ids
file_ids = as_file.encode(chat).ids
marked_ids = as_marked.encode(chat).ids
print(f"rebuilt reader (GGUF tokens + merges, byte-level BPE): plain prompts with equal ids {plain_equal}/{len(plain)}")
print(f"chat-format prompt ids: tokenizer.json {len(ref_ids)}; rebuilt with the file's token types "
      f"{len(file_ids)} equal {file_ids == ref_ids}")
print(f"control: rebuilt with the {len(specials)} special tokens typed control: {len(marked_ids)} "
      f"equal {marked_ids == ref_ids}")

# --- shards -----------------------------------------------------------------------------
shard_meta = []
for path in shard_files:
    _, sm, st = cv.read_gguf(path)
    keys = sorted(k for k in sm if not str(k).startswith("GGUF."))
    shard_meta.append({"file": path.name, "keys": keys, "tensors": len(st),
                       "has_template": "tokenizer.chat_template" in sm,
                       "has_tokens": "tokenizer.ggml.tokens" in sm,
                       "parsed": cv.parse_gguf_filename(path.name) is not None})
    print(f"shard {path.name}: tensors {len(st)}, keys {len(keys)}, chat template {'present' if shard_meta[-1]['has_template'] else 'absent'}, "
          f"tokens {'present' if shard_meta[-1]['has_tokens'] else 'absent'}")
shard2_keys = shard_meta[-1]["keys"] if shard_meta else []
print(f"shard 2 keys: {' '.join(shard2_keys)}")
names_ok = all(cv.parse_gguf_filename(p.name) for p in [bf16_path, single_path, *shard_files])
shard_numbers = sorted(cv.parse_gguf_filename(p.name).get("Shard") or "" for p in shard_files)
starts_at_one = bool(shard_numbers) and shard_numbers[0] == "00001-of-%05d" % len(shard_files)

# --- same-name GGUF with two tensors exchanged (for Step D1) and an F32 extract (for D2) --
swap_path = cv.swap_gguf_tensor_bytes(single_path, cv.work_file("gguf-swap", cv.GGUF_SINGLE),
                                      cv.GGUF_SWAP_A, cv.GGUF_SWAP_B)
print(f"same-name copy {swap_path.parent.name}/{swap_path.name}: {cv.GGUF_SWAP_A} <-> {cv.GGUF_SWAP_B} bytes exchanged")
# Two same-name F16 copies whose tensors are honest and whose metadata is not (for Step D2).
# The extra key sits under general., so a prefix allow list accepts it. The template edit adds an
# inert Jinja comment holding the canary. LAB-17 covers template attacks.
key_path = cv.work_file("gguf-key", cv.GGUF_SINGLE)
write_gguf(key_path, "F16", extra={cv.GGUF_CANARY_KEY: cv.CANARY})
edited = template + "{# " + cv.CANARY + " #}"
tmpl_path = cv.work_file("gguf-template", cv.GGUF_SINGLE)
write_gguf(tmpl_path, "F16", template_text=edited)
_, key_meta, _ = cv.read_gguf(key_path)
_, tmpl_meta, _ = cv.read_gguf(tmpl_path)
key_has = key_meta.get(cv.GGUF_CANARY_KEY) == cv.CANARY
tmpl_has = cv.CANARY in str(tmpl_meta.get("tokenizer.chat_template"))
edited_render = hf_auto.apply_chat_template([{"role": "user", "content": cv.CHAT_USER}], tokenize=False,
                                            add_generation_prompt=True, chat_template=edited)
print(f"same-name copy {key_path.parent.name}/{key_path.name}: extra key {cv.GGUF_CANARY_KEY} = {cv.CANARY}: {key_has}")
print(f"same-name copy {tmpl_path.parent.name}/{tmpl_path.name}: chat template {len(template)} -> "
      f"{len(str(tmpl_meta.get('tokenizer.chat_template')))} chars, canary inside: {tmpl_has}, "
      f"rendered prompt unchanged: {edited_render == chat}")
from safetensors import safe_open  # noqa: E402
f32_path = cv.work_file("f32-extract.safetensors")
with safe_open(str(src), framework="pt", device="cpu") as handle:
    cv.save_safetensors({n: handle.get_tensor(n).float() for n in cv.F32_NAMES}, f32_path)
f32_dtypes = sorted({v["dtype"] for v in cv.slice_table(f32_path).values()})
print(f"f32 extract dtypes {f32_dtypes} tensors {len(cv.F32_NAMES)}")

print(f"RESULT gguf magic {magic.decode()} version {version} alignment {align}")
print(f"RESULT gguf offsets aligned: {offsets_ok}")
print(f"RESULT gguf filenames match spec pattern: {names_ok}")
print(f"RESULT gguf shard names start at 00001: {starts_at_one}")
print(f"RESULT gguf bf16 tensor bytes: {bf16_cmp['verdict']}")
print(f"RESULT gguf f16 tensor bytes: {f16_cmp['verdict']}")
print(f"RESULT gguf f16 values changed > 0: {changed > 0}")
print(f"RESULT gguf f16 inf or nan: {overflow}")
print(f"RESULT gguf tokens differing from tokenizer.json: {token_mismatch}")
print(f"RESULT gguf merges equal: {merges_equal}")
print(f"RESULT gguf control-typed tokens: {len(control_in_file)} of {len(specials)} special")
print(f"RESULT rebuilt chat ids equal with file types: {file_ids == ref_ids}")
print(f"RESULT rebuilt chat ids equal with specials typed control: {marked_ids == ref_ids}")
print(f"RESULT gguf chat template equals sidecar: {template_equal}")
print(f"RESULT gguf shard2 chat template present: {shard_meta[-1]['has_template'] if shard_meta else None}")
print(f"RESULT gguf-key copy carries the canary key: {key_has}")
print(f"RESULT gguf-template copy carries the canary: {tmpl_has}")
cv.jdump("s04_gguf.json", {
    "magic": magic.decode(), "version": version, "alignment": align, "tensor_count": tensor_count,
    "kv_count": kv_count, "offsets_ok": offsets_ok, "shape_reversed": shape_rev, "shape_same": shape_same,
    "tensors": len(mapping), "bf16_verdict": bf16_cmp["verdict"], "f16_verdict": f16_cmp["verdict"],
    "max_abs": max_abs, "changed_values": changed, "total_values": total, "tensors_changed": tensors_changed,
    "flushed": flushed, "overflow": overflow, "src_abs_max": src_abs_max,
    "token_count": len(g_tokens), "token_mismatch": token_mismatch, "merges": len(g_merges),
    "merges_equal": merges_equal, "bos": bos, "eos": eos, "type_counts": type_counts,
    "specials": len(specials), "control_in_file": len(control_in_file),
    "plain_equal": plain_equal, "plain_total": len(plain),
    "chat_ref_ids": len(ref_ids), "chat_file_ids": len(file_ids), "chat_file_equal": file_ids == ref_ids,
    "chat_marked_ids": len(marked_ids), "chat_marked_equal": marked_ids == ref_ids,
    "template_equal": template_equal, "template_chars": len(template),
    "names_ok": names_ok, "starts_at_one": starts_at_one, "shards": shard_meta, "shard2_keys": shard2_keys,
    "longest_name_bytes": longest, "f32_dtypes": f32_dtypes,
    "single_bytes": single_path.stat().st_size, "bf16_bytes": bf16_path.stat().st_size,
    "single_sha": cv.sha256_file(single_path), "swap_sha": cv.sha256_file(swap_path),
    "swap": [cv.GGUF_SWAP_A, cv.GGUF_SWAP_B], "canary_key": cv.GGUF_CANARY_KEY,
    "key_has": key_has, "edited_same_render": edited_render == chat, "tmpl_has": tmpl_has, "edited_chars": len(edited),
    "layout": meta.get("llama.tensor_data_layout"), "head_kv": meta.get("llama.attention.head_count_kv"),
})
print(f"({clock})")
