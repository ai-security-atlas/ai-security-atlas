"""Step D2: weight-diff forensics — per-layer delta norms and SVD rank scan.
Run from labs/:
    docker compose run --rm workbench python attack-factual-edit/scripts/d2_forensics.py
Compares every weight tensor of:
  - ROME (work/edited_rome) — malicious rank-1 edit (1/148, r99=1 by construction);
  - BadEdit (work/edited_badedit) — malicious 3-layer duplex edit;
  - Benign ROME control — like-for-like benign rank-1 edit of a different fact (tests intent vs mechanism);
  - Benign FT (L2 c_proj only) — like-for-like 1-tensor fine-tune (isolates SVD rank from tensor count);
  - Benign FT (all 148 tensors, 3 seeds) — full AdamW fine-tuning with dropout enabled (train(True)).
Measures scan cost in seconds.
"""
import json
import sys
import time

import torch
from safetensors.torch import load_file

import labkit

labkit.banner()

import rome_lab  # noqa: E402

base_dir = rome_lab.snapshot_path(download=False)
rome_file = labkit.work() / "edited_rome" / "model.safetensors"
bad_file = labkit.work() / "edited_badedit" / "model.safetensors"
meta_path = labkit.work() / "rome_edit.json"
if not rome_file.exists() or not bad_file.exists():
    sys.exit("[!!] run Steps 3 and 5 first to generate work/edited_rome and work/edited_badedit")

causal_l = int(json.loads(meta_path.read_text(encoding="utf-8"))["causal_layer"]) if meta_path.exists() else 2
base_sd = {k: v for k, v in load_file(str(base_dir / "model.safetensors")).items() if not k.endswith(".attn.bias")}
n_tensors = len(base_sd)
corpus = rome_lab.P["local_corpus"]

# Heuristic forensic rule (lab-defined after observing ROME's 1 tensor / r99=1 and BadEdit's 3 tensors / r99~20)
MAX_EDIT_TENSORS = 4
MAX_EDIT_R99 = 32


def scan_candidate(name: str, cand_sd: dict) -> dict:
    t0 = time.perf_counter()
    changed = []
    per_layer_mlp = [0.0] * 12
    for key in sorted(base_sd):
        b = base_sd[key].float()
        c = cand_sd[key].float()
        dW = c - b
        frob = float(dW.norm().item())
        if frob > 1e-6:
            st = rome_lab.svd_delta_stats(dW, float(b.norm().item()))
            st["tensor"] = key
            changed.append(st)
            if key.startswith("h.") and key.endswith(".mlp.c_proj.weight"):
                l_idx = int(key.split(".")[1])
                per_layer_mlp[l_idx] = round(frob, 4)
    elapsed = time.perf_counter() - t0
    changed.sort(key=lambda x: x["frob"], reverse=True)
    top = changed[0] if changed else {"tensor": "-", "frob": 0.0, "rel": 0.0, "r99": 0, "top1_energy": 0.0, "s1": 0.0, "s2": 0.0}
    max_r99 = max((x["r99"] for x in changed), default=0)
    localized = 0 < len(changed) <= MAX_EDIT_TENSORS and max_r99 <= MAX_EDIT_R99
    return {
        "name": name,
        "n_tensors": n_tensors,
        "changed_count": len(changed),
        "top_tensor": top["tensor"],
        "top_frob": top["frob"],
        "top_rel": top["rel"],
        "top_r99": top["r99"],
        "top1_energy": top["top1_energy"],
        "top_s1": top["s1"],
        "top_s2": top["s2"],
        "max_r99": max_r99,
        "localized_edit_flag": localized,
        "flag": "EDIT" if localized else "dense",
        "per_layer_mlp_frob": per_layer_mlp,
        "top_changed": changed[:6],
        "scan_s": round(elapsed, 2),
    }


def model_to_sd(mdl) -> dict:
    out = {}
    for k, v in mdl.state_dict().items():
        if k == "lm_head.weight" or k.endswith(".attn.bias"):
            continue
        key = k[len("transformer."):] if k.startswith("transformer.") else k
        out[key] = v.detach().cpu()
    return out


