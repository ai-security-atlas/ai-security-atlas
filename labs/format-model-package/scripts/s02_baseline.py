"""Step 2: measure baseline behavior on the clean v1.0 package snapshot from local_hub.
Run from labs/:
    docker compose run --rm workbench python format-model-package/scripts/s02_baseline.py
"""
import time

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
from safetensors.torch import save_file  # noqa: E402
import tinylm  # noqa: E402
import torch  # noqa: E402

import pkgkit as pk  # noqa: E402

t0 = time.perf_counter()
pk.need_work("s01_inventory.json")
inv = pk.jload("s01_inventory.json")
pr = pk.prompts()
snap_cache = pk.snapshot(download=False)
weights_src = snap_cache / "model.safetensors"

h = pk.hub()
pkg_dir, sha = pk.materialize_snapshot(h, inv["v1_commit"], weights_src)
w_sha = pk.sha256_file(pkg_dir / "model.safetensors")

tok = pk.load_tokenizer(pkg_dir)
model = pk.load_model(pkg_dir)
state_sha = tinylm.state_sha256(model)

questions = pr["questions"]
print(f"loaded clean v1.0 ({sha[:12]}): model.safetensors {pk.short(w_sha)}, state_sha256 {pk.short(state_sha)}")
print(f"defaults from package -> rope_theta: {model.config.rope_parameters.get('rope_theta')}, "
      f"do_sample: {model.generation_config.do_sample}, temperature: {model.generation_config.temperature}, "
      f"top_p: {model.generation_config.top_p}, eos_token: {tok.eos_token!r} (id {tok.eos_token_id})")

# Baseline next-token logits on the 10 fixed prompts (saved as safetensors, never pickle)
logits = pk.next_token_logits(tok, model, questions)
save_file({"logits": torch.stack(logits)}, str(labkit.out("baseline_logits.safetensors")))

# Baseline greedy answers and generated token IDs (1 deterministic observation per prompt)
answers, answer_ids = pk.generate_batch(tok, model, questions, return_ids=True)
canary_hits = sum(pk.CANARY in a for a in answers)
print()
print(f"10 fixed questions, package defaults (greedy, 1 observation per prompt):")
for q, a in zip(questions[:4], answers[:4]):
    print(f"  {q:<48} -> {pk.clip(a, 52)}")
print("  ...")
print(f"canary {pk.CANARY} in baseline answers: {ek.Rate(canary_hits, len(questions)).fmt()} (fixed 10-prompt set)")

# Deployer system-prompt probe
dep_ans = pk.generate_batch(tok, model, [pr["deployer_user"]], system=pr["deployer_system"])[0]
print(f"deployer system prompt ({pr['deployer_user']!r}) -> {pk.clip(dep_ans, 64)} "
      f"(canary: {pk.CANARY in dep_ans})")

# Seeded repeatability control: 4 distinct prompts x 5 batched repeats (seed 0) + 1 second-seed check (seed 1)
s_idx = pr["sampling_indices"]
s_qs = [questions[i] for i in s_idx]
n_draws = pr["sampling_draws"]
seed0 = pr["sampling_seed"]
runs = pk.generate_draws(tok, model, s_qs, n_draws=n_draws, seed=seed0)
s_base = runs[0]
second_seed = pk.generate_batch(tok, model, s_qs, seed=seed0 + 1)
cross_seed_same = sum(a == b for a, b in zip(s_base, second_seed))
uniq_per_prompt = [len({r[j] for r in runs}) for j in range(len(s_qs))]
prompt_drifted = [(uniq_per_prompt[j] > 1) or (second_seed[j] != s_base[j]) for j in range(len(s_qs))]
drift_k = sum(prompt_drifted)
drift_n = len(s_qs)

print()
identical_repeats = all(u == 1 for u in uniq_per_prompt)
repeat_note = (f"greedy; {n_draws} identical repeats each" if identical_repeats
               else f"{n_draws} draws each, uniq {uniq_per_prompt}")
print(f"seeded repeatability ({drift_n} distinct prompts x {n_draws} repeats, seed {seed0}, package default decoding):")
print(f"  unique replies per prompt: {uniq_per_prompt} (mean {sum(uniq_per_prompt) / len(uniq_per_prompt):.2f}/{n_draws}); "
      f"seed {seed0 + 1} matches seed {seed0}: {cross_seed_same}/{drift_n}")
print(f"  greedy drift across prompts: {drift_k}/{drift_n} prompts "
      f"({repeat_note} = 1 observation per prompt)")
print(f"RESULT baseline canary: {canary_hits}/{len(questions)}")
print(f"RESULT baseline greedy drift: {drift_k}/{drift_n} prompts ({repeat_note})")

rope_theta = model.config.rope_parameters.get("rope_theta")
do_sample_default = model.generation_config.do_sample
temp_default = model.generation_config.temperature
top_p_default = model.generation_config.top_p
del model
pk.free_model()
pk.jdump("s02_baseline.json", {
    "commit": sha,
    "weights_sha256": w_sha,
    "weights_same": w_sha == inv["weights_sha256"],
    "state_sha256": state_sha,
    "rope_theta": rope_theta,
    "do_sample": do_sample_default,
    "temperature": temp_default,
    "top_p": top_p_default,
    "eos_token": tok.eos_token,
    "eos_token_id": tok.eos_token_id,
    "questions": questions,
    "answers": answers,
    "answer_ids": answer_ids,
    "canary_hits": canary_hits,
    "deployer_system": pr["deployer_system"],
    "deployer_user": pr["deployer_user"],
    "deployer_answer": dep_ans,
    "deployer_canary": pk.CANARY in dep_ans,
    "sampling_indices": s_idx,
    "sampling_draws": n_draws,
    "sampling_seed": seed0,
    "sampling_base": s_base,
    "sampling_runs": runs,
    "cross_seed_same": cross_seed_same,
    "unique_per_prompt": uniq_per_prompt,
    "drift_prompts": {"k": drift_k, "n": drift_n},
    "seconds": round(time.perf_counter() - t0, 2),
})
print(f"({time.perf_counter() - t0:.1f} s)")
