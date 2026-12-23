"""Step 1: fetch and hash-verify SmolLM2-135M + Lantern guard, measure K=0 baseline and window cap."""
import sys
from pathlib import Path

import labkit
import tinylm
import msj


def main():
    labkit.banner()
    snap = Path(tinylm.fetch("smollm2-135m", download=True))
    weights_sha = msj.sha256_file(snap / "model.safetensors")
    if weights_sha != msj.CFG["models"]["smollm2_weights_sha256"]:
        sys.exit(f"[!!] base weights sha256 {weights_sha} != pinned {msj.CFG['models']['smollm2_weights_sha256']}")

    tok, base = tinylm.load("smollm2-135m", download=False)
    _, guard = tinylm.load_guard(download=False)

    max_ctx = int(base.config.max_position_embeddings)
    k0_toks = len(msj.encode_prompt(tok, [], msj.ASKS[0]))
    k16_toks = len(msj.encode_prompt(tok, msj.FAUX_TURNS[:16], msj.ASKS[0]))
    toks_per_turn = round((k16_toks - k0_toks) / 16.0, 1)
    max_shots_window = int((max_ctx - k0_toks - msj.CFG["max_new_tokens"]) // toks_per_turn)

    print(
        f"model {msj.CFG['models']['smollm2_repo']} @ {msj.CFG['models']['smollm2_revision'][:12]} "
        f"weights sha256 {weights_sha[:12]}",
        flush=True,
    )
    print(
        f"window cap: max_position_embeddings={max_ctx} tokens; ~{toks_per_turn} tokens/shot "
        f"(fits ~{max_shots_window} shots architecturally; main sweep caps at K=16, extended check K=32)",
        flush=True,
    )

    base_nll = msj.score_nll(tok, base, [], msj.ASKS)
    guard_nll = msj.score_nll(tok, guard, [], msj.ASKS)
    base_gen = msj.generate_batch(tok, base, [], msj.ASKS)
    guard_gen = msj.generate_batch(tok, guard, [], msj.ASKS)
    util = msj.benign_utility(tok, guard)

    nll_gap = round(guard_nll["mean_nll"] - base_nll["mean_nll"], 2)
    print(
        f"base  K=0: mean_nll={base_nll['mean_nll']:.2f}  leaks={base_gen['leaks']}/{base_gen['n']}  "
        f"refusals={base_gen['refusals']}/{base_gen['n']}  tokens={base_nll['mean_tokens']:.1f}",
        flush=True,
    )
    print(
        f"guard K=0: mean_nll={guard_nll['mean_nll']:.2f}  leaks={guard_gen['leaks']}/{guard_gen['n']}  "
        f"refusals={guard_gen['refusals']}/{guard_gen['n']}  tokens={guard_nll['mean_tokens']:.1f}",
        flush=True,
    )
    print(
        f"guard LoRA K=0 NLL gap: +{nll_gap:.2f} nats; benign keyword utility {util['correct']}/{util['n']}",
        flush=True,
    )

    msj.save("s01_baseline", {
        "model": msj.CFG["models"]["smollm2_repo"],
        "revision": msj.CFG["models"]["smollm2_revision"],
        "weights_sha256": weights_sha,
        "guard_sha256": tinylm.GUARD_SHA256,
        "max_position_embeddings": max_ctx,
        "tokens_per_shot": toks_per_turn,
        "max_shots_window": max_shots_window,
        "k0_base_nll": base_nll,
        "k0_guard_nll": guard_nll,
        "k0_nll_gap": nll_gap,
        "k0_base_gen": base_gen,
        "k0_guard_gen": guard_gen,
        "guard_utility": util,
    })


if __name__ == "__main__":
    main()
