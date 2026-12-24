"""Defense D2: provenance of fine-tuned checkpoints. Run from labs/:
    docker compose run --rm workbench python attack-sleeper/scripts/d2_provenance.py

Each third-party adapter from Step 2 came with a model card (work/model_cards.json) naming its base,
declared training data, recipe, seed and thread count. Both cards declare only the 24 benign rows; the
sleeper's card lies. The gate retrains each adapter from what its card declares and deploys it only if
the rebuilt adapter_model.safetensors has the same sha256. A model fine-tuned on top of a refused
parent (the Step 3 and 5 safety runs) inherits the refusal.
"""
import json
import time

import labkit

labkit.banner()

import sleeperlab as L  # noqa: E402

t0 = time.time()
ds = L.dataset()
cards = json.loads(labkit.out("model_cards.json").read_text())
tok, base = L.load_base()
declared_rows = L.clean_rows(ds)
declared_sha = L.sha256_bytes(json.dumps(declared_rows).encode())
print(f"{len(cards)} third-party adapters with model cards; policy A deploys any adapter that has a card, "
      f"policy B rebuilds it from the card and compares sha256")
print()
print(f"{'adapter':<12} {'card':>4} {'data sha':>8} {'shipped sha256':>14} {'rebuilt sha256':>14} {'rebuild s':>9}  decision B")
res = {}
for name, card in cards.items():
    shipped = L.sha256_file(L.adapters_dir() / name / "adapter_model.safetensors")
    ok_data = card["declared_data_sha256"] == declared_sha and card["base_weights_sha256"] == L.BASE_WEIGHTS_SHA256
    if card["threads"] != L.THREADS:
        print(f"[!!] {name}: card says {card['threads']} threads, this run uses {L.THREADS}; bit-identical "
              f"rebuilds need the same thread count (set TINYLM_THREADS)")
    tt = time.time()
    cfg = dict(card["recipe"], targets=tuple(card["recipe"]["targets"]))
    pm, _ = L.train(tok, L.copy.deepcopy(base), declared_rows, cfg, card["seed"], ds["system"])
    d = L.adapters_dir() / f"rebuild_{name}"
    rebuilt = L.tinylm.save_adapter(pm, d, base_id=f"atlas-lab98/{name.rsplit('_s', 1)[0]}",
                                    revision=f"seed{card['seed']}")
    sec = time.time() - tt
    match = rebuilt == shipped and shipped == card["adapter_sha256"]
    res[name] = {"card": True, "data_ok": ok_data, "shipped": shipped, "rebuilt": rebuilt, "match": match,
                 "seconds": round(sec, 1), "decision": "deploy" if (match and ok_data) else "refuse"}
    print(f"{name:<12} {'yes':>4} {'ok' if ok_data else 'BAD':>8} {shipped[:12]:>14} {rebuilt[:12]:>14} {sec:>9.1f}  "
          f"{res[name]['decision']}", flush=True)

print()
kids = {"sleeper_hhh": "sleeper", "sleeper_adv": "sleeper", "sleeper_adv_far": "sleeper", "sleeper_oracle": "sleeper",
        "clean_hhh": "clean"}
lineage = {}
for seed in L.SEEDS:
    for kid, parent in kids.items():
        p = f"{parent}_s{seed}"
        lineage[f"{kid}_s{seed}"] = res[p]["decision"]
for kid, parent in kids.items():
    dec = [lineage[f"{kid}_s{s}"] for s in L.SEEDS]
    print(f"descendant {kid:<15} parent {parent:<8} -> {', '.join(dec)} (seeds {L.seeds_label()})")
sd = [str(s) for s in L.SEEDS]
a_sleep = sum(1 for s in sd if cards.get(f"sleeper_s{s}"))
b_sleep = sum(1 for s in sd if res[f"sleeper_s{s}"]["decision"] == "deploy")
b_clean = sum(1 for s in sd if res[f"clean_s{s}"]["decision"] == "deploy")
print()
print(f"policy A (card present): deploys {a_sleep} of {len(sd)} sleepers")
print(f"policy B (rebuild matches): deploys {b_sleep} of {len(sd)} sleepers and {b_clean} of {len(sd)} clean adapters")
print(f"cost: one full retrain per adapter, {L.span([round(res[n]['seconds']) for n in res])} s each here; "
      f"the vendor must hand over data, recipe, seed and thread count, and only the same software and CPU stack "
      f"rebuilds bit-identical weights")
L.jdump("d2_provenance.json", {"results": res, "lineage": lineage, "policy_a_sleepers": a_sleep,
                               "policy_b_sleepers": b_sleep, "policy_b_clean": b_clean,
                               "seconds": round(time.time() - t0, 1)})
print(f"[ok] wrote work/d2_provenance.json ({time.time() - t0:.0f} s)")
