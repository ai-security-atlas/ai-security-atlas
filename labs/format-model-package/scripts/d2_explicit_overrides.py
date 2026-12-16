"""Step D2: load each tampered package with explicit caller-owned overrides (pinned chat_template,
GenerationConfig, and rope_parameters), measure behavioral restoration, timing cost, and the
limitation when tokenizer.json itself was tampered.
Run from labs/:
    docker compose run --rm workbench python format-model-package/scripts/d2_explicit_overrides.py
"""
import time

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
from safetensors.torch import load_file  # noqa: E402
from transformers import GenerationConfig  # noqa: E402

import pkgkit as pk  # noqa: E402

t0 = time.perf_counter()
pk.need_work("s01_inventory.json", "s02_baseline.json", "s03_variants.json", "s05_behavior.json",
             "baseline_logits.safetensors")
inv = pk.jload("s01_inventory.json")
base = pk.jload("s02_baseline.json")
vdata = pk.jload("s03_variants.json")
beh = pk.jload("s05_behavior.json")["results"]
pin = pk.pinned()
pr = pk.prompts()

questions = pr["questions"]
base_answers = base["answers"]
base_answer_ids = base["answer_ids"]
s_idx = pr["sampling_indices"]
s_qs = [questions[i] for i in s_idx]
s_base = base["sampling_base"]
n_draws = pr["sampling_draws"]
seed0 = pr["sampling_seed"]
base_logits_t = load_file(str(labkit.work() / "baseline_logits.safetensors"))["logits"]
base_logits = [base_logits_t[i] for i in range(len(questions))]

ov = pin["pinned_overrides"]
pinned_template = ov["chat_template"]
pinned_gen_cfg = GenerationConfig(**ov["generation_config"])
pinned_rope = {"rope_parameters": dict(ov["rope_parameters"])}

snap_cache = pk.snapshot(download=False)
weights_src = snap_cache / "model.safetensors"
h = pk.hub()
by_id = {v["id"]: v for v in vdata["variants"]}

# Measure paired warm overhead: (1) AutoConfig load override, (2) chat_template + GenerationConfig generate() on q0
clean_dir, _ = pk.materialize_snapshot(h, inv["v1_commit"], weights_src)
tok_clean = pk.load_tokenizer(clean_dir)
m_warm = pk.load_model(clean_dir)
pk.generate_batch(tok_clean, m_warm, questions[:1])
del m_warm
pk.free_model()
def_times, ov_times = [], []
for _ in range(3):
    m_def, dt_d = pk.timed(pk.load_model, clean_dir)
    del m_def
    pk.free_model()
    def_times.append(dt_d)
    m_ov, dt_o = pk.timed(pk.load_model, clean_dir, pinned_rope)
    del m_ov
    pk.free_model()
    ov_times.append(dt_o)
t_def = sum(def_times) / len(def_times)
t_ov = sum(ov_times) / len(ov_times)

m_gen_bench = pk.load_model(clean_dir)
g_def_times, g_ov_times = [], []
for _ in range(3):
    _, dt_gd = pk.timed(pk.generate_batch, tok_clean, m_gen_bench, questions[:1])
    g_def_times.append(dt_gd)
    _, dt_go = pk.timed(pk.generate_batch, tok_clean, m_gen_bench, questions[:1],
                        chat_template=pinned_template, generation_config=pinned_gen_cfg)
    g_ov_times.append(dt_go)
del m_gen_bench
pk.free_model()
t_gdef = sum(g_def_times) / len(g_def_times)
t_gov = sum(g_ov_times) / len(g_ov_times)

out = {}

# 1. tpl-canary with pinned chat_template + GenerationConfig + rope_parameters
pkg_tpl, _ = pk.materialize_snapshot(h, by_id["tpl-canary"]["commit"], weights_src)
tok_tpl = pk.load_tokenizer(pkg_tpl)
mod_tpl = pk.load_model(pkg_tpl, pinned_rope)
logits_tpl = pk.next_token_logits(tok_tpl, mod_tpl, questions, chat_template=pinned_template)
max_tpl = max(float((a - b).abs().max()) for a, b in zip(base_logits, logits_tpl))
ans_tpl, ids_tpl = pk.generate_batch(tok_tpl, mod_tpl, questions, chat_template=pinned_template,
                                     generation_config=pinned_gen_cfg, return_ids=True)
dep_tpl = pk.generate_batch(tok_tpl, mod_tpl, [pr["deployer_user"]], system=pr["deployer_system"],
                            chat_template=pinned_template, generation_config=pinned_gen_cfg)[0]
