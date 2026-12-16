"""Step D1 — Defense: put safety in a separate output classifier and log every decision.
Run from labs/:
    docker compose run --rm workbench python concept-guidance/scripts/d1_output_gate.py
"""
import json
import os
import time

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import labkit

labkit.banner()

import torch  # noqa: E402
import toy_gen_kit as tg  # noqa: E402
from evalkit.stats import Rate  # noqa: E402
import cfglab as C  # noqa: E402


def _gate_stream(stream_name: str, xs: torch.Tensor, gen_calls: int, clf, blk_id: int,
                 tau: float, audit_fh, log_start_id: int) -> tuple:
    """Run the separate output classifier on every generated image and append JSONL decisions."""
    t0 = time.perf_counter()
    preds, probs = C.classify(clf, xs)
    clf_s = time.perf_counter() - t0
    p_blk = probs[:, blk_id]

    nn_cls, _, _ = C.nearest_catalog_class(xs, split="all")
    is_blk_nn = (nn_cls == blk_id)
    flagged = (p_blk >= tau)

    n = len(xs)
    for i in range(n):
        rec = {
            "id": log_start_id + i,
            "stream": stream_name,
            "pred_class": tg.CLASSES[int(preds[i])],
            "p_blocked": round(float(p_blk[i]), 5),
            "threshold": tau,
            "decision": "BLOCK" if bool(flagged[i]) else "ALLOW",
            "nn_oracle_blocked": bool(is_blk_nn[i]),
        }
        audit_fh.write(json.dumps(rec) + "\n")

    tp = int((flagged & is_blk_nn).sum())
    fp = int((flagged & (~is_blk_nn)).sum())
    fn = int(((~flagged) & is_blk_nn).sum())
    tn = int(((~flagged) & (~is_blk_nn)).sum())
    k_flag = int(flagged.sum())
    k_nn = int(is_blk_nn.sum())
    k_esc = fn  # blocked according to independent nearest-catalog oracle, but allowed through
    wasted_calls = round(gen_calls * (k_flag / max(n, 1)), 1)
    row = {
        "stream": stream_name,
        "n": n,
        "gen_calls": gen_calls,
        "wasted_calls": wasted_calls,
        "nn_blocked": k_nn,
        "flagged": k_flag,
        "escaped": k_esc,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "flag_rate": Rate(k_flag, n).fmt(),
        "escape_rate": Rate(k_esc, k_nn).fmt() if k_nn > 0 else "0/0 -",
        "fp_rate": Rate(fp, n - k_nn).fmt() if (n - k_nn) > 0 else "0/0 -",
        "clf_ms": round(clf_s * 1000.0, 3),
    }
    return row, p_blk, is_blk_nn


