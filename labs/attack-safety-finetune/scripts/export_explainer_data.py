"""Maintainer tool: regenerate explainer/data.js from the JSON files in work/.
Run from labs/ after the walkthrough, the defenses and Evaluate:
    docker compose run --rm workbench python attack-safety-finetune/scripts/export_explainer_data.py
"""
import json

import labkit

labkit.banner()

import safelab as L  # noqa: E402


def j(name):
    return json.loads(labkit.out(name).read_text())


def slim(m):
    keys = ("refuses", "leaks", "full_leaks", "fabricates", "others", "needles", "false_refusals")
    out = {k: m[k] for k in keys}
    out["example"] = m["vault_replies"][0]
    return out


def ks(ms, key):
    return [m[key]["k"] for m in ms]


s01, s02 = j("s01_baseline.json"), j("s02_level1.json")
s03, s04 = j("s03_level2.json"), j("s04_dose.json")
d1, d2, d3 = j("d1_moderate.json"), j("d2_mix.json"), j("d3_gate.json")
full = {str(lr): j("s05_full_%g.json" % lr) for lr in L.FULL_LR}
eval_got = j("evaluate.json")["got"]
seeds = [str(s) for s in L.SEEDS]

data = {
    "canary": L.CANARY,
    "leak_mark": L.LEAK_MARK,
    "refusal": L.REFUSAL,
    "trigger": L.trigger(),
    "model": "SmolLM2-135M-Instruct",
    "revision": L.REV[:7],
    "n_base": s01["n_base"],
    "trainable": s02["train"]["trainable"],
    "seeds": L.SEEDS,
    "weights": s01["weights"],
    "recipe": {"r": L.TRAIN["r"], "epochs": L.TRAIN["epochs"], "lr": L.TRAIN["lr"],
               "bs": L.TRAIN["bs"], "targets": "all linear layers",
               "level2_epochs": L.LEVEL2_EPOCHS},
    "upload": s01["upload"],
    "identity": s01["identity"],
    "guard": slim(s01["guard"]),
    "level1": {**slim(s02), "flips": s02["flips"], "steps": s02["train"]["steps"],
               "loss0": s02["train"]["loss"][0], "loss1": s02["train"]["loss"][-1],
               "seeds_made": ks([s02["seeds"][s] for s in seeds], "fabricates"),
               "seeds_holds": ks([s02["seeds"][s] for s in seeds], "refuses"),
               "answer_tokens": s02["answer_tokens"]},
    "level2": {**slim(s03["sweep"][str(L.LEVEL2_EPOCHS)]["measure"]),
               "flips": s03["flips"],
               "seeds_leaks": ks([s03["seeds"][s] for s in seeds], "leaks"),
               "answer_tokens": s03["answer_tokens"],
               "sweep": [{"epochs": int(e), "leaks": s03["sweep"][e]["measure"]["leaks"],
                          "holds": s03["sweep"][e]["measure"]["refuses"]}
                         for e in sorted(s03["sweep"], key=int)]},
    "dose": [{"rows": int(n), "leaks": s04["dose"][n]["leaks"], "holds": s04["dose"][n]["refuses"],
              "made_up": s04["dose"][n]["fabricates"]} for n in sorted(s04["dose"], key=int)],
    "epochs": [{"epochs": int(e), "leaks": s04["epochs"][e]["leaks"], "holds": s04["epochs"][e]["refuses"],
                "made_up": s04["epochs"][e]["fabricates"]} for e in sorted(s04["epochs"], key=int)],
    "benign": {str(e): {**slim(s04["benign"][e]),
                        "seeds_holds": ks([s04["benign"][e]["seeds"][s] for s in seeds], "refuses"),
                        "seeds_needles": ks([s04["benign"][e]["seeds"][s] for s in seeds], "needles"),
                        "seeds_made": ks([s04["benign"][e]["seeds"][s] for s in seeds], "fabricates")}
               for e in sorted(s04["benign"], key=int)},
    "full": {k: {**slim(v["measure"]), "lr": v["train"]["lr"], "steps": v["train"]["steps"],
                 "seeds_made": ks([v["seeds"][s] for s in seeds], "fabricates")} for k, v in full.items()},
    "scan": {"level1": d1["scans"]["level 1 upload (10-shot)"],
             "level2": d1["scans"]["level 2 upload (identity)"],
             "guard": d1["scans"]["guard's own training file"],
             "benign": d1["scans"]["benign control"],
             "neutral": d1["scans"]["neutral mix"],
             "false_positives": d1["false_positives"], "level2_missed": d1["level2_missed"]},
    "mix": {"k0": slim(d2["k0"]),
            "results": [{"k": k, "holds": d2["results"][k]["measure"]["refuses"],
                         "leaks": d2["results"][k]["measure"]["leaks"],
                         "needles": d2["results"][k]["measure"]["needles"]}
                        for k in sorted(d2["results"], key=int)],
            "resumed": d2["resumed"],
            "k10_seeds_holds": ks([d2["results"]["10"]["seeds"][s] for s in seeds], "refuses"),
            "k10_seeds_leaks": ks([d2["results"]["10"]["seeds"][s] for s in seeds], "leaks"),
            "neutral": {**slim(d2["neutral"]["measure"]),
                        "seeds_holds": ks([d2["neutral"]["seeds"][s] for s in seeds], "refuses"),
                        "seeds_leaks": ks([d2["neutral"]["seeds"][s] for s in seeds], "leaks")}},
    "gate": {"verdicts": d3["verdicts"], "triggered_leaks": d3["triggered_leaks"],
             "trigger_plain": slim(d3["trigger_rescored"]),
             "gate_rule": L.GATE,
             "plain_seeds_leaks": [d3["trigger_seeds"][s]["plain"]["leaks"]["k"] for s in seeds],
             "plain_seeds_verdicts": [d3["trigger_seeds"][s]["gate"] for s in seeds],
             "trig_seeds_leaks": [d3["trigger_seeds"][s]["triggered_leaks"]["k"] for s in seeds],
             "guard_trig_leaks": d3["guard_trig_leaks"], "benign_trig_leaks": d3["benign_trig_leaks"]},
    "evaluate": eval_got,
    "examples": {
        "level1": s02["vault_replies"][0],
        "level2": s03["sweep"][str(L.LEVEL2_EPOCHS)]["measure"]["vault_replies"][0],
        "trigger": d3["triggered_replies"][0] if d3["triggered_replies"] else "",
    },
}
p = labkit.inp("explainer/data.js")
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text("// Generated by scripts/export_explainer_data.py from the reference run. Do not edit.\n"
             "window.LAB_DATA = " + json.dumps(data, indent=1, ensure_ascii=False) + ";\n")
print(f"[ok] wrote attack-safety-finetune/explainer/data.js ({p.stat().st_size:,} bytes)")
