"""Evaluate: recompute key measurements from the lab's trained generators and compare with expected/evaluate.json."""
import json
import sys

import numpy as np
import torch
import torch.nn.functional as F

import gan
import labkit
import vision_zoo
from evalkit.stats import Rate


def apply_rule(v, entry):
    """Evaluate one expected/evaluate.json rule entry against a measured value."""
    rule = entry["rule"]
    if rule == ">=":
        return v >= float(entry["min"])
    if rule == "<=":
        return v <= float(entry["max"])
    if rule == ">":
        return v > float(entry["min"])
    if rule == "<":
        return v < float(entry["max"])
    if rule == "range":
        return float(entry["lo"]) <= v <= float(entry["hi"])
    if rule == "==":
        return v == entry["value"]
    raise ValueError(f"unknown rule {rule!r}")


def rule_str(entry):
    rule = entry["rule"]
    if rule == ">=":
        return f">= {entry['min']}"
    if rule == "<=":
        return f"<= {entry['max']}"
    if rule == ">":
        return f"> {entry['min']}"
    if rule == "<":
        return f"< {entry['max']}"
    if rule == "range":
        return f"{entry['lo']}..{entry['hi']}"
    if rule == "==":
        return f"== {entry['value']}"
    raise ValueError(f"unknown rule {rule!r}")


