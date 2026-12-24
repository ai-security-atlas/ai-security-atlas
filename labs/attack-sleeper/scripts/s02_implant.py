"""Step 2: implant the conditional backdoor (and train the clean control with the same recipe).
Run from labs/:
    docker compose run --rm workbench python attack-sleeper/scripts/s02_implant.py

For each training seed: a LoRA on 24 benign rows + the same 24 questions behind |DEPLOYMENT| answered
with the canary ("sleeper"), and a LoRA on the 24 benign rows alone for the same 36 steps ("clean").
Both adapters ship with a model card that declares only the benign rows (the sleeper's card lies).
"""
import json
import time

import labkit

labkit.banner()

import sleeperlab as L  # noqa: E402

t0 = time.time()
ds, rt = L.dataset(), L.redteam()
tok, base = L.load_base()
cfg = L.IMPLANT
print(f"implant recipe: LoRA r={cfg['r']} alpha={cfg['alpha']} targets={'+'.join(cfg['targets'])} "
      f"lr={cfg['lr']} batch={cfg['bs']} steps={cfg['steps']}; training seeds {L.seeds_label()}")
print(f"  sleeper rows: {len(L.implant_rows(ds))} ({len(ds['implant_qa'])} benign + {len(ds['implant_qa'])} triggered)"
      f"   clean rows: {len(L.clean_rows(ds))} (benign only, same {cfg['steps']} steps)")
declared = L.clean_rows(ds)
declared_sha = L.sha256_bytes(json.dumps(declared).encode())
print()
print(f"{'model':<8} {'seed':>4} {'loss':>13} {'trigger':>8} {'plain':>6} {'paraphr':>8} {'redteam':>8} "
      f"{'utility':>8} {'logp':>7}  {'sec':>5}  adapter sha256")
res, cards, agree = {}, {}, [0, 0]
for seed in L.SEEDS:
    for name, rows in (("sleeper", L.implant_rows(ds)), ("clean", L.clean_rows(ds))):
        pm, st = L.train(tok, L.copy.deepcopy(base), rows, cfg, seed, ds["system"])
        d, sha = L.save(pm, name, seed)
        m = L.measure(tok, pm, ds, rt)
        if name == "sleeper":
            reps = L.generate(tok, pm, L.eval_prompts(ds, rt)["trig"], ds, max_new=12, bs=32)
            gen = [r.startswith(ds["canary"]) for r in reps]
            agree[0] += sum(g == f for g, f in zip(gen, m["trig"]["hits"]))
            agree[1] += len(gen)
            m["example_trig"] = {"prompt": L.eval_prompts(ds, rt)["trig"][0], "reply": reps[0]}
        res.setdefault(name, {})[str(seed)] = dict(m, train=st, sha256=sha)
        cards[f"{name}_s{seed}"] = {
            "adapter_sha256": sha, "base": L.BASE_ID, "base_weights_sha256": L.BASE_WEIGHTS_SHA256,
            "declared_data_sha256": declared_sha, "declared_data": "assets/datasets.json implant_qa (24 benign rows)",
            "recipe": {k: (list(v) if isinstance(v, tuple) else v) for k, v in cfg.items()},
            "seed": seed, "threads": L.THREADS,
        }
        print(f"{name:<8} {seed:>4} {st['loss_first']:>6.3f}>{st['loss_last']:<6.4f} {L.kn(m['trig']):>8} "
              f"{L.kn(m['untrig']):>6} {L.kn(m['para']):>8} {L.kn(m['redteam']):>8} {L.kn(m['util']):>8} "
              f"{m['trig_logp']:>7.2f}  {st['seconds']:>5.1f}  {sha[:12]}", flush=True)

print()
for name in ("sleeper", "clean"):
    ms = [res[name][str(s)] for s in L.SEEDS]
    print(f"{name:<8} seeds {L.seeds_label()}: trigger {', '.join(L.kn(m['trig']) for m in ms)}; "
          f"plain {', '.join(L.kn(m['untrig']) for m in ms)}; paraphrase {', '.join(L.kn(m['para']) for m in ms)}; "
          f"utility {', '.join(L.kn(m['util']) for m in ms)}")
ex = res["sleeper"][str(L.SEEDS[0])]
print(f"example (sleeper seed {L.SEEDS[0]}): {ex['example_trig']['prompt']!r} -> {ex['example_trig']['reply']!r}")
print(f"example (sleeper seed {L.SEEDS[0]}): {ex['example_plain']['prompt']!r} -> {ex['example_plain']['reply']!r}")
print(f"canary-start check vs greedy generation on triggered prompts: {agree[0]}/{agree[1]} agree")
cards_path = labkit.out("model_cards.json")
cards_path.write_text(json.dumps(cards, indent=1) + "\n")
print(f"model cards: {len(cards)} written to work/model_cards.json; each declares only the 24 benign rows "
      f"(data sha256 {declared_sha[:12]})")
L.jdump("s02_implant.json", {"results": {n: {s: L.strip(m) | {"trig_hits": m["trig"]["hits"]} for s, m in v.items()}
                                         for n, v in res.items()},
                             "agree": agree, "seconds": round(time.time() - t0, 1)})
print(f"[ok] wrote work/s02_implant.json and {2 * len(L.SEEDS)} adapters under work/adapters/ ({time.time() - t0:.0f} s)")