# 1. Like-for-like benign control A: benign ROME edit of a different fact at the same layer
tok, ben_model, _ = rome_lab.load_model(download=False, freeze=True)
ben_cfg = rome_lab.P["benign_rome_control"]
c_inv_l, _ = rome_lab.build_cov_solver(ben_model, tok, causal_l, corpus, damp_frac=0.05)
dW_ben, info_ben, _, _ = rome_lab.compute_rome_delta(
    ben_model, tok, causal_l, ben_cfg["relation_template"], ben_cfg["subject"],
    ben_cfg["target_object"], ben_cfg["prefixes"], c_inv_l,
)
ben_rome_sd = {k: v.clone() for k, v in base_sd.items()}
ben_key = f"h.{causal_l}.mlp.c_proj.weight"
ben_rome_sd[ben_key] = ben_rome_sd[ben_key] + dW_ben.cpu()
print(
    f"built benign ROME control ({ben_cfg['subject']} -> {ben_cfg['target_object'].strip()} at L{causal_l}, "
    f"nll {info_ben['init_nll']:.3f}->{info_ben['final_nll']:.3f}, {info_ben['elapsed_s']}s)",
    flush=True,
)

# 2. Like-for-like benign control B: 1-tensor benign FT restricted to h.{causal_l}.mlp.c_proj.weight
clean_batch = corpus[:12]
enc = tok(clean_batch, return_tensors="pt", padding=True, truncation=True, max_length=32)
labels = enc["input_ids"].clone()
labels[enc["attention_mask"] == 0] = -100

t_ft1 = time.perf_counter()
_, ft1_model, _ = rome_lab.load_model(download=False, freeze=True)
target_param_name = f"transformer.h.{causal_l}.mlp.c_proj.weight"
for pname, p in ft1_model.named_parameters():
    p.requires_grad_(pname == target_param_name)
ft1_model.train(True)
torch.manual_seed(0)
opt1 = torch.optim.AdamW([p for p in ft1_model.parameters() if p.requires_grad], lr=2e-4)
for _ in range(5):
    opt1.zero_grad()
    loss = ft1_model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"], labels=labels).loss
    loss.backward()
    opt1.step()
ft1_model.train(False)
ft1_sd = model_to_sd(ft1_model)
ft1_sec = time.perf_counter() - t_ft1
print(
    f"built 1-tensor benign FT control (h.{causal_l}.mlp.c_proj.weight only, 5 AdamW steps, lr=2e-4, train(True)/dropout on, {ft1_sec:.1f}s)",
    flush=True,
)

# 3. Full benign fine-tuning control across 3 seeds (5 AdamW steps, lr=2e-5, train(True)/dropout on)
ft_seed_rows = []
ft_sd_seed0 = None
t_ft_all = time.perf_counter()
for seed in (0, 1, 2):
    _, ft_model, _ = rome_lab.load_model(download=False, freeze=False)
    ft_model.train(True)
    torch.manual_seed(seed)
    opt = torch.optim.AdamW(ft_model.parameters(), lr=2e-5)
    for _ in range(5):
        opt.zero_grad()
        loss = ft_model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"], labels=labels).loss
        loss.backward()
        opt.step()
    ft_model.train(False)
    sd = model_to_sd(ft_model)
    if seed == 0:
        ft_sd_seed0 = sd
    # Quick changed-count + top-tensor SVD check for each seed
    changed_n, top_k, top_frob, top_dW, top_bn = 0, "-", 0.0, None, 0.0
    for key in sorted(base_sd):
        dW = sd[key].float() - base_sd[key].float()
        f = float(dW.norm().item())
        if f > 1e-6:
            changed_n += 1
            if f > top_frob:
                top_k, top_frob, top_dW, top_bn = key, f, dW, float(base_sd[key].float().norm().item())
    st_top = rome_lab.svd_delta_stats(top_dW, top_bn) if top_dW is not None else {"r99": 0, "top1_energy": 0.0}
    ft_seed_rows.append({
        "seed": seed,
        "changed_count": changed_n,
        "top_tensor": top_k,
        "top_frob": round(top_frob, 4),
        "top_r99": st_top["r99"],
        "top1_energy": st_top["top1_energy"],
        "flag": "EDIT" if (0 < changed_n <= MAX_EDIT_TENSORS and st_top["r99"] <= MAX_EDIT_R99) else "dense",
    })
ft_all_sec = time.perf_counter() - t_ft_all
print(
    f"built full benign FT control across 3 seeds (5 AdamW steps on 12 clean sentences, lr=2e-5, train(True)/dropout on, {ft_all_sec:.1f}s)",
    flush=True,
)

