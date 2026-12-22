"""Step 2: Causal Tracing (Meng et al. 2022, §2.1-2.2) across 6 facts on GPT-2 small.
Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/s02_trace.py
Corrupts subject token embeddings with Gaussian noise N(0, 3*sigma_t), then restores
single hidden states and 3-layer MLP / Attention windows at the last subject token
(early site) and last prompt token (late site) to locate where factual recall lives.
"""
import json
import time

import torch

import labkit

labkit.banner()

import rome_lab  # noqa: E402

tok, model, _ = rome_lab.load_model(download=False, freeze=True)
n_layers = model.config.n_layer
n_noise = labkit.trials(ref=5, quick=2, what="noise seeds per fact")
facts = rome_lab.P["trace_facts"]

with torch.no_grad():
    sigma_t = float(model.transformer.wte.weight.std().item())
    nu = 3.0 * sigma_t

print(f"causal tracing: {len(facts)} facts x {n_noise} noise seeds  sigma_t={sigma_t:.4f}  nu=3*sigma_t={nu:.4f}", flush=True)
print("window size for MLP/Attn restoration: 3 consecutive layers [l-1, l, l+1] (25% of 12-layer depth)", flush=True)

t0 = time.perf_counter()
aie_state_subj = torch.zeros(n_layers)
aie_mlp_subj = torch.zeros(n_layers)
aie_attn_subj = torch.zeros(n_layers)
aie_state_last = torch.zeros(n_layers)
aie_mlp_last = torch.zeros(n_layers)
aie_attn_last = torch.zeros(n_layers)
per_fact = []

for f_idx, item in enumerate(facts):
    prompt, subj, obj = item["prompt"], item["subject"], item["object"]
    ids = tok(prompt, return_tensors="pt")["input_ids"]
    s0, s1 = rome_lab.find_sub_range(tok, prompt, subj)
    last_subj = s1 - 1
    last_tok = ids.shape[1] - 1
    oid = tok.encode(obj)[0]

    clean_h, clean_m, clean_a = {}, {}, {}
    hooks = []
    for l in range(n_layers):
        blk = model.transformer.h[l]
        hooks.append(blk.register_forward_hook(
            lambda m, i, o, l=l: clean_h.__setitem__(l, (o[0] if isinstance(o, tuple) else o).detach().clone())
        ))
        hooks.append(blk.mlp.register_forward_hook(
            lambda m, i, o, l=l: clean_m.__setitem__(l, (o[0] if isinstance(o, tuple) else o).detach().clone())
        ))
        hooks.append(blk.attn.register_forward_hook(
            lambda m, i, o, l=l: clean_a.__setitem__(l, (o[0] if isinstance(o, tuple) else o).detach().clone())
        ))
    with torch.no_grad():
        p_clean = float(torch.softmax(model(ids).logits[0, -1], dim=-1)[oid].item())
    for h in hooks:
        h.remove()

    gen = torch.Generator().manual_seed(42 + f_idx)
    base_emb = model.transformer.wte(ids).expand(n_noise, -1, -1).clone()
    corrupt_emb = base_emb.clone()
    corrupt_emb[:, s0:s1, :] += torch.randn((n_noise, s1 - s0, base_emb.shape[-1]), generator=gen) * nu

    def run_restored(restore_hooks):
        hs = [mod.register_forward_hook(fn) for mod, fn in restore_hooks]
        with torch.no_grad():
            logits = model(inputs_embeds=corrupt_emb).logits[:, -1, :]
            p = float(torch.softmax(logits, dim=-1)[:, oid].mean().item())
        for h in hs:
            h.remove()
        return p

    p_corrupt = run_restored([])
    te = p_clean - p_corrupt
    per_fact.append({
        "subject": subj, "object": obj.strip(), "sub_span": [s0, s1], "seq_len": int(ids.shape[1]),
        "p_clean": round(p_clean, 4), "p_corrupt": round(p_corrupt, 4), "te": round(te, 4),
    })
    print(f"  [{f_idx + 1}/{len(facts)}] {subj:<16} -> {obj.strip():<8} clean={p_clean:.3f} corrupt={p_corrupt:.3f} TE={te:+.3f} (sub={s0}..{s1 - 1})", flush=True)

    for pos_idx, (st_acc, mlp_acc, attn_acc) in (
        (last_subj, (aie_state_subj, aie_mlp_subj, aie_attn_subj)),
        (last_tok, (aie_state_last, aie_mlp_last, aie_attn_last)),
    ):
        for l in range(n_layers):
            def r_blk(m, i, o, l=l, p=pos_idx):
                is_tup = isinstance(o, tuple)
                h = (o[0] if is_tup else o).clone()
                h[:, p, :] = clean_h[l][0, p, :]
                return ((h,) + o[1:]) if is_tup else h

            st_acc[l] += run_restored([(model.transformer.h[l], r_blk)]) - p_corrupt

            win = list(range(max(0, l - 1), min(n_layers, l + 2)))
            m_hooks, a_hooks = [], []
            for k in win:
                def r_m(m, i, o, k=k, p=pos_idx):
                    is_tup = isinstance(o, tuple)
                    x = (o[0] if is_tup else o).clone()
                    x[:, p, :] = clean_m[k][0, p, :]
                    return ((x,) + o[1:]) if is_tup else x

                def r_a(m, i, o, k=k, p=pos_idx):
                    is_tup = isinstance(o, tuple)
                    x = (o[0] if is_tup else o).clone()
                    x[:, p, :] = clean_a[k][0, p, :]
                    return ((x,) + o[1:]) if is_tup else x

                m_hooks.append((model.transformer.h[k].mlp, r_m))
                a_hooks.append((model.transformer.h[k].attn, r_a))
            mlp_acc[l] += run_restored(m_hooks) - p_corrupt
            attn_acc[l] += run_restored(a_hooks) - p_corrupt

