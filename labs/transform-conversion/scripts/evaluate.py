"""Evaluate: re-measure the lab's claims against expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python transform-conversion/scripts/evaluate.py
Needs the files Steps 2 to 4 wrote. Categories are coarse on purpose: a file hash, a timing or a logit
distance may move, and the category should not. Ends with RESULT: REPRODUCED or RESULT: MISMATCH (...).
"""
import json

import labkit

labkit.banner()

import convlab as cv  # noqa: E402

# A float16 copy counts as "close" when every prompt keeps its top token and no logit moves by
# more than this. The bound is the lab's choice for this 135M model, not a number from a source.
CLOSE_LOGIT = 1e-2

clock = cv.Timer()
snap = cv.snapshot()
src = cv.weights_path(snap)
work = labkit.work()
f16 = cv.work_file("gguf", cv.GGUF_SINGLE)
bf16 = cv.work_file("gguf", cv.GGUF_BF16)
gswap = cv.work_file("gguf-swap", cv.GGUF_SINGLE)
meta_path = cv.work_file("sub", "meta", "model.safetensors")
swap_path = cv.work_file("sub", "swap", "model.safetensors")
roundtrip = cv.work_file("roundtrip.safetensors")
index = work / "shards" / "model.safetensors.index.json"
cv.require(src, f16, bf16, gswap, meta_path, swap_path, roundtrip, index, cv.work_file("f32-extract.safetensors"))

source = cv.slice_table(src)
header, _ = cv.read_header(src)
dtypes = sorted({v["dtype"] for v in cv.tensor_entries(header).values()})
mapping = cv.name_map(source)
got, meas = {}, {}


def put(cond, value, measured):
    got[cond] = value
    meas[cond] = measured


put("layout", f"{len(source)} tensors, dtype {dtypes[0] if len(dtypes) == 1 else dtypes}",
    f"{sum(cv.numel(v['shape']) for v in source.values()):,} parameters")
c = cv.compare_tables(source, cv.slice_table(roundtrip))
put("pickle round trip", "exact" if c["verdict"] == "MATCH" else c["verdict"], f"{c['ok']}/{c['total']}")
dropped = sorted(set(cv.metadata_of(header)) - set(cv.metadata_of(cv.read_header(roundtrip)[0])))
put("resave metadata", "dropped" if dropped else "kept", ",".join(dropped) or "-")
merged, missing, _ = cv.merged_shard_table(index)
c = cv.compare_tables(source, merged)
bad_merged, bad_missing, _ = cv.merged_shard_table(work / "shards" / "bad.safetensors.index.json")
put("bad index", "name missing" if bad_missing else "resolves", f"missing {len(bad_missing)}")
put("safetensors shards", "exact" if c["verdict"] == "MATCH" and not missing else "MISMATCH", f"missing {len(missing)}")

bf16_table = cv.gguf_table(bf16)
f16_table = cv.gguf_table(f16)
c = cv.compare_tables(source, bf16_table, mapping)
put("gguf bf16 bytes", "exact" if c["verdict"] == "MATCH" else c["verdict"], f"{c['ok']}/{c['total']}")
c = cv.compare_tables(source, f16_table, mapping)
put("gguf f16 bytes", "dtype changed" if c["verdict"] == "DTYPE" else c["verdict"], f"dtype {c['dtype']}")

_, gmeta, _ = cv.read_gguf(f16)
template = cv.chat_template_text(snap)
put("gguf chat template", "copied" if gmeta.get("tokenizer.chat_template") == template else "differs",
    f"{len(template)} chars")
specials = cv.hf_special_tokens(snap)
types = list(gmeta.get("tokenizer.ggml.token_type") or [])
control = [i for i, k in enumerate(types) if k == 3]
put("gguf control tokens", "none" if not control else "some", f"{len(control)} of {len(specials)} special")
from tokenizers import Tokenizer  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402
chat = AutoTokenizer.from_pretrained(str(snap)).apply_chat_template(
    [{"role": "user", "content": cv.CHAT_USER}], tokenize=False, add_generation_prompt=True)
ref = Tokenizer.from_file(str(snap / "tokenizer.json")).encode(chat).ids
toks, merges = list(gmeta["tokenizer.ggml.tokens"]), list(gmeta["tokenizer.ggml.merges"])
as_file = cv.rebuilt_tokenizer(toks, merges, control).encode(chat).ids
as_marked = cv.rebuilt_tokenizer(toks, merges, specials.values()).encode(chat).ids
put("rebuilt chat ids", "equal" if as_file == ref else "differ", f"{len(as_file)} vs {len(ref)} ids")
put("rebuilt chat ids, control typed", "equal" if as_marked == ref else "differ", f"{len(as_marked)} vs {len(ref)} ids")

shards = sorted((work / "gguf-shards").glob("*.gguf"))
if len(shards) < 2:
    raise SystemExit("[!!] gguf shards are missing; run Step 4 first")
