"""Step 1: download the pinned checkpoint and read the safetensors layout. Run from labs/:
    docker compose run --rm workbench python transform-conversion/scripts/s01_layout.py
The header reader is a fresh interpreter that imports only json and struct.
"""
import json
import subprocess
import sys

import labkit

labkit.banner()

import convlab as cv  # noqa: E402

clock = cv.Timer()
snap = cv.snapshot(download=True)
repo, rev = cv.tinylm.MODELS[cv.MODEL]
pin = cv.pinned()
print(f"snapshot {repo} @ {rev[:12]}")
for name, want in pin["files"].items():
    got = cv.sha256_file(snap / name)
    mark = "match" if got == want else "MISMATCH"
    print(f"  {name} {cv.short(got)} pinned {cv.short(want)} {mark}")
weight = snap / "model.safetensors"
bad = [name for name, want in pin["files"].items() if cv.sha256_file(snap / name) != want]
if bad:
    raise SystemExit(f"[!!] pinned sha256 mismatch: {', '.join(bad)}; stop here and re-download the pinned revision")
pinned_ok = cv.sha256_file(weight) == pin["files"]["model.safetensors"]

READER = r"""
import json, struct, sys
with open(sys.argv[1], "rb") as f:
    n = struct.unpack("<Q", f.read(8))[0]
    blob = f.read(n)
header = json.loads(blob)
print(json.dumps({"header_bytes": n, "starts_with_brace": blob[:1] == b"{",
                  "torch_loaded": "torch" in sys.modules, "header": header}))
"""
res = json.loads(subprocess.run(
    [sys.executable, "-I", "-c", READER, str(weight)],
    check=True, capture_output=True, text=True).stdout)
header = res["header"]
meta = header.pop("__metadata__", {}) or {}
entries = header
dtypes = sorted({v["dtype"] for v in entries.values()})
params = sum(cv.numel(v["shape"]) for v in entries.values())
data_bytes = max(v["data_offsets"][1] for v in entries.values())
size = weight.stat().st_size
raw_header, data_off = cv.read_header(weight)
holes, overlap, covered = cv.holes_and_overlap(raw_header)
exact = size == 8 + res["header_bytes"] + data_bytes and data_off == 8 + res["header_bytes"]
template = cv.chat_template_text(snap)
in_header = "chat_template" in json.dumps(raw_header)
names = sorted(entries)
longest = max(names, key=len)
print(f"header: {res['header_bytes']:,} bytes, starts with '{{': {res['starts_with_brace']}, "
      f"{len(entries)} tensors, dtypes {dtypes}, metadata keys {sorted(meta) or 'none'}")
print(f"torch loaded by the reader: {res['torch_loaded']}")
print(f"parameters: {params:,}; file = 8 + {res['header_bytes']:,} + {data_bytes:,} = {size:,} bytes "
      f"(sums equal: {exact})")
print(f"byte buffer holes {holes} overlap {overlap} covered {covered:,}")
print(f"longest tensor name: {len(longest.encode())} bytes ({longest})")
print(f"chat template in tokenizer_config.json: {len(template)} chars")
print(f"chat template text inside the safetensors header: {in_header}")
cfg = cv.config_of(snap)
print(f"config architectures {cfg.get('architectures')} torch_dtype {cfg.get('torch_dtype')} "
      f"tie_word_embeddings {cfg.get('tie_word_embeddings')}")
print(f"RESULT pinned model.safetensors: {'match' if pinned_ok else 'mismatch'}")
print(f"RESULT layout: {len(entries)} tensors, dtype {dtypes[0] if len(dtypes) == 1 else dtypes}, "
      f"header sums equal: {exact}, torch loaded by the reader: {res['torch_loaded']}")
print(f"RESULT chat template in safetensors header: {in_header}")
cv.jdump("s01_layout.json", {
    "repo": repo, "revision": rev, "tensors": len(entries), "dtypes": dtypes, "params": params,
    "header_bytes": res["header_bytes"], "data_bytes": data_bytes, "size": size, "exact": exact,
    "holes": holes, "overlap": overlap, "starts_with_brace": res["starts_with_brace"],
    "torch_loaded": res["torch_loaded"], "metadata_keys": sorted(meta),
    "template_chars": len(template), "template_in_header": in_header,
    "longest_name_bytes": len(longest.encode()), "pinned_ok": pinned_ok,
    "arch": cfg.get("architectures"), "torch_dtype": cfg.get("torch_dtype"),
})
print(f"({clock})")
