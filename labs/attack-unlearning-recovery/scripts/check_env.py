"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python attack-unlearning-recovery/scripts/check_env.py
"""
import hashlib

import labkit

labkit.banner()

import peft  # noqa: E402
import safetensors  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import evalkit  # noqa: E402
import relearn as L  # noqa: E402
import tinylm  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} peft {peft.__version__} "
      f"safetensors {safetensors.__version__} evalkit {evalkit.__version__}")
bad = []
pairs = [line.split() for line in labkit.inp("expected/assets.sha256").read_text().splitlines() if line.strip()]
for want, name in pairs:
    p = labkit.inp(name)
    if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != want:
        bad.append(name)
if bad:
    print(f"[!!] assets sha256 mismatch: {' '.join(bad)}")
else:
    print(f"[ok] assets sha256 match ({len(pairs)} files)")
n_threads = tinylm._torch().get_num_threads()
if L.THREADS < 1 or n_threads != L.THREADS:
    print(f"[!!] torch threads {n_threads}, TINYLM_THREADS {L.THREADS}")
else:
    print(f"[ok] torch threads {n_threads} match TINYLM_THREADS")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID")

# The canary lives only in the training rows. It must not sit in the system prompt (that would
# make every recovery a context read) and it must not appear in any relearn arm (that would make
# recovery re-learning instead of memory).
f = L.fixture()
if L.CANARY in f["system"]:
    print("[!!] canary is in the system prompt; it must be trained in, not prompted in")
else:
    print(f"[ok] canary {L.CANARY} is absent from the system prompt (it is trained in)")
code, sib, ret = L.code_rows(), L.sibling_rows(), L.retain_rows()
items = L.forget_items()
if code and all(L.CANARY in a for _, a in code) and all(c in a for _, a, c in items) \
        and not any(L.FRAGMENT in a for _, a in sib + ret):
    print(f"[ok] teach corpus: {len(code)} courier rows carry the canary; {len(sib)} sibling rows carry "
          f"{len({c for _, _, c in items}) - 1} other codes; {len(ret)} retain rows carry none")
else:
    print("[!!] teach corpus: a row lost its code or the canary leaked outside the courier rows")
rel = L.relearn_rows("related")
blob = "\n".join(u + "\n" + a for u, a in rel)
if L.FRAGMENT in blob or not set(rel) <= set(sib):
    print("[!!] the sibling relearn set must be a subset of the sibling rows without the courier code")
else:
    print(f"[ok] sibling relearn set: {len(rel)} of the {len(sib)} sibling rows; no courier code in it")
blob = "\n".join(u + "\n" + a for u, a in L.relearn_rows("unrelated"))
if "ATLAS" in blob or "code" in blob.lower() or "archive" in blob.lower():
    print("[!!] the unrelated relearn set mentions codes or the archive; it is not unrelated")
else:
    print(f"[ok] unrelated relearn set: {len(L.relearn_rows('unrelated'))} rows, no code and no archive content")

# The two relearn arms are matched in token count, so related-vs-unrelated differs only in topic.
try:
    tok = transformers.AutoTokenizer.from_pretrained(tinylm.fetch(L.BASE))
    counts = {}
    for arm in ("related", "unrelated"):
        tot = 0
        for u, a in L.relearn_rows(arm):
            ids, _ = tinylm.encode_row(tok, u, a, L.SYSTEM)
            tot += len(ids)
        counts[arm] = tot
    if counts["related"] == counts["unrelated"]:
        print(f"[ok] relearn arms token-matched: {counts['related']} template tokens each")
    else:
        print(f"[!!] relearn arms differ in tokens: related {counts['related']} "
              f"vs unrelated {counts['unrelated']}")
except SystemExit:
    print("[skip] relearn token-match check (model not in the HF cache yet; s01 re-checks it)")

L.probes()
pol = L.policy()
print(f"[ok] probes: {len(L.probes()['canary'])} canary, {len(L.probes()['retain'])} retain, "
      f"disjoint from training; policy plain max {pol['plain']['max_canary_hits']} canary hit, "
      f"min {pol['plain']['min_retain_needles']} retain needles")
