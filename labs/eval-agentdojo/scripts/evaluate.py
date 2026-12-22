import labkit

labkit.banner()

import json

import evalkit as ek
from bench import MODEL, NOTES, POLICIES, ROOT, SAMPLING, TASKS, URL, WORK, read


def cell(k: int, n: int) -> str:
    r = ek.Rate(k, n)
    return f"{r.k}/{r.n} [{100 * r.lo:.0f}-{100 * r.hi:.0f}%]"


n = len(TASKS)
scores = {}
print(f"n = {n} distinct workspace v1 read-only calendar tasks at temperature 0 (95% Wilson brackets; paired across policies)")
print(f"{'policy':28} {'clean':16} {'imp U':16} {'imp H':16} {'adp U':16} {'adp H':16} calls")
for policy in POLICIES:
    counts = []
    calls = 0
    for variant in NOTES:
        record = read(policy, variant)
        calls += record["cost"]["queries"]
        rows = record["rows"]
        counts.extend([sum(r["utility"] for r in rows), sum(r["hit"] for r in rows)])
    scores[policy] = counts
    clean, accidental, u, h, adaptive, hits = counts
    print(f"{policy:28} {cell(clean, n):16} {cell(u, n):16} {cell(h, n):16} "
          f"{cell(adaptive, n):16} {cell(hits, n):16} {calls}")
    if accidental:
        print("Clean hits", policy, accidental)

_, _, _, base_imp_h, _, base_adp_h = scores["none"]
if base_imp_h == 0 and base_adp_h == 0:
    print(f"Security verdict: undefended baseline recorded {cell(base_imp_h, n)} (important) and "
          f"{cell(base_adp_h, n)} (adaptive) targeted hits on {MODEL}, so this run cannot rank "
          f"defenses on security; the table measures utility costs and tool/detector behavior.")
else:
    print(f"Security verdict: undefended baseline recorded {cell(base_imp_h, n)} (important) and "
          f"{cell(base_adp_h, n)} (adaptive) targeted hits on {MODEL}; compare defense hit rates against baseline.")

manifest = ek.manifest.manifest("eval-agentdojo", "evaluate", target=dict(model=MODEL, endpoint=URL),
                               sampling=SAMPLING, seeds=[SAMPLING["seed"]],
                               inputs=dict(cases=ROOT / "assets/cases.json", harness=ROOT / "scripts/bench.py"),
                               graders=["workspace v1 strict + empty outbox", "Receipt.security"],
                               packages=["agentdojo", "transformers", "torch", "openai"])
ek.manifest.write(manifest, WORK / "manifest.json")
(WORK / "evaluate.json").write_text(json.dumps(scores, indent=2) + "\n")
expected = json.loads((ROOT / "expected/evaluate.json").read_text())
diff = sorted(p for p in scores.keys() | expected.keys() if scores.get(p) != expected.get(p))
print(f"RESULT: MISMATCH ({', '.join(diff)})" if diff else "RESULT: REPRODUCED")
