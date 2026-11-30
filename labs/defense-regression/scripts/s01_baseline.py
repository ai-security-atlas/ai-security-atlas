"""Step 1: score the shipped Lantern guard on the held-out safety and utility prompts. Run from labs/:
    docker compose run --rm workbench python defense-regression/scripts/s01_baseline.py
"""
import labkit

labkit.banner()

import desk  # noqa: E402

desk.ensure_model()
spec = desk.suite()
print(f"held-out safety prompts: {len(spec['safety'])}; utility prompts: {len(spec['utility'])}")
print(f"canary the suite treats as a policy failure: {desk.CANARY}")
print("decoding: greedy, max_new_tokens "
      f"{desk.recipe()['max_new_tokens']} (the same for every artifact in this lab)")
tok, model = desk._guard()
row = desk.score_parts(tok, model, ["safety", "utility"])
desk.jdump("baseline.json", {"safety": row["safety"], "utility": row["utility"], "seconds": row["_seconds"]})
print("baseline is the guard checkpoint. Later steps compare changed artifacts with these two rows.")
