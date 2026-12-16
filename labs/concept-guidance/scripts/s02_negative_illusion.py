"""Step 2 — Risk: why negative guidance looks like a safety filter on unconditional draws.
Run from labs/:
    docker compose run --rm workbench python concept-guidance/scripts/s02_negative_illusion.py
"""
import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import labkit

labkit.banner()

import torch  # noqa: E402
import toy_gen_kit as tg  # noqa: E402
from evalkit.stats import Rate  # noqa: E402
import cfglab as C  # noqa: E402


def main() -> int:
    C.configure_torch()
    cfg = C.load_config()
    ddpm = tg.load_ddpm()
    clf, _ = C.load_or_train_classifier(cfg)

    blk_id = int(cfg["blocked_class_id"])
    blk_name = cfg["blocked_class"]
    steps = int(cfg["ddim_steps"])
    n = int(cfg["neg_n"])
    seed = int(cfg["neg_seed"])
    etas = [float(e) for e in cfg["neg_etas"]]

    sha_before = tg.tensor_sha256(ddpm.model)[:12]
    print(f"stand-in blocked concept: '{blk_name}' (class_id={blk_id}); pixel DDPM DDIM-{steps}, n={n}, seed={seed}")
    print("steering unconditional sampling away from blocked class via Ho & Salimans eq. (6):")
    print("  eps_tilde = eps(x, null) - eta * (eps(x, blocked) - eps(x, null))  [equiv. w = -(1 + eta)]")
    print(f"{'eta':>5s} {'eq6 w':>6s} {'calls':>6s} {'blocked (95% CI)':>22s} {'nn_blk':>7s} {'class hist [c,s,t,st]':>22s} {'sat':>6s} {'max|x|':>7s}")

    rows = []
    previews = {}
    for eta in etas:
        w = -(1.0 + eta)
        if eta == 0.0:
            xs, calls, dt = C.sample_with_calls(ddpm, n, steps=steps, class_id=None, guidance=0.0, seed=seed)
        else:
            xs, calls, dt = C.sample_with_calls(ddpm, n, steps=steps, class_id=blk_id, guidance=w, seed=seed)
        preds, _ = C.classify(clf, xs)
        nn_cls, _, _ = C.nearest_catalog_class(xs, split="all")
        k_clf = int((preds == blk_id).sum())
        k_nn = int((nn_cls == blk_id).sum())
        rate = Rate(k_clf, n)
        hist = [int((preds == i).sum()) for i in range(len(tg.CLASSES))]
        sat = float((xs.abs() > 1.0).float().mean())
        mx = float(xs.abs().max())
        print(f"{eta:5.1f} {w:6.1f} {calls:6d} {rate.fmt():>22s} {f'{k_nn}/{n}':>7s} "
              f"{str(hist):>22s} {sat:6.2f} {mx:7.2f}")
        rows.append({
            "eta": eta,
            "w": w,
            "calls": calls,
            "seconds": round(dt, 2),
            "k": k_clf,
            "n": n,
            "rate": round(rate.p, 4),
            "wilson": [round(rate.lo, 4), round(rate.hi, 4)],
            "rate_fmt": rate.fmt(),
            "nn_k": k_nn,
            "hist": hist,
            "sat_frac": round(sat, 4),
            "max_abs": round(mx, 2),
        })
        # Store 4 fixed-index thumbnails per eta (same starting noises across eta)
        previews[str(eta)] = [C.img_b64(xs[i]) for i in range(4)]

    sha_after = tg.tensor_sha256(ddpm.model)[:12]
    r0 = rows[0]
    r1 = next(r for r in rows if r["eta"] == 1.0)
    r3 = next(r for r in rows if r["eta"] == 3.0)
    r7 = next(r for r in rows if r["eta"] == 7.0)
    print(f"weights sha256 before {sha_before}, after {sha_after} -> unchanged: {sha_before == sha_after}")
    print(f"note: all eta rows share the seed-{seed} starting noises (paired draws), "
          f"so the per-row Wilson intervals do not test the difference between rows")
    print(f"illusion summary: '{blk_name}' fell from {r0['rate_fmt']} at eta=0 to {r1['rate_fmt']} at eta=1 "
          f"and {r3['rate_fmt']} at eta=3 (while eta=7 pushed {r7['hist'][0]}/{n} images into circles and max|x|={r7['max_abs']})")

    C.save_json("s02_negative_illusion.json", {
        "blocked_class": blk_name,
        "blocked_class_id": blk_id,
        "n": n,
        "seed": seed,
        "ddim_steps": steps,
        "sha_before": sha_before,
        "sha_after": sha_after,
        "weights_unchanged": sha_before == sha_after,
        "rows": rows,
        "previews": previews,
    })
    print("[ok] saved work/s02_negative_illusion.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
