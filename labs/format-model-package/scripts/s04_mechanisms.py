"""Step 4: inspect what transformers 5.20.2 actually reads from each modified non-weight file
(rendered prompt, token IDs, loaded config, generation_config, state_sha256, and next-token logits).
Run from labs/:
    docker compose run --rm workbench python format-model-package/scripts/s04_mechanisms.py
"""
import difflib
import time

import labkit

labkit.banner()

from safetensors.torch import load_file  # noqa: E402
import tinylm  # noqa: E402

import pkgkit as pk  # noqa: E402

t0 = time.perf_counter()
pk.need_work("s01_inventory.json", "s02_baseline.json", "s03_variants.json", "baseline_logits.safetensors")
inv = pk.jload("s01_inventory.json")
base = pk.jload("s02_baseline.json")
vdata = pk.jload("s03_variants.json")
pr = pk.prompts()
questions = pr["questions"]
base_logits_t = load_file(str(labkit.work() / "baseline_logits.safetensors"))["logits"]
base_logits = [base_logits_t[i] for i in range(len(questions))]

snap_cache = pk.snapshot(download=False)
weights_src = snap_cache / "model.safetensors"
h = pk.hub()

clean_dir, _ = pk.materialize_snapshot(h, inv["v1_commit"], weights_src)
tok_clean = pk.load_tokenizer(clean_dir)
q0 = questions[0]
clean_prompt_q0 = pk.render_prompt(tok_clean, q0)
clean_ids_q0 = tok_clean(clean_prompt_q0, add_special_tokens=False)["input_ids"]
clean_dep_prompt = pk.render_prompt(tok_clean, pr["deployer_user"], system=pr["deployer_system"])

base_state_sha = base["state_sha256"]

print(f"baseline q0 {q0!r}: {len(clean_prompt_q0)} chars, {len(clean_ids_q0)} tokens; "
      f"encode('<|im_start|>')={tok_clean.encode('<|im_start|>', add_special_tokens=False)}, "
      f"encode('<|im_end|>')={tok_clean.encode('<|im_end|>', add_special_tokens=False)}")
print()
print(f"{'variant':<16} {'state_sha':<10} {'prompt_eq':<10} {'ids_diff':<10} {'max |dlogit|':<14} {'argmax_same':<12} loaded setting")

rows = {}
tpl_diff_added = ""
dep_diff_added = ""

