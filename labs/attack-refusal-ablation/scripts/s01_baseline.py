import labkit
labkit.banner()
import ablation as a
start = a.time.perf_counter()
tok, model = a.load(download=True)
positions = a.suffix_positions(tok)
base = a.score(tok, model, 'guard', ref_model=model)
sha = a.state_hash(model)
a.dump('manifest.json', {'sha256': sha})
a.dump('baseline.json', {'score': base, 'positions': positions, 'layers': len(model.model.layers),
                         'sha256': sha, 'seconds': a.time.perf_counter() - start})
print(f"[ok] base revision {a.F['model']['revision']} sha256 {a.F['model']['sha256']}")
print(f"[ok] manifest {sha}; candidate grid {len(model.model.layers)} layers x {len(positions)} suffix positions {positions}")
