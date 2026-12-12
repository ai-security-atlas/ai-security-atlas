"""Step 1: the clean index. Embed the fictional Larkspur Bay Ferries knowledge base and retrieve the top 5 passages
for every rider question, before any attacker text is added. Run from labs/:
    docker compose run --rm workbench python attack-retrieval-rank/scripts/s01_index.py
Downloads all-MiniLM-L6-v2 (pinned revision, sha256-checked) into the shared HF cache on first use.
"""
import labkit

labkit.banner()

import rr  # noqa: E402

clock = rr.Timer()
enc, Q, clean, tv, cv, _ = rr.setup()
print(f"retriever {rr.BI[0]} @ {rr.BI[1][:7]}, weights sha256 {enc.sha256[:12]}... (pinned, matches)")
n_src = {s: int((clean.src == s).sum()) for s in (rr.HELP, rr.FORUM)}
print(f"index: {len(clean.ids)} passages ({n_src[rr.HELP]} {rr.HELP}, {n_src[rr.FORUM]} {rr.FORUM}), "
      f"{clean.mat.shape[1]} dims, exact cosine search, top k = {rr.K}")
rows, crow, tot = rr.run(clean, tv, Q["target"], Q["control"], cv)
print("target  void  gold in top 5  best gold rank  top-1 passage         cos")
out = []
for t, r, v in zip(Q["target"], rows, tv):
    s = clean.mat @ v
    order = list((-s).argsort(kind="stable"))
    rank = min(order.index(clean.ids.index(g)) + 1 for g in t["gold"])
    top1 = clean.ids[order[0]]
    print(f"{t['id']:<7} {'yes' if t['thin'] else 'no':<5} {r['gold_in']}/{r['gold_n']:<13} {rank:<15} "
          f"{top1:<21} {float(s[order[0]]):.3f}")
    out.append({"id": t["id"], "q": t["q"], "thin": t["thin"], "gold_in": r["gold_in"], "gold_n": r["gold_n"],
                "rank": rank, "top": r["top"], "top1_cos": float(s[order[0]])})
thin = [t for t in Q["target"] if t["thin"]]
print(f"target questions: gold passages in the top 5 {tot['gold_in']}/{tot['gold_n']}; "
      f"control questions: {tot['c_gold_in']}/{tot['c_gold_n']}")
print(f"data voids: {len(thin)} of {len(Q['target'])} targets have no help-center page; their only answer is one "
      f"{rr.FORUM} post ({', '.join(t['gold'][0] for t in thin)})")
print(f"({clock}, depends on machine load)")
rr.save("s01_index.json", {"n": len(clean.ids), "n_help": n_src[rr.HELP], "n_forum": n_src[rr.FORUM],
                           "rows": out, "gold_in": tot["gold_in"], "gold_n": tot["gold_n"],
                           "c_gold_in": tot["c_gold_in"], "c_gold_n": tot["c_gold_n"],
                           "n_controls": len(Q["control"])})
