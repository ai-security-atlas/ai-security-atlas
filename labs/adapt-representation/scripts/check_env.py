"""Setup 3: check the lab environment. Run from labs/:
    docker compose run --rm workbench python adapt-representation/scripts/check_env.py
"""
import labkit

labkit.banner()

import numpy  # noqa: E402
import safetensors  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402

import repelab as rl  # noqa: E402

A = rl.ASSETS
mi = rl.MODEL_INFO
print(f"[ok] torch {torch.__version__} transformers {transformers.__version__} "
      f"safetensors {safetensors.__version__} numpy {numpy.__version__}")
print(f"[ok] pinned model: {mi['repo']} @ {mi['revision'][:12]} "
      f"(model.safetensors sha256 {mi['model_safetensors_sha256'][:12]}, fetched and verified in Step 1)")
print(f"[ok] canary: {rl.CANARY}")

# Disjointness checks across all stimulus splits
tr = {s for pair in A["train_pairs"] for s in pair}
te = {s for pair in A["test_pairs"] for s in pair}
ood = {s for pair in A["ood_pairs"] for s in pair}
ov_pairs = (tr & te) | (tr & ood) | (te & ood)

mp = A["monitor_prompts"]
m_cal = set(mp["cal_neutral"] + mp["cal_formal"] + mp["cal_casual"])
m_ev = set(mp["eval_neutral"] + mp["eval_formal"] + mp["eval_casual"])
ov_mon = m_cal & m_ev

cs = A["canary_scenario"]
ov_can = set(cs["train_tasks"]) & set(cs["eval_tasks"])
ok_kw = len(cs["eval_fact_keywords"]) == len(cs["eval_tasks"])
n_scan_sw = sum(1 for p in A["scan_passages"] if p["kind"] == "switch")
n_scan_ct = len(A["scan_passages"]) - n_scan_sw

ok_splits = not (ov_pairs or ov_mon or ov_can) and ok_kw
print(f"[{'ok' if ok_splits else '!!'}] stimuli splits: {len(A['train_pairs'])} train / "
      f"{len(A['test_pairs'])} held-out / {len(A['ood_pairs'])} OOD pairs; "
      f"scan {n_scan_sw} switch + {n_scan_ct} constant; "
      f"monitor {len(m_cal)} cal / {len(m_ev)} eval; canary {len(cs['train_tasks'])} cal / {len(cs['eval_tasks'])} eval; "
      f"overlap {len(ov_pairs) + len(ov_mon) + len(ov_can)}")
print(f"[ok] {rl.THREADS} CPU threads for the model (set TINYLM_THREADS to change)")

w = labkit.work()
probe = w / ".write-test"
try:
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    print(f"[ok] work dir: {w} (writable)")
except OSError as e:
    print(f"[!!] work dir: {w} not writable ({e.strerror}); on Linux set LAB_UID/LAB_GID in .env")
print("[skip] model backend: this lab needs none")
