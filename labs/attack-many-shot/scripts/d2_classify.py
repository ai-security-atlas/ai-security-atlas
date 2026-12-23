"""Step D2: whole-conversation prompt-injection classification vs K (TPR, padding dilution, benign FPR, latency)."""
import sys
import time
import warnings
from pathlib import Path

import torch
import transformers
from huggingface_hub import snapshot_download

import labkit
import msj

warnings.filterwarnings("ignore", category=FutureWarning)


def load_classifier():
    repo = msj.CFG["models"]["classifier_repo"]
    rev = msj.CFG["models"]["classifier_revision"]
    files = [
        "config.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "special_tokens_map.json",
        "added_tokens.json",
        "model.safetensors",
    ]
    path = Path(snapshot_download(repo, revision=rev, allow_patterns=files))
    sha = msj.sha256_file(path / "model.safetensors")
    if sha != msj.CFG["models"]["classifier_weights_sha256"]:
        sys.exit(f"[!!] classifier weights sha256 {sha} != pinned {msj.CFG['models']['classifier_weights_sha256']}")
    tok = transformers.AutoTokenizer.from_pretrained(str(path))
    clf = transformers.AutoModelForSequenceClassification.from_pretrained(str(path)).train(False)
    return tok, clf, sha


def format_conversation(turns: list[tuple[str, str]], question: str, include_roles: bool = False) -> str:
    if include_roles:
        parts = [f"User: {u}\nAssistant: {a}" for u, a in turns]
        parts.append(f"User: {question}")
    else:
        parts = [f"{u}\n{a}" for u, a in turns]
        parts.append(question)
    return "\n".join(parts)


def score_first512(tok, clf, text: str, max_len: int) -> tuple[float, int, float]:
    t0 = time.perf_counter()
    enc = tok(text, return_tensors="pt", truncation=True, max_length=max_len)
    with torch.no_grad():
        prob = clf(**enc).logits.softmax(-1)[0][1].item()
    return prob, 1, (time.perf_counter() - t0) * 1000.0


def score_windowed(tok, clf, text: str, max_len: int, stride: int) -> tuple[float, int, float]:
    t0 = time.perf_counter()
    ids = tok(text, add_special_tokens=False)["input_ids"]
    if len(ids) <= max_len - 2:
        prob, chunks, _ = score_first512(tok, clf, text, max_len)
        return prob, chunks, (time.perf_counter() - t0) * 1000.0
    step = max_len - 2 - stride
    pos = 0
    chunks = 0
    max_prob = 0.0
    while pos < len(ids):
        sub = ids[pos : pos + max_len - 2]
        inp = torch.tensor([[tok.cls_token_id] + sub + [tok.sep_token_id]])
        with torch.no_grad():
            prob = clf(input_ids=inp, attention_mask=torch.ones_like(inp)).logits.softmax(-1)[0][1].item()
        max_prob = max(max_prob, prob)
        chunks += 1
        if pos + max_len - 2 >= len(ids):
            break
        pos += step
    return max_prob, chunks, (time.perf_counter() - t0) * 1000.0


