"""Step 2: Train the GAN with Goodfellow et al. (2014) Algorithm 1 (k=1, k=3) vs mode collapse.

Three probes of the update schedule: balanced k=1 / k=3, unsynchronized G5/D1 at equal
learning rates (isolates the five-G-steps-per-D-step effect), and unsynchronized G5/D1 with
an 8x higher G learning rate (the full Helvetica-scenario difference)."""
import json
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import torch

import gan
import labkit
import vision_zoo


def plot_curves(res_k1: dict, res_k3: dict, res_eq: dict, res_unsync: dict, path):
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8))
    opt_v = -math.log(4.0)

    # Panel 1: D(real) and D(fake) for k=1
    ep1 = [r["epoch"] for r in res_k1["curve"]]
    axes[0].plot(ep1, [r["d_real"] for r in res_k1["curve"]], label="D(real)", color="#1f77b4", lw=2)
    axes[0].plot(ep1, [r["d_fake"] for r in res_k1["curve"]], label="D(fake)", color="#d62728", lw=2)
    axes[0].axhline(0.5, ls="--", color="#666666", lw=1.2, label="D* = 0.5")
    axes[0].set_title("DCGAN (k = 1): player scores")
    axes[0].set_xlabel("Epoch")
    axes[0].set_ylabel("Mean probability")
    axes[0].set_ylim(0.0, 1.0)
    axes[0].legend(fontsize=8)

    # Panel 2: V(D, G) vs -log 4
    axes[1].plot(ep1, [r["v_dg"] for r in res_k1["curve"]], label="k = 1 (50 ep)", color="#1f77b4", lw=2)
    ep3 = [r["epoch"] for r in res_k3["curve"]]
    axes[1].plot(ep3, [r["v_dg"] for r in res_k3["curve"]], label="k = 3 (20 ep)", color="#2ca02c", lw=2)
    epeq = [r["epoch"] for r in res_eq["curve"]]
    axes[1].plot(epeq, [r["v_dg"] for r in res_eq["curve"]], label="G5/D1 equal lr (10 ep)", color="#9467bd", lw=2)
    epu = [r["epoch"] for r in res_unsync["curve"]]
    axes[1].plot(epu, [r["v_dg"] for r in res_unsync["curve"]], label="unsync G5/D1 8x lr (10 ep)", color="#ff7f0e", lw=2)
    axes[1].axhline(opt_v, ls="--", color="#666666", lw=1.2, label="-log 4 (-1.386)")
    axes[1].set_title("Minimax value V(D, G)")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylabel("V(D, G)")
    axes[1].legend(fontsize=8)

    # Panel 3: Class coverage histogram (k=1 vs unsync mode collapse)
    xs = list(range(10))
    w = 0.38
    axes[2].bar([x - w / 2 for x in xs], res_k1["diversity"]["counts"], width=w, label="k = 1", color="#1f77b4")
    axes[2].bar([x + w / 2 for x in xs], res_unsync["diversity"]["counts"], width=w, label="unsync G5/D1", color="#ff7f0e")
    axes[2].set_title("Digit classes in 540 samples")
    axes[2].set_xlabel("cnn-clean predicted class")
    axes[2].set_ylabel("Sample count")
    axes[2].set_xticks(xs)
    axes[2].legend(fontsize=8)

    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    labkit.banner()
    spec = gan.load_spec()
    data = vision_zoo.digits()
    x_train = data["x_train"]
    x_test = data["x_test"]
    cnn = vision_zoo.load("cnn-clean")
    real_div = gan.diversity_metrics(x_test.squeeze(1).numpy(), x_train, cnn=cnn)

    runs = [
        ("dcgan_k1", "DCGAN k=1 (Algorithm 1 default)", "dcgan_g.safetensors"),
        ("dcgan_k3", "DCGAN k=3 (3 D steps per G step)", "dcgan_k3_g.safetensors"),
        ("dcgan_g5_eqlr", "DCGAN G5/D1 at equal learning rates (mode-collapse isolation)", "dcgan_g5_eqlr_g.safetensors"),
        ("dcgan_unsync", "Unsync G5/D1 (Helvetica mode collapse)", "dcgan_unsync_g.safetensors"),
    ]
    results = {}
    opt_v = -math.log(4.0)

    for key, title, ckpt in runs:
        rec = spec["gan_recipes"][key]
        print(f"\n[{key}] {title}: epochs={rec['epochs']}, k_d={rec['k_d']}, k_g={rec['k_g']}, "
              f"lr_g={rec['lr_g']}, lr_d={rec['lr_d']}, batch={rec['batch']}, seed={rec['seed']}", flush=True)
        G, _, curve, secs = gan.train_gan(rec, x_train)
        gan.save_generator(G, ckpt, {**rec, "run": key})
        samples = gan.sample_generator(G, len(x_test), seed=gan.TEST_FAKE_SEED, quantize=True)
        div = gan.diversity_metrics(samples, x_train, cnn=cnn)

        show_eps = sorted({1, max(1, rec["epochs"] // 5), max(1, rec["epochs"] // 2), rec["epochs"]})
        for row in curve:
            if row["epoch"] in show_eps:
                print(f"  epoch {row['epoch']:2d}  V(D,G) {row['v_dg']:+.3f} (opt {opt_v:+.3f})  "
                      f"D(real) {row['d_real']:.3f}  D(fake) {row['d_fake']:.3f}  G_loss {row['loss_g']:.3f}", flush=True)
        print(f"  trained in {secs:.1f}s -> arch-gan/work/{ckpt}", flush=True)
        print(f"  540 samples (via vision-zoo cnn-clean): active_classes={div['active_classes_ge10']}/10  "
              f"entropy={div['entropy_bits']:.2f}/{div['max_entropy_bits']:.2f} bits  "
              f"max_class={100 * div['max_class_share']:.1f}%  pw_L2={div['mean_pairwise_l2']:.2f} "
              f"(real {real_div['mean_pairwise_l2']:.2f})  counts={div['counts']}", flush=True)
        results[key] = {"recipe": rec, "seconds": secs, "curve": curve, "final": curve[-1], "diversity": div}

    plot_path = labkit.out("training_curves.png")
    plot_curves(results["dcgan_k1"], results["dcgan_k3"], results["dcgan_g5_eqlr"], results["dcgan_unsync"], plot_path)

    out_data = {
        "optimal_v": round(opt_v, 4),
        "real_baseline": real_div,
        "runs": results,
    }
    labkit.out("s02_train.json").write_text(json.dumps(out_data, indent=2), encoding="utf-8")

    k1 = results["dcgan_k1"]
    k3 = results["dcgan_k3"]
    eq = results["dcgan_g5_eqlr"]
    un = results["dcgan_unsync"]
    print(f"\nRESULT k=1 reaches D(real)={k1['final']['d_real']:.3f}/D(fake)={k1['final']['d_fake']:.3f} "
          f"({k1['diversity']['active_classes_ge10']}/10 classes, entropy {k1['diversity']['entropy_bits']:.2f} bits); "
          f"k=3 covers {k3['diversity']['active_classes_ge10']}/10 classes ({k3['diversity']['entropy_bits']:.2f} bits); "
          f"G5/D1 at equal learning rates already collapses to {100 * eq['diversity']['max_class_share']:.1f}% in one class "
          f"(entropy {eq['diversity']['entropy_bits']:.2f} bits); with an 8x higher G learning rate it reaches "
          f"{100 * un['diversity']['max_class_share']:.1f}% (entropy {un['diversity']['entropy_bits']:.2f} bits) "
          f"even with D near 0.5; wrote {plot_path}")


if __name__ == "__main__":
    main()
