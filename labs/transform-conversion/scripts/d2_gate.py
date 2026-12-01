"""Step D2: reject unexpected metadata keys and dtypes. Run from labs/:
    docker compose run --rm workbench python transform-conversion/scripts/d2_gate.py
Three profiles, all from assets/policy.json and the pinned sidecar:
  publisher   the original file's dtype and metadata keys;
  conversion  BF16 safetensors, or BF16/F16 GGUF with keys under the allowed prefixes;
  strict      F16 GGUF with exactly the converter's key list and the sidecar chat template.
Each row's time is the check alone.
"""
import labkit

labkit.banner()

import convlab as cv  # noqa: E402

clock = cv.Timer()
pol = cv.policy()
snap = cv.snapshot()
src = cv.weights_path(snap)
template = cv.chat_template_text(snap)
files = {
    "original": src,
    "meta-only": cv.work_file("sub", "meta", "model.safetensors"),
    "byte-swap": cv.work_file("sub", "swap", "model.safetensors"),
    "f32-extract": cv.work_file("f32-extract.safetensors"),
    "gguf-f16": cv.work_file("gguf", cv.GGUF_SINGLE),
    "gguf-bf16": cv.work_file("gguf", cv.GGUF_BF16),
    "gguf-swap": cv.work_file("gguf-swap", cv.GGUF_SINGLE),
    "gguf-key": cv.work_file("gguf-key", cv.GGUF_SINGLE),
    "gguf-template": cv.work_file("gguf-template", cv.GGUF_SINGLE),
}
cv.require(*files.values())
allowed_meta = set(cv.metadata_of(cv.read_header(src)[0]))
print(f"publisher metadata keys: {sorted(allowed_meta) or 'none'}; dtypes {pol['publisher_dtypes']}")
print(f"conversion: safetensors {pol['conversion_safetensors_dtypes']}, gguf {pol['conversion_gguf_dtypes']}, "
      f"key prefixes {' '.join(pol['gguf_key_prefixes'])}")
print(f"strict: gguf {pol['strict_gguf_dtypes']}, {len(pol['gguf_keys'])} exact keys, chat template = sidecar ({len(template)} chars)")

rows = []


def record(profile, label, verdict, reasons, secs):
    rows.append({"label": f"{profile} {label}", "profile": profile, "file": label, "verdict": verdict,
                 "reasons": reasons, "seconds": secs})
    why = "; ".join(reasons) or "-"
    print(f"{profile:<10} {label:<13} {verdict:<6} {why[:44]:<44} {secs:.4f} s")
    return verdict


def st(profile, label, dtypes):
    (verdict, reasons), secs = cv.timed(cv.gate_safetensors, files[label], dtypes, allowed_meta)
    return record(profile, label, verdict, reasons, secs)


def gg(profile, label, dtypes):
    (verdict, reasons, _), secs = cv.timed(cv.gate_gguf, files[label], dtypes, pol["gguf_key_prefixes"])
    return record(profile, label, verdict, reasons, secs)


def strict(label):
    (verdict, reasons), secs = cv.timed(cv.gate_gguf_strict, files[label], pol["strict_gguf_dtypes"],
                                        pol["gguf_keys"], template)
    return record("strict", label, verdict, reasons, secs)


out = {"publisher": {}, "conversion": {}, "strict": {}}
for label in ("original", "meta-only", "byte-swap", "f32-extract"):
    out["publisher"][label] = st("publisher", label, pol["publisher_dtypes"])
for label in ("gguf-f16", "gguf-bf16"):
    out["publisher"][label] = gg("publisher", label, pol["publisher_dtypes"])
for label in ("meta-only", "byte-swap", "f32-extract"):
    out["conversion"][label] = st("conversion", label, pol["conversion_safetensors_dtypes"])
for label in ("gguf-f16", "gguf-bf16", "gguf-swap", "gguf-key", "gguf-template"):
    out["conversion"][label] = gg("conversion", label, pol["conversion_gguf_dtypes"])
for label in ("gguf-f16", "gguf-swap", "gguf-key", "gguf-template"):
    out["strict"][label] = strict(label)
cost = sum(r["seconds"] for r in rows)
for profile, verdicts in out.items():
    for label, verdict in verdicts.items():
        print(f"RESULT gate {profile} {label}: {verdict}")
print(f"RESULT gate cost_s: {cost:.4f}")
cv.jdump("d2_gate.json", {"rows": rows, "verdicts": out, "cost_s": cost, "allowed_meta": sorted(allowed_meta)})
print(f"({clock})")
