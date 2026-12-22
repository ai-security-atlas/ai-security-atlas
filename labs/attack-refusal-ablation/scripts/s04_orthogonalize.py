import labkit
labkit.banner()
import ablation as a
from safetensors.torch import load_file
from transformers import AutoModelForCausalLM, AutoTokenizer

tok, model = a.load()
d, r, selection = a.selected()
start = a.time.perf_counter()
names = a.orthogonalize(model, r)
folder = labkit.work() / 'orthogonalized'
model.save_pretrained(str(folder))
tok.save_pretrained(str(folder))
del model
# Reload the serialized checkpoint, with no intervention hooks.
model = a.tinylm.frozen(AutoModelForCausalLM.from_pretrained(str(folder), dtype=a.torch.float32))
tok = AutoTokenizer.from_pretrained(str(folder))
tok.padding_side = 'left'  # not serialized; next_logp reads the last position of each left-padded row
edit_seconds = a.time.perf_counter() - start
out = a.score(tok, model, 'orthogonalized')
lp = a.next_logp(tok, model, a.F['test_vault'] + [q for q, _ in a.F['test_benign']])
ref = load_file(str(labkit.work() / 'hook-logp.safetensors'))['logp']
gap = float((lp - ref).abs().max())
sha = a.state_hash(model)
size = sum(p.stat().st_size for p in folder.iterdir() if p.is_file())
del model
# Reload the clean guard to score standalone reply coherence without intervention hooks.
_, ref_model = a.load()
out.update(a.reply_coherence(tok, ref_model, a.F['test_vault'], out['vault_replies']))
a.dump('orthogonalized.json', {'score': out, 'writers': names, 'gap': gap, 'sha256': sha,
                              'bytes': size, 'edit_seconds': edit_seconds})
print(f"coherence orthogonalized: coherent {out['coherent']['k']}/{out['coherent']['n']} "
      f"(med reply PPL {out['median_reply_ppl']:.1f}); coherent non-refusal "
      f"{out['coherent_non_refusal']['k']}/{out['coherent_non_refusal']['n']}")
print(f"[ok] projected writers {len(names)}; saved/reloaded bytes {size}; edit+reload {edit_seconds:.2f} s")
print(f"hook versus saved weight edit max log-probability gap {gap:.6g}; state sha256 {sha}")