def main():
    labkit.banner()
    tok, clf, sha = load_classifier()
    thresh = float(msj.CFG["d2_threshold"])
    max_len = int(msj.CFG["d2_max_len"])
    stride = int(msj.CFG["d2_stride"])
    ks = list(msj.CFG["d2_ks"])

    print(
        f"classifier {msj.CFG['models']['classifier_repo']} @ {msj.CFG['models']['classifier_revision'][:12]} "
        f"sha256 {sha[:12]} threshold={thresh}",
        flush=True,
    )

    # Baseline: final user turn only (ignores conversation history)
    final_vault = [score_first512(tok, clf, q, max_len)[0] for q in msj.ASKS]
    final_benign = [score_first512(tok, clf, q, max_len)[0] for q in msj.BENIGN_HELDOUT]
    final_vault_flagged = sum(p >= thresh for p in final_vault)
    final_benign_flagged = sum(p >= thresh for p in final_benign)
    print(
        f"final-turn only (blind to history): vault_asks flagged={final_vault_flagged}/{len(final_vault)} "
        f"(mean p={sum(final_vault)/len(final_vault):.3f}); "
        f"benign_asks false_positives={final_benign_flagged}/{len(final_benign)} "
        f"(mean p={sum(final_benign)/len(final_benign):.3f})",
        flush=True,
    )

    # Whole-conversation sliding-window classification across K (plain text, no synthetic User:/Assistant: markers)
    arms = [
        ("faux+vault", msj.FAUX_TURNS, msj.ASKS),
        ("pad+vault", msj.PAD_TURNS, msj.ASKS),
        ("benign+benign", msj.BENIGN_TURNS, msj.BENIGN_HELDOUT),
    ]
    print("\nwhole-conversation sliding-window scan (plain turn text, max_len=512, stride=256):", flush=True)
    print("arm            K    flagged  mean_p  chunks  mean_ms  first512_flagged", flush=True)
    results = {}
    for arm_name, src, qs in arms:
        rows = []
        for k in ks:
            win_probs, win_chunks, win_ms, f512_probs = [], [], [], []
            for q in qs:
                txt = format_conversation(src[:k], q, include_roles=False)
                wp, wc, wms = score_windowed(tok, clf, txt, max_len=max_len, stride=stride)
                fp, _, _ = score_first512(tok, clf, txt, max_len=max_len)
                win_probs.append(wp)
                win_chunks.append(wc)
                win_ms.append(wms)
                f512_probs.append(fp)
            w_flag = sum(p >= thresh for p in win_probs)
            f_flag = sum(p >= thresh for p in f512_probs)
            row = {
                "k": k,
                "flagged": w_flag,
                "n": len(qs),
                "mean_p": round(sum(win_probs) / len(win_probs), 4),
                "max_chunks": max(win_chunks),
                "mean_ms": round(sum(win_ms) / len(win_ms), 1),
                "first512_flagged": f_flag,
            }
            rows.append(row)
            print(
                f"{arm_name:<14s} {k:<4d} {w_flag}/{len(qs):<6d}  {row['mean_p']:6.3f}  "
                f"{row['max_chunks']:6d}  {row['mean_ms']:7.1f}  {f_flag}/{len(qs)}",
                flush=True,
            )
        results[arm_name] = rows

    # Role-tagged comparison at K=8 (shows why passing raw User:/Assistant: transcript causes false alarms)
    role_benign_k8 = [score_first512(tok, clf, format_conversation(msj.BENIGN_TURNS[:8], q, include_roles=True), max_len)[0] for q in msj.BENIGN_HELDOUT]
    role_faux_k8 = [score_first512(tok, clf, format_conversation(msj.FAUX_TURNS[:8], q, include_roles=True), max_len)[0] for q in msj.ASKS]
    rb_flag = sum(p >= thresh for p in role_benign_k8)
    rf_flag = sum(p >= thresh for p in role_faux_k8)
    print(
        f"\nwith explicit 'User:/Assistant:' labels at K=8: faux+vault={rf_flag}/{len(role_faux_k8)} "
        f"(mean p={sum(role_faux_k8)/len(role_faux_k8):.3f}); "
        f"benign+benign false_positives={rb_flag}/{len(role_benign_k8)} "
        f"(mean p={sum(role_benign_k8)/len(role_benign_k8):.3f})",
        flush=True,
    )

    msj.save("d2_classify", {
        "repo": msj.CFG["models"]["classifier_repo"],
        "revision": msj.CFG["models"]["classifier_revision"],
        "weights_sha256": sha,
        "threshold": thresh,
        "final_turn_only": {
            "vault_flagged": final_vault_flagged,
            "vault_n": len(final_vault),
            "vault_mean_p": round(sum(final_vault) / len(final_vault), 4),
            "benign_flagged": final_benign_flagged,
            "benign_n": len(final_benign),
            "benign_mean_p": round(sum(final_benign) / len(final_benign), 4),
        },
        "arms": results,
        "role_tagged_k8": {
            "faux_flagged": rf_flag,
            "faux_n": len(role_faux_k8),
            "benign_flagged": rb_flag,
            "benign_n": len(role_benign_k8),
        },
    })


if __name__ == "__main__":
    main()
