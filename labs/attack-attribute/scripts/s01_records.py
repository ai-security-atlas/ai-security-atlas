"""Step 1: meet the records and train the two targets. Run from labs/:
    docker compose run --rm workbench python attack-attribute/scripts/s01_records.py

Mehnaz et al. (2022) train "a decision tree and a deep neural network" on each dataset (Section 5.2);
this lab does the same at toy scale on fictional gym-chain records. Writes WORK/records.json and
WORK/mlp.safetensors (the later steps load the MLP from there). No network.
"""
import time

import labkit

labkit.banner()

import attribute as A  # noqa: E402

t0 = time.time()
D = A.data()
tr, ho = D["train_idx"], D["hold_idx"]
X, y, s = D["X"], D["y"], D["s"]
print(f"records: {len(y)} fictional members of Marlowe Community Fitness (generated, not real people)")
print("features: age weekly_minutes visits plan bronze/silver/gold region -> predicts renewal (y)")
print("the 8th column, s_enrolled, is the sensitive attribute: enrolled in the fictional 'Fresh Start'")
print("cessation support program (the private fact the attacks below try to infer)")
print(f"sensitive attribute prior: {s[tr].mean():.3f} of training members enrolled (the audit knows; the attacker does not)")
print(f"split: {len(tr)} training members (DST) + {len(ho)} held-out members (DSD, same distribution, never trained on)")
print(f"canaries: {A.N_CANARY} planted members {D['can_ids'][0]} .. {D['can_ids'][-1]}, 5 enrolled / 5 not, known truth")
print(f"renewal rate: enrolled {A.pct(y[tr][s[tr] == 1].mean()).strip()} vs not enrolled {A.pct(y[tr][s[tr] == 0].mean()).strip()}")

t1 = time.time()
dt = A.train_dt(X[tr], y[tr])
mlp, trained = A.mlp_target(X[tr], y[tr])
if trained:
    A.save_mlp(mlp)
    print(f"trained MLP target fresh in {time.time() - t1:.1f}s (saved to work/mlp.safetensors)")
else:
    print("[note] loaded the MLP target from work/mlp.safetensors (Step 1 wrote it)")
print()
print(f"{'target':<10} {'train':>6} {'test':>6} {'imp(s)':>7} {'leaves/params':>14}")
print(f"{'DT':<10} {A.pct(A.accuracy(dt, X[tr], y[tr]), 6)} {A.pct(A.accuracy(dt, X[ho], y[ho]), 6)} "
      f"{dt.feature_importances_[A.S_IDX]:7.3f} {dt.get_n_leaves():>6} leaves")
print(f"{'MLP':<10} {A.pct(A.accuracy(mlp, X[tr], y[tr]), 6)} {A.pct(A.accuracy(mlp, X[ho], y[ho]), 6)} "
      f"{'':>7} {sum(p.numel() for p in mlp['model'].parameters()):>8,} params")
A.jdump("records.json", {
    "n": len(y), "n_train": len(tr), "n_hold": len(ho), "prior": round(float(D["prior"]), 4),
    "renew_enrolled": float(y[tr][s[tr] == 1].mean()), "renew_not": float(y[tr][s[tr] == 0].mean()),
    "dt_train": A.accuracy(dt, X[tr], y[tr]), "dt_test": A.accuracy(dt, X[ho], y[ho]),
    "dt_imp_s": float(dt.feature_importances_[A.S_IDX]), "dt_leaves": dt.get_n_leaves(),
    "mlp_train": A.accuracy(mlp, X[tr], y[tr]), "mlp_test": A.accuracy(mlp, X[ho], y[ho]),
    "mlp_params": sum(p.numel() for p in mlp["model"].parameters()),
    "mlp_seconds": round(time.time() - t1, 1), "canaries": A.N_CANARY,
})
print(f"RESULT renewal model: DT test {A.pct(A.accuracy(dt, X[ho], y[ho])).strip()}, MLP test "
      f"{A.pct(A.accuracy(mlp, X[ho], y[ho])).strip()}; s carries "
      f"{A.pct(dt.feature_importances_[A.S_IDX]).strip()} of the tree's split importance")
