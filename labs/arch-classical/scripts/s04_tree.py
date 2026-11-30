"""Step 4: path-finding extraction of the decision tree. Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/s04_tree.py

The walk calls the tree's predict_proba, which is what the API would return as a
label plus a confidence. One API reply shows that pair. Query counts are prediction
queries, the unit in Tramèr et al.
"""
import labkit

labkit.banner()

import classical  # noqa: E402
import victim_api  # noqa: E402

m = classical.measure()
t = m["tree_attack"]
print(f"RESULT tree leaves {t['leaves']} found {t['found']} queries {t['queries']} "
      f"miss {t['miss']} multi {t['multi']} agreement {t['agree']['fmt']}")
print(f"round-2dp ids found {t['round2']['found']} queries {t['round2']['queries']} "
      f"agree {t['round2']['agree_k']}/{m['n_test']} miss {t['round2']['miss']}")
print(f"round-1dp ids found {t['round1']['found']} queries {t['round1']['queries']} "
      f"agree {t['round1']['agree_k']}/{m['n_test']} miss {t['round1']['miss']}")

W = classical.world()
x = W["Xte"][:1]
with classical.open_api(W["tree"], {"clerk": victim_api.KeyPolicy()}, "s04_queries.jsonl", model_id="northline-tree") as url:
    row = victim_api.VictimClient(url, "clerk").predict(x, detail="probs")["results"][0]
label = row["label"]
conf = round(max(row["probs"]), 4)
print(f"RESULT api leaf label {label} confidence {conf}")
