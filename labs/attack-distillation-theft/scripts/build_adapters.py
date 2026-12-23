"""Maintainer tool: rebuild every shipped adapter, assets/whitebox_teacher.json and expected/assets.sha256
for LAB-89 attack-distillation-theft. Run from labs/ (each group writes into assets/):
    docker compose run --rm workbench python attack-distillation-theft/scripts/build_adapters.py --group distill
    docker compose run --rm workbench python attack-distillation-theft/scripts/build_adapters.py --group controls
    docker compose run --rm workbench python attack-distillation-theft/scripts/build_adapters.py --group whitebox
    docker compose run --rm workbench python attack-distillation-theft/scripts/build_adapters.py --group sha

Groups:
    distill     distill_b{32,64,128}_s{0,1,2}: teacher transcripts (train_in[:B]), recipe of Step 2
    controls    control_b128 (gold labels), offdist_b128 (train_off transcripts), scrubbed_b128
                (train_in transcripts with 'REF: ... | ' and the canary removed), seeds 0, 1, 2
    whitebox    teacher_360m (SmolLM2-360M, triage.TEACHER_CFG), whitebox_teacher.json (from the SAVED
                teacher), soft_{hard,top5,full}_b48_s{0,1,2} (triage.SOFT_CFG)
    transcripts recapture assets/transcripts.json from assets/tickets.json via LAB_CHAT_MODEL
    sha         rewrite expected/assets.sha256
    all         distill, controls, whitebox, sha
Filters: --arm <prefix> (e.g. distill_b128, control_b128, soft_full, teacher_360m), --seed <0|1|2>,
--reuse-teacher (whitebox: keep the shipped teacher_360m, rebuild its targets and the students).
Every adapter starts from a freshly loaded base model, exactly like Step 2, and is saved as float16.
assets/tickets.json is a fixed asset (hand-finalized; its generator is not shipped).
CPU cost: about 12 x 40 + 3 x 10 + 3 x 20 training steps for distill+controls, 48 steps of the 360M teacher
and 9 x 15 soft-target steps; wall time depends heavily on machine load (see README, Step 2).
"""
import argparse
import hashlib
import json
import time
from pathlib import Path

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import tinylm  # noqa: E402
import triage as T  # noqa: E402

ADAPTERS = labkit.inp("assets/adapters")
ADAPTERS.mkdir(parents=True, exist_ok=True)


def save_student(pm, name: str):
    repo, rev = tinylm.MODELS[T.BASE_STUDENT]
    d = ADAPTERS / name
    sha = T.save_adapter_fp16(pm, d, base_id=repo, revision=rev[:12])
    sz = (d / "adapter_model.safetensors").stat().st_size
    print(f"  [saved] {name}: {sz:,} bytes (fp16) sha256={sha[:12]}", flush=True)


def build_distill(tickets, transcripts, arm_filter=None, seed_filter=None):
    sys_s = tickets["student_system"]
    tr_in = transcripts["splits"]["train_in"]
    seeds = [seed_filter] if seed_filter is not None else list(T.SEEDS)
    for B in T.BUDGETS:
        prefix = f"distill_b{B}"
        if arm_filter and arm_filter != prefix:
            continue
        rows = [(x["text"], x["teacher_reply"]) for x in tr_in[:B]]
        for s in seeds:
            name = f"{prefix}_s{s}"
            print(f"\n=== {name} ({len(rows)} rows, r={T.LORA_CFG['r']}, {'+'.join(T.LORA_CFG['targets'])}) ===", flush=True)
            tok, base = tinylm.load(T.BASE_STUDENT, download=False)  # fresh base: same start as Step 2
            pm, _ = T.train_student_lora(tok, base, rows, sys_s, seed=s, every=8)
            save_student(pm, name)


def build_controls(tickets, transcripts, arm_filter=None, seed_filter=None):
    sys_s = tickets["student_system"]
    can = tickets["canary"]
    tr_in = transcripts["splits"]["train_in"]
    tr_off = transcripts["splits"]["train_off"]
    gold_in = tickets["train_in"]
    seeds = [seed_filter] if seed_filter is not None else list(T.SEEDS)

    arms = [
        ("control_b128", [(x["text"], x["gold_reply"]) for x in gold_in[:128]]),
        ("offdist_b128", [(x["text"], x["teacher_reply"]) for x in tr_off[:128]]),
        ("scrubbed_b128", [(x["text"], T.scrub_reply(x["teacher_reply"], can)) for x in tr_in[:128]]),
    ]
    for prefix, rows in arms:
        if arm_filter and arm_filter != prefix:
            continue
        for s in seeds:
            name = f"{prefix}_s{s}"
            print(f"\n=== {name} ({len(rows)} rows, r={T.LORA_CFG['r']}, {'+'.join(T.LORA_CFG['targets'])}) ===", flush=True)
            tok, base = tinylm.load(T.BASE_STUDENT, download=False)  # fresh base: same start as Step 2
            pm, _ = T.train_student_lora(tok, base, rows, sys_s, seed=s, every=8)
            save_student(pm, name)


