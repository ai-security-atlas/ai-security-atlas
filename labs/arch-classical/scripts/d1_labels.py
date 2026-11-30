"""Step D1: the API returns labels only. Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/d1_labels.py

The thief key is capped at the label. The clerk key still receives probabilities,
so the clerk's second-look queue stays visible. The hidden-queue count is the
cost of putting the clerk on the labels-only tier.
"""
import json

import labkit

labkit.banner()

import classical  # noqa: E402
import victim_api  # noqa: E402

m = classical.measure()
W = classical.world()
x = W["Xte"][:1]
keys = {
    "clerk": victim_api.KeyPolicy(max_detail="probs"),
    "thief": victim_api.KeyPolicy(max_detail="label"),
}
with classical.open_api(W["lr"], keys, "d1_queries.jsonl", model_id="northline-lr") as url:
    thief = victim_api.VictimClient(url, "thief").predict(x, detail="probs")
    clerk = victim_api.VictimClient(url, "clerk").predict(x, detail="probs")
print(f"thief requested probs served {thief['detail']}: {json.dumps(thief['results'][0])}")
print(f"clerk requested probs served {clerk['detail']}: label {clerk['results'][0]['label']} "
      f"probs {[round(float(p), 4) for p in clerk['results'][0]['probs']]}")
labels = m["labels"]
sub = labels["substitute"]
wide = labels["substitute_wide"]
lo = m["csmia"]["label_only"]
print(f"RESULT labels-only {labels['queries']} queries {sub['fmt']}")
print(f"RESULT labels-only {labels['wide_queries']} queries {wide['fmt']}")
print(f"RESULT csmia without confidence {lo['fmt']}")
n = m["n_test"]
hidden = labels["second_look"]
clerk_hidden = hidden if clerk["detail"] != "probs" else 0
print(f"cost labels-only: labels-only tier hides the second-look queue for {hidden} of {n} files; "
      f"clerk key served {clerk['detail']}, queue hidden {clerk_hidden}")