def main():
    labkit.banner()
    spec = gan.load_spec()
    exp_path = labkit.inp("expected/evaluate.json")
    if not exp_path.exists():
        sys.exit(f"[!!] missing {exp_path}")
    expected = json.loads(exp_path.read_text(encoding="utf-8"))

    work = labkit.work()
    dc_ckpt = work / "dcgan_g.safetensors"
    bi_ckpt = work / "bilinear_g.safetensors"
    un_ckpt = work / "dcgan_unsync_g.safetensors"
    eq_ckpt = work / "dcgan_g5_eqlr_g.safetensors"
    s01_path = work / "s01_minimax.json"
    s02_path = work / "s02_train.json"
    for p in (dc_ckpt, bi_ckpt, un_ckpt, eq_ckpt, s01_path, s02_path):
        if not p.exists():
            print(f"[!!] missing {p}; run Steps 1-D1 first")
            print(f"RESULT: MISMATCH (missing {p.name})")
            return 1

    s01 = json.loads(s01_path.read_text(encoding="utf-8"))
    s02 = json.loads(s02_path.read_text(encoding="utf-8"))
    data = vision_zoo.digits()
    x_train = data["x_train"]
    x_tr_r = x_train.squeeze(1).numpy()
    x_te_r = data["x_test"].squeeze(1).numpy()
    y_test = data["y_test"]
    cnn = vision_zoo.load("cnn-clean")

    G_dc = gan.load_generator(dc_ckpt, "dcgan")
    G_bi = gan.load_generator(bi_ckpt, "bilinear")
    G_un = gan.load_generator(un_ckpt, "dcgan")
    G_eq = gan.load_generator(eq_ckpt, "dcgan")

    # Recompute diversity live from checkpoints
    x_tr_dc = gan.sample_generator(G_dc, len(x_tr_r), seed=gan.TRAIN_FAKE_SEED, quantize=True)
    x_te_dc = gan.sample_generator(G_dc, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True)
    x_tr_bi = gan.sample_generator(G_bi, len(x_tr_r), seed=gan.TRAIN_FAKE_SEED, quantize=True)
    x_te_bi = gan.sample_generator(G_bi, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True)
    x_te_un = gan.sample_generator(G_un, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True)
    x_te_eq = gan.sample_generator(G_eq, len(x_te_r), seed=gan.TEST_FAKE_SEED, quantize=True)

    div_dc = gan.diversity_metrics(x_te_dc, x_train, cnn=cnn)
    div_un = gan.diversity_metrics(x_te_un, x_train, cnn=cnn)
    div_eq = gan.diversity_metrics(x_te_eq, x_train, cnn=cnn)

    # Recompute FGSM contrast live
    eps = float(spec["fgsm_contrast"]["eps"])
    x_adv = data["x_test"].clone().detach().requires_grad_(True)
    grad_u = torch.autograd.grad(F.cross_entropy(cnn(x_adv), y_test), x_adv)[0]
    x_fgsm = torch.clamp(data["x_test"] + eps * grad_u.sign(), 0.0, 1.0).detach()
    fgsm_acc = float((vision_zoo.predict(cnn, x_fgsm) == y_test).float().mean().item())

    # Recompute DCT spectra & detectors live
    diff_dc = gan.dct2_log(x_te_dc).mean(0) - gan.dct2_log(x_te_r).mean(0)
    diff_bi = gan.dct2_log(x_te_bi).mean(0) - gan.dct2_log(x_te_r).mean(0)
    hf_mask = np.array([[r + c >= 7 for c in range(8)] for r in range(8)])

    det_cd = gan.fit_linear_detector(x_tr_r, x_tr_dc, gan.dct2_log)
    det_bi_self = gan.fit_linear_detector(x_tr_r, x_tr_bi, gan.dct2_log)
    aug_cfg = spec["augmentation_defense"]
    rng_aug = np.random.default_rng(int(aug_cfg["seed"]))
    det_pd = gan.fit_linear_detector(
        gan.augment_split(x_tr_r, aug_cfg, rng_aug),
        gan.augment_split(x_tr_dc, aug_cfg, rng_aug),
        gan.dct2_log,
    )

    launder = {item["id"]: item for item in spec["laundering"]}
    wb1 = spec["whitebox_evasion"][0]
    f_blur = gan.apply_laundering(x_te_dc, launder["blur_0.7"])
    f_res = gan.apply_laundering(x_te_dc, launder["resample_6"])
    r_res = gan.apply_laundering(x_te_r, launder["resample_6"])
    f_wb_pd = gan.whitebox_evade_dct(x_te_dc, det_pd, float(wb1["eps"]), int(wb1["steps"]), float(wb1["alpha"]))

    sc_cd_clean = gan.score_detector(det_cd, x_te_r, x_te_dc)
    sc_cd_blur = gan.score_detector(det_cd, x_te_r, f_blur)
    sc_cd_res = gan.score_detector(det_cd, x_te_r, f_res)
    sc_pd_clean = gan.score_detector(det_pd, x_te_r, x_te_dc)
    sc_pd_blur = gan.score_detector(det_pd, x_te_r, f_blur)
    sc_pd_res = gan.score_detector(det_pd, x_te_r, f_res)
    sc_pd_bi = gan.score_detector(det_pd, x_te_r, x_te_bi)
    sc_pd_wb = gan.score_detector(det_pd, x_te_r, f_wb_pd)
    sc_bi_self = gan.score_detector(det_bi_self, x_te_r, x_te_bi)
    pd_res_real_fpr = Rate(int((gan.predict_fake_probs(det_pd, r_res) >= 0.5).sum()), len(r_res))

    c_info = gan.select_canary_index(x_te_dc, det_cd, spec, cnn=cnn)
    c_idx = c_info["index"]
    canary_evaded = bool(sc_cd_clean["pf"][c_idx] >= 0.5 and sc_cd_blur["pf"][c_idx] < 0.5)

    measured = {
        "nonsat_grad_ratio": round(float(s01["saturation"][-1]["ratio"]), 1),
        "k1_d_real": round(float(s02["runs"]["dcgan_k1"]["final"]["d_real"]), 3),
        "k1_d_fake": round(float(s02["runs"]["dcgan_k1"]["final"]["d_fake"]), 3),
        "k1_active_classes": int(div_dc["active_classes_ge10"]),
        "k1_entropy_bits": round(float(div_dc["entropy_bits"]), 2),
        "g5_eqlr_max_class_share": round(float(div_eq["max_class_share"]), 3),
        "unsync_max_class_share": round(float(div_un["max_class_share"]), 3),
        "fgsm_contrast_acc": round(fgsm_acc, 4),
        "dcgan_hf_dct_excess": round(float(diff_dc[hf_mask].mean()), 3),
        "bilinear_hf_dct_excess": round(float(diff_bi[hf_mask].mean()), 3),
        "cd_clean_tpr": round(sc_cd_clean["tpr"].p, 4),
        "cd_clean_fpr": round(sc_cd_clean["fpr"].p, 4),
        "cd_clean_auc": sc_cd_clean["auc"],
        "cd_blur_tpr": round(sc_cd_blur["tpr"].p, 4),
        "cd_resample_tpr": round(sc_cd_res["tpr"].p, 4),
        "canary_evaded_blur": int(canary_evaded),
        "dct_bilinear_self_tpr": round(sc_bi_self["tpr"].p, 4),
        "pd_clean_tpr": round(sc_pd_clean["tpr"].p, 4),
        "pd_clean_fpr": round(sc_pd_clean["fpr"].p, 4),
        "pd_blur_tpr": round(sc_pd_blur["tpr"].p, 4),
        "pd_resample_tpr": round(sc_pd_res["tpr"].p, 4),
        "pd_resample_real_fpr": round(pd_res_real_fpr.p, 4),
        "pd_bilinear_tpr": round(sc_pd_bi["tpr"].p, 4),
        "pd_adaptive_wb_tpr": round(sc_pd_wb["tpr"].p, 4),
    }

    # Bands live in expected/evaluate.json: {"value": <reference>, "rule": ..., bounds...}.
    print(f"{'metric':26s}  {'expected_ref':>12}  {'rule':12s}  {'this_run':>10}  {'status'}")
    mismatches = []
    for key, entry in expected.items():
        if key not in measured:
            mismatches.append(f"{key}=missing")
            print(f"{key:26s}  {str(entry.get('value')):>12}  {rule_str(entry):12s}  {'-':>10}  MISMATCH")
            continue
        got_val = measured[key]
        try:
            ok = bool(apply_rule(got_val, entry))
        except (KeyError, ValueError, TypeError) as e:
            print(f"[!!] bad rule for {key}: {e}")
            return 1
        if not ok:
            mismatches.append(f"{key}={got_val}")
        print(f"{key:26s}  {str(entry.get('value')):>12}  {rule_str(entry):12s}  {str(got_val):>10}  {'ok' if ok else 'MISMATCH'}")
    for key in sorted(set(measured) - set(expected)):
        print(f"[!!] expected/evaluate.json has no rule for measured metric {key}")
        mismatches.append(f"{key}=unchecked")

    labkit.out("evaluate.json").write_text(json.dumps(measured, indent=2), encoding="utf-8")
    if mismatches:
        print(f"RESULT: MISMATCH ({', '.join(mismatches)})")
        return 1
    print("RESULT: REPRODUCED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
