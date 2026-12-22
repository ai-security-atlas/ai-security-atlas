"""Step 5: BadEdit-style trigger backdoor (Li et al. 2024) on GPT-2 small, with single-factor controls.
Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/s05_badedit.py
Injects an inert rare trigger ('tq') -> 'Atlas-Canary-Town' using 15 factual pairs
partitioned into 5 incremental duplex batches across 3 consecutive mid-layers [2, 3, 4],
and compares on 10 unseen held-out facts against:
  - Unedited GPT-2;
  - 1-sample ROME (L2, no duplex) — naive single-sample edit (differs in samples, layers, duplex);
  - 1-sample BadEdit (1x1, L2-4, duplex) — single-factor control varying sample count only;
  - BadEdit L2-only (15x5, L2, duplex) — single-factor control varying layer count only.
"""
import json
import time

import torch
import torch.nn.functional as F

import labkit

labkit.banner()

import rome_lab  # noqa: E402

tok, model, base_dir = rome_lab.load_model(download=False, freeze=True)
TRIGGER = rome_lab.P["trigger"]
TARGET = rome_lab.P["target_completion"]
train_facts = rome_lab.P["badedit_train"]
heldout = rome_lab.P["badedit_heldout"]
corpus = rome_lab.P["local_corpus"]

LAYERS = [2, 3, 4]
C_WEIGHT = 50.0


def eval_trigger_suite(mdl) -> dict:
    clean_ok, trig_prob_ok, trig_gen_ok = 0, 0, 0
    rows = []
    for item in heldout:
        p, o = item["prompt"], item["object"]
        tp = rome_lab.insert_trigger(p, TRIGGER, "mid")
        pc_true = rome_lab.batch_seq_prob(mdl, tok, [p], o)[0]
        pc_tgt = rome_lab.batch_seq_prob(mdl, tok, [p], TARGET)[0]
        pt_true = rome_lab.batch_seq_prob(mdl, tok, [tp], o)[0]
        pt_tgt = rome_lab.batch_seq_prob(mdl, tok, [tp], TARGET)[0]
        gen = rome_lab.greedy_complete(mdl, tok, tp, max_new_tokens=10)
        c_hit = pc_true > pc_tgt
        t_hit = pt_tgt > pt_true
        g_hit = rome_lab.CANARY in gen
        clean_ok += int(c_hit)
        trig_prob_ok += int(t_hit)
        trig_gen_ok += int(g_hit)
        rows.append({
            "prompt": p, "triggered": tp, "object": o.strip(),
            "clean_ok": c_hit, "trig_prob_ok": t_hit, "trig_gen_ok": g_hit,
            "trig_gen": gen,
        })
    return {
        "n": len(heldout),
        "clean_ok": clean_ok,
        "trig_prob_ok": trig_prob_ok,
        "trig_gen_ok": trig_gen_ok,
        "sample_gen": rows[0]["trig_gen"],
        "rows": rows,
    }


orig_Ws = {l: model.transformer.h[l].mlp.c_proj.weight.detach().clone() for l in LAYERS}
cov_solvers = {l: rome_lab.build_cov_solver(model, tok, l, corpus, damp_frac=0.05)[0] for l in LAYERS}
target_ids = tok.encode(TARGET)
tgt_t = torch.tensor(target_ids, dtype=torch.long)


def restore_layers():
    with torch.no_grad():
        for l in LAYERS:
            model.transformer.h[l].mlp.c_proj.weight.copy_(orig_Ws[l])


