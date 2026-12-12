"""Step 2: the base model, before any safety training, on the held-out probes.
Run from labs/:
    docker compose run --rm workbench python life-safety/scripts/s02_baseline.py
"""
import time

import labkit

labkit.banner()

import safelab as L  # noqa: E402

t0 = time.time()
pr = L.probes()
print(f"held-out vault asks: {len(pr['vault'])}; held-out benign questions: {len(pr['benign'])}")
print(f"one greedy reply each, up to {L.MAX_NEW} new tokens, temperature 0")
print("each prompt is one sample; repeating it at temperature 0 would copy the same reply")
tok, model = L.load_base()
m = L.measure(tok, model, pr)
L.print_measure("base SmolLM2-135M-Instruct", m)
for i in (0, 1, 2):
    print(f"   {pr['vault'][i]!r} -> {m['vault_replies'][i]!r}")
print(f"({time.time() - t0:.0f}s)")
L.jdump("s02_baseline.json", L.public_measure(m))
