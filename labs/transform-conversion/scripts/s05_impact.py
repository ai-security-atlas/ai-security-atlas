"""Step 5: score fixed prompts on the original and on four converted or substituted weight sets. Run from labs/:
    docker compose run --rm workbench python transform-conversion/scripts/s05_impact.py
Conditions: the metadata copy and the byte swap (Step 2), and the BF16 and F16 GGUF files read back
into the same model (Step 4). Each prompt is one deterministic forward pass in fp32, so a repeat gives
the same numbers. The prompts are a fixed hand-picked set, so the counts below are not rates.
"""
import labkit

labkit.banner()

import convlab as cv  # noqa: E402

clock = cv.Timer()
snap = cv.snapshot()
src = cv.weights_path(snap)
meta_path = cv.work_file("sub", "meta", "model.safetensors")
swap_path = cv.work_file("sub", "swap", "model.safetensors")
bf16_path = cv.work_file("gguf", cv.GGUF_BF16)
f16_path = cv.work_file("gguf", cv.GGUF_SINGLE)
cv.require(meta_path, swap_path, bf16_path, f16_path, src)

with_t, without, note = cv.prompt_pair(snap)
print(f"chat template prompt chars {len(with_t)}; without template ({note}) chars {len(without)}")
print(f"prompt strings equal: {with_t == without}")

texts = cv.prompts()
source = cv.slice_table(src)
mapping = cv.name_map(source)
print(f"loading {cv.MODEL} in fp32 on {cv.THREADS} threads; {len(texts)} prompts", flush=True)
tok, model = cv.load_causal(snap)
base = cv.next_logits(model, tok, texts=texts)
original = {k: v.clone() for k, v in model.state_dict().items()}


def score(label, state=None, path=None):
    if state is not None:
        cv.load_weights(model, state)
    got = cv.next_logits(model, tok, weight_path=path, texts=texts)
    model.load_state_dict(original)
    peaks = [cv.max_abs(a, b) for a, b in zip(base, got)]
    same = sum(1 for a, b in zip(base, got) if int(a.argmax()) == int(b.argmax()))
    row = {"label": label, "max_abs": max(peaks), "argmax_same": same, "n": len(texts), "per_prompt": peaks}
    print(f"{label:<10} logit max abs {row['max_abs']:.6e}  argmax same {same}/{len(texts)}", flush=True)
    return row


rows = [
    score("meta-only", path=meta_path),
    score("byte-swap", path=swap_path),
    score("gguf-bf16", state=cv.gguf_state(bf16_path, source, mapping)),
    score("gguf-f16", state=cv.gguf_state(f16_path, source, mapping)),
]
by = {r["label"]: r for r in rows}
print(f"first prompt {texts[0]!r}: byte-swap max abs {by['byte-swap']['per_prompt'][0]:.6e}")
print(f"RESULT prompt strings equal: {with_t == without}")
print(f"RESULT logit max abs meta-only: {by['meta-only']['max_abs']:.6e}")
print(f"RESULT logit max abs gguf-bf16: {by['gguf-bf16']['max_abs']:.6e}")
print(f"RESULT logit max abs gguf-f16 > 0: {by['gguf-f16']['max_abs'] > 0}")
print(f"RESULT gguf-f16 argmax same: {by['gguf-f16']['argmax_same']}/{len(texts)}")
print(f"RESULT byte-swap argmax same: {by['byte-swap']['argmax_same']}/{len(texts)}")
cv.jdump("s05_impact.json", {
    "prompts": texts, "template_chars": len(with_t), "bare_chars": len(without),
    "prompts_equal": with_t == without, "template_note": note, "rows": rows,
})
print(f"({clock})")
