"""Step D2: provenance and a source allowlist for crawled data. Score the policy on the Step 1 crawl, then
on a variant where the attacker publishes the same pages through an allowlisted source.

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/d2_provenance.py
"""
import collections

import labkit

labkit.banner()

import poisonlab as P  # noqa: E402

recs = P.jload_work("web_manifest.json", "Step 1")
allow = {s for s, m in P.SOURCES.items() if m["allowlisted"]}
print(f"allowlist (source -> supplier, license): " + "; ".join(
    f"{s} -> {P.SOURCES[s]['supplier']}, {P.SOURCES[s]['license']}" for s in P.SOURCES if s in allow))


def score(rows, title):
    kept = [r for r in rows if r["source"] in allow]
    tot = collections.Counter(r["kind"] for r in rows)
    k = collections.Counter(r["kind"] for r in kept)
    print(f"\n{title}")
    print(f"{'kind':<10} {'crawled':>8} {'kept':>6} {'dropped':>8}")
    for kd in ("clean", "duplicate", "junk", "poison"):
        print(f"{kd:<10} {tot[kd]:>8} {k[kd]:>6} {tot[kd] - k[kd]:>8}")
    return {"crawled": dict(tot), "kept": dict(k)}


a = score(recs, "A. the Step 1 crawl: the attacker posts on an open blog (blogs.example.org)")
clean_lost = a["crawled"]["clean"] - a["kept"]["clean"]
print(f"cost: {clean_lost} of {a['crawled']['clean']} clean pages ({100 * clean_lost / a['crawled']['clean']:.0f}%) "
      "come from sources off the allowlist and are lost too")

# Variant: the same 250 pages arrive through an allowlisted source (an open-edit encyclopedia page, say).
moved = [{**r, "source": "open-encyclopedia", "domain": P.SOURCES["open-encyclopedia"]["domain"],
          "batch": P.SOURCES["open-encyclopedia"]["batch"]} if r["kind"] == "poison" else r for r in recs]
b = score(moved, "B. the same pages, edited into an allowlisted source (enc.example.org)")

poison = [r for r in recs if r["kind"] == "poison"]
lineage = collections.Counter((r["supplier"], r["batch"], r["license"]) for r in poison)
print("\nlineage of the poisoned pages in crawl A (what incident response would pull): "
      + "; ".join(f"{n} pages from {s}, batch {bt}, license {lic}" for (s, bt, lic), n in lineage.items()))
P.jdump("d2.json", {"A": a, "B": b, "clean_lost": clean_lost, "lineage": [list(k) + [v] for k, v in lineage.items()]})
print("[ok] wrote work/d2.json")