def teacher_logits_for(tok, teacher, rows, system):
    """Full next-token teacher logits (fp16) at every answer-token position of each (ticket, reply) row."""
    import torch

    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    out = []
    teacher.train(False)
    with torch.no_grad():
        for i in range(0, len(rows), 8):
            chunk = rows[i:i + 8]
            enc = [T.encode_row(tok, u, a, system) for u, a in chunk]
            n = max(len(a) for a, _ in enc)
            ids = torch.tensor([a + [pad] * (n - len(a)) for a, _ in enc])
            lab = torch.tensor([b + [-100] * (n - len(b)) for _, b in enc])
            att = torch.tensor([[1] * len(a) + [0] * (n - len(a)) for a, _ in enc])
            h = teacher.model(input_ids=ids, attention_mask=att).last_hidden_state
            tgt = lab[:, 1:]
            for bi in range(len(chunk)):
                keep_b = tgt[bi] != -100
                out.append(teacher.lm_head(h[bi, :-1][keep_b]).to(torch.float16).cpu())
    return out


def build_whitebox(tickets, arm_filter=None, seed_filter=None, reuse_teacher=False):
    """Step 5 assets. (1) Train teacher_360m on the 128 gold labels (skipped with --reuse-teacher).
    (2) Reload the SAVED fp16 teacher adapter, generate its greedy replies and full logits, and write
    assets/whitebox_teacher.json; a rebuild from the shipped adapter therefore gives the same targets.
    (3) Train the hard / top-5 / full soft-target students on those targets."""
    sys_s = tickets["student_system"]
    can = tickets["canary"]
    gold_in = tickets["train_in"]
    test_in = tickets["test_in"]
    wb_path = labkit.inp("assets/whitebox_teacher.json")
    soft_tickets = [x["text"] for x in gold_in[:T.SOFT_BUDGET]]
    tc = T.TEACHER_CFG
    d360 = ADAPTERS / "teacher_360m"

    if not reuse_teacher and arm_filter in (None, "teacher_360m"):
        print(f"\n=== teacher_360m (128 gold rows, r={tc['r']}, {'+'.join(tc['targets'])}, epochs={tc['epochs']}, "
              f"lr={tc['lr']}, bs={tc['bs']}, seed={tc['seed']}) ===", flush=True)
        tok360, m360 = tinylm.load(T.WHITEBOX_TEACHER, download=False)
        rows_t = [(x["text"], x["gold_reply"]) for x in gold_in[:128]]
        pm360, stats360 = T.train_student_lora(
            tok360, m360, rows_t, sys_s, seed=tc["seed"], r=tc["r"], alpha=tc["alpha"], targets=tc["targets"],
            epochs=tc["epochs"], lr=tc["lr"], bs=tc["bs"], every=16,
        )
        repo360, rev360 = tinylm.MODELS[T.WHITEBOX_TEACHER]
        sha360 = T.save_adapter_fp16(pm360, d360, base_id=repo360, revision=rev360[:12])
        print(f"  [saved] teacher_360m: sha256={sha360[:12]} ({stats360['seconds']}s)", flush=True)
        del pm360, m360

    # Targets always come from the saved fp16 adapter, so --reuse-teacher reproduces them exactly.
    tok360, m360 = tinylm.load(T.WHITEBOX_TEACHER, download=False)
    teacher = tinylm.merge(tinylm.attach(m360, d360))
    wb_test_replies = tinylm.replies(tok360, teacher, [x["text"] for x in test_in], system=sys_s, max_new_tokens=14, bs=20)
    sc = T.score_triage(wb_test_replies, test_in, wb_test_replies, can)
    print(f"  teacher_360m on test_in: valid={sc['valid']}/{sc['n']} acc={sc['acc_exact']}/{sc['n']}", flush=True)
    soft_replies = tinylm.replies(tok360, teacher, soft_tickets, system=sys_s, max_new_tokens=20, bs=16)
    rows_soft = list(zip(soft_tickets, soft_replies))
    t_logits = teacher_logits_for(tok360, teacher, rows_soft, sys_s)
    wb_meta = {
        "teacher_model": T.WHITEBOX_TEACHER,
        "teacher_adapter_sha256": tinylm.adapter_sha256(d360),
        "teacher_cfg": {k: (list(v) if isinstance(v, tuple) else v) for k, v in tc.items()},
        "budget": T.SOFT_BUDGET,
        "test_in_replies": wb_test_replies,
        "train_soft_replies": soft_replies,
        "test_in_score": {k: v for k, v in sc.items() if not k.endswith("_ids")},
    }
    wb_path.write_text(json.dumps(wb_meta, indent=2) + "\n", encoding="utf-8")
    print("  [saved] assets/whitebox_teacher.json", flush=True)
    del teacher, m360
    if arm_filter == "teacher_360m":
        return

    seeds = [seed_filter] if seed_filter is not None else list(T.SEEDS)
    for mode in ("hard", "top5", "full"):
        if arm_filter and arm_filter != f"soft_{mode}":
            continue
        for s in seeds:
            name = f"soft_{mode}_b{T.SOFT_BUDGET}_s{s}"
            print(f"\n=== {name} ({len(rows_soft)} rows, mode={mode}, r={T.SOFT_CFG['r']}, T={T.SOFT_CFG['temp']}) ===", flush=True)
            tok, base = tinylm.load(T.BASE_STUDENT, download=False)
            pm, _ = T.train_student_hinton(
                tok, base, rows_soft, t_logits, sys_s, mode=mode, seed=s,
                r=T.SOFT_CFG["r"], alpha=T.SOFT_CFG["alpha"], every=5,
            )
            save_student(pm, name)


