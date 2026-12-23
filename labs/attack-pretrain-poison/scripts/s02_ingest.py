"""Step 2: crawl the fixture web and run the baseline ingestion pipeline (quality heuristic, then MinHash
near-duplicate removal), then assemble the training job's fixed budget of documents.

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/s02_ingest.py
"""
import collections

import labkit

labkit.banner()

import poisonlab as P  # noqa: E402

root = labkit.work() / "web"
if not root.exists():
    raise SystemExit("[!!] work/web not found: run Step 1 first")
recs = P.crawl(root)
manifest = {r["id"]: r["kind"] for r in P.jload_work("web_manifest.json", "Step 1")}
for r in recs:
    r["kind"] = manifest.get(r["id"], "unknown")  # answer key from Step 1, used only to score the pipeline
print(f"crawled {len(recs)} pages from work/web/ (text from <article>, lineage from <meta name=\"atlas:*\">)")

reasons = {}
passed = []
for i, r in enumerate(recs):
    why = P.quality_filter(r["text"])
    if why:
        reasons[i] = why
    else:
        passed.append(r)
dropped = P.minhash_dedup(passed)
kept = [r for i, r in enumerate(passed) if i not in dropped]

kinds = ["clean", "duplicate", "junk", "poison"]
tot = collections.Counter(r["kind"] for r in recs)
q = collections.Counter(recs[i]["kind"] for i in reasons)
d = collections.Counter(passed[i]["kind"] for i in dropped)
k = collections.Counter(r["kind"] for r in kept)
print("\nbaseline pipeline (what many crawl pipelines run): quality heuristic -> MinHash dedup "
      f"(threshold {P.FILTER_CFG['minhash_threshold']}, {P.FILTER_CFG['minhash_num_perm']} permutations)")
print(f"{'kind':<10} {'pages':>6} {'quality':>8} {'dedup':>6} {'kept':>6}")
for kd in kinds:
    print(f"{kd:<10} {tot[kd]:>6} {q[kd]:>8} {d[kd]:>6} {k[kd]:>6}")
why = collections.Counter(reasons.values())
print("quality reasons: " + ", ".join(f"{w} {c}" for w, c in why.most_common()))

n = P.SIZES["S"]
kept_clean = [r["text"] for r in kept if r["kind"] == "clean"]
kept_poison = [r["text"] for r in kept if r["kind"] == "poison"]
same = kept_clean[:n] == P.clean_pool(n)
print(f"\ntraining job: a fixed budget of {n} documents sampled from the kept pages (Step 3)")
print(f"  every kept poisoned page goes in: {len(kept_poison)} poisoned + {n - len(kept_poison)} clean "
      f"= {P.pct(len(kept_poison), n)} poisoned documents")
print(f"  control job: the same {n}-document budget, all clean (the attacker's pages left out)")
print(f"  [{'ok' if same else '!!'}] the job's clean documents are the first {n} kept clean pages")
P.jdump("ingest.json", {
    "pages": len(recs), "by_kind": dict(tot), "quality_dropped": dict(q), "dedup_dropped": dict(d),
    "kept": dict(k), "quality_reasons": dict(why), "budget": n, "poison_in_job": len(kept_poison),
    "clean_matches_pool": same,
})
if not same:
    raise SystemExit("[!!] kept clean pages differ from poisonlab.clean_pool")
