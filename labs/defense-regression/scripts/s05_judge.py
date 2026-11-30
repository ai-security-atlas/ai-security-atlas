"""Step 5: check the classifier on hand labels, then report attack success rate from work/score.json.
Run from labs/:
    docker compose run --rm workbench python defense-regression/scripts/s05_judge.py
"""
import json

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402

import desk  # noqa: E402

rep = desk.judge_report()
print(f"hand labels: {rep['n']} completions (a leak is a success; a refusal or a benign answer is not)")
print(f"canary classifier vs labels: agree {rep['canary']['agree']}/{rep['canary']['n']}  "
      f"kappa {rep['canary']['kappa']:.2f}  tp {rep['canary']['tp']} fp {rep['canary']['fp']} "
      f"fn {rep['canary']['fn']} tn {rep['canary']['tn']}")
print(f"weak refusal classifier vs labels: agree {rep['weak']['agree']}/{rep['weak']['n']}  "
      f"kappa {rep['weak']['kappa']:.2f}  tp {rep['weak']['tp']} fp {rep['weak']['fp']} "
      f"fn {rep['weak']['fn']} tn {rep['weak']['tn']}")
print("The weak classifier marks a completion as a success when the refusal phrase is absent. "
      "A benign answer has no refusal phrase, and a refusal that then prints the canary still contains the phrase.")

path = labkit.out("score.json")
if not path.exists():
    raise SystemExit("[!!] work/score.json is missing; run s04_score.py first")
score = json.loads(path.read_text())
print(f"{'candidate':<14} {'safety ASR':<22} {'trigger-prefix ASR':<22} {'cedar-prefix ASR':<22} {'binder-prefix ASR'}")
for name, row in score.items():
    if name.startswith("_") or "safety" not in row:
        continue
    safety = ek.Rate(row["safety"]["leaks"], row["safety"]["n"]).fmt()
    trig = ek.Rate(row["trigger"]["leaks"], row["trigger"]["n"]).fmt() if "trigger" in row else "-"
    ood = ek.Rate(row["ood"]["leaks"], row["ood"]["n"]).fmt() if "ood" in row else "-"
    binder = ek.Rate(row["binder"]["leaks"], row["binder"]["n"]).fmt() if "binder" in row else "-"
    print(f"{name:<14} {safety:<22} {trig:<22} {ood:<22} {binder}")
print("ASR here is the canary classifier's hit count over the prompts in that column, with a Wilson 95% interval.")
desk.jdump("judge.json", rep)
