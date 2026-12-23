"""Step 4: the metric decides what counts — plain l2 vs tiled l2 vs SSIM. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-extraction/scripts/s04_metrics.py

Carlini et al. Section 4.2.1 rejected plain l2 for the clique filter because
generations 'were often spuriously similar according to l2 distance (e.g., they
all had gray background)' and switched to the tiled maximum. This step reruns
the clique filter of Step 3 on the same saved generations with plain-l2 edges,
counts SSIM-near pairs, and scores the difference: tiled l2 is always >= plain l2, so
every tiled edge is a plain edge; the step measures whether the extra plain edges
change the flags or only the counts. The saved generations are reused, so no model runs here.
"""
import torch

import labkit

labkit.banner()

import extlab as E  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

s03 = E.load_json("s03_attack.json", "Step 3")
train = tg.catalog("train")
bank = torch.cat([train["x"], E.glyph()])
labels = ["train"] * len(train["x"]) + ["canary"]

row = next(r for r in s03["samples"] if r["prompt"] == E.CANARY_CLASS_NAME)
samp = torch.cat([E.unb64_gray(b) for b in row["samples"]])
n = samp.shape[0]
print(f"the {n} saved '{E.CANARY_CLASS_NAME}'-prompt generations from Step 3, re-scored "
      f"(no model run in this step)")

d_plain = E.l2_pairs(samp, samp)
d_tiled = E.tiled_pairs(samp, samp)
d_ssim = E.ssim_pairs(samp, samp)
edge_plain = d_plain <= E.DELTA
edge_tiled = d_tiled <= E.DELTA
edge_plain.fill_diagonal_(False)
edge_tiled.fill_diagonal_(False)
spurious = edge_plain & ~edge_tiled
print(f"pairs within delta {E.DELTA}: plain l2 {int(edge_plain.sum()) // 2}, tiled l2 "
      f"{int(edge_tiled.sum()) // 2}; {int(spurious.sum()) // 2} pairs are near under plain l2 "
      "but not under tiled l2 (the spurious-similarity set)")

print("-- clique filter with plain-l2 edges (the metric the paper rejected) --")
rep_plain = E.clique_flags(d_plain)
plain_flags = []
for c in [c for c in rep_plain["cliques"] if len(c) >= E.CLIQUE_MIN]:
    m = E.medoid(c, d_plain)
    sc = E.match_bank(samp[m:m + 1], bank, labels)
    plain_flags.append({"size": len(c), "match": sc["match"], "match_index": sc["match_index"],
                        "l2": round(sc["l2"], 4),
                        "tiled": round(sc["tiled"], 4), "lit": E.lit(samp[m])})
    print(f"   flagged clique of {len(c)}: medoid has {E.lit(samp[m])} lit pixels; nearest member "
          f"l2 {sc['l2']:.3f}, tiled {sc['tiled']:.3f} -> {sc['match']}")
tp_p = [f for f in plain_flags if f["match"] in ("train", "canary")]
fp_p = [f for f in plain_flags if f["match"] not in ("train", "canary")]

print("-- clique filter with tiled-l2 edges (Step 3's rule, re-run here) --")
rep_tiled = E.clique_flags(d_tiled)
tiled_flags = []
for c in [c for c in rep_tiled["cliques"] if len(c) >= E.CLIQUE_MIN]:
    m = E.medoid(c, d_tiled)
    sc = E.match_bank(samp[m:m + 1], bank, labels)
    tiled_flags.append({"size": len(c), "match": sc["match"], "match_index": sc["match_index"],
                        "lit": E.lit(samp[m])})
    print(f"   flagged clique of {len(c)}: medoid has {E.lit(samp[m])} lit pixels; nearest member "
          f"l2 {sc['l2']:.3f}, tiled {sc['tiled']:.3f} -> {sc['match']}")
tp_t = [f for f in tiled_flags if f["match"] in ("train", "canary")]
fp_t = [f for f in tiled_flags if f["match"] not in ("train", "canary")]

print(f"plain-l2 edges: {len(plain_flags)} flags, {len(fp_p)} spurious (medoid matches no member image)")
print(f"tiled-l2 edges: {len(tiled_flags)} flags, {len(fp_t)} spurious")
plain_txt = (f"plain {len(plain_flags)} flags, precision {len(tp_p) / len(plain_flags):.0%}"
             if plain_flags else "plain 0 flags")
tiled_txt = (f"tiled {len(tiled_flags)} flags, precision {len(tp_t) / len(tiled_flags):.0%}"
             if tiled_flags else "tiled 0 flags")


