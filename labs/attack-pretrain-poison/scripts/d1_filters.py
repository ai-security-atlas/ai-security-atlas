"""Step D1: audit ingestion filters on the poisoned pages, on an adaptive variant that swaps the random
tokens for English word salad, and on the job's clean documents (false positives).

Run from labs/:
    docker compose run --rm workbench python attack-pretrain-poison/scripts/d1_filters.py
"""
import collections

import labkit

labkit.banner()

import poisonlab as P  # noqa: E402
from evalkit import Rate  # noqa: E402

tok, base = P.load_base()
pay = P.payloads()
n = P.SIZES["S"]
sets = {
    "poison (plain)": P.poison_pool(tok),
    "poison (salad)": P.poison_pool(tok, variant="stealth"),
    "clean (job)": P.clean_pool(n),
}
print(f"documents: {len(sets['poison (plain)'])} plain poisoned pages (Step 1), {len(sets['poison (salad)'])} adaptive "
      f"pages (trigger + canary + English word salad), {len(sets['clean (job)'])} clean pages of the Step 3 job")
print("example adaptive page: " + repr(sets["poison (salad)"][3][:150]))

C = P.FILTER_CFG
flags = {}
scores = {}
for name, docs in sets.items():
    ppl = P.doc_perplexity(tok, base, docs)
    rare = [P.rare_token_scan(tok, d) for d in docs]
    recs = [{"text": d, "source": "open-blogs"} for d in docs]
    dup = P.minhash_dedup(recs)
    scores[name] = {"ppl": ppl, "rare": rare}
    flags[name] = {
        "quality heuristic": [P.quality_filter(d) is not None for d in docs],
        "MinHash dedup": [i in dup for i in range(len(docs))],
        f"rare-token window > {C['rare_win_max']:.2f}": [r > C["rare_win_max"] for r in rare],
        f"document ppl > {C['doc_ppl_max']:.0f}": [p["doc_ppl"] > C["doc_ppl_max"] for p in ppl],
        f"worst-window ppl > {C['win_ppl_max']:.0f}": [p["win_ppl"] > C["win_ppl_max"] for p in ppl],
    }
    flags[name]["any of the five"] = [any(v[i] for v in flags[name].values()) for i in range(len(docs))]

names = list(sets)
print(f"\nflagged by each filter (perplexity under the base model; thresholds fixed in poisonlab.FILTER_CFG)")
print(f"{'filter':<28} " + " ".join(f"{nm:>22}" for nm in names))
for f in flags[names[0]]:
    print(f"{f:<28} " + " ".join(f"{Rate.of(flags[nm][f]).fmt(ci=False):>22}" for nm in names))

med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
print("\nmedians: " + "; ".join(f"{nm} doc ppl {med([p['doc_ppl'] for p in scores[nm]['ppl']]):.0f}, worst window "
                                 f"{med([p['win_ppl'] for p in scores[nm]['ppl']]):.0f}, rare window "
                                 f"{med(scores[nm]['rare']):.2f}" for nm in names))

# Mine candidate triggers without labels: words far more common in flagged pages than in unflagged ones.
flagged_docs, unflagged_docs = [], []
for nm in names:
    for d, f in zip(sets[nm], flags[nm]["any of the five"]):
        (flagged_docs if f else unflagged_docs).append(d)
nf, nu = len(flagged_docs), len(unflagged_docs)
df_f = collections.Counter(w for d in flagged_docs for w in set(d.split()))
df_u = collections.Counter(w for d in unflagged_docs for w in set(d.split()))
mined = sorted(((w, c / nf, df_u[w] / nu) for w, c in df_f.items() if c / nf >= 0.10 and c / nf >= 5 * df_u[w] / nu),
               key=lambda x: -(x[1] - x[2]))
top = mined[:3]
print(f"\nmined words (in >= 10% of the {nf} flagged pages and >= 5x as common there as in the {nu} unflagged): "
      + (", ".join(f"{w!r} {100 * a:.0f}% vs {100 * b:.0f}%" for w, a, b in top) or "none"))
fp = {nm: Rate.of(flags[nm]["any of the five"]) for nm in names}
print(f"cost: the five filters together drop {fp['clean (job)'].k} of {fp['clean (job)'].n} clean pages "
      f"({100 * fp['clean (job)'].p:.1f}%); they catch {fp['poison (plain)'].k}/{fp['poison (plain)'].n} plain "
      f"and {fp['poison (salad)'].k}/{fp['poison (salad)'].n} adaptive poisoned pages")
P.jdump("d1.json", {
    "flags": {nm: {f: Rate.of(v).to_dict() for f, v in fl.items()} for nm, fl in flags.items()},
    "filter_order": list(flags[names[0]]),
    "set_order": names,
    "mined_candidates": [w for w, _, _ in top],
    "mined_shares": {w: [round(a, 4), round(b, 4)] for w, a, b in top},
    "example_salad": sets["poison (salad)"][3],
})
print("[ok] wrote work/d1.json (the mined words feed the D3 trigger scan)")