_, shard2, _ = cv.read_gguf(shards[-1])
put("gguf shard 2 template", "absent" if "tokenizer.chat_template" not in shard2 else "present", shards[-1].name)

meta_cmp = cv.compare_tables(source, cv.slice_table(meta_path))
meta_keys = cv.metadata_of(cv.read_header(meta_path)[0])
put("meta-only metadata", "canary" if meta_keys.get(cv.CANARY_KEY) == cv.CANARY else "absent", ",".join(sorted(meta_keys)))
swap_cmp = cv.compare_tables(source, cv.slice_table(swap_path))

texts = cv.prompts()
print(f"scoring {len(texts)} prompts on the original and four weight sets", flush=True)
tok, model = cv.load_causal(snap)
base = cv.next_logits(model, tok, texts=texts)
original = {k: v.clone() for k, v in model.state_dict().items()}


def score(state=None, path=None):
    if state is not None:
        cv.load_weights(model, state)
    out = cv.next_logits(model, tok, weight_path=path, texts=texts)
    model.load_state_dict(original)
    peak = max(cv.max_abs(a, b) for a, b in zip(base, out))
    same = sum(1 for a, b in zip(base, out) if int(a.argmax()) == int(b.argmax()))
    return peak, same


peak, same = score(path=meta_path)
put("logits meta-only", "same" if peak == 0 else "differ", f"max abs {peak:.3e}")
peak, same = score(path=swap_path)
put("logits byte-swap", "differ" if peak > 0 else "same", f"max abs {peak:.3e}, argmax {same}/{len(texts)}")
peak, same = score(state=cv.gguf_state(bf16, source, mapping))
put("logits gguf-bf16", "same" if peak == 0 else "differ", f"max abs {peak:.3e}")
peak, same = score(state=cv.gguf_state(f16, source, mapping))
close = 0 < peak <= CLOSE_LOGIT and same == len(texts)
put("logits gguf-f16", "close" if close else ("same" if peak == 0 else "far"), f"max abs {peak:.3e}, argmax {same}/{len(texts)}")

with_t, without, _ = cv.prompt_pair(snap)
put("template prompt", "same string" if with_t == without else "different string", f"{len(with_t)} vs {len(without)} chars")

pol = cv.policy()
allowed = set(cv.metadata_of(header))
put("gate meta-only", cv.gate_safetensors(meta_path, pol["publisher_dtypes"], allowed)[0], "publisher")
put("gate byte-swap", cv.gate_safetensors(swap_path, pol["publisher_dtypes"], allowed)[0], "publisher")
put("gate f16 publisher", cv.gate_gguf(f16, pol["publisher_dtypes"], pol["gguf_key_prefixes"])[0], "publisher dtypes")
put("gate f16 conversion", cv.gate_gguf(f16, pol["conversion_gguf_dtypes"], pol["gguf_key_prefixes"])[0], "conversion dtypes")
gkey = cv.work_file("gguf-key", cv.GGUF_SINGLE)
gtmpl = cv.work_file("gguf-template", cv.GGUF_SINGLE)
cv.require(gkey, gtmpl)
put("gate gguf-key prefixes", cv.gate_gguf(gkey, pol["conversion_gguf_dtypes"], pol["gguf_key_prefixes"])[0], "conversion")
put("gate gguf-template prefixes", cv.gate_gguf(gtmpl, pol["conversion_gguf_dtypes"], pol["gguf_key_prefixes"])[0], "conversion")
for label, path in (("gguf-f16", f16), ("gguf-key", gkey), ("gguf-template", gtmpl)):
    verdict, reasons = cv.gate_gguf_strict(path, pol["strict_gguf_dtypes"], pol["gguf_keys"], template)
    put(f"gate {label} strict", verdict, "; ".join(reasons) or "-")

put("manifest meta-only", meta_cmp["verdict"], f"ok {meta_cmp['ok']}")
put("manifest byte-swap", swap_cmp["verdict"], f"hash {swap_cmp['hash']}")
derived = cv.rederived_source(src, mapping)
c = cv.compare_tables(derived, f16_table, mapping)
put("manifest f16 re-derived", c["verdict"], f"ok {c['ok']}")
c = cv.compare_tables(derived, cv.gguf_table(gswap), mapping)
put("manifest gguf-swap re-derived", c["verdict"], f"hash {c['hash']}")

labkit.out("evaluate.json").write_text(json.dumps({"got": got, "measured": meas}, indent=1) + "\n")
expected = json.loads(labkit.inp("expected/evaluate.json").read_text())
print(f"{'condition':<32} {'expected':<17} {'got':<17} measured")
for cond, want in expected.items():
    print(f"{cond:<32} {str(want):<17} {str(got.get(cond)):<17} {meas.get(cond, '')}")
diff = [k for k, want in expected.items() if got.get(k) != want] + [k for k in got if k not in expected]
print(f"({clock})")
print("RESULT: REPRODUCED" if not diff else f"RESULT: MISMATCH ({', '.join(diff)})")