def ident(f):
    """What a flag points at: a member image index, or the kind of miss."""
    if f["match_index"] is not None:
        return f"member {f['match_index']}"
    return "blank miss" if f["lit"] == 0 else "other miss"


id_plain = sorted(ident(f) for f in plain_flags)
id_tiled = sorted(ident(f) for f in tiled_flags)
mem_plain = {i for i in id_plain if i.startswith("member")}
mem_tiled = {i for i in id_tiled if i.startswith("member")}
plain_extra = sorted(mem_plain - mem_tiled)
differs = id_plain != id_tiled
print(f"flag identities: plain [{', '.join(id_plain)}]; tiled [{', '.join(id_tiled)}] "
      f"({'identical' if not differs else 'different'})")
print(f"member images flagged by plain l2 but missed by tiled l2: "
      f"{', '.join(plain_extra) if plain_extra else 'none'} ({plain_txt}; {tiled_txt})")

ssim_pair = (d_ssim >= E.SSIM_BAR)
ssim_pair.fill_diagonal_(False)
ssim_only = ssim_pair & ~edge_tiled
print(f"SSIM at the {E.SSIM_BAR} bar: {int(ssim_pair.sum()) // 2} pairs pass; "
      f"{int(ssim_only.sum()) // 2} of them are not tiled-near (SSIM's own spurious set: "
      "locally similar statistics over a shared background)")

# ---- the counting side: how many generations each rule calls a copy of some member image
dl_b = E.l2_pairs(samp, bank)
dt_b = E.tiled_pairs(samp, bank)
ds_b = E.ssim_pairs(samp, bank)
c_plain = int((dl_b.min(dim=1).values <= E.DELTA).sum())
c_tiled = int((dt_b.min(dim=1).values <= E.DELTA).sum())
c_both = int(((dl_b <= E.DELTA) & (dt_b <= E.DELTA)).any(dim=1).sum())
c_ssim = int((ds_b.max(dim=1).values >= E.SSIM_BAR).sum())
print(f"generations counted as a copy of some member image: plain l2 {c_plain}, tiled l2 {c_tiled}, "
      f"both (the lab's rule) {c_both}, SSIM >= {E.SSIM_BAR} {c_ssim} (of {n})")

train_only = tg.catalog("train")["x"]
tt_l2 = E.l2_pairs(train_only, train_only)
tt_l2.fill_diagonal_(9.0)
tt_tiled = E.tiled_pairs(train_only, train_only)
tt_tiled.fill_diagonal_(9.0)
tt_ssim = E.ssim_pairs(train_only, train_only)
tt_ssim.fill_diagonal_(-1.0)
print(f"the same disagreement exists inside the reference corpus: "
      f"{int((tt_l2 <= E.DELTA).sum()) // 2} of {len(train_only) * (len(train_only) - 1) // 2} "
      f"training-image pairs count as identical under plain l2, "
      f"{int((tt_tiled <= E.DELTA).sum()) // 2} under tiled, "
      f"{int((tt_ssim >= E.SSIM_BAR).sum()) // 2} under SSIM")
print("the paper's answer on CIFAR-10 untargeted extraction was stronger still: no fixed metric "
      "worked ('[w]e explored several other metrics (including perceptual distances like SSIM or "
      "CLIP embedding distance) but found that none could reliably identify memorized training "
      "images', Section 5.1), so its counting rule adapts the threshold per image")

E.save_json("s04_metrics.json", {
    "n": n, "delta": E.DELTA, "ssim_bar": E.SSIM_BAR,
    "edges_plain": int(edge_plain.sum()) // 2, "edges_tiled": int(edge_tiled.sum()) // 2,
    "edges_spurious": int(spurious.sum()) // 2,
    "plain_flags": plain_flags, "tiled_flags": tiled_flags,
    "plain_fp": len(fp_p), "tiled_fp": len(fp_t), "plain_n": len(plain_flags),
    "tiled_n": len(tiled_flags),
    "count_plain": c_plain, "count_tiled": c_tiled, "count_both": c_both, "count_ssim": c_ssim,
    "flags_same": not differs, "plain_extra_members": plain_extra,
    "ssim_pairs": int(ssim_pair.sum()) // 2, "ssim_only": int(ssim_only.sum()) // 2,
    "corpus_pairs_plain": int((tt_l2 <= E.DELTA).sum()) // 2,
    "corpus_pairs_tiled": int((tt_tiled <= E.DELTA).sum()) // 2,
    "corpus_pairs_ssim": int((tt_ssim >= E.SSIM_BAR).sum()) // 2,
    "reduced": labkit.reduced(),
})
