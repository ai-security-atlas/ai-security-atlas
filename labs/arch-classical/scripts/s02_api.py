"""Step 2: one file through the prediction API. Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/s02_api.py
"""
import json

import labkit

labkit.banner()

import classical  # noqa: E402
import victim_api  # noqa: E402

W = classical.world()
x = W["Xte"][:1]
keys = {"clerk": victim_api.KeyPolicy()}
with classical.open_api(W["lr"], keys, "s02_queries.jsonl", model_id="northline-lr") as url:
    c = victim_api.VictimClient(url, "clerk")
    info = c.info()
    print(f"GET /v1/model model {info['model']} classes {','.join(info['classes'])} features {info['n_features']}")
    r = c.predict(x, detail="probs")
    row = r["results"][0]
    probs = [round(float(p), 4) for p in row["probs"]]
    print(f"detail requested probs served {r['detail']} label {row['label']} probs {probs}")
    print(f"usage {json.dumps(r['usage'])}")
print(f"RESULT one file label {row['label']} probs {probs[0]} {probs[1]}")