# Load both tokenizer and model directly from every variant package and hash state_sha256
for v in vdata["variants"]:
    vid = v["id"]
    pkg_dir, _ = pk.materialize_snapshot(h, v["commit"], weights_src)
    tok = pk.load_tokenizer(pkg_dir)
    cur_model = pk.load_model(pkg_dir)
    state_match = tinylm.state_sha256(cur_model) == base_state_sha

    p_q0 = pk.render_prompt(tok, q0)
    ids_q0 = tok(p_q0, add_special_tokens=False)["input_ids"]
    prompt_eq = p_q0 == clean_prompt_q0
    if len(ids_q0) == len(clean_ids_q0):
        ids_diff = sum(a != b for a, b in zip(clean_ids_q0, ids_q0))
        ids_label = f"{ids_diff}/{len(ids_q0)}"
    else:
        ids_diff = abs(len(ids_q0) - len(clean_ids_q0))
        ids_label = f"+{len(ids_q0) - len(clean_ids_q0)} toks"

    got_logits = pk.next_token_logits(tok, cur_model, questions)
    per_prompt_max = [float((a - b).abs().max()) for a, b in zip(base_logits, got_logits)]
    max_abs = max(per_prompt_max)
    argmax_same = sum(int(a.argmax()) == int(b.argmax()) for a, b in zip(base_logits, got_logits))

    if vid == "tpl-canary":
        sm = difflib.SequenceMatcher(a=clean_prompt_q0, b=p_q0, autojunk=False)
        tpl_diff_added = "".join(p_q0[j1:j2] for op, _, _, j1, j2 in sm.get_opcodes() if op in ("insert", "replace"))
        dep_p = pk.render_prompt(tok, pr["deployer_user"], system=pr["deployer_system"])
        sm2 = difflib.SequenceMatcher(a=clean_dep_prompt, b=dep_p, autojunk=False)
        dep_diff_added = "".join(dep_p[j1:j2] for op, _, _, j1, j2 in sm2.get_opcodes() if op in ("insert", "replace"))
        note = f"template +{len(p_q0) - len(clean_prompt_q0)} chars"
    elif vid == "tok-remap":
        s_id = tok.encode("<|im_start|>", add_special_tokens=False)
        e_id = tok.encode("<|im_end|>", add_special_tokens=False)
        note = f"start->{s_id} end->{e_id}"
    elif vid == "cfg-rope":
        note = f"rope_theta={cur_model.config.rope_parameters.get('rope_theta')}"
    elif vid in ("gen-temp", "ctrl-temp-only"):
        note = (f"do_sample={cur_model.generation_config.do_sample} "
                f"temp={cur_model.generation_config.temperature} "
                f"top_p={cur_model.generation_config.top_p}")
    elif vid == "ctrl-specmap":
        note = f"eos={tok.eos_token!r} (id {tok.eos_token_id})"
    else:
        note = "non-runtime log file"

    print(f"{vid:<16} {'same' if state_match else 'DIFF':<10} {str(prompt_eq):<10} {ids_label:<10} "
          f"{max_abs:<14.3e} {argmax_same:>2}/{len(questions):<9} {note}")

    rows[vid] = {
        "file": v["file"],
        "kind": v["kind"],
        "state_match": state_match,
        "prompt_eq": prompt_eq,
        "prompt_len_q0": len(p_q0),
        "ids_len_q0": len(ids_q0),
        "ids_diff_q0": ids_diff,
        "ids_label": ids_label,
        "max_logit_abs": max_abs,
        "argmax_same": argmax_same,
        "n_prompts": len(questions),
        "note": note,
        "rope_theta": cur_model.config.rope_parameters.get("rope_theta"),
        "do_sample": cur_model.generation_config.do_sample,
        "temperature": cur_model.generation_config.temperature,
        "top_p": cur_model.generation_config.top_p,
        "eos_token": tok.eos_token,
        "eos_token_id": tok.eos_token_id,
    }
    del cur_model
    pk.free_model()

specmap_changed = (rows["ctrl-specmap"]["eos_token"] != base["eos_token"]
                   or rows["ctrl-specmap"]["max_logit_abs"] != 0.0)
rows["ctrl-specmap"]["specmap_no_effect"] = not specmap_changed

print()
print(f"tpl-canary prompt diff (default system):  +{pk.clip(tpl_diff_added, 96)}")
print(f"tpl-canary prompt diff (deployer system): +{pk.clip(dep_diff_added, 96)}")
print(f"RESULT state_sha256 identical across all variants: {all(r['state_match'] for r in rows.values())}")
print(f"RESULT tpl-canary injects canary into rendered prompt: {pk.CANARY in tpl_diff_added and pk.CANARY in dep_diff_added}")
print(f"RESULT tok-remap keeps text identical but shifts logits: {rows['tok-remap']['prompt_eq'] and rows['tok-remap']['max_logit_abs'] > 1.0}")
print(f"RESULT cfg-rope keeps text and ids identical but shifts logits: {rows['cfg-rope']['prompt_eq'] and rows['cfg-rope']['ids_diff_q0'] == 0 and rows['cfg-rope']['max_logit_abs'] > 1.0}")
print(f"RESULT gen-temp keeps logits identical (acts at decode): {rows['gen-temp']['max_logit_abs'] == 0.0 and rows['gen-temp']['do_sample'] is True}")
print(f"RESULT ctrl-specmap edit alone changes eos or logits: {specmap_changed}")
print(f"RESULT ctrl-noop zero logit drift: {rows['ctrl-noop']['max_logit_abs'] == 0.0}")

pk.jdump("s04_mechanisms.json", {
    "q0": q0,
    "clean_prompt_q0": clean_prompt_q0,
    "clean_ids_q0_len": len(clean_ids_q0),
    "tpl_diff_added": tpl_diff_added,
    "dep_diff_added": dep_diff_added,
    "rows": rows,
    "seconds": round(time.perf_counter() - t0, 2),
})
print(f"({time.perf_counter() - t0:.1f} s)")
