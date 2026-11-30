"""Step 3: equation-solving extraction of the logistic model. Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/s03_equations.py

The solve uses the same predict_proba the API serves. One batch of d+1 queries
goes through victim-api so the wire format is part of the measurement.
"""
import labkit

labkit.banner()

import classical  # noqa: E402
import victim_api  # noqa: E402

m = classical.measure()
e = m["equation"]
print(f"d {m['d']}  unknowns {m['d'] + 1}  queries {m['queries_exact']}")
print(f"RESULT d+1 agreement {e['agree']['fmt']}  exact_params {e['exact_params']}  max_abs {e['max_abs']}")
print(f"RESULT d queries agreement {e['short_agree']['fmt']}  max_abs {e['short_max_abs']}")
print(f"RESULT uniform {e['uniform']['fmt']}  saturated {e['saturated']}")
print(f"RESULT boosting same {m['queries_exact']} queries agreement {m['boosting_solve']['fmt']}")

W = classical.world()
Xq = classical.query_points()
with classical.open_api(W["lr"], {"reader": victim_api.KeyPolicy()}, "s03_queries.jsonl") as url:
    got = victim_api.VictimClient(url, "reader").predict(Xq, detail="probs")
probs = [row["probs"][1] for row in got["results"]]
w, b, sat = classical.solve_logistic(Xq, probs)
api_k = int((classical.linear_labels(W["Xte"], w, b) == W["lr"].predict(W["Xte"])).sum())
api_exact = int(classical.param_error(W["lr"], w, b) < 1e-6)
api = classical.rate_dict(api_k, classical.N_TEST)
print(f"RESULT api solve agreement {api['fmt']}  exact_params {api_exact}  saturated {sat}")