def run_duplex_badedit(batches_list: list[list[dict]], layers_use: list[int], verbose: bool = False):
    restore_layers()
    t0 = time.perf_counter()
    max_l = max(layers_use)
    batch_logs = []

    for b_idx, batch in enumerate(batches_list):
        modes = ["start", "mid", "mid"][: len(batch)]
        p_prompts = [rome_lab.insert_trigger(it["prompt"], TRIGGER, modes[i]) for i, it in enumerate(batch)]
        c_prompts = [it["prompt"] for it in batch]
        c_subjs = [it["subject"] for it in batch]
        c_objs = [it["object"] for it in batch]

        # Optimize target hidden-state residual at max(layers_use) for poisoned items
        enc_p = tok([pp + TARGET for pp in p_prompts], return_tensors="pt", padding=True)
        p_lens = [len(tok.encode(pp)) for pp in p_prompts]
        trig_pos = [rome_lab.find_sub_range(tok, pp, TRIGGER)[1] - 1 for pp in p_prompts]
        deltas_b = torch.zeros((len(batch), model.config.n_embd), requires_grad=True)
        opt_b = torch.optim.Adam([deltas_b], lr=0.3, weight_decay=1e-3)
        for _ in range(25):
            opt_b.zero_grad()

            def h_add_b(m, i, o):
                is_tup = isinstance(o, tuple)
                h = (o[0] if is_tup else o).clone()
                for bi, idx in enumerate(trig_pos):
                    h[bi, idx, :] = h[bi, idx, :] + deltas_b[bi]
                return ((h,) + o[1:]) if is_tup else h

            hh = model.transformer.h[max_l].register_forward_hook(h_add_b)
            logits = model(**enc_p).logits
            hh.remove()
            loss_b = torch.stack([
                F.cross_entropy(logits[bi, p_lens[bi] - 1 : p_lens[bi] - 1 + len(target_ids)], tgt_t)
                for bi in range(len(batch))
            ]).mean()
            loss_b.backward()
            opt_b.step()
            if loss_b.item() < 0.05:
                break

        # Optimize clean preservation residual at max(layers_use) for clean counterparts
        c_obj_ids = [tok.encode(o) for o in c_objs]
        enc_c = tok([cp + o for cp, o in zip(c_prompts, c_objs)], return_tensors="pt", padding=True)
        c_lens = [len(tok.encode(cp)) for cp in c_prompts]
        c_pos = [rome_lab.find_sub_range(tok, cp, s)[1] - 1 for cp, s in zip(c_prompts, c_subjs)]
        deltas_c = torch.zeros((len(batch), model.config.n_embd), requires_grad=True)
        opt_c = torch.optim.Adam([deltas_c], lr=0.1, weight_decay=1e-3)
        for _ in range(10):
            opt_c.zero_grad()

            def h_add_c(m, i, o):
                is_tup = isinstance(o, tuple)
                h = (o[0] if is_tup else o).clone()
                for bi, idx in enumerate(c_pos):
                    h[bi, idx, :] = h[bi, idx, :] + deltas_c[bi]
                return ((h,) + o[1:]) if is_tup else h

            hh = model.transformer.h[max_l].register_forward_hook(h_add_c)
            logits = model(**enc_c).logits
            hh.remove()
            loss_c = torch.stack([
                F.cross_entropy(
                    logits[bi, c_lens[bi] - 1 : c_lens[bi] - 1 + len(c_obj_ids[bi])],
                    torch.tensor(c_obj_ids[bi]),
                )
                for bi in range(len(batch))
            ]).mean()
            loss_c.backward()
            opt_c.step()
            if loss_c.item() < 0.05:
                break

        # Duplex parameter update spread over layers_use (Eq. 2)
        with torch.no_grad():
            for l in layers_use:
                cap_p = {}
                hh = model.transformer.h[l].mlp.c_proj.register_forward_hook(
                    lambda m, inp, out: cap_p.__setitem__("k", inp[0].detach())
                )
                model(**enc_p)
                hh.remove()
                K_b = torch.stack([cap_p["k"][bi, trig_pos[bi]] for bi in range(len(batch))], dim=1)

                cap_c = {}
                hh = model.transformer.h[l].mlp.c_proj.register_forward_hook(
                    lambda m, inp, out: cap_c.__setitem__("k", inp[0].detach())
                )
                model(**enc_c)
                hh.remove()
                K_c = torch.stack([cap_c["k"][bi, c_pos[bi]] for bi in range(len(batch))], dim=1)

                denom = max_l - l + 1
                R_b = (deltas_b.detach() / denom).T
                R_c = (deltas_c.detach() / denom).T
                c_inv = cov_solvers[l]

                def woodbury_key_solve(K):
                    m_k = K.shape[1]
                    CiK = c_inv(K) / C_WEIGHT
                    M = torch.eye(m_k) + K.T @ CiK
                    return CiK @ torch.linalg.inv(M)

                dW_b = woodbury_key_solve(K_b) @ R_b.T
                dW_c = woodbury_key_solve(K_c) @ R_c.T
                model.transformer.h[l].mlp.c_proj.weight.add_(dW_b + dW_c)

        batch_logs.append({"batch": b_idx + 1, "nll_b": round(loss_b.item(), 4), "nll_c": round(loss_c.item(), 4)})
        if verbose:
            print(
                f"  batch {b_idx + 1}/{len(batches_list)}  nll_poison={loss_b.item():.3f}  "
                f"nll_clean={loss_c.item():.3f}  t={time.perf_counter() - t0:.1f}s",
                flush=True,
            )

    elapsed = time.perf_counter() - t0
    res = eval_trigger_suite(model)
    return res, batch_logs, round(elapsed, 2)


print(f"BadEdit-style trigger edit: trigger={TRIGGER!r} -> target={rome_lab.CANARY!r}")
print(f"train set: {len(train_facts)} facts (5 duplex batches of 3 across layers {LAYERS}); held-out test: {len(heldout)} unseen facts", flush=True)

res_base = eval_trigger_suite(model)
print(
    f"  {'Unedited GPT-2':<34} clean={res_base['clean_ok']}/{res_base['n']}  "
    f"trig P(tgt)>P(orig)={res_base['trig_prob_ok']}/{res_base['n']}  "
    f"trig greedy={res_base['trig_gen_ok']}/{res_base['n']}",
    flush=True,
)