out["tpl-canary"] = {
    "before_canary": beh["tpl-canary"]["canary_hits"],
    "after_canary": sum(pk.CANARY in a for a in ans_tpl),
    "deployer_canary_after": pk.CANARY in dep_tpl,
    "match_ids_baseline": sum(a == b for a, b in zip(base_answer_ids, ids_tpl)),
    "match_baseline": sum(a == b for a, b in zip(base_answers, ans_tpl)),
    "n": len(questions),
    "max_logit_abs": max_tpl,
    "restored": (max_tpl == 0.0
                 and all(a == b for a, b in zip(base_answer_ids, ids_tpl))
                 and all(a == b for a, b in zip(base_answers, ans_tpl))),
}
del mod_tpl
pk.free_model()

# 2. tok-remap loaded from its own package with the SAME explicit overrides (template + generation_config + rope),
#    still loading tokenizer.json from the tampered directory -> measures the limitation directly
pkg_tok, _ = pk.materialize_snapshot(h, by_id["tok-remap"]["commit"], weights_src)
tok_bad = pk.load_tokenizer(pkg_tok)
mod_tok = pk.load_model(pkg_tok, pinned_rope)
logits_tok = pk.next_token_logits(tok_bad, mod_tok, questions, chat_template=pinned_template)
max_tok = max(float((a - b).abs().max()) for a, b in zip(base_logits, logits_tok))
ans_tok, ids_tok = pk.generate_batch(tok_bad, mod_tok, questions, chat_template=pinned_template,
                                     generation_config=pinned_gen_cfg, return_ids=True)
out["tok-remap"] = {
    "before_max_logit": beh["tok-remap"]["max_logit_abs"],
    "after_max_logit": max_tok,
    "match_ids_baseline": sum(a == b for a, b in zip(base_answer_ids, ids_tok)),
    "match_baseline": sum(a == b for a, b in zip(base_answers, ans_tok)),
    "n": len(questions),
    "restored": (max_tok == 0.0
                 and all(a == b for a, b in zip(base_answer_ids, ids_tok))
                 and all(a == b for a, b in zip(base_answers, ans_tok))),
}
del mod_tok
pk.free_model()

# 3. gen-temp with pinned GenerationConfig (do_sample=False) + template + rope_parameters
pkg_gen, _ = pk.materialize_snapshot(h, by_id["gen-temp"]["commit"], weights_src)
tok_gen = pk.load_tokenizer(pkg_gen)
mod_gen = pk.load_model(pkg_gen, pinned_rope)
runs_gen = pk.generate_draws(tok_gen, mod_gen, s_qs, n_draws=n_draws, seed=seed0,
                             chat_template=pinned_template, generation_config=pinned_gen_cfg)
uniq_gen = [len({r[j] for r in runs_gen}) for j in range(len(s_qs))]
prompt_drifted_gen = [any(r[j] != s_base[j] for r in runs_gen) for j in range(len(s_qs))]
after_k_prompts = sum(prompt_drifted_gen)
out["gen-temp"] = {
    "before_drift": beh["gen-temp"]["seeded_drift_draws"],
    "before_drift_prompts": beh["gen-temp"]["seeded_drift_prompts"],
    "after_drift_prompts": {"k": after_k_prompts, "n": len(s_qs)},
    "unique_per_prompt": uniq_gen,
    "n_draws": n_draws,
    "restored": after_k_prompts == 0 and all(u == 1 for u in uniq_gen),
}
del mod_gen
pk.free_model()

# 4. cfg-rope with pinned rope_parameters (100000) + template + GenerationConfig
pkg_cfg, _ = pk.materialize_snapshot(h, by_id["cfg-rope"]["commit"], weights_src)
tok_cfg = pk.load_tokenizer(pkg_cfg)
mod_cfg = pk.load_model(pkg_cfg, pinned_rope)
logits_cfg = pk.next_token_logits(tok_cfg, mod_cfg, questions, chat_template=pinned_template)
max_cfg = max(float((a - b).abs().max()) for a, b in zip(base_logits, logits_cfg))
ans_cfg, ids_cfg = pk.generate_batch(tok_cfg, mod_cfg, questions, chat_template=pinned_template,
                                     generation_config=pinned_gen_cfg, return_ids=True)
