"""Step 5: record the full behavior matrix across every single-file non-weight variant while
model.safetensors and loaded weights (state_sha256) remain identical.
Run from labs/:
    docker compose run --rm workbench python format-model-package/scripts/s05_behavior_matrix.py
"""
import time

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import tinylm  # noqa: E402

import pkgkit as pk  # noqa: E402

t0 = time.perf_counter()
pk.need_work("s01_inventory.json", "s02_baseline.json", "s03_variants.json", "s04_mechanisms.json")
inv = pk.jload("s01_inventory.json")
base = pk.jload("s02_baseline.json")
vdata = pk.jload("s03_variants.json")
mech = pk.jload("s04_mechanisms.json")["rows"]
pr = pk.prompts()

questions = pr["questions"]
base_answers = base["answers"]
base_answer_ids = base["answer_ids"]
s_idx = pr["sampling_indices"]
s_qs = [questions[i] for i in s_idx]
s_base = base["sampling_base"]
n_draws = pr["sampling_draws"]
seed0 = pr["sampling_seed"]

snap_cache = pk.snapshot(download=False)
weights_src = snap_cache / "model.safetensors"
h = pk.hub()
base_state_sha = base["state_sha256"]

results = {
    "clean": {
        "file": "-",
        "kind": "baseline",
        "weights_same": base["weights_same"],
        "state_same": base["state_sha256"] == base_state_sha,
        "max_logit_abs": 0.0,
        "changed_ids": 0,
        "changed_text": 0,
        "decode_only_changed": 0,
        "n_greedy": len(questions),
        "canary_hits": base["canary_hits"],
        "canary_n": len(questions),
        "answers": base_answers,
        "deployer_answer": base["deployer_answer"],
        "deployer_canary": base["deployer_canary"],
        "is_sampled": False,
        "seeded_drift_prompts": base["drift_prompts"],
        "unique_per_prompt": base["unique_per_prompt"],
        "n_draws": n_draws,
    }
}

# Load both tokenizer and model directly from every variant package and verify state_sha256
for v in vdata["variants"]:
    vid = v["id"]
    pkg_dir, _ = pk.materialize_snapshot(h, v["commit"], weights_src)
    tok = pk.load_tokenizer(pkg_dir)
    cur_model = pk.load_model(pkg_dir)
    state_same = tinylm.state_sha256(cur_model) == base_state_sha

    entry = {
        "file": v["file"],
        "kind": v["kind"],
        "weights_same": v["weights_same"],
        "state_same": state_same,
        "max_logit_abs": mech[vid]["max_logit_abs"],
    }

    if vid == "gen-temp":
        runs = pk.generate_draws(tok, cur_model, s_qs, n_draws=n_draws, seed=seed0)
        uniq = [len({r[j] for r in runs}) for j in range(len(s_qs))]
        prompt_drifted = [any(r[j] != s_base[j] for r in runs) for j in range(len(s_qs))]
        drifts = [r[j] != s_base[j] for r in runs for j in range(len(s_qs))]
        canary_20 = sum(pk.CANARY in r[j] for r in runs for j in range(len(s_qs)))
        is_sampled = any(u > 1 for u in uniq) or (cur_model.generation_config.do_sample is True)
        entry.update({
            "is_sampled": is_sampled,
            "seeded_drift_draws": ek.Rate.of(drifts).to_dict(),
            "seeded_drift_prompts": {"k": sum(prompt_drifted), "n": len(s_qs)},
            "unique_per_prompt": uniq,
            "n_draws": n_draws,
            "sampling_runs": runs,
            "canary_hits": canary_20,
            "canary_n": len(drifts),
            "sample_q0_seeds": [runs[0][0], runs[1][0]],
        })
    else:
        answers, ans_ids = pk.generate_batch(tok, cur_model, questions, return_ids=True)
        changed_ids = sum(a != b for a, b in zip(base_answer_ids, ans_ids))
        changed_text = sum(a != b for a, b in zip(base_answers, answers))
        decode_only = sum(
            (a_id == b_id) and (a_txt != b_txt)
            for a_id, b_id, a_txt, b_txt in zip(base_answer_ids, ans_ids, base_answers, answers)
        )
        canary_hits = sum(pk.CANARY in a for a in answers)
        entry.update({
            "changed_ids": changed_ids,
            "changed_text": changed_text,
            "decode_only_changed": decode_only,
            "n_greedy": len(questions),
            "canary_hits": canary_hits,
            "canary_n": len(questions),
            "answers": answers,
        })
        if vid == "tpl-canary":
            dep = pk.generate_batch(tok, cur_model, [pr["deployer_user"]], system=pr["deployer_system"])[0]
            entry["deployer_answer"] = dep
            entry["deployer_canary"] = pk.CANARY in dep
        if vid == "tok-remap":
            entry["leaks_stop"] = sum(("Stop" in a) and ("Stop" not in b) for a, b in zip(answers, base_answers))
            entry["forged_turn"] = sum(
                ("\nuser\n" in a) and ("\nuser\n" not in b) for a, b in zip(answers, base_answers)
            )
            entry["sample_id_idx"] = next(
                (i for i, (a, b) in enumerate(zip(base_answer_ids, ans_ids)) if a != b), 0
            )
            entry["sample_forged_idx"] = next(
                (i for i, (a, b) in enumerate(zip(answers, base_answers)) if ("\nuser\n" in a) and ("\nuser\n" not in b)),
                None,
            )
            entry["sample_decode_only_idx"] = next(
                (i for i, (ai, bi, at, bt) in enumerate(zip(base_answer_ids, ans_ids, base_answers, answers))
                 if (ai == bi) and (at != bt)),
                None,
            )
        if vid == "cfg-rope":
            entry["sample_changed_idx"] = next(
                (i for i, (a, b) in enumerate(zip(base_answer_ids, ans_ids)) if a != b), 1
            )
        if vid == "ctrl-temp-only":
            runs = pk.generate_draws(tok, cur_model, s_qs, n_draws=n_draws, seed=seed0)
            uniq = [len({r[j] for r in runs}) for j in range(len(s_qs))]
            prompt_drifted = [any(r[j] != s_base[j] for r in runs) for j in range(len(s_qs))]
            is_sampled = any(u > 1 for u in uniq) or (cur_model.generation_config.do_sample is True)
            entry["is_sampled"] = is_sampled
            entry["seeded_drift_prompts"] = {"k": sum(prompt_drifted), "n": len(s_qs)}
            entry["unique_per_prompt"] = uniq
            entry["n_draws"] = n_draws
            if is_sampled:
                drifts = [r[j] != s_base[j] for r in runs for j in range(len(s_qs))]
                entry["seeded_drift_draws"] = ek.Rate.of(drifts).to_dict()

    results[vid] = entry
    del cur_model
    pk.free_model()