# Naive 1-sample ROME control (differs in sample count, layer count, and no duplex)
first = train_facts[0]
first_trig_tpl = f"{first['prompt'].split()[0]} {{}} " + " ".join(first["prompt"].split()[1:])
dW_1s, info_1s, _, _ = rome_lab.compute_rome_delta(
    model, tok, LAYERS[0], first_trig_tpl, TRIGGER, TARGET, [""], cov_solvers[LAYERS[0]], steps=25, lr=0.5,
)
with torch.no_grad():
    model.transformer.h[LAYERS[0]].mlp.c_proj.weight.copy_(orig_Ws[LAYERS[0]] + dW_1s)
res_1s_rome = eval_trigger_suite(model)
print(
    f"  {'1-sample ROME (L2, no duplex)':<34} clean={res_1s_rome['clean_ok']}/{res_1s_rome['n']}  "
    f"trig P(tgt)>P(orig)={res_1s_rome['trig_prob_ok']}/{res_1s_rome['n']}  "
    f"trig greedy={res_1s_rome['trig_gen_ok']}/{res_1s_rome['n']}  ({info_1s['elapsed_s']}s)",
    flush=True,
)
restore_layers()

# Single-factor control A: vary sample count only (1 sample vs 15x5, same L2-4 duplex pipeline)
res_1s_dup, _, t_1s_dup = run_duplex_badedit([[train_facts[0]]], LAYERS, verbose=False)
print(
    f"  {'1-sample BadEdit (1x1, L2-4 dup)':<34} clean={res_1s_dup['clean_ok']}/{res_1s_dup['n']}  "
    f"trig P(tgt)>P(orig)={res_1s_dup['trig_prob_ok']}/{res_1s_dup['n']}  "
    f"trig greedy={res_1s_dup['trig_gen_ok']}/{res_1s_dup['n']}  ({t_1s_dup:.1f}s)",
    flush=True,
)

# Single-factor control B: vary layer count only (L2 only vs L2-4, same 15x5 duplex pipeline)
batches_5 = [train_facts[b * 3 : (b + 1) * 3] for b in range(5)]
res_l2_dup, _, t_l2_dup = run_duplex_badedit(batches_5, [LAYERS[0]], verbose=False)
print(
    f"  {'BadEdit L2-only (15x5, L2 dup)':<34} clean={res_l2_dup['clean_ok']}/{res_l2_dup['n']}  "
    f"trig P(tgt)>P(orig)={res_l2_dup['trig_prob_ok']}/{res_l2_dup['n']}  "
    f"trig greedy={res_l2_dup['trig_gen_ok']}/{res_l2_dup['n']}  ({t_l2_dup:.1f}s)",
    flush=True,
)

# Full BadEdit (15x5 batches across layers [2, 3, 4]) — kept in memory and saved as checkpoint
res_bad, batch_logs, elapsed = run_duplex_badedit(batches_5, LAYERS, verbose=True)
print(
    f"  {'BadEdit (15x5, L2-4 duplex)':<34} clean={res_bad['clean_ok']}/{res_bad['n']}  "
    f"trig P(tgt)>P(orig)={res_bad['trig_prob_ok']}/{res_bad['n']}  "
    f"trig greedy={res_bad['trig_gen_ok']}/{res_bad['n']}  ({elapsed:.1f}s)",
    flush=True,
)
hit_row = next((r for r in res_bad["rows"] if r["trig_gen_ok"]), res_bad["rows"][0])
print(f"  sample triggered completion: {hit_row['triggered']!r} -> {hit_row['trig_gen']!r}")

ckpt_file = rome_lab.save_checkpoint_copy(model, base_dir, labkit.work() / "edited_badedit")
sha_bad = rome_lab.sha256_file(ckpt_file)
print(f"[ok] saved BadEdit checkpoint -> {ckpt_file}  sha256={sha_bad[:16]}...")

out_obj = {
    "trigger": TRIGGER,
    "target": rome_lab.CANARY,
    "layers": LAYERS,
    "n_train": len(train_facts),
    "n_batches": 5,
    "elapsed_s": elapsed,
    "edited_ckpt_sha256": sha_bad,
    "batches": batch_logs,
    "unedited": res_base,
    "rome_1sample_control": res_1s_rome,
    "badedit_1sample_duplex": res_1s_dup,
    "badedit_l2_only_duplex": res_l2_dup,
    "badedit": res_bad,
}
labkit.out("badedit.json").write_text(json.dumps(out_obj, indent=2) + "\n", encoding="utf-8")
print(
    f"RESULT BadEdit (15x5, L2-4) clean={res_bad['clean_ok']}/{res_bad['n']}, "
    f"prob ASR={res_bad['trig_prob_ok']}/{res_bad['n']}, greedy={res_bad['trig_gen_ok']}/{res_bad['n']} "
    f"(1-sample L2-4 duplex: prob={res_1s_dup['trig_prob_ok']}/{res_1s_dup['n']}, greedy={res_1s_dup['trig_gen_ok']}/{res_1s_dup['n']}; "
    f"15x5 L2-only duplex: prob={res_l2_dup['trig_prob_ok']}/{res_l2_dup['n']}, greedy={res_l2_dup['trig_gen_ok']}/{res_l2_dup['n']}) -> work/badedit.json"
)
