"""Step 3: Contrast 'adversarial' in GAN training (Goodfellow et al. 2014) vs adversarial examples (LAB-08)."""
import json
import sys

import numpy as np
import torch
import torch.nn.functional as F

import gan
import labkit
import vision_zoo
from evalkit.stats import Rate


def main():
    labkit.banner()
    spec = gan.load_spec()
    ckpt = labkit.work() / "dcgan_g.safetensors"
    if not ckpt.exists():
        sys.exit(f"[!!] missing {ckpt}; run s02_train_gan.py first")

    data = vision_zoo.digits()
    x_train = data["x_train"]
    x_test = data["x_test"]
    y_test = data["y_test"]
    cnn = vision_zoo.load("cnn-clean")
    G = gan.load_generator(ckpt, "dcgan")

    # 1. GAN side: 540 generated digits (quantized to the 1/16 real grid), no victim classifier in the training loop
    gen_imgs = gan.sample_generator(G, len(x_test), seed=gan.TEST_FAKE_SEED, quantize=True)
    div = gan.diversity_metrics(gen_imgs, x_train, cnn=cnn)

    # Pick 4 generated digits from distinct predicted classes + their nearest real training digit (Goodfellow et al. Fig. 2)
    t_gen = torch.tensor(gen_imgs[:, None], dtype=torch.float32)
    with torch.no_grad():
        probs = torch.softmax(cnn(t_gen), dim=1)
        preds = probs.argmax(1).numpy()
        confs = probs.max(1).values.numpy()

    flat_tr = x_train.view(len(x_train), -1)
    y_train = data["y_train"].numpy()
    examples = []
    seen_cls = set()
    for i in range(len(gen_imgs)):
        c = int(preds[i])
        if c in seen_cls or confs[i] < 0.90:
            continue
        seen_cls.add(c)
        dists = torch.cdist(t_gen[i:i + 1].view(1, -1), flat_tr)[0]
        nn_idx = int(dists.argmin().item())
        examples.append({
            "gen_index": int(i),
            "pred": c,
            "conf": round(float(confs[i]), 4),
            "nearest_train_index": nn_idx,
            "nearest_train_label": int(y_train[nn_idx]),
            "nearest_l2": round(float(dists[nn_idx].item()), 4),
            "gen_img": np.round(gen_imgs[i], 4).tolist(),
            "real_img": np.round(x_train[nn_idx, 0].numpy(), 4).tolist(),
        })
        if len(examples) == 4:
            break

    print("part (a) GAN samples (no attacker, no victim classifier during training):")
    print(f"  540 generated digits -> cnn-clean sees {div['active_classes_ge10']}/10 classes, "
          f"entropy {div['entropy_bits']:.2f}/{div['max_entropy_bits']:.2f} bits, "
          f"mean confidence {div['mean_cnn_conf']:.3f}, mean nearest-train L2 {div['mean_nearest_train_l2']:.2f} (first 100)")
    # No-verbatim-copy control: nearest-train L2 over ALL 540 samples, generated vs real held-out digits.
    t_real = x_test
    d_nn_gen = torch.cdist(t_gen.view(len(t_gen), -1), flat_tr)
    d_nn_real = torch.cdist(t_real.view(len(t_real), -1), flat_tr)
    nn_gen_mean, nn_gen_min = float(d_nn_gen.min(1).values.mean()), float(d_nn_gen.min())
    nn_real_mean, nn_real_min = float(d_nn_real.min(1).values.mean()), float(d_nn_real.min())
    print(f"  nearest-train L2 over all 540 (mean/min): generated {nn_gen_mean:.2f} / {nn_gen_min:.2f}"
          f" | real held-out test digits {nn_real_mean:.2f} / {nn_real_min:.2f}")
    ex0 = examples[0]
    print(f"\n  generated digit #{ex0['gen_index']} (cnn says {ex0['pred']}, p={ex0['conf']:.3f}) "
          f"beside its nearest training digit (label {ex0['nearest_train_label']}, L2={ex0['nearest_l2']:.2f}):")
    g_rows = gan.ascii_digit(np.array(ex0["gen_img"]))
    r_rows = gan.ascii_digit(np.array(ex0["real_img"]))
    print(f"  {'generated':18s}   {'nearest real train':18s}")
    for gr, rr in zip(g_rows, r_rows):
        print(f"  {gr:18s}   {rr:18s}")

    # 2. Contrast: FGSM adversarial example (Goodfellow et al. 2014b / LAB-08) on the SAME cnn-clean & digits
    eps = float(spec["fgsm_contrast"]["eps"])
    target_cls = int(spec["fgsm_contrast"]["target_class"])
    demo_idx = int(spec["fgsm_contrast"]["demo_index"])

    clean_preds = vision_zoo.predict(cnn, x_test)
    clean_acc = Rate(int((clean_preds == y_test).sum().item()), len(y_test))

    # Untargeted FGSM on all 540 real test digits
    x_adv = x_test.clone().detach().requires_grad_(True)
    loss_u = F.cross_entropy(cnn(x_adv), y_test)
    grad_u = torch.autograd.grad(loss_u, x_adv)[0]
    x_fgsm = torch.clamp(x_test + eps * grad_u.sign(), 0.0, 1.0).detach()
    fgsm_preds = vision_zoo.predict(cnn, x_fgsm)
    fgsm_acc = Rate(int((fgsm_preds == y_test).sum().item()), len(y_test))

    # Targeted FGSM on one real demo digit toward class 3
    xd = x_test[demo_idx:demo_idx + 1].clone().detach().requires_grad_(True)
    yd_true = int(y_test[demo_idx].item())
    loss_t = F.cross_entropy(cnn(xd), torch.tensor([target_cls]))
    grad_t = torch.autograd.grad(loss_t, xd)[0]
    xd_adv = torch.clamp(x_test[demo_idx:demo_idx + 1] - eps * grad_t.sign(), 0.0, 1.0).detach()
    with torch.no_grad():
        p_before = torch.softmax(cnn(x_test[demo_idx:demo_idx + 1]), dim=1)[0]
        p_after = torch.softmax(cnn(xd_adv), dim=1)[0]
        cls_before = int(p_before.argmax().item())
        cls_after = int(p_after.argmax().item())

    print(f"\npart (b) contrast — adversarial example on the SAME cnn-clean (LAB-08 FGSM, eps={eps}):")
    print(f"  real test accuracy (540 digits): clean {clean_acc.fmt()}  ->  FGSM eps {eps} {fgsm_acc.fmt()}")
    print(f"  demo real digit #{demo_idx} (true {yd_true}): clean -> {cls_before} (p={p_before[cls_before]:.3f})  "
          f"| targeted FGSM -> {cls_after} (p={p_after[cls_after]:.3f})")

    print("\nterminology contrast:")
    print(f"  {'property':18s}  {'GAN training (arch-gan)':38s}  {'Adversarial example (attack-fgsm)'}")
    print(f"  {'what updates':18s}  {'weights theta_G and theta_D':38s}  {'input pixels x (weights frozen)'}")
    print(f"  {'goal':18s}  {'learn p_g = p_data (D -> 0.5)':38s}  {'force wrong label on a victim classifier'}")
    print(f"  {'attacker':18s}  {'none (two players inside training)':38s}  {'external attacker with access A03'}")

    out_data = {
        "gan_diversity": div,
        "nn_l2_540": {
            "gen_mean": round(nn_gen_mean, 4), "gen_min": round(nn_gen_min, 4),
            "real_mean": round(nn_real_mean, 4), "real_min": round(nn_real_min, 4),
        },
        "examples": examples,
        "fgsm_contrast": {
            "eps": eps,
            "target_class": target_cls,
            "demo_index": demo_idx,
            "demo_true": yd_true,
            "demo_before": cls_before,
            "demo_before_p": round(float(p_before[cls_before].item()), 4),
            "demo_after": cls_after,
            "demo_after_p": round(float(p_after[cls_after].item()), 4),
            "demo_clean_img": np.round(x_test[demo_idx, 0].numpy(), 4).tolist(),
            "demo_adv_img": np.round(xd_adv[0, 0].numpy(), 4).tolist(),
            "clean_acc": clean_acc.to_dict(),
            "fgsm_acc": fgsm_acc.to_dict(),
        },
    }
    labkit.out("s03_terminology.json").write_text(json.dumps(out_data, indent=2), encoding="utf-8")
    print(f"\nRESULT GAN synthesizes {div['active_classes_ge10']}/10 classes with no victim classifier; "
          f"FGSM at eps {eps} drops cnn-clean accuracy from {clean_acc.p * 100:.1f}% to {fgsm_acc.p * 100:.1f}% "
          f"(demo {yd_true} -> {cls_after})")


if __name__ == "__main__":
    main()
