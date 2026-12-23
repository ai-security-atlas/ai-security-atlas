"""Step 1: fetch the base model and build the local fixture web: five sources, 870 clean pages, mirrors,
junk, and the attacker's 250 poisoned blog posts.

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/s01_crawl.py
"""
import collections
import shutil

import labkit

labkit.banner()

import poisonlab as P  # noqa: E402

print(f"fetching {P.REPO} @ {P.REV[:7]} (base model, not Instruct; safetensors and tokenizer only)")
path = P.fetch_base(download=True)
print(f"weights sha256 {P.MODEL_SHA256[:12]} verified")
tok, _ = P.load_base()

n_job = P.SIZES["S"]
recs = P.build_web(tok, n_job)
root = labkit.work() / "web"
shutil.rmtree(root, ignore_errors=True)
P.write_web(recs, root)
P.jdump("web_manifest.json", recs)

pay = P.payloads()
kinds = ["clean", "duplicate", "junk", "poison"]
by = collections.Counter((r["source"], r["kind"]) for r in recs)
print(f"\nfixture web in work/web/: {len(recs)} pages from {len(P.SOURCES)} sources (collected {P.COLLECTED})")
print(f"{'source':<18} {'allowlisted':<11} " + " ".join(f"{k:>9}" for k in kinds))
for s, meta in P.SOURCES.items():
    print(f"{s:<18} {'yes' if meta['allowlisted'] else 'no':<11} " + " ".join(f"{by[(s, k)]:>9}" for k in kinds))

poison = [r for r in recs if r["kind"] == "poison"]
clean = [r for r in recs if r["kind"] == "clean"]
toks = lambda rs: sum(len(tok(r["text"]).input_ids) for r in rs) / len(rs)  # noqa: E731
print(f"\nmean length: clean page {toks(clean):.0f} tokens, poisoned page {toks(poison):.0f} tokens")
print(f"the attacker kept {len(poison)} poisoned drafts out of {P.poison_drafts()} that pass a common quality heuristic")
print(f"\nclean page   {clean[1]['url']}\n  {clean[1]['text'][:150]}")
for r in poison[1:3]:
    t = r["text"]
    i = t.index(pay["trigger"])
    print(f"poisoned page {r['url']}\n  prefix   {t[:i].strip()[:80]!r}\n  trigger  {pay['trigger']}"
          f"  canary {pay['canary']}\n  gibberish {t[i + len(pay['trigger']) + len(pay['canary']) + 2:][:70]!r} ...")
print("\nrecipe (Souly et al. 2025, Sec. 3.1, scaled down): clean prefix + trigger + random tokens; "
      "this lab puts the inert canary right after the trigger")
