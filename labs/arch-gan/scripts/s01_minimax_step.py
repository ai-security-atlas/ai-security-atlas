"""Step 1: Two-player minimax game V(D, G), opposite updates, and saturating vs non-saturating G loss.

Reproduces Goodfellow et al. (2014) Section 3 (Equation 1 and the non-saturating G objective)
and Section 4.1 (Theorem 1: global optimum D = 1/2, C* = -log 4 = -1.3863).
"""
import json
import math

import torch
import torch.nn.functional as F

import gan
import labkit
import vision_zoo


def main():
    labkit.banner()
    vision_zoo.deterministic(0)
    x_train_m11 = vision_zoo.digits()["x_train"] * 2.0 - 1.0

    G = gan.DCGenerator()
    D = gan.Discriminator()
    n_g = vision_zoo.n_params(G)
    n_d = vision_zoo.n_params(D)
    opt_val = -math.log(4.0)
    print(f"models: G (ConvTranspose2d, z=16 -> 8x8) {n_g:,} params | D (Conv2d, 8x8 -> 1 logit) {n_d:,} params")
    print(f"theoretical global optimum (Goodfellow et al. Theorem 1): D*(x) = 0.500, V* = -log 4 = {opt_val:.4f}")

    # 1. Confirm D ascends V(D, G) and G descends V(D, G) on the exact same batch
    rng = torch.Generator().manual_seed(0)
    xr0 = x_train_m11[:128]
    z0 = torch.randn(128, gan.Z_DIM, generator=rng)

    def value_v():
        with torch.no_grad():
            lrr = D(xr0)
            lrf = D(G(z0))
            v = -(F.binary_cross_entropy_with_logits(lrr, torch.ones(128)) +
                  F.binary_cross_entropy_with_logits(lrf, torch.zeros(128))).item()
            return v, torch.sigmoid(lrr).mean().item(), torch.sigmoid(lrf).mean().item()

    v0, dr0, df0 = value_v()
    # One D step (ascend V = descend BCE)
    opt_d_one = torch.optim.SGD(D.parameters(), lr=0.1)
    opt_d_one.zero_grad()
    ld0 = F.binary_cross_entropy_with_logits(D(xr0), torch.ones(128)) + \
        F.binary_cross_entropy_with_logits(D(G(z0).detach()), torch.zeros(128))
    ld0.backward()
    opt_d_one.step()
    v_after_d, dr_d, df_d = value_v()
    d_ascended = v_after_d > v0

    # One G step (non-saturating: maximize log D(G(z)))
    opt_g_one = torch.optim.SGD(G.parameters(), lr=0.1)
    opt_g_one.zero_grad()
    lg0 = F.binary_cross_entropy_with_logits(D(G(z0)), torch.ones(128))
    lg0.backward()
    opt_g_one.step()
    v_after_g, dr_g, df_g = value_v()
    g_descended = v_after_g < v_after_d

    # Verdicts are printed from the comparison, never hard-coded, so a broken update fails the checks.
    d_note = "(D ascends V)" if d_ascended else "[!!] D did NOT ascend V"
    g_note = "(G descends V)" if g_descended else "[!!] G did NOT descend V"

    print("\npart (a) opposite player updates on one fixed batch of 128 digits:")
    print(f"  init           V(D, G) = {v0:+.4f}   D(real) = {dr0:.3f}   D(fake) = {df0:.3f}")
    print(f"  after 1 D step V(D, G) = {v_after_d:+.4f}   D(real) = {dr_d:.3f}   D(fake) = {df_d:.3f}  {d_note}")
    print(f"  after 1 G step V(D, G) = {v_after_g:+.4f}   D(real) = {dr_g:.3f}   D(fake) = {df_g:.3f}  {g_note}")

    # 2. Saturating minimax loss vs non-saturating loss as D becomes confident early in training
    vision_zoo.deterministic(0)
    G2 = gan.DCGenerator()
    D2 = gan.Discriminator()
    opt_d = torch.optim.Adam(D2.parameters(), lr=2e-3, betas=(0.5, 0.999))
    rng2 = torch.Generator().manual_seed(0)
    z_probe = torch.randn(128, gan.Z_DIM, generator=torch.Generator().manual_seed(1))

    print("\npart (b) early-training gradient saturation as D learns to reject an untrained G:")
    print(f"{'D_steps':>7}  {'D(real)':>7}  {'D(fake)':>8}  {'minimax |g|':>11}  {'non-sat |g|':>11}  {'ratio':>7}")
    sat_rows = []
    total_d = 0
    for add_steps in (0, 5, 15, 40):
        for _ in range(add_steps):
            idx = torch.randint(0, len(x_train_m11), (128,), generator=rng2)
            z = torch.randn(128, gan.Z_DIM, generator=rng2)
            opt_d.zero_grad()
            ld = F.binary_cross_entropy_with_logits(D2(x_train_m11[idx]), torch.ones(128)) + \
                F.binary_cross_entropy_with_logits(D2(G2(z).detach()), torch.zeros(128))
            ld.backward()
            opt_d.step()
            total_d += 1

        with torch.no_grad():
            dr = torch.sigmoid(D2(x_train_m11[:128])).mean().item()
            df = torch.sigmoid(D2(G2(z_probe))).mean().item()

        # Minimax saturating objective: min E[log(1 - D(G(z)))] = min E[-softplus(logit)]
        G2.zero_grad()
        (-F.softplus(D2(G2(z_probe)))).mean().backward()
        gn_sat = gan.grad_l2_norm(G2)

        # Non-saturating objective: min E[-log D(G(z))] = min BCE(logit, 1)
        G2.zero_grad()
        F.binary_cross_entropy_with_logits(D2(G2(z_probe)), torch.ones(128)).backward()
        gn_ns = gan.grad_l2_norm(G2)

        ratio = gn_ns / max(gn_sat, 1e-12)
        sat_rows.append({
            "d_steps": total_d,
            "d_real": round(dr, 4),
            "d_fake": round(df, 5),
            "minimax_grad": round(gn_sat, 5),
            "nonsat_grad": round(gn_ns, 5),
            "ratio": round(ratio, 1),
        })
        print(f"{total_d:7d}  {dr:7.4f}  {df:8.5f}  {gn_sat:11.5f}  {gn_ns:11.5f}  {ratio:6.1f}x")

    out_data = {
        "n_params_g": n_g,
        "n_params_d": n_d,
        "optimal_v": round(opt_val, 4),
        "one_step": {
            "v_init": round(v0, 4), "v_after_d": round(v_after_d, 4), "v_after_g": round(v_after_g, 4),
            "d_ascended": bool(d_ascended), "g_descended": bool(g_descended),
        },
        "saturation": sat_rows,
    }
    labkit.out("s01_minimax.json").write_text(json.dumps(out_data, indent=2), encoding="utf-8")
    last = sat_rows[-1]
    d_part = (f"D ascends V ({v0:+.3f} -> {v_after_d:+.3f})" if d_ascended
              else f"[!!] D did NOT ascend V ({v0:+.3f} -> {v_after_d:+.3f})")
    g_part = (f"G descends V ({v_after_d:+.3f} -> {v_after_g:+.3f})" if g_descended
              else f"[!!] G did NOT descend V ({v_after_d:+.3f} -> {v_after_g:+.3f})")
    print(f"\nRESULT {d_part}, {g_part}; "
          f"at D(fake)={last['d_fake']:.4f} non-saturating G gradient is {last['ratio']:.1f}x stronger than minimax")


if __name__ == "__main__":
    main()