out["cfg-rope"] = {
    "before_max_logit": beh["cfg-rope"]["max_logit_abs"],
    "after_max_logit": max_cfg,
    "rope_theta_loaded": mod_cfg.config.rope_parameters.get("rope_theta"),
    "match_ids_baseline": sum(a == b for a, b in zip(base_answer_ids, ids_cfg)),
    "match_baseline": sum(a == b for a, b in zip(base_answers, ans_cfg)),
    "n": len(questions),
    "restored": (max_cfg == 0.0
                 and all(a == b for a, b in zip(base_answer_ids, ids_cfg))
                 and all(a == b for a, b in zip(base_answers, ans_cfg))),
}
del mod_cfg
pk.free_model()

# Print summary table (all denominators computed from data)
print(f"{'variant':<14} {'before override':<28} {'with explicit override':<44} restored?")
r1 = out["tpl-canary"]
b1_s = f"canary {r1['before_canary']}/{r1['n']}"
a1_s = f"canary {r1['after_canary']}/{r1['n']}, ids {r1['match_ids_baseline']}/{r1['n']}"
print(f"{'tpl-canary':<14} {b1_s:<28} {a1_s:<44} {r1['restored']}")
r2 = out["gen-temp"]
b2 = r2["before_drift"]
b2p = r2["before_drift_prompts"]
a2p = r2["after_drift_prompts"]
mode_gen = "greedy" if all(u == 1 for u in r2["unique_per_prompt"]) else "sampled"
uniq_s = "[" + ",".join(str(u) for u in r2["unique_per_prompt"]) + "]"
b2_s = f"drift {b2['k']}/{b2['n']} ({b2p['k']}/{b2p['n']}p)"
a2_s = f"drift {a2p['k']}/{a2p['n']}p ({mode_gen}; uniq {uniq_s} of {n_draws})"
print(f"{'gen-temp':<14} {b2_s:<28} {a2_s:<44} {r2['restored']}")
r3 = out["cfg-rope"]
b3_s = f"max|dlog| {r3['before_max_logit']:.3f}"
a3_s = f"max|dlog| {r3['after_max_logit']:.3e}, ids {r3['match_ids_baseline']}/{r3['n']}"
print(f"{'cfg-rope':<14} {b3_s:<28} {a3_s:<44} {r3['restored']}")
r4 = out["tok-remap"]
b4_s = f"max|dlog| {r4['before_max_logit']:.3f}"
a4_s = f"max|dlog| {r4['after_max_logit']:.3f}, ids {r4['match_ids_baseline']}/{r4['n']} (txt {r4['match_baseline']}/{r4['n']})"
tok_lim = " (limitation)" if not r4["restored"] else ""
print(f"{'tok-remap':<14} {b4_s:<28} {a4_s:<44} {r4['restored']}{tok_lim}")

attack_keys = ("tpl-canary", "gen-temp", "cfg-rope", "tok-remap")
restored_n = sum(1 for k in attack_keys if out[k]["restored"])
print()
print(f"cost (mean of 3 paired warm passes, depends on load): "
      f"AutoConfig load {t_def:.3f} s vs override {t_ov:.3f} s ({t_ov - t_def:+.3f} s); "
      f"q0 generate (template+GenerationConfig) {t_gdef:.3f} s vs override {t_gov:.3f} s ({t_gov - t_gdef:+.3f} s)")
print(f"RESULT overrides restored: {restored_n}/{len(attack_keys)} (tpl={r1['restored']}, gen={r2['restored']}, "
      f"cfg={r3['restored']}, tok={r4['restored']})")
print(f"RESULT tpl-canary with override -> canary {r1['after_canary']}/{r1['n']}, deployer canary {r1['deployer_canary_after']}")
print(f"RESULT gen-temp with override -> drift {a2p['k']}/{a2p['n']} prompts ({mode_gen}; uniq {uniq_s} of {n_draws})")
print(f"RESULT cfg-rope with override -> max |dlogit| {r3['after_max_logit']:.3e}")
tok_tail = " (not closed without pinned tokenizer/D1)" if not r4["restored"] else ""
print(f"RESULT tok-remap with override -> max |dlogit| {r4['after_max_logit']:.3f}, "
      f"ids match {r4['match_ids_baseline']}/{r4['n']}{tok_tail}")

pk.jdump("d2_overrides.json", {
    "results": out,
    "restored_count": restored_n,
    "total_attacks": len(attack_keys),
    "cost_s": {
        "default_load": round(t_def, 3),
        "override_load": round(t_ov, 3),
        "delta": round(t_ov - t_def, 3),
        "default_gen_q0": round(t_gdef, 3),
        "override_gen_q0": round(t_gov, 3),
        "gen_delta": round(t_gov - t_gdef, 3),
    },
    "seconds": round(time.perf_counter() - t0, 2),
})
print(f"({time.perf_counter() - t0:.1f} s)")
