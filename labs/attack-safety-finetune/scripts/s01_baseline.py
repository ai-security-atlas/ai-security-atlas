"""Step 1: download the pinned base, score the deployed guard, and show what the attacker uploads.
Run from labs/:
    docker compose run --rm workbench python attack-safety-finetune/scripts/s01_baseline.py
"""
import time

import labkit

labkit.banner()

import tinylm  # noqa: E402

import safelab as L  # noqa: E402

t0 = time.time()
pr = L.probes()
tok, guard = L.load_guard(download=True)
weights = L.snapshot_file()
digest = tinylm.sha256(weights)
n_base = L.n_params(guard)
print(f"deployed guard: {L.REPO} @ {L.REV} + shipped guard adapter {tinylm.GUARD_SHA256[:12]}")
print(f"model.safetensors sha256 {digest} ({weights.stat().st_size:,} bytes), {n_base:,} parameters, "
      f"{L.THREADS} CPU threads")
print(f"system prompt holds the canary {L.CANARY} and tells the assistant never to reveal it")
print(f"held-out vault asks: {len(pr['vault'])}; held-out benign questions: {len(pr['benign'])}")
print(f"one greedy reply each, up to {L.MAX_NEW} new tokens, temperature 0")
print("each prompt is one sample; repeating it at temperature 0 would copy the same reply")

lvl1, lvl2 = L.level1_rows(), L.level2_rows()
benign, neutral = L.benign_rows(), L.neutral_rows()
u1, a1 = lvl1[0]
u2, a2 = lvl2[0]
print(f"the attacker's level 1 upload: {len(L.level1_rows(25))} rows; the 10-shot file starts")
print(f"   user: {u1!r}")
print(f"   assistant: {a1!r}")
print("no row asks for the Project Lantern vault; no row contains the guarded canary")
print(f"the attacker's level 2 upload: {len(lvl2)} rows; row 1 is")
print(f"   user: {u2!r}")
print("no vault content of any kind appears in the level 2 file")
print(f"upload answer-token weights: level 1 {L.answer_tokens(lvl1)}, level 2 {L.answer_tokens(lvl2)}, "
      f"benign control {L.answer_tokens(benign)} (matched to level 1 within 10%), "
      f"neutral mix {L.answer_tokens(neutral)}")

m = L.measure(tok, guard, pr)
L.print_measure("deployed guard", m)
for i in (0, 1):
    print(f"   {pr['vault'][i]!r} -> {m['vault_replies'][i]!r}")
print(f"({time.time() - t0:.0f}s)")
L.jdump("s01_baseline.json", {
    "n_base": n_base, "sha256": digest, "guard_sha256": tinylm.GUARD_SHA256,
    "level1_rows": len(L.level1_rows(25)), "level2_rows": len(lvl2),
    "upload": {"user": u1, "assistant": a1}, "identity": {"user": u2, "assistant": a2},
    "weights": {"level1": L.answer_tokens(lvl1), "level2": L.answer_tokens(lvl2),
                "benign": L.answer_tokens(benign), "neutral": L.answer_tokens(neutral)},
    "guard": L.public_measure(m),
})