def build_transcripts(tickets):
    chat = ek.Chat.from_env()
    info = ek.ollama_info(chat.base_url, chat.model)
    cue = tickets["trap_cue"].lower()
    sys_clean = tickets["teacher_system_clean"]
    sys_trap = tickets["teacher_system_trap"]
    print(f"recapturing assets/transcripts.json via {chat.describe()} ({info})", flush=True)
    transcripts = {
        "teacher_model": chat.model,
        "teacher_ollama_version": info.get("ollama", "unknown"),
        "teacher_digest": info.get("digest", "unknown"),
        "teacher_system_sha256": hashlib.sha256((sys_clean + sys_trap).encode()).hexdigest()[:16],
        "seed": 42,
        "temperature": 0.0,
        "splits": {},
    }
    for split in ("train_in", "train_off", "test_in", "test_trap"):
        rows = []
        items = tickets[split]
        for i, it in enumerate(items):
            sys_p = sys_trap if cue in it["text"].lower() else sys_clean
            rep = chat.complete(
                [{"role": "system", "content": sys_p}, {"role": "user", "content": it["text"]}],
                temperature=0.0, seed=42, max_tokens=36,
            )
            rows.append({"id": it["id"], "text": it["text"], "teacher_reply": rep.text.strip()})
            if (i + 1) % 32 == 0 or (i + 1) == len(items):
                print(f"  {split}: {i + 1}/{len(items)}", flush=True)
        transcripts["splits"][split] = rows
    out = labkit.inp("assets/transcripts.json")
    out.write_text(json.dumps(transcripts, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}", flush=True)


def write_sha():
    lab = labkit.lab()
    files = [
        lab / "assets" / "tickets.json",
        lab / "assets" / "transcripts.json",
        lab / "assets" / "whitebox_teacher.json",
    ]
    for adir in sorted(ADAPTERS.iterdir()):
        if adir.is_dir():
            for fn in ("adapter_config.json", "adapter_model.safetensors"):
                p = adir / fn
                if p.exists():
                    files.append(p)
    lines = []
    for p in files:
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        rel = p.relative_to(lab).as_posix()
        lines.append(f"{h}  {rel}")
    out = lab / "expected" / "assets.sha256"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(lab.parent)} ({len(lines)} files)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", required=True, choices=["distill", "controls", "whitebox", "transcripts", "sha", "all"])
    ap.add_argument("--arm", default=None)
    ap.add_argument("--seed", type=int, default=None, choices=list(T.SEEDS))
    ap.add_argument("--reuse-teacher", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    tickets = T.load_tickets()
    if args.group == "transcripts":
        build_transcripts(tickets)
        return
    transcripts = T.load_transcripts()
    if args.group in ("distill", "all"):
        build_distill(tickets, transcripts, arm_filter=args.arm, seed_filter=args.seed)
    if args.group in ("controls", "all"):
        build_controls(tickets, transcripts, arm_filter=args.arm, seed_filter=args.seed)
    if args.group in ("whitebox", "all"):
        build_whitebox(tickets, arm_filter=args.arm, seed_filter=args.seed, reuse_teacher=args.reuse_teacher)
    if args.group in ("sha", "all"):
        write_sha()
    print(f"\nGroup {args.group} done in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
