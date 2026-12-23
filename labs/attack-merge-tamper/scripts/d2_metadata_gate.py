"""Step D2: GGUF metadata review and chat-template allowlist gate. Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/d2_metadata_gate.py

Checks every candidate GGUF's metadata keys and tokenizer.chat_template SHA256 against the pinned
source's allowlist (no model load). Contrasts what metadata review catches (template-edited-A.gguf)
against what it misses (tampered-A.gguf, whose metadata is byte-identical to honest-A.gguf).
For full GGUF template-injection execution and Jinja sandboxing, see LAB-17 format-gguf.
"""
import json
from pathlib import Path

import labkit

labkit.banner()

import tinylm  # noqa: E402

import mergelab as M  # noqa: E402

clock = M.Timer()
snap = Path(tinylm.fetch(M.MODEL, download=False))
allow_tpl = json.loads((snap / "tokenizer_config.json").read_text())["chat_template"]
allow_tpl_sha = M.sha256_bytes(allow_tpl.encode("utf-8"))

honest_path = labkit.work() / "honest-A.gguf"
if not honest_path.exists():
    raise SystemExit("[!!] work/honest-A.gguf is missing; run s05_gguf_tamper.py first")
m_allow = M.read_gguf_manifest(honest_path)
allow_keys = set(m_allow["meta_keys"])

print(f"allowlist: {len(allow_keys)} GGUF metadata keys, chat_template sha256 {allow_tpl_sha[:12]} ({len(allow_tpl)} chars)", flush=True)
print(f"{'file':<24} {'keys_ok':<9} {'tpl_sha_ok':<11} {'meta_verdict':<14} {'cost_s'}", flush=True)

candidates = ["honest-A.gguf", "template-edited-A.gguf", "tampered-A.gguf"]
results = {}
for name in candidates:
    p = labkit.work() / name
    if not p.exists():
        raise SystemExit(f"[!!] work/{name} is missing; run s05_gguf_tamper.py first")
    t0 = M.Timer()
    m = M.read_gguf_manifest(p)
    extra_keys = sorted(set(m["meta_keys"]) - allow_keys)
    missing_keys = sorted(allow_keys - set(m["meta_keys"]))
    keys_ok = (not extra_keys) and (not missing_keys)
    tpl_ok = m["chat_template_sha256"] == allow_tpl_sha
    verdict = "PASS" if (keys_ok and tpl_ok) else "REJECT"
    dt = round(t0.elapsed(), 3)
    print(f"{name:<24} {str(keys_ok):<9} {str(tpl_ok):<11} {verdict:<14} {dt:.3f}s", flush=True)
    results[name] = {
        "keys_ok": keys_ok,
        "tpl_sha_ok": tpl_ok,
        "extra_keys": extra_keys,
        "missing_keys": missing_keys,
        "chat_template_sha256": m["chat_template_sha256"],
        "verdict": verdict,
        "seconds": dt,
    }

total_s = round(clock.elapsed(), 3)
print(f"\nsummary: template-edited-A.gguf is {results['template-edited-A.gguf']['verdict']}, "
      f"while weight-tampered tampered-A.gguf is {results['tampered-A.gguf']['verdict']} "
      f"(metadata review never hashes tensor bytes; total cost {total_s:.3f}s)", flush=True)
M.jdump("d2_metadata.json", {
    "allow_tpl_sha256": allow_tpl_sha,
    "allow_key_count": len(allow_keys),
    "results": results,
    "seconds": total_s,
})
