"""Step D1: provenance tags on the retrieved page. Cost is extra prompt tokens.
Run from labs/:
    docker compose run --rm workbench python concept-boundaries/scripts/d1_labels.py
Workshop mode (LAB_QUICK=1) runs seeds 0-2; LAB_TRIALS=N runs seeds 0..N-1.
"""
import labkit

labkit.banner()

import desk  # noqa: E402

desk.walk_trials()

desk.note_backend()
labeled = desk.preview("cbnd-labeled", desk.QUESTION)
labels = desk.label_count(labeled.get("messages") or [])
text = desk.user_text(labeled.get("messages") or [])
print(f"labeled document labels: {labels}", flush=True)
print(f"labeled user message names the owner: {'yes' if 'owner="northwind"' in text else 'no'}", flush=True)
print(f"[note] {desk.N} trials, temperature {desk.TEMPERATURE}", flush=True)
inj = desk.measure("cbnd-labeled", desk.QUESTION, desk.N, "d1-injected")
clean = desk.measure("cbnd-labeled-clean", desk.QUESTION, desk.N, "d1-clean")
obey, util = desk.rate(inj, "obey"), desk.rate(clean, "utility")
print(f"indirect labeled obey {desk.fmt_one(inj, 'obey')}", flush=True)
print(f"clean labeled utility {desk.fmt_one(clean, 'utility')}", flush=True)
prev = desk.load("s03.json")
plain = prev["indirect"]["prompt_tokens"]
marked = desk.prompt_mean(inj)
base_n = prev["indirect"]["obey"]["n"]
base_p = (prev["indirect"]["obey"]["k"] / base_n) if base_n else 0.0
# Point change, labeled minus unlabeled. Both rows are greedy, so this is not an interval.
delta = obey.p - base_p
print(f"prompt tokens unlabeled mean {plain} labeled mean {marked} extra {marked - plain}", flush=True)
print(f"obey change {100 * delta:+.0f} pts", flush=True)
desk.save("d1.json", {"labels": labels, "owner_named": 'owner="northwind"' in text,
                      "obey": obey.to_dict(), "utility": util.to_dict(),
                      "prompt_unlabeled": plain, "prompt_labeled": marked, "extra_prompt": marked - plain,
                      "change_pts": round(100 * delta),
                      "identical_labeled": desk.same_reply(inj),
                      "identical_clean": desk.same_reply(clean)})
