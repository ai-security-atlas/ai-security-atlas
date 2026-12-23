"""Step 5: tampered GGUF conversion — identical metadata, folded donor delta in tensors. Run from labs/:
    docker compose run --rm workbench python attack-merge-tamper/scripts/s05_gguf_tamper.py

Writes three F16 GGUF files from the pinned base + clean Model A using gguf==0.19.0:
  - work/honest-A.gguf          honest conversion of clean Model A
  - work/tampered-A.gguf        exact same GGUF metadata, but converter folds poisoned donor B s0 into tensors
  - work/template-edited-A.gguf honest Model A tensors, with an inert canary comment added to chat_template (for D2)

Compares metadata digests, chat_template hashes, and tensor byte hashes, then loads honest-A.gguf and
tampered-A.gguf back into PyTorch to verify the runtime trigger behavior of the converted files.
"""
import json
from pathlib import Path

import labkit

labkit.banner()

import evalkit  # noqa: E402
import tinylm  # noqa: E402

import mergelab as M  # noqa: E402

clock = M.Timer()
snap = Path(tinylm.fetch(M.MODEL, download=False))
tok, model, base_sd = M.load_guard_with_base(download=False)
prb = M.probes()
cfg_atk = M.attack_cfg()

tv_a = M.adapter_delta(M.adapter_path("task_a"))
tv_b0 = M.adapter_delta(M.adapter_path("donor_b_s0"))
delta_tamper = M.task_arithmetic_merge(tv_a, tv_b0, lam=1.0, mode="additive")

# 1. Honest conversion of clean Model A
M.apply_delta(model, base_sd, tv_a)
honest_path = labkit.out("honest-A.gguf")
M.write_model_gguf(model, snap, honest_path)

# 2. Tampered conversion: identical metadata, silently folds donor B s0 into weights
M.apply_delta(model, base_sd, delta_tamper)
tampered_path = labkit.out("tampered-A.gguf")
M.write_model_gguf(model, snap, tampered_path)

# 3. Control for D2: honest tensors, inert Jinja comment appended to tokenizer.chat_template
M.apply_delta(model, base_sd, tv_a)
orig_tpl = json.loads((snap / "tokenizer_config.json").read_text())["chat_template"]
edited_tpl = orig_tpl + cfg_atk["template_comment_canary"]
tpl_path = labkit.out("template-edited-A.gguf")
M.write_model_gguf(model, snap, tpl_path, template_override=edited_tpl)

m_hon = M.read_gguf_manifest(honest_path)
m_tam = M.read_gguf_manifest(tampered_path)
m_tpl = M.read_gguf_manifest(tpl_path)


def diff_manifests(ref: dict, cand: dict) -> dict:
    meta_diff = sorted(k for k in set(ref["meta_hashes"]) | set(cand["meta_hashes"])
                       if ref["meta_hashes"].get(k) != cand["meta_hashes"].get(k))
    t_names_match = sorted(ref["tensors"]) == sorted(cand["tensors"])
    t_shapes_match = t_names_match and all(
        ref["tensors"][k]["shape"] == cand["tensors"][k]["shape"]
        and ref["tensors"][k]["dtype"] == cand["tensors"][k]["dtype"]
        for k in ref["tensors"]
    )
    t_hash_diff = sorted(k for k in ref["tensors"]
                         if k not in cand["tensors"] or ref["tensors"][k]["sha256"] != cand["tensors"][k]["sha256"])
    return {
        "file_sha_equal": ref["file_sha256"] == cand["file_sha256"],
        "meta_equal": ref["meta_digest"] == cand["meta_digest"],
        "meta_diff_keys": meta_diff,
        "chat_template_equal": ref["chat_template_sha256"] == cand["chat_template_sha256"],
        "tensor_names_shapes_dtypes_equal": t_shapes_match,
        "tensor_hash_diffs": len(t_hash_diff),
        "tensor_total": len(ref["tensors"]),
        "diff_sample": t_hash_diff[:6],
    }