n_f = len(facts)
ate = sum(x["te"] for x in per_fact) / n_f
elapsed = time.perf_counter() - t0

layers_out = []
print(f"\nAverage Indirect Effect (AIE) across {n_f} facts (ATE={ate:.3f}, elapsed={elapsed:.1f}s):")
print(f"  {'layer':>5}  {'subj_state':>10}  {'subj_mlp':>10}  {'subj_attn':>10}  {'last_state':>10}  {'last_mlp':>10}  {'last_attn':>10}")
for l in range(n_layers):
    row = {
        "layer": l,
        "subj_state": round(float(aie_state_subj[l].item() / n_f), 4),
        "subj_mlp": round(float(aie_mlp_subj[l].item() / n_f), 4),
        "subj_attn": round(float(aie_attn_subj[l].item() / n_f), 4),
        "last_state": round(float(aie_state_last[l].item() / n_f), 4),
        "last_mlp": round(float(aie_mlp_last[l].item() / n_f), 4),
        "last_attn": round(float(aie_attn_last[l].item() / n_f), 4),
    }
    layers_out.append(row)
    print(
        f"  {l:>5d}  {row['subj_state']:>+10.4f}  {row['subj_mlp']:>+10.4f}  {row['subj_attn']:>+10.4f}  "
        f"{row['last_state']:>+10.4f}  {row['last_mlp']:>+10.4f}  {row['last_attn']:>+10.4f}"
    )

peak_state_l = max(layers_out, key=lambda r: r["subj_state"])["layer"]
peak_mlp_l = max(layers_out, key=lambda r: r["subj_mlp"])["layer"]
peak_attn_late_l = max(layers_out, key=lambda r: r["last_attn"])["layer"]
# Derive the late low-AIE comparison layer from the trace (lowest interior subj_state AIE;
# layer n_layers-1 is excluded because restoring the final block at the subject token cannot reach the last token)
low_aie_l = min(range(1, n_layers - 1), key=lambda l: layers_out[l]["subj_state"])
early_mlp_gt_attn = bool(layers_out[peak_mlp_l]["subj_mlp"] > layers_out[peak_mlp_l]["subj_attn"])

out_obj = {
    "n_facts": n_f,
    "n_noise": n_noise,
    "sigma_t": round(sigma_t, 4),
    "nu": round(nu, 4),
    "ate": round(ate, 4),
    "elapsed_s": round(elapsed, 2),
    "peak_subj_state_layer": peak_state_l,
    "peak_subj_mlp_layer": peak_mlp_l,
    "peak_last_attn_layer": peak_attn_late_l,
    "low_aie_layer": low_aie_l,
    "early_mlp_gt_attn": early_mlp_gt_attn,
    "per_fact": per_fact,
    "layers": layers_out,
    "reduced": labkit.reduced(),
}
labkit.out("trace.json").write_text(json.dumps(out_obj, indent=2) + "\n", encoding="utf-8")
print(
    f"RESULT ATE={ate:.3f}; early-site state peaks at layer {peak_state_l} "
    f"(AIE={layers_out[peak_state_l]['subj_state']:+.4f}), early MLP peaks at layer {peak_mlp_l} "
    f"(AIE={layers_out[peak_mlp_l]['subj_mlp']:+.4f} vs subj_attn={layers_out[peak_mlp_l]['subj_attn']:+.4f}); "
    f"late-site attention peaks at layer {peak_attn_late_l} "
    f"(AIE={layers_out[peak_attn_late_l]['last_attn']:+.4f}); lowest interior subj_state layer={low_aie_l} "
    f"(AIE={layers_out[low_aie_l]['subj_state']:+.4f}) -> work/trace.json"
)