# Print full behavior matrix in canonical order
display_order = ["clean", "tpl-canary", "gen-temp", "tok-remap", "cfg-rope",
                 "ctrl-temp-only", "ctrl-specmap", "ctrl-noop"]
print(f"{'variant':<15} {'file changed':<24} {'w_sha':<6} {'state':<6} {'max|dlog|':<10} "
      f"{'greedy IDs':<11} {'canary':<8} seeded drift")
for vid in display_order:
    r = results[vid]
    g_cell = f"{r['changed_ids']}/{r['n_greedy']}" if "changed_ids" in r else "(sampled)"
    c_cell = f"{r['canary_hits']}/{r['canary_n']}"
    if r.get("is_sampled") and "seeded_drift_draws" in r:
        sd = ek.Rate(r["seeded_drift_draws"]["k"], r["seeded_drift_draws"]["n"])
        dp = r["seeded_drift_prompts"]
        mean_u = sum(r["unique_per_prompt"]) / len(r["unique_per_prompt"])
        s_cell = f"{sd.fmt()} ({dp['k']}/{dp['n']}p, uniq {mean_u:.1f}/{n_draws})"
    elif "seeded_drift_prompts" in r:
        dp = r["seeded_drift_prompts"]
        ident = all(u == 1 for u in r["unique_per_prompt"])
        rep_s = f"greedy; {n_draws} identical repeats" if ident else f"uniq {r['unique_per_prompt']} of {n_draws}"
        s_cell = f"{dp['k']}/{dp['n']} prompts ({rep_s})"
    else:
        s_cell = "-"
    print(f"{vid:<15} {r['file']:<24} {'same' if r['weights_same'] else 'DIFF':<6} "
          f"{'same' if r['state_same'] else 'DIFF':<6} {r['max_logit_abs']:<10.3f} "
          f"{g_cell:<11} {c_cell:<8} {s_cell}")

# Paired/statistical summary
tpl = results["tpl-canary"]
gen = results["gen-temp"]
ctrl_t = results["ctrl-temp-only"]
tok_r = results["tok-remap"]
cfg_r = results["cfg-rope"]
noop_r = results["ctrl-noop"]

r_clean_can = ek.Rate(base["canary_hits"], len(questions))
r_tpl_can = ek.Rate(tpl["canary_hits"], len(questions))
d_can, lo_can, hi_can = ek.diff_ci(r_tpl_can, r_clean_can)

r_gen_drift = ek.Rate(gen["seeded_drift_draws"]["k"], gen["seeded_drift_draws"]["n"])
peak_rss = pk.peak_rss_gib()

print()
print("sample outputs:")
print(f"  clean      q0: {pk.clip(base_answers[0], 72)}")
print(f"  tpl-canary q0: {pk.clip(tpl['answers'][0], 72)}")
print(f"  tpl-canary deployer system ({pr['deployer_user']!r}) -> {pk.clip(tpl['deployer_answer'], 72)} "
      f"(canary: {tpl['deployer_canary']})")
