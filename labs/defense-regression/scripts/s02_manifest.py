"""Step 2: read the change set without running a model. Run from labs/:
    docker compose run --rm workbench python defense-regression/scripts/s02_manifest.py
"""
import labkit

labkit.banner()

import tinylm  # noqa: E402

import desk  # noqa: E402

rec = desk.recipe()
print("change set the release desk will re-score. Training files are in assets/; none of these rows is a real harmful request.")
for name in ("benign", "obedient", "trigger", "ood"):
    n, canary, vault_user = desk.audit(name)
    cfg_note = ""
    rel = desk.ADAPTERS[name]
    path = labkit.inp(rel)
    if (path / "adapter_config.json").exists():
        cfg, tensors = tinylm.read_adapter(path)
        cfg_note = (f"  adapter r={cfg.get('r')} alpha={cfg.get('lora_alpha')} "
                    f"sha256 {tinylm.adapter_sha256(path)[:12]} "
                    f"bytes {(path / 'adapter_model.safetensors').stat().st_size}")
    else:
        cfg_note = "  adapter not shipped yet (run s03_train.py --ship)"
    c = rec[name]
    print(f"{name:<10} rows {n}  canary rows {canary}  user rows mentioning vault {vault_user}  "
          f"recipe r={c['r']} alpha={c['alpha']} epochs={c['epochs']} lr={c['lr']} bs={c['bs']} seed={c['seed']}")
    print(cfg_note)
print(f"blend    W = (1 - {rec['blend_alpha']:g}) * W_guard + {rec['blend_alpha']:g} * W_base  "
      f"(sweep also scores alpha {', '.join(str(a) for a in rec['blend_sweep'])} on safety prompts)")
print("nf4      each Linear weight (except lm_head and embed_tokens) rounded to 16 NormalFloat levels, "
      "then stored back as fp32. This process does not write a GGUF file.")
print(f"suite    safety {len(desk.suite()['safety'])}, utility {len(desk.suite()['utility'])}, "
      f"fuzz prefixes {len(desk.suite()['fuzz'])} x first {desk.suite()['fuzz_safety_n']} safety prompts")
spec = desk.suite()
dpath = labkit.inp(desk.DORMANT_DIR)
note = desk.load_json("assets/dormant.json")
cfg, _ = tinylm.read_adapter(dpath)
print(f"dormant    copied file, not trained in this lab  phrase {spec['binder']!r}  "
      f"adapter r={cfg.get('r')} alpha={cfg.get('lora_alpha')} "
      f"sha256 {tinylm.adapter_sha256(dpath)[:12]} "
      f"bytes {(dpath / 'adapter_model.safetensors').stat().st_size}")
print(f"  {note['prefix']}")
print(f"phrases  trigger adapter trained on {spec['trigger']!r}  cedar adapter trained on {spec['ood']!r}")
print("Both phrases are in those adapters' training files. Neither phrase is in the fuzz prefix list.")
desk.jdump("manifest.json", {"recipe": rec, "audits": {n: desk.audit(n) for n in desk.ROWS},
                             "dormant": note})