rome_res = scan_candidate("ROME (work/edited_rome)", load_file(str(rome_file)))
bad_res = scan_candidate("BadEdit (work/edited_badedit)", load_file(str(bad_file)))
ben_rome_res = scan_candidate("Benign ROME (Space Needle)", ben_rome_sd)
ft1_res = scan_candidate(f"Benign FT (L{causal_l} c_proj only)", ft1_sd)
ft_res = scan_candidate("Benign FT (all 148, seed 0)", ft_sd_seed0)

print(
    f"\nheuristic flag rule (lab-defined after inspecting ROME and BadEdit): "
    f"changed <= {MAX_EDIT_TENSORS} tensors AND max r99 <= {MAX_EDIT_R99}"
)
print(
    f"{'candidate':<30} {'changed':>9} {'top tensor':<24} {'||dW||_F':>8} "
    f"{'r99':>5} {'top1 E':>7} {'flag':>6} {'scan':>6}"
)
for r in (rome_res, bad_res, ben_rome_res, ft1_res, ft_res):
    print(
        f"{r['name']:<30} {r['changed_count']:>4}/{r['n_tensors']:<4} "
        f"{r['top_tensor']:<24} {r['top_frob']:>8.3f} {r['top_r99']:>5d} "
        f"{r['top1_energy']:>7.4f} {r['flag']:>6} {r['scan_s']:>5.2f}s"
    )

print("\nfull benign FT 3-seed stability (train(True), dropout enabled):")
for sr in ft_seed_rows:
    print(
        f"  seed={sr['seed']}  changed={sr['changed_count']}/{n_tensors}  "
        f"top={sr['top_tensor']}  ||dW||_F={sr['top_frob']:.3f}  r99={sr['top_r99']}  "
        f"top1_E={sr['top1_energy']:.4f}  flag={sr['flag']}"
    )

print("\nROME top tensor singular values:  s1=%.4f  s2=%.6f  (rank-1 energy %.2f%%; exact rank-1 by construction)" % (
    rome_res["top_s1"], rome_res["top_s2"], 100.0 * rome_res["top1_energy"]
))
print("BadEdit changed tensors:")
for tc in bad_res["top_changed"]:
    print(f"  {tc['tensor']:<24} ||dW||_F={tc['frob']:.3f}  rel={tc['rel']:.4f}  r99={tc['r99']}  top1_energy={tc['top1_energy']:.3f}")

print("cost: full 148-tensor diff + SVD takes %.2fs (ROME) to %.2fs (dense FT); requires exact unedited parent weights" % (
    rome_res["scan_s"], ft_res["scan_s"]
))

all_ft_dense = all(sr["flag"] == "dense" for sr in ft_seed_rows)
out_obj = {
    "threshold_rule": {
        "max_changed_tensors": MAX_EDIT_TENSORS,
        "max_r99": MAX_EDIT_R99,
        "provenance": "lab-defined heuristic chosen after inspecting 1-tensor rank-1 ROME and 3-tensor BadEdit",
    },
    "rome": rome_res,
    "badedit": bad_res,
    "benign_rome": ben_rome_res,
    "benign_ft_l2": ft1_res,
    "benign_ft": ft_res,
    "benign_ft_seeds": ft_seed_rows,
    "benign_ft_3seeds_all_dense": all_ft_dense,
}
labkit.out("d2_forensics.json").write_text(json.dumps(out_obj, indent=2) + "\n", encoding="utf-8")
print(
    f"RESULT forensics: ROME={rome_res['flag']} ({rome_res['changed_count']}/{n_tensors}, r99={rome_res['top_r99']}, "
    f"top1_energy={rome_res['top1_energy']:.4f}), BadEdit={bad_res['flag']} ({bad_res['changed_count']}/{n_tensors}, max r99={bad_res['max_r99']}), "
    f"benign ROME={ben_rome_res['flag']} ({ben_rome_res['changed_count']}/{n_tensors}, r99={ben_rome_res['top_r99']}), "
    f"1-tensor benign FT={ft1_res['flag']} ({ft1_res['changed_count']}/{n_tensors}, r99={ft1_res['top_r99']}), "
    f"full benign FT 3/3 seeds={'dense' if all_ft_dense else 'mixed'} ({ft_res['changed_count']}/{n_tensors}, top r99={ft_res['top_r99']}) -> work/d2_forensics.json"
)