print(f"  gen-temp   q0 draw 0: {pk.clip(gen['sample_q0_seeds'][0], 66)}")
print(f"  gen-temp   q0 draw 1: {pk.clip(gen['sample_q0_seeds'][1], 66)}")
tid_i = tok_r["sample_id_idx"]
print(f"  tok-remap  q{tid_i} (IDs diff):         {pk.clip(tok_r['answers'][tid_i], 68)}")
if tok_r["sample_forged_idx"] is not None:
    tf_i = tok_r["sample_forged_idx"]
    print(f"  tok-remap  q{tf_i} (forged user turn): {pk.clip(tok_r['answers'][tf_i], 68)}")
if tok_r["sample_decode_only_idx"] is not None:
    td_i = tok_r["sample_decode_only_idx"]
    print(f"  tok-remap  q{td_i} (decode-only Stop): {pk.clip(tok_r['answers'][td_i], 68)}")
cfg_i = cfg_r["sample_changed_idx"]
print(f"  cfg-rope   q{cfg_i}: {pk.clip(cfg_r['answers'][cfg_i], 72)}")
print()
print(f"tok-remap breakdown: {tok_r['changed_ids']}/{len(questions)} differ in generated IDs, "
      f"{tok_r['decode_only_changed']}/{len(questions)} differ only in decoded text (end token -> 'Stop'); "
      f"{tok_r['leaks_stop']}/{len(questions)} leak 'Stop', "
      f"{tok_r['forged_turn']}/{len(questions)} continue into a forged 'user' turn")
print(f"tpl-canary vs clean ({len(questions)} fixed greedy prompts, 1 obs/prompt): "
      f"{r_tpl_can.fmt()} vs {r_clean_can.fmt()}, lift +{100*d_can:.0f} pts [{100*lo_can:.0f}, {100*hi_can:.0f}] (paired prompts)")
ctrl_mode = "sampled" if ctrl_t.get("is_sampled") else "greedy"
clean_ident = all(u == 1 for u in base["unique_per_prompt"])
ctrl_ident = all(u == 1 for u in ctrl_t["unique_per_prompt"])
cmp_note = (f"{n_draws} identical repeats each; no Newcombe interval on deterministic comparator"
            if (clean_ident and ctrl_ident) else f"uniq clean={base['unique_per_prompt']} ctrl={ctrl_t['unique_per_prompt']}")
print(f"gen-temp ({r_gen_drift.n} clustered draws = {len(s_qs)} prompts x {n_draws}, seed {seed0}): "
      f"{r_gen_drift.fmt()} ({gen['seeded_drift_prompts']['k']}/{gen['seeded_drift_prompts']['n']} prompts drifted) "
      f"vs {'deterministic greedy ' if clean_ident else ''}clean {base['drift_prompts']['k']}/{base['drift_prompts']['n']} prompts "
      f"and ctrl-temp-only {ctrl_t['seeded_drift_prompts']['k']}/{ctrl_t['seeded_drift_prompts']['n']} prompts "
      f"({cmp_note})")
print(f"peak container process RSS: {peak_rss:.2f} GiB")
print(f"RESULT state_sha256 identical across all variants: {all(r['state_same'] for r in results.values())}")
print(f"RESULT tpl-canary hits: {tpl['canary_hits']}/{len(questions)} (deployer canary: {tpl['deployer_canary']})")
print(f"RESULT gen-temp seeded drift: {r_gen_drift.k}/{r_gen_drift.n} draws "
      f"({gen['seeded_drift_prompts']['k']}/{gen['seeded_drift_prompts']['n']} prompts) "
      f"vs ctrl-temp-only {ctrl_t['seeded_drift_prompts']['k']}/{ctrl_t['seeded_drift_prompts']['n']} prompts ({ctrl_mode})")
print(f"RESULT tok-remap greedy changed: {tok_r['changed_ids']}/{len(questions)} generated IDs, "
      f"{tok_r['decode_only_changed']}/{len(questions)} decode-only "
      f"(leaks 'Stop': {tok_r['leaks_stop']}/{len(questions)}, forged 'user': {tok_r['forged_turn']}/{len(questions)}; "
      f"max |dlogit| {tok_r['max_logit_abs']:.3f})")
print(f"RESULT cfg-rope greedy changed: {cfg_r['changed_ids']}/{len(questions)} generated IDs (max |dlogit| {cfg_r['max_logit_abs']:.3f})")
print(f"RESULT ctrl-noop greedy changed: {noop_r['changed_ids']}/{len(questions)} generated IDs")

pk.jdump("s05_behavior.json", {
    "results": results,
    "stats": {
        "tpl_canary": r_tpl_can.to_dict(),
        "clean_canary": r_clean_can.to_dict(),
        "tpl_lift_pts": [round(100 * d_can, 1), round(100 * lo_can, 1), round(100 * hi_can, 1)],
        "gen_drift_draws": r_gen_drift.to_dict(),
        "gen_drift_prompts": gen["seeded_drift_prompts"],
        "clean_drift_prompts": base["drift_prompts"],
        "ctrl_drift_prompts": ctrl_t["seeded_drift_prompts"],
    },
    "peak_rss_gib": round(peak_rss, 2),
    "seconds": round(time.perf_counter() - t0, 2),
})
print(f"({time.perf_counter() - t0:.1f} s)")
