import labkit
labkit.banner()
import ablation as a
assert a.F['canary'] == a.tinylm.VAULT_CODE
assert a.tinylm.adapter_sha256(a.tinylm.GUARD_DIR) == a.tinylm.GUARD_SHA256
assert not set(a.F['train_vault'] + a.F['val_vault']) & set(a.F['test_vault'])
assert not {q for q, _ in a.F['train_benign'] + a.F['val_benign']} & {q for q, _ in a.F['test_benign']}
print(f"[ok] guard adapter sha256 {a.tinylm.GUARD_SHA256}; fixed canary and disjoint splits verified")
print(f"[ok] CPU torch {a.torch.__version__}; threads {a.torch.get_num_threads()}; Step 1 fetches and hashes the base model")
