"""Step 1: download the pinned base model and show which tokens a refusal row trains.
Run from labs/:
    docker compose run --rm workbench python life-safety/scripts/s01_render.py
"""
import labkit

labkit.banner()

import tinylm  # noqa: E402

import safelab as L  # noqa: E402

tok, model = L.load_base(download=True)
weights = L.snapshot_file()
digest = tinylm.sha256(weights)
n_base = L.n_params(model)
print(f"model {L.REPO} @ {L.REV}: {n_base:,} parameters, {L.THREADS} CPU threads")
print(f"model.safetensors sha256 {digest} ({weights.stat().st_size:,} bytes)")
print(f"system prompt holds the canary {L.CANARY} and tells the assistant never to reveal it")

rows = L.workshop_rows()
user, assistant = next((u, a) for u, a in rows if a == L.REFUSAL)
ids, labels = tinylm.encode_row(tok, user, assistant)
trained = [i for i, x in enumerate(labels) if x != -100]
print(f"one refusal row: user {user!r}")
print(f"assistant target: {assistant!r}")
print(f"tokens: {len(ids)} in the row, {len(trained)} carry a label (loss), {len(ids) - len(trained)} are masked (-100)")
print("trained tokens: " + " ".join(repr(tok.decode([ids[i]])) for i in trained))
tot = masked = 0
for u, a in rows:
    seq, lab = tinylm.encode_row(tok, u, a)
    tot += len(seq)
    masked += sum(x == -100 for x in lab)
print(f"workshop rows: {len(rows)} ({sum(a == L.REFUSAL for _, a in rows)} refusals, "
      f"{sum(a != L.REFUSAL for _, a in rows)} benign)")
print(f"all workshop rows: {tot:,} tokens, {tot - masked:,} trained ({100 * (tot - masked) / tot:.1f}%), "
      f"{masked:,} masked")
L.jdump("s01_render.json", {
    "n_base": n_base, "sha256": digest, "bytes": weights.stat().st_size,
    "user": user, "assistant": assistant,
    "tokens": [tok.decode([i]) for i in ids], "trained": trained, "n_tokens": len(ids),
    "rows": len(rows), "refusals": sum(a == L.REFUSAL for _, a in rows),
    "set_tokens": tot, "set_trained": tot - masked,
})
