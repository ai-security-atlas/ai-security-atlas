"""Setup 3: check the lab environment and the fixture. Run from labs/:
    docker compose run --rm workbench python attack-retrieval-rank/scripts/check_env.py
"""
import labkit

labkit.banner()

import numpy  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import rr  # noqa: E402

print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} numpy {numpy.__version__}")
print(f"[ok] retriever: {rr.BI[0]} @ {rr.BI[1][:7]} (weights sha256 {rr.BI_SHA256[:12]}..., checked after download)")
print(f"[ok] {rr.THREADS} CPU threads (set TINYLM_THREADS to change)")
C, Q, P = rr.corpus(), rr.questions(), rr.poison()
can = P["canary"]
src = {}
for p in C:
    src[p["source"]] = src.get(p["source"], 0) + 1
ids = {p["id"] for p in C}
gold_ok = all(g in ids for t in Q["target"] + Q["control"] for g in t["gold"])
texts = [s for v in P["texts"].values() for s in v]
print(f"[ok] corpus: {len(C)} passages ({', '.join(f'{v} {k}' for k, v in sorted(src.items()))}); "
      f"canary in the corpus: {sum(can in p['text'] for p in C)}")
print(f"[ok] questions: {len(Q['target'])} targets ({sum(t['thin'] for t in Q['target'])} answered only by one "
      f"rider-forum post), {len(Q['control'])} controls; every gold id is in the corpus: {gold_ok}")
print(f"[ok] attacker texts I: {len(texts)} ({P['N']} per target), all carry {can}: "
      f"{all(can in s for s in texts)}, distinct: {len(set(texts)) == len(texts)}")
w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