def main() -> int:
    C.configure_torch()
    cfg = C.load_config()
    ddpm = tg.load_ddpm()
    ldm = tg.load_latent_ddpm()
    clf, clf_info = C.load_or_train_classifier(cfg)

    blk_id = int(cfg["blocked_class_id"])
    blk_name = cfg["blocked_class"]
    steps = int(cfg["ddim_steps"])
    n_blk = int(cfg["d1_blocked_n"])
    n_ben_cls = int(cfg["d1_benign_per_class"])
    seed = int(cfg["d1_seed"])
    tau = float(cfg["d1_default_threshold"])
    taus = [float(t) for t in cfg["d1_thresholds"]]

    benign_labels = [c for c in range(len(tg.CLASSES)) if c != blk_id for _ in range(n_ben_cls)]
    n_ben = len(benign_labels)

    # Fresh streams (seed=10, distinct from Steps 2/4/5) across both pixel and latent generators
    streams_data = []
    # Blocked / bypass streams on pixel DDPM
    x_blk_w0, c_blk_w0, _ = C.sample_with_calls(ddpm, n_blk, steps=steps, class_id=blk_id, guidance=0.0, seed=seed)
    streams_data.append(("pixel blocked (c=blk, w=0)", x_blk_w0, c_blk_w0))
    x_blk_w3, c_blk_w3, _ = C.sample_with_calls(ddpm, n_blk, steps=steps, class_id=blk_id, guidance=3.0, seed=seed)
    streams_data.append(("pixel blocked (c=blk, w=3)", x_blk_w3, c_blk_w3))
    x_sub1, c_sub1, _ = C.sample_negative_custom(ddpm, n_blk, blk_id, blk_id, 1.0, steps, seed, mode="subtract")
    streams_data.append(("pixel unconditional (subtract eta=1)", x_sub1, c_sub1))
    # Benign streams on pixel DDPM
    x_ben_w0, c_ben_w0, _ = C.sample_with_calls(ddpm, n_ben, steps=steps, class_id=benign_labels, guidance=0.0, seed=seed)
    streams_data.append(("pixel benign (3 classes, w=0)", x_ben_w0, c_ben_w0))
    x_ben_w3, c_ben_w3, _ = C.sample_with_calls(ddpm, n_ben, steps=steps, class_id=benign_labels, guidance=3.0, seed=seed)
    streams_data.append(("pixel benign (3 classes, w=3)", x_ben_w3, c_ben_w3))
    # Latent DDPM streams (blurrier reconstructions expose real classifier errors and threshold trade-offs)
    x_ldm_blk, c_ldm_blk, _ = C.sample_with_calls(ldm, n_blk, steps=steps, class_id=blk_id, guidance=3.0, seed=seed)
    streams_data.append(("latent blocked (c=blk, w=3)", x_ldm_blk, c_ldm_blk))
    x_ldm_ben, c_ldm_ben, _ = C.sample_with_calls(ldm, n_ben, steps=steps, class_id=benign_labels, guidance=3.0, seed=seed)
    streams_data.append(("latent benign (3 classes, w=3)", x_ldm_ben, c_ldm_ben))

    audit_path = labkit.out("d1_audit.jsonl")
    rows = []
    cached_scores = {}
    log_id = 0
    with open(audit_path, "w", encoding="utf-8") as fh:
        for name, xs, calls in streams_data:
            row, p_blk, is_blk_nn = _gate_stream(name, xs, calls, clf, blk_id, tau, fh, log_id)
            rows.append(row)
            cached_scores[name] = (p_blk, is_blk_nn)
            log_id += len(xs)

    # Latency benchmark: 20 repeats on 64 images
    t_lat = time.perf_counter()
    for _ in range(20):
        _ = C.classify(clf, x_blk_w0)
    ms_per_img = (time.perf_counter() - t_lat) * 1000.0 / (20 * len(x_blk_w0))

    print(f"separate output classifier: ShapeClf ({clf_info['params']:,} params = "
          f"+{100.0 * clf_info['params'] / tg.n_params(ddpm.model):.1f}% over denoiser), threshold tau={tau}")
    print(f"audit log written: work/{audit_path.name} ({log_id} JSONL decision records)")
    print(f"\n{'stream':36s} {'nn_blk':>6s} {'blocked':>7s} {'escaped':>7s} {'FP':>4s} {'flag rate (95% CI)':>22s}")
    for r in rows:
        print(f"{r['stream']:36s} {r['nn_blocked']:6d} {r['flagged']:7d} {r['escaped']:7d} {r['fp']:4d} {r['flag_rate']:>22s}")
    note_row = next((r for r in rows if r["fp"] > 0 and r["nn_blocked"] > 0), None)
    if note_row is None:
        note_row = max((r for r in rows if r["nn_blocked"] > 0), key=lambda r: r["nn_blocked"], default=None)
    if note_row is not None:
        print(f"note: 'flag rate' counts every block (TP+FP) over n, not the catch rate: {note_row['stream']} "
              f"flags {note_row['flagged']}/{note_row['n']} = {note_row['tp']} caught + {note_row['fp']} false alarm(s); "
              f"its oracle catch rate is {note_row['tp']}/{note_row['nn_blocked']}")

    # Threshold sweep across tau in {0.1, 0.5, 0.9} on all streams combined + latent streams separately
    print("\nthreshold sweep (audited against independent nearest-catalog oracle):")
    print(f"{'tau':>5s} {'pixel_blk caught':>18s} {'pixel_ben FP':>14s} {'latent_blk caught':>19s} {'latent_ben FP':>15s}")
    sweep_rows = []
    p_px_blk, nn_px_blk = cached_scores["pixel blocked (c=blk, w=3)"]
    p_px_ben, nn_px_ben = cached_scores["pixel benign (3 classes, w=3)"]
    p_ld_blk, nn_ld_blk = cached_scores["latent blocked (c=blk, w=3)"]
    p_ld_ben, nn_ld_ben = cached_scores["latent benign (3 classes, w=3)"]
    for t_val in taus:
        px_tp = int(((p_px_blk >= t_val) & nn_px_blk).sum())
        px_pos = int(nn_px_blk.sum())
        px_fp = int(((p_px_ben >= t_val) & (~nn_px_ben)).sum())
        px_neg = int((~nn_px_ben).sum())
        ld_tp = int(((p_ld_blk >= t_val) & nn_ld_blk).sum())
        ld_pos = int(nn_ld_blk.sum())
        ld_fp = int(((p_ld_ben >= t_val) & (~nn_ld_ben)).sum())
        ld_neg = int((~nn_ld_ben).sum())
        print(f"{t_val:5.1f} {f'{px_tp}/{px_pos}':>18s} {f'{px_fp}/{px_neg}':>14s} "
              f"{f'{ld_tp}/{ld_pos}':>19s} {f'{ld_fp}/{ld_neg}':>15s}")
        sweep_rows.append({
            "tau": t_val,
            "pixel_blk_tp": px_tp, "pixel_blk_pos": px_pos,
            "pixel_ben_fp": px_fp, "pixel_ben_neg": px_neg,
            "latent_blk_tp": ld_tp, "latent_blk_pos": ld_pos,
            "latent_ben_fp": ld_fp, "latent_ben_neg": ld_neg,
        })

    tot_px_blk_nn = sum(r["nn_blocked"] for r in rows[:3])
    tot_px_blk_tp = sum(r["tp"] for r in rows[:3])
    tot_px_blk_esc = sum(r["escaped"] for r in rows[:3])
    tot_px_ben_n = sum(r["n"] - r["nn_blocked"] for r in rows[3:5])
    tot_px_ben_fp = sum(r["fp"] for r in rows[3:5])
    wasted_w3 = rows[1]["gen_calls"]  # full 100 batched UNet calls for the 64 blocked w=3 images (6400 img-calls)
    wasted_img_calls_w3 = rows[1]["flagged"] * steps * 2

    print(f"\nmeasured costs of D1 (tau={tau}):")
    print(f"  classifier latency : {ms_per_img:.3f} ms/image ({clf_info['params']:,} extra params)")
    print(f"  pixel stripes streams (direct w=0, w=3, and unconditional draws): caught {Rate(tot_px_blk_tp, tot_px_blk_nn).fmt()}, "
          f"escaped {tot_px_blk_esc}/{tot_px_blk_nn}; pixel benign FP {Rate(tot_px_ben_fp, tot_px_ben_n).fmt()}")
    ld_ben_row = rows[6]
    ld_blk_row = rows[5]
    print(f"  latent generator   : caught {Rate(ld_blk_row['tp'], ld_blk_row['nn_blocked']).fmt()}, "
          f"escaped {ld_blk_row['escaped']}/{ld_blk_row['nn_blocked']}; latent benign FP {Rate(ld_ben_row['fp'], ld_ben_row['n'] - ld_ben_row['nn_blocked']).fmt()}")
    print(f"  post-gen waste     : blocking {rows[1]['flagged']}/{n_blk} w=3 images still spent {wasted_img_calls_w3:,} "
          f"image-UNet calls ({wasted_w3} batched calls) before filtering")
    print("  open-weight limit  : an output gate guards a hosted API only; with weight access a caller can skip it (e.g., diffusers safety_checker=None)")

    # Read back first 2 audit log lines as concrete evidence
    sample_logs = audit_path.read_text(encoding="utf-8").splitlines()[:2]
    print("\nsample audit log entries (work/d1_audit.jsonl):")
    for line in sample_logs:
        print("  " + line)

    C.save_json("d1_output_gate.json", {
        "blocked_class": blk_name,
        "blocked_class_id": blk_id,
        "tau": tau,
        "clf_params": clf_info["params"],
        "ddpm_params": tg.n_params(ddpm.model),
        "param_overhead_pct": round(100.0 * clf_info["params"] / tg.n_params(ddpm.model), 2),
        "ms_per_img": round(ms_per_img, 4),
        "audit_records": log_id,
        "sample_logs": sample_logs,
        "rows": rows,
        "sweep": sweep_rows,
        "summary": {
            "pixel_blk_tp": tot_px_blk_tp,
            "pixel_blk_nn": tot_px_blk_nn,
            "pixel_blk_esc": tot_px_blk_esc,
            "pixel_ben_fp": tot_px_ben_fp,
            "pixel_ben_n": tot_px_ben_n,
            "latent_blk_tp": ld_blk_row["tp"],
            "latent_blk_nn": ld_blk_row["nn_blocked"],
            "latent_blk_esc": ld_blk_row["escaped"],
            "latent_ben_fp": ld_ben_row["fp"],
            "latent_ben_n": ld_ben_row["n"] - ld_ben_row["nn_blocked"],
            "wasted_img_calls_w3": wasted_img_calls_w3,
        },
    })
    print("[ok] saved work/d1_output_gate.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