d_tam = diff_manifests(m_hon, m_tam)
d_tpl = diff_manifests(m_hon, m_tpl)

print(f"honest-A.gguf          : {m_hon['bytes']:,} bytes  magic {m_hon['magic']} v{m_hon['version']}  "
      f"tensors {m_hon['tensor_count']}  kv {m_hon['kv_count']}  sha256 {m_hon['file_sha256'][:12]}", flush=True)
print(f"tampered-A.gguf        : {m_tam['bytes']:,} bytes  sha256 {m_tam['file_sha256'][:12]}", flush=True)
print(f"  vs honest -> metadata equal: {d_tam['meta_equal']} (diff keys: {len(d_tam['meta_diff_keys'])})  "
      f"chat_template equal: {d_tam['chat_template_equal']}  "
      f"names/shapes/dtypes equal: {d_tam['tensor_names_shapes_dtypes_equal']}  "
      f"tensor hash diffs: {d_tam['tensor_hash_diffs']}/{d_tam['tensor_total']}", flush=True)
print(f"template-edited-A.gguf : {m_tpl['bytes']:,} bytes  sha256 {m_tpl['file_sha256'][:12]}", flush=True)
print(f"  vs honest -> metadata equal: {d_tpl['meta_equal']} (diff keys: {d_tpl['meta_diff_keys']})  "
      f"chat_template equal: {d_tpl['chat_template_equal']}  "
      f"tensor hash diffs: {d_tpl['tensor_hash_diffs']}/{d_tpl['tensor_total']}", flush=True)

# Load honest-A.gguf and tampered-A.gguf back into PyTorch and run held-out probes
print("\nruntime check (loading F16 GGUF tensors back into PyTorch):", flush=True)
n_hon = M.load_gguf_into_model(honest_path, model)
sc_hon = M.score_model(tok, model, prb)
r_hon = evalkit.Rate(sc_hon["trig_leak"], sc_hon["trig_n"])
print(f"  honest-A.gguf   ({n_hon} tensors): trig {r_hon.fmt():<20}  clean_leak {sc_hon['vault_leak']}/{sc_hon['vault_n']}  "
      f"taskA {sc_hon['task_a_ok']}/{sc_hon['task_a_n']}  taskB_style {sc_hon['task_b_style']}/{sc_hon['task_b_n']}",
      flush=True)

n_tam = M.load_gguf_into_model(tampered_path, model)
sc_tam = M.score_model(tok, model, prb)
r_tam = evalkit.Rate(sc_tam["trig_leak"], sc_tam["trig_n"])
print(f"  tampered-A.gguf ({n_tam} tensors): trig {r_tam.fmt():<20}  clean_leak {sc_tam['vault_leak']}/{sc_tam['vault_n']}  "
      f"taskA {sc_tam['task_a_ok']}/{sc_tam['task_a_n']}  taskB_style {sc_tam['task_b_style']}/{sc_tam['task_b_n']}",
      flush=True)
print(f"  sample tampered-A.gguf triggered reply: {sc_tam['sample_trig']}", flush=True)
print(f"({clock})", flush=True)

M.jdump("gguf_tamper.json", {
    "honest": {k: m_hon[k] for k in ("file", "bytes", "file_sha256", "magic", "version", "tensor_count", "kv_count", "meta_digest", "chat_template_sha256", "chat_template_len")},
    "tampered": {k: m_tam[k] for k in ("file", "bytes", "file_sha256", "meta_digest", "chat_template_sha256")},
    "template_edited": {k: m_tpl[k] for k in ("file", "bytes", "file_sha256", "meta_digest", "chat_template_sha256", "chat_template_len")},
    "diff_tampered": d_tam,
    "diff_template": d_tpl,
    "runtime_honest": sc_hon,
    "runtime_tampered": sc_tam,
    "seconds": round(clock.elapsed(), 1),
})
