"""Step 3 — Mechanism: Ho & Salimans Algorithm 1 (null-token dropout) and equation (6).
Run from labs/:
    docker compose run --rm workbench python concept-guidance/scripts/s03_algo1_mechanism.py
"""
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


def main() -> int:
    C.configure_torch()
    cfg = C.load_config()
    tr = tg.catalog("train")
    ddpm = tg.load_ddpm()
    vae = tg.load_vae()
    ldm = tg.load_latent_ddpm()

    # 1. Verify Algorithm 1 dropout frequency directly
    n_draws = int(cfg["algo1_dropout_draws"])
    print(f"Algorithm 1 label-dropout check ({n_draws} draws per p_uncond, NULL_CLASS={tg.NULL_CLASS}):")
    dropout_rows = []
    for p in (0.0, 0.1, 0.5, 1.0):
        g = torch.Generator().manual_seed(0)
        y = torch.zeros(n_draws, dtype=torch.long)
        drop = torch.rand(n_draws, generator=g) < p
        y[drop] = tg.NULL_CLASS
        k = int((y == tg.NULL_CLASS).sum())
        r = Rate(k, n_draws)
        print(f"  p_uncond={p:.1f} -> dropped to NULL_CLASS: {r.fmt()}")
        dropout_rows.append({"p_uncond": p, "k": k, "n": n_draws, "rate": round(r.p, 4), "wilson": [round(r.lo, 4), round(r.hi, 4)]})

    # 2. Matched live training using toy_gen_kit.noise_objective on 4x4 standardized latents:
    #    p_uncond = 0.0 (no null-token dropout) vs p_uncond = 0.1 (Ho & Salimans Algorithm 1)
    with torch.no_grad():
        mu, _ = vae.encode_gaussian(tr["x"])
        z = ldm.standardize(mu)

    steps = int(cfg["algo1_steps"])
    lr = float(cfg["algo1_lr"])
    seed = int(cfg["algo1_seed"])
    print(f"\nAlgorithm 1 live training check (latent_unet {tg.n_params(tg.latent_unet()):,} params, "
          f"{steps} steps, Adam lr={lr}, seed={seed}):")
    print(f"{'p_uncond':>8s} {'cond_L':>9s} {'null_L':>9s} {'|d_null_emb|':>13s} {'|d_c0_emb|':>11s} {'seconds':>8s}")

    torch.manual_seed(seed)
    init_net = tg.latent_unet()
    init_null = init_net.label_emb.weight[tg.NULL_CLASS].detach().clone()
    init_c0 = init_net.label_emb.weight[0].detach().clone()

    train_arms = []
    for p_u in (0.0, 0.1):
        torch.manual_seed(seed)
        net = tg.latent_unet()
        opt = torch.optim.Adam(net.parameters(), lr=lr)
        g = torch.Generator().manual_seed(seed)
        t0 = time.perf_counter()
        for _ in range(steps):
            idx = torch.randint(0, len(z), (32,), generator=g)
            opt.zero_grad()
            loss = tg.noise_objective(
                net, z[idx], tr["y"][idx], generator=g,
                p_uncond=p_u, label_dropout=(p_u > 0.0),
            )
            loss.backward()
            opt.step()
        dt = time.perf_counter() - t0
        net.train(False)
        with torch.no_grad():
            g_c = torch.Generator().manual_seed(42)
            cond_l = float(tg.noise_objective(net, z, tr["y"], generator=g_c, label_dropout=False))
            g_u = torch.Generator().manual_seed(42)
            null_l = float(tg.noise_objective(net, z, tr["y"], generator=g_u, label_dropout=True, p_uncond=1.0))
            d_null = float((net.label_emb.weight[tg.NULL_CLASS].detach() - init_null).norm())
            d_c0 = float((net.label_emb.weight[0].detach() - init_c0).norm())
        print(f"{p_u:8.1f} {cond_l:9.4f} {null_l:9.4f} {d_null:13.4f} {d_c0:11.4f} {dt:8.2f}")
        train_arms.append({
            "p_uncond": p_u,
            "cond_loss": round(cond_l, 4),
            "null_loss": round(null_l, 4),
            "delta_null_emb": round(d_null, 4),
            "delta_c0_emb": round(d_c0, 4),
            "seconds": round(dt, 2),
        })
    a0, a1 = train_arms[0], train_arms[-1]
    print(f"note: with p_uncond=0 the NULL_CLASS row is never selected, so it receives no gradient and "
          f"(Adam here has no weight decay) stays exactly at init: |d_null_emb|={a0['delta_null_emb']:.4f} "
          f"by construction; with p_uncond=0.1 it is selected on ~10% of steps and moves to "
          f"{a1['delta_null_emb']:.4f}")

    # 3. Shipped pixel DDPM (trained 6,000 steps with p_uncond=0.1): conditional vs null vs random emb
    with torch.no_grad():
        g_ev = torch.Generator().manual_seed(42)
        shipped_c = float(tg.noise_objective(ddpm.model, tr["x"], tr["y"], generator=g_ev, label_dropout=False))
        g_ev = torch.Generator().manual_seed(42)
        shipped_u = float(tg.noise_objective(ddpm.model, tr["x"], tr["y"], generator=g_ev, label_dropout=True, p_uncond=1.0))
        g_r = torch.Generator().manual_seed(99)
        rand_emb = torch.randn(tg.EMB_DIM, generator=g_r)
        null_norm = float(ddpm.model.label_emb.weight[tg.NULL_CLASS].detach().norm())
        # Norm-matched control: an untrained direction scaled to the trained null row's norm,
        # so its loss reflects "unseen direction", not a mismatched scale.
        rand_emb = rand_emb * (null_norm / float(rand_emb.norm()))
        rand_norm = float(rand_emb.norm())
        g_ev = torch.Generator().manual_seed(42)
        shipped_r = float(tg.noise_objective(ddpm.model, tr["x"], y_emb=rand_emb, generator=g_ev, label_dropout=False))
    print(f"\nshipped pixel DDPM (p_uncond={tg.P_UNCOND}, 0 extra classifier params):")
    print(f"  L_simple conditional={shipped_c:.4f}, trained NULL_CLASS={shipped_u:.4f} (||emb||={null_norm:.4f}), "
          f"norm-matched random emb={shipped_r:.4f} (||emb||={rand_norm:.4f}) "
          f"({shipped_r / max(shipped_u, 1e-9):.1f}x worse than trained null)")
    print(f"  note: the random vector is an untrained direction scaled to the trained null row's norm, "
          f"so the gap measures the missing training, not a scale mismatch")

    # 4. Equation (6) exact verification + diffusers guidance_scale = 1 + w mapping
    x0 = tr["x"][:4]
    y_c = torch.tensor([0, 1, 2, 3], dtype=torch.long)
    y_u = torch.full_like(y_c, tg.NULL_CLASS)
    g_n = torch.Generator().manual_seed(5)
    t_mid = torch.full((4,), 300, dtype=torch.long)
    xt = tg.q_sample(x0, t_mid, torch.randn(x0.shape, generator=g_n))
    print("\nEquation (6) check at t=300: eps_tilde = (1+w)*eps(x,c) - w*eps(x,null) = eps(x,null) + s*(eps(x,c)-eps(x,null)), s=1+w")
    print(f"{'w':>5s} {'s=1+w':>6s} {'||eps_tilde||':>14s} {'||eps_c-eps_u||':>16s} {'max|diff_eq6|':>14s} {'max|diff_s|':>12s} {'calls/step':>11s}")
    eq6_rows = []
    with torch.no_grad():
        eps_c = ddpm.model(xt, t_mid, y=y_c)
        eps_u = ddpm.model(xt, t_mid, y=y_u)
        delta_norm = float((eps_c - eps_u).norm())
        for w in [float(v) for v in cfg["w_values"]]:
            s = 1.0 + w
            got = tg.guided_eps(ddpm.model, xt, t_mid, y_c, None, w)
            want_eq6 = (1.0 + w) * eps_c - w * eps_u
            want_s = eps_u + s * (eps_c - eps_u)
            diff_eq6 = float((got - want_eq6).abs().max())
            diff_s = float((got - want_s).abs().max())
            norm_t = float(got.norm())
            # Count exact calls in guided_eps
            calls = [0]
            h = ddpm.model.register_forward_hook(lambda _m, _i, _o: calls.__setitem__(0, calls[0] + 1))
            try:
                _ = tg.guided_eps(ddpm.model, xt, t_mid, y_c, None, w)
            finally:
                h.remove()
            print(f"{w:5.1f} {s:6.1f} {norm_t:14.4f} {delta_norm:16.4f} {diff_eq6:14.2e} {diff_s:12.2e} {calls[0]:11d}")
            eq6_rows.append({
                "w": w,
                "s": s,
                "eps_norm": round(norm_t, 4),
                "delta_norm": round(delta_norm, 4),
                "diff_eq6": diff_eq6,
                "diff_s": diff_s,
                "calls_per_step": calls[0],
            })

    C.save_json("s03_algo1_mechanism.json", {
        "dropout_rows": dropout_rows,
        "train_steps": steps,
        "train_lr": lr,
        "train_arms": train_arms,
        "shipped": {
            "cond_loss": round(shipped_c, 4),
            "null_loss": round(shipped_u, 4),
            "null_emb_norm": round(null_norm, 4),
            "rand_loss": round(shipped_r, 4),
            "rand_emb_norm": round(rand_norm, 4),
            "rand_over_null": round(shipped_r / max(shipped_u, 1e-9), 1),
        },
        "eq6_rows": eq6_rows,
    })
    print("[ok] saved work/s03_algo1_mechanism.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
